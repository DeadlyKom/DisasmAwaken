"""Получение награды после стыковки с подготовленным грузом миссии.

Документация: ../../../Docs/MissionCompletion.md#награда-после-стыковки-с-st16k
Условное изменение награды: ../../../Docs/MissionOffer.md#изменение-награды-и-выбор-кнопки-после-полёта
"""
from collections import Counter
from contextlib import redirect_stdout
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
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


def open_contracts(cpu, ports, *, body=MISSION_BODY, missed=False, watch_keys=False, hold_left=False):
    memory = cpu.memory

    class Mouse(BasicReadPorts):
        x, y, buttons, release_after = 16, 176, 255, None

        def read_port(self, registers, port, offset=0):
            if registers[PC] >= 0x4000:
                if hold_left and port == 0xDFFE:
                    return 0xFD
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
    assert bytes(memory[BODY.start:BODY.stop]) == body
    assert memory[0x99A3] == 1 and memory[0x99A4] == 0 and memory[0x9852] == 15
    credit_before, reward = word(memory, 0x984E), word(memory, 0x98BC)
    assert credit_before + reward <= 65535
    mouse = Mouse(memory)
    for key, value in vars(ports).items():
        if key != 'memory':
            setattr(mouse, key, deepcopy(value))
    cpu.set_tracer(mouse)
    trace = Counter()
    watched = WATCHED.copy()
    if watch_keys:
        watched.update({0x99BD:2, 0x6664:5, 0x666F:5, 0x7D80:5, 0x7D87:5, 0xAA85:2})

    def frame(position, buttons, release_after=None):
        mouse.x, mouse.y = position
        mouse.buttons, mouse.release_after = buttons, release_after
        with watch_addresses(cpu, watched, watched) as accesses:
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
    if watch_keys:
        reads = trace['read', 0x99BD, 0x6666]
        assert reads > 0 and trace['read', 0x666F, 0x666F] == (reads if missed or hold_left else 0)
        assert trace['read', 0x6664, 0x6664] == (reads if hold_left else 0)
    if missed:
        assert word(memory, 0x984E) == credit_before and memory[0x99BD] == 0
        assert bytes(memory[0x99A3:0x99A5]) == bytes((1,0)) and memory[0x9852] == 15
        assert not any(address in OFFER or address == 0xAA85 for _,address,_ in trace)
        assert not any(kind == 'write' and address == 0x984E for kind,address,_ in trace)
        return dict(paid_reward=0, credit_after=credit_before, events=[
            dict(operation=kind, address=address, PC=pc, count=count)
            for (kind,address,pc),count in sorted(trace.items())])
    assert word(memory, 0x984E) == credit_before + reward
    assert memory[0x99A3] == 0 and memory[0x99A4] == 1 and memory[0x9852] == 0
    assert bytes(memory[BODY.start:BODY.stop]) == body
    assert not any(address in BODY for _, address, _ in trace)
    assert sum(count for (kind, address, _), count in trace.items() if kind == 'write' and address == 0x984E) == 1
    return dict(prepared_body=body.hex(), credit_before=credit_before, paid_reward=reward,
                credit_after=word(memory, 0x984E), active=memory[0x99A3], completed=memory[0x99A4],
                tonnage_after=memory[0x9850], sector_reads_while_opening=0,
                body_accesses=0, events=[dict(operation=kind, address=address, PC=pc, count=count)
                       for (kind, address, pc), count in sorted(trace.items())])


