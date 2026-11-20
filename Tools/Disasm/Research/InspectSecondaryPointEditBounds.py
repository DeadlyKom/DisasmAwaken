"""Условные адресные границы собственных изменений второго списка карты.

Документация: ../../../Docs/StoredPointEdits.md#границы-записи-и-сохранность-ограничителя-b
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    owners = json.loads((reports / 'Functions.json').read_bytes())
    paths = ('Source/Station/ToggleSecondaryMapPoint.asm',
             'Source/Station/RemoveFoundSecondaryPoint.asm',
             'Source/Station/ClearSecondaryMapPoints.asm')
    bodies = []
    # Проверка физических инструкций трёх тел и запись их собственных операций памяти.
    for path in paths:
        selected = [row for row in owners if row['region'] == 'Station' and row['path'] == path]
        assert len(selected) == 1
        owner = selected[0]
        rows = [row for group in flow if group['name'] == 'Station' for row in group['instructions']
                if row['slot'] == owner['slot'] and owner['offset'] <= row['offset'] < owner['end_offset']]
        assert rows
        for row in rows:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
        bodies.append(dict(path=path, source_sha256=sha256((ROOT / path).read_bytes()).hexdigest(),
                           start=rows[0]['address'], instructions=len(rows),
                           original_operations=[dict(PC=row['address'], operation=row['operation']) for row in rows]))
    operations = [[row['operation'] for row in body['original_operations']] for body in bodies]
    assert operations[0].count('LDDR') == 1 and operations[1].count('LDIR') == 1
    assert operations[0].count('LD (HL),E') == operations[0].count('LD (HL),D') == 2
    assert operations[0].count('LD (HL),A') == 1
    assert 'LD (HL),#FF' in operations[1] and 'LD (HL),#FF' in operations[2]
    assert 'CP #80' in operations[2]
    assert 'LD DE,#0005' in operations[0] and 'LD BC,#0005' in operations[0]
    assert 'LD BC,#0005' in operations[1] and 'LD BC,#FFFB' in operations[1]
    assert 'LD HL,#993D' in operations[2] and 'LD BC,#0005' in operations[2]
    base, physical_end = 0x993D, 0x996F
    assert physical_end - base == 10 * 5
    original_list = disk[entries[4]['offset'] + base - 0x6000:
                         entries[4]['offset'] + physical_end - 0x6000 + 1]
    assert original_list == bytes([0xFF]) * 50 + bytes([0x80])
    insertion, deletion, direct, clearing = [], [], [], []
    # Проверка всех согласованных геометрий прямой записи и сдвига вправо до найденной пустоты.
    for count in range(1, 11):
        end = base + count * 5
        for index in range(count):
            cursor = base + index * 5
            assert base <= cursor <= cursor + 4 < end <= physical_end
            direct.append(dict(end=end, destination_start=cursor, destination_end=cursor + 4))
            for hole_index in range(index + 1, count):
                hole = base + hole_index * 5
                insert = cursor + 5
                length = hole + 5 - insert
                assert length == hole - cursor and length > 0
                source, destination = (cursor, hole - 1), (insert, hole + 4)
                assert base <= source[0] <= source[1] < end
                assert base <= destination[0] <= destination[1] < end
                insertion.append(dict(end=end, cursor=cursor, hole=hole, length=length,
                                      source=source, destination=destination, selected_record=cursor))
            # Проверка удаления со сдвигом остатка влево и записи FF в первый байт последней записи.
            next_record = cursor + 5
            length = end - next_record
            assert length >= 0
            if length:
                source, destination = (next_record, end - 1), (cursor, end - 6)
                assert source[1] - source[0] + 1 == destination[1] - destination[0] + 1 == length
                assert base <= destination[0] <= destination[1] < end
            else:
                source = destination = None
            last = end - 5
            assert base <= last < end
            deletion.append(dict(end=end, removed=cursor, length=length, source=source,
                                 destination=destination, cleared_first_byte=last))
    # Проверка очистки до первого точного 80, который находится не дальше исходного физического конца.
    for count in range(11):
        end = base + 5 * count
        addresses = list(range(base, end, 5))
        assert all(base <= address < physical_end for address in addresses)
        clearing.append(dict(first_80=end, write_addresses=addresses))
    assert (len(direct), len(insertion), len(deletion), len(clearing)) == (55, 165, 55, 11)
    result = dict(passed=True, method='source_backed_conditional_address_interval_enumeration_without_CPU_execution',
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_list_sha256=sha256(original_list).hexdigest(), original_list_bytes_checked=51,
        bodies=bodies, base=base, physical_end=physical_end,
        direct_stores=direct, insertion_shifts=insertion, deletion_shifts=deletion, clearing=clearing,
        preconditions=['Cursor and found record select one of ten aligned physical slots',
                       'selected Hole precedes first 7F..FE and is one of the aligned slots',
                       'physical byte 996F remains 80 before operation',
                       'stack and other writers do not alias the list or its end'],
        maximum_own_list_write_address=physical_end - 1,
        own_edit_body_writes_preserve_physical_end_under_preconditions=True,
        count_at_most_ten_follows_if_end_is_preserved=True,
        complete_control_flow_symbolically_executed=False,
        graphics_refresh_and_other_callees_memory_effects_proved=False,
        all_cursor_writers_or_global_game_invariant_proved=False,
        CPU_execution=False, IRQ_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'SecondaryPointEditBoundsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, original_instructions=sum(body['instructions'] for body in bodies),
                         direct=len(direct), insertions=len(insertion), deletions=len(deletion), clears=len(clearing))))
    return result


def inspect_cursor_sources():
    """Прямые писатели курсора и исходные копии ограничителя B, без глобальной достижимости.

    Документация: ../../../Docs/StoredPointEdits.md#источники-курсора-и-условия-границы-b
    """
    import re
    inspect()
    reports = ROOT / 'Tools/Disasm/Reports'
    bounds_bytes = (reports / 'SecondaryPointEditBoundsInspection.json').read_bytes()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    functions = json.loads((reports / 'Functions.json').read_bytes())
    roles = {('StationBoot', 0x42AC): 'constant_993D', ('Station', 0x7C07): 'insertion_address_HL',
             ('Station', 0x7C6C): 'constant_993D', ('Station', 0x7D4C): 'found_DE_minus_three',
             ('Map', 0xCA18): 'backward_search_and_lower_clamp_only'}
    widths = dict(A=1, HL=2, DE=2, BC=2, SP=2, IX=2, IY=2)
    writers, checked = [], 0
    # Проверка всех абсолютных записей, включая перекрытие слова курсора с соседнего адреса.
    for group in json.loads(flow_bytes):
        rows = group['instructions']
        for index, row in enumerate(rows):
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked += 1
            match = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)', row['operation'])
            if not match or not {0x6309, 0x630A}.intersection(
                    (int(match[1], 16) + delta) & 65535 for delta in range(widths[match[2]])):
                continue
            key = group['name'], row['address']
            assert key in roles and int(match[1], 16) == 0x6309 and widths[match[2]] == 2
            owners = [owner for owner in functions if owner['region'] == group['name']
                      and owner['slot'] == row['slot'] and owner['offset'] <= row['offset'] < owner['end_offset']]
            assert len(owners) == 1
            preceding = [item['operation'] for item in rows[max(0, index - 3):index]]
            if roles[key] == 'constant_993D':
                assert preceding[-1] == 'LD HL,#993D'
            elif roles[key] == 'found_DE_minus_three':
                assert preceding == ['DEC DE'] * 3
            path = owners[0]['path']
            writers.append(dict(region=key[0], PC=key[1], operation=row['operation'], slot=row['slot'],
                file_offset=row['offset'], path=path, source_sha256=sha256((ROOT / path).read_bytes()).hexdigest(),
                role=roles[key], preceding_operations=preceding))
    assert {(row['region'], row['PC']) for row in writers} == set(roles)
    # Проверка сохранённого физического конца во всех исходных копиях состояния.
    ends = []
    for slot in (4, 11, 12, 13, 14, 15, 16, 17):
        offset = 0x396F if slot == 4 else 0x3CF1 if slot == 17 else 0x134
        value = disk[entries[slot]['offset'] + offset]
        assert value == (0 if slot == 15 else 0x80)
        ends.append(dict(slot=slot, file_offset=offset, value=value, expected_end_80=value == 0x80))
    result = dict(passed=True, method='original_absolute_cursor_store_inventory_and_end_copy_values',
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        edit_bounds_report_sha256=sha256(bounds_bytes).hexdigest(), original_instructions_checked=checked,
        cursor_word_address=0x6309, absolute_writers=writers, original_end_copies=ends,
        original_SAVE5_does_not_satisfy_end_80_precondition=True,
        reverse_cursor_bound_requires_no_16bit_wrap=True,
        reverse_search_upper_bound_not_present=True,
        search_and_insertion_roles_require_valid_list_and_aligned_cursor=True,
        indirect_block_stack_and_other_loaded_context_writers_exhausted=False,
        global_cursor_or_list_capacity_invariant_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'SecondaryPointCursorSourcesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, instructions=checked, cursor_writers=len(writers),
                         original_end_copies=len(ends), SAVE5_end=0)))
    return result


if __name__ == '__main__':
    inspect()
