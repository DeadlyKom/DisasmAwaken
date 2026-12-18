"""Очистка заполненного маршрута в исходной карте после ROM-загрузки.

Документация: ../../../Docs/SecondaryPointOrder.md#очистка-заполненного-маршрута
"""
from collections import Counter
from contextlib import contextmanager, redirect_stdout
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
from unittest.mock import patch

import CheckStationMapStackOrigin as parent
from CheckBootBankFileReads import watch_addresses
from CheckStationFlightCycle import payload
from MarkerSpriteTables import RESOURCES
from skoolkit.simutils import H, L, PC, SP


INTERFACE_FLAGS = tuple(range(0xF101, 0xF3E1, 16))
DRAW_LIST_TAIL = range(0xF3F4, 0x10000)
UNCLASSIFIED_TAIL = 0xF4E2
QUADRANT, RADIUS = 0xDFAD, 0xDFAE
AUXILIARY_KEYS = range(0x9983, 0x99A3)
AUXILIARY_CODES = range(0x99A5, 0x99AD)
MARKER_END = (0x99AD, 0x99AE)
CLIP_BYTES = (0xDE39, 0xDE3A, 0xDF39)


def observe_route_clear(cpu, mouse, *, watch=watch_addresses, layout_high_bits=0, observe_frame=None):
    """Очистка заполненного маршрута действительной кнопкой карты."""
    memory = cpu.memory
    fields = range(0x993D,0x997B)
    before = bytes(memory[fields.start:fields.stop])
    assert before[50:52] == bytes((0x80, 0x2A | layout_high_bits))
    assert before[52:] == bytes(range(0,50,5))
    x,y,width,height = memory[0xF1DD:0xF1E1]
    column,row = x+width//2,y+height//2
    owner = memory[0x8600+32*row+column]-1
    assert 0<=owner<=255
    index = ((owner<<1)&255)|(owner>>7)
    assert memory[0x8500+index] == 14 and memory[0x8500+((index+1)&255)] == 0
    mouse.x,mouse.y = 4*column+2,(-4*row-2)&255
    expected = bytearray(before)
    starts = list(range(0x993D,0x996F,5))
    for address in starts:
        expected[address-fields.start] = 0xFF
    expected[51] = 0x20 | layout_high_bits
    controls = parent.observer_controls(cpu.memory.roms[1],dict.fromkeys(fields,2))
    events, frames = [], []
    for stage, buttons in enumerate((255,253,255,255,255,255),1):
        mouse.buttons = buttons
        with watch(cpu,fields,2) as accesses:
            cpu.run(0x9A81,0x9A81,interrupts=True)
        assert (cpu.registers[PC],cpu.registers[SP],memory.o7ffd)==(0x9A81,0x5FFF,0x10)
        after = bytes(memory[fields.start:fields.stop])
        frames.append(dict(stage=stage,buttons=buttons,layout=after[51]))
        events.extend((stage,operation,address,pc) for operation,address,pc in accesses)
        assert after == (before if stage<3 else expected), (stage,after.hex())
        if observe_frame is not None:
            observe_frame(stage, cpu)
    writes = [(stage,address,pc) for stage,operation,address,pc in events if operation=='write']
    assert writes == [(3,address,0x7C77) for address in starts]+[(3,0x9970,0xCA34)], writes
    assert [(stage,address,pc) for stage,op,address,pc in events if op=='read' and pc==0x7C72] == [
        (3,address,0x7C72) for address in (*starts,0x996F)]
    assert not any(pc==0xD1AC for _,_,_,pc in events)
    return dict(mouse_ports=[mouse.x,mouse.y],frames=frames,before=before.hex(),after=after.hex(),
        writes=[dict(stage=stage,address=address,PC=pc) for stage,address,pc in writes],
        read_sites=[dict(stage=stage,address=address,PC=pc,count=count)
                    for (stage,operation,address,pc),count in sorted(Counter(events).items())
                    if operation=='read'],
        stale_order_bytes_preserved=True, observer_controls=controls)


