"""Поиск вариантов геометрии сцены по соседнему машинному коду ENGINE.

Документация: ../../../Docs/Scene1PixelPairs.md#поиск-других-машинных-геометрий
"""
from hashlib import sha256
import json
import re
from struct import Struct
from zipfile import ZipFile

from CheckArchiveEngineSource import DISK_OFFSET, ORIGIN, PHYSICAL_SIZE
from CheckMissionOfferArchivePresence import find_all, iter_packed_streams
from CheckStationFlightCycle import DISK, ROOT, payload


SCENE_LAYOUT = Struct('<5H2BHBH')
FIGHTERS_START = 0x4842
FIGHTER_SIZE = 0x53


def scan(data, left, right):
    pattern = re.compile(b'(?=' + re.escape(left) + b'(.{17})' + re.escape(right) + b')', re.S)
    findings = []
    for match in pattern.finditer(data):
        pitch, width, max_x, rows, max_y, offset_y, unknown, column, bias, meter = SCENE_LAYOUT.unpack(match[1])
        findings.append(dict(image_offset=match.start(1), hex=match[1].hex(),
                             row_bytes=pitch, usable_width=width, max_x=max_x, rows=rows, max_y=max_y,
                             initial_y=offset_y, unknown_0B=unknown, initial_column=column,
                             sprite_y_bias=bias, meter_gap_source=meter,
                             geometry_consistent=32 <= width <= pitch and max_x + 32 == width
                             and max_y + 192 == rows))
    return findings


def scan_fighters(data, left, right):
    pattern = re.compile(b'(?=' + re.escape(left) + b'(.{%d})' % (2 * FIGHTER_SIZE) + re.escape(right) + b')', re.S)
    matches = []
    for match in pattern.finditer(data):
        pair = match[1]
        records = [pair[offset:offset + FIGHTER_SIZE] for offset in range(0, len(pair), FIGHTER_SIZE)]
        matches.append(dict(image_offset=match.start(1), hex=pair.hex(), fighters=[
            dict(side=row[0], previous_width=row[7], unknown08=row[8], previous_height=row[9],
                 unknown0A=row[10], bar_base=int.from_bytes(row[13:15], 'little'), action_flags=row[29])
            for row in records]))
    return matches


def scan_relocated_scene_neighbours(data):
    """Поиск по одному соседнему фрагменту с допуском релокации операнда."""
    mask = re.compile(rb'(?=\xED\xA0\xED\xA0\xED\xA0\xD1\x15\x01\x00\x00\x09\x3D\x20.\xC9)', re.S)
    timer = re.compile(rb'(?=\x3A(?P<counter>..)\x3D\xB7\x28.\x32(?P=counter)\xC9\x3E\x32\x32(?P=counter))', re.S)
    anchors = {}
    for matches, delta, label in ((mask.finditer(data), 16, 'mask_copy_end'),
                                  (timer.finditer(data), -SCENE_LAYOUT.size, 'timer_start')):
        for match in matches:
            offset = match.start() + delta
            if not 0 <= offset <= len(data) - SCENE_LAYOUT.size:
                continue
            record = data[offset:offset + SCENE_LAYOUT.size]
            stride, width, max_x, *_ = SCENE_LAYOUT.unpack(record)
            if 32 <= width <= stride and max_x + 32 == width:
                anchors.setdefault(offset, []).append(label)
    return [dict(image_offset=offset, hex=data[offset:offset + SCENE_LAYOUT.size].hex(), matched_anchors=labels)
            for offset, labels in sorted(anchors.items())]


