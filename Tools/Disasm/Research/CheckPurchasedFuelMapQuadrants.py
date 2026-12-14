"""Четыре квадранта дуги при центрировании на исходных точках сектора.

Документация: ../../../Docs/ArcWorkspace.md#четыре-квадранта-на-точках-исходного-сектора
"""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from unittest.mock import patch

from CheckBootBankFileReads import check_intro_transition, watch_addresses
import CheckPurchasedHyperJump as station
from CheckPurchasedFuelMapQuadrant import BANKS, QUADRANT, RADIUS
from CheckStationFlightCycle import DISK, ROOT, payload
from CheckStationMapStackOrigin import observer_controls


# Ближайшая ненулевая по расстоянию доступная точка каждого квадранта.
TARGETS = ((250, 68), (205, 50), (246, 114), (234, 85))


def inspect():
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    symbol_bytes = (ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes()
    symbols = json.loads(symbol_bytes)
    fn = ('OpenMapPanelGroup', 'RebuildInterface', 'CenterKeyAndRefreshMap')
    entries = [symbols[f'Station.{name}.Entry'] for name in fn]
    controls = observer_controls(basic, BANKS)
    karta = payload(7)
    assert karta[0x09E:0x0A4] == bytes.fromhex('32ADDF CDC3DF')
    assert karta[0x1FAD:0x1FAF] == bytes.fromhex('0F28')
    real_call = station.call_station

    def profile(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context, target):
        assert not mark_context
        station.purchase(cpu, (0, 4))
        memory = cpu.memory
        calls = []

        def watch(cpu, pc):
            bank = memory.banks[1]
            before = tuple(bank[0x1FAD:0x1FAF])
            with watch_addresses(cpu, BANKS, BANKS) as accesses:
                real_call(cpu, pc)
            calls.append(dict(PC=pc, before=before, after=tuple(bank[0x1FAD:0x1FAF]),
                              absolute_yx=tuple(bank[0x1FAB:0x1FAD]), accesses=accesses))

        with patch.object(station, 'call_station', watch):
            current, selected, distance = station.select_map_key(cpu, ports, symbols, target)
        assert [row['PC'] for row in calls] == entries
        assert calls[0]['before'] == calls[0]['after'] == (0x0F, 0x28)
        dx, dy = current[2] - selected[2], selected[3] - current[3]
        quadrant = int(dx >= 0) | (int(dy >= 0) << 1)
        assert calls[-1]['after'] == (quadrant, 12), (target, calls)
        assert calls[-1]['absolute_yx'] == (abs(dy), abs(dx))
        for row in calls:
            quadrant_events = [(mode, pc) for mode, address, pc in row['accesses'] if address == QUADRANT]
            if quadrant_events:
                assert quadrant_events[0] == ('write', 0xC09E)
                assert all(mode == 'read' for mode, _ in quadrant_events[1:])
        assert [(mode, pc) for mode, addr, pc in calls[-1]['accesses'] if addr == QUADRANT] == [
            ('write', 0xC09E), ('read', 0xDFE6), ('read', 0xE20C), ('read', 0xE20C)]
        return dict(original_key=current.hex(), selected_key=selected.hex(), measured_distance=distance,
                    coordinate_differences=[dx, dy], quadrant=quadrant, calls=calls)

    cases = []
    for target in TARGETS:
        def flight_check(*args, **kwargs):
            return profile(*args, **kwargs, target=target)

        with redirect_stdout(io.StringIO()):
            result = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=flight_check)
        cases.append(result['flight_transition'])
    assert [row['quadrant'] for row in cases] == [0, 1, 2, 3]
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                original_karta_sha256=sha256(karta).hexdigest(), symbols_sha256=sha256(symbol_bytes).hexdigest(),
                observer_controls=controls, profiles=cases, fuel_written_by_original_market_code=True,
                eligible_ship_budget_and_station_call_arguments_prepared=True,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/PurchasedFuelMapQuadrantsVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены все четыре квадранта после покупки топлива и выбора исходной точки')
