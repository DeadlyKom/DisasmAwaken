"""Физические ключи и коды дополнительных маркеров при вылете и стыковке.

Документация: ../../../Docs/AuxiliaryMapPoints.md#ключи-и-коды-при-вылете-и-возврате
"""
from collections import Counter, defaultdict
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from math import isqrt
from unittest.mock import patch

import CheckActionStationTemplateFlight as flight
from CheckAwakenBasicRun import BasicLoadMemory
from CheckBootBankFileReads import check_intro_transition, watch_addresses
from CheckStationMapStackOrigin import observer_controls
from CheckStationFlightCycle import DISK, ROOT, payload
from CheckMusic import Simulator
from skoolkit.simutils import A, B, C, D, E, H, L, PC, SP, xB, xC, xD, xE


STATION = range(0x997B, 0x99AF)
FLIGHT = range(0x9CFD, 0x9D31)
BUFFER = range(0x4140, 0x4174)
ORDER_STATION = range(0x9970, STATION.start)
ORDER_FLIGHT = range(0x9CF2, FLIGHT.start)
ORDER_BUFFER = range(0x4135, BUFFER.start)
DISTANCE_STATION = range(0x9907, 0x990A)
DRAW_LIST_START, UNKNOWN_TAIL_START = 0xF3DE, 0xFA8A
WATCHED = {**dict.fromkeys(STATION, 'station'), **dict.fromkeys(FLIGHT, 'flight'),
           **dict.fromkeys(BUFFER, 'buffer'), **dict.fromkeys(ORDER_STATION, 'order_station'),
           **dict.fromkeys(ORDER_FLIGHT, 'order_flight'), **dict.fromkeys(ORDER_BUFFER, 'order_buffer')}


def install(cpu, events, watched=WATCHED, *, station_draw_trace=None, banks_seen=None, banked_events=None):
    memory = cpu.memory
    active = False
    station_loaded = False

    def observe(mode, address, value):
        if address in watched:
            pc = cpu.registers[PC]
            events[mode, pc, address, value] += 1
            if banks_seen is not None:
                banks_seen[mode, pc, address].add(memory.o7ffd & 7)
            if banked_events is not None:
                banked_events[memory.o7ffd & 7, mode, pc, address, value] += 1
        if station_draw_trace is not None:
            observe_draw_access(mode, address, value)

    def observe_draw_access(mode, address, value):
        nonlocal station_loaded
        pc = cpu.registers[PC]
        if not station_loaded:
            if (mode, pc, address) != ('read', 0x4229, 0x4000):
                return
            station_loaded = True
            station_draw_trace['tail_at_restore'] = bytes(memory.banks[0][UNKNOWN_TAIL_START - 0xC000:])
        if address >= DRAW_LIST_START and memory.o7ffd & 7 == 0:
            station_draw_trace['accesses'][mode, pc, address, value] += 1

    class Observed(type(memory)):
        def __getitem__(self, address):
            value = super().__getitem__(address)
            if active and isinstance(address, int):
                observe('read', address, value)
            return value

        def __setitem__(self, address, value):
            if active and isinstance(address, int):
                observe('write', address, value)
            return super().__setitem__(address, value)

    memory.__class__ = Observed
    for opcode, operation in enumerate(tuple(cpu.opcodes)):
        def execute(operation=operation):
            nonlocal active
            active = True
            try:
                return operation()
            finally:
                active = False
        cpu.opcodes[opcode] = execute


def verify_observer(basic):
    memory = BasicLoadMemory()
    memory.roms = (basic, basic)
    cpu = Simulator(memory)
    events = Counter()
    install(cpu, events)
    expected = Counter()
    for address in WATCHED:
        cpu.registers[H], cpu.registers[L] = divmod(address, 256)
        cpu.registers[A] = memory[address]
        for opcode, mode in ((0x7E, 'read'), (0x77, 'write')):
            pc = basic.index(bytes((opcode,)))
            cpu.registers[PC] = pc
            cpu.run()
            expected[mode, pc, address, 0] += 1
    assert events == expected
    return sum(events.values())


