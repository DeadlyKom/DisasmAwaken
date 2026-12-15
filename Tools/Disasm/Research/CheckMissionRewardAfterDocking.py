"""Получение награды после стыковки с подготовленным грузом миссии.

Документация: ../../../Docs/MissionCompletion.md#награда-после-стыковки-с-st16k
"""
from collections import Counter
from contextlib import redirect_stdout
from copy import deepcopy
from hashlib import sha256
import io
import json
from unittest.mock import patch

import CheckActionStationTemplateFlight as flight
from CheckAuxiliaryMarkerDockingRoundTrip import install
from CheckAwakenBasicRun import BasicReadPorts
from CheckBootBankFileReads import check_intro_transition, watch_addresses
from CheckStationFlightCycle import DISK, ROOT, payload, put
from CheckStationTradeSavedTailMouse import owner_at, word
from skoolkit.simutils import PC, SP


MISSION_BODY = bytes.fromhex('99 01 22 02 33 03 44 04')
OFFER = range(0x98B0, 0x98C0)
BODY = range(0x98B4, 0x98BC)
FLIGHT_BODY = range(0x9C36, 0x9C3E)
BUFFER_BODY = range(0x4079, 0x4081)
WATCHED = dict.fromkeys((*OFFER, 0x984E, 0x984F, 0x9850, 0x9852, 0x99A3, 0x99A4), 2)


def open_contracts(cpu, ports):
    memory = cpu.memory

    class Mouse(BasicReadPorts):
        x, y, buttons, release_after = 16, 176, 255, None

        def read_port(self, registers, port, offset=0):
            if registers[PC] >= 0x4000:
                if port == 0xFADF:
                    if self.release_after == 0:
                        self.buttons = 255
                    elif self.release_after is not None:
                        self.release_after -= 1
                    return self.buttons
                if port == 0xFBDF:
                    return self.x
                if port == 0xFFDF:
                    return self.y
            return super().read_port(registers, port, offset)

    def owner_ports(key):
        cells = [(x, y) for y in range(3, 24) for x in range(32)
                 if memory[0x8600 + 32 * y + x] and owner_at(memory, 8 * x + 4, 8 * y + 4) == key]
        assert cells, ('Нет видимых ячеек', key)
        x, y = cells[len(cells) // 2]
        return 4 * x + 2, (-4 * y - 2) & 255

    assert bytes(memory[OFFER.start:OFFER.start + 4]) == bytes(memory[0x983F:0x9843])
    assert bytes(memory[BODY.start:BODY.stop]) == MISSION_BODY
    assert memory[0x99A3] == 1 and memory[0x99A4] == 0 and memory[0x9852] == 15
    credit_before, reward = word(memory, 0x984E), word(memory, 0x98BC)
    assert credit_before + reward <= 65535
    mouse = Mouse(memory)
    for key, value in vars(ports).items():
        if key != 'memory':
            setattr(mouse, key, deepcopy(value))
    cpu.set_tracer(mouse)
    trace = Counter()

    def frame(position, buttons, release_after=None):
        mouse.x, mouse.y = position
        mouse.buttons, mouse.release_after = buttons, release_after
        with watch_addresses(cpu, WATCHED, WATCHED) as accesses:
            cpu.run(0x9A81, 0x9A81, interrupts=True)
        assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 0x10)
        trace.update(accesses)

    frame((16, 176), 255)
    frame(owner_ports(4), 253)
    welcome = owner_ports(45)
    frame(welcome, 253)
    frame(welcome, 252, 8)
    for _ in range(4):
        frame(welcome, 255)
    assert mouse.attempts == ports.attempts
    assert word(memory, 0x984E) == credit_before + reward
    assert memory[0x99A3] == 0 and memory[0x99A4] == 1 and memory[0x9852] == 0
    assert bytes(memory[BODY.start:BODY.stop]) == MISSION_BODY
    assert not any(address in BODY for _, address, _ in trace)
    assert sum(count for (kind, address, _), count in trace.items() if kind == 'write' and address == 0x984E) == 1
    return dict(prepared_body=MISSION_BODY.hex(), credit_before=credit_before, paid_reward=reward,
                credit_after=word(memory, 0x984E), active=memory[0x99A3], completed=memory[0x99A4],
                tonnage_after=memory[0x9850], sector_reads_while_opening=0,
                body_accesses=0, events=[dict(operation=kind, address=address, PC=pc, count=count)
                       for (kind, address, pc), count in sorted(trace.items())])


