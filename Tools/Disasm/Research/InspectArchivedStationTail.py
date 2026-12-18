"""Поиск машинных копий предшествующего хвосту блока STATIONF.

Документация: ../../../Docs/UnclassifiedRanges.md#машинные-копии-границы-хвоста-stationf
"""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from zipfile import ZipFile

from CheckMissionOfferArchivePresence import find_all, iter_packed_streams
from CheckStationFlightCycle import DISK, ENTRIES, ROOT, payload


def match_layout(data, anchors):
    groups = defaultdict(list)
    for offset, pattern in anchors:
        for result in find_all(data, pattern):
            groups[result - offset].append(offset)
    return [dict(base=base, matched_file_offsets=offsets)
            for base, offsets in sorted(groups.items()) if len(offsets) >= 2]


def match_item_geometry(data, geometries):
    # Поля геометрии совпадают по фазе шага, порядок отдельных элементов свободен.
    addresses = defaultdict(list)
    for index, pattern in enumerate(geometries):
        for offset in find_all(data,pattern):
            if 8<=offset<=len(data)-8:
                addresses[offset%16].append((offset-8,index))
    matches = []
    for phase in sorted(addresses):
        rows = sorted(addresses[phase])
        counts = Counter()
        left = 0
        best = None
        for address,index in rows:
            counts[index] += 1
            while address-rows[left][0]>=55*16:
                _,removed = rows[left]
                counts[removed] -= 1
                if not counts[removed]:del counts[removed]
                left += 1
            if len(counts)>=8 and (best is None or len(counts)>len(best['matched_current_indices'])):
                best = dict(first_record=rows[left][0],last_record=address,
                            matched_current_indices=sorted(counts))
        if best is not None:matches.append(best)
    return matches


def match_streams(image, anchors, geometries):
    streams = list(iter_packed_streams(image))
    hits = []
    for offset, codec, data in streams:
        matches = match_layout(data, anchors)
        geometry_matches = match_item_geometry(data,geometries)
        if matches or geometry_matches:
            hits.append(dict(offset=offset, codec=codec, matches=matches,geometry_matches=geometry_matches))
    return len(streams), hits


def inspect():
    station = payload(4)
    end = len(station.rstrip(b'\0'))
    assert len(station) == 0xA000 and end == 0x93F4
    offsets = range(0x8E00, end - 23, 24)
    anchors = [(offset, station[offset:offset + 24]) for offset in offsets
               if sum(bool(byte) for byte in station[offset:offset + 24]) >= 12]
    assert len(anchors) >= 60 and len({pattern for _, pattern in anchors}) == len(anchors)
    geometry_base = 0x90FD
    geometries = [station[geometry_base+16*i+8:geometry_base+16*i+12] for i in range(46)]
    assert len(set(geometries))==46 and station[geometry_base+46*16]==0x80
    # Обратный порядок прямоугольников, остальная запись заменена, между двумя рядами вставлена новая запись.
    synthetic = b'\xFF'*7+b''.join(b'\xFF'*16 if i==4 else b'\xFF'*8+geometries[index]+b'\xFF'*4
        for i,index in enumerate((7,6,5,4,None,3,2,1,0)))
    geometry_control = match_item_geometry(synthetic,geometries)
    assert geometry_control==[dict(first_record=7,last_record=7+8*16,matched_current_indices=list(range(8)))]
    assert not match_item_geometry(synthetic[:-16],geometries)

    # Контроль со сдвигом и испорченным якорем проверяет поиск отличающейся копии.
    shifted = bytearray(b'\xFF' * 13 + station[anchors[0][0]:])
    shifted[13] ^= 0xFF
    control = match_layout(shifted, anchors)
    assert control == [dict(base=13 - anchors[0][0],
                            matched_file_offsets=[offset for offset, _ in anchors[1:]])]
    assert match_layout(DISK, anchors) == [dict(base=ENTRIES[4]['offset'],
                                               matched_file_offsets=[a for a, _ in anchors])]
    original_geometry = match_item_geometry(DISK,geometries)
    assert original_geometry==[dict(first_record=ENTRIES[4]['offset']+geometry_base,
        last_record=ENTRIES[4]['offset']+geometry_base+45*16,matched_current_indices=list(range(46)))]
    original_streams, original_packed_matches = match_streams(DISK, anchors, geometries)
    assert not original_packed_matches

    directory = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    manifest = json.loads((directory / 'Manifest.json').read_bytes())
    scans = []
    for release in manifest['archives']:
        archive = ROOT / release['path']
        assert sha256(archive.read_bytes()).hexdigest() == release['sha256']
        with ZipFile(archive) as bundle:
            for member in release['members']:
                name = member['name']
                if not name.lower().endswith(('.trd', '.scl')):
                    continue
                image = bundle.read(name)
                assert sha256(image).hexdigest() == member['sha256']
                raw_matches = match_layout(image, anchors)
                geometry_matches = match_item_geometry(image,geometries)
                stream_count, packed_matches = match_streams(image, anchors, geometries)
                scans.append(dict(archive=archive.name, member=name, sha256=member['sha256'],
                                  raw_matches=raw_matches, geometry_matches=geometry_matches, packed_matches=packed_matches,
                                  decoded_streams=stream_count))
                if name == 'AWAK_SDC.SCL':
                    assert image[:8] == b'SINCLAIR'
                    first = image[9:23]
                    header = image[23:37]
                    start = 9 + 14 * image[8] + 256 * first[13]
                    assert header[:9] == b'STATIONFC'
                    assert header[11:14] == bytes.fromhex('00 A0 A0')
                    assert raw_matches == [dict(base=start, matched_file_offsets=[a for a, _ in anchors])]
                    assert image[start:start + len(station)] == station
                    assert geometry_matches==[dict(first_record=start+geometry_base,last_record=start+geometry_base+45*16,
                        matched_current_indices=list(range(46)))]
                    scans[-1]['catalogue_station'] = dict(slot=1, offset=start, bytes=len(station),
                                                         zero_tail_bytes=len(station) - end)
    assert len(scans) == 11 and original_streams + sum(scan['decoded_streams'] for scan in scans) == 144
    assert [scan['member'] for scan in scans if scan['raw_matches']] == ['AWAK_SDC.SCL']
    assert [scan['member'] for scan in scans if scan['geometry_matches']] == ['AWAK_SDC.SCL']
    assert not any(scan['packed_matches'] for scan in scans)
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                original_station_offset=ENTRIES[4]['offset'], first_zero_of_final_run=end,
                decoded_original_streams=original_streams, original_packed_matches=original_packed_matches,
                anchors=[dict(offset=offset, bytes_hex=pattern.hex()) for offset, pattern in anchors],
                shifted_changed_control=control, scans=scans,
                order_independent_item_geometry=dict(current_table_file_offset=geometry_base,
                    window_records=55,required_unique_geometries=8,positive_control=geometry_control,
                    original_matches=original_geometry),
                source_fill_decision_proved=False, global_usage_proved=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ArchivedStationTailInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"Якорей: {len(result['anchors'])}, образов: {len(result['scans'])}")
