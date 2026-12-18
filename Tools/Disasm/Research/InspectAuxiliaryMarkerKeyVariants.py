"""Поиск альтернативных ключей PSTARS при исходных доменах кодов ABONS.

Документация: ../../../Docs/AuxiliaryMapPoints.md#поиск-заполненных-вариантов-ключей
"""

from bisect import bisect_left, bisect_right
from hashlib import sha256
import json
import re
from zipfile import ZipFile

from CheckMissionOfferArchivePresence import iter_packed_streams
from CheckStationFlightCycle import DISK, ROOT, payload


FIRST_KEY = bytes.fromhex('394b0600')
NEIGHBOR_BEFORE = bytes.fromhex('ffffffffffffffffffffffff802200000000000000000000')
NEIGHBOR_AFTER = bytes.fromhex('00800081008000fb01fd01df02df017f017f040000050000008100fd02fe04')
FORMATS = {
    'early50': (50, rb'[\x00\x01]{50}[\x80-\xff]'),
    'late50': (50, rb'[\x01\x02]{50}\x00'),
    'current10': (10, rb'\x00\x00[\x01-\x7f]{8}\x00[\x80-\xff]'),
}


def build_patterns():
    patterns = {
        name: re.compile(b'(?=(' + re.escape(FIRST_KEY) + b'.{%d}' % (count * 4 - 4)
                         + b')(' + codes + b'))', re.S)
        for name, (count, codes) in FORMATS.items()
    }
    # Обе соседние области позволяют оставить свободными все ключи и коды.
    for kind, count, code_bytes, after_gap in (('neighbors10', 10, 12, 0), ('neighbors50', 50, 51, 1)):
        patterns[kind] = re.compile(b'(?<=' + re.escape(NEIGHBOR_BEFORE) + b')'
                                    b'(?=(.{%d})(.{%d}).{%d}' % (4 * count, code_bytes, after_gap)
                                    + re.escape(NEIGHBOR_AFTER) + b')', re.S)
    return patterns


def scan(data, patterns):
    results = []
    for kind, pattern in patterns.items():
        for match in pattern.finditer(data):
            keys = match[1]
            nonzero_keys = {index // 4: keys[index:index + 4].hex()
                            for index in range(0, len(keys), 4) if keys[index:index + 4] != bytes(4)}
            results.append(dict(kind=kind, offset=match.start(), codes_offset=match.end(1),
                                keys_sha256=sha256(keys).hexdigest(),
                                nonzero_keys=nonzero_keys, codes=match[2].hex()))
    return results


def scan_variable_span(data):
    """Ищет границы при свободной длине блока ключей и кодов от 1 до 512 байтов."""
    left = NEIGHBOR_BEFORE[4:-4]
    right = NEIGHBOR_AFTER[7:23]
    starts = [match.end() + 4 for match in re.finditer(re.escape(left), data)]
    ends = [match.start() - 7 for match in re.finditer(re.escape(right), data)]
    pairs = []
    for start in starts:
        for end in ends[bisect_left(ends, start + 1):bisect_right(ends, start + 512)]:
            pairs.append(dict(offset=start, size=end - start, sha256=sha256(data[start:end]).hexdigest()))
    return dict(pairs=pairs, left_occurrences=starts, right_occurrences=ends)


def inspect_image(image, patterns):
    expanded = []
    expanded_variable = []
    count = 0
    for offset, codec, data in iter_packed_streams(image):
        count += 1
        matches = scan(data, patterns)
        if matches:
            expanded.append(dict(stream_offset=offset, codec=codec, matches=matches,
                                 expanded_sha256=sha256(data).hexdigest()))
        variable = scan_variable_span(data)
        if variable['left_occurrences'] or variable['right_occurrences']:
            expanded_variable.append(dict(stream_offset=offset, codec=codec, **variable))
    return dict(sha256=sha256(image).hexdigest(), bytes=len(image), direct=scan(image, patterns),
                decoded_streams=count, packed=expanded, variable_span=scan_variable_span(image),
                packed_variable_spans=expanded_variable)


