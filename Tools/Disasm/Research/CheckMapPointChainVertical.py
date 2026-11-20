"""Полная цепочка с настоящим установщиком окна, вертикальными и угловыми пересечениями.

Документация: ../../../Docs/MapPointChain.md
"""
import collections
import json
import random
import sys
from CheckMapPointChain import ROOT, make_context, points, bitmap_address
from CheckClipGeometry import expected as clip_expected, classify
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers
from CheckPreviewFrame import FrameRefreshTrace
from CheckSignedDivision import expected as divide_expected
from PreviewEdgeRasterOracle import registers as raster_registers
from CheckWorldSignature import logical_flags
from MapClipRegisterOracle import dispatch_context


def encoded(point, profile):
    code = classify(point, profile)
    return ((~code & 15) << 4) | code


def vertical_clip_alt(first, second, profile):
    # Расчёт AF' последнего полного пересечения Top/Bottom с учётом обмена внутренней первой точки.
    if classify(first, profile) == 0:
        first, second = second, first
    x1, y1 = first
    x2, y2 = second
    last_code = classify(second, profile) or classify(first, profile)
    assert last_code in (4, 8)
    boundary = 0 if last_code == 8 else profile[1]
    number = (y1 - boundary) * (x1 - x2)
    divisor = y2 - y1
    assert divisor and abs(number) < 0x80000000 and abs(divisor) < 32768
    quotient, _, flags, _, _, _ = divide_expected(number, divisor,
        int((y2 & 65535) < (y1 & 65535)), int(number < 0), 0)
    return quotient & 255, flags


