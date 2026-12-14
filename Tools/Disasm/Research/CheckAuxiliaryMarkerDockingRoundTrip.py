"""Физические ключи и коды дополнительных маркеров при вылете и стыковке.

Документация: ../../../Docs/AuxiliaryMapPoints.md#ключи-и-коды-при-вылете-и-возврате
"""
from collections import Counter, defaultdict
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json

from CheckActionStationTemplateFlight import check_route
from CheckAwakenBasicRun import BasicLoadMemory
from CheckBootBankFileReads import check_intro_transition
from CheckStationMapStackOrigin import observer_controls
from CheckStationFlightCycle import DISK, ROOT, payload
from CheckMusic import Simulator
from skoolkit.simutils import A, H, L, PC


STATION = range(0x997B, 0x99AF)
FLIGHT = range(0x9CFD, 0x9D31)
BUFFER = range(0x4140, 0x4174)
ORDER_STATION = range(0x9970, STATION.start)
ORDER_FLIGHT = range(0x9CF2, FLIGHT.start)
ORDER_BUFFER = range(0x4135, BUFFER.start)
DRAW_LIST_START, UNKNOWN_TAIL_START = 0xF3DE, 0xF4F4
WATCHED = {**dict.fromkeys(STATION, 'station'), **dict.fromkeys(FLIGHT, 'flight'),
           **dict.fromkeys(BUFFER, 'buffer'), **dict.fromkeys(ORDER_STATION, 'order_station'),
           **dict.fromkeys(ORDER_FLIGHT, 'order_flight'), **dict.fromkeys(ORDER_BUFFER, 'order_buffer')}


def install(cpu, events, watched=WATCHED, *, station_draw_trace=None, banks_seen=None):
    memory = cpu.memory
    active = False
    station_loaded = False

    def observe(mode, address, value):
        if address in watched:
            pc = cpu.registers[PC]
            events[mode, pc, address, value] += 1
            if banks_seen is not None:
                banks_seen[mode, pc, address].add(memory.o7ffd & 7)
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

    def observe_route(cpu, *args, **kwargs):
        memory = cpu.memory
        context['station_before'] = bytes(memory[STATION.start:STATION.stop])
        assert context['station_before'] == station_bytes
        assert bytes(memory[ORDER_STATION.start:ORDER_STATION.stop]) == order_bytes
        install(cpu, events, station_draw_trace=station_draw_trace)
        result = check_route(cpu, *args, **kwargs, symbols=symbols, dock=True)
        context['station_after'] = bytes(memory[STATION.start:STATION.stop])
        context['order_after'] = bytes(memory[ORDER_STATION.start:ORDER_STATION.stop])
        context['draw_page_after'] = bytes(memory.banks[0][DRAW_LIST_START - 0xC000:])
        return result

    with redirect_stdout(io.StringIO()):
        reached = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=observe_route)
    route = reached['flight_transition']
    assert route['docking']['docking_frame'] == 246 and route['hyperjump']['accepted']
    assert context['station_after'] == station_bytes
    assert context['order_after'] == order_bytes
    original_tail = payload(4)[UNKNOWN_TAIL_START - 0x6000:]
    assert station_draw_trace['tail_at_restore'] == original_tail == bytes(0x10000 - UNKNOWN_TAIL_START)
    assert context['draw_page_after'][UNKNOWN_TAIL_START - DRAW_LIST_START:] == original_tail
    draw_accesses = station_draw_trace['accesses']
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
        site = (mode, pc, WATCHED[address])
        site_counts[site] += count
        site_addresses[site].add(address)
    return dict(passed=True, disk_sha256=sha256(DISK).hexdigest(),
                TRDOS_ROM_sha256=sha256(dos).hexdigest(), complete_roundtrip=True,
                docking_frame=route['docking']['docking_frame'],
                initial_station_bytes=station_bytes.hex(), disk_ACTION_initial_bytes=disk_flight.hex(),
                returned_station_bytes=context['station_after'].hex(),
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
