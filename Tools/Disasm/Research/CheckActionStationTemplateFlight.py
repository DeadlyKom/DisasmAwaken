"""Штатный вход планировщика после гиперперехода к ключу шаблона ST16k.

Документация: ../../../Docs/ActionSpawnPhysicalRows.md#ограничители-при-достигнутом-создании-станции
Стыковка: ../../../Docs/ActionStationTransfer.md#стыковка-с-st16k-после-гиперперехода
"""
import argparse
from collections import Counter
from copy import deepcopy
from functools import partial
from hashlib import sha256
import json
from pathlib import Path

from CheckBootBankFileReads import ACTION_TAIL, STATION_CALLS, check_intro_transition, watch_addresses
from CheckAwakenBasicRun import BasicReadPorts
from CheckControlsLegacySectorRead import run_with_rom
from CheckPurchasedHyperJump import check_flight, file_sectors
from CheckStationFlightCycle import DISK, ROOT, payload, put
from CheckStationMapStackOrigin import observer_controls
from TraceFlight import Ports
from skoolkit.simutils import A, F, H, IXh, IXl, IYh, IYl, L, PC, SP, xH, xL


FRAME = 0xA85E
VECTOR = (0x9B79, 0x9B7C, 0x9B7F)
WORK_VECTOR = (0x9B78, 0x9B7B, 0x9B7E)
SCALED_VECTOR = (0xE5B3, 0xE5D2, 0xE5ED)
SUBTRACT_VECTOR = 0x66D2
REQUEST_BOOST = 0x74A3
ALTERNATE_GATE = 0x794B
TEMPLATE_ENTRY = 0x7859
TEMPLATE_ROW = 0x78A1
TEMPLATE_END_CHECK = 0x793A
MODEL_WRITER = 0x78EC
DESTINATION = '384bfa4400'
MODEL_POINTERS = range(0x9E00, 0x9F1C)
MODEL_POINTERS_BANK = 2
WIDE_VECTOR_COUNT = 0x688B
WIDE_VECTOR_COUNT_WRITER = 0xDE1D
NEWS_ORDER_FLIGHT = range(0x9C41, 0x9C88)
NEWS_ORDER_BUFFER = range(0x4084, 0x40CB)
NEWS_ORDER_STATION = range(0x98BF, 0x9906)
SAVED_NEIGHBOR_OFFSETS = (0xCB, 0xCC, 0xCD, 0xCE)
RECORD_TAIL_BYTES = tuple(0xA100 + 0x40 * record + offset
                          for record in range(26) for offset in range(0x27, 0x40))


class ReachedStationTransfer(Exception):
    pass


class FlightKeys(Ports):
    boost_pressed = False

    def __init__(self, memory):
        super().__init__(memory)
        self.rows = {}

    def read_port(self, registers, port):
        if registers[PC] == 0x6F34:
            value = self.rows.get(port, 255)
            if self.boost_pressed and port == 0xBFFE:
                value &= 0xF7
            return value
        return super().read_port(registers, port)


def signed_components(memory, addresses, width):
    return tuple(int.from_bytes(memory[address:address + width], 'little', signed=True)
                 for address in addresses)


def station_owner_ports(memory, key):
    cells = []
    for row in range(24):
        for column in range(32):
            owner = memory[0x8600 + 32 * row + column]
            if owner:
                pointer = 0x8500 + 2 * (owner - 1)
                if int.from_bytes(bytes(memory[pointer:pointer + 2]), 'little') == key:
                    cells.append((column, row))
    assert cells, ('Нет видимых ячеек элемента', key)
    column, row = cells[len(cells) // 2]
    return (4 * column + 2, (-4 * row - 2) & 255)


def open_news_after_docking(cpu, ports, *, expected_news=None, after_panel=None):
    memory = cpu.memory

    class NewsMouse(BasicReadPorts):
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

    mouse = NewsMouse(memory)
    for name, value in vars(ports).items():
        if name != 'memory':
            setattr(mouse, name, deepcopy(value))
    cpu.set_tracer(mouse)
    watched = dict.fromkeys(range(0x98BF, 0x98C6), 2) | dict.fromkeys(range(0xE0E4, 0xE32E), 0)
    visits = []
    initial = bytes(memory[0x98BF:0x98C6])
    station_bytes = payload(4)
    original_text = station_bytes[0x80E4:0x832E]
    capture_panel = expected_news is not None
    if expected_news is None:
        expected_news = station_bytes[0x38BF:0x38C6]
    assert initial == expected_news
    assert bytes(memory.banks[0][0x20E4:0x232E]) == original_text
    original_opcodes = cpu.opcodes.copy()
    observe_sites(cpu, (0x7AAE, 0x6DD4), visits.append)
    news, welcome = (station_owner_ports(memory, key) for key in (2, 45))
    sequence = (((16, 176), 255, None), (news, 253, None),
                (welcome, 253, None), (welcome, 252, 8)) + ((welcome, 255, None),) * 4
    events = Counter()
    panel_screen = None
    drawn_screen = None
    try:
        for (x, y), buttons, release_after in sequence:
            mouse.x, mouse.y, mouse.buttons, mouse.release_after = x, y, buttons, release_after
            with watch_addresses(cpu, watched, watched) as accesses:
                cpu.run(0x9A81, 0x9A81, interrupts=True)
            assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 16)
            events.update(accesses)
            if capture_panel and panel_screen is None and visits == [0x7AAE]:
                panel_screen = {bank: sha256(bytes(memory.banks[bank][:0x1B00])).hexdigest()
                                for bank in (5, 7)}
            if capture_panel and ('read', 0x98BF, 0x6E76) in accesses:
                assert drawn_screen is None and visits == [0x7AAE, 0x6DD4]
                drawn_screen = {bank: sha256(bytes(memory.banks[bank][:0x1B00])).hexdigest()
                                for bank in (5, 7)}
    finally:
        cpu.opcodes[:] = original_opcodes
        cpu.set_tracer(ports)
    assert visits == [0x7AAE, 0x6DD4]
    assert mouse.attempts == ports.attempts
    assert bytes(memory[0x98BF:0x98C6]) == initial
    assert bytes(memory.banks[0][0x20E4:0x232E]) == original_text
    selector = events['read', 0x98BF, 0x6E76]
    text_reads = [(pc, address, count) for (kind, address, pc), count in sorted(events.items())
                  if kind == 'read' and 0xE262 <= address < 0xE32E]
    readers = Counter()
    for pc, _, count in text_reads:
        readers[pc] += count
    assert initial[0] in (0, 1) and selector == 1
    if initial[0] == 1:
        assert readers == {0xA398: 36, 0xBD08: 173}
    else:
        text_base = 0xE262
        end = original_text.index(10, text_base - 0xE0E4 + 1) + 0xE0E4
        assert [(address, count) for pc, address, count in text_reads if pc == 0xA398] == [(text_base, 1)]
        assert {address for pc, address, _ in text_reads if pc == 0xBD08} == set(range(text_base + 1, end + 1))
        assert set(readers) == {0xA398, 0xBD08}
    assert set(events) == {('read', 0x98BF, 0x6E76)} | {
        ('read', address, pc) for pc, address, _ in text_reads}
    result = dict(passed=True, frames=len(sequence), input_sequence=sequence, panel_visits=visits,
        restored_NEWS_hex=initial.hex(), selector_reads=selector, NEWS_body_accesses=0,
        NABONS_accesses=0, text_reader_counts=dict(readers),
        text_reads=[dict(PC=pc, address=address, count=count) for pc, address, count in text_reads])
    if capture_panel:
        assert panel_screen is not None and drawn_screen is not None
        result['open_panel_screen_banks_sha256'] = panel_screen
        result['drawn_panel_screen_banks_sha256'] = drawn_screen
    if after_panel is not None:
        after_panel(cpu, mouse)
    return result


