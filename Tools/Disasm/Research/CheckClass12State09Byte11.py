"""Зависимость State09 класса 12 от Unknown11 на подготовленных списках.

Документация: ../../../Docs/ActionObjectRecords.md#unknown11-у-класса-12-в-state09
Документация: ../../../Docs/ActionPeriodicClass3State.md#unknown11-родителя-и-ребёнка
Документация: ../../../Docs/ActionClass17Sweep.md#unknown11-при-подготовке-state0b-без-кандидата-11
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckActionParameterActivation import RecordedBanks, flat_action
from CheckActionPreferredRecord import LISTS
from CheckMusic import Simulator, get_registers, PC


ROOT = Path(__file__).resolve().parents[3]


class ReadBanks(RecordedBanks):
    watching = False

    def __getitem__(self, address):
        if isinstance(address, slice):
            return [self[index] for index in range(*address.indices(65536))]
        if self.watching:
            bank = 5 if address < 0x8000 else 2 if address < 0xC000 else self.o7ffd & 7
            if bank == 2 and (address & 0x3FFF) in self.watched_offsets:
                self.field_reads.append(address)
        return super().__getitem__(address)


def check(*, periodic=False, sweep=False):
    assert not (periodic and sweep)
    reports = ROOT / 'Tools/Disasm/Reports'
    structure_raw = (ROOT / 'Includes/Structs/ActionObjectRecord.inc').read_bytes()
    structure_text = structure_raw.decode('utf-8')
    assert re.search(r'assert\s+FActionComponents\s*==\s*#06\b', structure_text)
    body = structure_text.split('struct FActionRecord', 1)[1].split('ends', 1)[0]
    offsets, offset = {}, 0
    for line in body.splitlines():
        text = line.split(';', 1)[0].strip()
        if not text:
            continue
        field, kind = text.split()[:2]
        offsets[field] = offset
        offset += {'FActionComponents': 6, 'db': 1, 'dw': 2}[kind]
        if field == 'SavedStateCode':
            break
    assert {name: offsets[name] for name in ('StateCode', 'LinkedIndex', 'Phase0OrLink',
        'Unknown11', 'ClassCode', 'SavedStateCode')} == dict(StateCode=10, LinkedIndex=11,
        Phase0OrLink=13, Unknown11=17, ClassCode=18, SavedStateCode=22)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 17)
    flow_raw = (reports / 'ControlFlow.json').read_bytes()
    code = next(row['instructions'] for row in json.loads(flow_raw) if row['name'] == 'Action')
    for row in code:
        raw = bytes.fromhex(row['hex'])
        start = entry['offset'] + row['offset']
        assert disk[start:start + len(raw)] == raw
    indexed = {row['address']: row for row in code}
    assert indexed[0x790F]['operation'] == 'LD (IY+#11),A'
    assert indexed[0xF51E]['operation'] == 'LD A,R'
    mapping_raw = (reports / 'SourceMap.json').read_bytes()
    table = next(row for row in json.loads(mapping_raw)
        if row['path'] == 'Source/Action/Data/ObjectStateHandlers.asm')
    assert table['slot'] == 17 and table['origin'] == 0xEF50 and table['length'] == 44
    start = entry['offset'] + table['offset']
    table_bytes = disk[start:start + table['length']]
    assert sha256(table_bytes).hexdigest() == table['sha256']
    assert int.from_bytes(table_bytes[18:20], 'little') == 0xF51E
    assert int.from_bytes(table_bytes[22:24], 'little') == 0xF3F0
    assert int.from_bytes(table_bytes[20:22], 'little') == 0xF49C
    target_entry = 0xF49C if sweep else 0xF3F0 if periodic else 0xF51E
    flat = flat_action()
    base = [bytearray([0xA0 + i] * 0x4000) for i in range(8)]
    base[5], base[2], base[0] = bytearray(flat[0x4000:0x8000]), bytearray(flat[0x8000:0xC000]), bytearray(flat[0xC000:])
    memory = ReadBanks(banks=[bank.copy() for bank in base], out7ffd=16)
    memory.watched_offsets = {0x2100 + 64 * index + 0x11 for index in range(26)}
    cpu = Simulator(memory)
    profiles = []
    cases = 0
    field_write_cases = 0
    lists = LISTS + (((1, 3),), ((1, 3), (1, 3))) if sweep else LISTS
    for style, previous in enumerate(lists):
        rows = previous + ((1, 0x12),)
        current = 0xA100 + 64 * (len(rows) - 1)
        for refresh in (0, 228):
            for gate in (0, 80):
                baseline = None
                output_hash = None
                for value in range(256):
                    memory.watching = memory.recording = False
                    for bank in range(8):
                        memory.banks[bank][:] = base[bank]
                    for index, (status, kind) in enumerate(rows):
                        pointer = 0xA100 + 64 * index
                        memory[pointer], memory[pointer + 1], memory[pointer + 18] = index + 1, status, kind
                        for offset in (10, 13, 22):
                            memory[pointer + offset] = (style * 37 + index * 109 + offset) & 255
                        if sweep:
                            # Все активные строки несут ссылку 0, записи класса 3 дают точные совпадения.
                            memory[pointer + 13] = 0
                            if kind == 3:
                                memory[pointer + 10], memory[pointer + 11] = 2, 0
                    marker = 0xA100 + 64 * len(rows)
                    if periodic:
                        # Дополнительное свободное место не пересекает текущего родителя.
                        memory[marker], memory[marker + 1] = 1, 128
                        marker += 64
                    memory[marker], memory[marker + 1] = 128, 128
                    memory[current + 10], memory[current + 0x11] = (10 if sweep else 11 if periodic else 9), value
                    if sweep:
                        memory[0xF49D] = 0 if gate == 0 else 1
                    if periodic:
                        # Связь с записью 0 и счётчик создают отдельные исходные ветви State0B.
                        memory[current + 13] = 0
                        memory[current + 22] = 2 if refresh == 0 else 1
                        memory[0xF3F1] = 0 if gate == 0 else 15
                    memory[0x9BCD] = gate
                    memory[0xEBEA], memory[0xEBEB], memory[0xEBEC] = 0x57, 0x13, 0x29
                    memory[0xBFFE], memory[0xBFFF] = 255, 63
                    cpu.registers[:] = get_registers({'PC': target_entry, 'SP': 0xBFFE,
                        'IX': current, 'IY': 0x5C3A, 'HL': 0x1357, 'DE': 0x2468, 'BC': 0x369C}, None, False)
                    cpu.registers[15] = refresh
                    memory.field_reads, memory.writes = [], []
                    memory.watching = memory.recording = True
                    cpu.run(start=target_entry, stop=0x3FFF)
                    memory.watching = memory.recording = False
                    assert cpu.registers[PC] == 0x3FFF and memory.o7ffd == 16
                    assert not memory.field_reads
                    field_writes = [(offset, stored) for bank, offset, stored in memory.writes
                        if bank == 2 and offset in memory.watched_offsets]
                    if periodic:
                        assert len(field_writes) <= 1
                        assert all(offset != ((current + 0x11) & 0x3FFF) and stored == 0x46
                            for offset, stored in field_writes)
                        field_write_cases += bool(field_writes)
                    else:
                        assert not field_writes
                    assert memory[current + 0x11] == value
                    if sweep:
                        count = sum(status != 128 and kind == 3 for status, kind in rows)
                        expected_state = 11 if gate != 0 and count < 2 else 10
                        assert memory[current + 10] == expected_state, (
                            style, refresh, gate, value, count, expected_state, memory[current + 10])
                    # Сравнение результата с нулевым полем, нормализуется только входной байт.
                    output = [bytes(bank) for bank in memory.banks]
                    normalized = bytearray(output[2])
                    normalized[(current + 0x11) & 0x3FFF] = 0
                    output[2] = bytes(normalized)
                    signature = sha256(b''.join(output) + json.dumps(list(cpu.registers)).encode()).hexdigest()
                    if baseline is None:
                        baseline = signature
                    assert signature == baseline, (style, refresh, gate, value)
                    output_hash = signature
                    cases += 1
                profiles.append(dict(list_style=style, current_record=current, R=refresh, gate=gate,
                    class3_matching_count=(sum(status != 128 and kind == 3 for status, kind in rows) if sweep else None),
                    compared_values=256, normalized_output_sha256=output_hash))
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_raw).hexdigest(),
        structure_source_sha256=sha256(structure_raw).hexdigest(), checked_record_field_offsets=offsets,
        source_map_sha256=sha256(mapping_raw).hexdigest(), original_state_handler_table=table,
        dependency_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
            for name in ('CheckActionParameterActivation.py', 'CheckActionPreferredRecord.py')},
        original_ACTION_instructions_checked=len(code), entry=target_entry, cases=cases, profiles=profiles,
        StateCode=10 if sweep else 11 if periodic else 9,
        sweep_class11_effect_branch_executed=False if sweep else None,
        all_26_record_byte11_reads=0, child_byte11_write_cases=field_write_cases,
        parent_byte11_writes=0, child_write_value=0x46 if periodic else None,
        normalized_all_eight_banks_and_registers_equal_for_all_field_values=True,
        prepared_state_and_lists=True, creator_or_full_UpdateObjects_executed=False,
        all_lists_random_states_other_states_or_indirect_entries_proved=False,
        IRQ_execution=False, assembly_executed=False, native_execution=False)
    if periodic:
        assert 0 < field_write_cases < cases
    report_name = ('Class12State0AByte11Verification.json' if sweep else
        'Class12State0BByte11Verification.json' if periodic else 'Class12State09Byte11Verification.json')
    (reports / report_name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Класс 12, состояние', result['StateCode'], ':', cases,
          'сценариев, чтений Unknown11 нет, записей поля ребёнка:', field_write_cases)
    return result


if __name__ == '__main__':
    check()
