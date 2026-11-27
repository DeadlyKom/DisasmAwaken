"""Конечный адресный обход исходных потоков граней с договорами помощников.

Документация: ../../../Docs/PreviewRootSamples.md#адресный-обход-потоков-граней
"""
from collections import defaultdict, deque
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectZ80 import decoder
from PreviewModelGroups import records
from PreviewModelPrimitiveStreams import tables
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
KEYS = ('H', 'L', 'D', 'E', 'B', 'C', 'IXH', 'IXL', 'A', 'Z', 'S', 'CARRY',
        'ALT_A', 'ALT_Z', 'ALT_S', 'ALT_CARRY')
PAIRS = {'HL': ('H', 'L'), 'DE': ('D', 'E'), 'BC': ('B', 'C'), 'IX': ('IXH', 'IXL')}
CALLS = {0xDFA6, 0xDDFD, 0xD41B, 0xE171, 0xDE1C, 0xEAB6}
BRANCH = re.compile(r'(JP|JR|CALL) (?:(NZ|Z|NC|C|P|M),)?#([0-9A-F]{4})')


def get(state, name):
    if name in state:
        return state[name]
    high, low = PAIRS[name]
    return None if state[high] is None or state[low] is None else state[high] * 256 + state[low]


def put(state, name, value):
    if name in state:
        state[name] = value
    else:
        high, low = PAIRS[name]
        state[high] = None if value is None else value >> 8
        state[low] = None if value is None else value & 255


def condition(state, name):
    if name is None:
        return True
    flag, positive = {'NZ': ('Z', False), 'Z': ('Z', True), 'NC': ('CARRY', False),
        'C': ('CARRY', True), 'P': ('S', False), 'M': ('S', True)}[name]
    return None if state[flag] is None else state[flag] == positive


def flags(state, value):
    state['Z'] = None if value is None else value == 0
    state['S'] = None if value is None else bool(value & 128)
    state['CARRY'] = False


