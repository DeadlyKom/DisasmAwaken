"""Первые дуги после покупки топлива и штатного ввода мышью.

Документация: ../../../Docs/ArcWorkspace.md#первая-дуга-при-открытии-мышью-с-купленным-топливом
"""
import argparse
from collections import Counter
from contextlib import contextmanager, redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
from unittest.mock import patch

import CheckMapCallbackMouseOrigin as mouse
import CheckStationMapStackOrigin as route_map
from CheckBootBankFileReads import watch_addresses
from CheckPurchasedFuelMapQuadrant import BANKS, QUADRANT, RADIUS
from CheckPurchasedHyperJump import purchase
from CheckReachedMapRouteClear import observe_route_clear
from CheckStationFlightCycle import DISK, ROOT, payload
from CheckStationMapStackOrigin import observer_controls
from skoolkit.simutils import A, PC, SP


def inspect(*, after_quadrant_write=False):
    original_loader = mouse.check_intro_transition
    original_writer = Path.write_text
    previous_report = ROOT / 'Tools/Disasm/Reports/MapCallbackFirstPressChordVerification.json'
    previous = previous_report.read_bytes()
    karta = payload(7)
    assert karta[QUADRANT - 0xC000:RADIUS - 0xC000 + 1] == bytes.fromhex('0F 28')
    assert karta[0x09E:0x0A4] == bytes.fromhex('32 AD DF CD C3 DF')

    def preserve_report(path, data, *args, **kwargs):
        return len(data) if path == previous_report else original_writer(path, data, *args, **kwargs)

    def profile(stock, initial_quadrant, extra_bits=0):
        trace = {}

        def boot(*args, **kwargs):
            input_route = kwargs['flight_check']

            def route(cpu, ports, basic, dos, set_rom, *, mark_context):
                assert not trace and not mark_context
                memory = cpu.memory
                before_purchase = cpu.registers.copy()
                banks_before_purchase = [bytes(bank) for bank in memory.banks]
                prices, _ = purchase(cpu, (0, stock))
                fuel = bytes(memory[0x988E:0x9890])
                assert fuel == bytes((0, stock))
                # Прямые вызовы LANG меняют интерфейс, для кадрового опыта переносится только запас.
                for bank, previous_bank in zip(memory.banks, banks_before_purchase, strict=True):
                    bank[:] = previous_bank
                cpu.registers[:] = before_purchase
                memory.banks[2][0x188E:0x1890] = fuel
                arc = memory.banks[1]
                assert bytes(arc[QUADRANT - 0xC000:RADIUS - 0xC000 + 1]) == bytes.fromhex('0F 28')
                arc[QUADRANT - 0xC000] = initial_quadrant
                injected_at = []
                original_call = cpu.opcodes[0xCD]

                def before_dispatch():
                    if cpu.registers[PC] == 0xC0A1 and memory.o7ffd & 7 == 1:
                        index = QUADRANT - 0xC000
                        assert arc[index] == 3 and arc[RADIUS - 0xC000] == 9
                        injected_at.append(cpu.registers[PC])
                        arc[index] |= extra_bits
                    return original_call()

                if after_quadrant_write:
                    cpu.opcodes[0xCD] = before_dispatch
                try:
                    with watch_addresses(cpu, BANKS, BANKS) as accesses:
                        result = input_route(cpu, ports, basic, dos, set_rom, mark_context=mark_context)
                finally:
                    if after_quadrant_write:
                        cpu.opcodes[0xCD] = original_call
                assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 0x10)
                first = next(event for event in accesses if event[1] == QUADRANT)
                assert first == ('write', QUADRANT, 0xC09E)
                observed = Counter(accesses)
                assert observed['read', RADIUS, 0xDFD8] == observed['write', QUADRANT, 0xC09E] > 0
                assert arc[RADIUS - 0xC000] == 3 * stock
                quadrant_reads = {(pc, count) for (kind, address, pc), count in observed.items()
                                  if kind == 'read' and address == QUADRANT}
                writes = observed['write', QUADRANT, 0xC09E]
                assert quadrant_reads == (set() if stock == 2 else {(0xDFE6, writes), (0xE20C, 2 * writes)})
                final_banks = [bytes(bank) for bank in memory.banks]
                if after_quadrant_write:
                    assert injected_at == [0xC0A1] * writes
                    index = QUADRANT - 0xC000
                    assert arc[index] == 3 | extra_bits
                    final_banks[1] = final_banks[1][:index] + b'\x03' + final_banks[1][index + 1:]
                    trace.update(dispatch_calls=injected_at)
                trace.update(purchased_stock=stock, fuel_price=prices[1], radius=3 * stock,
                             arc_reads_and_writes=accesses, final_quadrant=final_banks[1][QUADRANT - 0xC000],
                             final_registers=list(cpu.registers), final_ram_sha256=sha256(
                                 b''.join(final_banks)).hexdigest())
                return result

            return original_loader(*args, **(kwargs | {'flight_check': route}))

        with patch.object(mouse, 'check_intro_transition', boot), patch.object(Path, 'write_text', preserve_report), \
                redirect_stdout(io.StringIO()):
            origin = mouse.check(first_press_chord=True)
        assert origin['passed'] and trace and previous_report.read_bytes() == previous
        trace['input_frames'] = origin['frames']
        if after_quadrant_write:
            trace['original_ISR_entries'] = origin['UI_ISR_entries']
        return trace

    if after_quadrant_write:
        masks = (4, 8, 16, 32, 64, 128, 252)
        reference = profile(3, 0x0F)
        for mask in masks:
            assert profile(3, 0x0F, mask) == reference, hex(mask)
        return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                    fuel_from_LANG=3, radius=reference['radius'], low_quadrant=3,
                    injected_high_bit_masks=masks, injection_before_call=0xC0A1,
                    dispatch_calls_per_profile=len(reference['dispatch_calls']),
                    original_ISR_entries_per_profile=reference['original_ISR_entries'],
                    complete_mouse_frames=len(reference['input_frames']),
                    final_normalized_RAM_sha256=reference['final_ram_sha256'],
                    final_CPU_registers_equal=True, final_RAM_equal_except_QuadrantCode=True,
                    arc_access_trace_and_mouse_frames_equal=True, native_execution=False,
                    assembly_executed=False, global_high_bit_purpose_proved=False)

    small = profile(2, 0x0F)
    visible = profile(3, 0x0F)
    changed = profile(3, 0xFF)
    assert visible == changed
    path = ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom'
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                original_station_callback_executed=True, purchased_fuel_written_by_original_LANG=True,
                fuel_market_entry_prepared=True, only_fuel_bytes_carried_into_mouse_run=True,
                original_quadrant=0x0F, variant_quadrant=0xFF,
                trace_and_final_state_equal_for_changed_quadrant=True,
                observer_controls=observer_controls(path.read_bytes(), BANKS),
                profiles=[small, visible], native_execution=False, assembly_executed=False)


