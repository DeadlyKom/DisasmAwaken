"""Callbacks открытия панелей после исходной ROM-загрузки и ввода мыши.

Документация: ../../../Docs/MapPanelOpening.md#callback-карты-после-rom-загрузки-и-ввода-мыши
Документация: ../../../Docs/HelpNewsOpening.md#callback-справки-внутри-repaint-после-rom-загрузки
Документация: ../../../Docs/AuxiliaryMapPoints.md#выбор-раздела-карты-мышью-после-rom-загрузки
Документация: ../../../Docs/HelpNewsOpening.md#callback-новостей-внутри-repaint-после-rom-загрузки
Документация: ../../../Docs/MarketPanelHelpers.md#callback-контрактов-внутри-repaint-после-rom-загрузки
Документация: ../../../Docs/MissionOffer.md#новая-миссия-через-исходный-интерфейс
Документация: ../../../Docs/ControlPanelGroups.md#callbacks-торговли-оснащения-и-корабля-внутри-repaint
"""
from copy import deepcopy
from collections import Counter
from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path

from CheckAwakenBasicRun import BasicReadPorts
from CheckBootBankFileReads import check_intro_transition, watch_addresses
from CheckStationFlightCycle import DISK, ENTRIES
from skoolkit.simutils import PC, SP, H, L, D, E, F


ROOT = Path(__file__).resolve().parents[3]


def follow_contract_button(cpu, mouse, owner_key, *, release_key=45):
    memory = cpu.memory

    def owner_ports(key):
        cells = [(x, y) for y in range(24) for x in range(32) if owner_key(memory, x, y) == key]
        assert cells, ('no visible cell', key)
        column, row = cells[len(cells) // 2]
        return (4 * column + 2, (-4 * row - 2) & 255)

    contract = owner_ports(18)
    release = owner_ports(release_key)
    addresses = (1, *range(0x98B0, 0x98C0), *range(0x997B, 0x99AE), *range(0xE0E4, 0xE262))
    events, frames = [], []
    for (x, y), buttons, release_after in ((contract, 255, None), (contract, 253, None),
            (release, 253, None), (release, 252, 8), (release, 255, None), (release, 255, None)):
        mouse.x, mouse.y, mouse.buttons = x, y, buttons
        mouse.release_after_samples, mouse.button_samples = release_after, []
        with watch_addresses(cpu, addresses, 0) as accesses:
            cpu.run(0x9A81, 0x9A81, interrupts=True)
        assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 0x10)
        events.extend(accesses)
        frames.append(dict(ports=[x, y, buttons], button_samples=mouse.button_samples))
    reads = [item for item in events if item[0] == 'read']
    contract_reads = [(pc, address) for _, address, pc in reads if 0x7CC6 <= pc < 0x7CF8]
    assert contract_reads == [(0x7CCF, 1), (0x7CDE, 1), (0x7CEE, 0x98B0),
                              (0x7CF0, 0x98B1), (0x7CF2, 0x98B2), (0x7CF4, 0x98B3)]
    subscriber_events = [event for event in events if event[1] >= 0xE0E4]
    assert not subscriber_events
    auxiliary_codes = Counter((pc, address) for _, address, pc in reads if 0x99A5 <= address < 0x99AD)
    assert set(auxiliary_codes) == {(0xC100, address) for address in range(0x99A5, 0x99AD)}
    return dict(frames=frames, contract_button_ports=list(contract), contract_reads=contract_reads,
                subscriber_accesses=0, auxiliary_slot_reads=[dict(pc=pc, address=address, count=count)
                    for (pc, address), count in sorted(auxiliary_codes.items())])