def walk(code, entry, end, stream, data):
    state = dict.fromkeys(KEYS)
    # Раздельные байты сохраняют известный B или D при неизвестном младшем байте.
    put(state, 'HL', 0xC000 + stream['start'])
    pending = deque([(entry, tuple(state[k] for k in KEYS), ())])
    visited, reads, calls, exits = set(), defaultdict(set), set(), set()
    source = set(range(0xC000 + stream['start'], 0xC000 + stream['end']))
    headers = {0xC000 + row['offset']: row for row in stream['records']}
    def observe(pc, address):
        assert address is not None, (hex(pc), 'unknown read address')
        reads[pc].add(address)
    def memory(address):
        return data[address - 0xC000] if address in source else None
    while pending:
        pc, values, stack = pending.popleft()
        item = (pc, values, stack)
        if item in visited:
            continue
        visited.add(item)
        assert len(visited) < 200000
        assert entry <= pc < end
        state = dict(zip(KEYS, values))
        row = code[pc]
        op = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        successors = [following]
        branch = BRANCH.fullmatch(op)
        if op.startswith('RET'):
            take = True if op == 'RET' else condition(state, op[4:])
            if take is not False:
                assert not stack and get(state, 'HL') == 0xC000 + stream['end'] - 1
                exits.add(get(state, 'HL'))
            successors = [following] if take is not True else []
        elif branch:
            kind, test, target = branch.groups()
            target = int(target, 16)
            take = condition(state, test)
            if kind != 'CALL':
                successors = ([target] if take is not False else []) + ([following] if take is not True else [])
            else:
                assert target in CALLS
                if take is not True:
                    pending.append((following, values, stack))
                if take is False:
                    continue
                calls.add((pc, target))
                pointer, count = get(state, 'HL'), get(state, 'B')
                if target == 0xDFA6:
                    assert pointer in headers and count == headers[pointer]['size']
                    offsets = (1, 2, 3) if count < 5 else (1, 3, 5)
                    for reader, offset in zip((0xDFAD, 0xDFAF, 0xDFB1) if count < 5 else
                                              (0xDFB5, 0xDFB8, 0xDFBB), offsets):
                        observe(reader, pointer + offset)
                    put(state, 'DE', None)
                    put(state, 'IX', None)
                elif target == 0xDDFD:
                    assert pointer in headers and count == headers[pointer]['size']
                    for offset in range(1, count + 1):
                        observe(0xDE06, pointer + offset)
                    put(state, 'C', None)
                    put(state, 'DE', None)
                    put(state, 'IX', None)
                elif target == 0xE171:
                    assert pointer is not None and count is not None and count > 0
                    assert all(pointer + offset in source for offset in range(count))
                    observe(0xE184, pointer + count - 1)
                    for offset in range(count):
                        observe(0xE1AE, pointer + offset)
                    put(state, 'HL', pointer + count)
                    for name in ('BC', 'DE', 'IX'):
                        put(state, name, None)
                elif target != 0xD41B:
                    for name in ('HL', 'BC', 'DE', 'IX'):
                        put(state, name, None)
                else:
                    for name in ('BC', 'DE', 'IX'):
                        put(state, name, None)
                state['A'] = state['Z'] = state['S'] = state['CARRY'] = None
                for key in ('ALT_A', 'ALT_Z', 'ALT_S', 'ALT_CARRY'):
                    state[key] = None
        elif op.startswith('DJNZ '):
            value = get(state, 'B')
            assert value is not None
            value = (value - 1) & 255
            put(state, 'B', value)
            successors = [int(op[-4:], 16)] if value else [following]
        elif op.startswith('PUSH '):
            name = op[5:]
            assert name in ('HL', 'BC', 'IX')
            high, low = PAIRS[name]
            stack += ((name, state[high], state[low]),)
        elif op.startswith('POP '):
            name = op[4:]
            assert stack and stack[-1][0] == name
            high, low = PAIRS[name]
            state[high], state[low] = stack[-1][1:]
            stack = stack[:-1]
        elif op == "EX AF,AF'":
            for name in ('A', 'Z', 'S', 'CARRY'):
                state[name], state['ALT_' + name] = state['ALT_' + name], state[name]
        elif op.startswith('LD '):
            left, right = op[3:].split(',', 1)
            if left.startswith('('):
                pass
            elif right.startswith('(#'):
                put(state, left, None)
            elif right in ('(HL)', '(BC)', '(DE)'):
                address = get(state, right[1:-1])
                observe(pc, address)
                put(state, left, memory(address))
            elif right.startswith('(IX+'):
                put(state, left, None)
            elif right.startswith('#'):
                put(state, left, int(right[1:], 16))
            else:
                put(state, left, get(state, right))
        elif op.startswith(('INC ', 'DEC ')):
            name = op[4:]
            value = get(state, name)
            value = None if value is None else (value + (1 if op.startswith('INC') else -1)) & (65535 if name in ('HL', 'BC', 'DE', 'IX') else 255)
            put(state, name, value)
            if name not in ('HL', 'BC', 'DE', 'IX'):
                carry = state['CARRY']
                flags(state, value)
                state['CARRY'] = carry
        elif op == 'ADD HL,BC':
            assert get(state, 'HL') is not None and get(state, 'BC') is not None
            put(state, 'HL', (get(state, 'HL') + get(state, 'BC')) & 65535)
            state['CARRY'] = None
        elif op.startswith(('AND ', 'OR ', 'XOR ', 'CP ', 'ADD A,')):
            if op.startswith('ADD A,'):
                name, operand = 'ADD', op[6:]
            else:
                name, operand = op.split(' ', 1)
            other = int(operand[1:], 16) if operand.startswith('#') else get(state, operand)
            value = state['A']
            if name == 'XOR' and operand == 'A':
                value = 0
            elif value is None or other is None:
                value = None
            else:
                value = {'AND': lambda: value & other, 'OR': lambda: value | other,
                    'XOR': lambda: value ^ other, 'CP': lambda: (value - other) & 255,
                    'ADD': lambda: (value + other) & 255}[name]()
            flags(state, value)
            if name in ('CP', 'ADD'):
                # Полная арифметическая величина Carry неизвестна, адресный обход рассматривает оба исхода.
                state['CARRY'] = None
            if name != 'CP':
                state['A'] = value
        elif op == 'RRCA':
            value = state['A']
            state['A'] = None if value is None else ((value >> 1) | (value << 7)) & 255
            state['CARRY'] = None if value is None else bool(value & 1)
        elif op == 'CPL':
            state['A'] = None if state['A'] is None else state['A'] ^ 255
        elif op.startswith('BIT '):
            bit, operand = op[4:].split(',')
            assert operand == '(HL)'
            observe(pc, get(state, 'HL'))
            value = memory(get(state, 'HL'))
            state['Z'] = None if value is None else not bool(value & (1 << int(bit)))
        else:
            raise AssertionError((hex(pc), op))
        for target in successors:
            pending.append((target, tuple(state[k] for k in KEYS), stack))
    assert exits == {0xC000 + stream['end'] - 1}
    return reads, calls, len(visited)


