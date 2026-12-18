"""Проверяет влияние табличных скоростей и тоннажа скиммеров на вылет мышью.

Документация: ../../../Docs/StationTransportTradeTables.md#сравнение-вылета-с-изменёнными-полями-таблицы
"""
import argparse
from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
import json
from unittest.mock import patch

import CheckMouseDepartureObjectGlyphs as departure
from CheckBootBankFileReads import watch_addresses
from CheckStationFlightCycle import DISK, ROOT, payload
from CheckStationMapStackOrigin import observer_controls
from skoolkit.simutils import PC


FIELDS = tuple(sorted({0x9805 + 5 * row for row in range(11)} |
                      {0x9825 + 5 * row for row in range(4)}))
FRAMES = 32
BOOST_SITES = (0x74A3, 0x74F8, 0x7504, 0x753F, 0x6F68)


def capture(cpu, phase, exclude_table_fields):
    banks = [bytearray(bank) for bank in cpu.memory.banks]
    table_fields = bytes(banks[2][address - 0x8000] for address in FIELDS)
    if exclude_table_fields:
        for address in FIELDS:
            banks[2][address - 0x8000] = 0
    return dict(phase=phase, PC=cpu.registers[PC], registers=list(cpu.registers),
                selected_page=cpu.memory.o7ffd, table_field_bytes=table_fields.hex(),
                banks_sha256=[sha256(bank).hexdigest() for bank in banks])


def execute(mask, *, hold_speed_increase=False, hold_boost_frames=(), selected_ship=None,
            frame_count=FRAMES, prepared_fuel=None):
    transition = departure.check_intro_transition
    expected = bytes(payload(4)[address - 0x6000] for address in FIELDS)
    checkpoints, touches, speed_trace = [], [], []

    def loader(*args, flight_check, **kwargs):
        def watch_departure(cpu, *flight_args, **flight_kwargs):
            assert bytes(cpu.memory[address] for address in FIELDS) == expected
            if selected_ship is not None:
                # Изолированно меняется допустимый индекс, сценарий покупки здесь не исполняется.
                assert selected_ship in range(7)
                cpu.memory[0x9849] = selected_ship
            if prepared_fuel is not None:
                assert 1 <= prepared_fuel <= 128
                cpu.memory[0x988E] = prepared_fuel
            if mask:
                for address, value in zip(FIELDS, expected):
                    cpu.memory[address] = value ^ mask
            checkpoints.append(capture(cpu, 'station_before_mouse', True))
            run = cpu.run
            speed_poll_count = 0
            watched = dict.fromkeys(FIELDS, 2)
            if hold_boost_frames:
                watched.update({0x7693: 5, 0xA78F: 2})
                watched.update(dict.fromkeys(BOOST_SITES, 5))

            @contextmanager
            def watch_loader_resource(machine, addresses, bank):
                # Вложенный наблюдатель загрузчика проверяет другой диапазон.
                inner = frozenset(addresses)
                assert machine is cpu and inner.isdisjoint(watched)
                memory = cpu.memory
                assert memory.watched_addresses == frozenset(watched)
                start = len(events)
                inner_events = []
                memory.watched_addresses |= inner
                memory.watched_upper_bank = watched | dict.fromkeys(inner, bank)
                try:
                    yield inner_events
                finally:
                    inner_events.extend(row for row in events[start:] if row[1] in inner)
                    events[start:] = [row for row in events[start:] if row[1] not in inner]
                    memory.watched_addresses = frozenset(watched)
                    memory.watched_upper_bank = watched

            def watched_run(*run_args, **run_kwargs):
                nonlocal speed_poll_count
                if run_args == (0xA85E, 0xA85E) and run_kwargs.get('interrupts'):
                    if len(checkpoints) == 1:
                        checkpoints.append(capture(cpu, 'first_flight_frame_entry', False))
                        if prepared_fuel is not None:
                            assert cpu.memory[0x9C10] == prepared_fuel
                    if selected_ship is not None:
                        assert cpu.memory.banks[2][0x1BCB] == selected_ship
                    if hold_speed_increase or hold_boost_frames:
                        tracer = cpu.tracer
                        read_port = tracer.read_port
                        frame = len(speed_trace) + 1
                        first_access = len(events)

                        def read_with_speed_key(registers, port, offset=0):
                            nonlocal speed_poll_count
                            value = read_port(registers, port, offset)
                            if hold_speed_increase and port == 0x7FFE:
                                speed_poll_count += 1
                                return value & 0xFE
                            if frame in hold_boost_frames and port == 0xBFFE and registers[PC] == 0x6F34:
                                speed_poll_count += 1
                                return value & 0xF7
                            return value

                        with patch.object(tracer, 'read_port', read_with_speed_key):
                            cpu.set_tracer(tracer)
                            result = run(*run_args, **run_kwargs)
                        cpu.set_tracer(tracer)
                        fixed = cpu.memory.banks
                        speed_trace.append(dict(speed=int.from_bytes(bytes(fixed[2][0x278F:0x2791]), 'little'),
                            limit=int.from_bytes(bytes(fixed[5][0x3693:0x3695]), 'little'), polls=speed_poll_count))
                        if hold_boost_frames:
                            speed_trace[-1]['entry_points'] = [pc for mode, address, pc in events[first_access:]
                                if mode == 'read' and address == pc and pc in BOOST_SITES]
                            speed_trace[-1]['writes'] = [dict(address=address, PC=pc)
                                for mode, address, pc in events[first_access:]
                                if mode == 'write' and address in (0x7693, 0xA78F)]
                    else:
                        result = run(*run_args, **run_kwargs)
                    checkpoints.append(capture(cpu, 'flight_frame_return', False))
                    return result
                return run(*run_args, **run_kwargs)

            with (patch.object(cpu, 'run', watched_run),
                  patch.object(departure, 'watch_addresses', watch_loader_resource)):
                with watch_addresses(cpu, watched, watched) as events:
                    result = flight_check(cpu, *flight_args, **flight_kwargs)
            touches.extend(events)
            return result

        return transition(*args, flight_check=watch_departure, **kwargs)

    with patch.object(departure, 'check_intro_transition', loader):
        trace = departure.inspect(frames=frame_count)
    assert len(checkpoints) == frame_count + 2 and trace['radar_entries'] == frame_count
    return checkpoints, touches, trace, speed_trace


