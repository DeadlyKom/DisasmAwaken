"""Проверяет заполненные ORDER0..2 в исходной цепочке перелёта и стыковки.

Документация: ../../../Docs/StationOrderCompatibleSlots.md#заполненные-заказы-при-стыковке
"""
import argparse
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
from unittest.mock import patch

from CheckActionStationTemplateFlight import DESTINATION, check_route
from CheckAuxiliaryMarkerDockingRoundTrip import install
from CheckBootBankFileReads import check_intro_transition
from CheckOrderDockingAliases import BUFFER, FLIGHT, STATION, TRANSFERS
from CheckStationFlightCycle import DISK, ROOT, payload


SLOT_BYTES = 16
CHANGED_BYTES = 3 * SLOT_BYTES
WATCHED = set(STATION) | set(FLIGHT) | set(BUFFER)


def station_records():
    station_bytes = payload(4)[STATION.start - 0x6000:STATION.stop - 0x6000]
    assert station_bytes[:CHANGED_BYTES] == (b'\xFF' + bytes(15)) * 3
    key, planet = bytes.fromhex(DESTINATION)[:4], bytes.fromhex(DESTINATION)[4]
    filled = bytearray(station_bytes)
    # Поля теста размещены по ранней раскладке STAT.C с наложением маркера на ключ.
    for slot, reward in enumerate((0x0123, 0x0234, 0x0345)):
        record = (key + bytes.fromhex('99 99 59 23 22 01 99 10') + reward.to_bytes(2, 'little')
                  + bytes((slot + 1, planet)))
        start = SLOT_BYTES * slot
        filled[start:start + SLOT_BYTES] = record
    assert len(filled) == len(station_bytes) and bytes(filled[CHANGED_BYTES:]) == station_bytes[CHANGED_BYTES:]
    return station_bytes, bytes(filled)


def inspect():
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    symbols = json.loads((ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes())
    station_bytes, filled = station_records()

    def profile(records):
        events = Counter()

        def watch(cpu, *args, **kwargs):
            memory = cpu.memory
            bank = memory.banks[2]
            extent = slice(STATION.start - 0x8000, STATION.stop - 0x8000)
            assert bytes(bank[extent]) == station_bytes
            bank[extent] = records
            install(cpu, events, WATCHED)
            route = check_route(cpu, *args, **kwargs, symbols=symbols, dock=True)
            assert bytes(bank[extent]) == records
            copied = route['docking']['news_and_order'].pop('restored_hex')
            assert bytes.fromhex(copied)[7:] == records
            normalized = [bytearray(bank) for bank in memory.banks]
            normalized[2][extent] = station_bytes
            # Буфер может быть переиспользован, поэтому его байты сравниваются как есть.
            return dict(route=route, registers=list(cpu.registers), page=memory.o7ffd,
                        banks_sha256=[sha256(bank).hexdigest() for bank in normalized],
                        restored_order=bytes(bank[extent]).hex(), credits=bytes(memory[0x984E:0x9850]).hex())

        with redirect_stdout(io.StringIO()):
            result = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=watch)['flight_transition']
        for pc, source, target in TRANSFERS:
            for value, read_at, write_at in zip(records, source, target, strict=True):
                assert events['read', pc, read_at, value] == events['write', pc, write_at, value] == 1
        return result, events

    base, base_events = profile(station_bytes)
    variant, events = profile(filled)
    route = base['route']
    assert route['hyperjump']['selected_context'] == DESTINATION and route['hyperjump']['accepted']
    assert route['docking']['docking_frame'] == 246
    expected = base | {'restored_order': filled.hex()}
    differing = [name for name in expected if expected[name] != variant[name]]
    assert not differing, differing
    expected_delta = Counter()
    for pc, source, target in TRANSFERS:
        for old, new, read_at, write_at in zip(station_bytes, filled, source, target, strict=True):
            if old != new:
                expected_delta['read', pc, read_at, new] += 1
                expected_delta['write', pc, write_at, new] += 1
    assert events - base_events == expected_delta, ((events - base_events) - expected_delta)
    return dict(passed=True, disk_sha256=sha256(DISK).hexdigest(), TRDOS_ROM_sha256=sha256(dos).hexdigest(),
                station_start=STATION.start, ACTION_start=FLIGHT.start, buffer_start=BUFFER.start,
                records_filled_with_archived_layout=3, inserted_only_into_station_model_RAM=True,
                original_state=base['restored_order'], filled_state=variant['restored_order'],
                destination=DESTINATION, original_docking_frame=246, credits_after_news=base['credits'],
                read_write_events_with_changed_values=sum(expected_delta.values()),
                transfer_PCs=[row[0] for row in TRANSFERS], matched_all_other_final_RAM_and_registers=True,
                station_event_after_docking=route['docking']['news_and_order']['station_first_frame']['event_code'],
                delivery_acceptance_and_other_consumers_proved=False, assembly_executed=False, native_execution=False)


def inspect_contract_map():
    import CheckMapCallbackMouseOrigin as opening

    original, filled = station_records()
    extent = slice(STATION.start - 0x8000, STATION.stop - 0x8000)
    report = ROOT / 'Tools/Disasm/Reports/ContractMapButtonMouseVerification.json'
    prior = report.read_bytes()
    write = Path.write_text
    boot = opening.check_intro_transition

    def preserve(path, value, *args, **kwargs):
        if path == report:
            return len(value)
        return write(path, value, *args, **kwargs)

    def profile(records):
        evidence = {}
        events = Counter()

        def watch_boot(*args, flight_check, **kwargs):
            def finish(cpu, *rom_args, **options):
                memory = cpu.memory
                assert bytes(memory.banks[2][extent]) == original
                memory.banks[2][extent] = records
                install(cpu, events, STATION)
                result = flight_check(cpu, *rom_args, **options)
                assert bytes(memory.banks[2][extent]) == records
                banks = [bytearray(bank) for bank in memory.banks]
                banks[2][extent] = original
                evidence.update(registers=tuple(cpu.registers), page=memory.o7ffd,
                                banks_sha256=[sha256(bank).hexdigest() for bank in banks])
                return result

            return boot(*args, flight_check=finish, **kwargs)

        with (patch.object(opening, 'check_intro_transition', watch_boot),
              patch.object(Path, 'write_text', preserve), redirect_stdout(io.StringIO())):
            trace = opening.check(first_press_chord=True, then_center_contract=True)
        assert evidence and not events, events
        return trace, evidence

    baseline, state = profile(original)
    variant, variant_state = profile(filled)
    assert baseline == variant and state == variant_state
    assert report.read_bytes() == prior
    return dict(passed=True, disk_sha256=sha256(DISK).hexdigest(),
                station_start=STATION.start, original_state=original.hex(), filled_state=filled.hex(),
                ORDER_CPU_accesses=0, equal_map_input_trace_and_normalized_final_state=True,
                original_mouse_and_ROM_executed=True, native_execution=False, assembly_executed=False,
                button_trace=baseline['contract_button_trace'], matched_state=state)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--contract-map', action='store_true')
    args = parser.parse_args()
    result = inspect_contract_map() if args.contract_map else inspect()
    filename = 'FilledOrderContractMapVerification.json' if args.contract_map else 'FilledOrderRoundTripVerification.json'
    report = ROOT / 'Tools/Disasm/Reports' / filename
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены три заполненные записи ORDER')
