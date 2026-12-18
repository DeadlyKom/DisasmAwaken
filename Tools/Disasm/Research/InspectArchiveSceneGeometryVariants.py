"""Поиск вариантов геометрии сцены по соседнему машинному коду ENGINE.

Документация: ../../../Docs/Scene1PixelPairs.md#поиск-других-машинных-геометрий
"""
from hashlib import sha256
import json
import re
from struct import Struct
from zipfile import ZipFile

from CheckArchiveEngineSource import DISK_OFFSET, ORIGIN, PHYSICAL_SIZE
from CheckMissionOfferArchivePresence import iter_packed_streams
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


def inspect_image(image, left, right, fighter_anchors):
    streams = list(iter_packed_streams(image))
    packed = []
    packed_fighters = []
    packed_relocated = []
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
    return dict(sha256=sha256(image).hexdigest(), checked_streams=len(streams),
                direct=scan(image, left, right), packed=packed,
                fighter_pairs=scan_fighters(image, *fighter_anchors), packed_fighter_pairs=packed_fighters,
                relocated_geometry=scan_relocated_scene_neighbours(image), packed_relocated_geometry=packed_relocated)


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
    for entry in manifest['archives']:
        archive_path = ROOT / entry['path']
        assert sha256(archive_path.read_bytes()).hexdigest() == entry['sha256']
        with ZipFile(archive_path) as bundle:
            for member in entry['members']:
                name = member['name']
                if name.lower().endswith(('.scl', '.trd')):
                    data = bundle.read(name)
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
    for image in (original, *members):
        assert not image['packed']
        assert all(row['hex'] == original_record.hex() for row in image['direct'])
        assert not image['packed_fighter_pairs']
        assert not image['packed_relocated_geometry']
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
                additional_geometries_from_single_relocatable_anchor=False,
                fighter_anchors=[value.hex() for value in fighter_anchors],
                fighter_pair_address=FIGHTERS_START, fighter_pair_wildcard_bytes=2 * FIGHTER_SIZE,
                control_both_records_accept_altered_unknown_bytes_and_flags=True,
                initial_scene_raster_bytes=len(payload(30)),
                all_possible_formats_covered=False, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ArchiveSceneGeometryVariantsInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Найдены две копии геометрии и две копии пары записей бойцов')