def scan_geometry_consumers(data):
    """Ищет рабочие обращения к полям независимо от соседей записи сцены."""
    prepare = re.compile(
        rb'\x2A(?P<base>..)\x11\xE0\xFF\x19\x22..\x2A(?P=base)\x11\x20\x00\x19'
        rb'\x2A(?P<width>..)\x11\xE0\xFF\x19\xCB\x3C\xCB\x1D\x11..\x19\x22(?P<column>..)', re.S)
    viewport = re.compile(
        rb'\x3E.\xCD..\x3A(?P<vertical>..)\xED\x5B(?P<base>..)\xCD..'
        rb'\xED\x5B(?P<column>..)\x19\x11..', re.S)
    limit = re.compile(
        rb'\x3A(?P<position>..)\x21(?P<maximum>..)\xBE\xD0\x3C\x32(?P=position)\xC9', re.S)
    consumers = {}

    def add(role, match, base):
        consumers.setdefault(base, []).append(dict(role=role, file_offset=match.start(), bytes=match[0].hex()))

    for match in prepare.finditer(data):
        base, width, column = (int.from_bytes(match[field], 'little') for field in ('base', 'width', 'column'))
        if width - base == 2 and column - base == 12:
            add('prepare_pages', match, base)
    for match in viewport.finditer(data):
        base, vertical, column = (int.from_bytes(match[field], 'little')
                                  for field in ('base', 'vertical', 'column'))
        if vertical - base == 10 and column - base == 12:
            add('show_viewport', match, base)
    for match in limit.finditer(data):
        position, maximum = (int.from_bytes(match[field], 'little') for field in ('position', 'maximum'))
        if position - maximum == 8:
            add('horizontal_limit', match, maximum - 4)
        if position - maximum == 2:
            add('vertical_limit', match, maximum - 8)

    required = {'prepare_pages', 'show_viewport', 'horizontal_limit', 'vertical_limit'}
    return [dict(scene_base=base, sites=sorted(rows, key=lambda row: row['file_offset']))
            for base, rows in sorted(consumers.items()) if required <= {row['role'] for row in rows}]


def compare_scene_raster_variants(asset, images):
    """Ищет сохранённые ряды фона при другом шаге и порядке строк."""
    columns = (0, 24, 48, 66)
    strides = (*range(-100, -89), *range(90, 101))
    anchors = []
    for row in range(0, 203, 7):
        for column in columns:
            offset = row * 92 + column
            fragment = asset[offset:offset + 24]
            if len(set(fragment)) >= 8:
                anchors.append((row, column, fragment))
    assert len(anchors) == 106 and len({row for row, _, _ in anchors}) == 27

    def scan_raster(data):
        candidates = {}
        for row, column, fragment in anchors:
            for offset in find_all(data, fragment):
                for stride in strides:
                    base = offset - row * stride - column
                    candidates.setdefault((stride, base), set()).add(row)
        return [dict(row_stride=stride, first_row_offset=base, rows=sorted(rows))
                for (stride, base), rows in sorted(candidates.items()) if len(rows) >= 8]

    rows = [asset[start:start + 92] for start in range(0, len(asset), 92)]
    control = b'\x80' * 13 + b''.join(row + b'\xA5\x5A' for row in reversed(rows))
    control_matches = scan_raster(control)
    assert [(row['row_stride'], row['first_row_offset'], len(row['rows'])) for row in control_matches] == [
        (-94, 13 + 202 * 94, 27)]
    found = []
    decoded = [0, 0, 0]

    def scan_image(member, blob, chain=()):
        matches = scan_raster(blob)
        if matches:
            found.append(dict(member=member, stream_offsets=chain, matches=matches))
        if len(chain) < len(decoded):
            for offset, _, stream in iter_packed_streams(blob):
                decoded[len(chain)] += 1
                scan_image(member, stream, (*chain, offset))

    for member, image in images:
        scan_image(member, image)
    offsets = {'original.trd': 0x57700, 'AWAK_SDC.SCL': 0x45791, 'MKDEMO2.SCL': 0x113}
    assert len(found) == len(offsets)
    lookup = dict(images)
    for result in found:
        offset = offsets[result['member']]
        assert not result['stream_offsets'] and len(result['matches']) == 1
        match = result['matches'][0]
        assert (match['row_stride'], match['first_row_offset'], len(match['rows'])) == (92, offset, 27)
        assert lookup[result['member']][offset:offset + len(asset)] == asset
    assert len(images) == 12 and decoded[0] == 144 and sum(decoded[1:]) == 25
    return dict(anchor_bytes=24, selected_anchors=len(anchors), matching_rows_required=8,
                searched_absolute_strides=[90, 100], scanned_streams_by_depth=decoded,
                control=control_matches[0], matches=found)


def inspect_image(image, left, right, fighter_anchors):
    streams = list(iter_packed_streams(image))
    packed = []
    packed_fighters = []
    packed_relocated = []
    packed_consumers = []
    for offset, codec, data in streams:
        findings = scan(data, left, right)
        if findings:
            packed.append(dict(stream_offset=offset, codec=codec, matches=findings,
                               sha256=sha256(data).hexdigest()))
        fighters = scan_fighters(data, *fighter_anchors)
        if fighters:
            packed_fighters.append(dict(stream_offset=offset, codec=codec, matches=fighters))
        relocated = scan_relocated_scene_neighbours(data)
        if relocated:
            packed_relocated.append(dict(stream_offset=offset, codec=codec, matches=relocated))
        consumers = scan_geometry_consumers(data)
        if consumers:
            packed_consumers.append(dict(stream_offset=offset, codec=codec, matches=consumers))
    return dict(sha256=sha256(image).hexdigest(), checked_streams=len(streams),
                direct=scan(image, left, right), packed=packed,
                fighter_pairs=scan_fighters(image, *fighter_anchors), packed_fighter_pairs=packed_fighters,
                relocated_geometry=scan_relocated_scene_neighbours(image), packed_relocated_geometry=packed_relocated,
                geometry_consumers=scan_geometry_consumers(image), packed_geometry_consumers=packed_consumers)