def follow_new_mission_button(cpu, mouse, owner_key, basic_rom):
    """Два нажатия «Новая миссия» после штатного открытия группы."""
    from CheckCoordinateDistance import reference as distance
    from CheckRandomState import reference as random_step
    from CheckStationMapStackOrigin import observer_controls

    memory = cpu.memory
    fields = range(0x98B0,0x98C0)
    distance_fields = range(0x9907, 0x990A)
    observed = dict.fromkeys((*fields, *distance_fields), 2)
    controls = observer_controls(basic_rom, observed)
    expected_stores = {0x98B0:0xAC17, 0x98B1:0xAC17, 0x98B2:0xAC25, 0x98B3:0xAC25,
                       0x98BC:0xAC67, 0x98BD:0xAC67, 0x98BE:0xAC39, 0x98BF:0xAC29}

    def at_key(key):
        cells = [(x,y) for y in range(24) for x in range(32) if owner_key(memory,x,y)==key]
        assert cells, ('Нет видимой ячейки элемента',key)
        x,y = cells[len(cells)//2]
        return (4*x+2,(-4*y-2)&255)

    def snapshot():
        return bytes(memory.banks[2][0x18B0:0x18C0])

    def distance_state():
        return list(memory.banks[2][0x1907:0x190A])

    initial = snapshot()
    assert initial == bytes.fromhex('394b06000000000000000000e8030f01')
    map_entry = ENTRIES[7]
    map_code = DISK[map_entry['offset']:map_entry['offset']+map_entry['length']]
    attempts = []
    for _ in range(2):
        before = snapshot()
        distance_before = distance_state()
        mission_ports, welcome_ports = at_key(33), at_key(45)
        events, frames = [], []
        inputs = ((mission_ports,255,None), (mission_ports,253,None),
                  (welcome_ports,253,None), (welcome_ports,252,8),
                  (welcome_ports,255,None), (welcome_ports,255,None))
        for stage,((x,y),buttons,release_after) in enumerate(inputs,1):
            mouse.x,mouse.y,mouse.buttons = x,y,buttons
            mouse.release_after_samples,mouse.button_samples = release_after,[]
            if stage==4:
                first = int.from_bytes(memory.banks[2][0x183F:0x1841],'little')
                second = int.from_bytes(memory.banks[2][0x1841:0x1843],'little')
                seed = memory.banks[2][0x28AF]
            with watch_addresses(cpu, observed, observed) as accesses:
                cpu.run(0x9A81,0x9A81,interrupts=True)
            assert (cpu.registers[PC],cpu.registers[SP],memory.o7ffd)==(0x9A81,0x5FFF,0x10)
            if stage==2:
                assert memory[0x9E78]==255 and list(memory[0x9E7E:0x9E80])==[33,0]
                assert list(memory[0x9E8B:0x9E8D])==[0x3D,0xAA]
            assert snapshot()[4:12]==initial[4:12]
            frames.append(dict(stage=stage,ports=[x,y,buttons],button_samples=mouse.button_samples))
            events.extend((stage,operation,address,pc) for operation,address,pc in accesses)
        assert not any(0x98B4<=address<=0x98BB for _,_,address,_ in events)
        writes = Counter((stage,address,pc) for stage,op,address,pc in events if op=='write' and address in fields)
        assert {(stage,address,pc) for stage,address,pc in writes} == {
            (4,address,pc) for address,pc in expected_stores.items()}, writes
        after = snapshot()
        rng_word, _, _, rom_address = random_step(seed | ((second&255)<<8), second>>8)
        assert all(writes[4,address,expected_stores[address]]==1 for address in expected_stores)
        assert after[:4] == first.to_bytes(2,'little')+rng_word.to_bytes(2,'little')
        tonnage = basic_rom[rom_address]>>3
        assert 1<=tonnage<=31 and after[14]==tonnage and after[15]==0 and after[:4]!=before[:4]
        base_x, base_y = (first&255)<<8, first & 0xFF00
        measured, *_ = distance(map_code, base_x | (rng_word&255), base_y | (rng_word>>8),
                                base_x | (second&255), base_y | (second>>8), 1)
        assert int.from_bytes(after[12:14],'little')==(measured*20*tonnage)&65535
        distance_events = [event for event in events if event[2] in distance_fields]
        assert distance_events == [(4, 'write', 0x9908, 0xE830)]
        distance_after = distance_state()
        assert distance_after == [distance_before[0], measured, distance_before[2]]
        attempts.append(dict(frames=frames,before=before.hex(),after=after.hex(),
            current_key=[first,second], seed_before=seed, predicted_rng_word=rng_word,
            predicted_ROM_address=rom_address, predicted_required_tonnage=tonnage,
            predicted_distance=measured, generated_offer_matches_formula=True,
            distance_context=dict(addresses=list(distance_fields), before=distance_before,
                                  after=distance_after, events=distance_events),
            events=[dict(stage=stage,operation=op,address=address,PC=pc,count=count)
                    for (stage,op,address,pc),count in sorted(Counter(events).items()) if address in fields]))
    return dict(attempts=attempts,physical_bank=2,unknown_words_untouched=True,
                observer_controls=controls)


def follow_help_map_section(cpu, mouse, owner_key):
    """Выбирает второй заголовок, затем прослеживает печать оригинальной фразы."""
    memory = cpu.memory
    phrase = 'маркеры систем пребывания абонентов записной книжки инфосферсвязи'.encode('cp866')
    start = 0xEA1C
    assert bytes(memory.banks[7][start - 0xC000:start - 0xC000 + len(phrase)]) == phrase
    assert memory[0x6A15] == 0 and memory[0x6A4D] >= 2
    left, top = memory[0xF0FD + 16 * 22:0xF0FF + 16 * 22]
    x, y = 8 * left + 12, 8 * top + memory[0x6A4C] + 10
    y &= ~1
    assert owner_key(memory, x // 8, y // 8) == 22, (x, y, left, top)
    dispatch = tuple(cpu.opcodes)
    glyphs = bytearray()
    frames = []
    steps = 0
    before_attempts = tuple(mouse.attempts)

    def trace(operation):
        def execute():
            nonlocal steps
            steps += 1
            assert steps < 1000000, hex(cpu.registers[PC])
            if cpu.registers[PC] == 0xAE8D and memory.o7ffd & 7 == 7:
                glyphs.append(cpu.registers[0])
            return operation()
        return execute

    cpu.opcodes[:] = [trace(operation) for operation in dispatch]
    try:
        for buttons in (255, 253, 255, 255, 255, 253, 255, 255, 255):
            mouse.x, mouse.y, mouse.buttons = x // 2, (-y // 2) & 255, buttons
            mouse.release_after_samples = None
            mouse.button_samples = []
            steps = 0
            with watch_addresses(cpu, (0xDB01, *range(start, start + len(phrase))), 7) as events:
                cpu.run(0x9A81, 0x9A81, interrupts=True)
            assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 0x10)
            frames.append(dict(buttons=buttons, hovered_row=memory[0x6A52],
                               selector=memory.banks[7][0x1B01],
                               selector_writes=[pc for op, address, pc in events
                                                if op == 'write' and address == 0xDB01],
                               caption_reads=len({address for op, address, _ in events
                                                  if op == 'read' and address >= start})))
    finally:
        cpu.opcodes[:] = dispatch
    assert tuple(mouse.attempts) == before_attempts
    assert frames[4]['hovered_row'] == 1
    assert [(index, frame['selector_writes']) for index, frame in enumerate(frames, 1)
            if frame['selector_writes']] == [(6, [0xDB57])]
    assert [frame['selector'] for frame in frames] == [0] * 5 + [1] * 4
    assert frames[5]['caption_reads'] == len(phrase)
    assert phrase.replace(b' ', b'') in glyphs.replace(b' ', b'')
    return dict(pixel=[x, y], frames=frames, caption_address=start, caption_length=len(phrase),
                phrase_rendered=True, additional_disk_reads=False)


def follow_mission_distance_into_flight(cpu, ports, basic, dos, set_rom, last_measurement, *, buy_trail=False,
                                        buy_fuel=False):
    """Проверяет перенос измерения и результат команды G."""
    from unittest.mock import patch
    from CheckStationFlightCycle import purchase_equipment
    from CheckStationTradeSavedTailMouse import enter_flight

    memory = cpu.memory
    station, buffer, flight = tuple(range(0x9907, 0x990A)), tuple(range(0x40CC, 0x40CF)), tuple(range(0x9C89, 0x9C8C))
    assert [memory[address] for address in station] == last_measurement
    purchase = None
    expected_stock = last_measurement[1] + 1 if buy_fuel else 0
    if buy_trail:
        row = 22
        forbidden = list(memory[0x9400 + 4 * row:0x9404 + 4 * row])
        price_address = 0x9592 + 2 * row
        price = int.from_bytes(memory[price_address:price_address + 2], 'little')
        credits = int.from_bytes(memory[0x984E:0x9850], 'little')
        assert (memory[0x9849], credits, forbidden, price) == (6, 2000, [5, 4, 6, 255], 10000)
        memory[0x9849] = 0
        original_capacity = memory[0x9851]
        if buy_fuel:
            memory[0x9851] = memory[0x9802]
        fuel_price = int.from_bytes(memory[0x9594:0x9596], 'little')
        budget = price + expected_stock * fuel_price
        memory[0x984E], memory[0x984F] = budget.to_bytes(2, 'little')
        messages, remaining = purchase_equipment(cpu, row)
        assert not messages and remaining == expected_stock * fuel_price and memory[0x98A4] == 254
        for amount in range(1, expected_stock + 1):
            messages, remaining = purchase_equipment(cpu, 1)
            assert not messages and remaining == (expected_stock - amount) * fuel_price
            assert list(memory[0x988E:0x9890]) == [0, amount]
        assert [memory[address] for address in station] == last_measurement
        purchase = dict(equipment_row=row, forbidden_ship_types=forbidden, prepared_ship_type=0,
                        prepared_credits=budget, credits_after=remaining, resulting_equipment=memory[0x98A4],
                        purchased_fallback=expected_stock, original_capacity=original_capacity,
                        capacity_at_purchase=memory[0x9851])
    destination = None
    if buy_fuel:
        destination = bytes(memory[0x98B0:0x98B4]) + b'\0'
        assert destination[:4] != bytes(memory[0x983F:0x9843])
        for address, byte in enumerate(destination, start=0x9844):
            memory[address] = byte
    watched = dict.fromkeys((*station, *flight), 2) | dict.fromkeys(buffer, 5)
    with watch_addresses(cpu, watched, watched) as accesses:
        enter_flight(cpu, ports, basic, dos, set_rom)
    assert [memory[address] for address in flight] == last_measurement
    copy = Counter(event for event in accesses if event[2] in (0x7EB0, 0x4240))
    assert copy == Counter((mode, address, pc) for mode, addresses, pc in (
        ('read', station, 0x7EB0), ('write', buffer, 0x7EB0), ('read', buffer, 0x4240),
        ('write', flight, 0x4240)) for address in addresses)
    if buy_fuel:
        return follow_measured_hyperjump(cpu, ports, basic, dos, set_rom,
                                         last_measurement, purchase, destination, watched, copy)
    original_port = ports.read_port

    def press_g(registers, port, offset=0):
        value = original_port(registers, port, offset)
        return value & 0xEF if port & 255 == 0xFE and not port & 0x0200 else value

    handler, equipment, delay = 0x70F6, 0x9C26, 0xA85F
    expected_equipment = 254 if buy_trail else 255
    assert (memory[equipment], memory[delay]) == (expected_equipment, 0)
    assert list(memory[0x9C10:0x9C12]) == [0, 0] and last_measurement[1] > 0
    key_record = 0x9D4C + 2 * 0x17
    assert tuple(memory[key_record:key_record + 2]) == (0xFD, 0x10)
    key_watch = dict.fromkeys((*flight, equipment, 0x9C10, 0x9C11), 2) | {handler: 5, 0x70FF: 5, 0x7139: 5}
    with patch.object(ports, 'read_port', press_g), watch_addresses(cpu, key_watch, key_watch) as key_accesses:
        cpu.set_tracer(ports)
        cpu.run(0xA85E, 0xA85E, interrupts=True)
    cpu.set_tracer(ports)
    assert ('read', handler, handler) in key_accesses and ('read', 0x70FF, 0x70FF) in key_accesses
    assert ('read', equipment, 0x70FB) in key_accesses
    cost_accesses = [event for event in key_accesses if event[1] in flight]
    assert cost_accesses == ([('read', 0x9C8A, 0x7127)] if buy_trail else [])
    assert (('read', 0x7139, 0x7139) in key_accesses) == buy_trail
    stock_accesses = [event for event in key_accesses
                      if event[1] in (0x9C10, 0x9C11) and handler <= event[2] < 0x7176]
    assert stock_accesses == ([('read', 0x9C10, 0x7100), ('read', 0x9C11, 0x712D)] if buy_trail else [])
    assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (0xA85E, 0xBFFC, 0x10)
    assert list(memory[0x9C10:0x9C12]) == [0, 0]
    assert [memory[address] for address in flight] == last_measurement
    return dict(station_bytes=last_measurement, flight_bytes=[memory[address] for address in flight],
                addresses=dict(station=station, transfer=buffer, action=flight),
                selected_departure_entry=0x7E5A, completed_flight_frames_before_press=64,
                key_row=0xFD, key_mask=0x10, handler=handler, equipment_code=memory[equipment],
                transfer_accesses=sorted(copy), key_accesses=key_accesses, equipment_purchase_fixture=purchase)


def follow_measured_hyperjump(cpu, ports, basic, dos, set_rom, measurement, purchase, destination, watched, copy):
    """Исполняет G через штатный сканер до полного кадра после перезагрузки."""
    from CheckControlsLegacySectorRead import run_with_rom
    from CheckFlightKeyPaths import KeyProbe
    from CheckPurchasedHyperJump import file_sectors
    from CheckStationFlightCycle import run_to

    memory = cpu.memory
    assert bytes(memory[0x9BC6:0x9BCB]) == destination
    assert list(memory[0x9C10:0x9C12]) == [0, purchase['purchased_fallback']]
    row = tuple(memory[0x9D7A:0x9D7C])
    assert row == (0xFD, 0x10)
    key = KeyProbe(memory, row)
    cpu.set_tracer(key)
    run_to(cpu, 0x6F1D)
    key.observe(1, memory, cpu.registers)
    run_to(cpu, 0x70F6, lambda _: key.observe(1, memory, cpu.registers))
    key.observe(1, memory, cpu.registers)
    assert key.handlers == [(0x17, 0, 0x70F6)]
    watched[0x9C11] = 2
    with watch_addresses(cpu, watched, watched) as before_dos:
        run_to(cpu, 0x3D13)
    assert ('read', 0x9C8A, 0x7127) in before_dos and ('write', 0x9C11, 0x713B) in before_dos
    assert list(memory[0x9C10:0x9C12]) == [0, 1]
    assert bytes(memory[0x9BC1:0x9BC6]) == destination
    saved = bytes(memory[0x4000:0x41E1])
    assert list(saved[0xCC:0xCF]) == measurement
    assert bytes(memory[0x9BBD:0x9D9E]) == saved

    cpu.set_tracer(ports)
    first_read = len(ports.attempts)
    with watch_addresses(cpu, watched, watched) as after_dos:
        run_with_rom(cpu, basic, dos, set_rom, 0x6000, step_limit=5_500_000)
    assert bytes(memory[0x9BBD:0x9D9E]) == saved
    for pc, events, source, target in (
        (0x421E, before_dos, 0x9C89, 0x40CC),
        (0x423E, after_dos, 0x40CC, 0x9C89),
    ):
        carried = [event for event in events if event[2] == pc and event[1] != 0x9C11]
        assert carried == [event for index in range(3)
                           for event in (('read', source + index, pc), ('write', target + index, pc))]
    set_rom(basic)
    run_with_rom(cpu, basic, dos, set_rom, 0xA82D, step_limit=5_500_000)
    expected_reads = file_sectors(17) + file_sectors(18)[:1]
    for slot in (25, 20, 21, 22, 23, 24):
        expected_reads.extend(file_sectors(slot))
    assert [sector for sector in ports.attempts[first_read:] if sector[0]] == expected_reads
    set_rom(basic)
    cpu.run(0xA82D, 0xA85E, interrupts=True)
    cpu.run(0xA85E, 0xA85E, interrupts=True)
    assert (cpu.registers[SP], memory.o7ffd) == (0xBFFC, 0x10)
    assert list(memory[0x9C10:0x9C12]) == [0, 1]
    assert list(memory[0x9C89:0x9C8C]) == measurement
    return dict(station_to_flight_accesses=sorted(copy), station_measurement=measurement,
                departure_entry=0x7E5A, flight_frames_before_press=64, prepared_destination=destination.hex(),
                equipment_purchase_fixture=purchase, dispatch=key.handlers, save_accesses=before_dos,
                restore_accesses=after_dos, reloaded_context_bytes=len(saved), ROM_sectors=len(expected_reads),
                final_stock=[0, 1], complete_frames_after_reload=1)


def check(*, hold_and_chord=False, first_press_chord=False, activation_key=3,
          then_center_contract=False, then_generate_mission=False, then_select_map_help=False,
          then_transfer_mission_distance=False, buy_mission_trail=False, buy_mission_fuel=False,
          mouse_observer=None):
    assert not (hold_and_chord and first_press_chord)
    assert activation_key in (2, 3, 4, 5, 6, 7, 9) and (activation_key == 3 or first_press_chord)
    assert not then_center_contract or activation_key == 3 and first_press_chord
    assert not then_generate_mission or activation_key == 4 and first_press_chord
    assert not then_transfer_mission_distance or then_generate_mission
    assert not buy_mission_trail or then_transfer_mission_distance
    assert not buy_mission_fuel or buy_mission_trail
    assert not then_select_map_help or activation_key == 9 and first_press_chord
    installer_PC, callback_target, group_keys = {
        3: (0x7AC0, 0x7AC4, [21, 18, 19, 12, 13, 14, 15, 17, 16, 11, 20]),
        9: (0x7A8E, 0x7A92, [23, 22]),
        2: (0x7AAA, 0x7AAE, [24]),
        4: (0x7D83, 0x7D87, [31, 33, 32]),
        5: (0x7DA5, 0x7DA9, [35, 34]),
        6: (0x7DC1, 0x7DC5, [39, 36, 37, 38]),
        7: (0x7DED, 0x7DF1, [30, 29, 28, 25, 27, 26]),
    }[activation_key]
    paths = ['Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom',
             'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom']
    basic, dos = [(ROOT / path).read_bytes() for path in paths]
    assert sha256(basic).hexdigest() == '8d93c3342321e9d1e51d60afcd7d15f6a7afd978c231b43435a7c0757c60b9a3'
    assert sha256(dos).hexdigest() == 'e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13'
    active = False
    pending = None
    repaint = None
    ISR_entries = 0
    callbacks, repaints, frames, map_installer_calls = [], [], [], []
    current_input, close_input = {}, {}
    frame_steps = 0
    map_button_visible_cells = None
    welcome_target = {}
    activation_target = {}
    help_bank_audit = {}
    help_map_section = {}
    news_text_audit = {}
    contract_button_audit = {}
    new_mission_audit = {}

    def word(memory, address):
        return memory[address] + 256 * memory[address + 1]

    def draw_list(memory):
        assert memory.o7ffd & 7 == 0
        head = word(memory, 0x9CA6)
        assert head == 0xF3DE
        rows = []
        for index in range(65):
            pointer = word(memory, head + 2 * index)
            if pointer >> 8 == 1:
                return rows
            key = word(memory, pointer + 1)
            assert 0 <= key < 46
            rows.append(dict(pointer=pointer, key=key))
        raise AssertionError('Нет ограничителя списка в пределах 64 указателей')

    def owner_key(memory, column, row):
        owner = memory[0x8600 + 32 * row + column]
        if not owner:
            return None
        value = owner - 1
        low = ((value << 1) & 255) | (value >> 7)
        return memory[0x8500 + low] + 256 * memory[0x8500 + ((low + 1) & 255)]

    def probe(cpu):
        for opcode, original in enumerate(tuple(cpu.opcodes)):
            def execute(original=original):
                nonlocal pending, repaint, ISR_entries, frame_steps
                memory, registers = cpu.memory, cpu.registers
                pc = registers[PC]
                if active:
                    frame_steps += 1
                    assert frame_steps < 2000000, ('UI_frame_limit', current_input, hex(pc))
                if active and pc == 0x9AEA:
                    ISR_entries += 1
                if active and memory.o7ffd & 7 == 0:
                    if pc == installer_PC:
                        assert bytes(memory[pc:pc + 3]) == b'\xCD\x21\xCC'
                        map_installer_calls.append(dict(mouse_input=dict(current_input),
                            DE=registers[D] * 256 + registers[E], HL=registers[H] * 256 + registers[L]))
                    if pc == 0x9ADE:
                        assert bytes(memory[0x9ADA:0x9AE4]) == bytes.fromhex('ba d2 e4 9a cd 77 9e c3 81 9a')
                        close_input.clear()
                        close_input.update(PC=pc, A=registers[0], D=registers[D],
                                           Carry=bool(registers[F] & 1))
                    if pc == 0x9E8A and word(memory, 0x9E8B) == callback_target:
                        assert bytes(memory[pc:pc + 3]) == b'\xCD' + callback_target.to_bytes(2, 'little')
                        sp = registers[SP]
                        assert pending is None
                        pending = dict(callback_PC=pc, callback=callback_target, callback_SP=sp,
                            close_caller_return=word(memory, sp + 4),
                            incoming_DE=word(memory, sp + 2), saved_HL=word(memory, sp),
                            mouse_input=dict(current_input), MainLoop_close_input=dict(close_input),
                            active_key=word(memory, 0x9E7E), list_before_callback=draw_list(memory),
                            entered_original_callback=False)
                        if pending['close_caller_return'] != 0x9AE1:
                            pending['MainLoop_close_input'] = None
                    if pending is not None:
                        if pc == callback_target:
                            pending['entered_original_callback'] = True
                        if pc == pending['close_caller_return'] and registers[SP] == pending['callback_SP'] + 6:
                            assert pending['entered_original_callback']
                            assert registers[D] * 256 + registers[E] == pending['incoming_DE']
                            assert registers[H] * 256 + registers[L] == pending['saved_HL']
                            assert registers[SP] == pending['callback_SP'] + 6
                            assert memory[0x9E78] == 0 and word(memory, 0x9E8B) == 0x9A58
                            pending.update(close_return_SP=registers[SP], list_after_callback=draw_list(memory),
                                           returned_to_RepaintItemCore=pc == 0xCBFE)
                            callbacks.append(pending)
                            pending = None
                    if pc == 0xCBFE:
                        assert repaint is None
                        selected = registers[D] * 256 + registers[E]
                        assert 0 <= selected < 46
                        repaint = dict(selected_key=selected, incoming_HL=registers[H] * 256 + registers[L],
                            mouse_input=dict(current_input), list_before_move=draw_list(memory), Append=False)
                    if repaint is not None and pc == 0xBE7F:
                        repaint['Append'] = True
                    if repaint is not None and pc == 0xCC01:
                        selected = repaint['selected_key']
                        pointer = registers[H] * 256 + registers[L]
                        expected = word(memory, 0xF0FD + 16 * selected + 12)
                        assert not repaint['Append'] and pointer == expected
                        assert registers[D] * 256 + registers[E] == selected
                        assert any(row['key'] == selected for row in repaint['list_before_move'])
                        repaint.update(returned_DrawHandler=pointer, expected_DrawHandler=expected,
                            list_after_move=draw_list(memory), move_Z=bool(registers[F] & 64))
                        repaints.append(repaint)
                        repaint = None
                original()
            cpu.opcodes[opcode] = execute

    def mouse_phase(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context):
        assert not mark_context
        memory = cpu.memory
        assert list(memory[0xF12D:0xF131]) == [2, 19, 4, 2]

        class MousePorts(BasicReadPorts):
            x, y, buttons = 16, 176, 255
            release_after_samples = None

            def read_port(self, registers, port, offset=0):
                if registers[PC] >= 0x4000:
                    if port == 0xFADF:
                        if self.release_after_samples == 0:
                            self.buttons = 255
                        elif self.release_after_samples is not None:
                            self.release_after_samples -= 1
                        self.button_samples.append(self.buttons)
                        return self.buttons
                    if port == 0xFBDF:
                        return self.x
                    if port == 0xFFDF:
                        return self.y
                return super().read_port(registers, port, offset)

        mouse = MousePorts(memory)
        for name, value in vars(ports).items():
            if name != 'memory':
                setattr(mouse, name, deepcopy(value))
        cpu.set_tracer(mouse)
        if mouse_observer is not None:
            return mouse_observer(cpu, mouse, basic_rom,
                                  lambda: follow_port_ui(cpu, mouse, ports, basic_rom, dos_rom, set_rom))
        return follow_port_ui(cpu, mouse, ports, basic_rom, dos_rom, set_rom)

    def follow_port_ui(cpu, mouse, ports, basic_rom, dos_rom, set_rom):
        nonlocal active, frame_steps, map_button_visible_cells
        memory = cpu.memory
        before_reads = len(mouse.attempts)
        watch_help = activation_key == 9
        watch_news = activation_key == 2
        ui_accesses = Counter()
        watched_range = range(0xDB00, 0x10000) if watch_help else range(0xE0E4, 0xE32E)
        if watch_help:
            help_entry = ENTRIES[8]
            assert help_entry['parameter'] == 0xDB00
            start = help_entry['offset']
            help_sectors = DISK[start:start + help_entry['allocated_length']]
            assert len(help_sectors) == 0x1800
            assert bytes(memory.banks[7][0x1B00:0x3300]) == help_sectors
            tail_before = bytes(memory.banks[7][0x3300:])
        if watch_news:
            entry = ENTRIES[4]
            start = entry['offset'] + 0x80E4
            station_text = DISK[start:start + len(watched_range)]
            assert bytes(memory.banks[0][0x20E4:0x232E]) == station_text
        active = True
        # Открытие карты прежней последовательностью, затем отдельный клик внутри её основной панели.
        sequence = [(phase, x, y, buttons, None)
                    for phase, x, y in (('open_map', 16, 176), ('click_map', 60, 236))
                    for buttons in (255, 253, 255, 255, 255, 255)]
        if first_press_chord:
            sequence = [('initial_idle', 16, 176, 255, None),
                        ('initial_press_button', 16, 176, 253, None),
                        ('hold_before_release', 0, 0, 253, None),
                        ('first_press_chord', 0, 0, 252, 8),
                        ('release_after_first_chord', 0, 0, 255, None),
                        ('idle_after_first_chord', 0, 0, 255, None),
                        ('idle_after_first_chord', 0, 0, 255, None),
                        ('idle_after_first_chord', 0, 0, 255, None)]
        if hold_and_chord:
            sequence += [('press_previous_map_cell', 16, 176, 253, None),
                         ('hold_inside', 60, 236, 253, None),
                         ('chord_inside', 60, 236, 252, 8),
                         ('release_inside', 60, 236, 255, None),
                         ('idle_inside', 60, 236, 255, None),
                         ('idle_inside', 60, 236, 255, None)]
        for phase, x, y, buttons, release_after in sequence:
            if phase == 'initial_press_button':
                if activation_key != 3:
                    cells = [(column, row) for row in range(24) for column in range(32)
                             if owner_key(memory, column, row) == activation_key]
                    assert cells
                    column, row = cells[len(cells) // 2]
                    pixels = (8 * column + 4, 8 * row + 4)
                    x, y = pixels[0] // 2, (-pixels[1] // 2) & 255
                activation_target.update(key=activation_key, ports=[x, y],
                                         pixels=[(2 * x) & 255, (-2 * y) & 255])
            if phase == 'hold_before_release':
                cells = [(column, row) for row in range(3, 24) for column in range(32)
                         if owner_key(memory, column, row) == 45]
                assert cells
                column, row = cells[len(cells) // 2]
                pixels = (8 * column + 4, 8 * row + 4)
                welcome_target.update(cell=[column, row], pixels=list(pixels),
                                      ports=[pixels[0] // 2, (-pixels[1] // 2) & 255])
            if first_press_chord and phase not in ('initial_idle', 'initial_press_button'):
                x, y = welcome_target['ports']
            if phase == 'press_previous_map_cell':
                map_button_visible_cells = [[column, row] for row in range(24) for column in range(32)
                                            if owner_key(memory, column, row) == 3]
            point = ((2 * x) & 255, (-2 * y) & 255)
            before_owner = owner_key(memory, point[0] // 8, point[1] // 8)
            if phase == 'initial_press_button':
                assert before_owner == activation_key
            if phase in ('hold_before_release', 'first_press_chord'):
                assert before_owner == 45
            mouse.x, mouse.y, mouse.buttons = x, y, buttons
            mouse.release_after_samples, mouse.button_samples = release_after, []
            frame_steps = 0
            current_input.update(phase=phase, frame=len(frames) + 1, ports=[x, y, buttons],
                                 release_after_button_samples=release_after)
            watch = (watch_addresses(cpu, watched_range, 7 if watch_help else 0)
                     if watch_help or watch_news else nullcontext(()))
            with watch as accesses:
                cpu.run(0x9A81, 0x9A81, interrupts=True)
            ui_accesses.update(accesses)
            assert registers_state(cpu) == (0x9A81, 0x5FFF, 0x10)
            frames.append(dict(phase=phase, ports=[x, y, buttons], instructions=frame_steps,
                cell_owner_key_before_frame=before_owner,
                actual_button_samples=mouse.button_samples,
                release_after_button_samples=release_after,
                pointer=list(memory[0x6307:0x6309]),
                active=memory[0x9E78], active_key=word(memory, 0x9E7E),
                callback=word(memory, 0x9E8B), draw_list=draw_list(memory)))
        active = False
        assert pending is None and repaint is None and callbacks and repaints
        assert len(mouse.attempts) == before_reads
        if watch_help:
            assert ui_accesses, 'Нет контрольных чтений загруженной HELP'
            assert bytes(memory.banks[7][0x2700:0x3300]) == help_sectors[0xC00:]
            assert bytes(memory.banks[7][0x3300:]) == tail_before
            assert not any(kind == 'write' and address >= 0xE700 for kind, address, _ in ui_accesses)
            photo_reads = Counter()
            for (kind, address, pc), count in ui_accesses.items():
                if kind == 'read' and address >= 0xE700:
                    assert address < 0xF300
                    photo_reads[pc] += count
            assert set(photo_reads) == {0xADA7, 0xBDAC}
            sites = {}
            for (kind, address, pc), count in ui_accesses.items():
                sites.setdefault((kind, pc), Counter())[address] += count
            help_bank_audit.update(
                loaded_sector_bytes=len(help_sectors), frames=len(frames), bank=7,
                help_window_start=0xDB00, former_photos_start=0xE700, help_sector_end_exclusive=0xF300,
                read_count=sum(count for (kind, _, _), count in ui_accesses.items() if kind == 'read'),
                former_photo_range_reads=photo_reads.total(), former_photo_range_read_sites=dict(photo_reads),
                reads_past_loaded_help=0,
                former_photo_range_writes=0, former_photo_range_contents_unchanged=True,
                sites=[dict(access=kind, pc=pc, first=min(addresses), last=max(addresses),
                            unique_addresses=len(addresses), count=addresses.total())
                       for (kind, pc), addresses in sorted(sites.items())])
        if watch_news:
            assert bytes(memory.banks[0][0x20E4:0x232E]) == station_text
            assert ui_accesses and all(kind == 'read' and address >= 0xE262 for kind, address, _ in ui_accesses)
            read_pcs = Counter()
            for (_, _, pc), count in ui_accesses.items():
                read_pcs[pc] += count
            assert set(read_pcs) == {0xA398, 0xBD08}
            news_text_audit.update(bank=0, frames=len(frames), subscriber_rows=[0xE0E4, 0xE262],
                decoded_messages=[0xE262, 0xE32E], end_exclusive=True, subscriber_reads=0,
                writes=0, decoded_message_reads=read_pcs.total(), reader_pcs=dict(read_pcs),
                first_read_address=min(address for _, address, _ in ui_accesses),
                last_read_address=max(address for _, address, _ in ui_accesses))
        if then_center_contract:
            contract_button_audit.update(follow_contract_button(cpu, mouse, owner_key))
        if then_generate_mission:
            new_mission_audit.update(follow_new_mission_button(cpu, mouse, owner_key, basic_rom))
        if then_transfer_mission_distance:
            last_measurement = new_mission_audit['attempts'][-1]['distance_context']['after']
            new_mission_audit['flight_transfer'] = follow_mission_distance_into_flight(
                cpu, ports, basic_rom, dos_rom, set_rom, last_measurement,
                buy_trail=buy_mission_trail, buy_fuel=buy_mission_fuel)
        if then_select_map_help:
            help_map_section.update(follow_help_map_section(cpu, mouse, owner_key))
        return dict(PC=cpu.registers[PC], SP=cpu.registers[SP], page=memory.o7ffd,
                    mouse_frames=len(frames), observed_callback_returns=len(callbacks))

    def registers_state(cpu):
        return cpu.registers[PC], cpu.registers[SP], cpu.memory.o7ffd

    underlying = check_intro_transition(basic, dos, 0, mark_context=False,
                                        cpu_probe=probe, flight_check=mouse_phase)
    assert all(row['active_key'] == activation_key for row in callbacks)
    if not first_press_chord:
        assert callbacks[0]['close_caller_return'] == 0x9AE1
        assert callbacks[0]['mouse_input']['frame'] == 3
        assert callbacks[0]['MainLoop_close_input']['A'] < callbacks[0]['MainLoop_close_input']['D']
        assert callbacks[0]['MainLoop_close_input']['Carry']
    assert len(callbacks[0]['list_before_callback']) == 10
    assert [row['key'] for row in callbacks[0]['list_after_callback']] == [
        row['key'] for row in callbacks[0]['list_before_callback']] + group_keys
    if not first_press_chord:
        assert repaints[0]['selected_key'] == 11
        assert repaints[0]['mouse_input']['frame'] == 8
    else:
        assert frames[1]['active'] == 255 and frames[1]['active_key'] == activation_key and frames[1]['callback'] == callback_target
        assert len(callbacks) == len(repaints) == 1
        assert callbacks[0]['close_caller_return'] == 0xCBFE
        assert callbacks[0]['incoming_DE'] == 45 and callbacks[0]['mouse_input']['frame'] == 4
        assert callbacks[0]['returned_to_RepaintItemCore']
        assert repaints[0]['selected_key'] == 45 and repaints[0]['mouse_input']['frame'] == 4
    assert ISR_entries > 0
    assert len(map_installer_calls) == 1 and map_installer_calls[0]['mouse_input']['frame'] == 2
    assert map_installer_calls[0]['DE'] == activation_key and map_installer_calls[0]['HL'] == callback_target
    if not hold_and_chord and not first_press_chord:
        assert len(callbacks) == len(repaints) == 1
    disk_hash = sha256((ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest()
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=disk_hash, ROM_sha256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in paths},
        loader_harness_sha256=sha256((Path(__file__).parent / 'CheckBootBankFileReads.py').read_bytes()).hexdigest(),
        underlying_result_sha256=sha256(json.dumps(underlying, sort_keys=True).encode()).hexdigest(),
        actual_BASIC_usr_entry=underlying['usr_entry'], frames=frames, callbacks=callbacks, repaints=repaints,
        observed_CloseActiveItem_caller_returns=sorted({row['close_caller_return'] for row in callbacks}),
        callback_returned_to_RepaintItemCore=any(row['returned_to_RepaintItemCore'] for row in callbacks),
        prepared_Repaint_callback_chain_reached=(any(row['returned_to_RepaintItemCore'] for row in callbacks)
                                               if activation_key == 3 else None),
        input_profile='first_press_chord' if first_press_chord else 'hold_and_chord' if hold_and_chord else 'open_and_click',
        welcome_target_selected_from_actual_owner_map=welcome_target,
        activation_target_selected_from_actual_owner_map=activation_target,
        activation_key=activation_key, observed_callback_target=callback_target,
        map_button_visible_cells_before_extra_profile=map_button_visible_cells,
        actual_installer_calls=map_installer_calls,
        actual_map_installer_calls=map_installer_calls if activation_key == 3 else None,
        map_button_reactivated_in_extra_profile=(any(row['mouse_input']['frame'] > 12 for row in map_installer_calls)
                                                if hold_and_chord else None),
        original_BASIC_intro_station_boot_and_UI_executed=True, trdos_calls_substituted=False,
        UI_phase_only_mouse_ports_changed=True,
        UI_SP_callback_list_and_wrapper_indices_not_assigned_by_observer=True,
        original_station_ISR_used_for_modelled_interrupts=True,
        UI_ISR_entries=ISR_entries,
        all_mouse_inputs_callbacks_or_IRQ_schedules_proved=False,
        assembly_executed=False, native_execution=False)
    if help_bank_audit:
        result['help_bank_trace'] = help_bank_audit
    if help_map_section:
        result['help_map_section'] = help_map_section
    if news_text_audit:
        result['news_text_trace'] = news_text_audit
    if contract_button_audit:
        result['contract_button_trace'] = contract_button_audit
    if new_mission_audit:
        result['new_mission_trace'] = new_mission_audit
    report_name = ('MissionDistanceHyperJumpVerification.json' if buy_mission_fuel else
                   'MissionDistanceHyperTrailVerification.json' if buy_mission_trail else
                   'MissionDistanceFlightTransferVerification.json' if then_transfer_mission_distance else
                   'MapHelpSectionMouseVerification.json' if then_select_map_help else
                   'NewMissionButtonMouseVerification.json' if then_generate_mission else
                   'ContractMapButtonMouseVerification.json' if then_center_contract else
                   'TradeCallbackFirstPressChordVerification.json' if activation_key == 5 else
                   'EquipmentCallbackFirstPressChordVerification.json' if activation_key == 6 else
                   'ShipCallbackFirstPressChordVerification.json' if activation_key == 7 else
                   'ContractCallbackFirstPressChordVerification.json' if activation_key == 4 else
                   'NewsCallbackFirstPressChordVerification.json' if activation_key == 2 else
                   'HelpCallbackFirstPressChordVerification.json' if activation_key == 9 else
                   'MapCallbackFirstPressChordVerification.json' if first_press_chord else
                   'MapCallbackMouseChordVerification.json' if hold_and_chord else 'MapCallbackMouseOriginVerification.json')
    if mouse_observer is None:
        (ROOT / 'Tools/Disasm/Reports' / report_name).write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('ROM и мышь, активный индекс', activation_key, ':', len(callbacks), 'возвратов callback, адреса',
          [hex(pc) for pc in result['observed_CloseActiveItem_caller_returns']],
          'цепочка Repaint достигнута:', result['callback_returned_to_RepaintItemCore'],
          'последующих найденных ключей:', len(repaints))
    return result


if __name__ == '__main__':
    check()
