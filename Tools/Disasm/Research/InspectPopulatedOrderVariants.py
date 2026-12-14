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


def scan(data, suffix):
    matches = []
    for stride in STRIDES:
        width = stride * RECORDS
        pattern = re.compile(b'\x80(?=(.{7})(.{%d})(.{4})' % width + re.escape(suffix) + b')', re.S)
        for match in pattern.finditer(data):
            body = match[2]
            rows = [body[index:index + stride].hex() for index in range(0, width, stride)]
            matches.append(dict(stride=stride, offset=match.start(2), news=match[1].hex(),
                                speed_and_dalno=match[3].hex(), rows=rows,
                                nonempty_marker_rows=[index for index in range(RECORDS)
                                                      if body[index * stride] != 0xFF]))
    return matches


def inspect_image(data, suffix):
    streams = list(iter_packed_streams(data))
    decoded = []
    for offset, codec, unpacked in streams:
        hits = scan(unpacked, suffix)
        if hits:
            decoded.append(dict(stream_offset=offset, codec=codec, matches=hits,
                                sha256=sha256(unpacked).hexdigest()))
    return dict(sha256=sha256(data).hexdigest(), bytes=len(data), checked_streams=len(streams),
                direct=scan(data, suffix), decoded=decoded)


def inspect():
    action = payload(17)
    suffix = action[START + 68:START + 170]
    assert suffix == (b'\xFF' * 50 + b'\x80') * 2
    controls = []
    for stride in STRIDES:
        rows = [bytes([index]) * stride for index in range(RECORDS)]
        sample = b'\x80' + b'\xAA' * 7 + b''.join(rows) + b'\xAB' * 4 + suffix
        hits = scan(sample, suffix)
        assert hits == [dict(stride=stride, offset=8, news='aa' * 7, speed_and_dalno='ab' * 4,
                             rows=[row.hex() for row in rows], nonempty_marker_rows=list(range(RECORDS)))]
        assert not scan(sample[:-1], suffix)
        controls.append(dict(stride=stride, nonempty_markers=True, variable_NEWS_SPEED_DALNO=True,
                             truncated_suffix_rejected=True))

    original = inspect_image(DISK, suffix)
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
                    result = inspect_image(archive.read(name), suffix)
                    assert result['sha256'] == member['sha256'] and result['bytes'] == member['bytes']
                    members.append(dict(archive=archive_path.name, member=name, **result))
    assert len(members) == 11
    return dict(original=original, members=members, equipment_end=0x80, fixed_suffix=suffix.hex(),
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