def wide_return(count, y, z, offset=None, reset_right=False, hold_left=False):
    """Различающий опыт с одним вычитанием между двумя полными переносами состояния."""
    from CheckAwakenBasicRun import BasicLoadMemory
    from CheckStationFlightCycle import PortTrace, Simulator, trace, run_to, substitute_file_read

    clicks = []

    class ClickMemory(BasicLoadMemory):
        def __getitem__(self, a):
            value = super().__getitem__(a)
            if a == 0x9DC8 and self.registers is not None and self.registers[PC] == a:
                x,y = self.banks[5][0x2307:0x2309]
                owner = self.registers[0]
                offset = (owner-1)*2
                key = word(self,0x8500+offset) if owner else None
                clicks.append([self.banks[2][0x1AD0],x,y,owner,key])
            return value

    m = ClickMemory()
    put(m, 0x6000, payload(4))
    cpu = Simulator(m, dict(PC=0x6300, SP=0x5FFF, IY=0x5C3A))
    r = cpu.registers
    trace(['--region','station','--frames','8'], boot_simulator=cpu, save_reports=False)
    assert r[PC] == 0x9A81 and y in (-1,1) and z in (-1,1)
    cpu.set_tracer(PortTrace(cpu))
    # Слова текущей системы подобраны до вылета. После движения обе проверки адресата должны пройти.
    assert bytes(m[0x98B0:0x98C0]) == bytes.fromhex('394B0600 0000000000000000 E8030F01')
    put(m, 0x983F, (0x39,0x4B-y,7,0))
    put(m, 0x99A3, (1,0))
    m[0x9852] = 15
    if offset is not None:
        assert 0 <= offset < 8
        m[0x98B4+offset] = 1
    body = bytes(m[0x98B4:0x98BC])
    codes = bytes(m[0x99A3:0x99AF])
    assert codes == bytes.fromhex('0100 01010101 01010101 00 81')
    # Копирование через экран при вылете. Переход через TR-DOS заменяет только файловый запрос.
    outgoing = bytes(m[0x98B0:0x98C0])
    r[PC] = 0x7E5A
    run_to(cpu, 0x3D13)
    assert bytes(m[0x4075:0x4085]) == outgoing
    assert bytes(m[0x4168:0x4174]) == codes
    substitute_file_read(cpu, 17, b'ACTION  C', 0x4236)
    run_to(cpu, 0x6000)
    trace(['--frames','2'], boot_simulator=cpu, save_reports=False)
    assert (r[PC],m.o7ffd) == (0xA85E,0x10) and bytes(m[0x9C32:0x9C42]) == outgoing
    cpu.set_tracer(PortTrace(cpu))
    # Подготовленный самостоятельный вызов. Нулевое смещение даёт +1, минус единица даёт -1.
    assert bytes(m[0x9D25:0x9D31]) == codes
    m[0x688B] = count
    for addr,step in zip((0xE5B3,0xE5D2,0xE5ED),(1,y,z)):
        put(m, addr, bytes([0 if step == 1 else 255])*2)
    start = 0x9B27
    expected = bytearray(m[start:start+12*count])
    for i in range(0,len(expected),4):
        value = int.from_bytes(expected[i:i+4], 'little')
        step = (1,y,z)[(i//4)%3]
        expected[i:i+4] = ((value-step)&0xFFFFFFFF).to_bytes(4,'little')
    put(m, 0xBFFE, (255,63))
    r[PC],r[SP] = 0x688A,0xBFFE
    watched = {a:2 for a in (*range(0x9C36,0x9C40),*range(0x9D25,0x9D31),0x9D3F)}
    with watch_addresses(cpu, watched, watched) as events:
        run_to(cpu, 0x3FFF)
    assert bytes(m[start:start+len(expected)]) == expected
    writers = [(a,pc) for op,a,pc in events if op == 'write' and not 0x9D25 <= a < 0x9D31]
    code_writers = [(a,pc) for op,a,pc in events if op == 'write' and 0x9D25 <= a < 0x9D31]
    # Порядок заёмов Y42, Z42, X43 и Y43 сверяется по всем двенадцати байтам, включая настройку мыши.
    sites = [0x6918,0x691B,0x6932,0x6935,0x6940,0x6943,0x68E2,0x68E5,0x68F0,0x68F3,0x690A,0x690D]
    n = 12 if count >= 44 else 6 if count == 43 else 0
    assert code_writers == list(zip(range(0x9D25,0x9D25+n),sites))
    returned = bytes(m[0x9D25:0x9D31])
    wanted = [(0x9C36,0x691B),(0x9C37,0x6932),(0x9C38,0x6935),(0x9C39,0x6940),(0x9C3A,0x6943)]
    if count >= 24:
        wanted += [(0x9C3B,0x68E2),(0x9C3C,0x68E5),(0x9C3D,0x68F0),(0x9C3E,0x68F3),(0x9C3F,0x690A)]
    if count >= 45:
        wanted += [(0x9D3F,0x6932)]
    assert writers == wanted, writers
    incoming = bytes(m[0x9C32:0x9C42])
    # Перенос не распространяется между старшим байтом X и младшим Y.
    reward = 1000 if count == 23 else 1000 - 256*y - int(not any(body[5:]))
    assert word(m, 0x9C3E) == reward and word(m, 0x9BD0) == 1999
    assert bytes(m[0x9BC1:0x9BC5]) == incoming[:4] == bytes((0x39,0x4B-y,6,0))
    # Подготовленный вход в стыковку. После #4229 продолжают настоящий загрузчик и меню.
    r[PC],r[SP] = 0x6CE4,0xBFFC
    run_to(cpu, 0x3D13)
    assert bytes(m[0x4075:0x4085]) == incoming
    assert bytes(m[0x4168:0x4174]) == returned
    substitute_file_read(cpu, 4, b'STATIONFC', 0x421F)
    run_to(cpu, 0x6300)
    assert bytes(m[0x98B0:0x98C0]) == incoming
    assert bytes(m[0x99A3:0x99AF]) == returned
    mask = m[0x99BD]
    assert mask == (1 if count < 45 else 1-z)
    if reset_right:
        assert mask == 0
        m[0x99BD] = 1
    from TraceFlight import Ports

    class ReturnPorts(Ports):
        def read_port(self, registers, port):
            if hold_left and port == 0xDFFE:
                return 0xFD
            return super().read_port(registers,port)

    trace(['--region','station','--frames','2'], boot_simulator=cpu, save_reports=False,
          ports_factory=ReturnPorts)
    assert r[PC] == 0x9A81 and bytes(m[0x98B0:0x98C0]) == incoming
    assert bytes(m[0x99A3:0x99AF]) == returned
    return cpu, clicks, outgoing, incoming, reward, mask, writers, code_writers


def wide_payout(count, y, z, offset=None, reset_right=False, hold_left=False):
    cpu, clicks, outgoing, incoming, reward, mask, writers, _ = wide_return(count,y,z,offset,reset_right,hold_left)
    m = cpu.memory
    missed = not m[0x99BD] and not hold_left
    panel = open_contracts(cpu, BasicReadPorts(m), body=incoming[4:12], missed=missed, watch_keys=True, hold_left=hold_left)
    assert panel['paid_reward'] == (0 if missed else reward)
    paid = panel['paid_reward']
    hits = {(e['operation'],e['address'],e['PC']):e['count'] for e in panel['events']}
    assert hits.get(('write',0x984E,0xAB13),0) == hits.get(('write',0x9852,0xAB1D),0) == int(not missed)
    assert panel['credit_after'] == 1999+paid
    return dict(count=count, steps=[1,y,z], single_one_at=None if offset is None else 0x98B4+offset,
                offer_before=outgoing.hex(), offer_returned=incoming.hex(), reward=reward,
                mask_on_return=mask, reset_right=reset_right, hold_left=hold_left, paid=paid, balance=panel['credit_after'],
                clicks=clicks, left_sets=hits.get(('read',0x6664,0x6664),0), right_reads=hits['read',0x99BD,0x6666], right_sets=hits.get(('read',0x666F,0x666F),0),
                control_entries=hits.get(('read',0x7D80,0x7D80),0), opens=hits.get(('read',0x7D87,0x7D87),0),
                payout_stores=hits.get(('write',0x984E,0xAB13),0), movement_stores=writers)


def inspect_wide_motion():
    """Одинаковые движения мыши с исходной и изменённой привязкой Right."""
    cases = [wide_payout(23,1,1), wide_payout(24,1,1)]
    cases.extend(wide_payout(24,1,1,i) for i in range(8))
    assert [row['balance'] for row in cases] == [2999] + [2742]*6 + [2743]*3
    for count in (44,45,128):
        cases.append(wide_payout(count,-1,1))
    cases.append(wide_payout(45,-1,1,reset_right=True))
    cases.extend(wide_payout(128,-1,-1,i) for i in (None,5,6,7))
    assert [row['balance'] for row in cases[10:]] == [3254,1999,1999,3254,3254,3255,3255,3255]
    # Контроль #99BD изменён до первого опроса клавиатуры, все байты миссии после посадки совпали.
    shifted, restored = cases[11],cases[13]
    assert shifted['offer_returned'] == restored['offer_returned']
    assert shifted['clicks'][0] == [2,84,180,3,7] and restored['clicks'][0] == [2,44,180,6,4]
    held = wide_payout(45,-1,1,hold_left=True)
    assert held['clicks'] == restored['clicks'] and held['balance'] == 3254
    assert held['offer_returned'] == shifted['offer_returned'] and held['mask_on_return'] == 0
    assert held['left_sets'] == held['right_sets'] == held['right_reads'] > 0
    cases.append(held)
    for row in cases:
        assert row['payout_stores'] == row['control_entries'] == row['opens'] == int(row['paid'] != 0)
        assert row['clicks'][0][4] == (4 if row['paid'] else 7)
    return dict(passed=True, source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                original_disk_sha256=sha256(DISK).hexdigest(), cases=cases,
                click_columns=['buttons','x','y','owner','item'], prepared_context_and_speeds=True,
                count_prepared=True, movement_and_docking_entries_prepared=True,
                file_reads_substituted=True, pointer_frames_with_interrupts=True,
                ordinary_game_reachability=False, author_intent_proved=False,
                assembly_executed=False, native_execution=False)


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
    wide = inspect_wide_motion()
    (report.parent / 'MissionWidePayoutVerification.json').write_text(
        json.dumps(wide, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('Проверено начисление награды после стыковки и 19 условных сценариев движения')