def archived_action_and_datas(scl):
    assert scl[:8] == b'SINCLAIR'
    count = scl[8]
    offset = 9 + 14 * count
    found = {}
    for slot in range(count):
        entry = scl[9 + 14 * slot:23 + 14 * slot]
        name = entry[:9]
        if name in (b'ACTION  C', b'DATAS   C'):
            original_slot, relative = (17, 0x3CFD) if name == b'ACTION  C' else (18, 0x10FD)
            assert relative + 52 <= int.from_bytes(entry[11:13], 'little')
            block = scl[offset + relative:offset + relative + 52]
            assert block == payload(original_slot)[relative:relative + 52]
            found[name[:8].decode('ascii').rstrip()] = dict(archived_slot=slot, original_slot=original_slot,
                file_offset=relative, archive_offset=offset + relative, sha256=sha256(block).hexdigest())
        offset += entry[13] * 256
    assert len(found) == 2 and offset + 4 == len(scl)
    return found


def inspect():
    patterns = build_patterns()
    controls = []
    alternative = {
        'early50': bytes([1, 0, 1] + [0] * 47 + [0x82]),
        'late50': bytes([2, 1, 2] + [1] * 47 + [0]),
        'current10': bytes([0, 0, 0x7F] + [1] * 7 + [0, 0x83]),
    }
    for kind, codes in alternative.items():
        count, _ = FORMATS[kind]
        keys = FIRST_KEY + bytes(4) + bytes.fromhex('fedcba98') + bytes(4 * (count - 3))
        matches = scan(keys + codes, {kind: patterns[kind]})
        assert len(matches) == 1 and matches[0]['nonzero_keys'] == {0: FIRST_KEY.hex(), 2: 'fedcba98'}
        assert not scan(keys + codes[:-1] + b'\x42', {kind: patterns[kind]})
        controls.append(dict(format=kind, keys_at_start_and_slot2=matches[0]['nonzero_keys'],
                             changed_positive_code_detected=True, incompatible_final_code_rejected=True))

    arbitrary_keys = bytes.fromhex('11223344') * 50
    for kind, count, code_bytes, gap in (('neighbors10', 10, 12, b''), ('neighbors50', 50, 51, b'\xFE')):
        keys = arbitrary_keys[:4 * count]
        codes = bytes(range(0x20, 0x20 + code_bytes))
        pattern = {kind: patterns[kind]}
        fixture = NEIGHBOR_BEFORE + keys + codes + gap + NEIGHBOR_AFTER
        matches = scan(fixture, pattern)
        assert len(matches) == 1 and len(matches[0]['nonzero_keys']) == count
        assert matches[0]['offset'] == len(NEIGHBOR_BEFORE) and matches[0]['codes'] == codes.hex()
        assert not scan(fixture[1:], pattern) and not scan(fixture[:-1], pattern)
        controls.append(dict(format=kind, all_keys_and_codes_replaced=True,
                             clipped_first_or_last_anchor_rejected=True))

    # Меняем примыкающие байты с двух сторон и размер блока, старый поиск его пропускает.
    left = NEIGHBOR_BEFORE[:-4] + b'\x11\x22\x33\x44'
    right = b'\x55' * 7 + NEIGHBOR_AFTER[7:]
    for size in (1, 73, 512, 513):
        block = bytes(index % 251 for index in range(size))
        fixture = left + block + right
        assert not scan(fixture, patterns)
        result = scan_variable_span(fixture)
        assert result['left_occurrences'] == [len(left)]
        assert result['right_occurrences'] == [len(left) + size]
        assert result['pairs'] == ([dict(offset=len(left), size=size,
            sha256=sha256(block).hexdigest())] if size <= 512 else [])
    controls.append(dict(format='variable_span', changed_immediate_neighbors=True,
                         spans_detected=[1, 73, 512], span_rejected=513))

    station = payload(4)
    assert station[0x397B:0x39A3] == FIRST_KEY + bytes(36)
    original = inspect_image(DISK, patterns)
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    manifest = json.loads((archives / 'Manifest.json').read_bytes())
    members = []
    sdc_owners = {}
    for entry in manifest['archives']:
        archive_path = ROOT / entry['path']
        assert sha256(archive_path.read_bytes()).hexdigest() == entry['sha256']
        with ZipFile(archive_path) as bundle:
            for record in entry['members']:
                name = record['name']
                if name.lower().endswith(('.scl', '.trd')):
                    image = bundle.read(name)
                    result = inspect_image(image, patterns)
                    assert result['sha256'] == record['sha256'] and result['bytes'] == record['bytes']
                    members.append(dict(archive=archive_path.name, member=name, **result))
                    if name == 'AWAK_SDC.SCL':
                        sdc_owners = archived_action_and_datas(image)
    expected_images = {
        'AWAK_SDC.SCL': ('current10', 6), 'awk1.trd': ('early50', 1), 'awk5.trd': ('early50', 1),
    }
    assert len(members) == 11
    extras = {'original': [0x3D7FD, 0x44BFD], 'AWAK_SDC.SCL': [0x2B88E, 0x32C8E]}
    original['member'] = 'original'
    expected_images['original'] = ('current10', 6)
    for image in (original, *members):
        assert not image['packed']
        known = [row for row in image['direct'] if row['kind'] in FORMATS]
        neighbors = [row for row in image['direct'] if row['kind'].startswith('neighbors')]
        kind, total = expected_images.get(image['member'], (None, 0))
        assert len(known) == total and all(row['kind'] == kind for row in known)
        by_offset = {row['offset']: row for row in neighbors}
        assert len(by_offset) == len(neighbors)
        for match in known:
            assert match['offset'] in by_offset
            same = by_offset.pop(match['offset'])
            assert match['codes'] == same['codes'] and match['keys_sha256'] == same['keys_sha256']
        assert sorted(by_offset) == extras.get(image['member'], [])
        for match in by_offset.values():
            assert match['kind'] == 'neighbors10' and match['codes'] == '010000000000000000008081'
        for match in image['direct']:
            assert match['nonzero_keys'] == {0: FIRST_KEY.hex()}
        spans = image['variable_span']
        expected_spans = [(row['offset'], 52 if row['kind']=='neighbors10' else 252) for row in neighbors]
        assert [(row['offset'], row['size']) for row in spans['pairs']] == expected_spans
        assert spans['left_occurrences'] == [offset for offset, _ in expected_spans]
        assert spans['right_occurrences'] == [offset + size for offset, size in expected_spans]
        assert not image['packed_variable_spans']
    assert DISK[0x3D7FD:0x3D831] == payload(17)[0x3CFD:0x3D31]
    assert DISK[0x44BFD:0x44C31] == payload(18)[0x10FD:0x1131]
    assert sorted(owner['archive_offset'] for owner in sdc_owners.values()) == extras['AWAK_SDC.SCL']
    save5_block = payload(15)[0x140:0x174]
    assert save5_block == bytes(52)
    return dict(passed=True, first_key_anchor=FIRST_KEY.hex(), controls=controls, original=original,
                members=members, decoded_streams=sum(image['decoded_streams'] for image in (original, *members)),
                both_keys_and_codes_can_vary_within_checked_layout=True,
                neighbor_anchors=dict(before=NEIGHBOR_BEFORE.hex(), after=NEIGHBOR_AFTER.hex()),
                additional_matches_without_key_or_code_constraints=sum(map(len, extras.values())),
                additional_archive_matches_by_scl_file=sdc_owners,
                save5_catalog_checked_separately=dict(slot=15, file_offset=0x140, bytes_hex=save5_block.hex()),
                changed_first_keys_and_codes_covered_when_both_neighbors_match=True,
                variable_span_limits=[1, 512], variable_span_left_anchor=NEIGHBOR_BEFORE[4:-4].hex(),
                variable_span_right_anchor=NEIGHBOR_AFTER[7:23].hex(),
                adjacent_left_and_right_bytes_unconstrained=[4, 7],
                changing_both_short_anchors_not_covered=True,
                current_slot_entity_names_established=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/AuxiliaryMarkerKeyVariantsInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Найдены 18 копий таблиц, четыре из них допускает только поиск по соседним данным')
