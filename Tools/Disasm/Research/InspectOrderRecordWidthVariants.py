"""Поиск сохранённых 16- и 17-байтовых раскладок ORDER.

Документация: ../../../Docs/ActionNewsOrdersAndJumpCost.md#проверка-шага-16-и-17
"""

from hashlib import sha256
import json
import re
from zipfile import ZipFile

from CheckMissionOfferArchivePresence import iter_packed_streams
from CheckStationFlightCycle import DISK, ENTRIES, ROOT, payload


START = 0x3C48
STRIDES = (16, 17)
RECORDS = 4


def build_patterns(left, right):
    return {
        stride: re.compile(b'(?=' + re.escape(left) + b'((?:\xFF.{%d}){%d})' % (stride - 1, RECORDS)
                           + b'(?:\x64\x64|\x00\x00)' + re.escape(right[2:]) + b')', re.S)
        for stride in STRIDES
    }


def scan(data, left, patterns):
    return [dict(stride=stride, offset=match.start() + len(left), rows=[
                match[1][index:index + stride].hex() for index in range(0, len(match[1]), stride)])
            for stride, expression in patterns.items() for match in expression.finditer(data)]


def inspect_image(image, left, patterns):
    packed, count = [], 0
    for offset, codec, data in iter_packed_streams(image):
        count += 1
        decoded = scan(data, left, patterns)
        if decoded:
            packed.append(dict(stream_offset=offset, codec=codec, matches=decoded,
                               sha256=sha256(data).hexdigest()))
    return dict(sha256=sha256(image).hexdigest(), bytes=len(image),
                direct=scan(image, left, patterns), packed=packed, decoded_streams=count)


def inspect():
    action = payload(17)
    left = action[START - 8:START]
    right = action[START + 64:START + 88]
    assert left == bytes.fromhex('8001000000000000') and right[:4] == bytes.fromhex('64640000')
    patterns = build_patterns(left, right)
    controls = []
    for stride in STRIDES:
        # Ненулевые поля должны обнаруживаться при разрешённом размере записи.
        row = b'\xFF' + bytes(range(1, stride))
        for speed in (bytes.fromhex('6464'), bytes(2)):
            test = left + row * RECORDS + speed + right[2:]
            assert scan(test, left, patterns) == [dict(stride=stride, offset=len(left), rows=[row.hex()] * RECORDS)]
        controls.append(dict(stride=stride, detected_nonzero_payload=True, speed_controls=2))

    original = inspect_image(DISK, left, patterns)
    assert not original['packed']
    slots = []
    for slot, expected_offset, base in ((17, START, 0x6000), (18, START - 0x2C00, 0x8C00)):
        file_data, entry = payload(slot), ENTRIES[slot]
        assert entry['parameter'] == base
        assert file_data[expected_offset - 8:expected_offset + 88] == action[START - 8:START + 88]
        slots.append(dict(slot=slot, name=entry['name'], file_offset=expected_offset,
                          disk_offset=entry['offset'] + expected_offset, nominal_CPU_address=base + expected_offset))
    assert [row['offset'] for row in original['direct']] == [row['disk_offset'] for row in slots]

    folder = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    manifest = json.loads((folder / 'Manifest.json').read_bytes())
    members = []
    for entry in manifest['archives']:
        path = ROOT / entry['path']
        assert sha256(path.read_bytes()).hexdigest() == entry['sha256']
        with ZipFile(path) as archive:
            for member in entry['members']:
                name = member['name']
                if name.lower().endswith(('.scl', '.trd')):
                    result = inspect_image(archive.read(name), left, patterns)
                    assert result['sha256'] == member['sha256'] and result['bytes'] == member['bytes']
                    members.append(dict(archive=path.name, member=name, **result))
    assert len(members) == 11 and not any(member['packed'] for member in members)
    expected = {'AWAK_SDC.SCL': [0x2B7D9, 0x32BD9], 'awk1.trd': [0x7F946], 'awk5.trd': [0x7BE44]}
    assert {row['member']: [match['offset'] for match in row['direct']]
            for row in members if row['direct']} == expected
    for image in (original, *members):
        for match in image['direct']:
            assert match['stride'] == 16 and match['rows'] == ['ff' + '00' * 15] * RECORDS
    return dict(passed=True, original=original, original_slots=slots, members=members,
                preceding_news_and_terminator=left.hex(), ending_anchor=right[2:].hex(),
                searched_strides=STRIDES, field_controls=controls,
                file_contents_only=True, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/OrderRecordWidthVariantsInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Найдены шесть копий ORDER с шагом 16, варианты шага 17 отсутствуют')
