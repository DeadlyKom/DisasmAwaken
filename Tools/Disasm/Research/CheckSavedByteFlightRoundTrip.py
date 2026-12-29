"""Отдельные проверки двух неизвестных байтов SAVE при полном перелёте.

Документация: ../../../Docs/SavedStateLayout.md#ненулевые-байты-при-гиперпереходе-и-стыковке
"""
from collections import Counter
from contextlib import redirect_stdout
from functools import partial
from hashlib import sha256
import io
import json
from unittest.mock import patch

import CheckActionStationTemplateFlight as flight
from CheckAuxiliaryMarkerDockingRoundTrip import install
from CheckBootBankFileReads import check_intro_transition
from CheckStationFlightCycle import DISK, ROOT, payload
from CheckStationMapStackOrigin import observer_controls


OFFSETS = (0xCC, 0xCE)
STATION, FLIGHT, BUFFER = (tuple(start + offset for offset in OFFSETS) for start in (0x983B, 0x9BBD, 0x4000))
TRANSFERS = ((0x7EB0, STATION, BUFFER), (0x4240, BUFFER, FLIGHT), (0x421E, FLIGHT, BUFFER),
             (0x423E, BUFFER, FLIGHT), (0xDD09, FLIGHT, BUFFER), (0x4229, BUFFER, STATION))
WATCHED = dict.fromkeys(STATION + FLIGHT, 2) | dict.fromkeys(BUFFER, 5)


def inspect():
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    symbols = json.loads((ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes())
    original = tuple(payload(4)[address - 0x6000] for address in STATION)
    assert original == (0, 0)
    assert tuple(payload(17)[address - 0x6000] for address in FLIGHT) == (0x64, 0)

    def profile(values):
        events = Counter()

        def watch(cpu, *args, **kwargs):
            memory = cpu.memory
            assert tuple(memory[address] for address in STATION) == original
            for address, value in zip(STATION, values, strict=True):
                memory[address] = value
            install(cpu, events, WATCHED)
            dock = partial(flight.dock_from_navigation, expected_saved_neighbors=(100, values[0], 3, values[1]))
            with patch.object(flight, 'dock_from_navigation', dock):
                route = flight.check_route(cpu, *args, **kwargs, symbols=symbols, dock=True)
            assert route['hyperjump']['accepted'] and route['docking']['docking_frame'] == 246
            assert tuple(memory[address] for address in STATION) == values
            return route, list(cpu.registers), [bytes(bank) for bank in memory.banks]

        with redirect_stdout(io.StringIO()):
            boot = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=watch)
        route, registers, banks = boot['flight_transition']
        for pc, source, target in TRANSFERS:
            for value, read_at, write_at in zip(values, source, target, strict=True):
                assert events['read', pc, read_at, value] == events['write', pc, write_at, value] == 1
        return route, registers, banks, events

    def stable_route(route):
        # В отчёте маршрута этот раздел содержит сами проверяемые байты при переносе.
        docking = {key: value for key, value in route['docking'].items() if key != 'adjacent_saved_bytes'}
        return dict(route, docking=docking)

    base_route, base_registers, base_banks, base_events = profile(original)
    rows = []
    for values in ((0xA5, 0), (0, 0x81), (0xA5, 0x81)):
        route, registers, banks, events = profile(values)
        assert stable_route(route) == stable_route(base_route) and registers == base_registers
        differences = [(bank, offset, old, new) for bank, (before, after) in enumerate(zip(base_banks, banks, strict=True))
                       if before != after for offset, (old, new) in enumerate(zip(before, after, strict=True)) if old != new]
        changed = [i for i, value in enumerate(values) if value != original[i]]
        assert differences == [(2, STATION[i] - 0x8000, original[i], values[i]) for i in changed], differences
        # Сравниваем обе стороны замены, чтобы обнаружить и исчезнувшие обращения к исходным нулям.
        def transfers_for(record):
            return Counter((mode, pc, addresses[i], record[i])
                           for pc, source, target in TRANSFERS
                           for mode, addresses in (('read', source), ('write', target))
                           for i in changed)

        access_delta = events - base_events
        assert access_delta == transfers_for(values)
        assert base_events - events == transfers_for(original)
        rows.append(dict(input=list(values), replaced_zero_accesses=sum((base_events - events).values()),
                         changed_RAM_bytes=[dict(bank=bank, offset=offset, value=new)
                                                               for bank, offset, _, new in differences],
                         added_accesses=[dict(mode=mode, PC=pc, address=address, value=value, count=count)
                                         for (mode, pc, address, value), count in sorted(access_delta.items())]))
    return dict(passed=True, disk_sha256=sha256(DISK).hexdigest(), TRDOS_ROM_sha256=sha256(dos).hexdigest(),
                offsets=OFFSETS, station=STATION, action=FLIGHT, transfer_buffer=BUFFER,
                original_values=original, separate_model_RAM_inputs=rows[:2], combined_model_RAM_input=rows[2],
                observer_controls=observer_controls(basic, WATCHED), docking_frame=246,
                flight_and_docking_route_equal=True, final_registers_equal=True,
                independent_regular_consumer_proved=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/SavedByteFlightRoundTripVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверен отдельный перенос двух ненулевых байтов при полном перелёте')
