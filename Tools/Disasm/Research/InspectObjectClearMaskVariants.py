"""Поиск другой раскладки фаз MMASK в исходном образе и авторском архиве.

Документация: ../../../Docs/ControlsObjectProjection.md#поиск-другого-шага-фаз-mmask
"""

from hashlib import sha256
import json
import re
from zipfile import ZipFile

from CheckCity53AwakenVariant import check_scl
from CheckControlsArchivedHyperEffect import read_entry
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


def inspect_raster_copies(data, mask_variants):
    """Ищет текущий способ наложения строк независимо от начальных байтов масок."""
    prefix = bytes.fromhex('1AA0B612231C1AA1B612')
    offsets = [match.start() for match in re.finditer(re.escape(prefix), data)]
    matches, accounted = [], set()
    for first in offsets:
        mask_load = data[max(0, first - 9):first]
        if len(mask_load) != 9 or not (mask_load.startswith(b'\xE5\x21') and
                                     mask_load.endswith(bytes.fromhex('0946234EE1'))):
            continue
        rows = [first + i * 0x1E for i in range(3)]
        assert set(rows) <= set(offsets)
        assert first + 0x79 in {row['offset'] for row in mask_variants if row['stride'] == 6}
        assert all(data[pc + len(prefix):pc + len(prefix) + 3] == bytes.fromhex('231D14') for pc in rows[:2])
        assert data[rows[-1] + len(prefix)] == 0xC3
        matches.append(dict(mask_load_offset=first - 9, mask_operand=int.from_bytes(mask_load[2:4], 'little'),
                            row_offsets=rows, mask_data_offset=first + 0x79))
        accounted.update(rows)
    assert set(offsets) == accounted
    return matches


def inspect_image(data, patterns):
    direct = find_variants(data, patterns)
    packed = []
    streams = 0
    nested_rasters, nested_streams = [], 0

    def scan_nested(parent, chain):
        nonlocal nested_streams
        for offset, _, expanded in iter_packed_streams(parent):
            nested_streams += 1
            path = [*chain, offset]
            rasters = inspect_raster_copies(expanded, find_variants(expanded, patterns))
            if rasters:
                nested_rasters.append(dict(stream_offsets=path, rasters=rasters))
            if len(path) < 3:
                scan_nested(expanded, path)

    for offset, codec, expanded in iter_packed_streams(data):
        streams += 1
        matches = find_variants(expanded, patterns)
        rasters = inspect_raster_copies(expanded, matches)
        if matches:
            packed.append(dict(offset=offset, codec=codec,
                               expanded_sha256=sha256(expanded).hexdigest(), matches=matches, rasters=rasters))
        scan_nested(expanded, [offset])
    return dict(sha256=sha256(data).hexdigest(), direct=direct, decoded_streams=streams, packed=packed,
                direct_rasters=inspect_raster_copies(data, direct), nested_streams=nested_streams,
                nested_rasters=nested_rasters)


def inspect_awk1_control(image, match, masks):
    slot = 61
    header = image[slot * 16:(slot + 1) * 16]
    assert header[:9] == b'CONTROL C'
    origin, control, _ = read_entry(image, b'CONTROL C')
    start = (header[15] * 16 + header[14]) * 256
    offset = match['offset'] - start
    assert origin == 0xE013 and origin + offset == 0xEC84
    assert control[offset - 8:offset] == payload(23)[0xBA7:0xBAF]
    assert control[offset:offset + 48] == masks

    # Вычисление общего шага, выбор класса, чтение указателя и двух байтов масок.
    selector = bytes.fromhex(
        '7B E607 87 5F 87 83 D9 4F 0600 3A299C 3C DD7E12 2002 3E01 '
        'CB27 C654 6F 3EEC CE00 67 7E 23 66 6F 09 E5 2184EC 09 46 23 4E E1'
    )
    raster = bytes.fromhex(
        '1A A0 B6 12 23 1C 1A A1 B6 12 23 1D 14 7A E607 C229EC '
        '7B C620 5F DA29EC 7A D608 57 '
        '1A A0 B6 12 23 1C 1A A1 B6 12 23 1D 14 7A E607 C247EC '
        '7B C620 5F DA47EC 7A D608 57 '
        '1A A0 B6 12 23 1C 1A A1 B6 12 C3AEEA'
    )
    assert control[0xEBDD - origin:0xEC0B - origin] == selector
    assert control[0xEC0B - origin:0xEC54 - origin] == raster
    pointer_table = 0xEC54
    mask_address = origin + offset
    assert mask_address - 8 - 40 == pointer_table
    alias_classes = {}
    for class_code in range(256):
        relative = pointer_table + ((2 * class_code) & 0xFF) - mask_address
        if 0 <= relative < len(masks) and relative % 6 in (2, 4):
            assert masks[relative:relative + 2] == bytes(2)
            alias_classes[class_code] = relative
    assert len(alias_classes) == 32
    return dict(catalog_slot=slot, file='CONTROL.C', payload_offset=start, load_address=origin,
                mask_address=mask_address, pointer_table=pointer_table, pixel_mask_table=0xEC7C,
                class_override_address=0x9C29, object_class_displacement=0x12,
                selector_start=0xEBDD, mask_reads=[0xEC07, 0xEC09], raster_start=0xEC0B,
                three_rows_reuse_first_pair=True, pointer_alias_classes=alias_classes,
                bounded_to_archived_raster=True)


