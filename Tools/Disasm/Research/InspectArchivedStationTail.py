"""Поиск машинных копий предшествующего хвосту блока STATIONF.

Документация: ../../../Docs/UnclassifiedRanges.md#машинные-копии-границы-хвоста-stationf
"""
from collections import defaultdict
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


def match_streams(image, anchors):
    streams = list(iter_packed_streams(image))
    hits = []
    for offset, codec, data in streams:
        matches = match_layout(data, anchors)
        if matches:
            hits.append(dict(offset=offset, codec=codec, matches=matches))
    return len(streams), hits


def inspect():
    station = payload(4)
    end = len(station.rstrip(b'\0'))
    assert len(station) == 0xA000 and end == 0x93F4
    offsets = range(0x8E00, end - 23, 24)
    anchors = [(offset, station[offset:offset + 24]) for offset in offsets
               if sum(bool(byte) for byte in station[offset:offset + 24]) >= 12]
    assert len(anchors) >= 60 and len({pattern for _, pattern in anchors}) == len(anchors)

    # Контроль со сдвигом и испорченным якорем проверяет поиск отличающейся копии.
    shifted = bytearray(b'\xFF' * 13 + station[anchors[0][0]:])
    shifted[13] ^= 0xFF
    control = match_layout(shifted, anchors)
    assert control == [dict(base=13 - anchors[0][0],
                            matched_file_offsets=[offset for offset, _ in anchors[1:]])]
    assert match_layout(DISK, anchors) == [dict(base=ENTRIES[4]['offset'],
                                               matched_file_offsets=[a for a, _ in anchors])]
    original_streams, original_packed_matches = match_streams(DISK, anchors)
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
                stream_count, packed_matches = match_streams(image, anchors)
                scans.append(dict(archive=archive.name, member=name, sha256=member['sha256'],
                                  raw_matches=raw_matches, packed_matches=packed_matches,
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
                    scans[-1]['catalogue_station'] = dict(slot=1, offset=start, bytes=len(station),
                                                         zero_tail_bytes=len(station) - end)
    assert len(scans) == 11 and original_streams + sum(scan['decoded_streams'] for scan in scans) == 144
    assert [scan['member'] for scan in scans if scan['raw_matches']] == ['AWAK_SDC.SCL']
    assert not any(scan['packed_matches'] for scan in scans)
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                original_station_offset=ENTRIES[4]['offset'], first_zero_of_final_run=end,
                decoded_original_streams=original_streams, original_packed_matches=original_packed_matches,
                anchors=[dict(offset=offset, bytes_hex=pattern.hex()) for offset, pattern in anchors],
                shifted_changed_control=control, scans=scans,
                source_fill_decision_proved=False, global_usage_proved=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ArchivedStationTailInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"Якорей: {len(result['anchors'])}, образов: {len(result['scans'])}")