def inspect():
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    symbols = json.loads((ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes())
    dock = flight.dock_from_navigation
    pre_docking_events = Counter()
    body_events = Counter()

    def seed(cpu, *args, **kwargs):
        memory = cpu.memory
        assert bytes(memory[0x9BC1:0x9BC6]).hex() == flight.DESTINATION
        assert bytes(memory[FLIGHT_BODY.start:FLIGHT_BODY.stop]) == MISSION_BODY
        pre_docking_events.update(body_events)
        body_events.clear()
        put(memory, 0x9C32, bytes(memory[0x9BC1:0x9BC5]))
        put(memory, 0x9D25, (1, 0))
        memory[0x9BD4] = 15
        assert memory[0x9C40] == 15
        assert BODY.start - 0x983B == FLIGHT_BODY.start - 0x9BBD == BUFFER_BODY.start - 0x4000
        return dock(cpu, *args, **kwargs)

    def follow(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context):
        assert bytes(cpu.memory[BODY.start:BODY.stop]) == bytes(len(BODY))
        put(cpu.memory, BODY.start, MISSION_BODY)
        install(cpu, body_events, set(BODY) | set(FLIGHT_BODY) | set(BUFFER_BODY))
        with patch.object(flight, 'dock_from_navigation', seed), \
                patch.object(flight, 'open_news_after_docking', open_contracts):
            return flight.check_route(cpu, ports, basic_rom, dos_rom, set_rom,
                                      mark_context=mark_context, symbols=symbols, dock=True)

    with redirect_stdout(io.StringIO()):
        route = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=follow)['flight_transition']
    result = route['docking']
    assert route['hyperjump']['accepted'] and result['docking_frame'] == 246
    outbound = ((0x7EB0, BODY, BUFFER_BODY), (0x4240, BUFFER_BODY, FLIGHT_BODY),
                (0x421E, FLIGHT_BODY, BUFFER_BODY), (0x423E, BUFFER_BODY, FLIGHT_BODY))
    inbound = ((0xDD09, FLIGHT_BODY, BUFFER_BODY), (0x4229, BUFFER_BODY, BODY))

    def check_transfers(transfers, events):
        for pc, source, destination in transfers:
            expected = Counter((mode, pc, address, value)
                               for mode, region in (('read', source), ('write', destination))
                               for address, value in zip(region, MISSION_BODY, strict=True))
            observed = Counter({key: count for key, count in events.items()
                                if key[1] == pc and (key[0] == 'read' and key[2] in source
                                                    or key[0] == 'write' and key[2] in destination)})
            assert observed == expected, (hex(pc), observed, expected)
        return [dict(PC=pc, source=source.start, destination=destination.start, bytes=len(source))
                for pc, source, destination in transfers]

    outbound_transfers = check_transfers(outbound, pre_docking_events)
    inbound_transfers = check_transfers(inbound, body_events)
    flight_other_reads = Counter()
    for (mode, pc, address, _), count in body_events.items():
        if mode == 'read' and address in FLIGHT_BODY and pc != 0xDD09:
            flight_other_reads[pc, address] += count
    station_pops = ((0x9C02, 0xF1, "A'", (0x9C36,)), (0x9C04, 0xC1, 'BC', (0x9C37, 0x9C38)),
                    (0x9C05, 0xD1, 'DE', (0x9C39, 0x9C3A)), (0x9C06, 0xE1, 'HL', (0x9C3B, 0x9C3C)),
                    (0x9C07, 0xF1, 'F', (0x9C3D,)))
    station = payload(4)
    assert all(station[pc - 0x6000] == opcode for pc, opcode, _, _ in station_pops)
    assert flight_other_reads == {(pc, address): 69 for pc, _, _, addresses in station_pops for address in addresses}
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                docking_frame=result['docking_frame'], arrived_system=flight.DESTINATION,
                offer_body_prepared_before_departure=True, target_active_cargo_prepared_after_navigation=True,
                offer_body_at_navigation_end=MISSION_BODY.hex(),
                outbound_offer_body_transfers=outbound_transfers,
                source_docking_transfers_executed=True, offer_body_transfers=inbound_transfers,
                other_reads_at_flight_body_addresses=[dict(PC=pc, address=address, count=count)
                                                      for (pc, address), count in sorted(flight_other_reads.items())],
                station_irq_stack_aliases=[dict(PC=pc, restored=register, addresses=addresses)
                                           for pc, _, register, addresses in station_pops],
                original_station_callback_input=True, original_ROM_executed=True,
                mission=result['station_news_panel_after_docking'], assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/MissionRewardAfterDockingVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверено начисление награды после штатной стыковки и открытия контрактов')
