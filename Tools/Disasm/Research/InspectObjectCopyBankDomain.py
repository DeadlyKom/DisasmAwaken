"""Физические банки обращений CopyObjectData при исходном переключателе страниц.

Документация: ../../../Docs/UnclassifiedRanges.md#copyobjectdata-и-банк-диапазона
"""
from collections import deque
from hashlib import sha256
import json
from pathlib import Path
from CheckIntro import ROOT


def physical_bank(address, selected):
    if address < 0x4000:
        return None
    if address < 0x8000:
        return 5
    if address < 0xC000:
        return 2
    return selected


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    code = {r['address']: r for g in flow if g['name'] == 'Action'
            for r in g['instructions'] if 0xAAE2 <= r['address'] < 0xAB23}
    expected = ('LD H,#9E|LD A,(HL)|INC L|LD H,(HL)|LD L,A|LD A,#14|'
        'CALL #AB1B|LD DE,#9F1C|LDI|LDI|LD A,(HL)|OR A|JR Z,#AB03|'
        'LDI|LDI|LDI|LDI|JP #AAF4|LDI|LD A,(HL)|AND #0F|JR Z,#AB13|'
        'INC A|LD C,A|LD B,#00|LDIR|JP #AB05|LDI|LD A,#10|CALL #AB1B|RET|'
        'PUSH BC|LD BC,#7FFD|OUT (C),A|POP BC|RET').split('|')
    assert [r['operation'] for _, r in sorted(code.items())] == expected
    expected_hex = ('269e 7e 2c 66 6f 3e14 cd1bab 111c9f eda0 eda0 7e b7 280b '
        'eda0 eda0 eda0 eda0 c3f4aa eda0 7e e60f 2809 3c 4f 0600 edb0 c305ab '
        'eda0 3e10 cd1bab c9 c5 01fd7f ed79 c1 c9').split()
    assert [r['hex'].lower() for _, r in sorted(code.items())] == expected_hex
    cursor = 0xAAE2
    # Сверка непрерывного тела и переключателя с физическими байтами исходного TRD.
    for pc, row in sorted(code.items()):
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert pc == cursor and row['slot'] == 17 and row['offset'] == pc-0x6000
        assert disk[offset:offset+len(raw)] == raw
        assert physical_bank(pc, 0) == physical_bank(pc, 4) == 2
        cursor += len(raw)
    assert cursor == 0xAB23 and len(code) == 36

    # Обход обеих ветвей без предположения о значениях, чётности и длине потока.
    pending = deque([(0xAAE2, 0, None)])
    visited = set()
    accesses = {}
    calls = {}
    exits = []
    while pending:
        pc, bank, accumulator = pending.popleft()
        state = (pc, bank, accumulator)
        if state in visited:
            continue
        visited.add(state)
        row = code[pc]
        operation = row['operation']
        next_pc = pc + len(bytes.fromhex(row['hex']))
        if operation.startswith('LD A,#'):
            accumulator = int(operation[6:], 16)
        elif operation == 'CALL #AB1B':
            # Тело селектора сверено выше, его единственный OUT имеет порт #7FFD.
            assert accumulator in (0x14, 0x10)
            bank = accumulator & 7
            calls[pc] = dict(value=accumulator, selected_bank=bank)
        elif operation in ('LD A,(HL)', 'AND #0F', 'INC A'):
            accumulator = None
        if operation in ('LD A,(HL)', 'LD H,(HL)', 'LDI', 'LDIR'):
            if pc in (0xAAE4, 0xAAE6):
                domain = [physical_bank(address, bank) for address in range(0x9E00, 0x9F00)]
                assert set(domain) == {2}
                accesses[pc] = dict(kind='pointer_table_read', CPU_range_end_exclusive=[0x9E00, 0x9F00],
                                    possible_physical_RAM_banks=[2])
            else:
                assert bank == 4
                # Даже адреса вне нормальной длины потока не отображаются в физический банк 0.
                domain = {physical_bank(address, bank) for address in range(65536)}
                assert domain == {None, 2, 4, 5}
                accesses[pc] = dict(kind='stream_read_and_optional_copy', selected_bank=bank,
                                    arbitrary_HL_DE=True, possible_physical_RAM_banks=[2, 4, 5], ROM_possible=True)
        if operation == 'RET':
            assert pc == 0xAB1A and bank == 0
            exits.append(pc)
        elif operation.startswith('JP #'):
            pending.append((int(operation[4:], 16), bank, accumulator))
        elif operation.startswith('JR Z,#'):
            pending.extend([(int(operation[6:], 16), bank, accumulator), (next_pc, bank, accumulator)])
        else:
            pending.append((next_pc, bank, accumulator))
    assert {pc for pc, _, _ in visited} == {pc for pc in code if pc < 0xAB1B}
    assert set(calls) == {0xAAEA, 0xAB17} and set(exits) == {0xAB1A}
    assert len(accesses) == 13
    # Стек вызовов и селектора должен целиком оставаться в фиксированной RAM.
    for entry_sp in range(0x4004, 0xBFFF):
        assert all(physical_bank(address, 0) in (2, 5) and physical_bank(address, 4) in (2, 5)
                   for address in range(entry_sp-4, entry_sp+2))
    # Положительный контроль отличает физический банк от одного числового адреса CPU.
    assert physical_bank(0xFA61, 4) == 4 and physical_bank(0xFA61, 0) == 0
    return dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), original_instructions_checked=len(code),
        abstract_control_states=len(visited), calls=calls, accesses=accesses,
        excluded_physical_bank=0, excluded_CPU_range_end_exclusive=[0xFA61, 0xFD01],
        entry_SP_inclusive=[0x4004, 0xBFFE], stack_depth_below_entry_SP=4,
        assumptions=['entry #AAE2 with bank 0 selected and #7FFD paging unlocked',
            'original instructions, control flow and saved stack frame preserved',
            'no interrupt or external paging change during the procedure',
            'stack frame in fixed RAM, disjoint from mutable data and executed code'],
        even_index_or_bounded_stream_required=False, stream_termination_proved=False,
        existing_bank_2_ReuseByte_alias_examples_remain_valid=True,
        global_unusedness_proved=False, CPU_executed=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/ObjectCopyBankDomainInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(passed=result['passed'], instructions=result['original_instructions_checked'],
                         accesses=len(result['accesses']), excluded_bank=0)))
