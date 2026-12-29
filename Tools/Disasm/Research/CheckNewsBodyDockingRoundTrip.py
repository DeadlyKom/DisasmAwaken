"""Проверяет ненулевое тело NEWS при вылете, гиперпереходе и стыковке.

Документация: ../../../Docs/StationNewsTransfer.md#ненулевое-тело-news-при-полном-возврате
"""
import argparse
from collections import Counter, deque
from contextlib import redirect_stdout
from copy import deepcopy
from functools import partial
from hashlib import sha256
import io
import json
from unittest.mock import patch

import CheckActionStationTemplateFlight as flight
from CheckAuxiliaryMarkerDockingRoundTrip import install
from CheckAwakenBasicRun import BasicLoadMemory
from CheckBootBankFileReads import check_intro_transition, run_with_rom, watch_addresses
from CheckMusic import Simulator
from CheckStationFlightCycle import DISK, ROOT, payload
from skoolkit.simutils import PC, SP


STATION = range(0x98BF, 0x98C6)
FLIGHT = range(0x9C41, 0x9C48)
BUFFER = range(0x4084, 0x408B)
TRANSFERS = ((0x7EB0, STATION, BUFFER), (0x4240, BUFFER, FLIGHT), (0x421E, FLIGHT, BUFFER),
             (0x423E, BUFFER, FLIGHT), (0xDD09, FLIGHT, BUFFER), (0x4229, BUFFER, STATION))


CLOCK = range(0x983B, 0x983F)
BODY = range(STATION.start + 1, STATION.stop)


class StationDiskServiceReached(Exception):
    pass


