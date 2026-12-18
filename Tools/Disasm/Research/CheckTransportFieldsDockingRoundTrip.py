"""Проверяет восстановление физических строк транспорта при стыковке.

Документация: ../../../Docs/StationTransportTradeTables.md#восстановление-таблицы-при-стыковке
"""
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json

from CheckActionStationTemplateFlight import check_route
from CheckAuxiliaryMarkerDockingRoundTrip import install
from CheckBootBankFileReads import check_intro_transition
from CheckDepartureTransportFields import FIELDS
from CheckStationFlightCycle import DISK, ROOT, payload
from CheckStationMapStackOrigin import observer_controls
from skoolkit.simutils import PC


def inspect():
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    symbols = json.loads((ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes())
    table = range(0x9802, 0x9839)
    station_bytes = payload(4)[table.start - 0x6000:table.stop - 0x6000]
    action_bytes = payload(17)[table.start - 0x6000:table.stop - 0x6000]
    assert set(FIELDS) <= set(table) and len(FIELDS) == 15
    assert station_bytes != action_bytes and dos[0x3FEC:0x3FEE] == bytes.fromhex('EDA2')

    def profile(mask):
        events = Counter()
        snapshots = {}

        def watch(cpu, *args, **kwargs):
            memory = cpu.memory
            physical = memory.banks[2]
            extent = slice(table.start - 0x8000, table.stop - 0x8000)
            assert bytes(physical[extent]) == station_bytes
            for address in FIELDS:
                physical[address - 0x8000] ^= mask
            snapshots['before_departure'] = bytes(physical[extent]).hex()
            install(cpu, events, set(table))
            route = check_route(cpu, *args, **kwargs, symbols=symbols, dock=True)
            snapshots['after_news'] = bytes(physical[extent]).hex()
            assert bytes(physical[extent]) == station_bytes
            return dict(route=route, PC=cpu.registers[PC], registers=list(cpu.registers),
                        banks_sha256=[sha256(bytes(bank)).hexdigest() for bank in memory.banks])

        with redirect_stdout(io.StringIO()):
            result = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=watch)
        return result['flight_transition'], snapshots, events

    original, original_snapshots, accesses = profile(0)
    inverted, inverted_snapshots, inverted_accesses = profile(0xFF)
    assert original == inverted and accesses == inverted_accesses
    route = original['route']
    assert route['hyperjump']['accepted'] and route['docking']['docking_frame'] == 246
    assert route['docking']['news_and_order']['station_first_frame']['used_tonnage'] == 15
    assert original_snapshots['before_departure'] != inverted_snapshots['before_departure']
    assert original_snapshots['after_news'] == inverted_snapshots['after_news'] == station_bytes.hex()
    disk_writes = Counter({(address, value): count for (mode, pc, address, value), count in accesses.items()
                           if mode == 'write' and pc == 0x3FEC})
    expected_writes = Counter(zip(table, action_bytes, strict=True))
    expected_writes += expected_writes.copy()
    expected_writes.update(zip(table, station_bytes, strict=True))
    assert disk_writes == expected_writes, (disk_writes - expected_writes, expected_writes - disk_writes)
    site_counts = Counter()
    for (mode, pc, _, _), count in accesses.items():
        site_counts[mode, pc] += count
    assert {pc for mode, pc in site_counts if mode == 'write'} == {0x3FEC}
    news = route['docking']['station_news_panel_after_docking']
    return dict(passed=True, disk_sha256=sha256(DISK).hexdigest(), TRDOS_ROM_sha256=sha256(dos).hexdigest(),
                changed_addresses=FIELDS, changes_applied_to_model_RAM_only=True,
                observer_controls=observer_controls(basic, dict.fromkeys(table, 2)),
                original=original_snapshots, inverted=inverted_snapshots, disk_ACTION=action_bytes.hex(),
                original_docking_frame=route['docking']['docking_frame'], original_hyperjump_accepted=True,
                station_first_frame=route['docking']['news_and_order']['station_first_frame'],
                station_news_panel={key: news[key] for key in ('passed', 'frames', 'panel_visits')},
                original_and_variant_equal_after_news={key: original[key] for key in ('PC', 'registers', 'banks_sha256')},
                disk_writes_per_address=dict(ACTION=2, STATIONF=1),
                CPU_access_sites=[dict(mode=mode, PC=pc, count=count)
                                  for (mode, pc), count in sorted(site_counts.items())],
                later_trades_or_all_consumers_proved=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/TransportFieldsDockingRoundTripVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Таблица транспорта восстановлена из STATIONF при стыковке в обеих моделях')
