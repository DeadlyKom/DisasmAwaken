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


def inspect_mission_cycle():
    from CheckInterfaceBit3Purchases import observe
    from CheckMissionMouseCycle import follow, inspect as inspect_mission

    original, filled = station_records()
    start = STATION.start - 0x8000
    end = start + CHANGED_BYTES
    watch = dict.fromkeys(range(STATION.start, STATION.start + CHANGED_BYTES), 2)

    def profile(records):
        snapshots = []

        def observe_cycle(cpu, mouse, basic):
            bank = cpu.memory.banks[2]
            assert bytes(bank[start:end]) == original[:CHANGED_BYTES]
            bank[start:end] = records[:CHANGED_BYTES]

            def cycle(machine, pointer, _, rom):
                return follow(machine, pointer, rom, interface_watch=watch)

            result, frames = observe(cpu, mouse, None, basic, cycle, 0, frame_count=22)
            snapshots.extend(frames)
            return result

        return inspect_mission(observe_cycle), snapshots

    baseline, left = profile(original)
    variant, right = profile(filled)
    assert baseline == variant and len(left) == len(right) == 22
    assert not any(entry['address'] in watch for entry in baseline['accesses'])
    frames = []
    for event, before, after in zip(baseline['frames'], left, right, strict=True):
        assert {key: value for key, value in before.items() if key != 'banks'} == {
            key: value for key, value in after.items() if key != 'banks'}, event
        for bank, (empty, prepared) in enumerate(zip(before['banks'], after['banks'], strict=True)):
            if bank == 2:
                assert empty[start:end] == original[:CHANGED_BYTES]
                assert prepared == empty[:start] + filled[:CHANGED_BYTES] + empty[end:], event
            else:
                assert prepared == empty, (event, bank)
        frames.append(event | dict(instructions=before['steps'], path_sha256=before['path_sha256'],
                                   io_sha256=before['io_sha256']))
    return dict(passed=True, disk_sha256=baseline['disk_sha256'], station_start=STATION.start,
                original_slots=original[:CHANGED_BYTES].hex(), prepared_slots=filled[:CHANGED_BYTES].hex(),
                frames=frames, ORDER_CPU_accesses=0, equal_paths_ports_registers_and_remaining_RAM=True,
                original_ROM_executed=True, input_ports_only_after_slot_preparation=True,
                native_execution=False, assembly_executed=False)


def inspect_mission_reward():
    import CheckMissionRewardAfterDocking as reward

    original, filled = station_records()
    extent = slice(STATION.start - 0x8000, STATION.start - 0x8000 + CHANGED_BYTES)
    watched = dict.fromkeys(range(STATION.start, STATION.start + CHANGED_BYTES), 2)
    original_open = reward.open_contracts

    def profile(records):
        state = {}
        expected = records[:CHANGED_BYTES]
        events = Counter()

        def boot(*args, flight_check, **kwargs):
            def seed(cpu, *rom_args, **options):
                bank = cpu.memory.banks[2]
                assert bytes(bank[extent]) == original[:CHANGED_BYTES]
                bank[extent] = expected
                install(cpu, events, WATCHED)
                return flight_check(cpu, *rom_args, **options)

            return check_intro_transition(*args, flight_check=seed, **kwargs)

        def open_contracts(cpu, ports):
            bank = cpu.memory.banks[2]
            assert bytes(bank[extent]) == expected
            before = {key: count for key, count in events.items() if key[2] in watched}
            result = original_open(cpu, ports)
            assert before == {key: count for key, count in events.items() if key[2] in watched}
            assert bytes(bank[extent]) == expected
            banks = [bytearray(image) for image in cpu.memory.banks]
            banks[2][extent] = original[:CHANGED_BYTES]
            state.update(banks_sha256=[sha256(image).hexdigest() for image in banks],
                         registers=list(cpu.registers), page=cpu.memory.o7ffd)
            return result

        with (patch.object(reward, 'check_intro_transition', boot),
              patch.object(reward, 'open_contracts', open_contracts)):
            report = reward.inspect()
        assert state
        for pc, source, target in TRANSFERS:
            for value, read_at, write_at in zip(expected, source[:CHANGED_BYTES], target[:CHANGED_BYTES], strict=True):
                assert events['read', pc, read_at, value] == events['write', pc, write_at, value] == 1
        return report, state

    baseline, left = profile(original)
    variant, right = profile(filled)
    assert baseline == variant and left == right
    return dict(passed=True, original_disk_sha256=baseline['original_disk_sha256'],
                docking_frame=baseline['docking_frame'], original_slots=original[:CHANGED_BYTES].hex(),
                prepared_slots=filled[:CHANGED_BYTES].hex(), ORDER_accesses_during_reward=0,
                verified_transport_instructions=[row[0] for row in TRANSFERS],
                mission=baseline['mission'], matched_state=left,
                original_ROM_executed=True, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--contract-map', action='store_true')
    modes.add_argument('--mission-cycle', action='store_true')
    modes.add_argument('--mission-reward', action='store_true')
    args = parser.parse_args()
    if args.contract_map:
        result = inspect_contract_map()
        filename = 'FilledOrderContractMapVerification.json'
    elif args.mission_cycle:
        result = inspect_mission_cycle()
        filename = 'FilledOrderMissionCycleVerification.json'
    elif args.mission_reward:
        result = inspect_mission_reward()
        filename = 'FilledOrderMissionRewardVerification.json'
    else:
        result = inspect()
        filename = 'FilledOrderRoundTripVerification.json'
    report = ROOT / 'Tools/Disasm/Reports' / filename
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены три заполненные записи ORDER')
