"""Визуальные гипотезы раскладки BD2, без назначения геометрии игровому ресурсу.

Документация: ../../../Docs/FighterAssets.md#визуальные-гипотезы-хвоста-bd2
"""
from hashlib import sha256
import json
from pathlib import Path

from PIL import Image, ImageDraw
from FighterAssetData import ROOT, original, decode


def transform(raw, width, height, mirror, flip):
    reverse = bytes(int(f'{value:08b}'[::-1], 2) for value in range(256))
    rows = [raw[y * 2 * width:(y + 1) * 2 * width] for y in range(height)]
    if mirror:
        rows = [b''.join(bytes((reverse[row[index]], reverse[row[index + 1]]))
                         for index in range(2 * width - 2, -1, -2)) for row in rows]
    return b''.join(rows[::-1] if flip else rows)


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    bar, banks = original()
    for slot, data in [(39, bar)] + [(40 + index, data) for index, data in enumerate(banks)]:
        start = entries[slot]['offset']
        assert data == disk[start:start + entries[slot]['length']]
    _, _, sprites, ends = decode(bar, banks)
    tail = banks[2][ends[2]:]
    assert ends[2] == 0x3CA8 and len(tail) == 720
    assert tail == (ROOT / 'Source/Resources/42_BD2/UnindexedMaskPixelPairs.bin').read_bytes()
    parent_bytes = (reports / 'FighterUnindexedTailGeometryInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    assert parent['passed'] and parent['BD2_tail_sha256'] == sha256(tail).hexdigest()
    widths = [2, 3, 4, 5, 6, 8, 9, 10, 12]
    sheet = Image.new('RGB', (720, 1194), '#e4e4e4')
    draw = ImageDraw.Draw(sheet)
    for index, width in enumerate(widths):
        height = 360 // width
        assert width * height == 360
        sprite = Image.new('RGB', (8 * width, height))
        for y in range(height):
            for x in range(8 * width):
                offset = 2 * ((height - 1 - y) * width + x // 8)
                mask, pixels = tail[offset:offset + 2]
                bit = 128 >> (x & 7)
                color = (150, 150, 150) if ((x // 4 + y // 4) & 1) else (180, 180, 180)
                if not mask & bit:
                    color = (255, 255, 255) if pixels & bit else (0, 0, 0)
                sprite.putpixel((x, y), color)
        left, top = (index % 3) * 240, (index // 3) * 398
        draw.text((left + 10, top + 7), f'width={width} bytes ({8 * width}px), height={height}', fill='black')
        sheet.paste(sprite.resize((sprite.width * 2, sprite.height * 2), Image.Resampling.NEAREST), (left + 10, top + 28))
    image_path = ROOT / 'Tools/Disasm/Research/Evidence/Bd2TailGeometryCandidates.png'
    sheet.save(image_path)
    matches = []
    # Сравнение гипотезы 6 на 60 во всех четырёх отражениях с непрерывными фрагментами исходных BD.
    for mirror in (False, True):
        for flip in (False, True):
            candidate = transform(tail, 6, 60, mirror, flip)
            positions = []
            for bank, raw in enumerate(banks):
                start = 0
                while (found := raw.find(candidate, start)) >= 0:
                    positions.append(dict(bank=bank, file_offset=found))
                    start = found + 1
            matches.append(dict(horizontal_mirror=mirror, vertical_flip=flip, matches=positions))
    assert matches[0]['matches'] == [dict(bank=2, file_offset=0x3CA8)]
    assert all(not row['matches'] for row in matches[1:])
    same_extent = []
    for bank, offset, width, height in sprites:
        if 2 * width * height == len(tail):
            data = banks[bank][offset:offset + len(tail)]
            same_extent.append(dict(bank=bank, file_offset=offset, width_bytes=width, height=height,
                                    differing_bits=sum((a ^ b).bit_count() for a, b in zip(data, tail))))
    assert same_extent == [dict(bank=0, file_offset=0x2F7A, width_bytes=6, height=60, differing_bits=1069)]
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_geometry_report_sha256=sha256(parent_bytes).hexdigest(),
        tail_sha256=sha256(tail).hexdigest(), displayed_width_bytes=widths,
        image_path=image_path.relative_to(ROOT).as_posix(), image_sha256=sha256(image_path.read_bytes()).hexdigest(),
        row_order_displayed='bottom_up_single_frame_hypothesis', scale=2,
        transforms_of_6_by_60_hypothesis=matches, known_frames_with_same_byte_length=same_extent,
        visual_6_by_60_candidate_is_not_geometry_proof=True, descriptor_or_consumer_for_tail_proved=False,
        original_resources_modified=False, CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'Bd2TailVisualCandidatesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, displayed_candidates=len(widths), mirror_duplicate_found=False,
                         known_same_size_frame_differing_bits=1069)))


if __name__ == '__main__':
    main()
