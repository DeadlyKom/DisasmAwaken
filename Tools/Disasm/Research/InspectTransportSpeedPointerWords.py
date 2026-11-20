"""Полные little-endian совпадения адресов Unknown03 в физическом STATIONF.

Документация: ../../../Docs/StationTransportTradeTables.md#словные-совпадения-в-полном-stationf
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT
from CheckShipCapacitySkimmerAlias import inspect_transport_literal_references


def scan(data, targets):
    return [(offset, int.from_bytes(data[offset:offset + 2], 'little'))
            for offset in range(len(data) - 1)
            if int.from_bytes(data[offset:offset + 2], 'little') in targets]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 4)
    data = disk[entry['offset']:entry['offset'] + entry['allocated_length']]
    assert data == (ROOT / (entry['path'] + '.sectors.bin')).read_bytes()
    targets = {0x9805 + 5 * index for index in range(11)}
    assert len(targets) == 11
    # Положительный контроль включает все искомые значения, в том числе пару на самом конце блока.
    fixture = b''.join(b'\x00' + address.to_bytes(2, 'little') for address in sorted(targets))
    expected = [(3 * index + 1, address) for index, address in enumerate(sorted(targets))]
    assert scan(fixture, targets) == expected
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    literal = inspect_transport_literal_references(flow, disk, manifest)
    rows = [row for group in flow if group['name'] in ('Station', 'StationBoot')
            for row in group['instructions'] if row['slot'] == 4]
    # Проверка владельцев обоих байтов каждого полного числового совпадения.
    matches = []
    for offset, address in scan(data, targets):
        covering = [row for row in rows if row['offset'] <= offset
                    and offset + 2 <= row['offset'] + len(bytes.fromhex(row['hex']))]
        assert len(covering) == 1
        row = covering[0]
        assert (offset, address, row['address'], row['operation']) == (
            0x1AD8, 0x9819, 0x782B, 'LD HL,#9819')
        assert offset == row['offset'] + 1
        following = next(item for item in rows if item['address'] == row['address'] + 3)
        assert following['operation'] == 'LD (#6320),HL'
        raw = bytes.fromhex(following['hex'])
        assert data[following['offset']:following['offset'] + len(raw)] == raw
        matches.append(dict(file_offset=offset, numeric_value=address,
            instruction_PC=row['address'], instruction=row['operation'],
            following_PC=following['address'], following_operation=following['operation'],
            role='packed_text_cursor_X_25_Y_152', actual_pointer_to_speed_field=False))
    assert len(matches) == 1
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        literal_inspection_helper_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckShipCapacitySkimmerAlias.py').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), slot=4,
        disk_offset=entry['offset'], physical_bytes_scanned=len(data),
        source_allocation_sha256=sha256(data).hexdigest(), searched_addresses=sorted(targets),
        positive_control_pairs=11, final_pair_at_end_checked=True,
        raw_word_matches=matches, matches_outside_registered_instructions=0,
        complete_LE_word_speed_pointers_found=False,
        registered_literal_inventory=literal,
        split_byte_computed_compressed_or_other_image_pointers_exhausted=False,
        other_consumers_global_nonuse_or_speed_units_proved=False,
        field_names_or_original_bytes_changed=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'TransportSpeedPointerWordsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, physical_bytes_scanned=len(data), raw_matches=len(matches),
                         complete_LE_word_speed_pointers_found=False)))


if __name__ == '__main__':
    inspect()