def inspect_boost():
    pressed = range(4, 9)
    frames = 14
    settings = dict(hold_boost_frames=pressed, frame_count=frames, prepared_fuel=7)
    original, reads, original_route, speed = execute(0, **settings)
    inverted, variant_reads, variant_route, variant_speed = execute(0xFF, **settings)
    before = bytes.fromhex(original[0]['table_field_bytes'])
    assert dict(original[0], table_field_bytes=bytes(v ^ 0xFF for v in before).hex()) == inverted[0]
    assert original[1:] == inverted[1:] and original_route == variant_route
    assert reads == variant_reads and speed == variant_speed
    table_events = [event for event in reads if event[1] in FIELDS]
    assert table_events == [('write', address, 0x3FEC) for address in FIELDS]
    assert [row['speed'] for row in speed] == [20] * 3 + [148, 276, 404, 532, 532] + [136] * 6
    assert [row['limit'] for row in speed] == [136] * 3 + [4096] * 5 + [136] * 6
    for row in speed[3:7]:
        assert row['entry_points'] == [0x74A3, 0x7504, 0x753F], row
        assert row['writes'] == [dict(address=0x7693, PC=0x753F)] + [dict(address=0xA78F, PC=0x769A)] * 16
    assert speed[7]['entry_points'] == [0x74A3, 0x74F8] and not speed[7]['writes'], speed[7]
    assert speed[8]['entry_points'] == [0x6F68] and speed[8]['writes'] == [
        dict(address=0x7693, PC=0x6F68), dict(address=0xA78F, PC=0x6F6E)], speed[8]
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                changed_station_fields=FIELDS, key_port=0xBFFE, key_bit=3, held_frames=list(pressed),
                station_fuel_address=0x988E, action_fuel_address=0x9C10, prepared_fuel=settings['prepared_fuel'],
                frames=[dict(frame=frame, **row) for frame, row in enumerate(speed, 1)],
                equal_loaded_state_and_all_frame_boundaries=True,
                original_mouse_and_ROM_executed=True, assembly_executed=False, native_execution=False)


