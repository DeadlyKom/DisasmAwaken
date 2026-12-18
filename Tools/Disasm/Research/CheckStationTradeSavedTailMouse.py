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


def follow_row(cpu, mouse, activation, basic):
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
        assert [(row['frame'], row['address'], row['PC']) for row in purchases] == [
            (10, 0x9868, 0xC6B4), (16, 0x986A, 0xC6B4)]
        for purchase in purchases:
            preceding = frames[purchase['frame'] - 2]
            expected_index = preceding['scroll_base'] + preceding['selected_row']
            assert purchase['address'] == 0x9852 + 2 * expected_index
            assert purchase['raw_quantity'] == 1
        assert frames[-1]['event'] == 9 and frames[-1]['credits'] == 1878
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


def eject_purchased_cargo(cpu, ports, basic, dos, set_rom, *, observe_tail=False):
    memory = cpu.memory
    cpu.set_tracer(ports)
    cpu.registers[PC] = 0x7E5A
    run_with_rom(cpu, basic, dos, set_rom, 0xA82D, step_limit=10000000)
    set_rom(basic)
    cpu.run(0xA82D, 0xA85E, interrupts=True)
    for _ in range(64):
        cpu.run(0xA85E, 0xA85E, interrupts=True)
        assert (cpu.registers[SP], memory.o7ffd) == (0xBFFC, 0x10)

    cargo = 0x9BD4
    expected_prefix = bytearray(30)
    expected_prefix[22] = expected_prefix[24] = 1
    assert bytes(memory[cargo:cargo + 30]) == expected_prefix
    assert word(memory, 0x9BD0) == 1878
    symbols = structure_symbols()
    fields = {name: symbols[f'FACTIONRECORD.{name.upper()}']
              for name in ('ClassCode', 'Unknown11', 'PickupKind')}
    records = range(0xA100, 0xA740, symbols['FACTIONRECORD'])
    prior_cargo = {base for base in records if memory[base + fields['ClassCode']] == 0x13}
    index = 0x15
    row, mask = memory[0x9D4C + 2 * index:0x9D4E + 2 * index]
    handler = word(memory, 0x7017 + 2 * index)
    assert (row, mask, handler) == (0xFB, 2, 0x7594)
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
    expected_prefix[22] = 0
    assert bytes(memory[cargo:cargo + 30]) == expected_prefix
    assert ('read', 0xA790, 0x6494) in accesses
    assert not any(address in (0xA78D, 0xA78E, 0xA791, 0xA793) for _, address, _ in accesses)
    child, = [base for base in records if memory[base + fields['ClassCode']] == 0x13 and base not in prior_cargo]
    child_fields = {name: memory[child + offset] for name, offset in fields.items()}
    assert child_fields == dict(ClassCode=0x13, Unknown11=1, PickupKind=22)
    result = dict(cargo_slots=[11, 12], input_row=row, input_mask=mask, handler=handler,
                station_credits_carried_to_action=1878, ejected_cargo_byte=cargo + 22,
                created_cargo_record=dict(address=child, **child_fields),
                cargo_slot_12_preserved=True, watched_player_accesses=[event for event in accesses if event[1] in player],
                watched_cargo_writes=[event for event in accesses if event[0] == 'write' and cargo <= event[1] < cargo + 30],
                selected_departure_entry=0x7E5A, complete_flight_frames_before_press=64)
    if observe_tail:
        assert not any(address in tails for _, address, _ in accesses)
        assert ports.read_port == read_port and cpu.tracer is ports
        layout = fields | {'StateCode': symbols['FACTIONRECORD.STATECODE']}
        result['tail_accesses_on_ejection'] = 0
        result['following_frames'] = observe_ejected_record(cpu, ports, child, tails, layout)
    return result


def inspect(*, departure_after_trade=False, observe_tail=False):
    original = opening.check_intro_transition
    original_write = Path.write_text
    profiles = []
    for key, name in ((6, 'Equipment'), (5, 'Trade')):
        base = opening.ROOT / 'Tools/Disasm/Reports' / (name + 'CallbackFirstPressChordVerification.json')
        previous = base.read_bytes()
        observed = {}

        def loaded(*args, **kwargs):
            station_fn = kwargs['flight_check']

            def at_station(cpu, ports, basic, dos, set_rom, *, mark_context):
                result = station_fn(cpu, ports, basic, dos, set_rom, mark_context=mark_context)
                observed.update(follow_row(cpu, cpu.tracer, key, basic))
                if key == 5 and departure_after_trade:
                    observed['ejected_purchase'] = eject_purchased_cargo(cpu, ports, basic, dos, set_rom,
                                                                       observe_tail=observe_tail)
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
    parser.add_argument('--cargo-tail', action='store_true')
    args = parser.parse_args()
    result = inspect(departure_after_trade=True, observe_tail=args.cargo_tail)
    filename = ('PurchasedCargoRecordTailVerification.json' if args.cargo_tail
                else 'StationTradeSavedTailMouseVerification.json')
    if args.cargo_tail:
        trade, = (profile for profile in result.pop('profiles') if profile['opening_key'] == 5)
        result.update(original_disk_sha256=trade['original_disk_sha256'],
                      ejected_purchase=trade['ejected_purchase'])
    report = opening.ROOT / 'Tools/Disasm/Reports' / filename
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены хвосты записей в кадре выброса и 64 следующих кадрах' if args.cargo_tail
          else 'Проверены две торговые панели станции и шесть байтов сохраняемого хвоста')