def inspect():
    engine = DISK[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    start = 0x4A4B - ORIGIN
    end = start + SCENE_LAYOUT.size
    left, right = engine[start - 16:start], engine[end:end + 16]
    assert left == bytes.fromhex('eda0eda0eda0d115010000093d20b6c9')
    assert right == bytes.fromhex('3a8b4c3db72804328b4cc93e32328b4c')
    original_record = engine[start:end]
    assert SCENE_LAYOUT.unpack(original_record) == (92, 90, 58, 203, 11, 0, 0, 0xA100, 11, 0)
    assert len(payload(30)) == 92 * 203
    consumers = scan_geometry_consumers(engine)
    assert len(consumers) == 1 and consumers[0]['scene_base'] == 0x4A4B
    sites = consumers[0]['sites']
    assert [(row['role'], row['file_offset'] + ORIGIN) for row in sites] == [
        ('horizontal_limit', 0x48E8), ('vertical_limit', 0x48F5),
        ('prepare_pages', 0x492D), ('show_viewport', 0x4974),
    ]
    # Контроль меняет порядок процедур и переносит все обращения к полям.
    old_base, new_base = 0x4A4B, 0x5100
    pieces = []
    for row in reversed(sites):
        raw = bytes.fromhex(row['bytes'])
        for field in (0, 2, 4, 8, 10, 12):
            raw = raw.replace((old_base + field).to_bytes(2, 'little'),
                              (new_base + field).to_bytes(2, 'little'))
        pieces.append(raw)
    relocated_controls = scan_geometry_consumers(b''.join(pieces))
    assert len(relocated_controls) == 1 and relocated_controls[0]['scene_base'] == new_base
    assert not scan_geometry_consumers(b''.join(pieces[:-1]))

    sample = SCENE_LAYOUT.pack(100, 97, 65, 205, 13, 1, 0xB7, 0xA200, 15, 0x1234)
    test = scan(left + sample + right, left, right)
    assert len(test) == 1 and test[0]['rows'] == 205 and test[0]['unknown_0B'] == 0xB7
    assert test[0]['geometry_consistent']
    assert not scan(left + sample + right[:-1], left, right)
    moved_timer = right.replace(bytes.fromhex('8b4c'), bytes.fromhex('c15f'))
    moved_timer = moved_timer[:6] + b'\x08' + moved_timer[7:]
    assert not scan(left[:-2] + sample + moved_timer, left, right)
    assert scan_relocated_scene_neighbours(left[:-2] + sample + moved_timer) == [
        dict(image_offset=14, hex=sample.hex(), matched_anchors=['timer_start'])]
    assert scan_relocated_scene_neighbours(left[:-2] + b'\xF0\xC9' + sample) == [
        dict(image_offset=16, hex=sample.hex(), matched_anchors=['mask_copy_end'])]
    other_rows = sample[:6] + b'\x00\x00' + sample[8:]
    assert scan_relocated_scene_neighbours(other_rows + moved_timer) == [
        dict(image_offset=0, hex=other_rows.hex(), matched_anchors=['timer_start'])]

    first = FIGHTERS_START - ORIGIN
    last = first + 2 * FIGHTER_SIZE
    original_pair = engine[first:last]
    fighter_anchors = (engine[first - 16:first], engine[last:last + 16])
    assert fighter_anchors == (bytes.fromhex('32202020202043424433202020202043'),
                               bytes.fromhex('3a574a214f4abed03c32574ac93a554a'))
    test_pair = bytearray(original_pair)
    fields = ((8, 0x16), (10, 0x32), (29, 0xC0))
    for index in range(2):
        for offset, value in fields:
            test_pair[index * FIGHTER_SIZE + offset] = value + index
    prefix, suffix = fighter_anchors
    variant = scan_fighters(prefix + test_pair + suffix, *fighter_anchors)
    assert len(variant) == 1 and variant[0]['image_offset'] == len(prefix)
    assert [(row['unknown08'], row['unknown0A'], row['action_flags']) for row in variant[0]['fighters']] == [
        (0x16, 0x32, 0xC0), (0x17, 0x33, 0xC1)]
    assert not scan_fighters(prefix[1:] + test_pair + suffix, *fighter_anchors)
    assert not scan_fighters(prefix + test_pair + suffix[:-1], *fighter_anchors)

    original = inspect_image(DISK, left, right, fighter_anchors)
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    manifest = json.loads((archives / 'Manifest.json').read_bytes())
    members = []
    raster_images = [('original.trd', DISK)]
    for entry in manifest['archives']:
        archive_path = ROOT / entry['path']
        assert sha256(archive_path.read_bytes()).hexdigest() == entry['sha256']
        with ZipFile(archive_path) as bundle:
            for member in entry['members']:
                name = member['name']
                if name.lower().endswith(('.scl', '.trd')):
                    data = bundle.read(name)
                    raster_images.append((name, data))
                    result = inspect_image(data, left, right, fighter_anchors)
                    assert result['sha256'] == member['sha256']
                    if name == 'MKDEMO2.SCL':
                        assert data[:8] == b'SINCLAIR' and data[8] > 16
                        slot = 16
                        file_header = data[9 + 14 * slot:23 + 14 * slot]
                        assert file_header == b'ENGINE  C' + bytes.fromhex('00805B1011')
                        file_start = 9 + 14 * data[8] + 256 * sum(data[22:22 + 14 * slot:14])
                        assert len(result['fighter_pairs']) == 1
                        assert result['fighter_pairs'][0]['image_offset'] == file_start + first
                        result['fighter_pair_catalogue_owner'] = dict(slot=slot, name='ENGINE.C',
                            file_start=file_start, file_offset=first, catalogue_parameter=0x8000, runtime_origin=ORIGIN)
                    members.append(dict(archive=archive_path.name, member=name, **result))
    assert len(members) == 11
    assert [row['image_offset'] for row in original['direct']] == [DISK_OFFSET + start]
    assert [row['image_offset'] for row in original['fighter_pairs']] == [DISK_OFFSET + first]
    assert {row['member']: len(row['direct']) for row in members if row['direct']} == {'MKDEMO2.SCL': 1}
    assert {row['member']: len(row['fighter_pairs']) for row in members if row['fighter_pairs']} == {'MKDEMO2.SCL': 1}
    assert {row['member']: len(row['geometry_consumers']) for row in members if row['geometry_consumers']} == {
        'MKDEMO2.SCL': 1}
    for image in (original, *members):
        assert not image['packed']
        assert all(row['hex'] == original_record.hex() for row in image['direct'])
        assert not image['packed_fighter_pairs']
        assert not image['packed_relocated_geometry']
        assert not image['packed_geometry_consumers']
        assert len(image['geometry_consumers']) == len(image['direct'])
        for cluster, scene in zip(image['geometry_consumers'], image['direct'], strict=True):
            assert cluster['scene_base'] == consumers[0]['scene_base']
            assert [row['file_offset'] - scene['image_offset'] for row in cluster['sites']] == [
                row['file_offset'] - start for row in sites]
        assert [row['image_offset'] for row in image['relocated_geometry']] == [
            row['image_offset'] for row in image['direct']]
        for match in image['fighter_pairs']:
            assert match['hex'] == original_pair.hex()
            assert [(row['side'], row['bar_base']) for row in match['fighters']] == [(0, 0xC000), (1, 0xD000)]
            assert all(row['unknown08'] == row['unknown0A'] == row['action_flags'] == 0 for row in match['fighters'])
    return dict(passed=True, original=original, members=members, scene_address=0x4A4B,
                left_anchor=left.hex(), right_anchor=right.hex(),
                scene_parameters_wildcard_bytes=SCENE_LAYOUT.size,
                new_height_and_nonzero_offset_0B_detected=True,
                independent_one_sided_anchors_with_relocation_controls_passed=True,
                independent_consumer_signatures_with_relocation_and_permutation_passed=True,
                additional_geometries_from_single_relocatable_anchor=False,
                fighter_anchors=[value.hex() for value in fighter_anchors],
                fighter_pair_address=FIGHTERS_START, fighter_pair_wildcard_bytes=2 * FIGHTER_SIZE,
                control_both_records_accept_altered_unknown_bytes_and_flags=True,
                initial_scene_raster_bytes=len(payload(30)),
                scene_raster_variants=compare_scene_raster_variants(payload(30), raster_images),
                all_possible_formats_covered=False, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ArchiveSceneGeometryVariantsInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Найдены две копии геометрии и две копии пары записей бойцов')
