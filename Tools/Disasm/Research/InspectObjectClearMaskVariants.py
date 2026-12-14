"""Поиск другой раскладки фаз MMASK в исходном образе и авторском архиве.

Документация: ../../../Docs/ControlsObjectProjection.md#поиск-другого-шага-фаз-mmask
"""

from hashlib import sha256
import json
import re
from zipfile import ZipFile

from CheckMissionOfferArchivePresence import iter_packed_streams
from CheckStationFlightCycle import DISK, ROOT, payload


STRIDES = (2, 4, 6, 8)


def build_patterns(pairs):
    return {
        stride: re.compile(b''.join(re.escape(pair) + b'.' * (stride - 2) for pair in pairs), re.S)
        for stride in STRIDES
    }


def find_variants(data, patterns):
    results = []
    for stride, pattern in patterns.items():
        for match in pattern.finditer(data):
            block = match[0]
            tails = [block[offset + 2:offset + stride].hex() for offset in range(0, len(block), stride)]
            results.append(dict(stride=stride, offset=match.start(), tails=tails))
    return results


def inspect_image(data, patterns):
    direct = find_variants(data, patterns)
    packed = []
    streams = 0
    for offset, codec, expanded in iter_packed_streams(data):
        streams += 1
        matches = find_variants(expanded, patterns)
        if matches:
            packed.append(dict(offset=offset, codec=codec,
                               expanded_sha256=sha256(expanded).hexdigest(), matches=matches))
    return dict(sha256=sha256(data).hexdigest(), direct=direct, decoded_streams=streams, packed=packed)


def inspect():
    masks = payload(23)[0xBAF:0xBDF]
    assert len(masks) == 48
    pairs = [masks[offset:offset + 2] for offset in range(0, len(masks), 6)]
    cleared_columns = [0xE000 >> phase for phase in range(len(pairs))]
    assert [int.from_bytes(pair, 'big') for pair in pairs] == [0xFFFF ^ span for span in cleared_columns]
    assert all(masks[offset + 2:offset + 6] == bytes(4) for offset in range(0, len(masks), 6))
    patterns = build_patterns(pairs)
    controls = []
    for stride in STRIDES:
        # Меняется содержимое хвостов, но сохраняются первые две маски каждой фазы.
        tail = bytes(range(0x71, 0x71 + stride - 2))
        example = b''.join(pair + tail for pair in pairs)
        hits = find_variants(example, patterns)
        assert hits == [dict(stride=stride, offset=0, tails=[tail.hex()] * len(pairs))]
        broken = bytes((example[0] ^ 1,)) + example[1:]
        assert not find_variants(broken, patterns)
        controls.append(dict(stride=stride, valid_layout_detected=True, changed_mask_rejected=True))

    original = inspect_image(DISK, patterns)
    members = []
    archive_path = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    for bundle in sorted(archive_path.glob('*.zip')):
        with ZipFile(bundle) as archive:
            for name in archive.namelist():
                if name.lower().endswith(('.scl', '.trd')):
                    members.append(dict(archive=bundle.name, name=name, **inspect_image(archive.read(name), patterns)))
    assert len(members) == 11 and original['direct']
    all_results = []
    for image in (original, *members):
        all_results.extend(image['direct'])
        for stream in image['packed']:
            all_results.extend(stream['matches'])
    return dict(passed=True, first_pairs=[pair.hex() for pair in pairs], searched_strides=STRIDES,
                cleared_column_patterns=cleared_columns,
                controls=controls, original=original, members=members,
                match_counts_by_stride={stride: sum(hit['stride'] == stride for hit in all_results) for stride in STRIDES},
                nonzero_tails=sum(any(bytes.fromhex(tail).strip(b'\x00') for tail in hit['tails'])
                                  for hit in all_results),
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ObjectClearMaskVariantsInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(result['match_counts_by_stride'], result['nonzero_tails'])
