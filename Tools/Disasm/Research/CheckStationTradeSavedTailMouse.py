"""Наблюдение хвоста сохраняемого блока при действиях мышью в торговых панелях.

Документация: ../../../Docs/SavedStateLayout.md#торговые-панели-после-открытия-мышью
"""

from collections import Counter
import argparse
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
from unittest.mock import patch

from CheckBootBankFileReads import watch_addresses
from CheckControlsLegacySectorRead import run_with_rom
import CheckMapCallbackMouseOrigin as opening
from CheckStationMapStackOrigin import observer_controls
from VerifySources import structure_symbols
from skoolkit.simutils import PC, SP


TAIL = range(0x9904, 0x990A)
SECONDARY_CODE = range(0x735F, 0x741E)


def word(memory, address):
    return memory[address] | (memory[address + 1] << 8)


def owner_at(memory, x, y):
    owner = memory[0x8600 + 32 * (y // 8) + x // 8]
    assert owner
    index = owner - 1
    offset = ((index << 1) & 255) | (index >> 7)
    return memory[0x8500 + offset] | (memory[0x8500 + ((offset + 1) & 255)] << 8)


def follow_row(cpu, mouse, activation, basic, *, trade_credits=1878, cargo_slots=(11, 12)):
    equipment = activation == 6
    memory = cpu.memory
    key, header, local_x = (38, 27, 32) if equipment else (34, 35, 156)
    desired_row = 4 if equipment else 10
    row_address, scroll_base = (0x7217, 0x71B9) if equipment else (0x7068, 0x7026)
    primary = (0x7175, 0x724C) if equipment else (0x6FF1, 0x708E)
    base = 0xF0FD + 16 * key
    column, row, _, _ = memory[base:base + 4]
    x, y = column * 8 + local_x, (row * 8 + header + desired_row * 8 + 1) & 254
    assert owner_at(memory, x, y) == key
    ports = (x // 2, (-y // 2) & 255)
    tail_before = bytes(memory[TAIL.start:TAIL.stop])
    assert tail_before == bytes.fromhex('50ff64000000')
    buckets = dict.fromkeys(TAIL, 2)
    buckets.update(dict.fromkeys(SECONDARY_CODE, 5))
    controls = observer_controls(basic, buckets)
    buckets.update(dict.fromkeys(primary, 5))
    quantity_addresses = (0x9892,) if equipment else range(0x9852, 0x988E)
    buckets.update(dict.fromkeys(quantity_addresses, 2))
    buckets.update({0x983A: 2, 0xC000: 6})
    before_attempts = len(mouse.attempts)
    frames, purchases, accesses_by_site = [], [], Counter()
    buttons = (255,) * 3 + (253, 253, 252, 255, 255, 255) * 3
    for frame, button in enumerate(buttons, 1):
        assert owner_at(memory, x, y) == key
        mouse.x, mouse.y = ports
        mouse.buttons = button
        mouse.release_after_samples = 8 if button == 252 else None
        mouse.button_samples = []
        with watch_addresses(cpu, buckets, buckets) as accesses:
            cpu.run(0x9A81, 0x9A81, interrupts=True)
        assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 0x10)
        assert not any(address in TAIL or address in SECONDARY_CODE for _, address, _ in accesses)
        assert bytes(memory[TAIL.start:TAIL.stop]) == tail_before
        accesses_by_site.update(accesses)
        purchases.extend(dict(frame=frame, address=address, PC=pc, raw_quantity=memory[address])
                         for operation, address, pc in accesses
                         if operation == 'write' and address in quantity_addresses)
        frames.append(dict(frame=frame, buttons=button, selected_row=memory[row_address],
                           scroll_base=word(memory, scroll_base), description_index=memory[0x6ACC],
                           event=memory[0x983A], credits=word(memory, 0x984E)))
    assert len(mouse.attempts) == before_attempts
    assert desired_row in [frame['selected_row'] for frame in frames]
    assert accesses_by_site['read', primary[0], primary[0]]
    assert accesses_by_site['read', primary[1], primary[1]]
    if equipment:
        assert [(row['frame'], row['address'], row['PC']) for row in purchases] == [(16, 0x9892, 0xC6E2)]
        assert purchases[0]['raw_quantity'] == 1
        assert frames[-1]['event'] == 5 and frames[-1]['credits'] == 1980
    else:
        assert [(entry['frame'], entry['address'], entry['PC']) for entry in purchases] == [
            (4 + 6 * (slot - 10), 0x9852 + 2 * slot, 0xC6B4) for slot in cargo_slots]
        for purchase in purchases:
            preceding = frames[purchase['frame'] - 2]
            expected_index = preceding['scroll_base'] + preceding['selected_row']
            assert purchase['address'] == 0x9852 + 2 * expected_index
            assert purchase['raw_quantity'] == 1
        assert frames[-1]['event'] == 9 and frames[-1]['credits'] == trade_credits
    return dict(panel=key, pixels=[x, y], ports=ports, frames=frames, tail=tail_before.hex(),
                purchase_writes=purchases,
                accessed_sites=[dict(access=op, address=address, PC=pc, count=count)
                                for (op, address, pc), count in sorted(accesses_by_site.items())],
                observer_controls=controls, secondary_range=[SECONDARY_CODE.start, SECONDARY_CODE.stop],
                tail_accesses=0, secondary_range_accesses=0)


def observe_ejected_record(cpu, ports, child, tails, field_offsets):
    """Наблюдает обычные кадры после отпускания команды сброса."""
    memory, registers = cpu.memory, cpu.registers
    addresses = dict.fromkeys(tails | {child + offset for offset in (*field_offsets.values(), 1)}, 2)
    events, route = [], []
    initial_coordinates = [word(memory, child + offset) for offset in (0, 2, 4)]
    initial_state = {name: memory[child + offset] for name, offset in field_offsets.items()}
    assert initial_coordinates == [200, 200, 200] and initial_state['StateCode'] == 4
    initial_tail = bytes(memory[address] for address in sorted(tails))
    initial_reads = len(ports.attempts)
    for frame in range(1, 65):
        with watch_addresses(cpu, addresses, addresses) as accesses:
            cpu.run(0xA85E, 0xA85E, interrupts=True)
        assert (registers[SP], memory.o7ffd) == (0xBFFC, 0x10)
        events.extend((frame, *event) for event in accesses)
        coordinates = [word(memory, child + offset) for offset in (0, 2, 4)]
        state = {name: memory[child + offset] for name, offset in field_offsets.items()}
        assert coordinates == [200, 200, (200 - 19 * frame) & 0xFFFF] and state == initial_state
        route.append(dict(frame=frame, coordinates=coordinates))
    assert len(ports.attempts) == initial_reads
    assert not any(event[2] in tails for event in events)
    assert bytes(memory[address] for address in sorted(tails)) == initial_tail == bytes(len(tails))
    groups = Counter((mode, address, pc) for _, mode, address, pc in events)
    assert groups['read', child + field_offsets['StateCode'], 0xF847] == len(route)
    assert not any(address in (child + field_offsets['Unknown11'], child + field_offsets['PickupKind'])
                   for _, address, _ in groups)
    return dict(observed_frames=len(route), watched_tail_bytes=len(tails), record_start=child,
                initial_coordinates=initial_coordinates, preserved_fields=initial_state,
                record_snapshots=route, observed_field_offsets=field_offsets,
                field_accesses=[dict(mode=mode, address=address, PC=pc, count=count)
                                for (mode, address, pc), count in sorted(groups.items())])


def observe_uninstalled_tractor(cpu, ports, child, fields):
    """Сравнивает нажатия B до и после истечения задержки сброса."""
    memory = cpu.memory
    delay, equipment, mode, request, target = 0xA85F, 0x9C24, 0x7318, 0xAA8E, 0x9B1B
    handler, delay_return, equipment_return = 0x7439, 0x743D, 0x7447
    cargo_fields = (child + fields['Unknown11'], child + fields['PickupKind'])
    watched = dict.fromkeys((delay, equipment, request, *range(target, target + 3), *cargo_fields), 2)
    watched.update(dict.fromkeys((mode, handler, delay_return, equipment_return), 5))
    assert memory[delay] == 20 and memory[equipment] == 255
    assert memory[mode] == memory[request] == 0
    assert list(memory[target:target + 3]) == [255] * 3
    index = 0x13
    row, mask = memory[0x9D4C + 2 * index:0x9D4E + 2 * index]
    assert (row, mask, word(memory, 0x7017 + 2 * index)) == (0x7F, 0x10, handler)
    original_read_port = ports.read_port

    def beam_key(registers, port, offset=0):
        value = original_read_port(registers, port, offset)
        if port & 255 == 0xFE and not (port >> 8) & (row ^ 255):
            return value & (mask ^ 255)
        return value

    pressed = []
    for frame in range(1, 22):
        before_delay = memory[delay]
        if frame in (1, 21):
            with patch.object(ports, 'read_port', beam_key), watch_addresses(cpu, watched, watched) as accesses:
                cpu.set_tracer(ports)
                cpu.run(0xA85E, 0xA85E, interrupts=True)
            cpu.set_tracer(ports)
            assert ('read', handler, handler) in accesses
            assert ('read', delay_return, delay_return) in accesses
            equipment_reads = [event for event in accesses if event[0] == 'read' and event[1] == equipment]
            assert bool(equipment_reads) == (frame == 21)
            assert (('read', equipment_return, equipment_return) in accesses) == (frame == 21)
            assert not any(address in cargo_fields for _, address, _ in accesses)
            assert not any(op == 'write' and address in (mode, request, *range(target, target + 3))
                           for op, address, _ in accesses)
            pressed.append(dict(frame=frame, delay_before=before_delay, delay_after=memory[delay],
                                equipment_reads=equipment_reads, mode=memory[mode], request=memory[request],
                                targets=list(memory[target:target + 3])))
        else:
            cpu.run(0xA85E, 0xA85E, interrupts=True)
        assert (cpu.registers[SP], memory.o7ffd) == (0xBFFC, 0x10)
    assert [(entry['delay_before'], entry['delay_after']) for entry in pressed] == [(20, 19), (0, 10)]
    assert all((entry['mode'], entry['request'], entry['targets']) == (0, 0, [255] * 3) for entry in pressed)
    return dict(record_start=child, equipment=memory[equipment], input_row=row, input_mask=mask,
                handler=handler, observed_frames=21, presses=pressed)


def enter_flight(cpu, ports, basic, dos, set_rom):
    """Запускает существующий вход вылета и исполняет первые 64 кадра ACTION."""
    memory = cpu.memory
    cpu.set_tracer(ports)
    cpu.registers[PC] = 0x7E5A
    run_with_rom(cpu, basic, dos, set_rom, 0xA82D, step_limit=10000000)
    set_rom(basic)
    cpu.run(0xA82D, 0xA85E, interrupts=True)
    for _ in range(64):
        cpu.run(0xA85E, 0xA85E, interrupts=True)
        assert (cpu.registers[SP], memory.o7ffd) == (0xBFFC, 0x10)


def collect_ejected_cargo(cpu, ports, ejection):
    """Наводится штатными клавишами и подбирает захваченный груз."""
    memory = cpu.memory
    child = ejection['created_cargo_record']['address']
    quantity = ejection['ejected_cargo_byte']
    symbols = structure_symbols()
    amount_field = child + symbols['FACTIONRECORD.UNKNOWN11']
    kind_field = child + symbols['FACTIONRECORD.PICKUPKIND']
    reuse_field = child + symbols['FACTIONRECORD.REUSEBYTE']
    target, request = 0x9B1B, 0xAA8E
    tonnage, event_flags, shield = 0x9BD2, 0xA78C, 0xA794
    assert (memory[target], memory[request], memory[quantity]) == (255, 1, 0)
    assert (memory[amount_field], memory[kind_field]) == (1, 20)
    codes = {index: tuple(memory[0x9D4C + 2 * index:0x9D4E + 2 * index]) for index in (0, 3, 6, 8)}
    assert codes == {0: (0xFD, 2), 3: (0xBF, 2), 6: (0xFD, 1), 8: (0x7F, 2)}
    original_read_port = ports.read_port
    watched = dict.fromkeys((quantity, amount_field, kind_field, target, request), 2)
    watched.update(dict.fromkeys((tonnage, event_flags, shield, reuse_field), 2))
    text_slots = range(0xEC80, 0xECA0)
    watched.update(dict.fromkeys((*text_slots, 0xEC5D, 0xEC5E), 1))
    watched[0x7317] = 5

    def flight_keys(registers, port, offset=0):
        value = original_read_port(registers, port, offset)
        if port & 255 == 0xFE:
            for index in pressed:
                row, mask = codes[index]
                if not (port >> 8) & (row ^ 255):
                    value &= mask ^ 255
        return value

    observations, events = [], []
    for frame in range(1, 42):
        pressed = (0, 3, 8) if frame <= 36 else (6,)
        with patch.object(ports, 'read_port', flight_keys), watch_addresses(cpu, watched, watched) as accesses:
            cpu.set_tracer(ports)
            cpu.run(0xA85E, 0xA85E, interrupts=True)
        cpu.set_tracer(ports)
        assert (cpu.registers[SP], memory.o7ffd) == (0xBFFC, 0x10)
        relevant = [event for event in accesses if event[0] == 'write'
                    or event[1] in (amount_field, kind_field, 0x7317)
                    or event[1] == reuse_field and frame == 41]
        events.extend((frame, *event) for event in relevant)
        observations.append(dict(frame=frame, coordinates=[word(memory, child + i) for i in (0, 2, 4)],
                                 target=memory[target], request=memory[request], quantity=memory[quantity],
                                 tonnage=memory[tonnage], event_flags=memory[event_flags], shield=memory[shield]))
    index = (child - 0xA100) // 64
    assert [entry['target'] for entry in observations] == [255] * 12 + [index] * 28 + [255]
    assert [entry['quantity'] for entry in observations] == [0] * 40 + [1]
    assert (13, 'write', target, 0xE40E) in events
    assert (13, 'write', request, 0xE3CC) in events
    assert (41, 'read', amount_field, 0x73D1) in events
    assert (41, 'read', kind_field, 0x73CD) in events
    assert (41, 'write', target, 0x73AD) in events
    assert (41, 'write', quantity, 0x73F7) in events
    assert [entry['tonnage'] for entry in observations] == [17] * 40 + [18]
    assert (41, 'write', tonnage, 0x73F9) in events
    assert memory[reuse_field] & 0x10 == 0
    assert all(entry['event_flags'] == 0 and entry['shield'] == 46 for entry in observations)
    assert not any(op == 'write' and address in (event_flags, shield) for _, op, address, _ in events)
    text_slot = 0xEC8C
    for address, writer in ((text_slot, 0xEC77), (text_slot + 1, 0xEC79), (text_slot, 0xECB6)):
        assert (41, 'write', address, writer) in events
    text_bank = memory.banks[1]
    assert bytes(text_bank[text_slot - 0xC000:text_slot - 0xC000 + 2]) == bytes((1, 0x6D))
    assert word(memory, child) == 0x8000
    return dict(record_start=child, selected_index=index, captured_frame=13, collected_frame=41,
                deactivated_component0=word(memory, child), input_table=codes,
                steering_frames=36, text_queue_slot=text_slot, text_queue_bank=1,
                frames=observations, watched_events=events)


def buy_and_enable_tractor(cpu, mouse, ports, basic, dos, set_rom, *, purchase_cargo=False):
    """Покупает луч через список оснащения и включает его клавишей B после вылета."""
    memory = cpu.memory
    column, row = memory[0xF0FD + 16 * 38:0xF0FF + 16 * 38]
    x, scroll_y = column * 8 + 32, row * 8 + 106
    assert (memory[0x98A2], word(memory, 0x984E)) == (255, 2000)

    def mouse_frame(y, buttons, release=None, *, pixel_x=x):
        mouse.x, mouse.y = pixel_x // 2, (-y // 2) & 255
        mouse.buttons, mouse.release_after_samples, mouse.button_samples = buttons, release, []
        cpu.run(0x9A81, 0x9A81, interrupts=True)
        assert (cpu.registers[SP], memory.o7ffd) == (0x5FFF, 0x10)

    for _ in range(3):
        mouse_frame(scroll_y, 255)
    assert owner_at(memory, x, scroll_y) == 38
    scroll_bases = []
    for _ in range(18):
        mouse_frame(scroll_y, 254, 10)
        for _ in range(3):
            mouse_frame(scroll_y, 255)
        scroll_bases.append(word(memory, 0x71B9))
        if scroll_bases[-1] >= 11:
            break
    assert scroll_bases[-1] == 11
    y = row * 8 + 28 + 8 * (20 - scroll_bases[-1])
    assert owner_at(memory, x, y) == 38
    for _ in range(3):
        mouse_frame(y, 255)
    mouse_frame(y, 253)
    assert (memory[0x6ACC], memory[0x98A2], word(memory, 0x984E)) == (20, 255, 2000)
    for _ in range(3):
        mouse_frame(y, 255)
    watched_purchase = {0x98A2: 2}
    with watch_addresses(cpu, watched_purchase, watched_purchase) as purchase:
        mouse_frame(y, 253)
    assert (memory[0x983A], memory[0x98A2], word(memory, 0x984E)) == (5, 254, 1700)
    assert [event for event in purchase if event[0] == 'write'] == [('write', 0x98A2, 0xC6E2)]
    for _ in range(3):
        mouse_frame(y, 255)

    trade = {}
    expected_credits = 1700
    if purchase_cargo:
        close_y = row * 8 + 4
        assert owner_at(memory, x, close_y) == 38
        for buttons in (255, 255, 255, 254, 255, 255, 255):
            mouse_frame(close_y, buttons, 10 if buttons == 254 else None)
        trade_x, trade_y = 52, 164
        assert owner_at(memory, trade_x, trade_y) == 5
        for buttons in (255, 255, 255, 253, 255, 255, 255, 255):
            mouse_frame(trade_y, buttons, pixel_x=trade_x)
        assert word(memory, 0x9E7E) == 5
        expected_credits = 1519
        trade = follow_row(cpu, mouse, 5, basic, trade_credits=expected_credits, cargo_slots=(10, 11, 12))
        assert memory[0x98A2] == 254
    enter_flight(cpu, ports, basic, dos, set_rom)
    assert (memory[0x9C24], word(memory, 0x9BD0), memory[0xA85F]) == (254, expected_credits, 0)
    assert (memory[0x7318], memory[0xAA8E]) == (0, 0)
    original_read_port = ports.read_port

    def beam_key(registers, port, offset=0):
        value = original_read_port(registers, port, offset)
        return value & 0xEF if port & 255 == 0xFE and not port & 0x8000 else value

    watched_flight = {0x7318: 5, 0x7439: 5, 0x9C24: 2, 0xA85F: 2, 0xAA8E: 2}
    with patch.object(ports, 'read_port', beam_key), watch_addresses(cpu, watched_flight, watched_flight) as enabled:
        cpu.set_tracer(ports)
        cpu.run(0xA85E, 0xA85E, interrupts=True)
    cpu.set_tracer(ports)
    assert ('read', 0x7439, 0x7439) in enabled
    assert (memory[0x7318], memory[0xA85F], memory[0xAA8E]) == (1, 10, 1)
    assert [event for event in enabled if event[0] == 'write'] == [
        ('write', 0xA85F, 0x7440), ('write', 0x7318, 0x7453), ('write', 0xAA8E, 0x72F7)]
    assert (cpu.registers[SP], memory.o7ffd) == (0xBFFC, 0x10)
    result = dict(scroll_bases=scroll_bases, equipment_index=20, mouse_pixels=[x, y],
                  station_equipment_address=0x98A2, action_equipment_address=0x9C24,
                  purchased_code=254, credits_before=2000, credits_carried_to_action=expected_credits,
                  purchase_accesses=purchase, selected_departure_entry=0x7E5A, frames_before_press=64,
                  mode_after=memory[0x7318], delay_after=memory[0xA85F],
                  request_at_end_of_frame=memory[0xAA8E], flight_accesses=enabled)
    if purchase_cargo:
        result['trade_button_pixels'] = [trade_x, trade_y]
        result['cargo_purchases'] = trade['purchase_writes']
        for _ in range(10):
            cpu.run(0xA85E, 0xA85E, interrupts=True)
        assert (memory[0x7318], memory[0xA85F]) == (1, 0)
        result['ejected_cargo'] = press_eject_key(
            cpu, ports, frames_before_press=75, expected_credits=expected_credits, cargo_slots=(10, 11, 12))
        assert memory[0x7318] == 1
        result['mode_after_ejection'] = memory[0x7318]
        result['request_after_ejection'] = memory[0xAA8E]
        result['target0_after_ejection'] = memory[0x9B1B]
        result['cargo_collection'] = collect_ejected_cargo(cpu, ports, result['ejected_cargo'])
    return result


def eject_purchased_cargo(cpu, ports, basic, dos, set_rom, *, observe_tail=False, observe_tractor=False):
    enter_flight(cpu, ports, basic, dos, set_rom)
    return press_eject_key(cpu, ports, frames_before_press=64,
                          observe_tail=observe_tail, observe_tractor=observe_tractor)


def press_eject_key(cpu, ports, *, frames_before_press, expected_credits=1878, cargo_slots=(11, 12),
                    observe_tail=False, observe_tractor=False):
    memory = cpu.memory
    cargo = 0x9BD4
    expected_prefix = bytearray(30)
    for slot in cargo_slots:
        expected_prefix[2 * slot] = 1
    ejected_offset = 2 * cargo_slots[0]
    assert bytes(memory[cargo:cargo + 30]) == expected_prefix
    assert word(memory, 0x9BD0) == expected_credits
    symbols = structure_symbols()
    fields = {name: symbols[f'FACTIONRECORD.{name.upper()}']
              for name in ('ClassCode', 'Unknown11', 'PickupKind')}
    records = range(0xA100, 0xA740, symbols['FACTIONRECORD'])
    prior_cargo = {base for base in records if memory[base + fields['ClassCode']] == 0x13}
    index = 0x15
    row, mask = memory[0x9D4C + 2 * index:0x9D4E + 2 * index]
    handler = word(memory, 0x7017 + 2 * index)
    assert (row, mask, handler) == (0xFB, 2, 0x7594)
    tonnage = memory[0x9BD2]
    player = range(0xA78C, 0xA795)
    watched = dict.fromkeys((*player, *range(cargo, cargo + 30)), 2)
    watched[handler] = 5
    tails = {base + offset for base in (*records, 0xA740) for offset in range(0x27, 0x40)}
    if observe_tail:
        watched.update(dict.fromkeys(tails, 2))
        assert len(tails) == 650 and all(memory[address] == 0 for address in tails)
    read_port = ports.read_port
    presses = []

    def pressed_key(registers, port, offset=0):
        value = read_port(registers, port, offset)
        if port & 255 == 0xFE and not (port >> 8) & (row ^ 255):
            presses.append(registers[PC])
            return value & (mask ^ 255)
        return value

    with patch.object(ports, 'read_port', pressed_key), watch_addresses(cpu, watched, watched) as accesses:
        cpu.set_tracer(ports)
        cpu.run(0xA85E, 0xA85E, interrupts=True)
    cpu.set_tracer(ports)
    assert presses and ('read', handler, handler) in accesses
    assert (cpu.registers[SP], memory.o7ffd) == (0xBFFC, 0x10)
    expected_prefix[ejected_offset] = 0
    assert bytes(memory[cargo:cargo + 30]) == expected_prefix
    assert memory[0x9BD2] == tonnage
    assert ('read', 0xA790, 0x6494) in accesses
    assert not any(address in (0xA78D, 0xA78E, 0xA791, 0xA793) for _, address, _ in accesses)
    child, = [base for base in records if memory[base + fields['ClassCode']] == 0x13 and base not in prior_cargo]
    child_fields = {name: memory[child + offset] for name, offset in fields.items()}
    assert child_fields == dict(ClassCode=0x13, Unknown11=1, PickupKind=ejected_offset)
    result = dict(cargo_slots=list(cargo_slots), input_row=row, input_mask=mask, handler=handler,
                station_credits_carried_to_action=expected_credits, ejected_cargo_byte=cargo + ejected_offset,
                tonnage_before_and_after_ejection=tonnage,
                created_cargo_record=dict(address=child, **child_fields),
                cargo_slot_12_preserved=True, watched_player_accesses=[event for event in accesses if event[1] in player],
                watched_cargo_writes=[event for event in accesses if event[0] == 'write' and cargo <= event[1] < cargo + 30],
                selected_departure_entry=0x7E5A,
                complete_flight_frames_before_press=frames_before_press)
    if observe_tail:
        assert not any(address in tails for _, address, _ in accesses)
        assert ports.read_port == read_port and cpu.tracer is ports
        layout = fields | {'StateCode': symbols['FACTIONRECORD.STATECODE']}
        result['tail_accesses_on_ejection'] = 0
        result['following_frames'] = observe_ejected_record(cpu, ports, child, tails, layout)
    if observe_tractor:
        result['uninstalled_tractor'] = observe_uninstalled_tractor(cpu, ports, child, fields)
    return result


def inspect(*, departure_after_trade=False, observe_tail=False, observe_tractor=False, buy_tractor=False,
            purchase_cargo=False):
    original = opening.check_intro_transition
    original_write = Path.write_text
    profiles = []
    panels = ((6, 'Equipment'),) if buy_tractor else ((6, 'Equipment'), (5, 'Trade'))
    for key, name in panels:
        base = opening.ROOT / 'Tools/Disasm/Reports' / (name + 'CallbackFirstPressChordVerification.json')
        previous = base.read_bytes()
        observed = {}

        def loaded(*args, **kwargs):
            station_fn = kwargs['flight_check']

            def at_station(cpu, ports, basic, dos, set_rom, *, mark_context):
                result = station_fn(cpu, ports, basic, dos, set_rom, mark_context=mark_context)
                if buy_tractor:
                    observed['purchased_tractor'] = buy_and_enable_tractor(
                        cpu, cpu.tracer, ports, basic, dos, set_rom, purchase_cargo=purchase_cargo)
                    return result
                observed.update(follow_row(cpu, cpu.tracer, key, basic))
                if key == 5 and departure_after_trade:
                    observed['ejected_purchase'] = eject_purchased_cargo(
                        cpu, ports, basic, dos, set_rom, observe_tail=observe_tail, observe_tractor=observe_tractor)
                return result

            kwargs['flight_check'] = at_station
            return original(*args, **kwargs)

        def preserve_report(path, data, *args, **kwargs):
            if path == base:
                return len(data)
            return original_write(path, data, *args, **kwargs)

        with (patch.object(opening, 'check_intro_transition', loaded),
              patch.object(Path, 'write_text', preserve_report), redirect_stdout(io.StringIO())):
            opened = opening.check(first_press_chord=True, activation_key=key)
        assert base.read_bytes() == previous
        profiles.append(dict(opening_key=key, opening_frames=len(opened['frames']),
                             original_disk_sha256=opened['original_disk_sha256'], **observed))
    return dict(passed=True, profiles=profiles, physical_tail_bank=2, input_ports_only=True,
                original_station_and_TRDOS_ROM_executed=True, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    observation = parser.add_mutually_exclusive_group()
    observation.add_argument('--cargo-tail', action='store_true')
    observation.add_argument('--cargo-uninstalled-tractor', action='store_true')
    observation.add_argument('--buy-tractor', action='store_true')
    observation.add_argument('--buy-tractor-and-eject', action='store_true')
    args = parser.parse_args()
    result = inspect(departure_after_trade=True, observe_tail=args.cargo_tail,
                     observe_tractor=args.cargo_uninstalled_tractor,
                     buy_tractor=args.buy_tractor or args.buy_tractor_and_eject,
                     purchase_cargo=args.buy_tractor_and_eject)
    filename = 'StationTradeSavedTailMouseVerification.json'
    message = 'Проверены две торговые панели станции и шесть байтов сохраняемого хвоста'
    if args.cargo_tail:
        filename = 'PurchasedCargoRecordTailVerification.json'
        message = 'Проверены хвосты записей в кадре выброса и 64 следующих кадрах'
    if args.cargo_uninstalled_tractor:
        filename = 'PurchasedCargoUninstalledTractorVerification.json'
        message = 'Проверены два отказа команды силового луча после штатного сброса груза'
    if args.buy_tractor:
        filename = 'PurchasedTractorFlightVerification.json'
        message = 'Проверены покупка силового луча, перенос оснащения и включение в полёте'
    if args.buy_tractor_and_eject:
        filename = 'PurchasedTractorAndEjectedCargoVerification.json'
        message = 'Проверены покупки луча и груза, вылет, выброс, захват и подбор груза'
    if args.cargo_tail or args.cargo_uninstalled_tractor:
        trade, = (profile for profile in result.pop('profiles') if profile['opening_key'] == 5)
        result.update(original_disk_sha256=trade['original_disk_sha256'],
                      ejected_purchase=trade['ejected_purchase'])
    report = opening.ROOT / 'Tools/Disasm/Reports' / filename
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(message)
