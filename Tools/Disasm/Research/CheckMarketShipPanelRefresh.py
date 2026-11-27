"""Полная рыночная цепочка RefreshShipPanels с исходным IM2 и оракулом цен.

Документация: ../../../Docs/ShipPreviewCallbacks.md#рыночное-отложенное-обновление
"""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import argparse

from ProbeShipPreviewCallbacks import Fixture, ROOT, make_context, payload, put
from CheckWorldSignature import signature, logical_flags
from PreviewPriceOracle import calculate
from skoolkit.simulator import Simulator
from skoolkit.simutils import PC, SP, I, IFF, IM


def inspect(missing_preview=False):
    producer_hash = sha256(Path(__file__).read_bytes()).hexdigest()
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    raw = payload(6)
    assert raw == disk[entries[6]['offset']:entries[6]['offset'] + len(raw)]
    # Подготовка матрицы настоящим префиксом StartStation, данные D3D не подменяются единичной матрицей вручную.
    initialized = [0] * 65536
    initialized[0xC000:0xC000 + len(raw)] = raw
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    boot = next(region['instructions'] for region in flow if region['name'] == 'StationBoot')
    initialization = [row for row in boot if 0x40E0 <= row['address'] < 0x4107]
    following = 0x40E0
    for row in initialization:
        code = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(code)] == code and row['address'] == following
        initialized[row['address']:row['address'] + len(code)] = code
        following += len(code)
    assert following == 0x4107
    Simulator(initialized).run(start=0x40E0, stop=0x4107)
    assert [initialized[0xC20D + 2 * index] for index in range(9)] == [127, 0, 0, 0, 127, 0, 0, 0, 127]
    station, map_source, base = make_context()
    # Проверка обоих остальных физических файлов, используемых общей банковой фикстурой.
    for slot, source in ((4, station), (7, map_source)):
        offset = entries[slot]['offset']
        assert source == disk[offset:offset + len(source)]
    base[4] = initialized[0xC000:0x10000]
    # Подбор входных ключей независимой формулой, исходный банковый DescribeCurrentKey исполняется в каждом сценарии.
    keys = {}
    for variant in range(8):
        for low in range(256):
            key = (0x4B38, 0x4A00 | low, variant)
            keys.setdefault(signature(*key)['size'], key)
        if len(keys) == 16:
            break
    assert set(keys) == set(range(1, 17))
    function_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(function_bytes)
    addresses = {row['name']: row['address'] for row in functions if row['region'] == 'Station'}
    begin, end = addresses['BeginScreenUpdate'], addresses['EndScreenUpdate']
    cases, total_wakes = [], 0
    profiles = [(level, selector, selected_row, description, preview, page)
                for level, selector, description, preview, page in product(
                    range(1, 17), (0, 1), (False, True),
                    ('missing',) if missing_preview else ('active', 'disabled', 'alias'), (0x10, 0x18))
                for selected_row in range((6 if selector == 0 else 4) - base[2][0x14BC + 2 * (level - 1) + selector])]
    for level, selector, selected_row, description, preview, page in profiles:
        # Выбор доступной строки, SetupPreviewModel позднее прибавляет к ней рыночную базу.
        fixture = Fixture(base, selector, selected_row, page=page)
        memory, registers = fixture.memory, fixture.sim.registers
        memory[0x79DD] = 0
        first, second, variant = keys[level]
        put(memory, 0x983F, first.to_bytes(2, 'little') + second.to_bytes(2, 'little') + bytes((variant,)))
        pointer = 0x5F00 if preview == 'alias' else 0x6877
        if preview == 'disabled':
            memory[0x6877] = 0xC9
        if preview == 'alias':
            put(memory, pointer, (0x21, 26, 0))
        items = ([] if missing_preview else [pointer]) + [0x67E0] + ([0x6945] if description else [])
        put(memory, 0xF3DE, b''.join(value.to_bytes(2, 'little') for value in items) + bytes((1, 1)))
        memory[0x68EB], memory[0x9E78] = 255, 0
        expected_base = memory[0x94BC + 2 * (level - 1) + selector]
        observed = dict(events=[], descriptor_calls=0, price_calls=0, price_returns=0,
                        append_entries=0, candidate_executions=0)
        pending = None

        def observe(current, pc):
            nonlocal pending
            m, r = current.memory, current.sim.registers
            if pc in (begin, 0x67E0, 0x6945, 0x6877, end):
                observed['events'].append(pc)
            if pc == begin:
                observed['screen_before'] = bytes(m.banks[5][:6912])
            if pc == 0xA464:
                observed['descriptor_calls'] += 1
            if pc == 0xE0C5:
                assert pending is None and m.o7ffd & 7 == 4
                assert r[0] == selector and r[6] == 0 and r[16] == expected_base
                oracle = calculate(bytearray(m[0:65536]), selector, 0, expected_base,
                                   r[2] * 256 + r[3], r[4] * 256 + r[5])
                pending = (m[r[SP]] + 256 * m[r[SP] + 1], oracle)
                observed['price_calls'] += 1
            elif pending is not None and pc == pending[0]:
                _, oracle = pending
                hl, de, bc, a, flags, count, count_flags, x, y = oracle['registers']
                assert tuple(r[:8]) == (a, flags, bc >> 8, bc & 255, de >> 8, de & 255, hl >> 8, hl & 255)
                assert (r[16], r[17], m[0x6320], m[0x6321]) == (count, count_flags, x, y)
                assert bytes(m[0x4000:0x5B00]) == oracle['screen']
                assert bytes(m.banks[4]) == oracle['bank']
                observed['hover_rows'] = count
                assert count == (6 if selector == 0 else 4) - expected_base and selected_row < count
                observed['price_returns'] += 1
                pending = None
            if pc == 0x68E1:
                assert r[4] * 256 + r[5] == 26
                observed['move_candidate_HL'] = r[6] * 256 + r[7]
                observed['candidate_bank0_bytes'] = bytes(m[observed['move_candidate_HL']:observed['move_candidate_HL'] + 3]).hex()
            if pc == 0xBE7F:
                observed['append_entries'] += 1
            if m.o7ffd & 7 == 0 and pc == observed.get('move_candidate_HL'):
                observed['candidate_executions'] += 1
            if pc == 0xE07F:
                assert m.o7ffd & 7 == 4 and r[0] == selector
                assert m[0xCDC6] == 4 * (expected_base + selected_row) + 28 * selector
            if pc == end:
                assert bytes(m.banks[7][:6912]) == observed['screen_before']
                assert m.o7ffd == 0x18

        result = fixture.run(0x68EA, observe)
        appended = observed['move_candidate_HL'] if missing_preview else pointer
        wanted = [0x67E0] + ([0x6945] if description else []) + [appended]
        assert observed['events'] == [begin, 0x67E0] + ([0x6945] if description else []) + ([0x6877] if preview in ('active', 'disabled') else []) + [end]
        assert bytes(memory[0xF3DE:0xF3DE + 2 * len(wanted) + 2]) == b''.join(value.to_bytes(2, 'little') for value in wanted) + bytes((1, 1))
        assert pending is None and observed['descriptor_calls'] == observed['price_calls'] == observed['price_returns'] == 1
        assert observed['append_entries'] == int(missing_preview) and observed['candidate_executions'] == 0
        assert memory[0x67D2] == observed['hover_rows'] and memory[0x68EB] == 0
        expected_flags = int(appended < 0x6877) if missing_preview else 0x0C if preview == 'active' else 0x50 if preview == 'disabled' else 1
        assert (registers[0], registers[1], registers[SP]) == (0x10, expected_flags, 0x8000)
        assert memory.o7ffd == memory[0x6306] == 0x10 and memory[0x9B16] == 0
        assert (registers[I], registers[IFF], registers[IM]) == (0x80, 1, 2)
        callback = memory[0x9A89] + 256 * memory[0x9A8A]
        assert callback == (0x68EA if preview == 'active' else 0x9A58)
        assert result['wakes'] == 1 + int(description) + 2 * (preview == 'active')
        if missing_preview:
            assert appended >= 0x6877
            assert registers[6] * 256 + registers[7] == appended and registers[4] * 256 + registers[5] == 0x6877
        total_wakes += result['wakes']
        cases.append(dict(level=level, selector=selector, model=expected_base + selected_row, selected_row=selected_row, description=description,
                          preview=preview, page=page, market_base=expected_base,
                          hover_rows=observed['hover_rows'], move_candidate_HL=observed['move_candidate_HL'],
                          candidate_bank0_bytes=observed['candidate_bank0_bytes'],
                          append_entries=observed['append_entries'], candidate_executions=observed['candidate_executions'],
                          IRQ_wakes=result['wakes']))
    assert len(cases) == (368 if missing_preview else 1104)
    assert total_wakes == (552 if missing_preview else 2392)
    assert {row['model'] for row in cases if row['selector'] == 0} == set(range(6))
    assert {row['model'] for row in cases if row['selector'] == 1} == set(range(4))
    helpers = ('ProbeShipPreviewCallbacks.py', 'CheckRowHighlight.py', 'CheckWorldSignature.py',
               'PreviewPriceOracle.py', 'CheckScreenUpdate.py', 'CheckStationInterrupt.py')
    assert sha256(Path(__file__).read_bytes()).hexdigest() == producer_hash
    return dict(passed=True, producer_sha256=producer_hash,
                original_disk_sha256=manifest['sha256'], cases=cases, total_cases=len(cases),
                control_flow_sha256=sha256(flow_bytes).hexdigest(),
                functions_sha256=sha256(function_bytes).hexdigest(),
                original_station_map_and_D3D_sources_checked=True,
                IM2_wakes=total_wakes, all_16_levels=True, both_selectors=True,
                original_matrix_initialization_executed=True, independent_price_screen_and_bank_checked=True,
                complete_existing_key_refresh_executed=not missing_preview,
                complete_missing_key_refresh_executed=missing_preview, missing_key_append_tested=missing_preview,
                helper_sha256={name: sha256(Path(__file__).with_name(name).read_bytes()).hexdigest() for name in helpers},
                source_sha256=sha256((ROOT / 'Source/Station/RefreshShipPanels.asm').read_bytes()).hexdigest(),
                parameters_and_list_prepared_as_fixture=True, whole_disk_boot_executed=False,
                IRQ_only_at_explicit_HALTs=True, music_disabled=True,
                whole_final_frame_independent_bitmap_oracle=False, all_gameplay_or_IRQ_timings_proved=False,
                interface_Flags_bit3_global_role_proved=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--missing-preview', action='store_true')
    args = parser.parse_args()
    report = inspect(missing_preview=args.missing_preview)
    name = 'MissingShipPreviewMarketRefreshVerification.json' if args.missing_preview else 'MarketShipPanelRefreshVerification.json'
    (ROOT / 'Tools/Disasm/Reports' / name).write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: report[key] for key in ('passed', 'total_cases', 'IM2_wakes')}))
