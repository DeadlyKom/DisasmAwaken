"""Консервативные зависимости от входного контекста для исполняемого музыкального кадра.

Документация: ../../../Docs/MusicAyOutput.md#зависимость-от-входных-регистров
"""
class Dependencies:
    indices = dict(zip(('A', 'F', 'B', 'C', 'D', 'E', 'H', 'L', 'IXH', 'IXL', 'IYH', 'IYL'), range(12)))
    pairs = dict(BC=('C', 'B'), DE=('E', 'D'), HL=('L', 'H'), AF=('F', 'A'),
                 IX=('IXL', 'IXH'), IY=('IYL', 'IYH'))
    conditions = dict(NZ=0x40, Z=0x40, NC=1, C=1, PO=4, PE=4, P=0x80, M=0x80)

    def __init__(self, cpu):
        self.cpu = cpu
        self.reg = {name: 255 for name in self.indices}
        self.reg.update({name + "'": 255 for name in ('A', 'F', 'B', 'C', 'D', 'E', 'H', 'L')})
        self.reg['SP'] = 0
        # Проверка кадра допускает произвольное содержимое общей RAM, кроме внешнего возврата.
        self.memory = bytearray([255]) * 65536
        self.memory[0xDB00:] = bytearray(0x2500)
        sp = cpu.registers[12]
        self.memory[sp:sp + 2] = b'\0\0'
        self.checked = 0
        self.writes = set()

    def address(self, operand):
        inside = operand[1:-1]
        if inside.startswith('#'):
            return int(inside[1:], 16)
        assert not any(self.read(inside)), ('input_dependent_address', operand)
        if inside == 'SP':
            return self.cpu.registers[12]
        low, high = self.pairs[inside]
        return self.cpu.registers[self.indices[low]] + 256 * self.cpu.registers[self.indices[high]]

    def read(self, operand, width=1):
        if operand.startswith('#'):
            return [0] * width
        if operand.startswith('('):
            address = self.address(operand)
            return [self.memory[(address + index) & 65535] for index in range(width)]
        if operand in self.pairs:
            return [self.reg[name] for name in self.pairs[operand]]
        return [self.reg[operand]]

    def write(self, operand, values):
        if operand.startswith('('):
            address = self.address(operand)
            for index, value in enumerate(values):
                target = (address + index) & 65535
                assert target < 0xC000 or not value, ('input_dependent_upper_store', hex(target))
                self.memory[target] = value
                self.writes.add(target)
        elif operand in self.pairs:
            assert len(values) == 2
            for name, value in zip(self.pairs[operand], values):
                self.reg[name] = value
        else:
            assert len(values) == 1
            self.reg[operand] = values[0]

    def flags(self, dependency, preserve=0):
        self.reg['F'] = (self.reg['F'] & preserve) | ((255 if dependency else 0) & (255 ^ preserve))

    def stack_write(self, values):
        assert not self.reg['SP']
        sp = self.cpu.registers[12]
        for index, value in enumerate(values):
            self.write(f'(#{(sp - 2 + index) & 65535:04X})', [value])

    def step(self, operation):
        self.checked += 1
        mnemonic, _, operands = operation.partition(' ')
        if mnemonic == 'LD':
            destination, source = operands.split(',')
            width = 2 if destination in self.pairs or destination == 'SP' or source in self.pairs or source == 'SP' else 1
            values = self.read(source, width)
            if source == 'SP':
                values = [self.reg['SP']] * 2
            if destination == 'SP':
                assert not any(values), ('input_dependent_SP', operation)
                self.reg['SP'] = 0
            else:
                self.write(destination, values)
        elif mnemonic in ('JP', 'JR', 'RET', 'CALL'):
            if ',' in operands or (mnemonic == 'RET' and operands):
                condition = operands.split(',')[0]
                assert not self.reg['F'] & self.conditions[condition], ('input_dependent_condition', operation)
            if mnemonic == 'CALL':
                assert ',' not in operands
                self.stack_write([0, 0])
            if mnemonic == 'RET':
                # Адрес снятого возврата должен быть независимым и для условного RET.
                assert not any(self.read('(SP)', 2)), ('input_dependent_return', operation)
            assert '(' not in operands, ('indirect_control_transfer', operation)
        elif mnemonic == 'DJNZ':
            assert not self.reg['B'], ('input_dependent_DJNZ', operation)
        elif mnemonic in ('PUSH', 'POP'):
            assert not self.reg['SP']
            if mnemonic == 'PUSH':
                self.stack_write(self.read(operands))
            else:
                self.write(operands, self.read('(SP)', 2))
        elif mnemonic == 'EXX':
            for name in ('B', 'C', 'D', 'E', 'H', 'L'):
                self.reg[name], self.reg[name + "'"] = self.reg[name + "'"], self.reg[name]
        elif mnemonic == 'EX':
            assert operands in ('DE,HL', "AF,AF'")
            first, second = ('DE', 'HL') if operands == 'DE,HL' else ('AF', "AF'")
            if first == 'AF':
                for name in first:
                    self.reg[name], self.reg[name + "'"] = self.reg[name + "'"], self.reg[name]
            else:
                left, right = self.read(first), self.read(second)
                self.write(first, right)
                self.write(second, left)
        elif mnemonic in ('INC', 'DEC'):
            dependency = any(self.read(operands))
            width = 2 if operands in self.pairs else 1
            self.write(operands, [255 if dependency else 0] * width)
            if width == 1:
                self.flags(dependency, preserve=1)
        elif mnemonic in ('ADD', 'ADC', 'SBC', 'SUB', 'CP', 'AND', 'OR', 'XOR'):
            destination, source = operands.split(',') if ',' in operands else ('A', operands)
            dependency = any(self.read(destination)) or any(self.read(source))
            if mnemonic in ('ADC', 'SBC'):
                dependency = dependency or bool(self.reg['F'] & 1)
            if mnemonic == 'XOR' and source == destination:
                dependency = False
            if mnemonic == 'SBC' and source == destination:
                dependency = bool(self.reg['F'] & 1)
            width = 2 if destination in self.pairs else 1
            if mnemonic != 'CP':
                self.write(destination, [255 if dependency else 0] * width)
            self.flags(dependency, preserve=0xC4 if width == 2 and mnemonic == 'ADD' else 0)
        elif mnemonic in ('RLCA', 'RRCA', 'RLA', 'SLA', 'SRL'):
            destination = operands or 'A'
            dependency = any(self.read(destination)) or (mnemonic == 'RLA' and bool(self.reg['F'] & 1))
            self.write(destination, [255 if dependency else 0])
            self.flags(dependency, preserve=0xC4 if not operands else 0)
        elif mnemonic == 'BIT':
            _, source = operands.split(',')
            self.flags(any(self.read(source)), preserve=1)
        elif mnemonic == 'OUT':
            port, value = operands.split(',')
            assert port == '(C)'
            assert not any(self.read('BC')) and not any(self.read(value)), ('input_dependent_OUT', operation)
        elif mnemonic == 'OUTI':
            assert not any(self.read('BC')) and not any(self.read('HL')) and not any(self.read('(HL)'))
            self.flags(False)
        else:
            assert operation in ('NOP', 'DI'), ('unsupported_dependency_instruction', operation)


def check_controls(cpu):
    cases = (
        ((), 'LD (#DC00),A'),
        ((), 'JR Z,#DE1F'),
        ((), 'LD A,(HL)'),
        ((), 'OUT (C),A'),
        ((), 'LD SP,HL'),
        (('LD A,#00', 'INC A'), 'JR C,#DE1F'),
    )
    for preparation, operation in cases:
        dependencies = Dependencies(cpu)
        for step in preparation:
            dependencies.step(step)
        try:
            dependencies.step(operation)
        except AssertionError:
            pass
        else:
            raise AssertionError(('dependency_negative_control_accepted', operation))
    dependencies = Dependencies(cpu)
    dependencies.memory[cpu.registers[12]] = 255
    try:
        dependencies.step('RET')
    except AssertionError:
        pass
    else:
        raise AssertionError('Принят зависимый адрес возврата')
    # Проверка уничтожения входной зависимости обычной исходной формой XOR A.
    dependencies = Dependencies(cpu)
    dependencies.step('XOR A')
    dependencies.step('LD (#DC00),A')
    assert dependencies.memory[0xDC00] == 0
    return len(cases) + 1