def observe_sites(cpu, sites, observer):
    grouped = {}
    for address in sites:
        opcode = cpu.memory[address]
        grouped.setdefault(opcode, set()).add(address)
    for opcode, addresses in grouped.items():
        original = cpu.opcodes[opcode]

        def execute(original=original, addresses=addresses):
            pc = cpu.registers[PC]
            if pc in addresses:
                observer(pc)
            original()

        cpu.opcodes[opcode] = execute


def observe_flight(cpu, *, stop_after_navigation=False, station_slot_accesses=None):
    memory, registers = cpu.memory, cpu.registers
    keys = FlightKeys(memory)
    cpu.set_tracer(keys)
    assert memory.o7ffd == 16 and registers[PC] == FRAME and registers[SP] == 0xBFFC
    assert bytes(memory[0x9BC1:0x9BC6]).hex() == DESTINATION
    model_table = payload(17)[MODEL_POINTERS.start - 0x6000:MODEL_POINTERS.stop - 0x6000]
    # Снимки читают физический банк, чтобы в трассе оставались обращения процессора.
    model_table_ram = memory.banks[MODEL_POINTERS_BANK]
    table_slice = slice(MODEL_POINTERS.start - 0x8000, MODEL_POINTERS.stop - 0x8000)
    assert bytes(model_table_ram[table_slice]) == model_table
    gate_rows, entries, templates, created = [], [], [], []
    terminator_checks = []
    checkpoint = None
    other_selection = 0
    checkpoint_frame_end = None
    motion_steps, boost_requests = [], []
    record_origin = {}
    prior_parameter_writes = []
    record_stores = {
        0x7903: ('LinkFlags', 0x0C, 0x7906),
        0x790F: ('Unknown11', 0x11, 0x7912),
        0x7915: ('ClassCode', 0x12, 0x7919),
        0x792B: ('ReuseByte', 0x18, 0x792F),
    }
    record_store_ends = {end: name for name, _, end in record_stores.values()}

    def observe_record_store(pc):
        if phase != 'navigation' or memory.o7ffd & 7:
            return
        if pc in record_stores:
            name, offset, _ = record_stores[pc]
            base = registers[IYh] * 256 + registers[IYl]
            assert base == 0xA100 and name not in record_origin
            record_origin[name] = dict(frame=frame, pc=pc, address=base + offset,
                                      previous=model_table_ram[base + offset - 0x8000])
        else:
            event = record_origin[record_store_ends[pc]]
            event['value'] = model_table_ram[event['address'] - 0x8000]

    def observe_prior_parameter(pc):
        if phase != 'navigation' or registers[IXh] * 256 + registers[IXl] != 0xA100:
            return
        if pc in (0x7A61, 0x7DE5):
            parameter = memory.banks[5][0x7DE4 - 0x4000]
            assert registers[A] == parameter
            prior_parameter_writes.append(dict(frame=frame, pc=pc, parameter_address=0x7DE4, value=parameter))
        else:
            assert prior_parameter_writes[-1]['value'] == model_table_ram[0x2111]

    def snapshot():
        return tuple(bytes(bank) for bank in memory.banks), registers.copy()

    def restore(state):
        for destination, saved in zip(memory.banks, state[0], strict=True):
            destination[:] = saved
        registers[:] = state[1]
        memory.out7ffd(16)

    def observe(pc):
        nonlocal checkpoint, other_selection
        if pc == ALTERNATE_GATE:
            values = [int.from_bytes(memory[address:address + 2], 'little', signed=True) for address in VECTOR]
            gate_rows.append(dict(frame=frame, vector=values))
            if checkpoint is None:
                checkpoint = snapshot()
        elif pc == TEMPLATE_ENTRY:
            entries.append(frame)
        elif pc == TEMPLATE_ROW:
            templates.append(registers[IXh] * 256 + registers[IXl])
        elif pc == TEMPLATE_END_CHECK:
            terminator_checks.append(dict(phase=phase,frame=frame,IX=registers[IXh]*256+registers[IXl]))
        elif pc == MODEL_WRITER:
            created.append((registers[IYh] * 256 + registers[IYl], registers[A]))
        elif pc == SUBTRACT_VECTOR:
            motion_steps.append((signed_components(memory, WORK_VECTOR, 3),
                                 signed_components(memory, SCALED_VECTOR, 2)))
        elif pc == REQUEST_BOOST:
            boost_requests.append(frame)
        else:
            other_selection += 1

    start = snapshot()
    observe_sites(cpu, (ALTERNATE_GATE, TEMPLATE_ENTRY, TEMPLATE_ROW, TEMPLATE_END_CHECK, MODEL_WRITER, 0x7B78,
                        SUBTRACT_VECTOR, REQUEST_BOOST), observe)
    observe_sites(cpu, (*record_stores, *record_store_ends), observe_record_store)
    observe_sites(cpu, (0x7A61, 0x7A64, 0x7DE5, 0x7DE8), observe_prior_parameter)
    phase = 'idle'
    for frame in range(1, 257):
        cpu.run(FRAME, FRAME, interrupts=True)
        assert memory.o7ffd == 16 and registers[SP] == 0xBFFC
        if checkpoint is not None and checkpoint_frame_end is None:
            checkpoint_frame_end = snapshot()
    idle = list(gate_rows)
    assert len(idle) == 29 and other_selection == 3
    assert idle[0] == dict(frame=24, vector=[1535, 255, -257])
    assert checkpoint is not None and checkpoint_frame_end is not None
    assert all(max(map(abs, row['vector'])) >= 112 for row in idle)
    assert not entries and not templates and not created
    assert bytes(model_table_ram[table_slice]) == model_table
    idle_other_selection = other_selection
    assert len(motion_steps) == 256 and not boost_requests

    restore(start)
    phase = 'straight_boost'
    gate_rows.clear()
    motion_steps.clear()
    for frame in range(1, 65):
        keys.boost_pressed = frame >= 33
        cpu.run(FRAME, FRAME, interrupts=True)
        assert memory.o7ffd == 16 and registers[SP] == 0xBFFC
    keys.boost_pressed = False

    final_vector = signed_components(memory, WORK_VECTOR, 3)
    vectors = [before for before, _ in motion_steps] + [final_vector]
    assert len(motion_steps) == 64 and boost_requests == list(range(33, 65))
    assert vectors[0] == (392960, 65280, -65281) and final_vector == (392960, 65280, -105848)
    assert all(tuple(value - step for value, step in zip(before, steps, strict=True)) == after
               for (before, steps), after in zip(motion_steps, vectors[1:], strict=True))
    assert all(steps[:2] == (0, 0) and steps[2] >= 0 for _, steps in motion_steps)
    assert len(gate_rows) == 6 and not entries and not templates and not created
    assert all(max(map(abs, row['vector'])) >= 112 for row in gate_rows)
    assert bytes(model_table_ram[table_slice]) == model_table
    boost = dict(keyboard_port=0xBFFE, active_low_mask=8, requests=boost_requests,
                 complete_frames=64, initial_vector=vectors[0], final_vector=final_vector,
                 vector_steps_match=64, gate_visits=list(gate_rows), template_entries=0)

    restore(start)
    phase = 'navigation'
    gate_rows.clear()
    entries.clear()
    templates.clear()
    created.clear()
    boost_requests.clear()
    def first_slot_state():
        start = 0xA100 - 0x8000
        return dict(component0=int.from_bytes(model_table_ram[start:start + 2], 'little'),
                    state=model_table_ram[start + 0x0A], auxiliary=model_table_ram[start + 0x11],
                    class_code=model_table_ram[start + 0x12], reuse=model_table_ram[start + 0x18])

    slot_history = [dict(frame=0, **first_slot_state())]
    slot_events = []
    for frame in range(1, 169):
        keys.rows.clear()
        if frame <= 26:
            keys.rows[0xBFFE] = 0xFD
        if 20 < frame <= 26:
            keys.rows[0xFDFE] = 0xFD
        keys.boost_pressed = frame >= 59
        access_start = len(station_slot_accesses) if station_slot_accesses is not None else 0
        cpu.run(FRAME, FRAME, interrupts=True)
        assert memory.o7ffd == 16 and registers[SP] == 0xBFFC
        if station_slot_accesses is not None:
            slot_events.extend(dict(frame=frame, operation=operation, address=address, pc=pc)
                               for operation, address, pc in station_slot_accesses[access_start:])
        state = first_slot_state()
        if any(slot_history[-1][field] != value for field, value in state.items()):
            slot_history.append(dict(frame=frame, **state))
    keys.rows.clear()
    keys.boost_pressed = False
    assert entries == [168] and templates == [0x784F] and created == [(0xA100, 0)]
    assert {name: event['value'] for name, event in record_origin.items()} == {
        'LinkFlags': 0, 'Unknown11': 0, 'ClassCode': 0x12, 'ReuseByte': 0x10}
    assert {event['frame'] for event in record_origin.values()} == {168}
    if station_slot_accesses is not None:
        parameter_accesses = [(event['frame'], event['operation'], event['pc']) for event in slot_events
                              if event['address'] in (0xA111, 0xE111)]
        assert parameter_accesses == [(8, 'write', 0x7DE5), (168, 'write', 0x790F)]
        class_writes = [(event['frame'], event['pc']) for event in slot_events
                        if event['address'] in (0xA112, 0xE112) and event['operation'] == 'write']
        assert class_writes == [(8, 0x7BDB), (71, 0x61DE), (135, 0x61DE), (168, 0x7915)]
    assert gate_rows[-1] == dict(frame=168, vector=[108, -23, -60])
    assert memory[0xA112] == 0x12 and memory[0xA106] == 0
    assert boost_requests == list(range(59, 169))
    assert bytes(model_table_ram[table_slice]) == model_table
    navigation = dict(complete_frames=168, inputs=[
        dict(first_frame=1, last_frame=26, port=0xBFFE, active_low_mask=2),
        dict(first_frame=21, last_frame=26, port=0xFDFE, active_low_mask=2),
        dict(first_frame=59, last_frame=168, port=0xBFFE, active_low_mask=8)],
        gate_visits=list(gate_rows), template_entries=list(entries), template_pointer=templates[0],
        created_record=created[0][0], created_class=memory[0xA112], created_selector=created[0][1],
        vector_substituted=False, code_substituted=False, irq_executed=True,
        model_table_preserved=True, station_record_origin=record_origin, station_slot_history=slot_history,
        earlier_slot_parameter_writes=prior_parameter_writes)

    render_events, render_insertions, render_nodes, raster_changes = [], [], [], []
    render_decisions = []
    current_record = None
    raster_before = None
    render_active = True

    def observe_render(pc):
        nonlocal current_record, raster_before
        if not render_active or frame != 177:
            return
        if pc == 0xE1B2:
            current_record = registers[SP] - 0x1A
        elif pc == 0xE40F:
            render_insertions.append(current_record)
        elif pc == 0xE4B1:
            node = registers[H] * 256 + registers[L]
            assert 0x8F00 <= node and node + 14 <= 0x8FFC
            offset = node - 0x8000
            # Снимок отладчика не считается чтением узла процессором.
            data = bytes(memory.banks[2][offset:offset + 14])
            render_nodes.append(dict(address=node, data=data.hex()))
        elif pc == 0xE4DB:
            raster_before = bytes(memory.banks[2][:0xC00])
        elif pc == 0xE4FD:
            assert raster_before is not None
            raster_changes.append(sum(before != after for before, after in
                                      zip(raster_before, memory.banks[2][:0xC00], strict=True)))
            assert bytes(memory[0x9F1C:0x9F5C]) == bytes(memory.banks[4][:64])
        elif 0xE4E7 <= pc <= 0xE4FA:
            render_decisions.append(dict(pc=pc, a=registers[A], f=registers[F]))
        elif not raster_changes:
            render_events.append(dict(pc=pc, address=registers[H] * 256 + registers[L],
                                      page=memory.o7ffd))

    observe_sites(cpu, (0xE1B2, 0xE40F, 0xE4B1, 0xE4DB, 0xE4E7, 0xE4ED, 0xE4F4, 0xE4FA, 0xE4FD,
                        0xAACF, 0xAAD1, 0xAAD8, 0xAAE4, 0xAAE6, 0xAAF0), observe_render)
    for frame in range(169, 178):
        keys.rows.clear()
        if frame <= 176:
            keys.rows.update({0xBFFE: 0xFD, 0xFEFE: 0xFB})
        cpu.run(FRAME, FRAME, interrupts=True)
        assert memory.o7ffd == 16 and registers[SP] == 0xBFFC
    keys.rows.clear()
    render_active = False
    assert render_insertions == [0xA100]
    assert render_nodes == [dict(address=0x8F00, data='0100000100000000fc157bee405c')]
    assert render_decisions == [dict(pc=0xE4E7, a=0xF8, f=0xA8),
                                dict(pc=0xE4ED, a=0, f=0x54),
                                dict(pc=0xE4FA, a=8, f=0x18)]
    assert raster_changes == [0]
    assert render_events == [
        dict(pc=0xAACF, address=0x9E00, page=16), dict(pc=0xAAD1, address=0x9E01, page=16),
        dict(pc=0xAAD8, address=0xC000, page=20), dict(pc=0xAAE4, address=0x9E00, page=16),
        dict(pc=0xAAE6, address=0x9E01, page=16), dict(pc=0xAAF0, address=0xC000, page=20)], render_events
    assert bytes(model_table_ram[table_slice]) == model_table
    navigation['render'] = dict(frame=177, additional_inputs=[
        dict(first_frame=169, last_frame=176, port=0xBFFE, active_low_mask=2),
        dict(first_frame=169, last_frame=176, port=0xFEFE, active_low_mask=4)],
        inserted_records=render_insertions, queue_nodes=render_nodes, reads=render_events, decisions=render_decisions,
        copied_packet_bytes=64, packet_matches_original_bank4=True, model_address=0xC000,
        raster_changed_bytes=raster_changes, model_table_preserved=True)

    if stop_after_navigation:
        keys.station_record_origin = record_origin
        keys.station_slot_history = slot_history
        keys.earlier_slot_parameter_writes = prior_parameter_writes
        keys.station_slot_field_events = slot_events
        return keys

    frame = idle[0]['frame']
    for values in (None, (112, 0, 34), (0, 0, 34)):
        phase = 'original_replay' if values is None else 'prepared_vector'
        restore(checkpoint)
        gate_rows.clear()
        entries.clear()
        templates.clear()
        created.clear()
        if values is not None:
            for address, value in zip(VECTOR, values, strict=True):
                put(memory, address, value.to_bytes(2, 'little'))
        cpu.run(ALTERNATE_GATE, FRAME, interrupts=True)
        assert memory.o7ffd == 16 and registers[SP] == 0xBFFC
        assert bytes(model_table_ram[table_slice]) == model_table
        assert len(gate_rows) == 1
        if values is None:
            assert snapshot() == checkpoint_frame_end
        if values != (0, 0, 34):
            assert not entries and not templates and not created
        else:
            assert entries == [frame] and templates == [0x784F] and len(created) == 1
            address, selector = created[0]
            assert selector == memory[address + 6] == 0 and memory[address + 0x12] == 0x12

    return dict(idle_complete_frames=256, idle_gate_visits=idle,
                idle_other_class_selection_visits=idle_other_selection, idle_template_entries=0,
                straight_boost=boost,
                natural_navigation=navigation,
                replayed_frame=frame, unmodified_replay_matches_all_ram_and_registers=True,
                rejected_vector=[112, 0, 34], accepted_vector=[0, 0, 34], created_record=address,
                created_class=0x12, created_selector=selector, template_pointer=0x784F,
                written_vector_words=list(VECTOR), model_table_preserved=True,
                terminator_checks=terminator_checks)