def observe_clock_after_news(reached, ports, record, *, dos_rom, initial_low=0x99, credits=None, frames=80):
    memory = BasicLoadMemory()
    for bank, source in zip(memory.banks, reached.memory.banks, strict=True):
        bank[:] = source
    memory.roms = tuple(bytearray(rom) for rom in reached.memory.roms)
    memory.out7ffd(reached.memory.o7ffd)
    cpu = Simulator(memory, config=dict(frame_duration=reached.frame_duration, int_active=reached.int_active))
    cpu.registers[:] = reached.registers
    mouse = type(ports)(memory)
    for key, value in vars(ports).items():
        if key != 'memory':
            setattr(mouse, key, deepcopy(value))
    cpu.set_tracer(mouse)
    value_trace = Counter()
    install(cpu, value_trace, BODY)
    assert bytes(memory.memory[0]) == bytes(reached.memory.memory[0])
    prepared_clock = bytes((0x99, 0x99, 0x99, initial_low))
    clock = slice(CLOCK.start - 0x8000, CLOCK.stop - 0x8000)
    extent = slice(BODY.start - 0x8000, BODY.stop - 0x8000)
    bank = memory.banks[2]
    assert bank[STATION.start - 0x8000] == 1
    bank[extent] = record
    bank[clock] = prepared_clock
    if credits is not None:
        bank[0x184E:0x1850] = credits.to_bytes(2, 'little')
    initial_credits = int.from_bytes(bank[0x184E:0x1850], 'little')
    watched = dict.fromkeys((*CLOCK, *STATION), 2)
    assert mouse.buttons == 255 and mouse.release_after is None
    prior_reads = tuple(mouse.attempts)
    previous = prepared_clock
    ticks, boundaries, repaints, body_accesses, transition_steps = [], [], [], [], []
    fixed_steps = {0x9AAB, 0x9AAE, 0x7E53, 0x7E5A}
    script_steps = {0xC631, 0xC103}
    steps = 0
    last_ram_steps = deque(maxlen=16)
    first_ROM_entry = None
    stop = None

    def bounded(operation):
        def execute():
            nonlocal steps, first_ROM_entry
            steps += 1
            pc = cpu.registers[PC]
            if pc in fixed_steps or (memory.o7ffd & 7 == 6 and pc in script_steps):
                transition_steps.append(dict(frame=frame, PC=pc, page=memory.o7ffd,
                    A=cpu.registers[0], E=cpu.registers[5], event=bank[0x183A],
                    credits=int.from_bytes(bank[0x184E:0x1850], 'little'), transition_code=bank[0x1AB7]))
            if pc == 0x3D13:
                raise StationDiskServiceReached
            if pc >= 0x4000:
                last_ram_steps.append((pc, cpu.registers[SP], memory.o7ffd))
            elif first_ROM_entry is None:
                first_ROM_entry = dict(frame=frame, PC=pc, SP=cpu.registers[SP], last_RAM_steps=list(last_ram_steps))
            assert steps < 1000000, (frame, hex(pc))
            return operation()
        return execute

    original_opcodes = cpu.opcodes.copy()
    cpu.opcodes[:] = [bounded(operation) for operation in original_opcodes]
    for frame in range(1, frames + 1):
        steps = 0
        value_trace.clear()
        try:
            with watch_addresses(cpu, watched, watched) as accesses:
                cpu.run(0x9A81, 0x9A81, interrupts=True)
        except StationDiskServiceReached:
            stop = dict(reason='next_flight_disk_service')
        else:
            assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 0x10)
        if stop is not None:
            stop.update(frame=frame, PC=cpu.registers[PC], SP=cpu.registers[SP], page=memory.o7ffd, steps=steps)
            stop['last_RAM_steps'] = list(last_ram_steps)
        observed = Counter((kind, address, pc) for kind, address, pc in accesses if address in BODY)
        exact = Counter()
        for (kind, pc, address, value), count in sorted(value_trace.items()):
            exact[kind, address, pc] += count
            body_accesses.append(dict(frame=frame, kind=kind, PC=pc, address=address, value=value, count=count))
        assert observed == exact
        selector = Counter((kind, pc) for kind, address, pc in accesses if address == STATION.start)
        if selector:
            repaints.append(dict(frame=frame, accesses=[dict(kind=kind, PC=pc, count=count)
                                                       for (kind, pc), count in sorted(selector.items())]))
        current = bytes(bank[clock])
        if current != previous:
            writes = [(address, pc) for mode, address, pc in accesses if mode == 'write' and address in CLOCK]
            ticks.append(dict(frame=frame, before=previous.hex(), after=current.hex(), writes=writes))
            previous = current
        normalized = [bytearray(page) for page in memory.banks]
        normalized[2][extent] = bytes(len(BODY))
        boundaries.append(dict(frame=frame, cpu=tuple(cpu.registers), RAM_sha256=sha256(b''.join(normalized)).hexdigest()))
        if stop is not None:
            break
    resumed = None
    if stop is not None:
        assert stop['PC'] == 0x3D13 and all(row['PC'] == 0x7EB0 for row in body_accesses)
        assert [row['address'] for row in body_accesses] == list(BODY)
        assert bytes(memory[BUFFER.start:BUFFER.stop]) == b'\x01' + record
        assert bytes(bank[extent]) == record
        # Снимаем ограничение кадрового исполнения перед отдельным вызовом ROM TR-DOS.
        basic_rom = memory.memory[0]
        trace_addrs = dict.fromkeys(FLIGHT, 2) | dict.fromkeys(BUFFER, 5)
        def set_rom(rom):
            memory.memory[0] = rom

        cpu.opcodes[:] = original_opcodes
        with watch_addresses(cpu, trace_addrs, trace_addrs) as access:
            visits, _ = run_with_rom(cpu, basic_rom, dos_rom, set_rom, 0xA85E, step_limit=8000000)
        expected = [event for source, target in zip(BUFFER, FLIGHT, strict=True)
                    for event in (('read', source, 0x4240), ('write', target, 0x4240))]
        assert visits and [row for row in access if row[2] == 0x4240] == expected
        assert bytes(memory[FLIGHT.start:FLIGHT.stop]) == b'\x01' + record
        assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (0xA85E, 0xBFFC, 0x10)
        resumed = dict(PC=cpu.registers[PC], body_hex=record.hex(), copies_by_4240=len(expected) // 2,
                       TRDOS_visits=dict(visits))
    return dict(completed_frames=len(boundaries) - (stop is not None), requested_frames=frames,
                stopped_frame=stop, first_ROM_entry=first_ROM_entry,
                ticks=ticks, initial_counter=prepared_clock.hex(), repaints=repaints,
                body_accesses=body_accesses, reached_next_ACTION=resumed,
                initial_credits=initial_credits, periodic_and_departure_steps=transition_steps,
                final_credits_before_loading=int.from_bytes(bank[0x184E:0x1850], 'little') if stop is None else None,
                additional_disk_attempts=len(mouse.attempts) - len(prior_reads), boundaries=boundaries)