def inspect_ship_indices(reference_speeds):
    """Сравнивает реальный разгон после вылета для семи числовых кодов корабля."""
    profiles = []
    for ship in range(7):
        boundaries, accesses, _, speeds = execute(0, hold_speed_increase=True,
                                                   selected_ship=ship, frame_count=16)
        assert [(row['speed'], row['limit']) for row in speeds] == [
            (row['speed'], row['limit']) for row in reference_speeds[:16]]
        assert accesses[:len(FIELDS)] == [('write', address, 0x3FEC) for address in FIELDS]
        assert all(mode != 'write' for mode, _, _ in accesses[len(FIELDS):])
        profiles.append(dict(station_ship_index=ship, transferred_ACTION_ship_index=ship,
            field_bytes_after_load=boundaries[1]['table_field_bytes'], speed_trace=speeds,
            original_mouse_departure_and_ROM_load=True, original_purchase_not_executed=True))
    return dict(station_ship_index_address=0x9849, ACTION_ship_index_address=0x9BCB,
                frames_per_profile=16, all_seven_defined_indices=profiles,
                only_station_ship_index_prepared=True, editor_or_purchase_gives_all_indices_proved=False,
                speed_and_limit_equal_per_frame=True)


def inspect():
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    controls = observer_controls(basic, dict.fromkeys(FIELDS, 2))
    original, original_touches, original_trace, _ = execute(0)
    inverted, inverted_touches, inverted_trace, _ = execute(0xFF)
    before_original = original[0]['table_field_bytes']
    before_inverted = inverted[0]['table_field_bytes']
    assert bytes(v ^ 0xFF for v in bytes.fromhex(before_original)).hex() == before_inverted
    assert dict(original[0], table_field_bytes=before_inverted) == inverted[0]
    assert original[1:] == inverted[1:]
    assert original_trace == inverted_trace
    assert dos[0x3FEC:0x3FEE] == bytes.fromhex('EDA2')
    assert original_touches == inverted_touches == [('write', address, 0x3FEC) for address in FIELDS]
    action_bytes = bytes(payload(17)[address - 0x6000] for address in FIELDS).hex()
    assert original[1]['table_field_bytes'] == action_bytes
    faster, faster_touches, faster_trace, speeds = execute(0, hold_speed_increase=True)
    inverted_faster, inverted_faster_touches, inverted_faster_trace, inverted_speeds = execute(
        0xFF, hold_speed_increase=True)
    assert faster[1:] == inverted_faster[1:] and faster_trace == inverted_faster_trace
    assert faster_touches == inverted_faster_touches and speeds == inverted_speeds
    assert faster_touches[:len(FIELDS)] == original_touches
    assert not any(mode == 'write' for mode, _, _ in faster_touches[len(FIELDS):])
    assert [row['speed'] for row in speeds] == [min(20 + 8 * frame, 132) for frame in range(1, FRAMES + 1)]
    assert all(row['limit'] == 136 and row['polls'] > 0 for row in speeds)
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                changed_addresses=FIELDS, changes_applied_to_model_RAM_only=True,
                original_field_bytes=before_original, inverted_field_bytes=before_inverted,
                first_flight_boundary_matches_original_ACTION=True, loaded_action_bytes=action_bytes,
                replacement_instruction=dict(PC=0x3FEC, bytes='eda2', instruction='INI', rom_sha256=sha256(dos).hexdigest()),
                checkpoints_after_action_load=original[1:], accessed_fields=[
                    dict(mode=mode, address=address, PC=pc, count=count)
                    for (mode, address, pc), count in sorted(Counter(original_touches).items())],
                observer_controls=controls, frames_per_profile=FRAMES,
                arrival_at_flight_and_all_frame_boundaries_identical=True,
                held_speed_increase=dict(port=0x7FFE, cleared_bit=0, frame_speed_trace=speeds,
                    all_frame_CPU_and_RAM_snapshots_equal_between_table_variants=True,
                    table_field_addresses_replaced_before_first_input=True),
                ship_index_speed_profiles=inspect_ship_indices(speeds),
                all_possible_consumers_proved=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--boost', action='store_true')
    args = parser.parse_args()
    filename = 'DepartureTransportBoostVerification.json' if args.boost else 'DepartureTransportFieldsVerification.json'
    report = ROOT / 'Tools/Disasm/Reports' / filename
    result = inspect_boost() if args.boost else inspect()
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверено совпадение исходного и изменённого варианта таблиц после вылета')