def dock_from_navigation(cpu, keys, ports, basic, dos, set_rom, *, expected_saved_neighbors=(100, 0, 3, 0)):
    memory, registers = cpu.memory, cpu.registers
    frame = 177
    boundary, dispatches = [], []
    record = 0xA100
    assert (registers[PC], registers[SP], memory.o7ffd) == (FRAME, 0xBFFC, 16)
    assert signed_components(memory, WORK_VECTOR, 3) == (18873, -7500, -13998)
    station_render = []
    station_node = None
    preparing_record = None
    render_sample = None
    raster_before = None
    face_reads = []
    tracked_face = None
    material_writes = []
    linear_raster = memory.banks[2]
    object_bank = memory.banks[4]
    original_models = payload(24)
    original_pointers = bytes(memory[MODEL_POINTERS.start:MODEL_POINTERS.stop])
    station_models = {0xC000: (0x9E00, 0x40, 'KN01pol1'), 0xC040: (0x9E02, 0x65, 'Kd1')}

    def trace_render(pc):
        nonlocal station_node, preparing_record, render_sample, raster_before, tracked_face
        if pc == 0xA9A5:
            assert memory.o7ffd == 0x14 and bytes(memory[pc:pc + 3]) == bytes.fromhex('32 9F C0')
            value = registers[A]
            assert value == object_bank[0x16CC] and value in (0x24, 0x44)
            material_writes.append(dict(frame=frame, previous=object_bank[0x9F], value=value))
        elif pc == 0xE020:
            station_node = None
            preparing_record = None
        elif pc == 0xE1B2:
            preparing_record = registers[SP] - 0x1A
        elif pc == 0xE486 and preparing_record == record:
            # ADD A, FActionRenderNode ещё не исполнена, A содержит начало нового узла.
            station_node = 0x8F00 + registers[A]
            assert registers[H] * 256 + registers[L] == station_node
        elif pc == 0xE4B1:
            node = registers[H] * 256 + registers[L]
            render_sample = dict(frame=frame, node=node) if node == station_node else None
        elif render_sample is not None:
            if pc == 0xE4DB:
                raster_before = bytes(linear_raster[:0xC00])
            elif pc == 0xAAE4:
                render_sample['pointer'] = registers[H] * 256 + registers[L]
            elif pc == 0xAAF0:
                assert memory.o7ffd == 0x14
                render_sample['source'] = registers[H] * 256 + registers[L]
            elif pc in (0xE4F4, 0xE4FA):
                render_sample['draw_call'] = pc
                source = render_sample['source']
                pointer, model_length, model = station_models[source]
                assert render_sample['pointer'] == pointer
                stream_offset = source - 0xC000
                original_packet = original_models[stream_offset:stream_offset + model_length]
                active_packet = bytes(object_bank[stream_offset:stream_offset + model_length])
                assert bytes(memory[0x9F1C:0x9F1C + model_length]) == active_packet
                differences = [dict(address=source + offset, disk=disk, bank=active)
                    for offset, (disk, active) in enumerate(zip(original_packet, active_packet, strict=True))
                    if disk != active]
                render_sample.update(model=model, copied_bytes=model_length, differences_from_disk=differences)
            elif pc in (0xDBBD, 0xDD23):
                tracked_face = None
                if render_sample.get('source') == 0xC040 and registers[H] * 256 + registers[L] == 0x9F7B:
                    assert memory.o7ffd == 0x10
                    writer = material_writes[-1]
                    header = linear_raster[0x1F7B]
                    assert writer['frame'] < frame and header == writer['value']
                    tracked_face = dict(frame=frame, pc=pc, header=header, writer_frame=writer['frame'])
                    face_reads.append(tracked_face)
            elif pc in (0xDBE2, 0xDD3E) and tracked_face is not None:
                mode = registers[A]
                assert mode == (tracked_face['header'] >> 4) & 7
                tracked_face.update(mode=mode, mode_writer=pc)
            elif pc == 0xD551 and tracked_face is not None:
                assert memory.o7ffd == 0x10 and memory[0xD560] == tracked_face['mode']
                tracked_face['fill_entry'] = pc
            elif pc == 0xE4FD:
                assert raster_before is not None
                render_sample['changed_bytes'] = sum(old != new for old, new in
                    zip(raster_before, linear_raster[:0xC00], strict=True))
                station_render.append(render_sample)
                render_sample = None
                raster_before = None
                tracked_face = None

    def trace(pc):
        if pc == 0x6CE4:
            raise ReachedStationTransfer
        assert pc != 0xE51F, 'Штатная стыковка не проходит через дополнительный вход'
        if registers[xH] * 256 + registers[xL] != record:
            return
        if pc == 0xE1D1:
            boundary.append(dict(frame=frame, bound=registers[H]*256 + registers[L],
                inputs=signed_components(memory, (0xAF48, 0xAF56, 0xAF69), 2)))
        else:
            dispatches.append(dict(frame=frame, SP=registers[SP],
                class_code=linear_raster[record - 0x8000 + 0x12],
                reuse_byte=linear_raster[record - 0x8000 + 0x18]))

    turns = ({0xBFFE:0xFD}, {0xBFFE:0xFB}, {0xFDFE:0xFD}, {0xBFFE:0xFB}, {0xFDFE:0xFD}, {})
    inputs = []
    clip_state_frames = []
    clip_state_addresses = (0xCF03, 0xCF07)

    def drive(rows, frames, *, boost=False):
        nonlocal frame
        keys.rows, keys.boost_pressed = rows, boost
        first_frame = frame + 1
        try:
            for _ in range(frames):
                frame += 1
                cpu.run(FRAME, FRAME, interrupts=True)
                assert (registers[SP], memory.o7ffd) == (0xBFFC, 16)
                clip_state_frames.append(dict(frame=frame, values=[memory.banks[0][address - 0xC000]
                                                                  for address in clip_state_addresses]))
        finally:
            inputs.append(dict(first_frame=first_frame, last_frame=frame, rows=rows, boost=boost))

    original_opcodes = cpu.opcodes.copy()
    observe_sites(cpu, (0xE1D1, 0xE506, 0xE51F, 0x6CE4), trace)
    observe_sites(cpu, (0xA9A5, 0xE020, 0xE1B2, 0xE486, 0xE4B1, 0xE4DB, 0xAAE4, 0xAAF0,
                        0xE4F4, 0xE4FA, 0xDBBD, 0xDD23, 0xDBE2, 0xDD3E, 0xD551, 0xE4FD), trace_render)
    flight_neighbors = tuple(0x9BBD + offset for offset in SAVED_NEIGHBOR_OFFSETS)
    buffer_neighbors = tuple(0x4000 + offset for offset in SAVED_NEIGHBOR_OFFSETS)
    station_neighbors = tuple(0x983B + offset for offset in SAVED_NEIGHBOR_OFFSETS)
    flight_watched = (*NEWS_ORDER_FLIGHT, *flight_neighbors)
    station_watched = (*NEWS_ORDER_STATION, *station_neighbors)
    buffer_watched = (*NEWS_ORDER_BUFFER, *buffer_neighbors)
    queue_pool = set(range(0x8F00, 0x8FFC))
    queue_skipped = {0x8F00 + 14 * node + offset for node in range(18) for offset in (1, 2)}
    object_fields = {0xA100 + 64 * index + offset: name for index in range(26)
                     for offset, name in ((0x0C, 'LinkFlags'), (0x11, 'Unknown11'), (0x18, 'ReuseByte'))}
    object_fields.update(dict.fromkeys(RECORD_TAIL_BYTES, 'RecordTail'))
    field_addresses = queue_pool | set(object_fields) | set(range(0x9B98, 0x9BA1)) | {0x9B8D}
    field_watch = {address + alias: 2 for address in field_addresses for alias in (0, 0x4000)}
    # По CF03/CF07 здесь наблюдается рабочая таблица ACTION банка 0.
    # Фиксированная копия очереди 8F03/8F07 остаётся в наблюдении банка 2.
    clip_watch = dict.fromkeys(clip_state_addresses, 0)
    inhibit_address = 0xE507
    inhibit_before = memory.banks[0][inhibit_address - 0xC000]
    for address in clip_watch:
        del field_watch[address]
    active_watch = field_watch | {address + alias: 2 for address in flight_watched for alias in (0, 0x4000)}
    active_watch.update(clip_watch)
    active_watch[inhibit_address] = 0
    initial_fields = {address: linear_raster[address - 0x8000] for address in field_addresses}
    try:
        with watch_addresses(cpu, active_watch, active_watch) as approaching:
            for rows in turns:
                drive(rows, 4)
                drive({}, 4)
            drive({}, 4, boost=True)
            drive({0xFEFE:0xFB}, 1, boost=True)
            drive({}, 12, boost=True)
            drive({}, 4)
    except ReachedStationTransfer:
        pass
    finally:
        cpu.opcodes[:] = original_opcodes
    assert (frame, registers[PC]) == (246, 0x6CE4), (frame, hex(registers[PC]), boundary[-4:])
    assert boundary[-1] == dict(frame=246, bound=218, inputs=(59, 32, -111))
    assert len(dispatches) == 1 and dispatches[-1]['frame'] == frame and dispatches[-1]['SP'] == 0xBFF4
    assert (dispatches[-1]['class_code'], dispatches[-1]['reuse_byte']) == (0x12, 0x10)
    assert registers[IXh] * 256 + registers[IXl] == record
    assert [sample['frame'] for sample in station_render] == list(range(178, 246))
    assert [(sample['source'], sample['draw_call']) for sample in station_render] == (
        [(0xC000, 0xE4F4)] * 61 + [(0xC040, 0xE4F4)] * 5 + [(0xC040, 0xE4FA)] * 2)
    assert [station_render[index]['changed_bytes'] for index in (0, 61, 66, 67)] == [1, 23, 2951, 3040]
    assert [sample['frame'] for sample in station_render if sample['differences_from_disk']] == [240, 242, 244]
    for sample in station_render:
        if sample['differences_from_disk']:
            assert sample['differences_from_disk'] == [dict(address=0xC09F, disk=0x24, bank=0x44)]
    assert [item['frame'] for item in face_reads] == list(range(239, 246))
    assert [item['writer_frame'] for item in face_reads] == list(range(238, 245))
    assert [item.get('mode') for item in face_reads] == [2, 4, 2, 4, 2, 4, None]
    assert [item.get('fill_entry') for item in face_reads] == [0xD551] * 6 + [None]
    assert bytes(memory[MODEL_POINTERS.start:MODEL_POINTERS.stop]) == original_pointers
    assert all((address & 0xBFFF) not in flight_watched for _, address, _ in approaching)
    inhibit_accesses = Counter((operation, pc) for operation, address, pc in approaching if address == inhibit_address)
    assert inhibit_before == memory.banks[0][inhibit_address - 0xC000] == 0
    assert inhibit_accesses == {('read', 0xA898): 68, ('read', 0xE506): 1}, inhibit_accesses
    field_hits = Counter((operation, address, pc) for operation, address, pc in approaching if address in field_watch)
    clip_hits = Counter((operation, address, pc) for operation, address, pc in approaching if address in clip_watch)
    assert len(clip_state_frames) == 68
    corner_frames = [(state['frame'], state['values'][1]) for state in clip_state_frames if state['values'][1]]
    assert corner_frames == [(number, 8) for number in range(194, 244)] + [(244, 2)]
    assert all(state['values'][0] == 0 for state in clip_state_frames)
    assert clip_hits['write', 0xCF03, 0xC001] == clip_hits['write', 0xCF07, 0xC007] > 0
    action = payload(17)
    corner_bits = (0x46, 0x4E, 0x56, 0x5E)
    corner_sets = (0xC6, 0xCE, 0xD6, 0xDE)
    for operation, address, pc in clip_hits:
        offset = pc - 0x6000
        if (address, operation) == (0xCF03, 'read'):
            assert action[offset:offset + 3] == bytes.fromhex('3A 03 CF')
        elif pc in (0xC001, 0xC007):
            assert operation == 'write' and action[offset:offset + 3] == bytes((0x32, address & 255, 0xCF))
        else:
            allowed = corner_sets if operation == 'write' else corner_bits + corner_sets
            assert address == 0xCF07 and action[offset] == 0xCB and action[offset + 1] in allowed
    # Сводим оба отображения одного физического банка, оставляя исходный адрес в отчёте.
    def field_activity(addresses):
        return [dict(operation=operation, address=address, pc=pc, count=count)
                for (operation, address, pc), count in sorted(field_hits.items()) if (address & 0xBFFF) in addresses]

    queue_accesses = field_activity(queue_pool)
    assert {access['operation'] for access in queue_accesses} == {'read', 'write'}
    assert not field_activity(queue_skipped)
    stable_fields = queue_skipped | set(RECORD_TAIL_BYTES) | set(range(0x9B98, 0x9BA1))
    assert not field_activity(stable_fields)
    assert all(linear_raster[address - 0x8000] == initial_fields[address] for address in stable_fields)
    field_groups = {name: field_activity({address for address, field in object_fields.items() if field == name})
                    for name in ('LinkFlags', 'Unknown11', 'ReuseByte')}
    station_field_accesses = {object_fields[address]: field_activity({address})
                              for address in (record + 0x0C, record + 0x11, record + 0x18)}
    assert not station_field_accesses['Unknown11'] and not station_field_accesses['ReuseByte']
    assert {(item['operation'], item['pc'], item['count']) for item in station_field_accesses['LinkFlags']} == {
        ('read', 0xF759, 68), ('write', 0xF843, 68)}
    fixed_fields = dict(bank=2, first_frame=178, last_frame=246, interrupted_at_transfer=True,
        upper_mirror_monitored=True, upper_mirror_on_bank0_watch=list(clip_state_addresses),
        queue_accesses=queue_accesses, skipped_queue_addresses=sorted(queue_skipped),
        action_record_accesses=field_groups, station_record_accesses=station_field_accesses,
        record_tail_bytes_unchanged=len(RECORD_TAIL_BYTES),
        eye_state_bytes_unchanged=9, render_header_accesses=field_activity({0x9B8D}),
        observer_controls=observer_controls(basic, field_watch))
    flight_context = bytearray(memory[0x9BBD:0x9DBD])
    flight_context[2], flight_context[3] = flight_context[3], flight_context[2]

    save_watch = dict.fromkeys(flight_watched, 2) | dict.fromkeys(buffer_watched, 5)
    with watch_addresses(cpu, save_watch, save_watch) as saving:
        cpu.run(0x6CE4, 0xDCE3)
        assert memory.o7ffd == 0x11 and registers[SP] == dispatches[-1]['SP']
        cpu.run(0xDCE3, 0x4200)
    assert registers[SP] == 0x5FFF and bytes(memory[0x4000:0x4200]) == flight_context
    assert bytes(memory[0x4200:0x4300]) == bytes(memory.banks[1][0x1D23:0x1E23])
    assert saving == [event for source, target in zip(flight_watched, buffer_watched, strict=True)
                      for event in (('read', source, 0xDD09), ('write', target, 0xDD09))]

    cpu.set_tracer(ports)
    start = len(ports.attempts)
    restore_watch = dict.fromkeys(buffer_watched, 5) | dict.fromkeys(station_watched, 2)
    with watch_addresses(cpu, restore_watch, restore_watch) as restoring:
        visits, _ = run_with_rom(cpu, basic, dos, set_rom, 0x6300, step_limit=5_500_000)
    assert visits and bytes(memory[0x983B:0x9A1C]) == flight_context[:481]
    assert bytes(memory[0x9A1C:0x9A3B]) == payload(4)[0x3A1C:0x3A3B]
    assert restoring == ([('write', target, 0x3FEC) for target in station_watched]
                         + [event for source, target in zip(buffer_watched, station_watched, strict=True)
                            for event in (('read', source, 0x4229), ('write', target, 0x4229))])
    set_rom(basic)
    with watch_addresses(cpu, station_watched, 2) as station_init:
        run_with_rom(cpu, basic, dos, set_rom, 0x9A59, step_limit=5_500_000)
    inbound = [(track, sector) for track, sector in ports.attempts[start:] if track]
    file_reads = (file_sectors(4) + file_sectors(5)[:1]
                  + [sector for slot, *_ in STATION_CALLS for sector in file_sectors(slot)])
    assert inbound[:len(file_reads)] == file_reads
    backdrop = inbound[len(file_reads):]
    backdrop_file = file_sectors(9)
    assert backdrop and backdrop[0] in backdrop_file
    offset = backdrop_file.index(backdrop[0])
    assert backdrop == backdrop_file[offset:offset+len(backdrop)]
    lang = payload(5)
    assert lang[0x0DE:0x0E4] == bytes.fromhex('CD 6F C8 32 50 98')
    assert lang[0x86F] == 0x29 and lang[0x8D2] == 0x1A
    tonnage_entries = []
    original_add = cpu.opcodes[0x29]

    def trace_tonnage():
        if registers[PC] == 0xC86F and memory.o7ffd & 7 == 6:
            stack = registers[SP]
            tonnage_entries.append(dict(event_code=memory[0x983A],
                return_address=int.from_bytes(memory[stack:stack+2], 'little')))
        original_add()

    cpu.opcodes[0x29] = trace_tonnage
    try:
        with watch_addresses(cpu, station_watched, 2) as station_first_frame:
            cpu.run(0x9A59, 0x9A81, interrupts=True)
    finally:
        cpu.opcodes[0x29] = original_add
    assert (registers[PC], registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 16)
    transferred_records = flight_context[0x84:0xCB]
    records_at_station = bytes(memory[NEWS_ORDER_STATION.start:NEWS_ORDER_STATION.stop])
    assert records_at_station == transferred_records and not station_init
    assert tonnage_entries == [dict(event_code=0x0F, return_address=0xC0E1)]
    assert station_first_frame == [('read', address, 0xC8D2) for address in range(0x98F6, 0x9904)]
    saved_neighbors = []
    for offset, flight, buffer, station in zip(SAVED_NEIGHBOR_OFFSETS, flight_neighbors,
                                               buffer_neighbors, station_neighbors, strict=True):
        assert memory[station] == flight_context[offset]
        saved_neighbors.append(dict(offset=offset, flight_address=flight, buffer_address=buffer,
            station_address=station, disk_station_value=payload(4)[station - 0x6000],
            restored_value=memory[station],
            preparation_accesses=[item for item in saving if item[1] in (flight, buffer)],
            restore_accesses=[item for item in restoring if item[1] in (buffer, station)]))
    assert tuple(row['restored_value'] for row in saved_neighbors) == expected_saved_neighbors
    all_controls = observer_controls(basic, save_watch | restore_watch)
    news_order_controls = observer_controls(basic, dict.fromkeys(NEWS_ORDER_FLIGHT, 2) |
        dict.fromkeys(NEWS_ORDER_BUFFER, 5) | dict.fromkeys(NEWS_ORDER_STATION, 2))
    news_order = dict(bytes=71, flight_start=NEWS_ORDER_FLIGHT.start, buffer_start=NEWS_ORDER_BUFFER.start,
        station_start=NEWS_ORDER_STATION.start, restored_hex=records_at_station.hex(),
        preparation_LDIR=0xDD09, TRDOS_INI=0x3FEC, restore_LDIR=0x4229,
        approach_accesses=0,
        preparation_accesses=sum(item[1] in NEWS_ORDER_FLIGHT or item[1] in NEWS_ORDER_BUFFER for item in saving),
        restore_accesses=sum(item[1] in NEWS_ORDER_BUFFER or item[1] in NEWS_ORDER_STATION for item in restoring),
        station_initialization_accesses=0, station_first_frame=tonnage_entries[0] | dict(
            reads=[dict(address=address, PC=pc) for _, address, pc in station_first_frame],
            source_ACTION_addresses=list(range(0x9C78, 0x9C86)), used_tonnage=memory[0x9850]),
        observer_controls=news_order_controls)
    return dict(station_record=record, docking_frame=frame, inputs=inputs, station_render=station_render,
        model_pointer_table_preserved=True,
        station_record_origin=keys.station_record_origin, station_slot_history=keys.station_slot_history,
        earlier_slot_parameter_writes=keys.earlier_slot_parameter_writes,
        station_slot_field_events=keys.station_slot_field_events,
        close_record_inhibit=dict(address=inhibit_address, bank=0, value=inhibit_before,
            accesses=[dict(operation=operation, pc=pc, count=count)
                      for (operation, pc), count in sorted(inhibit_accesses.items())]),
        fixed_bank_field_coverage=fixed_fields,
        clip_working_fields=dict(bank=0, frame_boundaries=clip_state_frames, accesses=[
            dict(operation=operation, address=address, pc=pc, count=count)
            for (operation, address, pc), count in sorted(clip_hits.items())],
            observer_controls=observer_controls(basic, clip_watch)),
        kd1_material=dict(write_pc=0xA9A5, bank=4, address=0xC09F, copied_header=0x9F7B,
                          writes=material_writes, renderer_reads=face_reads),
        last_bounds=boundary[-4:], dispatch=dispatches[-1], transfer_address=0x6CE4,
        auxiliary_docking_entry_executed=False,
        loader_target=0xDCE3, relocated_loader=0x4200, station_boot=0x6300, first_station_frame=0x9A81,
        restored_flight_context_bytes=481, retained_disk_context_bytes=31,
        station_file_sectors=len(file_reads), backdrop_sectors=len(backdrop),
        station_slots=[4, *(slot for slot, *_ in STATION_CALLS)], backdrop_start=backdrop[0],
        news_and_order=news_order,
        adjacent_saved_bytes=dict(bytes=saved_neighbors, approach_accesses=0,
            station_initialization_accesses=0, station_first_frame_accesses=0,
            combined_observer_controls=all_controls),
        station_news_panel_after_docking=open_news_after_docking(cpu, ports),
        original_rom_service_visits=dict(visits), ports_only_after_frame_177=True,
        assembly_executed=False, native_execution=False)


