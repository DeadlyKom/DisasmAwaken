"""Побайтовая связь DATAS с ACTION и фактическая граница чтения TR-DOS.

Документация: ../../../Docs/DatasMirror.md#копии-открытых-полей-action
"""
from collections import Counter
import hashlib
import json
import re

from CheckIntro import ROOT


def direct_trdos_branches(original, entries, flows):
    direct = re.compile(rb'[\xC3\xCD\xC2\xCA\xD2\xDA\xE2\xEA\xF2\xFA\xC4\xCC\xD4\xDC\xE4\xEC\xF4\xFC]\x13\x3D')
    entry_by_slot = {row['slot']: row for row in entries}
    known = {}
    for region in flows:
        for instruction in region['instructions']:
            if not direct.fullmatch(bytes.fromhex(instruction['hex'])):
                continue
            entry = entry_by_slot[instruction['slot']]
            offset = entry['offset'] + instruction['offset']
            assert not entry['deleted'] and offset not in known
            known[offset] = dict(disk_offset=offset, slot=entry['slot'], file_offset=instruction['offset'],
                                 runtime_address=instruction['address'], region=region['name'],
                                 operation=instruction['operation'])
    active, deleted, outside_catalogue = [], [], []
    for match in direct.finditer(original):
        offset = match.start()
        containing = [row for row in entries
                      if row['offset'] <= offset < row['offset'] + row['allocated_length']]
        if any(not row['deleted'] for row in containing):
            assert offset in known and len(containing) == 1, (offset, containing)
            active.append(known[offset])
        elif containing:
            deleted.append(dict(disk_offset=offset, slots=[row['slot'] for row in containing],
                                hex=match.group().hex()))
        else:
            outside_catalogue.append(dict(disk_offset=offset, hex=match.group().hex()))
    assert len(active) == len(known) == 28
    assert [row['disk_offset'] for row in deleted] == [0x1051, 0x3847]
    assert [row['disk_offset'] for row in outside_catalogue] == [
        0x8752F, 0x8B783, 0x8B798, 0x8B7BA, 0x8BA28, 0x8C38C, 0x8C70F, 0x8C74E]
    return dict(active=active, deleted=deleted, outside_catalogue=outside_catalogue,
                indirect_and_computed_targets_covered=False)


