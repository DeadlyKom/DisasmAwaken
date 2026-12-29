"""Поиск записей ORDER без предположений о заполнении и содержимом NEWS.

Документация: ../../../Docs/ActionNewsOrdersAndJumpCost.md#поиск-заполненных-записей
"""
from hashlib import sha256
import json
import re
from zipfile import ZipFile

from CheckMissionOfferArchivePresence import iter_packed_streams
from CheckStationFlightCycle import DISK, ROOT, payload
from InspectOrderRecordWidthVariants import RECORDS, START, STRIDES


def scan(data, empty_list):
    matches = []
    list_size = len(empty_list)
    candidates = set()
    for entry in re.finditer(re.escape(empty_list), data):
        candidates.update((entry.start(), entry.start() - list_size))
    for stride in STRIDES:
        width = stride * RECORDS
        for suffix_start in sorted(candidates):
            offset = suffix_start - width - 4
            second = suffix_start + list_size
            end = second + list_size
            if offset < 8 or end > len(data) or data[offset - 8] != 0x80:
                continue
            if data[second - 1] != 0x80 or data[end - 1] != 0x80:
                continue
            first_markers, second_markers = data[suffix_start:second - 1:5], data[second:end - 1:5]
            if any(0x80 <= marker < 0xFF for marker in first_markers + second_markers):
                continue
            body = data[offset:offset + width]
            rows = [body[index:index + stride].hex() for index in range(0, width, stride)]
            matches.append(dict(stride=stride, offset=offset, news=data[offset - 7:offset].hex(),
                                speed_and_dalno=data[offset + width:suffix_start].hex(), rows=rows,
                                map_list_counts=[sum(marker != 0xFF for marker in markers)
                                                 for markers in (first_markers, second_markers)],
                                nonempty_marker_rows=[index for index in range(RECORDS)
                                                      if body[index * stride] != 0xFF]))
    return matches


def inspect_image(data, empty_list):
    decoded = []
    streams_by_depth = [0, 0, 0]

    def visit(blob, path):
        if path:
            hits = scan(blob, empty_list)
            if hits:
                decoded.append(dict(stream_offset=path[-1]['offset'], codec=path[-1]['codec'],
                                    stream_path=path, matches=hits, sha256=sha256(blob).hexdigest()))
        if len(path) < len(streams_by_depth):
            for offset, codec, unpacked in iter_packed_streams(blob):
                streams_by_depth[len(path)] += 1
                visit(unpacked, [*path, dict(offset=offset, codec=codec)])

    visit(data, [])
    return dict(sha256=sha256(data).hexdigest(), bytes=len(data), checked_streams=streams_by_depth[0],
                checked_streams_by_depth=streams_by_depth, direct=scan(data, empty_list), decoded=decoded)


def inspect():
    action = payload(17)
    suffix = action[START + 68:START + 170]
    empty_list = b'\xFF' * 50 + b'\x80'
    assert suffix == empty_list * 2
    controls = []
    for stride in STRIDES:
        rows = [bytes([index]) * stride for index in range(RECORDS)]
        sample = b'\x80' + b'\xAA' * 7 + b''.join(rows) + b'\xAB' * 4 + suffix
        hits = scan(sample, empty_list)
        assert hits == [dict(stride=stride, offset=8, news='aa' * 7, speed_and_dalno='ab' * 4,
                             rows=[row.hex() for row in rows], map_list_counts=[0, 0],
                             nonempty_marker_rows=list(range(RECORDS)))]
        suffix_start = len(sample) - len(suffix)
        for nonempty in (0, 1):
            patched = bytearray(sample)
            point_offset = suffix_start + len(empty_list) * nonempty + 5
            patched[point_offset:point_offset + 5] = b'\x01\x02\x03\x04\x05'
            counts = [0, 0]
            counts[nonempty] = 1
            assert scan(patched, empty_list) == [hits[0] | {'map_list_counts': counts}]
        assert not scan(sample[:-1], empty_list)
        controls.append(dict(stride=stride, nonempty_markers=True, variable_NEWS_SPEED_DALNO=True,
                             either_map_list_can_hold_points=True, truncated_suffix_rejected=True))

    original = inspect_image(DISK, empty_list)
    folder = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    manifest = json.loads((folder / 'Manifest.json').read_bytes())
    members = []
    for entry in manifest['archives']:
        archive_path = ROOT / entry['path']
        assert sha256(archive_path.read_bytes()).hexdigest() == entry['sha256']
        with ZipFile(archive_path) as archive:
            for member in entry['members']:
                name = member['name']
                if name.lower().endswith(('.scl', '.trd')):
                    result = inspect_image(archive.read(name), empty_list)
                    assert result['sha256'] == member['sha256'] and result['bytes'] == member['bytes']
                    members.append(dict(archive=archive_path.name, member=name, **result))
    assert len(members) == 11
    images = [original, *members]
    assert sum(image['checked_streams'] for image in images) == 144
    assert sum(sum(image['checked_streams_by_depth'][1:]) for image in images) == 25
    return dict(original=original, members=members, equipment_end=0x80, fixed_empty_map_list=empty_list.hex(),
                ORDERS_NEWS_SPEED_DALNO_match_any_bytes=True, controls=controls,
                file_contents_only=True, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/PopulatedOrderVariantsInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    images = [result['original'], *result['members']]
    print(f"{sum(len(image['direct']) for image in images)} совпадений, "
          f"{sum(image['checked_streams'] for image in images)} распакованных потоков, "
          f"{sum(len(image['decoded']) for image in images)} потоков с совпадениями")