def check_route(cpu, ports, basic, dos, set_rom, *, mark_context, symbols, dock=False):
    # Журнал исходного писателя охватывает вылет и повторную инициализацию ACTION.
    fixed_five = cpu.memory.banks[5]
    count_offset = WIDE_VECTOR_COUNT - 0x4000
    writer_offset = WIDE_VECTOR_COUNT_WRITER - 0xDADE
    code = bytes((0x32, WIDE_VECTOR_COUNT & 0xFF, WIDE_VECTOR_COUNT >> 8))
    assert payload(23)[writer_offset:writer_offset + 3] == code
    store = cpu.opcodes[code[0]]
    writer_events = []

    def store_with_count_trace():
        if cpu.registers[PC] != WIDE_VECTOR_COUNT_WRITER or cpu.memory.o7ffd & 7 != 1:
            store()
            return
        assert bytes(cpu.memory[WIDE_VECTOR_COUNT_WRITER:WIDE_VECTOR_COUNT_WRITER + 3]) == code
        prior, value = fixed_five[count_offset], cpu.registers[A]
        store()
        assert fixed_five[count_offset] == value and 0 <= value <= 6
        writer_events.append(dict(prior=prior, value=value, source_bank=1, pc=WIDE_VECTOR_COUNT_WRITER))

    cpu.opcodes[code[0]] = store_with_count_trace
    try:
        result = check_flight(cpu, ports, basic, dos, set_rom, mark_context=mark_context,
                              stock=(7, 0), symbols=symbols, coordinates=(250, 68), finish_first_frame=False)
    finally:
        cpu.opcodes[code[0]] = store
    assert result['selected_context'] == DESTINATION and result['measured_cost'] == 3
    assert result['accepted'] and result['final_stock'] == [1, 0]
    if dock:
        fields = {address + alias: 2 for address in (0xA10C, 0xA111, 0xA112, 0xA118) for alias in (0, 0x4000)}
        with watch_addresses(cpu, fields, fields) as accesses:
            keys = observe_flight(cpu, stop_after_navigation=True, station_slot_accesses=accesses)
        assert keys.station_slot_field_events
        docking = dock_from_navigation(cpu, keys, ports, basic, dos, set_rom)
        docking['station_slot_observer_controls'] = observer_controls(basic, fields)
        return dict(hyperjump=result, docking=docking)
    font, template = range(0xC600, 0xC870), range(0xDADE, 0xDB5D)
    watched_banks = dict.fromkeys(range(ACTION_TAIL, 0x10000), 0)
    watched_banks.update(dict.fromkeys((*font, *template), 1))
    watched_banks.update(dict.fromkeys(MODEL_POINTERS, MODEL_POINTERS_BANK))
    news_orders = range(0x9C41, 0x9C88)
    watched_banks.update(dict.fromkeys(news_orders, 2))
    player_panel = range(0xA78C, 0xA795)
    watched_banks.update(dict.fromkeys(player_panel, 2))
    assert len(RECORD_TAIL_BYTES) == 650 and not watched_banks.keys() & set(RECORD_TAIL_BYTES)
    record_tail_banks = dict.fromkeys(RECORD_TAIL_BYTES, 2)
    watched_banks.update(record_tail_banks)
    record_tail_controls = observer_controls(basic, record_tail_banks)
    template_ends = {symbols[f'ActionSpawnTemplates.End{index:02}']:index for index in range(16)}
    assert len(template_ends)==16 and all(0x4000<=address<0x7FFF for address in template_ends)
    template_end_bytes = {address+offset for address in template_ends for offset in (0,1)}
    watched_banks.update(dict.fromkeys(template_end_bytes,5))
    end_controls = observer_controls(basic,dict.fromkeys(template_end_bytes,5))
    watched_banks[WIDE_VECTOR_COUNT] = 5
    count_controls = observer_controls(basic, {WIDE_VECTOR_COUNT: 5})
    action_bytes = payload(17)
    count_after_reload = fixed_five[count_offset]
    count_on_disk = action_bytes[WIDE_VECTOR_COUNT - 0x6000 + 0x23D]
    assert count_on_disk == 0 and count_after_reload == 4
    assert [(event['prior'], event['value']) for event in writer_events] == [(0, 1), (0, 4)], writer_events
    for address in template_ends:
        ram_offset = address-0x4000
        disk_offset = address-0x6000+0x23D
        assert action_bytes[disk_offset:disk_offset+2] == bytes((0xFF,0x80))
        assert bytes(fixed_five[ram_offset:ram_offset+2]) == bytes((0xFF,0x80))
    fixed_bank = cpu.memory.banks[2]
    record_slice = slice(news_orders.start - 0x8000, news_orders.stop - 0x8000)
    panel_slice = slice(player_panel.start - 0x8000, player_panel.stop - 0x8000)
    saved_records = bytes(fixed_bank[record_slice])
    panel_after_reload = bytes(fixed_bank[panel_slice])
    original_action_tail = bytes(action_bytes[address - 0x6000] for address in RECORD_TAIL_BYTES)
    tail_after_reload = bytes(fixed_bank[address - 0x8000] for address in RECORD_TAIL_BYTES)
    assert tail_after_reload == original_action_tail == bytes(650)
    assert saved_records == payload(4)[0x38BF:0x3906]
    assert bytes(cpu.memory.banks[1][0x600:0x870]) == payload(22)[0x600:0x870]
    assert bytes(cpu.memory.banks[1][0x1ADE:0x1B5D]) == payload(23)[:127]
    with watch_addresses(cpu, watched_banks, watched_banks) as accesses:
        scheduler = observe_flight(cpu)
    count_accesses = Counter((kind, pc) for kind, address, pc in accesses if address == WIDE_VECTOR_COUNT)
    expected_count_reads = {0x688A: 500, 0x69BE: 500, 0x6A21: 500, 0x6B21: 500, 0x7DB2: 3, 0x7EA1: 5}
    assert count_accesses == {('read', pc): count for pc, count in expected_count_reads.items()}, count_accesses
    for pc in expected_count_reads:
        raw = bytes((0x3E, 0x00)) if pc == WIDE_VECTOR_COUNT - 1 else bytes((0x3A, *code[1:]))
        disk_offset = pc - 0x6000 + 0x23D
        assert action_bytes[disk_offset:disk_offset + len(raw)] == raw, hex(pc)
    assert fixed_five[count_offset] == count_after_reload
    wide_count = dict(bank=5, address=WIDE_VECTOR_COUNT, original_file_value=count_on_disk,
                      value_after_reload=count_after_reload, writes=0, observer_controls=count_controls,
                      writer_at_initial_departure_and_reload=writer_events,
                      reads=[dict(pc=pc, count=count) for (_, pc), count in sorted(count_accesses.items())])
    tail_accesses = [(kind, address, pc) for kind, address, pc in accesses if address in record_tail_banks]
    assert not tail_accesses, tail_accesses[:20]
    assert bytes(fixed_bank[address - 0x8000] for address in RECORD_TAIL_BYTES) == tail_after_reload
    object_tails = dict(bank=2, first_record=0xA100, record_count=26, record_size=0x40,
                        first_tail_offset=0x27, tail_size=0x19, monitored_bytes=650,
                        initial_bytes_match_original_ACTION=True, final_bytes_equal_initial=True,
                        reads=0, writes=0, observer_controls=record_tail_controls,
                        includes_model_checkpoint_restores=True)
    end_accesses = Counter((kind,address,pc) for kind,address,pc in accesses if address in template_end_bytes)
    assert end_accesses and all(kind=='read' and address-1 in template_ends and pc==TEMPLATE_END_CHECK
                                for kind,address,pc in end_accesses), end_accesses
    assert scheduler['terminator_checks'] == [
        dict(phase='navigation',frame=168,IX=0x7857),
        dict(phase='prepared_vector',frame=24,IX=0x7857),
    ]
    for address in template_ends:
        ram_offset = address-0x4000
        assert bytes(fixed_five[ram_offset:ram_offset+2]) == bytes((0xFF,0x80))
    terminal_pairs = dict(physical_bank=5, addresses_to_template_index=template_ends,
        initial_and_final_pairs_match_original_ACTION=True, observer_controls=end_controls,
        high_byte_reads=[dict(address=address,PC=pc,count=count,template_index=template_ends[address-1])
                         for (_,address,pc),count in sorted(end_accesses.items())],
        low_byte_reads=0, writes=0, includes_three_repeated_scheduler_gate_checks=True)
    panel_accesses = Counter((address, kind, pc) for kind, address, pc in accesses if address in player_panel)
    # Проверяем границы результата на соседних событиях, скорости и защите.
    assert panel_accesses[0xA78C, 'read', 0xA8EB] == 500
    assert panel_accesses[0xA794, 'read', 0xA96E] == 150
    assert {address for address, _, _ in panel_accesses} == {0xA78C, 0xA78F, 0xA790, 0xA794}
    assert {address for address, kind, _ in panel_accesses if kind == 'write'} == {0xA78F, 0xA790}
    assert bytes(fixed_bank[panel_slice]) == panel_after_reload
    panel = dict(bank=2, start=player_panel.start, end_exclusive=player_panel.stop,
                 initial_bytes=panel_after_reload.hex(), final_bytes=bytes(fixed_bank[panel_slice]).hex(),
                 sites=[dict(address=f'{address:04X}', operation=kind, pc=f'{pc:04X}', count=count)
                        for (address, kind, pc), count in sorted(panel_accesses.items())])
    record_accesses = [(kind, address, pc) for kind, address, pc in accesses if address in news_orders]
    assert not record_accesses and bytes(fixed_bank[record_slice]) == saved_records
    post_reload_records = dict(bank=2, start=news_orders.start, end_exclusive=news_orders.stop,
        observed_accesses=record_accesses, bytes_after_reload_hex=saved_records.hex(),
        matches_original_station_context=True, snapshots_match=True)
    pointer_accesses = [(kind, address, pc) for kind, address, pc in accesses if address in MODEL_POINTERS]
    assert pointer_accesses, 'Нет контрольного чтения первой страницы'
    assert all(kind == 'read' and address < 0x9F00 for kind, address, _ in pointer_accesses)
    pointer_read_sites = Counter(pc for _, _, pc in pointer_accesses)
    pointers = dict(start=MODEL_POINTERS.start, end_exclusive=MODEL_POINTERS.stop,
                    bank=MODEL_POINTERS_BANK, source_bytes_match_after_reload=True,
                    reads_from_primary_page=len(pointer_accesses), reads_from_tail_words=0,
                    writes=0, read_sites=[dict(pc=pc, count=count)
                                          for pc, count in sorted(pointer_read_sites.items())])
    bank1_accesses = [(kind, address, pc) for kind, address, pc in accesses if watched_banks[address] == 1]
    accesses = [(kind, address, pc) for kind, address, pc in accesses if watched_banks[address] == 0]
    assert {address for _, address, _ in accesses} == {0xFFDE, 0xFFDF}
    assert {pc for kind, _, pc in accesses if kind == 'write'} == {0xD273, 0xD3AE}
    assert {pc for kind, _, pc in accesses if kind == 'read'} == {
        0xD2F6, 0xD313, 0xD324, 0xD383, 0xD3A2, 0xD435, 0xD451, 0xD461, 0xD4BF, 0xD4FE}
    assert set(accesses[:2]) == {('write', 0xFFDE, accesses[0][2]), ('write', 0xFFDF, accesses[0][2])}
    word_operations = Counter(kind for kind, address, _ in accesses if address == 0xFFDE)
    assert word_operations == {'read': 2420, 'write': 2420}
    counts = Counter((kind, pc) for kind, _, pc in accesses)
    tail = dict(bank=0, start=ACTION_TAIL, end_exclusive=0x10000,
                accessed_addresses=[0xFFDE, 0xFFDF],
                word_operations=dict(word_operations),
                sites=[dict(operation=kind, pc=pc, count=count)
                       for (kind, pc), count in sorted(counts.items())],
                first_access_writes_both_bytes=True)
    assert all(kind == 'read' and address in font for kind, address, _ in bank1_accesses)
    assert all(address != pc for _, address, pc in bank1_accesses)
    assert bytes(cpu.memory.banks[1][0x600:0x870]) == payload(22)[0x600:0x870]
    assert bytes(cpu.memory.banks[1][0x1ADE:0x1B5D]) == payload(23)[:127]
    legacy_counts = Counter(pc for _, _, pc in bank1_accesses)
    assert legacy_counts == {
        **dict.fromkeys((0xF00A, 0xF018, 0xF026, 0xF034, 0xF042, 0xF050), 114),
        **dict.fromkeys((0xF05D, 0xF067, 0xF071, 0xF07B, 0xF085, 0xF08F), 73)}
    legacy = dict(bank=1, font_start=font.start, font_end_exclusive=font.stop,
                  template_start=template.start, template_end_exclusive=template.stop,
                  writes=0, instruction_fetches=0, font_bytes_match_disk=True, template_bytes_match_disk=True,
                  font_read_sites=[dict(pc=pc, count=count) for pc, count in sorted(legacy_counts.items())])
    return dict(hyperjump=result, scheduler=scheduler, bank0_tail_after_hyperjump=tail,
                bank1_legacy_inputs_after_hyperjump=legacy, model_pointer_accesses=pointers,
                news_order_after_hyperjump=post_reload_records, player_panel_after_hyperjump=panel,
                template_ends_after_hyperjump=terminal_pairs, object_record_tails_after_hyperjump=object_tails,
                wide_vector_count_after_hyperjump=wide_count)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dos_rom', type=Path)
    parser.add_argument('--dock', action='store_true')
    args = parser.parse_args()
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = args.dos_rom.read_bytes()
    symbols = json.loads((ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes())
    result = check_intro_transition(basic, dos, 0, mark_context=False,
                                    flight_check=partial(check_route, symbols=symbols, dock=args.dock))
    if args.dock:
        report = dict(passed=True, disk_sha256=sha256(DISK).hexdigest(), dos_rom_sha256=sha256(dos).hexdigest(),
                      **result['flight_transition'], trdos_substituted=False)
        (ROOT / 'Tools/Disasm/Reports/ActionReachedStationDockingVerification.json').write_text(
            json.dumps(report, indent=2) + '\n', encoding='utf-8')
        print('Подтверждена стыковка с ST16k на кадре 246 и повторный вход в интерфейс станции.')
        return
    report = dict(passed=True, disk_sha256=sha256(DISK).hexdigest(), dos_rom_sha256=sha256(dos).hexdigest(),
                  **result['flight_transition'], actual_purchase_and_map_selection=True,
                  trdos_substituted=False, irq_executed_during_idle_frames=True,
                  natural_navigation_to_spawn_gate_proved=True, native_execution=False, assembly_executed=False)
    (ROOT / 'Tools/Disasm/Reports/ActionStationTemplateFlightVerification.json').write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print('Проверены гиперпереход, генерация ST16k на кадре 168 и чтение KN01pol1 на кадре 177.')


if __name__ == '__main__':
    main()
