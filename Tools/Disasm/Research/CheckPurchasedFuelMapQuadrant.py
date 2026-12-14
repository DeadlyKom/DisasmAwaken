"""Порог чтения QuadrantCode при отрисовке карты после покупки топлива.

Документация: ../../../Docs/ArcWorkspace.md#чтение-quadrantcode-после-покупки-топлива
"""

from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
from unittest.mock import patch

from CheckBootBankFileReads import check_intro_transition, watch_addresses
import CheckPurchasedHyperJump as purchase_model
from CheckStationMapStackOrigin import ROOT, observer_controls
from CheckStationFlightCycle import DISK, payload


QUADRANT, RADIUS = 0xDFAD, 0xDFAE
BANKS = {QUADRANT: 1, RADIUS: 1}
PROFILES = ((0, 2), (0, 3), (0, 4), (9, 0))


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    basic_path = 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom'
    dos_path = 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'
    basic, dos = (ROOT / basic_path).read_bytes(), (ROOT / dos_path).read_bytes()
    symbol_bytes = (reports / 'Symbols.json').read_bytes()
    symbols = json.loads(symbol_bytes)
    entries = [symbols[name] for name in ('Station.OpenMapPanelGroup.Entry',
        'Station.RebuildInterface.Entry', 'Station.CenterKeyAndRefreshMap.Entry')]
    controls = observer_controls(basic, BANKS)
    karta = payload(7)
    initial = tuple(karta[QUADRANT - 0xC000:RADIUS - 0xC000 + 1])
    assert initial == (0x0F, 0x28)
    for pc, encoding in ((0xC09E, '32 AD DF CD C3 DF'), (0xDFD8, '3A AE DF FE 09 D8'),
                         (0xDFE6, 'ED 5B AD DF'), (0xE20C, 'ED 5B AD DF')):
        raw = bytes.fromhex(encoding)
        assert karta[pc - 0xC000:pc - 0xC000 + len(raw)] == raw

    original_call = purchase_model.call_station

    def profile(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context, stock):
        assert not mark_context
        prices, other_row = purchase_model.purchase(cpu, stock)
        memory = cpu.memory
        assert tuple(memory[0x988E:0x9890]) == stock
        radius = 3 * (stock[1] or stock[0] // 2)
        calls = []

        def watch_call(cpu, pc):
            bank = cpu.memory.banks[1]
            start = QUADRANT - 0xC000
            before = tuple(bank[start:start + 2])
            with watch_addresses(cpu, BANKS, BANKS) as accesses:
                original_call(cpu, pc)
            calls.append(dict(PC=pc, before=before, after=tuple(bank[start:start + 2]), accesses=accesses))

        with patch.object(purchase_model, 'call_station', watch_call):
            current, selected, distance = purchase_model.select_map_key(cpu, ports, symbols, (234, 85))
        assert [row['PC'] for row in calls] == entries
        assert calls[0]['before'] == calls[0]['after'] == initial and not calls[0]['accesses']
        expected = [('write', RADIUS, 0xC00F), ('read', RADIUS, 0xC044),
                    ('read', RADIUS, 0xC07D), ('write', QUADRANT, 0xC09E), ('read', RADIUS, 0xDFD8)]
        if radius >= 9:
            expected += [('read', QUADRANT, 0xDFE6), ('read', RADIUS, 0xDFE6)]
            expected += [('read', QUADRANT, 0xE20C), ('read', RADIUS, 0xE20C)] * 2
        for index, row in enumerate(calls[1:], 1):
            assert row['before'] == calls[index - 1]['after']
            assert row['after'] == (3, radius)
            assert row['accesses'] == expected, (stock, row)
        return dict(bought_stock=stock, prices=prices, rejected_second_fuel_row=other_row,
                    calculated_radius=radius, current_key=current.hex(), selected_key=selected.hex(),
                    measured_distance=distance, calls=calls)

    profiles = []
    for stock in PROFILES:
        def station(*args, **kwargs):
            return profile(*args, **kwargs, stock=stock)

        with redirect_stdout(io.StringIO()):
            run = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=station)
        profiles.append(run['flight_transition'])
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                original_disk_sha256=sha256(DISK).hexdigest(), symbols_sha256=sha256(symbol_bytes).hexdigest(),
                basic_rom=basic_path, basic_rom_sha256=sha256(basic).hexdigest(),
                trdos_rom=dos_path, trdos_rom_sha256=sha256(dos).hexdigest(),
                station_loaded_via_original_trdos_rom=True, eligible_ship_and_budget_prepared=True,
                fuel_bytes_written_by_original_market_code=True, station_calls_prepared=True,
                map_workspace_not_patched_by_observer=True, observer_controls=controls,
                physical_bank=1, initial_bytes=initial, profiles=profiles,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/PurchasedFuelMapQuadrantVerification.json'
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Проверены четыре купленных запаса топлива и восемь полных проходов карты')