def inspect(*, verify_clock=False):
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    symbols = json.loads((ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes())
    original = payload(4)[STATION.start - 0x6000:STATION.stop - 0x6000]
    assert original == bytes.fromhex('01 00 00 00 00 00 01')
    # NEWS занимает одни и те же семь байтов в переносимом блоке станции и в SAVE.
    saved_offset = STATION.start - 0x983B
    saved_news = {slot: payload(slot)[saved_offset:saved_offset + len(STATION)]
                  for slot in range(11, 17)}
    assert {slot: record for slot, record in saved_news.items() if record != original} == {15: bytes(7)}

    def profile(record):
        events, outcome = Counter(), {}

        def watch(cpu, *args, **kwargs):
            memory = cpu.memory
            bank = memory.banks[2]
            extent = slice(STATION.start - 0x8000, STATION.stop - 0x8000)
            assert bytes(bank[extent]) == original
            bank[extent] = record
            install(cpu, events, {*STATION, *FLIGHT, *BUFFER})
            def after_news(machine, mouse):
                # Сравнение начинается из одного достигнутого состояния после первой печати.
                variant = bytes.fromhex('01 38 4B FA 44 02')
                baseline = observe_clock_after_news(machine, mouse, record[1:], dos_rom=dos)
                alternate = observe_clock_after_news(machine, mouse, variant, dos_rom=dos)
                delayed = observe_clock_after_news(machine, mouse, record[1:], dos_rom=dos, initial_low=0x98,
                                                    frames=150)
                funded = observe_clock_after_news(machine, mouse, record[1:], dos_rom=dos, credits=1000)
                order = [0x9AAB, 0x9AAE, 0xC631, 0xC103, 0x7E5A]
                for label, departed in (('original', baseline), ('varied', alternate), ('delayed', delayed)):
                    events = departed['periodic_and_departure_steps']
                    assert [row['PC'] for row in events] == order, (label, departed['ticks'], events)
                    assert (events[0]['A'], events[1]['event']) == (0x10, 0x10)
                    assert events[2]['credits'] <= events[2]['E'] and events[3]['credits'] == 0
                    assert events[4]['transition_code'] == 0xFF
                assert delayed['ticks'][0]['after'] == '99999999'
                assert delayed['stopped_frame']['frame'] > baseline['stopped_frame']['frame']
                events = funded['periodic_and_departure_steps']
                assert [row['PC'] for row in events] == order[:3] + [0xC631], events
                assert funded['stopped_frame'] is None and funded['completed_frames'] == 80
                assert funded['final_credits_before_loading'] == 1000 - 5 * events[2]['E']
                comparison = list(zip(baseline.pop('boundaries'), alternate.pop('boundaries')))
                delayed.pop('boundaries')
                funded.pop('boundaries')
                differences = [left['frame'] for left, right in comparison if left != right]
                outcome['clock'] = dict(varied_body=variant.hex(), original_run=baseline, varied_run=alternate,
                    delayed_rollover_control=delayed, sufficient_credits_control=funded,
                    normalized_state_compared_frames=len(comparison), differing_frame_states=differences,
                    matching_run_lengths=(baseline['completed_frames'] == alternate['completed_frames']))

            check_news = partial(flight.open_news_after_docking, expected_news=record,
                                 after_panel=after_news if verify_clock else None)
            with patch.object(flight, 'open_news_after_docking', check_news):
                result = flight.check_route(cpu, *args, **kwargs, symbols=symbols, dock=True)
            assert bytes(bank[extent]) == record
            outcome.update(screen_sha256=sha256(bytes(memory.banks[5][:0x1B00])).hexdigest(),
                           registers=list(cpu.registers), page=memory.o7ffd)
            return result

        with redirect_stdout(io.StringIO()):
            route = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=watch)['flight_transition']
        assert route['hyperjump']['accepted'] and route['docking']['docking_frame'] == 246
        for pc, source, destination in TRANSFERS:
            for value, read_at, write_at in zip(record, source, destination, strict=True):
                assert events['read', pc, read_at, value] == events['write', pc, write_at, value] == 1
        docking = route['docking']
        transferred = docking['news_and_order']['restored_hex']
        panel = docking['station_news_panel_after_docking']
        assert bytes.fromhex(panel['restored_NEWS_hex']) == record
        assert bytes.fromhex(transferred)[:7] == record and panel['NEWS_body_accesses'] == 0
        panel['restored_NEWS_hex'] = (record[:1] + original[1:]).hex()
        docking['news_and_order']['restored_hex'] = transferred[:2] + original[1:].hex() + transferred[14:]
        outcome['route'] = route
        return outcome

    sample = bytes.fromhex('13 38 4B FA 44 02')
    baseline = profile(original)
    if verify_clock:
        return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                    original_body=original[1:].hex(), prepared_clock_and_body_after_news_opening=True,
                    docking_frame=baseline['route']['docking']['docking_frame'],
                    clock=baseline['clock'], assembly_executed=False, native_execution=False)
    variant = profile(original[:1] + sample)
    assert baseline == variant
    zero_selector = profile(b'\x00' + original[1:])
    zero_variant = profile(b'\x00' + sample)
    assert zero_selector == zero_variant
    save5 = profile(saved_news[15])
    assert save5 == zero_selector
    result = baseline['route']['docking']['station_news_panel_after_docking']
    zero_panel = zero_selector['route']['docking']['station_news_panel_after_docking']
    assert zero_panel['text_reads'] != result['text_reads']
    assert zero_panel['open_panel_screen_banks_sha256'] == result['open_panel_screen_banks_sha256']
    zero_screen = zero_panel['drawn_panel_screen_banks_sha256']
    one_screen = result['drawn_panel_screen_banks_sha256']
    assert zero_screen[5] != one_screen[5] and zero_screen[7] == one_screen[7]
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                body_original_hex=original[1:].hex(), body_test_hex=sample.hex(),
                initial_body_changed_in_station_RAM_only=True, unchanged_message_selector=1,
                verified_transfers=[dict(PC=pc, source=source.start + 1, destination=target.start + 1, body_bytes=6)
                                    for pc, source, target in TRANSFERS],
                both_valid_selectors_copied_at_each_transfer=True,
                selector_zero_prepared_in_station_RAM=True,
                original_save_records={slot: record.hex() for slot, record in saved_news.items()},
                save5_news_only_replay=dict(slot=15, byte_offset=saved_offset,
                                           outcome_matches_other_selector_zero_cases=True,
                                           entire_save_loaded=False),
                open_panel_screen_matches_between_selectors=True,
                drawn_visible_screen_differs_between_selectors=True,
                selector_zero_panel=zero_panel, selector_one_panel=result,
                reached_same_hyperjump_and_docking_frame=True, docking_frame=246,
                final_registers_and_bitmap_match=True, bitmap_and_attributes_sha256=baseline['screen_sha256'],
                panel_selector_reads=result['selector_reads'], panel_body_accesses=result['NEWS_body_accesses'],
                current_gameplay_role_beyond_roundtrip_proved=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--clock', action='store_true')
    args = parser.parse_args()
    result = inspect(verify_clock=args.clock)
    filename = 'NewsBodyDockingClockVerification.json' if args.clock else 'NewsBodyDockingRoundTripVerification.json'
    report = ROOT / 'Tools/Disasm/Reports' / filename
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверено шесть копирований NEWS, гиперпереход, стыковка и панель новостей')