def inspect():
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    manifest_bytes = (ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocation = next(row for row in manifest['entries'] if row['slot'] == 6)
    data = disk[allocation['offset']:allocation['offset'] + allocation['length']]
    code = {row['address']: row for region in json.loads(flow_bytes) if region['name'] == 'D3D' for row in region['instructions']}
    streams = tables(data)
    assert {records(data, offset)['terminator'] + 1 for offset in range(0, 44, 2)} == {
        0xC000 + stream['start'] for stream in streams}
    domains, calls, cases, states = defaultdict(set), set(), 0, 0
    configurations = [bytearray(data)]
    quad = (0xF0F0, 0xF382, 0xF434, 0xF4C4, 0xF144, 0xF266, 0xF31A)
    triangle = (0xF2B7, 0xF544, 0xF548, 0xF2BB, 0xF1BE, 0xF1DB)
    # Создание обеих конфигураций после исходного переключателя, число индексов не меняется.
    for _ in range(2):
        changed = bytearray(configurations[-1])
        for addresses in (quad, triangle):
            value = changed[addresses[0] - 0xC000] ^ 0x60
            for address in addresses:
                changed[address - 0xC000] = value
        configurations.append(changed)
    # Оба прохода и все физические модели, геометрические исходы с неизвестными флагами.
    for configuration in configurations:
        for entry, end in ((0xDBE9, 0xDD4F), (0xDD4F, 0xDDFD)):
            for stream in tables(configuration):
                reads, used, count = walk(code, entry, end, stream, configuration)
                for pc, addresses in reads.items():
                    domains[pc].update(addresses)
                calls.update(used)
                states += count
                cases += 1
    assert cases == 60 and len(domains) == 35
    assert all(not set(addresses).intersection(range(0xC500, 0xC600)) for addresses in domains.values())
    # Проверка всех инструкций двух проходов и считывающих префиксов помощников по дисковым байтам.
    memory = [0] * 65536
    memory[0xC000:0xC000 + len(data)] = data
    disassembler = decoder(memory)
    protected = (set(range(0xDBE9, 0xDDFD)) | set(range(0xDFA6, 0xDFBC))
        | set(range(0xDDFD, 0xDE1C)) | set(range(0xE171, 0xE1C9)))
    for pc, row in code.items():
        if pc not in protected:
            continue
        raw = bytes.fromhex(row['hex'])
        assert data[row['offset']:row['offset'] + len(raw)] == raw
        decoded = disassembler.disassemble(pc, pc + len(raw), 'h')
        assert len(decoded) == 1 and decoded[0].operation == row['operation']
    # Проверка точных индексных префиксов, используемых договорами чтения помощников.
    assert [code[pc]['operation'] for pc in (0xDFA6, 0xDFA7, 0xDFA8, 0xDFA9, 0xDFAB,
        0xDFAD, 0xDFAE, 0xDFAF, 0xDFB0, 0xDFB1, 0xDFB2, 0xDFB5, 0xDFB6, 0xDFB7,
        0xDFB8, 0xDFB9, 0xDFBA, 0xDFBB)] == ['PUSH BC', 'PUSH HL', 'INC HL', 'CP #05',
        'JR NC,#DFB5', 'LD D,(HL)', 'INC HL', 'LD E,(HL)', 'INC HL', 'LD A,(HL)',
        'JP #DFBC', 'LD D,(HL)', 'INC HL', 'INC HL', 'LD E,(HL)', 'INC HL', 'INC HL', 'LD A,(HL)']
    assert [code[pc]['operation'] for pc in (0xDDFD, 0xDDFF, 0xDE00, 0xDE01, 0xDE02,
        0xDE04, 0xDE06, 0xDE07, 0xDE08, 0xDE0A, 0xDE0B, 0xDE0C, 0xDE0D, 0xDE0F,
        0xDE10, 0xDE11)] == ['LD IXL,B', 'PUSH HL', 'EX DE,HL', 'INC DE', 'LD H,#C6',
        'LD C,#00', 'LD A,(DE)', 'INC DE', 'ADD A,#04', 'LD L,A', 'LD A,(HL)', 'AND A',
        'JR Z,#DE17', 'OR C', 'LD C,A', 'DJNZ #DE06']
    assert [code[pc]['operation'] for pc in (0xE171, 0xE172, 0xE175, 0xE178, 0xE17B,
        0xE17C, 0xE17D, 0xE17E, 0xE17F, 0xE180, 0xE181, 0xE183, 0xE184)] == [
        'XOR A', 'LD (#C250),A', 'LD (#C22B),A', 'LD (#C24F),A', 'PUSH HL',
        'LD A,B', 'DEC A', 'ADD A,L', 'LD L,A', 'LD A,H', 'ADC A,#00', 'LD H,A', 'LD L,(HL)']
    assert [code[pc]['operation'] for pc in (0xE1AD, 0xE1AE, 0xE1AF, 0xE1B0, 0xE1B1)] == [
        'POP HL', 'LD A,(HL)', 'INC HL', 'PUSH HL', 'PUSH BC']
    modified_bytes = (REPORTS / 'ModifiedCode.json').read_bytes()
    for row in json.loads(modified_bytes):
        if row.get('target_slot') == 6:
            start = 0xC000 + row['target_offset']
            assert not protected.intersection(range(start, start + row['size']))
    helper_callers = defaultdict(set)
    blocks = ((0xDBE9, 0xDD4F), (0xDD4F, 0xDDFD), (0xDDFD, 0xDE1C), (0xDFA6, 0xDFBC))
    for pc, row in code.items():
        target = re.fullmatch(r'(?:CALL|JP|JR|DJNZ) (?:(?:NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', row['operation'])
        if target:
            for start, end in blocks:
                assert not start < int(target[1], 16) < end or start <= pc < end
        if target and int(target[1], 16) in (0xDFA6, 0xDDFD):
            assert row['operation'].startswith('CALL ')
            helper_callers[int(target[1], 16)].add(pc)
    assert dict(helper_callers) == {0xDFA6: {0xDBF2, 0xDD58}, 0xDDFD: {0xDBFC}}

    class ObservedMemory(list):
        recording = False

        def __getitem__(self, address):
            value = super().__getitem__(address)
            if self.recording and isinstance(address, int):
                self.reads.append(address)
            return value

        def __setitem__(self, address, value):
            assert not self.recording
            super().__setitem__(address, value)

    memory = ObservedMemory(memory)
    original = bytes(memory)
    controls = 0
    # Проверка каждой пары «позиция, адрес» настоящей исходной командой, включая BIT 6,(HL).
    for pc, addresses in domains.items():
        operation = code[pc]['operation']
        pair = re.search(r'\((HL|BC|DE)\)', operation)[1]
        raw = bytes.fromhex(code[pc]['hex'])
        for address in addresses:
            cpu = Simulator(memory)
            cpu.registers[:] = get_registers(dict(PC=pc, SP=0x7FFE, **{pair: address}), None, False)
            memory.reads = []
            memory.recording = True
            cpu.run()
            memory.recording = False
            assert memory.reads == list(range(pc, pc + len(raw))) + [address]
            controls += 1
    assert bytes(memory) == original
    prefix_controls = 0
    # Проверка настоящего расчёта последнего индекса для N=3..6 и всех младших байтов указателя.
    for count in range(3, 7):
        for low in range(256):
            pointer = 0xF000 + low
            address = pointer + count - 1
            cpu = Simulator(memory)
            cpu.registers[:] = get_registers(dict(PC=0xE17B, SP=0x7FFE, HL=pointer, BC=count << 8), None, False)
            for _ in range(8):
                cpu.run()
            assert cpu.registers[24] == 0xE184
            assert cpu.registers[6] * 256 + cpu.registers[7] == address
            memory.reads = []
            memory.recording = True
            cpu.run()
            memory.recording = False
            assert memory.reads == [0xE184, address]
            assert cpu.registers[24] == 0xE185 and cpu.registers[12] == 0x7FFC
            assert cpu.registers[6] == address >> 8 and cpu.registers[7] == original[address]
            assert memory[0x7FFC:0x7FFE] == [pointer & 255, pointer >> 8]
            prefix_controls += 1
    assert prefix_controls == 1024
    assert bytes(memory[:0x7FFC]) == original[:0x7FFC] and bytes(memory[0x7FFE:]) == original[0x7FFE:]
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), original_disk_sha256=manifest['sha256'],
        manifest_sha256=sha256(manifest_bytes).hexdigest(),
        modified_code_sha256=sha256(modified_bytes).hexdigest(),
        dependency_sha256={str(path.relative_to(ROOT)).replace('\\', '/'): sha256(path.read_bytes()).hexdigest()
            for path in [ROOT / 'Tools/Disasm/Research' / name for name in
                ('PreviewModelPrimitiveStreams.py', 'PreviewModelGroupTables.py', 'PreviewModelGroups.py', 'PreviewSceneTables.py')]
            + [ROOT / 'Tools/Disasm/InspectZ80.py', ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/simulator.py']},
        address_sets={f'{pc:04X}': sorted(addresses) for pc, addresses in sorted(domains.items())},
        stream_cases=cases, abstract_states=states, helper_CALL_sites=sorted([list(x) for x in calls]),
        original_model_streams_and_code_preserved_required=True,
        geometric_helper_register_and_SP_contracts_assumed=True,
        register_bytes_tracked_independently=True,
        conditional_branches_with_unknown_flags_take_both_paths=True,
        original_and_two_toggled_header_configurations=True,
        isolated_original_instruction_CPU_cases=controls, isolated_reads_original_RAM_preserved=True,
        last_index_prefix_CPU_cases=prefix_controls, last_index_prefix_all_low_pointer_bytes=True,
        last_index_prefix_only_two_saved_HL_stack_bytes_written=True,
        arbitrary_indirect_entries_IRQ_NMI_and_all_writers_excluded=False,
        CPU_execution=True, CPU_scope='isolated original reads and last-index prefix, whole stream walk uses abstract helper contracts',
        assembly_executed=False, native_execution=False)
    (REPORTS / 'PreviewFaceStreamReadDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{cases} потоков, {len(domains)} позиций чтения, {states} состояний, {controls} CPU-контролей.')
    return result


if __name__ == '__main__':
    inspect()