def main(corners=False):
    _, source, banks = make_context()
    original = bytearray(65536)
    original[0x4000:0x8000] = bytes(banks[5])
    original[0x8000:0xC000] = bytes(banks[2])
    original[0xC000:0xC000 + len(source)] = source
    initial = get_registers({'SP': 0x7FFE, 'HL': 0x993D, 'DE': 0x9970,
        'BC': 0x36C9, 'AF': 0x5A5D, 'IX': 0x2468, 'IY': 0x5C3A,
        '^HL': 0x369C, '^DE': 0x47AD, '^BC': 0x58BE, '^AF': 0x69CF}, None, False)
    memory = original.copy()
    sim = Simulator(memory)
    baseline = bytes((i * 73 + (i >> 5) * 19 + 17) & 255 for i in range(6912))
    rng = random.Random(0xD1AC175)
    cases = accepted = pixels = edges = 0
    outcomes = collections.Counter()
    clip_pairs = collections.Counter()
    flow = json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    rows = []
    for region in flow:
        if region['name'] != 'Map':
            continue
        for row in region['instructions']:
            code = bytes.fromhex(row['hex'])
            size = 4 if code[:2] in (b'\xdd\xcb', b'\xfd\xcb') else 2 if code[0] in (0xCB, 0xDD, 0xED, 0xFD) else 1
            rows.append(dict(address=row['address'], hex=code[:size].hex()))
    refresh = FrameRefreshTrace(rows, 0)
    original_opcodes = refresh.instructions.copy()
    operations = {row['address']: row for region in flow if region['name'] == 'Map' for row in region['instructions']}
    decisions = json.loads((ROOT/'Tools/Disasm/Reports/ClipDecisionPaths.json').read_bytes())
    decision_cases = {(case['first'], case['second']): case for case in decisions['cases']}
    refresh_seeds = set()
    refresh_costs = set()
    full_contexts = early_contexts = clip_alt_checks = normal_primary_contexts = 0
    pending_contexts = collections.Counter()
    # Проверка реальной настройки трёх окон, все пределы лежат внутри bitmap Spectrum.
    for max_x, max_y in ((63, 63), (127, 95), (239, 175)):
        profile = (max_x, max_y, max_x + 1, max_y + 1)
        memory[:] = original
        memory[0x7FFE:0x8000] = bytes([255, 63])
        sim.registers[:] = initial
        sim.registers[4:6] = [240, 248]
        sim.run(start=0xC49B, stop=0x3FFF)
        sim.registers[:] = initial
        sim.registers[6:8] = [max_y, max_x]
        sim.registers[4:6] = [0, 0]
        sim.run(start=0xD0C3, stop=0x3FFF)
        configured = memory.copy()
        for count in range(11):
            for style in range(4):
                for seed in range(16):
                    memory[:] = configured
                    memory[0x4000:0x5B00] = baseline
                    memory[0x7FFE:0x8000] = bytes([255, 63])
                    # Расчёт внешних координат, отдельный угловой профиль допускает выход за обе границы.
                    coordinates = []
                    for index in range(count):
                        if corners:
                            x = rng.randrange(-80, 0) if seed == 2 else rng.randrange(max_x + 1, max_x + 81) if seed == 3 else rng.randrange(-80, max_x + 81)
                        else:
                            x = rng.randrange(max_x + 1)
                        if seed == 0:
                            y = rng.randrange(-80, 0)
                        elif seed == 1:
                            y = rng.randrange(max_y + 1, max_y + 81)
                        else:
                            y = rng.randrange(-80, max_y + 81)
                        coordinates.append((x, y))
                    order = list(range(count))
                    rng.shuffle(order)
                    if count and seed % 5 == 0:
                        order = [rng.randrange(count) for _ in range(count)]
                    records = bytearray()
                    for x, y in coordinates:
                        wx, wy = 0x4000 + x, 0x4000 + y
                        records.extend((wx >> 8, wy >> 8, wx & 255, wy & 255, rng.randrange(256)))
                    record_bytes = records + bytes([0xA7]) * (50 - len(records))
                    header = ((seed & 3) << 6) | (style << 4) | count
                    order_bytes = bytes([header] + [5 * index for index in order] + [0xA7] * (10 - count))
                    memory[0x993D:0x996F] = record_bytes
                    memory[0x9970:0x997B] = order_bytes
                    memory[0x6300:0x6304] = bytes([0, 0, 0x40, 0x40])
                    memory[0xF800:0xF84C] = bytes([0xA7]) * 76
                    common = 15
                    for point in coordinates:
                        common &= classify(point, profile)
                    aggregate = 0
                    for point in coordinates:
                        aggregate |= encoded(point, profile)
                    expected = bytearray(baseline)
                    last_af = last_de = None
                    last_alt = (5 * count, 0x42 | ((5 * count) & 0x28))
                    expected_clip_alts = []
                    expected_clip_contexts = []
                    expected_seen = memory[0xDE39]
                    mode = 'clear' if style == 0 else 'set' if style == 1 else 'xor'
                    # Расчёт принятого интервала независимо от игровой таблицы обработчиков.
                    if count >= 2 and not common:
                        for index in range(count - 1):
                            first, second = coordinates[order[index]], coordinates[order[index + 1]]
                            c1, c2 = classify(first, profile), classify(second, profile)
                            edges += 1
                            if c1 & c2:
                                outcomes['pair_common_reject'] += 1
                                shared = (c1 & c2) << 4
                                last_af = (shared, logical_flags(shared) | 0x10)
                                last_de = second[1] & 65535
                                continue
                            if not (c1 | c2):
                                pair = (first, second)
                                outcomes['inside_pair'] += 1
                            else:
                                projected, kind = clip_expected(first, second, True, profile)
                                clip_pairs[f'{c1:X}:{c2:X}'] += 1
                                outcomes['clip_' + kind] += 1
                                if corners:
                                    clip_context = dispatch_context(first, second, profile, expected_seen, last_alt, decision_cases, operations)
                                    last_alt = clip_context['alt_af']
                                    expected_seen = clip_context['seen']
                                    expected_clip_contexts.append(clip_context)
                                if not projected:
                                    last_af, last_de = clip_context['af'], clip_context['de']
                                    continue
                                assert len(projected) == 2
                                pair = tuple(projected)
                                if not corners:
                                    last_alt = vertical_clip_alt(first, second, profile)
                                    expected_clip_alts.append(last_alt)
                            if pair[0] == pair[1]:
                                last_af = (pair[1][1], 0x42)
                                last_de = (pair[1][1] << 8) | pair[1][0]
                            else:
                                dx = abs(pair[1][0] - pair[0][0])
                                dy = abs(pair[1][1] - pair[0][1])
                                last_de = (max(dx, dy) << 8) | min(dx, dy)
                            accepted += 1
                            for x, y in points(*pair):
                                assert 0 <= x <= max_x and 0 <= y <= max_y
                                address = bitmap_address(y, x // 8) - 0x4000
                                mask = 128 >> (x & 7)
                                if mode == 'clear':
                                    expected[address] &= mask ^ 255
                                elif mode == 'set':
                                    expected[address] |= mask
                                else:
                                    expected[address] ^= mask
                                pixels += 1
                            if pair[0] != pair[1]:
                                context = raster_registers((pair[0][1], pair[0][0]), (pair[1][1], pair[1][0]),
                                    {'clear': 'and', 'set': 'or', 'xor': 'xor'}[mode], expected)
                                last_af, last_alt = context['af'], context['alt_af']
                    sim.registers[:] = initial
                    r = sim.registers
                    initial_r = cases & 255
                    r[15], r[14], r[26], r[27], r[24] = initial_r, initial_r ^ 0xA5, initial_r & 1, initial_r % 3, 0xD1AC
                    before = r.copy()
                    refresh_seeds.add(initial_r)
                    refresh.initial_r = initial_r
                    refresh.m1 = refresh.steps = 0
                    refresh.prefix_counts.clear()
                    refresh.instructions = original_opcodes.copy()
                    clip_index = 0
                    # Проверка реальных изменяемых ядер по концам вызова, полный R включает все помощники.
                    for _ in range(200000):
                        pc = r[24]
                        if pc == 0x3FFF:
                            break
                        if pc == 0xD2D1:
                            if corners:
                                context = expected_clip_contexts[clip_index]
                                assert tuple(r[:2]) == context['af'] and r[4] * 256 + r[5] == context['de'], (profile, count, style, seed, clip_index, r[:8], context)
                                assert tuple(r[16:18]) == context['alt_af'] and memory[0xDE39] == context['seen'], (profile, count, style, seed, clip_index, r[16:18], context)
                            else:
                                assert tuple(r[16:18]) == expected_clip_alts[clip_index]
                            clip_index += 1
                            clip_alt_checks += 1
                        if pc == 0xD2EE:
                            x, y, end_x, end_y = memory[0xDE2B:0xDE2F]
                            if (x, y) != (end_x, end_y):
                                if end_y < y:
                                    x, y, end_x, end_y = end_x, end_y, x, y
                                right, x_major = end_x > x, abs(end_x - x) >= end_y - y
                                site = (0xD3B4 if right else 0xD338) if x_major else (0xD3F3 if right else 0xD377)
                                branch = site + (3 if x_major else 0x1A)
                                opcode = 0xA1 if style == 0 else 0xB1 if style == 1 else 0xA9
                                refresh.instructions[site] = bytes((opcode,))
                                refresh.instructions[branch] = bytes((0x30 if style == 0 else 0x38,))
                        refresh.before(memory, pc, r[15])
                        sim.run()
                        refresh.after(r[15])
                    else:
                        raise AssertionError('Не завершена настроенная цепочка')
                    refresh.finish(r[15])
                    refresh_costs.add(refresh.m1)
                    assert clip_index == len(expected_clip_contexts if corners else expected_clip_alts)
                    wanted = before.copy()
                    wanted[12], wanted[24] = 0x8000, 0x3FFF
                    wanted[15] = (initial_r & 128) | ((initial_r + refresh.m1) & 127)
                    if count < 2:
                        wanted[:2] = [0, 0x54 if count == 0 else 0x42]
                        assert refresh.m1 == (3 if count == 0 else 5)
                    elif common:
                        out_hl, out_de = 0xF801 + 5 * count, 0xF800 + 5 * count
                        wanted[:8] = [common << 4, logical_flags(common << 4) | 0x10,
                            aggregate, classify(coordinates[-1], profile), 0x47, 0xAD, out_hl >> 8, out_hl & 255]
                        wanted[16:24] = [5 * count, 0x42 | ((5 * count) & 0x28), 0x36, 0x40,
                            out_de >> 8, out_de & 255, 0x99, 0x70]
                    elif last_af is not None and last_alt is not None:
                        out_hl, out_ix = 0x9971 + count, 0xF800 + 5 * order[-1]
                        wanted[:8] = [*last_af, 0, 0x40, last_de >> 8, last_de & 255, out_hl >> 8, out_hl & 255]
                        wanted[8:10] = [out_ix >> 8, out_ix & 255]
                        wanted[16:24] = [*last_alt, aggregate, classify(coordinates[-1], profile),
                            0x47, 0xAD, 0xF8, 1 + 5 * count]
                    if count >= 2 and not common:
                        if last_af is not None:
                            assert tuple(r[:2]) == last_af and r[4] * 256 + r[5] == last_de
                            normal_primary_contexts += 1
                        else:
                            pending_contexts['last_clip_reject_main_AF_DE'] += 1
                        if last_alt is None:
                            pending_contexts['AF_prime_after_last_clip'] += 1
                    if count < 2 or common or (last_af is not None and last_alt is not None):
                        assert all(r[index] == wanted[index] for index in range(len(r)) if index != 25), (profile, count, style, seed, r, wanted)
                        full_contexts += 1
                        early_contexts += count < 2 or bool(common)
                    assert r[14] == before[14] and r[26:28] == before[26:28]
                    assert memory[0x4000:0x5B00] == expected, (profile, count, style, seed, coordinates, order)
                    assert memory[0x993D:0x996F] == record_bytes
                    assert memory[0x9970:0x997B] == order_bytes
                    assert sim.registers[12] == 0x8000 and sim.registers[10:12] == initial[10:12]
                    if count >= 2:
                        work = b''.join((x & 65535).to_bytes(2, 'little') + (y & 65535).to_bytes(2, 'little')
                            + bytes([encoded((x, y), profile)]) for x, y in coordinates)
                        assert memory[0xF800:0xF800 + 5 * count] == work
                    cases += 1
    assert cases == 2112 and refresh_seeds == set(range(256))
    assert full_contexts == cases and not pending_contexts
    if corners:
        codes = {int(code, 16) for pair in clip_pairs for code in pair.split(':')}
        assert codes == {0, 1, 2, 4, 5, 6, 8, 9, 10}
        expected_pairs = {f'{first:X}:{second:X}' for first in codes for second in codes
            if not first & second and (first or second)}
        assert set(clip_pairs) == expected_pairs and len(expected_pairs) == 48
    else:
        assert {'0:4', '4:0', '0:8', '8:0', '4:8', '8:4'} <= clip_pairs.keys()
    report = dict(passed=True, cases=cases, edge_pairs=edges, accepted_pairs=accepted,
        pixel_operations=pixels, outcomes=dict(outcomes), clipped_code_pairs=dict(clip_pairs),
        configured_maxima=[[63, 63], [127, 95], [239, 175]],
        actual_table_builder_and_window_setter_executed=True, synthetic_table_alignment_DE=0xF0F8,
        point_count_domain=[0, 10], all_three_pixel_modes=True,
        x_always_inside=not corners, individual_top_bottom_intersections_checked=True,
        full_bitmap_and_attributes_independently_checked=True,
        original_records_and_order_preserved=True, projected_points_and_codes_checked=True,
        full_register_context_proved=full_contexts == cases, corner_intersections_checked=corners,
        all_fixture_register_contexts_checked=full_contexts == cases, full_context_cases=full_contexts,
        early_context_cases=early_contexts, vertical_AF_prime_checked_at_original_return_cases=0 if corners else clip_alt_checks,
        corner_clip_AF_DE_AF_prime_checked_at_original_return_cases=clip_alt_checks if corners else 0,
        register_oracle_uses_original_call_graph_and_independent_arithmetic=corners,
        normal_primary_AF_DE_independently_checked_cases=normal_primary_contexts,
        pending_normal_contexts=dict(pending_contexts),
        all_initial_R_values=True, every_instruction_R_and_original_opcode_checked=True,
        mutable_immediate_operands_checked_each_step=False,
        raster_patches_expected_from_captured_input_points=True,
        observed_full_M1_range=[min(refresh_costs), max(refresh_costs)],
        R_bit7_and_varied_I_IM_IFF_preserved=True, independent_whole_chain_M1_formula=False,
        all_48_directed_noncommon_clip_pairs_checked=corners,
        calls_stubbed=False, irq_executed=False, assembly_executed=False, native_execution=False)
    report_path = 'MapPointChainCornersVerification.json' if corners else 'MapPointChainVerticalVerification.json'
    (ROOT/'Tools/Disasm/Reports'/report_path).write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main(corners='--corners' in sys.argv)