def order_sector_sources(original, entries, flights):
    locations = {}
    for name, slot, file_offset in (('station', 4, 0x38C6), ('action', 17, 0x3C48), ('datas', 18, 0x1048)):
        entry = entries[slot]
        disk_offset = entry['offset'] + file_offset
        first, last = disk_offset // 256, (disk_offset + 63) // 256
        sectors = [[index // 16, index % 16 + 1] for index in range(first, last + 1)]
        records = original[disk_offset:disk_offset + 64]
        locations[name] = dict(slot=slot, file_offset=file_offset, disk_offset=disk_offset,
                               track_and_controller_sectors=sectors, records_hex=records.hex())
    station = bytes.fromhex(locations['station']['records_hex'])
    action = bytes.fromhex(locations['action']['records_hex'])
    assert action.hex() == locations['datas']['records_hex']
    assert station[:48] == action[:48] and station[48:] != action[48:]

    observed = []
    for flight in flights:
        restored = bytes.fromhex(flight['transferred_news_and_orders'])[7:]
        expected = bytearray(station)
        prepared_offsets = []
        if flight['transferred_unknown_markers_injected']:
            for offset, value in zip(flight['transferred_unknown_probe_offsets'],
                                     bytes.fromhex(flight['transferred_unknown_probe_bytes']), strict=True):
                if 0x8B <= offset < 0x8B + len(expected):
                    expected[offset - 0x8B] = value
                    prepared_offsets.append(offset - 0x8B)
        assert restored == expected
        first = flight['next_file_sector_after_action']
        location = locations['datas']
        assert first not in location['track_and_controller_sectors']
        assert (first[0] * 16 + first[1] - 1) * 256 + 256 <= location['disk_offset']
        observed.append(dict(station_records_restored=restored.hex(), prepared_table_offsets=prepared_offsets,
                             following_sector=first,
                             scratch_destination=flight['next_file_sector_scratch_address']))
    return dict(locations=locations, observed_profiles=observed, bytes_per_table=64,
                fourth_record_identifies_station_transfer=True,
                observed_following_sector_does_not_cover_datas_order=True)


def check_field_copies(reports, entries, data, disk_hash, map_hash):
    """Отличить байты копии DATAS от экземпляров ACTION по исходному слоту и смещению."""
    fields_bytes = (reports / 'OpenFieldReferencesInspection.json').read_bytes()
    inventory = json.loads(fields_bytes)
    assert inventory['original_storage']['original_sha256'] == disk_hash
    assert inventory['original_storage']['source_map_sha256'] == map_hash
    start = entries[18]['offset']
    copied, offsets = {}, set()
    for row in inventory['fields']:
        name = row['structure'] + '.' + row['field']
        for item in row['disk_instances']:
            if item['slot'] != 17:
                continue
            first = item['file_offset'] - 0x2C00
            end = first + item['width']
            if end <= 0 or first >= len(data):
                continue
            assert 0 <= first < end <= len(data)
            assert entries[17]['offset'] + item['file_offset'] == item['disk_offset']
            assert data[first:end] == bytes.fromhex(item['original_hex'])
            assert offsets.isdisjoint(range(first, end))
            offsets.update(range(first, end))
            copied.setdefault(name, []).append(first)
    # Контроль прежних 36 копий пропусков узлов вне счётчика открытых полей.
    gaps = [0x300 + 14*i + j for i in range(18) for j in (1, 2)]
    assert offsets.isdisjoint(gaps) and all(data[pos] == 0 for pos in gaps)
    # Отдельная проверка Layout и девяти кодов карты, в том числе перекрывающегося ключа.
    assert 0x10F2 not in offsets and data[0x10F2] == 0x22
    assert 0x3CF2 - 0x2C00 == 0x10F2
    assert [copied[f'FMapMarkerCodes.Unknown{index:02d}'] for index in range(2, 11)] == [
        [address] for address in range(0x1127, 0x1130)]
    # Сравнение с фактическими секторами сохранённых профилей чтения файлов.
    coverage_bytes = (reports / 'LoadFileRangeCoverageInspection.json').read_bytes()
    coverage = json.loads(coverage_bytes)
    assert coverage['passed'] and coverage['original_disk_sha256'] == disk_hash
    assert not coverage['missing_registered_contexts']
    routes = coverage['open_storage_routes']
    assert routes['report_sha256']['OpenFieldReferencesInspection'] == hashlib.sha256(fields_bytes).hexdigest()
    direct_bytes = (reports / 'BankDirectSectorDomainsInspection.json').read_bytes()
    assert routes['report_sha256']['BankDirectSectorDomainsInspection'] == hashlib.sha256(direct_bytes).hexdigest()
    direct = json.loads(direct_bytes)['known_sector_ranges']
    assert len(direct) == routes['direct_requests']
    assert all(row['end_exclusive'] <= start or start + entries[18]['allocated_length'] <= row['start']
               for row in direct)
    for stem, digest in coverage['ROM_report_sha256'].items():
        assert hashlib.sha256((reports / (stem + '.json')).read_bytes()).hexdigest() == digest
    overlaps = []
    for context in coverage['contexts']:
        lo = max(0, context['disk_start'] - start)
        hi = min(len(data), context['disk_end_exclusive'] - start)
        if lo < hi:
            assert context['slot'] == 17 and context['mode'] == 0
            assert context['extra_sector_after_allocation'] and (lo, hi) == (0, 256)
            assert offsets.isdisjoint(range(lo, hi))
            overlaps.append(dict(phase=context['phase'], PC=context['context_PC'],
                                 first=lo, end_exclusive=hi))
    assert sorted((item['phase'], item['PC']) for item in overlaps) == [
        ('Action', 0x4231), ('StationExit', 0x4233)]
    return dict(field_report_sha256=hashlib.sha256(fields_bytes).hexdigest(),
                coverage_report_sha256=hashlib.sha256(coverage_bytes).hexdigest(),
                DATAS_disk_start=start, DATAS_offsets_by_field=copied, queue_gap_control=gaps,
                layout_control=dict(action_offset=0x3CF2, datas_offset=0x10F2, value=data[0x10F2]),
                fields=len(copied), instances=sum(map(len, copied.values())),
                bytes=len(offsets), first_offset=min(offsets), last_offset=max(offsets),
                registered_contexts=len(coverage['contexts']), DATAS_reads=overlaps,
                direct_ranges_disjoint_from_entire_allocation=len(direct),
                registered_LoadFile_reads_of_field_copies=0, runtime_field_usage_proved=False)


def main():
    base = ROOT / 'Tools/Disasm'
    action = (base / 'Extracted/Active/17_ACTION.C.bin').read_bytes()
    data = (base / 'Extracted/Active/18_DATAS.C.bin').read_bytes()
    assert len(data) == 0x1C2D and data == action[0x2C00:0x482D]
    original = (base / 'Disk/original.trd').read_bytes()
    disk_hash = hashlib.sha256(original).hexdigest()
    manifest = json.loads((base / 'Disk/Manifest.json').read_bytes())
    entries = {row['slot']: row for row in manifest['entries']}
    assert disk_hash == manifest['sha256']
    datas = entries[18]
    assert original[entries[17]['offset']:entries[17]['offset'] + entries[17]['length']] == action
    assert len(data) == datas['length'] and entries[17]['offset'] + len(action) == datas['offset']
    assert original[datas['offset']:datas['offset'] + len(data)] == data
    key = b'DATAS   C'
    catalogue_address = datas['slot'] * 16
    assert original.find(key) == original.rfind(key) == catalogue_address
    flows = json.loads((base / 'Reports/ControlFlow.json').read_bytes())
    direct_calls = direct_trdos_branches(original, manifest['entries'], flows)
    first_sector = [datas['first_track'], datas['first_sector'] + 1]
    boot = json.loads((base / 'Reports/BootBankFileReadsVerification.json').read_bytes())
    assert boot['passed'] and boot['disk_sha256'] == disk_hash
    flights = [profile['flight_transition'] for profile in boot['intro_transitions']]
    assert len(flights) == 2
    for flight in flights:
        assert not flight['trdos_calls_substituted']
        assert flight['next_file_sector_after_action'] == first_sector
        assert flight['next_file_sector_scratch_address'] == 0x5D25
        assert flight['hyperjump']['data_sectors'] == flight['outbound_data_sectors']
    map_bytes = (base / 'Reports/SourceMap.json').read_bytes()
    map_hash = hashlib.sha256(map_bytes).hexdigest()
    source_map = json.loads(map_bytes)
    # Обе части DATAS сверяем отдельно, суффикс секторов не входит в копию ACTION.
    parts = sorted((row for row in source_map if row['slot'] == 18), key=lambda row: row['offset'])
    assert [(row['offset'], row['length']) for row in parts] == [(0, len(data)), (len(data), 211)]
    for row in parts:
        begin = datas['offset'] + row['offset']
        raw = original[begin:begin + row['length']]
        assert raw == (ROOT / row['path']).read_bytes() and hashlib.sha256(raw).hexdigest() == row['sha256']
    copies = check_field_copies(base / 'Reports', entries, data, disk_hash, map_hash)
    spans = []
    for item in source_map:
        if item['slot'] != 17:
            continue
        start, end = max(item['offset'], 0x2C00), min(item['offset'] + item['length'], 0x482D)
        if start < end:
            assert data[start - 0x2C00:end - 0x2C00] == action[start:end]
            spans.append(dict(datas_offset=start - 0x2C00, length=end - start, action_offset=start,
                              action_kind=item['kind'], action_path=item['path']))
    spans.sort(key=lambda row: row['datas_offset'])
    assert spans[0]['datas_offset'] == 0 and sum(row['length'] for row in spans) == len(data)
    assert all(a['datas_offset'] + a['length'] == b['datas_offset'] for a, b in zip(spans, spans[1:]))
    # Сектор, который TR-DOS дочитывает после ACTION, содержит ровно чётную страницу масок.
    first_page = [row for row in spans if row['datas_offset'] < 256]
    assert [(row['datas_offset'], row['length'], row['action_path']) for row in first_page] == [
        (phase * 32 + half * 16 + delta, length, f'Source/Action/Data/{directory}/Even{side}{phase}.asm')
        for phase in range(8) for half, side in enumerate(('Left', 'Right'))
        for delta, length, directory in ((0, 10, 'PolygonMasks'), (10, 6, 'PolygonExtraMasks'))]
    bytes_by_kind = Counter()
    for row in spans:
        bytes_by_kind[row['action_kind']] += row['length']
    result = dict(passed=True, total_cases=1, exact_bytes=len(data), action_runtime_start=0x8C00,
                  action_runtime_end_exclusive=0xA82D, sha256=hashlib.sha256(data).hexdigest(),
                  original_disk_sha256=disk_hash, bytes_by_action_kind=dict(bytes_by_kind),
                  source_map_sha256=map_hash, open_field_copies=copies,
                  literal_file_key_offsets=[catalogue_address],
                  direct_trdos_branch_patterns=direct_calls,
                  order_sector_sources=order_sector_sources(original, entries, flights),
                  first_sector_read=dict(track=first_sector[0], sector=first_sector[1], length=256,
                                         scratch=0x5D25, flight_profiles=len(flights),
                                         action_load_and_reload=True, even_mask_fragments=len(first_page)),
                  disk_copy_load_path_proved=False, source_spans=spans, assembly_executed=False)
    (base / 'Reports/DatasMirrorVerification.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in result.items() if k not in ('source_spans', 'direct_trdos_branch_patterns', 'open_field_copies')},
                     indent=2))


if __name__ == '__main__':
    main()