def reopen_map(cpu, mouse, station_bytes):
    memory, registers = cpu.memory, cpu.registers
    fixed = memory.banks[2]
    addresses = range(STATION.start, STATION.stop)
    watched = {address + alias: 2 for address in (*addresses, *DISTANCE_STATION) for alias in (0, 0x4000)}
    visits = []
    frames = []
    requested_sectors = len(mouse.attempts)
    distance_before = bytes(fixed[0x1907:0x190A])
    previous_tracer = cpu.tracer
    previous_opcodes = cpu.opcodes.copy()
    cpu.set_tracer(mouse)
    opcode = payload(7)[0x100]
    assert opcode == memory.banks[1][0x100] == 0x7E

    def read_indirect():
        if registers[PC] == 0xC100 and memory.o7ffd & 7 == 1:
            visits.append((registers[PC], memory.o7ffd))
        previous_opcodes[opcode]()

    cpu.opcodes[opcode] = read_indirect
    mouse.x, mouse.y = flight.station_owner_ports(memory, 3)
    mouse.release_after = None
    try:
        for number, buttons in enumerate((255, 253, 255, 255, 255, 255), 1):
            start = len(visits)
            mouse.buttons = buttons
            with watch_addresses(cpu, watched, watched) as accesses:
                cpu.run(0x9A81, 0x9A81, interrupts=True)
            assert (registers[PC], registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 16)
            frames.append(dict(frame=number, buttons=buttons, auxiliary_visits=visits[start:],
                               accesses=[event for event in accesses if (event[1] & 0xBFFF) in addresses],
                               distance_accesses=[event for event in accesses if (event[1] & 0xBFFF) in DISTANCE_STATION]))
    finally:
        cpu.set_tracer(previous_tracer)
        cpu.opcodes[:] = previous_opcodes
    assert len(visits) == 12 and set(visits) == {(0xC100, 0x19)}, visits
    assert len(mouse.attempts) == requested_sectors
    assert bytes(fixed[STATION.start - 0x8000:STATION.stop - 0x8000]) == station_bytes
    reads = Counter((address, pc) for frame in frames for operation, address, pc in frame['accesses'] if operation == 'read')
    assert all(operation == 'read' for frame in frames for operation, _, _ in frame['accesses'])
    expected = Counter({(address, 0xC100): 1 for address in range(0x99A3, 0x99AF)})
    for key in range(8):
        for byte, pc in enumerate((0xC109, 0xC10C, 0xC10F, 0xC112)):
            expected[0x9983 + 4 * key + byte, pc] = 1
    assert reads == expected
    assert [frame['frame'] for frame in frames if frame['accesses']] == [4]
    distance_after = bytes(fixed[0x1907:0x190A])
    assert distance_before == bytes.fromhex('00 03 00') and distance_after == bytes(3)
    assert [(frame['frame'], event) for frame in frames for event in frame['distance_accesses']] == [
        (4, ('write', 0x9908, 0xE830))]
    return dict(mouse_ports=[mouse.x, mouse.y], frames=frames, record_unchanged=True, additional_sector_reads=0,
                distance_before=distance_before.hex(), distance_after=distance_after.hex())