def inspect_fueled_route():
    original_loader = route_map.check_intro_transition
    frames, quadrant_writes = [], []
    fuel = 3

    @contextmanager
    def watch(cpu, addresses, banks):
        if cpu.registers[PC] != 0x9A81:
            with watch_addresses(cpu, addresses, banks) as accesses:
                yield accesses
            return
        original_banks = dict(banks) if isinstance(banks, dict) else dict.fromkeys(addresses, banks)
        assert not original_banks.keys() & BANKS.keys()
        watched = original_banks | BANKS
        forwarded = []
        with watch_addresses(cpu, watched, watched) as accesses:
            yield forwarded
        forwarded.extend(event for event in accesses if event[1] in original_banks)
        frames.append([event for event in accesses if event[1] in BANKS])

    def boot(*args, **kwargs):
        itinerary = kwargs['flight_check']

        def finish(cpu, ports, basic, dos, set_rom, *, mark_context):
            memory = cpu.memory
            arrival = cpu.registers.copy()
            banks = [bytes(bank) for bank in memory.banks]
            purchase(cpu, (0, fuel))
            stock = bytes(memory[0x988E:0x9890])
            for bank, prior in zip(memory.banks, banks, strict=True):
                bank[:] = prior
            cpu.registers[:] = arrival
            memory.banks[2][0x188E:0x1890] = stock
            assert stock == bytes((0, fuel))
            original_store = cpu.opcodes[0x32]

            def observe_store():
                if cpu.registers[PC] == 0xC09E and memory.o7ffd & 7 == 1:
                    result = cpu.registers[A]
                    assert 0 <= result <= 3
                    assert memory.banks[1][RADIUS - 0xC000] == 3 * fuel
                    quadrant_writes.append((len(frames) + 1, result))
                return original_store()

            cpu.opcodes[0x32] = observe_store
            try:
                result = itinerary(cpu, ports, basic, dos, set_rom, mark_context=mark_context)
                observe_route_clear(cpu, cpu.tracer, watch=watch)
            finally:
                cpu.opcodes[0x32] = original_store
            return result

        return original_loader(*args, **(kwargs | {'flight_check': finish}))

    with patch.object(route_map, 'check_intro_transition', boot), patch.object(route_map, 'watch_addresses', watch), \
            redirect_stdout(io.StringIO()):
        base = route_map.check(add_route_point=True, second_route_point=True, fill_route=True, publish=False)
    assert base['passed'] and len(base['input_frames']) == 132 and len(frames) == 138, (
        base['passed'], len(base['input_frames']), len(frames))
    quadrant_orders = [tuple((kind, pc) for kind, address, pc in frame if address == QUADRANT) for frame in frames]
    expected_order = (('write', 0xC09E), ('read', 0xDFE6), ('read', 0xE20C), ('read', 0xE20C))
    for frame, order in enumerate(quadrant_orders, 1):
        writes_in_frame = sum(number == frame for number, _ in quadrant_writes)
        assert order == expected_order * writes_in_frame
    assert len(quadrant_writes) == 32 and {value for _, value in quadrant_writes} == {3}
    assert {pc for frame in frames for kind, address, pc in frame
            if (kind, address) == ('write', RADIUS)} == {0xC00F}
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(), complete_frames=len(frames),
                light_fuel_from_LANG=fuel, radius=3 * fuel, quadrant_writes=quadrant_writes,
                frames=[dict(frame=number, accesses=[dict(access=mode, address=address, PC=pc, count=count)
                            for (mode, address, pc), count in sorted(Counter(accesses).items())])
                        for number, accesses in enumerate(frames, 1) if accesses],
                layout_at_capacity=base['input_frames'][-1]['Layout_after'],
                only_purchased_fuel_carried_into_mouse_run=True, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--fill-route', action='store_true')
    modes.add_argument('--after-quadrant-write', action='store_true')
    args = parser.parse_args()
    if args.fill_route:
        result = inspect_fueled_route()
        name = 'PurchasedFuelMapFilledRouteArcVerification.json'
    else:
        result = inspect(after_quadrant_write=args.after_quadrant_write)
        name = ('PurchasedFuelMapMouseArcHighBitsVerification.json' if args.after_quadrant_write
                else 'PurchasedFuelMapMouseArcVerification.json')
    report = ROOT / 'Tools/Disasm/Reports' / name
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    if args.fill_route:
        print('Проверены дуги при заполнении и очистке маршрута с купленным топливом')
    elif args.after_quadrant_write:
        print('Сверены полные кадры карты с подстановкой старших битов после записи квадранта')
    else:
        print('Проверено открытие карты мышью с радиусами 6 и 9, включая изменённый исходный квадрант')
