"""Диапазон пересчёта нулевого SAVE5 при изменении шести читаемых байтов сценария.

Документация: ../../../Docs/SecondaryPointOrder.md#зависимость-результата-save5-от-полей-сценария
"""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from CheckSecondaryPointOrder import ROOT, Simulator, get_registers, A, F, B, C, D, E, H, L, PC, SP, add_flags


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    payload = lambda slot: disk[entries[slot]['offset']:entries[slot]['offset'] + entries[slot]['length']]
    station, karta, save = payload(4), payload(7), payload(15)
    assert save == bytes(512)
    fields = ((0x9A3C, 'ModeM09'), (0x9A41, 'ModeM14'), (0x9A46, 'ModeE04'),
              (0x9A4B, 'Payload01+0'), (0x9A50, 'Payload02+1'), (0x9A55, 'Payload03+2'))
    assert all(station[address - 0x6000] == 0 for address, _ in fields)
    assert len(range(0x993D, 0x9A3B, 5)) == 51
    assert station[0x3A5A] == 0x32 and station[0x3A5D:0x3A60] == bytes.fromhex('32999a')
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'Map'
            for row in group['instructions'] if 0xC9FB <= row['address'] < 0xCA45}
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        offset = entries[7]['offset'] + row['offset']
        assert row['slot'] == 7 and disk[offset:offset + len(raw)] == raw

    def category(value):
        return 'skip' if value == 255 else 'end' if value >= 127 else 'count'

    # Проверка точного соответствия всех байтов ветвям INC, JP M и JR Z.
    for value in range(256):
        incremented = (value + 1) & 255
        branch = 'end' if incremented & 128 else 'skip' if incremented == 0 else 'count'
        assert category(value) == branch
    fixtures = [(values, 'all_class_combinations') for values in product((0, 255, 128), repeat=6)]
    for index in range(6):
        for value in range(256):
            values = [0] * 6
            values[index] = value
            fixtures.append((tuple(values), 'all_bytes_one_field'))
    class Memory(bytearray):
        recording = False
        def __setitem__(self, address, value):
            if self.recording:
                assert isinstance(address, int)
                self.writes.append((address, value))
            super().__setitem__(address, value)
    observed_counts, examples = set(), {}
    for serial, (values, kind) in enumerate(fixtures):
        memory = Memory(65536)
        memory[0x6000:0x10000] = station
        memory[0xC000:0xC000 + len(karta)] = karta
        memory[0x983B:0x9A3B] = save
        memory[0x6309:0x630B] = bytes((0x3D, 0x99))
        memory[0x7FFE:0x8000] = bytes((255, 63))
        for (address, _), value in zip(fields, values):
            memory[address] = value
        # Независимый расчёт по 51 нулевой записи и шести классам, затем по двум фиксированным байтам кода.
        count, terminator = 51, 0x9A5F
        for (address, _), value in zip(fields, values):
            if category(value) == 'end':
                terminator = address
                break
            if category(value) == 'count':
                count += 1
        else:
            count += 1
        assert 51 <= count <= 58
        expected = bytearray(memory)
        expected[0x9970] = count
        order = bytes((5 * index) & 255 for index in range(count))
        expected[0x9971:0x9971 + count] = order
        seed = (serial * 73) & 255
        cpu = Simulator(memory, dict(PC=0xC9FB, SP=0x7FFE, R=seed, IX=0x2468, IY=0x5C3A))
        memory.writes, memory.recording = [], True
        count_at_store = None
        for steps in range(5000):
            pc = cpu.registers[PC]
            if pc == 0x3FFF:
                break
            if pc == 0xCA2E:
                count_at_store = cpu.registers[B]
                assert cpu.registers[H] * 256 + cpu.registers[L] == terminator + 5
            row = code[pc]
            raw = bytes.fromhex(row['hex'])
            assert bytes(memory[pc:pc + len(raw)]) == raw
            cpu.run()
        else:
            raise AssertionError(('нет возврата', values))
        memory.recording = False
        r = cpu.registers
        assert count_at_store == count
        assert (r[H] * 256 + r[L], r[D] * 256 + r[E], r[B], r[C], r[A], r[F], r[SP]) == (
            0x9971 + count, 5, 0, 0xFB, (5 * count) & 255, add_flags((5 * (count - 1)) & 255, 5), 0x8000)
        assert memory == expected
        assert memory.writes == [(0x6309, 0x3D), (0x630A, 0x99), (0x9970, count)] + list(enumerate(order, 0x9971))
        assert memory[0x99A3] == 0xFA
        observed_counts.add(count)
        examples.setdefault(count, dict(values=list(values), fixture_kind=kind, terminator=terminator,
                                        count=count, last_order_write=0x9970 + count))
    assert observed_counts == set(range(51, 59)) and len(fixtures) == 2265
    result = dict(passed=True, method='original_zero_SAVE5_count_dependency_classes_and_native_model_witnesses',
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        fields=[dict(address=address, name=name) for address, name in fields],
        all_byte_branch_classes_checked=256, class_combination_cases=729, one_field_all_byte_cases=1536,
        CPU_cases=len(fixtures), observed_counts=sorted(observed_counts), examples=list(examples.values()),
        fixed_initial_count=51, fixed_positive_opcode_address=0x9A5A, fixed_final_end_operand_address=0x9A5F,
        SAVE5_bytes_not_modified=True, six_external_fields_prepared=True, initial_Cursor_prepared=0x993D,
        exact_full_64K_and_RAM_writes_compared=True, every_executed_Map_instruction_original_bytes_checked=True,
        all_six_raw_byte_combinations_exhaustively_CPU_executed=False,
        branch_class_reduction_requires_fixed_other_memory_and_original_code=True,
        real_startup_field_values_and_UI_SAVE5_load_executed=False,
        global_Layout_or_marker_code_purpose_proved=False,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'ZeroSaveSecondaryCountDomainVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=len(fixtures), counts=sorted(observed_counts))))
    return result


if __name__ == '__main__':
    check()
