"""Проверка исходных округлённых окружностей, ограничителей и восьмифазных сдвигов."""
from hashlib import sha256
from math import cos, sin, tau
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'Tools/Disasm'))
from InspectZ80 import entry
from AnimatedVariantTables import PATHS,SPRITES,render


def check_marker_layers(raw):
    """Сравнение рисунков систем и планет в каждой физической фазе KARTA."""
    def phase_rows(address, size, count, phase):
        start = address - 0xC000 + size * phase
        return [int.from_bytes(raw[i:i+2], 'big') for i in range(start,start+2*count,2)]
    for phase in range(8):
        # Проверка совпадения квадратов маршрута при совмещённых центрах.
        route = phase_rows(0xCE43,16,7,phase)
        small = phase_rows(0xCD63,6,3,phase)
        assert route == [0,0] + [word>>2 for word in small] + [0,0]
        # Проверка XOR двух одновременных маркеров одной позиции маршрута.
        cursor = phase_rows(0xCF43,16,7,phase)
        assert all((a & b)==0 for a,b in zip(route,cursor))
        combined = [a^b for a,b in zip(route,cursor)]
        assert combined == [v<<(8-phase) for v in (0,0x38,0x7C,0x6C,0x7C,0x38,0)]
        # Геометрическая проверка соответствия центров, карты показываются раздельно.
        for outer,inner,shape in ((0xCFC3,0xCD33,(0x82,0x44,0x28,0x10,0x28,0x44,0x82)),
                                  (0xCDC3,0xCD93,(0x10,0x10,0x10,0xFE,0x10,0x10,0x10))):
            mark=phase_rows(outer,16,7,phase)
            core=[0,0]+[word>>2 for word in phase_rows(inner,6,3,phase)]+[0,0]
            assert not any(a&b for a,b in zip(mark,core))
            assert [a^b for a,b in zip(mark,core)] == [v<<(8-phase) for v in shape]
    return dict(phases=8,route_matches_centered_planet=True,route_disjoint_from_cursor=True,
                current_and_selected_shapes_checked=True,combined_display_claimed=False)


def main():
    karta = entry(7)
    raw = (ROOT / (karta['path'] + '.sectors.bin')).read_bytes()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    assert raw == disk[karta['offset']:karta['offset'] + len(raw)]
    rows = []
    for radius, address in PATHS:
        begin = address - 0xC000
        count = 4 * radius
        points = [tuple(value if value < 128 else value - 256 for value in raw[offset:offset + 2])
                  for offset in range(begin, begin + 2 * count, 2)]
        values = set(points)
        assert points[0] == (radius, 0) and len(values) == count and raw[begin + 2 * count] == 0x80
        assert all((-y, x) in values and max(abs(x), abs(y)) <= radius for x, y in points)
        assert max(max(abs(x - a), abs(y - b)) for (x, y), (a, b) in zip(points, points[1:] + points[:1])) == 2
        margin = 0.5
        for index, (x, y) in enumerate(points):
            angle = tau * index / count
            ideal_x, ideal_y = radius * cos(angle), radius * sin(angle)
            assert (x, y) == (round(ideal_x), round(ideal_y)), (radius, index)
            margin = min(margin, 0.5 - abs(x - ideal_x), 0.5 - abs(y - ideal_y))
        assert margin > 0.000001
        distances = [x * x + y * y for x, y in points]
        rows.append(dict(radius_name=radius, points=count,
            squared_distance_min=min(distances), squared_distance_max=max(distances),
            minimum_half_pixel_boundary_distance_millionths=int(margin * 1_000_000)))
    for _, address in SPRITES:
        begin = address - 0xC000
        for phase in range(8):
            for row in range(3):
                initial = begin + 2 * row
                phased = initial + 6 * phase
                assert int.from_bytes(raw[phased:phased + 2], 'big') == int.from_bytes(raw[initial:initial + 2], 'big') >> phase
    texts, _ = render(raw)
    assert len(texts) == 10 and sum(row['points'] for row in rows) == 348
    report = dict(passed=True, original_disk_sha256=manifest['sha256'], paths=rows, path_points=348,
        path_terminators=6, sprite_phases=32, sprite_row_words=96, physical_bytes=894,
        marker_layers=check_marker_layers(raw),
        fourfold_path_symmetry=True, exact_euclidean_radius_claimed=False, all_phase_words_shifted_from_phase_zero=True,
        all_circle_samples_match_nearest_integer=True, angular_step_degrees='90 / radius',
        historical_generation_method_proved=False,
        method='original_physical_paths_byte_terminators_and_three_row_phase_words', assembly_executed=False)
    (ROOT / 'Tools/Disasm/Reports/AnimatedVariantTablesVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
