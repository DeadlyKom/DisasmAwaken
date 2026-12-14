"""Поиск машинных таблиц шаблонов станции со свободным младшим байтом конца.

Документация: ../../../Docs/ActionSpawnPhysicalRows.md#машинные-копии-с-произвольным-младшим-байтом
"""
from hashlib import sha256
import json
import re
from zipfile import ZipFile

from CheckMissionOfferArchivePresence import iter_packed_streams
from CheckStationFlightCycle import DISK, ENTRIES, ROOT, payload


MODEL_OFFSETS = tuple(range(0xC8, 0xF5, 4))
CURRENT_TABLE_OFFSET = 0x77C3 - 0x6000 + 0x23D
ROW_WITH_END = 10
PATTERN = re.compile(b'(?=(' + b''.join(b'.{6}' + re.escape(bytes([model])) + b'..\x80'
                                      for model in MODEL_OFFSETS) + b'))', re.S)


def scan(data):
    results = []
    for match in PATTERN.finditer(data):
        body = match[1]
        rows = [body[offset:offset + ROW_WITH_END]
                for offset in range(0, len(body), ROW_WITH_END)]
        results.append(dict(offset=match.start(),
                            sha256=sha256(body).hexdigest(),
                            first_row=rows[0].hex(), last_row=rows[-1].hex(),
                            low_bytes=[row[8] for row in rows],
                            differing_rows=[list(row) for row in rows if row[:6] != bytes(6)
                                            or row[7] != 0 or row[8] != 0xFF]))
    return results


def image_result(data):
    streams = list(iter_packed_streams(data))
    packed = []
    for offset, codec, decoded in streams:
        results = scan(decoded)
        if results:
            packed.append(dict(stream_offset=offset, codec=codec, matches=results,
                               sha256=sha256(decoded).hexdigest()))
    return dict(sha256=sha256(data).hexdigest(), checked_streams=len(streams),
                direct=scan(data), decoded=packed)


def inspect():
    action = payload(17)
    span = ROW_WITH_END * len(MODEL_OFFSETS)
    current = action[CURRENT_TABLE_OFFSET:CURRENT_TABLE_OFFSET + span]
    original_rows = scan(current)
    assert len(original_rows) == 1 and not original_rows[0]['differing_rows']
    modified = bytearray(current)
    for index in range(len(MODEL_OFFSETS)):
        base = index * ROW_WITH_END
        modified[base] = 0x9A
        modified[base + 7] = 0xFE
        modified[base + 8] = index
    test = scan(modified)
    assert len(test) == 1 and test[0]['low_bytes'] == list(range(len(MODEL_OFFSETS)))
    assert len(test[0]['differing_rows']) == len(MODEL_OFFSETS)
    modified[-1] = 0x81
    assert not scan(modified)

    original = image_result(DISK)
    assert [row['offset'] for row in original['direct']] == [ENTRIES[17]['offset'] + CURRENT_TABLE_OFFSET]
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    manifest = json.loads((archives / 'Manifest.json').read_bytes())
    members = []
    for entry in manifest['archives']:
        archive_path = ROOT / entry['path']
        assert sha256(archive_path.read_bytes()).hexdigest() == entry['sha256']
        with ZipFile(archive_path) as bundle:
            for member in entry['members']:
                name = member['name']
                if name.lower().endswith(('.scl', '.trd')):
                    result = image_result(bundle.read(name))
                    assert result['sha256'] == member['sha256']
                    members.append(dict(archive=archive_path.name, member=name, **result))
    assert len(members) == 11
    assert {row['member']: len(row['direct']) for row in members if row['direct']} == {
        'AWAK_SDC.SCL': 1, 'awk5.trd': 1}
    for image in (original, *members):
        assert not image['decoded']
        assert all(row['sha256'] == sha256(current).hexdigest() for row in image['direct'])
    return dict(passed=True, current_file_offset=CURRENT_TABLE_OFFSET, original=original,
                members=members, models=list(MODEL_OFFSETS), row_bytes=ROW_WITH_END,
                compared_layout='six delta bytes, model selector, parameter, low byte, end 80',
                positive_control_changed_deltas_parameters_and_low_bytes=True,
                negative_control_changed_high_end_code_rejected=True,
                modified_layouts_excluded=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/SpawnTemplateVersionVariantsInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    images = [result['original'], *result['members']]
    print(f"{sum(len(image['direct']) for image in images)} прямых совпадений, "
          f"{sum(image['checked_streams'] for image in images)} распакованных потоков, "
          f"{sum(len(image['decoded']) for image in images)} потоков с совпадениями")