def inspect_sdc_control(image, match, control):
    directory, start = check_scl(image)
    slot = 20
    header = directory[slot]
    start += sum(row[13] * 256 for row in directory[:slot])
    length = int.from_bytes(header[11:13], 'little')
    assert header[:9] == b'CONTROL C' and header[9:11] == bytes.fromhex('DEDA')
    assert match['offset'] - start == 0xBAF
    assert len(control) == length and image[start:start + length] == control
    return dict(catalog_slot=slot, file='CONTROL.C', payload_offset=start, mask_file_offset=0xBAF,
                compared_logical_bytes=length, same_logical_control_as_original=True)


def inspect_embedded_demo(images, members):
    author, city = (next(member['packed'][0] for member in members if member['name'] == name)
                    for name in ('AWAKEN_D.SCL', 'CITY53.SCL'))
    author_image = images['AWAKEN_D.SCL']
    city_image = images['CITY53.SCL']
    offset = author['offset']
    city_offset = city['offset']
    # Размер берётся из заголовка HR, распаковщик также получает два следующих байта.
    size = int.from_bytes(author_image[offset + 4:offset + 6], 'little') + 2
    assert city_image[city_offset:city_offset + size] == author_image[offset:offset + size]
    assert author['codec'] == city['codec'] == 'HR'
    assert author['matches'] == city['matches']
    assert author['expanded_sha256'] == city['expanded_sha256']
    return dict(author_offset=offset, embedded_offset=city_offset, compared_input_bytes=size,
                mask_in_expanded_stream=author['matches'][0]['offset'],
                expanded_sha256=author['expanded_sha256'], byte_identical_packed_copy=True)


def inspect():
    control = payload(23)
    masks = control[0xBAF:0xBDF]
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
    demos = {}
    archive_path = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    for bundle in sorted(archive_path.glob('*.zip')):
        with ZipFile(bundle) as archive:
            for name in archive.namelist():
                if name.lower().endswith(('.scl', '.trd')):
                    image = archive.read(name)
                    member = dict(archive=bundle.name, name=name, **inspect_image(image, patterns))
                    if name == 'awk1.trd' and member['direct']:
                        member['control_provenance'] = inspect_awk1_control(image, member['direct'][0], masks)
                    elif name == 'AWAK_SDC.SCL':
                        member['control_provenance'] = inspect_sdc_control(image, member['direct'][0], control)
                    elif name in ('AWAKEN_D.SCL', 'CITY53.SCL'):
                        demos[name] = image
                    members.append(member)
    assert len(members) == 11 and original['direct']
    all_results = []
    for image in (original, *members):
        all_results.extend(image['direct'])
        for stream in image['packed']:
            all_results.extend(stream['matches'])
    assert sum(image['nested_streams'] for image in (original, *members)) == 25
    assert not any(image['nested_rasters'] for image in (original, *members))
    raster_copies = sum(len(image['direct_rasters']) + sum(len(stream['rasters']) for stream in image['packed'])
                        for image in (original, *members))
    assert raster_copies == 6
    return dict(passed=True, first_pairs=[pair.hex() for pair in pairs], searched_strides=STRIDES,
                cleared_column_patterns=cleared_columns,
                controls=controls, original=original, members=members, embedded_demo=inspect_embedded_demo(demos, members),
                match_counts_by_stride={stride: sum(hit['stride'] == stride for hit in all_results) for stride in STRIDES},
                independent_raster_signature_copies=raster_copies,
                nonzero_tails=sum(any(bytes.fromhex(tail).strip(b'\x00') for tail in hit['tails'])
                                  for hit in all_results),
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ObjectClearMaskVariantsInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(result['match_counts_by_stride'], result['nonzero_tails'])
