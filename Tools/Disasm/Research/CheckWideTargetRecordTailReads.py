"""Условные чтения хвостов объектов через WideTargetIndex состояния 01.

Документация: ../../../Docs/ActionObjectRecords.md#чтение-хвостов-как-широкой-цели-state01
Документация: ../../../Docs/ActionWideVectorState.md#писатель-индекса-в-schedulespawn
Документация: ../../../Docs/ActionInputContextData.md#условные-чтения-eye-и-stp-через-state01
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckActionParameterActivation import flat_action
from CheckMusic import Simulator, get_registers, ROOT
from skoolkit.simutils import A, B, C, D, E, H, L, F, IYh, IYl, PC, SP, R, T


READ_SITES = (0x7EB7, 0x7EBA, 0x7EBD, 0x7EC0, 0x7ECA, 0x7ECD,
              0x7ED0, 0x7ED3, 0x7EDD, 0x7EE0, 0x7EE3, 0x7EE6)
STORES = ((0x7F0F, 2), (0x7F12, 0), (0x7F23, 6),
          (0x7F26, 4), (0x7F37, 10), (0x7F3A, 8))
EYE_FIELDS = dict(zip(range(0x9B98, 0x9BA1), (
    'EyeX.Low', 'EyeX.High', 'EyeY.Low', 'EyeY.High', 'EyeZ.Low', 'EyeZ.High',
    'StpA', 'StpB', 'StpG')))


class ObservedMemory(bytearray):
    recording = False

    def __getitem__(self, address):
        if (self.recording and isinstance(address, int)
                and self.cpu.registers[PC] in READ_SITES and 0x8000 <= address < 0xC000):
            self.reads.append((self.cpu.registers[PC], address))
        return super().__getitem__(address)

    def __setitem__(self, address, value):
        if self.recording and isinstance(address, int):
            self.writes.append((address, value))
        super().__setitem__(address, value)


def check_index_writer(original, flow, disk, entries):
    """Все байты исходного потока и счётчика, до продолжения создателя или выбора IY."""
    regions = {'Action', 'ActionBoot', 'Controls', 'ThreeD', 'Voxel'}
    indexed, checked = [], 0
    for group in flow:
        if group['name'] not in regions:
            continue
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked += 1
            if '(IX+#26)' in row['operation'] or '(IY+#26)' in row['operation']:
                indexed.append(dict(region=group['name'], pc=row['address'], operation=row['operation']))
    assert indexed == [dict(region='Action', pc=0x7DC1, operation='LD (IX+#26),A'),
                       dict(region='Action', pc=0xF0BE, operation='LD B,(IX+#26)')]
    code = {row['address']: row for group in flow if group['name'] == 'Action'
            for row in group['instructions'] if 0x7DAE <= row['address'] < 0x7DC4}
    assert len(code) == 13
    for address, row in code.items():
        raw = bytes.fromhex(row['hex'])
        assert original[address:address + len(raw)] == raw
    memory = ObservedMemory(original)
    cpu = Simulator(memory)
    memory.cpu = cpu
    paths = Counter()
    outputs = set()
    maximum_reductions = 0
    # Проверка всего произведения исходного L и байтового счётчика SeedIndex.
    for count in range(256):
        for incoming in range(256):
            memory.recording = False
            memory[0x688B], memory[0xA126] = count, incoming
            memory.reads, memory.writes = [], []
            initial = get_registers({'PC': 0x7DAE, 'SP': 0xBFFE, 'IX': 0xA100,
                                     'IY': 0x2468, 'HL': 0x3300 | incoming,
                                     'DE': 0x1357, 'BC': 0x369C, 'AF': 0xA55A,
                                     'R': incoming, '^AF': 0x1234, '^HL': 0x5678,
                                     '^DE': 0x9ABC, '^BC': 0xDEF0}, None, False)
            cpu.registers[:] = initial
            memory.recording = True
            for _ in range(40):
                if cpu.registers[PC] in (0x7DC4, 0x7DD4):
                    break
                assert cpu.registers[PC] in code
                cpu.run()
            else:
                raise AssertionError(('Не завершён выбор индекса', count, incoming))
            memory.recording = False
            expected = initial.copy()
            expected[L] = incoming & 7
            if count == 0:
                expected[A], expected[F], expected[PC] = 0, 0x44, 0x7DD4
                m1 = 6
                assert memory.writes == [] and memory[0xA126] == incoming
                paths['no_write'] += 1
            else:
                value, reductions = incoming & 7, 0
                while value >= count:
                    value >>= 1
                    reductions += 1
                difference = value - count
                expected[A], expected[H], expected[PC] = value, count, 0x7DC4
                expected[F] = ((difference & 128) | (64 if difference == 0 else 0)
                               | ((value ^ count ^ difference) & 16) | (count & 40) | 2
                               | (4 if ((value ^ count) & (value ^ difference) & 128) else 0) | 1)
                m1 = 12 + 5 * reductions
                assert memory.writes == [(0xA126, value)] and 0 <= value <= 7 and value < count
                outputs.add(value)
                maximum_reductions = max(maximum_reductions, reductions)
                paths['write'] += 1
            expected[R] = (incoming & 128) | ((incoming + m1) & 127)
            assert all(cpu.registers[i] == value for i, value in enumerate(expected) if i != T)
    expected_memory = bytearray(original)
    expected_memory[0x688B], expected_memory[0xA126] = 255, 7
    assert memory == expected_memory
    assert outputs == set(range(8)) and dict(paths) == {'no_write': 256, 'write': 65280}
    return dict(passed=True, original_instructions_scanned=checked, indexed_sites=indexed,
                native_cases=65536, cases_by_path=dict(paths), written_values=sorted(outputs),
                maximum_halvings=maximum_reductions, entry=0x7DAE, stop_before=[0x7DC4, 0x7DD4],
                all_registers_except_T_refresh_and_all_RAM_writes_checked=True,
                zero_count_preserves_all_previous_index_values=True,
                scope='Случайный вызов уже завершён, исходный L и SeedIndex подставлены моделью',
                excluded=['Другие косвенные или блочные писатели поля', 'Глобальный инвариант WideTargetIndex',
                          'Продолжение создателя и геометрия', 'Естественная достижимость входов'])


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_data = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_data)
    # Проверка исходных инструкций выбора строки и префикса копирования до первого вызова геометрии.
    code = {row['address']: row for group in flow if group['name'] == 'Action'
            for row in group['instructions']
            if 0xF0BE <= row['address'] < 0xF0D0 or 0x7EB7 <= row['address'] < 0x7EF0}
    original = bytes(flat_action())
    for address, row in code.items():
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw == original[address:address + len(raw)]
    calls = [row for address, row in sorted(code.items())
             if address >= 0xF0BE and row['operation'].startswith('CALL ')]
    assert len(calls) == 1 and calls[0]['operation'] == 'CALL #7EB7'
    return_address = calls[0]['address'] + 3
    assert {address for address, row in code.items() if '(IY+#' in row['operation']} == set(READ_SITES)
    tails = {0xA100 + 64 * index + offset for index in range(26) for offset in range(0x27, 0x40)}
    memory = ObservedMemory(original)
    cpu = Simulator(memory, config={'fast_djnz': False})
    memory.cpu = cpu
    profiles, eye_profiles = [], []
    param11_addresses = {0xA111+64*index for index in range(25)}
    param11_reads = []
    total_reads = total_tail_reads = 0
    union = set()
    for index in range(256):
        memory.recording = False
        memory[:] = original
        memory[0xA126] = index
        memory.reads, memory.writes = [], []
        initial = get_registers({'PC': 0xF0BE, 'SP': 0xBFFE, 'IX': 0xA100,
                                 'IY': 0x2468, 'AF': 0xA55A, 'BC': 0x369C,
                                 'HL': 0x1357, 'DE': 0x247A, 'R': index,
                                 '^AF': 0x1234, '^BC': 0x5678,
                                 '^DE': 0x9ABC, '^HL': 0xDEF0}, None, False)
        before = bytes(memory)
        cpu.registers[:] = initial
        memory.recording = True
        for _ in range(1000):
            pc = cpu.registers[PC]
            if pc == 0x7EF0:
                break
            raw = bytes.fromhex(code[pc]['hex'])
            assert bytes(memory[pc:pc + len(raw)]) == raw
            cpu.run()
        else:
            raise AssertionError(('Не достигнут вызов геометрии', index))
        memory.recording = False
        # Проверка фактических 12 чтений, включая нулевые байты хвостов.
        pointer = 0x9B27 + 12 * index
        expected_reads = list(zip(READ_SITES, range(pointer, pointer + 12)))
        assert memory.reads == expected_reads
        for read_pc, address in memory.reads:
            if address in param11_addresses:
                record = (address-0xA111)//64
                assert READ_SITES.index(read_pc)%4 == 2
                assert (address-0x9B27)//12 == index
                param11_reads.append(dict(record=record,address=address,index=index,PC=read_pc,
                                          component=READ_SITES.index(read_pc)//4,byte_in_component=2))
        values = before[pointer:pointer + 12]
        expected_writes = [(0xBFFC, return_address & 255), (0xBFFD, return_address >> 8)]
        for address, offset in STORES:
            expected_writes += [(address, values[offset]), (address + 1, values[offset + 1])]
        assert Counter(memory.writes) == Counter(expected_writes)
        expected_memory = bytearray(before)
        for address, value in expected_writes:
            expected_memory[address] = value
        assert memory == expected_memory
        # Проверка регистров до ClampPatchedVectorWords, время T отдельно не моделируется.
        expected = initial.copy()
        expected[B], expected[C] = 0, initial[C]
        expected[H], expected[L] = values[9], values[8]
        expected[D], expected[E] = values[11], values[10]
        expected[IYh], expected[IYl] = pointer >> 8, pointer & 255
        expected[SP], expected[PC] = 0xBFFC, 0x7EF0
        count = (index + 1) & 255
        preserved = (count & 128) | (64 if count == 0 else 0) | (4 if index == 127 else 0)
        half_carry = 16 if ((pointer - 12) & 0xFFF) + 12 > 0xFFF else 0
        expected[F] = preserved | ((pointer >> 8) & 40) | half_carry
        expected[R] = (index & 128) | ((index + 40 + 3 * (index + 1)) & 127)
        assert all(cpu.registers[i] == value for i, value in enumerate(expected) if i != T), index
        hits = [(pc, address) for pc, address in memory.reads if address in tails]
        if hits:
            profiles.append(dict(index=index, pointer=pointer, tail_reads=[dict(pc=pc, address=address,
                record=(address - 0xA100) // 64, field_offset=(address - 0xA100) % 64)
                for pc, address in hits]))
        # Выделение другого физического контекста, девяти байтов EYE/STP в банке 2.
        eye_hits = [dict(pc=pc, address=address, field=EYE_FIELDS[address])
                    for pc, address in memory.reads if address in EYE_FIELDS]
        if eye_hits:
            eye_profiles.append(dict(index=index, pointer=pointer, reads=eye_hits))
        assert not any(address in EYE_FIELDS for address, value in memory.writes)
        total_reads += len(memory.reads)
        total_tail_reads += len(hits)
        union.update(address for _, address in hits)
    assert len(profiles) == 72 and total_reads == 3072 and total_tail_reads == len(union) == 600
    assert len(param11_reads)==25 and {row['address'] for row in param11_reads}==param11_addresses
    assert union == {0xA100 + 64 * index + offset for index in range(24) for offset in range(0x27, 0x40)}
    assert [row['index'] for row in eye_profiles] == [9, 10]
    assert [read['address'] for row in eye_profiles for read in row['reads']] == list(EYE_FIELDS)
    eye_state = dict(passed=True, physical_bank=2, reads=9, distinct_bytes=9,
                     indices=[9, 10], profiles=eye_profiles, writes=0,
                     independent_of_current_SeedIndex_at_reader=True,
                     original_field_role_and_units_proved=False)
    writer = check_index_writer(original, flow, disk, entries)
    report = dict(passed=True, original_disk_sha256=sha256(disk).hexdigest(),
        control_flow_sha256=sha256(flow_data).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_instructions_checked=len(code), native_cases=256,
        original_entry=0xF0BE, stop_before=0x7EF0, all_indices=True,
        source_reads=total_reads, tail_reads=total_tail_reads, distinct_tail_bytes=len(union),
        indices_reading_tails=len(profiles), first_tail_index=profiles[0]['index'],
        last_tail_index=profiles[-1]['index'], records_with_tail_reads=list(range(24)),
        exact_source_reads_registers_except_T_refresh_stack_and_full_RAM_checked=True,
        write_multiplicity_checked=True, profiles=profiles, index_writer=writer,
        parameter11_coordinate_reads=param11_reads,
        eye_state=eye_state,
        scope='Выбор адреса и копирование 12 байтов в операнды, до первого CALL геометрии',
        prerequisites=['Банк 0 ACTION выбран', 'Общее ядро ACTION перенесено в банк 5',
                       'WideTargetIndex подставлен моделью', 'IRQ и повторный вход исключены'],
        excluded=['Штатное получение больших индексов', 'ClampPatchedVectorWords и геометрия',
                  'Полный возврат State01', 'Изначальный игровой замысел полей хвоста'],
        assembly_executed=False, native_execution=False)
    (reports / 'WideTargetRecordTailReadsVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return dict(passed=True, cases=256, source_reads=total_reads, tail_reads=total_tail_reads,
                distinct_tail_bytes=len(union), affected_indices=len(profiles),
                writer_cases=writer['native_cases'], written_indices=writer['written_values'],
                eye_state_reads=eye_state['reads'], eye_state_indices=eye_state['indices'])


if __name__ == '__main__':
    print(json.dumps(check(), ensure_ascii=False))