def measure_selected_point(cpu, mouse):
    memory, registers = cpu.memory, cpu.registers
    fixed = memory.banks[2]
    distance_fields = tuple(range(0x9907, 0x990A))
    watched = {address + alias: 2 for address in distance_fields for alias in (0, 0x4000)}
    previous_tracer = cpu.tracer
    previous_opcodes = cpu.opcodes.copy()
    cpu.set_tracer(mouse)
    initial = bytes(fixed[0x1907:0x190A])
    operands = []
    stores = []
    frames = []
    karta = payload(7)
    entry, store = 0xE7BA, 0xE830
    assert karta[entry - 0xC000] == 0xE5
    assert karta[store - 0xC000:store - 0xC000 + 3] == bytes.fromhex('32 08 99')

    def trace_distance(pc):
        if memory.o7ffd & 7 != 1:
            return
        if pc == entry:
            operands.append(dict(frame=number, selected=[256 * registers[E] + registers[C], 256 * registers[D] + registers[B]],
                current=[256 * registers[xE] + registers[xC], 256 * registers[xD] + registers[xB]]))
        else:
            stores.append(dict(frame=number, pc=pc, value=registers[A]))

    for site in (entry, store):
        opcode = karta[site - 0xC000]
        operation = cpu.opcodes[opcode]

        def execute(operation=operation, site=site):
            if registers[PC] == site:
                trace_distance(site)
            operation()

        cpu.opcodes[opcode] = execute

    # Та же экранная точка, что в исходном сценарии выбора на карте после загрузки.
    mouse.x, mouse.y = 60, 236
    index = fixed[0x600 + 32 * 5 + 15]
    assert index and int.from_bytes(fixed[0x500 + 2 * (index - 1):0x500 + 2 * index], 'little') == 11
    requested_sectors = len(mouse.attempts)
    try:
        for number, buttons in enumerate((255, 253, 255, 255, 255, 255), 1):
            mouse.buttons = buttons
            with watch_addresses(cpu, watched, watched) as accesses:
                cpu.run(0x9A81, 0x9A81, interrupts=True)
            assert (registers[PC], registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 16)
            frames.append(dict(frame=number, buttons=buttons, accesses=list(accesses)))
    finally:
        cpu.set_tracer(previous_tracer)
        cpu.opcodes[:] = previous_opcodes
    assert len(mouse.attempts) == requested_sectors
    assert len(operands) == len(stores) == 1, (operands, stores, frames)
    pair, result = operands[0], stores[0]
    assert pair['frame'] == result['frame']
    squares = sum((((current - selected + 32768) & 65535) - 32768)**2
                  for selected, current in zip(pair['selected'], pair['current'], strict=True))
    expected = 255 if squares > 65535 else (max(1, isqrt(squares // 9)) if squares else 0)
    assert result['value'] == expected
    final = bytes(fixed[0x1907:0x190A])
    assert final == bytes((initial[0], expected, initial[2]))
    assert [(frame['frame'], event) for frame in frames for event in frame['accesses']] == [
        (result['frame'], ('write', 0x9908, store))]
    return dict(mouse_ports=[mouse.x, mouse.y], operands=pair, result=result,
                initial_bytes=initial.hex(), final_bytes=final.hex(), frames=frames, additional_sector_reads=0)


def inspect():
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    symbols = json.loads((ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes())
    station_bytes = payload(4)[STATION.start - 0x6000:STATION.stop - 0x6000]
    disk_flight = payload(17)[FLIGHT.start - 0x6000:FLIGHT.stop - 0x6000]
    assert len(STATION) == len(FLIGHT) == len(BUFFER) == 52
    assert STATION.start - 0x983B == FLIGHT.start - 0x9BBD == BUFFER.start - 0x4000
    assert station_bytes != disk_flight
    order_bytes = payload(4)[ORDER_STATION.start - 0x6000:ORDER_STATION.stop - 0x6000]
    disk_order = payload(17)[ORDER_FLIGHT.start - 0x6000:ORDER_FLIGHT.stop - 0x6000]
    assert len(ORDER_STATION) == len(ORDER_FLIGHT) == len(ORDER_BUFFER) == 11
    assert order_bytes == disk_order == bytes.fromhex('22 00 00 00 00 00 00 00 00 00 00')
    controls = verify_observer(basic)
    events = Counter()
    context = {}
    station_draw_trace = {'accesses': Counter()}
    watched = WATCHED | dict.fromkeys(DISTANCE_STATION, 'station_distance')

    def observe_route(cpu, *args, **kwargs):
        memory = cpu.memory
        context['station_before'] = bytes(memory[STATION.start:STATION.stop])
        assert context['station_before'] == station_bytes
        assert bytes(memory[ORDER_STATION.start:ORDER_STATION.stop]) == order_bytes
        install(cpu, events, watched, station_draw_trace=station_draw_trace)
        original_news = flight.open_news_after_docking
        mice = []

        def capture_mouse(cpu, ports):
            return original_news(cpu, ports, after_panel=lambda _, mouse: mice.append(mouse))

        with patch.object(flight, 'open_news_after_docking', capture_mouse):
            result = flight.check_route(cpu, *args, **kwargs, symbols=symbols, dock=True)
        context['station_after'] = bytes(memory[STATION.start:STATION.stop])
        context['order_after'] = bytes(memory[ORDER_STATION.start:ORDER_STATION.stop])
        context['draw_page_after'] = bytes(memory.banks[0][DRAW_LIST_START - 0xC000:])
        context['roundtrip_events'] = events.copy()
        context['roundtrip_draw_accesses'] = station_draw_trace['accesses'].copy()
        mouse, = mice
        context['reopened_map'] = reopen_map(cpu, mouse, station_bytes)
        context['selected_point_distance'] = measure_selected_point(cpu, mouse)
        return result

    with redirect_stdout(io.StringIO()):
        reached = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=observe_route)
    route = reached['flight_transition']
    events = context['roundtrip_events']
    assert route['docking']['docking_frame'] == 246 and route['hyperjump']['accepted']
    assert context['station_after'] == station_bytes
    assert context['order_after'] == order_bytes
    original_tail = payload(4)[UNKNOWN_TAIL_START - 0x6000:]
    assert station_draw_trace['tail_at_restore'] == original_tail == bytes(0x10000 - UNKNOWN_TAIL_START)
    assert context['draw_page_after'][UNKNOWN_TAIL_START - DRAW_LIST_START:] == original_tail
    draw_accesses = context['roundtrip_draw_accesses']
    assert draw_accesses and all(address < UNKNOWN_TAIL_START for _, _, address, _ in draw_accesses)
    draw_sites = defaultdict(Counter)
    for (mode, pc, address, _), count in draw_accesses.items():
        draw_sites[mode, pc][address] += count
    assert max(max(addresses) for (mode, _), addresses in draw_sites.items() if mode == 'read') == 0xF471
    assert max(max(addresses) for (mode, _), addresses in draw_sites.items() if mode == 'write') == 0xF46F
    for pc in (0x9D02, 0xBE5E):
        assert payload(4)[pc - 0x6000:pc - 0x6000 + 2] == bytes.fromhex('ED B0')
        assert max(draw_sites['read', pc]) == 0xF471 and max(draw_sites['write', pc]) == 0xF46F
    draw_controls = observer_controls(basic, dict.fromkeys(range(DRAW_LIST_START, 0x10000), 0))
    transfers = ((0x7EB0, STATION, BUFFER), (0x4240, BUFFER, FLIGHT),
                 (0x421E, FLIGHT, BUFFER), (0x423E, BUFFER, FLIGHT),
                 (0xDD09, FLIGHT, BUFFER), (0x4229, BUFFER, STATION))
    for pc, source, target in transfers:
        for old, new, value in zip(source, target, station_bytes, strict=True):
            assert events['read', pc, old, value] == 1, (hex(pc), hex(old), events['read', pc, old, value])
            assert events['write', pc, new, value] == 1, (hex(pc), hex(new))
    codes = range(0x9D25, 0x9D31)
    code_offset = codes.start - FLIGHT.start
    assert station_bytes[code_offset:] == bytes.fromhex('00 00 01 01 01 01 01 01 01 01 00 81')
    assert disk_flight[code_offset:] == bytes.fromhex('01 00 00 00 00 00 00 00 00 00 80 81')
    expected_code_reads = Counter({
        (pc, address, station_bytes[address - FLIGHT.start]): 1
        for pc in (0x421E, 0xDD09) for address in codes
    })
    station_overlay = []
    for pc, encoding in ((0x9D25, '3E13'), (0x9D27, 'CD9663'), (0x9D2A, '210058'), (0x9D2D, '1100D8')):
        raw = bytes.fromhex(encoding)
        assert payload(4)[pc - 0x6000:pc - 0x6000 + len(raw)] == raw
        for address, value in enumerate(raw[1:], pc + 1):
            expected_code_reads[pc, address, value] = 3
        station_overlay.append(dict(pc=pc, station_file_offset=pc - 0x6000, encoding=encoding,
                                    reads_per_operand_byte=3))
    observed_code_reads = Counter({(pc, address, value): count for (mode, pc, address, value), count in events.items()
                                   if mode == 'read' and address in codes})
    assert observed_code_reads == expected_code_reads
    order_transfers = [(pc, range(source.start - 11, source.start), range(target.start - 11, target.start))
                       for pc, source, target in transfers]
    for pc, source, target in order_transfers:
        for old, new, value in zip(source, target, order_bytes, strict=True):
            assert events['read', pc, old, value] == 1, (hex(pc), hex(old))
            assert events['write', pc, new, value] == 1, (hex(pc), hex(new))
    # В другом загруженном модуле каждый адрес принадлежит другим данным или коду.
    assert payload(4)[0x3CF1:0x3CF4] == bytes.fromhex('DD 4E 00')
    assert payload(17)[0x504E:0x5052] == bytes.fromhex('3E 00 6F 7E')
    assert payload(17)[0x5055:0x5059] == bytes.fromhex('C6 40 6F 7E')
    assert payload(17)[0x3970] == 0x31
    semantic_addresses = {ORDER_STATION.start, ORDER_FLIGHT.start}
    assert Counter({(pc, address, value): count for (mode, pc, address, value), count in events.items()
                    if mode == 'read' and address in semantic_addresses}) == {
        (0x421E, 0x9CF2, 0x22): 1, (0xDD09, 0x9CF2, 0x22): 1,
        (0x7EB0, 0x9970, 0x22): 1, (0x9CF1, 0x9CF2, 0x4E): 24,
        (0xB051, 0x9970, 0x31): 4, (0xB058, 0x9970, 0x31): 4,
    }
    site_counts, site_addresses = Counter(), defaultdict(set)
    for (mode, pc, address, _), count in events.items():
        site = (mode, pc, watched[address])
        site_counts[site] += count
        site_addresses[site].add(address)
    return dict(passed=True, disk_sha256=sha256(DISK).hexdigest(),
                TRDOS_ROM_sha256=sha256(dos).hexdigest(), complete_roundtrip=True,
                docking_frame=route['docking']['docking_frame'],
                initial_station_bytes=station_bytes.hex(), disk_ACTION_initial_bytes=disk_flight.hex(),
                flight_marker_code_reads=dict(address_range=[codes.start, codes.stop],
                    disk_action_codes=disk_flight[code_offset:].hex(),
                    restored_station_codes=station_bytes[code_offset:].hex(),
                    transfer_read_PCs=[0x421E, 0xDD09], station_overlay_operand_reads=station_overlay),
                returned_station_bytes=context['station_after'].hex(),
                map_reopened_after_docking=context['reopened_map'],
                selected_point_distance_after_docking=context['selected_point_distance'],
                station_distance_numeric_writes_before_reopening=[dict(pc=pc, address=address, value=value, count=count)
                    for (mode, pc, address, value), count in sorted(events.items())
                    if mode == 'write' and address in DISTANCE_STATION],
                station_draw_after_docking=dict(observed_from_LDIR=0x4229, upper_bank=0,
                    unknown_tail_start=UNKNOWN_TAIL_START, unknown_tail_bytes=len(original_tail),
                    unknown_tail_sha256=sha256(original_tail).hexdigest(), unknown_tail_accesses=0,
                    last_draw_list_address=max(address for _, _, address, _ in draw_accesses),
                    access_sites=[dict(access=mode, pc=pc, first_address=min(addresses),
                                       last_address=max(addresses), count=sum(addresses.values()))
                                  for (mode, pc), addresses in sorted(draw_sites.items())],
                    observer_controls=draw_controls, hardware_interrupt_dispatch_observed=False),
                projection=dict(station=list(STATION), flight=list(FLIGHT), buffer=list(BUFFER)),
                transfers=[dict(pc=pc, source=source.start, destination=target.start, bytes=len(source))
                           for pc, source, target in transfers],
                stored_map_order=dict(initial_bytes=order_bytes.hex(), disk_ACTION_initial_bytes=disk_order.hex(),
                                      returned_bytes=context['order_after'].hex(),
                                      layout_accesses=[dict(access=mode, pc=pc, address=address, value=value, count=count)
                                                       for (mode, pc, address, value), count in sorted(events.items())
                                                       if address in (ORDER_STATION.start, ORDER_FLIGHT.start, ORDER_BUFFER.start)],
                                      transfers=[dict(pc=pc, source=source.start, destination=target.start, bytes=len(source))
                                                 for pc, source, target in order_transfers]),
                observer_controls=controls,
                access_sites=[dict(access=mode, pc=pc, group=group, count=count,
                                   addresses=sorted(site_addresses[mode, pc, group]))
                              for (mode, pc, group), count in sorted(site_counts.items())],
                native_execution=False, assembly_executed=False, named_entity_link_proved=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/AuxiliaryMarkerDockingRoundTripVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверено сохранение ключей и кодов после гиперперехода и стыковки')