def observe_route_pan(cpu, mouse, *, seen_high_bits=0, observe_frame=None):
    """Прокручивает заполненную карту через первый опрос кнопок каждого нажатия."""
    memory = cpu.memory
    route = bytes(memory[0x993D:0x997B])
    assert route[51] == 0x2A
    assert bytes(memory[0x6300:0x6304]) == bytes.fromhex('A7 1A 38 4B')
    map_bank = memory.banks[1]
    assert tuple(map_bank[address - 0xC000] for address in CLIP_BYTES) == (0, 0, 0)
    assert 0 <= seen_high_bits <= 0xF0 and seen_high_bits & 0x0F == 0
    if seen_high_bits:
        map_bank[0x1E39] = seen_high_bits
    karta = payload(7)
    assert karta[0x148B:0x1490] == bytes.fromhex('3E 01 32 3A DE')
    port_read = mouse.read_port
    opcodes = tuple(cpu.opcodes)
    pending_button, steps = None, 0
    entries, presses, frames, indices = Counter(), [], [], []
    corner_frames = []
    corner_accesses = Counter()
    corner_marks = []
    panel_cycle = []
    clipping_started = False

    def read_port(registers, port, offset=0):
        nonlocal pending_button
        if port == 0xFADF and registers[PC] >= 0x4000:
            if pending_button is not None:
                button, pending_button = pending_button, None
                presses.append(registers[PC])
                return button
            return 0xFF
        return port_read(registers, port, offset)

    def observe(opcode):
        def execute():
            nonlocal steps
            steps += 1
            pc = cpu.registers[PC]
            assert steps < 500000, ('map_pan_frame_limit', pc)
            if pc == 0x6C6E or (pc == 0xD48B and memory.o7ffd & 7 == 1):
                entries[pc] += 1
            if (pc in (0xC85E, 0xC873) and memory.o7ffd & 7 == 0
                    or pc == 0xC000 and memory.o7ffd & 7 == 1):
                entries[pc] += 1
            if pc == 0xD4D2 and memory.o7ffd & 7 == 1:
                assert cpu.registers[H] == 0xDE
                indices.append(cpu.registers[L])
            if pc in (0xD870, 0xD872) and memory.o7ffd & 7 == 1:
                assert (cpu.registers[H], cpu.registers[L]) == (0xDE, 0x39)
                before_mark = map_bank[0x1E39]
                opcode()
                corner_marks.append(dict(PC=pc, before=before_mark, after=map_bank[0x1E39]))
                return
            opcode()
        return execute

    def map_is_listed():
        address = int.from_bytes(memory[0x9CA6:0x9CA8], 'little')
        draw_handler = int.from_bytes(memory[0xF1B9:0xF1BB], 'little')
        assert draw_handler == 0x6DA8
        for offset in range(0, 0x200, 2):
            low, high = memory[address + offset:address + offset + 2]
            if high == 1:
                return False
            if high * 256 + low == draw_handler:
                return True
        raise AssertionError('В списке рисования не найден ограничитель')

    before_attempts = len(mouse.attempts)
    inputs = [(48, 119, 221, 8, 0), (16, 52, 221, -8, 0), (32, 85, 218, 0, 8)]
    with patch.object(mouse, 'read_port', read_port):
        cpu.set_tracer(mouse)
        cpu.opcodes[:] = [observe(opcode) for opcode in opcodes]
        try:
            for phase, (frame_count, mouse.x, mouse.y, dx, dy) in enumerate(inputs):
                for frame in range(1, frame_count + 1):
                    pending_button = 0xFE if frame % 4 == 2 else None
                    steps = 0
                    entries.clear()
                    index_count_before = len(indices)
                    before = bytes(memory[0x6300:0x6304])
                    expected_seen = map_bank[0x1E39]
                    with watch_addresses(cpu, CLIP_BYTES, 1) as accesses:
                        cpu.run(0x9A81, 0x9A81, interrupts=True)
                    assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 0x10)
                    assert bytes(memory[0x993D:0x997B]) == route
                    panned = entries[0x6C6E]
                    assert panned == int(frame % 4 == 2) and pending_button is None
                    expected_x = (before[2] * 256 + before[0] + dx * panned) & 65535
                    expected_y = (before[3] * 256 + before[1] + dy * panned) & 65535
                    after = bytes(memory[0x6300:0x6304])
                    assert after == bytes((expected_x & 255, expected_y & 255, expected_x >> 8, expected_y >> 8))
                    block_writes = [('write', 0xDE3A, 0xD48D)] * entries[0xD48B]
                    clip_indices = indices[index_count_before:]
                    assert len(clip_indices) == entries[0xD48B]
                    clipping_started |= bool(block_writes)
                    clip_state = [map_bank[address - 0xC000] for address in CLIP_BYTES]
                    assert clip_state[2] == 0 and clip_state[1] == int(clipping_started)
                    result = dict(frame=frame, pan_entries=panned, origin_X=expected_x, origin_Y=expected_y,
                                  clip_entries=entries[0xD48B], clip_bytes=clip_state)
                    if observe_frame is not None:
                        observe_frame(cpu)
                    if phase == 0:
                        assert accesses == block_writes and clip_state[0] == seen_high_bits
                        frames.append(result)
                        continue
                    assert [row for row in accesses if row[:2] == ('write', 0xDE3A)] == block_writes
                    for mode, address, pc in accesses:
                        assert address != 0xDF39
                        if mode == 'write' and address == 0xDE39:
                            prefix, operation = karta[pc - 0xC000:pc - 0xC000 + 2]
                            assert prefix == 0xCB and operation in (0xC6, 0xCE, 0xD6, 0xDE)
                            expected_seen |= 1 << ((operation - 0xC6) >> 3)
                    assert clip_state[0] == expected_seen
                    corner_accesses.update(accesses)
                    corner_frames.append(result | dict(direction='left' if dx else 'down', indices=clip_indices))
            assert map_is_listed()
            for action, (mouse.x, mouse.y, button) in (
                    ('close', (70, 254, 0xFE)), ('reopen', (16, 176, 0xFD))):
                for frame in range(1, 7):
                    pending_button = button if frame == 2 else None
                    steps = 0
                    entries.clear()
                    with watch_addresses(cpu, CLIP_BYTES, 1) as accesses:
                        cpu.run(0x9A81, 0x9A81, interrupts=True)
                    assert pending_button is None and not accesses
                    assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 0x10)
                    assert bytes(memory[0x993D:0x997B]) == route
                    clip = [map_bank[address - 0xC000] for address in CLIP_BYTES]
                    assert clip == [seen_high_bits | 8, 1, 0]
                    if observe_frame is not None:
                        observe_frame(cpu)
                    panel_cycle.append(dict(action=action, frame=frame, clip_bytes=clip,
                        map_draw_handler_present=map_is_listed(), close_row_entries=entries[0xC85E],
                        drop_draw_entries=entries[0xC873], map_scene_entries=entries[0xC000]))
        finally:
            cpu.opcodes[:] = opcodes
    cpu.set_tracer(mouse)
    assert len(mouse.attempts) == before_attempts and presses == [0x65C4] * 26
    assert [row['map_draw_handler_present'] for row in panel_cycle] == [True] + [False] * 7 + [True] * 4
    assert (panel_cycle[1]['close_row_entries'], panel_cycle[1]['drop_draw_entries']) == (1, 11)
    assert sum(row['map_scene_entries'] for row in panel_cycle) == panel_cycle[9]['map_scene_entries'] == 1
    assert sum(row['clip_entries'] for row in frames) == 35 and indices[:35] == [0x20] * 35
    assert Counter(indices[35:]) == {0x20: 26, 0x28: 1, 0x80: 5, 0x82: 2, 0xA0: 8}
    assert karta[0x1870:0x1874] == bytes.fromhex('CB 5E CB DE')
    assert [(row['PC'], row['before'], row['after']) for row in corner_marks] == [
        (0xD870, seen_high_bits, seen_high_bits), (0xD872, seen_high_bits, seen_high_bits | 8),
        (0xD870, seen_high_bits | 8, seen_high_bits | 8), (0xD872, seen_high_bits | 8, seen_high_bits | 8)]
    return dict(frames=frames, mouse_ports=[119, 221], individual_presses=12,
        first_button_sample_PC=presses[0], bank=1, clip_entries=35, clip_writes={0xDE3A: 35},
        original_dispatch_indices=dict(Counter(indices[:35])),
        further_pan=dict(frames=corner_frames, additional_presses=12,
            original_dispatch_indices=dict(Counter(indices[35:])),
            top_left_seen_flag_operations=corner_marks,
            access_sites=[dict(operation=op, address=address, PC=pc, count=count)
                          for (op, address, pc), count in sorted(corner_accesses.items())]),
        closed_and_reopened=dict(frames=panel_cycle, top_left_mark_retained=True,
                                 access_to_clip_bytes=0, disk_reads=0),
        only_input_ports_changed=seen_high_bits == 0, route_bytes_unchanged=True, no_additional_disk_reads=True,
        observer_controls=parent.observer_controls(cpu.memory.roms[1], dict.fromkeys(CLIP_BYTES, 1)))


