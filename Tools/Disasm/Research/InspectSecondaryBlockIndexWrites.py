"""Условные диапазоны сдвигов списка B и связанные индексы интерфейса.

Документация: ../../../Docs/MoveDrawItem.md#сдвиги-вторичного-списка-карты
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    inputs = {}

    def read(name):
        raw = (reports / name).read_bytes()
        inputs[name] = sha256(raw).hexdigest()
        return json.loads(raw)

    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow = read('ControlFlow.json')
    bounds = read('SecondaryPointEditBoundsInspection.json')
    binding = read('StationBootBoundItemIndicesVerification.json')
    previous = read('PointerBlockIndexWritesVerification.json')
    assert bounds['passed'] and previous['passed']
    assert bounds['control_flow_sha256'] == previous['control_flow_sha256'] == inputs['ControlFlow.json']
    assert bounds['original_disk_sha256'] == previous['original_disk_sha256'] == manifest['sha256']
    code = {row['address']: row for group in flow if group['name'] == 'Station'
            for row in group['instructions']}
    bodies = bounds['bodies'][:2]
    instruction_count = 0
    # Проверка исходных команд двух тел и актуальности их текстовых исходников.
    for body in bodies:
        assert sha256((ROOT / body['path']).read_bytes()).hexdigest() == body['source_sha256']
        for operation in body['original_operations']:
            row = code[operation['PC']]
            assert row['operation'] == operation['operation']
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            instruction_count += 1
    assert code[0x7C00]['operation'] == 'LDDR' and code[0x7C42]['operation'] == 'LDIR'
    fields = {item['operand'] + byte for item in binding['bound_draw_handlers'] for byte in (0, 1)}
    assert len(fields) == 92
    assert all(0x4000 <= address < 0xC000 for address in fields)
    base, end = bounds['base'], bounds['physical_end']
    assert (base, end) == (0x993D, 0x996F)
    assert not fields.intersection(range(base, end))
    # Проверка длины и концов каждого консервативного диапазона переноса вправо.
    insertion_cases = 0
    for row in bounds['insertion_shifts']:
        cursor, hole, limit = row['cursor'], row['hole'], row['end']
        assert base <= cursor < hole < limit <= end
        assert (cursor - base) % 5 == (hole - base) % 5 == (limit - base) % 5 == 0
        assert row['length'] == hole - cursor
        assert row['source'] == [cursor, hole - 1]
        assert row['destination'] == [cursor + 5, hole + 4]
        assert not fields.intersection(range(cursor + 5, hole + 5))
        insertion_cases += 1
    # Проверка положительных переносов влево и ветвей удаления без LDIR.
    deletion_cases = zero_length_bypasses = 0
    for row in bounds['deletion_shifts']:
        removed, limit = row['removed'], row['end']
        assert base <= removed < limit <= end
        assert (removed - base) % 5 == (limit - base) % 5 == 0
        assert row['length'] == limit - removed - 5
        if row['length']:
            assert row['source'] == [removed + 5, limit - 1]
            assert row['destination'] == [removed, limit - 6]
            assert not fields.intersection(range(removed, limit - 5))
            deletion_cases += 1
        else:
            assert row['source'] is None and row['destination'] is None
            zero_length_bypasses += 1
    assert (insertion_cases, deletion_cases, zero_length_bypasses) == (165, 45, 10)
    covered = (0x7C00, 0x7C42)
    assert {row['PC'] for row in previous['remaining_block_sites']}.issuperset(covered)
    remaining = [row for row in previous['remaining_block_sites'] if row['PC'] not in covered]
    assert len(remaining) == 11
    result = dict(passed=True, method='source_backed_conditional_interval_comparison_without_CPU_execution',
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], input_report_sha256=inputs,
        original_instructions_checked=instruction_count,
        checked_source_paths=[body['path'] for body in bodies],
        newly_covered_block_sites=list(covered), insertion_intervals=insertion_cases,
        deletion_positive_intervals=deletion_cases, deletion_zero_length_bypasses=zero_length_bypasses,
        insertion_intervals_include_unreached_adjacent_holes=True,
        list_destination_envelope=[base, end - 1], bound_index_bytes=len(fields),
        destination_bank=2, destination_and_indices_are_fixed_RAM=True,
        upper_window_page_does_not_change_physical_disjointness=True,
        no_bound_index_overlap_under_preconditions=True,
        preconditions=bounds['preconditions'],
        own_block_transfers_only=True, other_callee_and_stack_writes_excluded=False,
        all_cursor_writers_or_global_game_invariant_proved=False,
        covered_block_sites_under_stated_conditions=previous['covered_block_sites_under_stated_conditions'] + 2,
        remaining_block_sites=remaining,
        whole_station_list_invariant_or_tail_unused_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'SecondaryBlockIndexWritesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, insertion_intervals=insertion_cases,
                         deletion_positive_intervals=deletion_cases,
                         remaining_block_sites=len(remaining))))


if __name__ == '__main__':
    inspect()
