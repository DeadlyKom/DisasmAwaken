"""Диапазоны двух удаляющих LDIR и сохранность связанных индексов.

Документация: ../../../Docs/MoveDrawItem.md#удаляющие-сдвиги-и-связанные-индексы
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT
from InspectRebuildBlockIndexWrites import physical


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    inputs = {}

    def read(name):
        raw = (reports / name).read_bytes()
        inputs[name] = sha256(raw).hexdigest()
        return json.loads(raw)

    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow = read('ControlFlow.json')
    owners = read('Functions.json')
    binding = read('StationBootBoundItemIndicesVerification.json')
    previous = read('RebuildBlockIndexWritesInspection.json')
    assert previous['passed'] and previous['input_report_sha256']['ControlFlow.json'] == inputs['ControlFlow.json']
    code = {row['address']: row for group in flow if group['name'] == 'Station' for row in group['instructions']}
    sources = []
    # Проверка физических инструкций обеих процедур, включая линейные подготовки источника и назначения.
    for name in ('MoveItemToTail', 'RemoveItemDraw'):
        path = f'Source/Station/{name}.asm'
        selected = [row for row in owners if row['region'] == 'Station' and row['path'] == path]
        assert len(selected) == 1
        owner = selected[0]
        rows = [row for row in code.values() if row['slot'] == owner['slot']
                and owner['offset'] <= row['offset'] < owner['end_offset']]
        for row in rows:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
        sources.append(dict(path=path, sha256=sha256((ROOT / path).read_bytes()).hexdigest(),
                            original_instructions_checked=len(rows)))
    expected = {
        0xBE3B: 'LD HL,(#9CA6)', 0xBE3F: 'INC HL', 0xBE45: 'INC HL',
        0xBE57: 'LD D,H', 0xBE58: 'LD E,L', 0xBE59: 'DEC DE', 0xBE5A: 'DEC DE',
        0xBE5B: 'LD BC,#0080', 0xBE5E: 'LDIR',
        0xCB21: 'LD IX,(#9CA6)', 0xCB35: 'INC IX', 0xCB37: 'INC IX',
        0xCB3E: 'PUSH IX', 0xCB40: 'POP DE', 0xCB41: 'LD H,D', 0xCB42: 'LD L,E',
        0xCB43: 'DEC DE', 0xCB44: 'DEC DE', 0xCB45: 'LD BC,#0080', 0xCB48: 'LDIR',
    }
    for pc, operation in expected.items():
        assert code[pc]['operation'] == operation
    fields = {physical(item['operand'] + byte, 0)
              for item in binding['bound_draw_handlers'] for byte in (0, 1)}
    assert len(fields) == 92
    assert all(0x4000 <= item['operand'] < 0xBFFF for item in binding['bound_draw_handlers'])
    head, geometries = 0xF3DE, 0
    destinations = set()
    max_read = max_write = head
    # Проверка каждого найденного места, включая последний указатель перед ограничителем.
    for count in range(1, 64):
        for position in range(count):
            destination = head + 2 * position
            source = destination + 2
            destinations.update(range(destination, destination + 128))
            max_read = max(max_read, source + 127)
            max_write = max(max_write, destination + 127)
            geometries += 1
    assert geometries == 2016 and (max_read, max_write) == (0xF4DB, 0xF4D9)
    profiles = []
    for upper in range(8):
        hits = sorted(address for address in destinations if physical(address, upper) in fields)
        profiles.append(dict(upper_bank=upper, overlapping_destinations=hits))
    assert not profiles[0]['overlapping_destinations']
    assert [p['upper_bank'] for p in profiles if p['overlapping_destinations']] == [5]
    assert profiles[5]['overlapping_destinations'] == [0xF493, 0xF494]
    sites = (0xBE5E, 0xCB48)
    remaining = [row for row in previous['remaining_block_sites'] if row['PC'] not in sites]
    assert len(remaining) == 3 and {row['function'] for row in remaining} == {'UnpackResource'}
    result = dict(passed=True, method='original_instruction_backed_conditional_interval_analysis',
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        physical_helper_sha256=sha256((ROOT / 'Tools/Disasm/Research/InspectRebuildBlockIndexWrites.py').read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], input_report_sha256=inputs, checked_sources=sources,
        newly_covered_block_sites=list(sites), geometries_per_LDIR=geometries,
        required_head_operand=head, required_upper_bank=0, list_length_domain=[0, 63],
        destination_envelope=[head, max_write], maximum_source_address=max_read,
        physical_alias_profiles=profiles, arbitrary_upper_bank_disjointness=False,
        bound_index_bytes=len(fields), no_index_overlap_under_preconditions=True,
        preconditions=['HeadOperand stays F3DE', 'upper bank stays 0 during transfer',
                       'aligned list has at most 63 handlers and a high-byte-1 terminator',
                       'search reaches the selected aligned entry without external list changes'],
        only_two_block_writes_excluded=True, append_stores_and_stack_or_callees_excluded=False,
        all_normal_callers_or_global_list_invariant_proved=False, new_CPU_execution=False,
        covered_block_sites_under_stated_conditions=previous['covered_block_sites_under_stated_conditions'] + 2,
        remaining_block_sites=remaining, whole_station_list_invariant_or_tail_unused_proved=False,
        assembly_executed=False, native_execution=False)
    (reports / 'ListShiftBoundIndicesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, geometries_per_LDIR=geometries,
                         remaining_block_sites=len(remaining))))


if __name__ == '__main__':
    inspect()