def observe_karta_reload(cpu, ports):
    """Исполняет исходный запрос KARTA на копии RAM и контроллера после открытия карты."""
    from CheckAwakenBasicRun import BasicLoadMemory, BasicReadPorts
    from CheckControlsLegacySectorRead import run_with_rom
    from CheckMusic import Simulator
    from CheckScreenUpdate import put
    from CheckStationFlightCycle import ENTRIES

    before = cpu.memory
    before_bank_bytes = [bytes(bank) for bank in before.banks]
    original_registers = tuple(cpu.registers)
    memory = BasicLoadMemory()
    memory.roms = before.roms
    for copied, current in zip(memory.banks, before_bank_bytes, strict=True):
        copied[:] = current
    memory.out7ffd(before.o7ffd)
    assert before.o7ffd == 0x10 and cpu.registers[SP] == 0x5FFF
    assert [memory.banks[1][address - 0xC000] for address in CLIP_BYTES] == [8, 1, 0]
    original_bank = before_bank_bytes[1]
    arc_before = [original_bank[address - 0xC000] for address in (QUADRANT, RADIUS)]
    assert 0 <= arc_before[0] <= 3 and arc_before[1] == 0
    marker_tails = tuple(base + 16 * phase + offset for _, base in RESOURCES
                         for phase in range(8) for offset in (14, 15))
    original_file = payload(7)
    assert len(marker_tails) == len(set(marker_tails)) == 96
    assert bytes(original_bank[address - 0xC000] for address in marker_tails) == bytes(96)
    assert bytes(original_file[address - 0xC000] for address in marker_tails) == bytes(96)
    # контрольные значения находятся только в копии банка перед исходным чтением KARTA
    for value, address in enumerate(marker_tails, 1):
        memory.banks[1][address - 0xC000] = value
    start, stop = 0x4070, 0x408F
    bootstrap = payload(4)[0x319:0x5CE]
    put(memory, 0x4000, bootstrap)
    controller = BasicReadPorts(memory)
    for key, value in vars(ports).items():
        if key != 'memory':
            setattr(controller, key, deepcopy(value))
    initial_reads = len(controller.attempts)
    basic = memory.roms[1]
    dos = (parent.ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    cloned = Simulator(memory, {'PC': start, 'SP': cpu.registers[SP], 'IY': 0x5C3A})
    cloned.set_tracer(controller)

    def set_rom(rom):
        memory.memory[0] = rom

    set_rom(basic)
    arc_bytes = (QUADRANT, RADIUS)
    watched = (*CLIP_BYTES, *arc_bytes, *marker_tails)
    with watch_addresses(cloned, watched, 1) as accesses:
        run_with_rom(cloned, basic, dos, set_rom, stop)
    assert len(original_file) == 46 * 256
    assert cloned.registers[SP] == 0x5FFF and memory.o7ffd == 0x11
    assert bytes(memory.banks[1]) == original_file + original_bank[len(original_file):]
    assert [bytes(bank) for bank in before.banks] == before_bank_bytes
    assert tuple(cpu.registers) == original_registers and before.o7ffd == 0x10
    assert len(ports.attempts) == initial_reads
    assert accesses == [('write', address, 0x3FEC) for address in sorted(watched)]
    assert dos[0x3FEC:0x3FEE] == bytes.fromhex('ED A2')
    arc_after = [memory.banks[1][address - 0xC000] for address in arc_bytes]
    assert arc_after == [0x0F, 0x28]
    first_sector = ENTRIES[7]['offset'] // 256
    expected_sectors = [(number // 16, number % 16 + 1) for number in range(first_sector, first_sector + 46)]
    reads = controller.attempts[initial_reads:]
    assert reads[-46:] == expected_sectors
    assert all(track == 0 and sector in (1, 2) for track, sector in reads[:-46])
    tail_sectors = Counter(expected_sectors[(address - 0xC000) // 256] for address in marker_tails)
    return dict(slot=7, source_file='KARTA.C', selected_bank=1, initial_page=0x10, final_page=0x11,
        start_PC=start, stop_PC=stop, catalogue_reads=reads[:-46], data_reads=reads[-46:],
        file_matches_all_11776_bytes=True, rest_of_bank_preserved=True,
        original_marked_game_snapshot_preserved=True, boot_code_prepared_from_original_bytes=True,
        before_clip_bytes=[8, 1, 0], after_clip_bytes=[0, 0, 0],
        clip_byte_writes=[dict(address=address, PC=pc) for _, address, pc in accesses if address in CLIP_BYTES],
        arc_workspace=dict(addresses=arc_bytes, before=arc_before, after=arc_after,
                           writes=[dict(address=address, PC=pc) for _, address, pc in accesses if address in arc_bytes]),
        marker_tails=dict(resources=[dict(name=name, first_CPU_address=address,
                         first_disk_offset=ENTRIES[7]['offset'] + address - 0xC000) for name, address in RESOURCES],
                          phases_per_resource=8, phase_size=16, tail_offsets=[14, 15], total_bytes=len(marker_tails),
                          before_pattern=dict(first=1, last=96, step=1), after_value=0,
                          writes_from_ROM_PC=0x3FEC, writes_per_address=1, other_accesses=0,
                          source_sectors=[dict(track=track, sector=sector, tail_bytes=count)
                                          for (track, sector), count in sorted(tail_sectors.items())],
                          original_snapshot_unchanged=True, patterned_copy_only=True),
        original_loader_and_rom_executed=True, rest_of_station_startup_executed=False)


def inspect_route_pan(*, after_pan=None):
    original = parent.check_intro_transition
    panorama = {}

    def extended_boot(*args, flight_check, **kwargs):
        def pan_after_fill(cpu, *rom_args, **options):
            route = flight_check(cpu, *rom_args, **options)
            panorama.update(observe_route_pan(cpu, cpu.tracer))
            panorama['karta_file_reload'] = observe_karta_reload(cpu, cpu.tracer)
            if after_pan is not None:
                after_pan(cpu)
            return route

        return original(*args, flight_check=pan_after_fill, **kwargs)

    with patch.object(parent, 'check_intro_transition', extended_boot), redirect_stdout(io.StringIO()):
        route = parent.check(add_route_point=True, second_route_point=True, fill_route=True, publish=False)
    assert route['passed'] and route['input_frames'][-1]['Layout_after'] == 0x2A
    assert panorama
    return panorama


def inspect():
    original = parent.check_intro_transition
    reports = parent.ROOT / 'Tools/Disasm/Reports'
    base = reports / 'StationMapRouteCapacityVerification.json'
    prior = base.read_bytes()
    observation = {}
    flags_frames = []
    arc_frames = []
    flag_banks = dict.fromkeys(INTERFACE_FLAGS, 0)
    tail_banks = dict.fromkeys(DRAW_LIST_TAIL, 0)
    arc_banks = dict.fromkeys((QUADRANT, RADIUS), 1)
    marker_banks = dict.fromkeys((*AUXILIARY_KEYS, *AUXILIARY_CODES), 2)
    marker_end_banks = dict.fromkeys((*MARKER_END, *(address + 0x4000 for address in MARKER_END)), 2)
    clip_banks = dict.fromkeys(CLIP_BYTES, 1)
    marker_frames = []
    marker_end_frames = []
    clip_frames = []
    tail_accesses = Counter()
    station_bytes = payload(4)
    original_markers = bytes(station_bytes[address - 0x6000] for address in marker_banks)
    assert original_markers == bytes(32) + bytes([1]) * 8
    original_marker_end = bytes(station_bytes[address - 0x6000] for address in MARKER_END)
    assert original_marker_end == bytes.fromhex('00 81')
    original_flags = bytes(station_bytes[address - 0x6000] for address in INTERFACE_FLAGS)
    assert len(original_flags) == 46 and all(not value & 8 for value in original_flags)
    disk_tail = station_bytes[UNCLASSIFIED_TAIL - 0x6000:]
    assert disk_tail == bytes(0x10000 - UNCLASSIFIED_TAIL)

    @contextmanager
    def observe_station_banks(cpu, addresses, upper_bank):
        if cpu.registers[PC] != 0x9A81:
            with watch_addresses(cpu, addresses, upper_bank) as accesses:
                yield accesses
            return
        addresses = set(addresses)
        assert not addresses.intersection(flag_banks.keys() | tail_banks.keys() | arc_banks.keys()
                                          | marker_banks.keys() | marker_end_banks.keys() | clip_banks.keys())
        banks = dict(upper_bank) if isinstance(upper_bank, dict) else dict.fromkeys(addresses, upper_bank)
        banks.update(flag_banks)
        banks.update(tail_banks)
        banks.update(arc_banks)
        banks.update(marker_banks)
        banks.update(marker_end_banks)
        banks.update(clip_banks)
        bank_zero = cpu.memory.banks[0]
        bank_one = cpu.memory.banks[1]
        bank_two = cpu.memory.banks[2]
        assert bytes(bank_two[address - 0x8000] for address in marker_banks) == original_markers
        assert bytes(bank_two[address - 0x8000] for address in MARKER_END) == original_marker_end
        arc_before = tuple(bank_one[QUADRANT - 0xC000:RADIUS - 0xC000 + 1])
        clip_before = tuple(bank_one[address - 0xC000] for address in CLIP_BYTES)
        assert bytes(bank_zero[UNCLASSIFIED_TAIL - 0xC000:]) == disk_tail
        before = bytes(bank_zero[address - 0xC000] for address in INTERFACE_FLAGS)
        filtered = []
        with watch_addresses(cpu, banks, banks) as accesses:
            yield filtered
        filtered.extend(row for row in accesses if row[1] in addresses)
        arc_after = tuple(bank_one[QUADRANT - 0xC000:RADIUS - 0xC000 + 1])
        arc_frames.append((arc_before, arc_after, Counter(row for row in accesses if row[1] in arc_banks)))
        clip_after = tuple(bank_one[address - 0xC000] for address in CLIP_BYTES)
        clip_frames.append((clip_before, clip_after, Counter(row for row in accesses if row[1] in clip_banks)))
        marker_frames.append(Counter(row for row in accesses if row[1] in marker_banks))
        marker_end_frames.append(Counter(row for row in accesses if row[1] in marker_end_banks))
        assert bytes(bank_two[address - 0x8000] for address in marker_banks) == original_markers
        assert bytes(bank_two[address - 0x8000] for address in MARKER_END) == original_marker_end
        after = bytes(bank_zero[address - 0xC000] for address in INTERFACE_FLAGS)
        assert all((disk_value ^ value) & 0xFE == 0
                   for disk_value, value in zip(original_flags, before, strict=True))
        assert all((disk_value ^ value) & 0xFE == 0
                   for disk_value, value in zip(original_flags, after, strict=True))
        flags_frames.append((before, after, Counter(row for row in accesses if row[1] in flag_banks)))
        assert bytes(bank_zero[UNCLASSIFIED_TAIL - 0xC000:]) == disk_tail
        tail_accesses.update(row for row in accesses if row[1] in tail_banks)

    def extended_boot(*args, **kwargs):
        original_route = kwargs['flight_check']

        def clear_after_fill(cpu, *rom_args, **options):
            result = original_route(cpu, *rom_args, **options)
            mouse = cpu.tracer
            assert len(observation) == 0
            before_reads = len(mouse.attempts)
            observation.update(observe_route_clear(cpu, mouse, watch=observe_station_banks))
            assert len(mouse.attempts) == before_reads
            return result

        kwargs['flight_check'] = clear_after_fill
        return original(*args, **kwargs)

    parent.check_intro_transition = extended_boot
    try:
        with redirect_stdout(io.StringIO()), patch.object(parent, 'watch_addresses', observe_station_banks):
            capacity = parent.check(add_route_point=True, second_route_point=True, fill_route=True, publish=False)
    finally:
        parent.check_intro_transition = original
    assert base.read_bytes() == prior
    previous = json.loads(prior)
    changes = {key for key in previous.keys() | capacity.keys() if previous.get(key) != capacity.get(key)}
    assert changes <= {'producer_sha256', 'underlying_result_sha256', 'symbols_sha256'}, sorted(changes)
    assert capacity['producer_sha256'] == sha256(Path(parent.__file__).read_bytes()).hexdigest()
    assert len(capacity['input_frames']) == 132
    assert capacity['input_frames'][-1]['Layout_after'] == 0x2A
    assert capacity['capacity_limit_attempt']['ten_records_terminator_and_layout_unchanged']
    assert len(flags_frames) == 138
    assert all(flags_frames[i][1] == flags_frames[i+1][0] for i in range(len(flags_frames)-1))
    flag_accesses = Counter()
    for before, after, accesses in flags_frames:
        flag_accesses.update(accesses)
        for index, address in enumerate(INTERFACE_FLAGS):
            toggles = accesses['write', address, 0x9EB3]
            assert before[index] ^ after[index] == toggles & 1
    flag_sites = Counter()
    for (operation, _, pc), count in flag_accesses.items():
        flag_sites[operation, pc] += count
    assert {pc: count for (operation, pc), count in flag_sites.items() if operation == 'write'} == {0x9EB3: 26}
    assert station_bytes[0x9EB1 - 0x6000:0x9EB4 - 0x6000] == bytes.fromhex('EE 01 77')
    tail_by_site = {}
    for (operation, address, pc), count in tail_accesses.items():
        operations = tail_by_site.setdefault((operation, pc), Counter())
        operations[address] += count
    assert max(address for _, address, _ in tail_accesses) == 0xF487
    assert max(address for operation, address, _ in tail_accesses if operation == 'write') == 0xF485
    for pc, encoding in ((0x9CEF, 'ED B8'), (0x9D02, 'ED B0'), (0xBE5E, 'ED B0')):
        assert station_bytes[pc - 0x6000:pc - 0x6000 + 2] == bytes.fromhex(encoding)
    assert max(tail_by_site['read', 0xBE5E]) == 0xF487
    assert max(tail_by_site['write', 0xBE5E]) == 0xF485
    basic = (parent.ROOT / capacity['basic_rom']).read_bytes()
    karta = payload(7)
    assert karta[QUADRANT - 0xC000] == arc_frames[0][0][0] == 0x0F
    for pc, encoding in ((0xC09E, '32 AD DF CD C3 DF'), (0xDFD8, '3A AE DF FE 09 D8')):
        raw = bytes.fromhex(encoding)
        assert karta[pc - 0xC000:pc - 0xC000 + len(raw)] == raw
    scene_entries = Counter(row['stage'] for row in capacity['observed_entries'] if row['name'] == 'DrawMapScene')
    stack_report_path = reports / 'MapStackReadDomainsInspection.json'
    stack_report_bytes = stack_report_path.read_bytes()
    stack_report = json.loads(stack_report_bytes)
    assert stack_report['passed'] and stack_report['original_disk_sha256'] == capacity['original_disk_sha256']
    assert stack_report['control_flow_sha256'] == sha256((reports / 'ControlFlow.json').read_bytes()).hexdigest()
    stack_profile = next(row for row in stack_report['symbolic_profiles']
                         if row['root'] == 0xC000 and row['stop'] == 0xC173)
    assert stack_profile['model_scope'] == 'Map' and stack_profile['saved_CPU_SP_at_boundary'] == [True]
    assert not stack_profile['SP_contract_summary_sites']
    assert next(row for row in stack_report['restored_return_profiles'] if row['root'] == 0xC000)['RET'] == 0xC230
    borrowed = next(row for row in stack_report['borrowed_stack_profiles'] if row['start'] == 0xC173)
    assert borrowed['read_interval'] == [0xF1FE, 0xF5FF] and borrowed['all_POP_reads_outside_phase_tails']
    marker_tail_bytes = {base + 16 * phase + offset for _, base in RESOURCES
                         for phase in range(8) for offset in (14, 15)}
    scene_stacks = []
    for row in capacity['observed_entries']:
        if row['name'] != 'DrawMapScene':
            continue
        assert row['PC'] == 0xC000 and row['return_address'] == 0x6D9B
        sp = row['SP']
        stack_bytes = {(sp + offset) & 65535 for offset in
                       [*stack_profile['stack_read_byte_offsets'],
                        *stack_profile['own_Map_stack_write_byte_offsets'], 0, 1]}
        assert stack_bytes.isdisjoint(marker_tail_bytes)
        scene_stacks.append(dict(frame=row['stage'], SP=sp, fixed_stack_bytes=[min(stack_bytes), max(stack_bytes)]))
    assert len(scene_stacks) == 31
    arc_transitions = []
    arc_sites = Counter()
    for frame, (before, after, accesses) in enumerate(arc_frames, 1):
        assert frame == 1 or before == arc_frames[frame - 2][1]
        arc_sites.update(accesses)
        quadrant_writes = accesses['write', QUADRANT, 0xC09E]
        assert sum(count for (mode, address, _), count in accesses.items() if address == QUADRANT) == quadrant_writes
        assert accesses['read', RADIUS, 0xDFD8] == quadrant_writes
        if frame <= 132:
            assert quadrant_writes == scene_entries[frame]
        if quadrant_writes:
            assert after == (3, 0)
            arc_transitions.append(dict(frame=frame, writer_calls=quadrant_writes,
                                        quadrant_before=before[0], quadrant_after=after[0],
                                        radius_at_frame_end=after[1]))
        else:
            assert before[0] == after[0]
    assert arc_transitions[0]['frame'] == 4 and len(arc_transitions) == 22
    assert sum(row['writer_calls'] for row in arc_transitions) == 32
    expected_marker_reads = Counter(('read', address, 0xC100) for address in AUXILIARY_CODES)
    key_read_pcs = (0xC109, 0xC10C, 0xC10F, 0xC112)
    expected_marker_reads.update(('read', address, key_read_pcs[index % 4])
                                 for index, address in enumerate(AUXILIARY_KEYS))
    for pc, encoding in zip((0xC100, *key_read_pcs), ('7E', 'DD5E00', 'DD5601', 'DD4E02', 'DD4603'), strict=True):
        raw = bytes.fromhex(encoding)
        assert karta[pc - 0xC000:pc - 0xC000 + len(raw)] == raw
    for frame, accesses in enumerate(marker_frames, 1):
        _, _, arc_reads = arc_frames[frame - 1]
        scenes = arc_reads['write', QUADRANT, 0xC09E]
        assert accesses == Counter({site: count * scenes for site, count in expected_marker_reads.items() if scenes})
        end_accesses = marker_end_frames[frame - 1]
        assert end_accesses == Counter({('read', address, 0xC100): scenes for address in MARKER_END})
    marker_accesses = sum(marker_frames, Counter())
    marker_end_accesses = sum(marker_end_frames, Counter())
    marker_end_observation = dict(bank=2, fixed_addresses=MARKER_END,
        upper_alias_addresses=[address + 0x4000 for address in MARKER_END],
        frames=len(marker_end_frames), original_bytes_and_frame_boundaries=original_marker_end.hex(),
        access_sites=[dict(operation=op, address=address, PC=pc, count=count)
                      for (op, address, pc), count in sorted(marker_end_accesses.items())],
        observer_controls=parent.observer_controls(basic, marker_end_banks))
    assert len(clip_frames) == 138
    initial_clip = tuple(karta[address - 0xC000] for address in CLIP_BYTES)
    assert initial_clip == clip_frames[0][0] == (0, 0, 0)
    clip_accesses = Counter()
    clip_timeline = []
    for frame, (before, after, accesses) in enumerate(clip_frames, 1):
        assert frame == 1 or before == clip_frames[frame - 2][1]
        assert after[0] < 16 and after[2] == 0
        if before != after or accesses:
            clip_timeline.append(dict(frame=frame, before=before, after=after,
                access_count=sum(accesses.values())))
        clip_accesses.update(accesses)
    for (mode, address, pc), count in clip_accesses.items():
        if mode == 'write' and address == CLIP_BYTES[0]:
            assert karta[pc - 0xC000:pc - 0xC000 + 2] in (
                bytes.fromhex('CB C6'), bytes.fromhex('CB CE'), bytes.fromhex('CB D6'), bytes.fromhex('CB DE'))
        assert address != CLIP_BYTES[2], (mode, address, pc, count)
    clip_observation = dict(bank=1, watched_addresses=list(CLIP_BYTES), frames=len(clip_frames),
        initial=initial_clip, final=clip_frames[-1][1], active_frames=clip_timeline,
        access_sites=[dict(operation=op, address=address, PC=pc, count=count)
                      for (op, address, pc), count in sorted(clip_accesses.items())],
        upper_SeenFlags_nibble_zero_at_all_boundaries=True,
        observer_controls=parent.observer_controls(basic, clip_banks))
    marker_observation = dict(bank=2, marker_slots=list(range(2, 10)), frames=len(marker_frames),
        original_keys_and_codes_hex=original_markers.hex(), original_bytes_at_all_frame_boundaries=True,
        read_events=sum(marker_accesses.values()), writes=0,
        visits_per_byte=[dict(address=address, PC=pc, count=count)
                         for (_, address, pc), count in sorted(marker_accesses.items())],
        same_original_marker_reads_in_every_scene=True,
        observer_controls=parent.observer_controls(basic, marker_banks))
    arc_workspace = dict(bank=1, frames=len(arc_frames), original_quadrant=karta[QUADRANT - 0xC000],
        quadrant_reads=0, quadrant_writes=sum(row['writer_calls'] for row in arc_transitions),
        frames_with_writes=arc_transitions,
        access_sites=[dict(operation=operation, address=address, pc=pc, count=count)
                      for (operation, address, pc), count in sorted(arc_sites.items())],
        observer_controls=parent.observer_controls(basic, arc_banks))
    draw_tail = dict(bank=0, frames=len(flags_frames), watched_start=DRAW_LIST_TAIL.start,
        watched_end_exclusive=DRAW_LIST_TAIL.stop, unclassified_start=UNCLASSIFIED_TAIL,
        unclassified_bytes_match_original_at_frame_boundaries=True,
        unclassified_reads=0, unclassified_writes=0, three_block_instructions_match_disk=True,
        access_sites=[dict(operation=operation, pc=pc, count=sum(rows.values()),
                           lowest_address=min(rows), highest_address=max(rows))
                      for (operation, pc), rows in sorted(tail_by_site.items())],
        observer_controls=parent.observer_controls(basic, tail_banks))
    interface_flags = dict(bank=0, frames=len(flags_frames), watched_addresses=list(INTERFACE_FLAGS),
        original_flags=original_flags.hex(), first_flags=flags_frames[0][0].hex(), final_flags=flags_frames[-1][1].hex(),
        all_bits_except_frame_bit_preserved=True,
        toggle_writer_bytes_match_original=True,
        toggle_counts_by_item={str(index): flag_accesses['write', address, 0x9EB3]
                               for index, address in enumerate(INTERFACE_FLAGS)
                               if flag_accesses['write', address, 0x9EB3]},
        access_sites=[dict(operation=operation, pc=pc, count=count)
                      for (operation, pc), count in sorted(flag_sites.items())],
        observer_controls=parent.observer_controls(basic, flag_banks))
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=capacity['original_disk_sha256'],
        parent_report=base.relative_to(parent.ROOT).as_posix(), parent_report_sha256=sha256(prior).hexdigest(),
        parent_script_sha256=capacity['producer_sha256'], current_symbols_sha256=capacity['symbols_sha256'],
        baseline_parent_script_sha256=previous['producer_sha256'],
        parent_report_provenance_fields_changed=sorted(changes),
        baseline_parent_frames=132,
        clear_filled_route=observation, continued_original_controller_and_RAM=True,
        interface_flags=interface_flags, draw_list_tail=draw_tail, arc_workspace=arc_workspace,
        auxiliary_marker_slots=marker_observation,
        final_auxiliary_slot_and_mouse_terminator=marker_end_observation,
        map_clip_bytes=clip_observation,
        pan_filled_route=inspect_route_pan(),
        route_scene_stack_contexts=dict(entries=scene_stacks,
            symbolic_report_sha256=sha256(stack_report_bytes).hexdigest(),
            fixed_stack_envelope=[min(row['fixed_stack_bytes'][0] for row in scene_stacks),
                                  max(row['fixed_stack_bytes'][1] for row in scene_stacks)],
            borrowed_sector_POP_read_interval=borrowed['read_interval'],
            independent_IRQ_stack_effects_proved=False,
            existing_saved_CPU_SP_and_symbolic_preconditions_required=True),
        CPU_execution=True, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (parent.ROOT / 'Tools/Disasm/Reports/StationMapClearFilledRouteVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True, frames=len(result['clear_filled_route']['frames']),
                          writes=len(result['clear_filled_route']['writes']))))
