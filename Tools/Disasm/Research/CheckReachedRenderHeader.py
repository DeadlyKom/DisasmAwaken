"""Наблюдение заголовка MODE после гиперперехода и при появлении ST16k.

Документация: ../../../Docs/ActionRenderHeaderPhysicalData.md#заголовок-в-достигнутом-полёте
"""
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json

from CheckActionStationTemplateFlight import DESTINATION, FRAME, FlightKeys, observe_flight, observe_sites
from CheckBootBankFileReads import check_intro_transition, watch_addresses
from CheckPurchasedHyperJump import QUEUE_END, QUEUE_ROW_BYTES, QUEUE_START, check_flight
from CheckStationFlightCycle import DISK, ROOT, payload
from CheckStationMapStackOrigin import observer_controls
from skoolkit.simutils import A, D, E, H, IFF, IXh, IXl, IYh, IYl, L, PC, SP


MODE, MODEL = 0x9B8D, 0x9B8E
PHASE0, PHASE2 = 0x9B12, 0x9B14
PRODUCER, QUEUE_RESTORE = 0xE142, 0xE4BB
QUEUE_HEADER_PUSH = 0xE4A2
POLYGON_STACK_ENTER, POLYGON_STACK_LEAVE = 0xD5C3, 0xD263
WIDE_PROJECT, WIDE_VISIT, WIDE_PUBLISH, WIDE_RETURN = 0x6B16, 0x6B3C, 0x6B52, 0x6B6A
CLIP_CORNER_FIELDS = (0xCF03, 0xCF07)
RADAR_MASKS = range(0xE68D, 0xE6BD)
EYE_STATE = range(0x9B98, 0x9BA1)
EYE_ALIASES = range(0xDB98, 0xDBA1)
WIDE_COUNT = 0x688B
LOCAL_PHASE_ENTRY, LOCAL_PHASE_JUMP = 0xF6CD, 0xF6E9
SEGMENTS = (('idle', 256), ('straight_boost', 64), ('navigation', 177))


def inspect():
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    symbols = json.loads((ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes())
    source_map = (ROOT / 'Tools/Disasm/Reports/SourceMap.json').read_bytes()
    action = payload(17)
    for pc, raw in ((PRODUCER, '328d9b'), (QUEUE_RESTORE, '228d9b'), (QUEUE_HEADER_PUSH, 'e5')):
        encoded = bytes.fromhex(raw)
        assert action[pc - 0x6000:pc - 0x6000 + len(encoded)] == encoded
    queue_addresses = (*range(QUEUE_START, QUEUE_END), *range(QUEUE_START + 0x4000, QUEUE_END + 0x4000))
    queue_skipped = {address for address in queue_addresses
                     if ((address & 0xBFFF) - QUEUE_START) % QUEUE_ROW_BYTES in (1, 2)}
    clip_banks = dict.fromkeys(CLIP_CORNER_FIELDS, 0)
    radar_banks = dict.fromkeys(RADAR_MASKS, 1)
    tail_ranges = []
    for row in json.loads(source_map):
        if row['slot'] != 17 or row['kind'] != 'unclassified':
            continue
        offset, length = row['offset'], row['length']
        raw = (ROOT / row['path']).read_bytes()
        assert raw == action[offset:offset + length] == bytes(length) and sha256(raw).hexdigest() == row['sha256']
        assert 0xC000 <= 0x6000 + offset < 0x6000 + offset + length <= 0x10000
        tail_ranges.append((0x6000 + offset, 0x6000 + offset + length, raw))
    tail_banks = dict.fromkeys((address for start, end, _ in tail_ranges for address in range(start, end)), 0)
    eye_banks = dict.fromkeys((*EYE_STATE, *EYE_ALIASES), 2)
    count_bank = {WIDE_COUNT: 5}
    extra_banks = clip_banks | radar_banks | tail_banks | eye_banks | count_bank
    watched = dict.fromkeys((MODE, MODEL, *queue_addresses), 2) | extra_banks
    controls = observer_controls(basic, dict.fromkeys({MODE, MODEL} | queue_skipped, 2) | extra_banks)

    def trace(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context):
        boot = check_flight(cpu, ports, basic_rom, dos_rom, set_rom, mark_context=mark_context,
                            stock=(7, 0), symbols=symbols, coordinates=(250, 68), finish_first_frame=False)
        assert boot['selected_context'] == DESTINATION and boot['accepted']
        memory = cpu.memory
        bank = memory.banks[2]
        frame = 0
        accesses_by_frame = []
        wide_counts_on_entry = Counter()
        stores = []
        header_snapshots = {}
        header_round_trips = []
        stack_windows = Counter()
        stack_active = False
        wide_projection = None
        wide_outcomes = Counter()
        clip_frame_values = Counter()
        clip_writes = []
        vectors_on_entry = bytes(memory[0x9B27:0x9B6F])
        radar_mask_slice = slice(RADAR_MASKS.start - 0xC000, RADAR_MASKS.stop - 0xC000)
        original_masks = payload(23)[RADAR_MASKS.start - 0xDADE:RADAR_MASKS.stop - 0xDADE]
        assert bytes(memory.banks[1][radar_mask_slice]) == original_masks
        local_phase_visits = Counter()
        local_phase_input = None
        original_run = cpu.run
        eye_disk_bytes = action[EYE_STATE.start - 0x6000:EYE_STATE.stop - 0x6000]
        eye_slice = slice(EYE_STATE.start - 0x8000, EYE_STATE.stop - 0x8000)

        def capture_frame(*args, **kwargs):
            nonlocal frame
            assert args == (FRAME, FRAME) and kwargs == {'interrupts': True}
            frame += 1
            assert bytes(bank[eye_slice]) == eye_disk_bytes
            wide_counts_on_entry[memory[WIDE_COUNT]] += 1
            assert all(bytes(memory.banks[0][start - 0xC000:end - 0xC000]) == raw for start, end, raw in tail_ranges)
            with watch_addresses(cpu, watched, watched) as accesses:
                original_run(*args, **kwargs)
            assert bytes(bank[eye_slice]) == eye_disk_bytes
            assert all(bytes(memory.banks[0][start - 0xC000:end - 0xC000]) == raw for start, end, raw in tail_ranges)
            assert not stack_active and wide_projection is None and local_phase_input is None
            assert not header_snapshots
            accesses_by_frame.append(Counter(accesses))
            clip_frame_values[tuple(memory.banks[0][address - 0xC000] for address in CLIP_CORNER_FIELDS)] += 1

        def store_probe(original, pc, opcode):
            def execute():
                if cpu.registers[PC] != pc or memory.o7ffd & 7:
                    return original()
                assert bytes(memory[pc:pc + 3]) == bytes([opcode, 0x8D, 0x9B])
                previous = bank[MODE - 0x8000]
                result = original()
                stored = bank[MODE - 0x8000]
                if opcode == 0x32:
                    phase0, phase2 = (bank[addr - 0x8000] for addr in (PHASE0, PHASE2))
                    assert stored == cpu.registers[A] == int(not (phase0 | phase2))
                    stores.append(dict(frame=frame, pc=pc, prior=previous, mode=stored,
                                       phase0=phase0, phase2=phase2))
                else:
                    model = bank[MODEL - 0x8000]
                    assert (stored, model) == (cpu.registers[L], cpu.registers[H])
                    # SP уже прошёл слово по смещениям 3 и 4 узла после POP HL.
                    node = cpu.registers[SP] - 5
                    assert header_snapshots.pop(node) == (stored, model)
                    header_round_trips.append(dict(frame=frame, node=node, mode=stored, model=model))
                    stores.append(dict(frame=frame, pc=pc, prior=previous, mode=stored, model=model))
                return result

            return execute

        def watch_header_push(original):
            def execute():
                if cpu.registers[PC] != QUEUE_HEADER_PUSH or memory.o7ffd & 7:
                    return original()
                assert memory.banks[0][QUEUE_HEADER_PUSH - 0xC000] == 0xE5
                before, sp = tuple(bank[MODE - 0x8000:MODEL - 0x8000 + 1]), cpu.registers[SP]
                assert before == (cpu.registers[L], cpu.registers[H])
                result = original()
                node = cpu.registers[SP] - 3
                assert cpu.registers[SP] == sp - 2
                assert QUEUE_START <= node < QUEUE_END and (node - QUEUE_START) % QUEUE_ROW_BYTES == 0
                assert tuple(bank[node - 0x8000 + 3:node - 0x8000 + 5]) == before
                assert node not in header_snapshots
                header_snapshots[node] = before
                return result
            return execute

        def watch_local_phase_base(original):
            def execute():
                nonlocal local_phase_input
                pc = cpu.registers[PC]
                if memory.o7ffd & 7 or pc not in (LOCAL_PHASE_ENTRY, LOCAL_PHASE_JUMP):
                    return original()
                if pc == LOCAL_PHASE_ENTRY:
                    ix = 256 * cpu.registers[IXh] + cpu.registers[IXl]
                    assert local_phase_input is None
                    assert 0xA100 <= ix < 0xA740 and (ix - 0xA100) % 0x40 == 0
                    assert bytes(memory.banks[0][pc - 0xC000:pc - 0xC000 + 3]) == b'\xDD\x34\x07'
                    assert bytes(bank[0x2740:0x2742]) == b'\x80\x80'
                    offset = ix - 0x8000
                    local_phase_input = (ix, bank[offset + 0x0A], bank[offset + 7], *bank[offset + 0x0D:offset + 0x11])
                else:
                    assert local_phase_input is not None
                    assert bytes(memory.banks[0][pc - 0xC000:pc - 0xC000 + 3]) == b'\xC3\x06\x6D'
                    ix, state, old_step, first, second, third, scale = local_phase_input
                    assert 256 * cpu.registers[IXh] + cpu.registers[IXl] == ix
                    assert bank[ix - 0x8000 + 7] == (old_step + 1) & 255
                    assert tuple(bank[address - 0x8000] for address in (0xB045, 0xB04F, 0xB05C)) == (
                        first, (second + 0x80) & 255, third)
                    assert (cpu.registers[D], cpu.registers[E]) == (0, scale)
                    local_phase_visits[ix, state] += 1
                    local_phase_input = None
                return original()
            return execute

        def watch_stack(original):
            def execute():
                nonlocal stack_active
                pc = cpu.registers[PC]
                if memory.o7ffd & 7 or pc not in (POLYGON_STACK_ENTER, POLYGON_STACK_LEAVE):
                    return original()
                before, iff = cpu.registers[SP], cpu.registers[IFF]
                assert iff == 0
                expected_sp = int.from_bytes(bytes(memory[pc + 1:pc + 3]), 'little')
                if pc == POLYGON_STACK_ENTER:
                    assert not stack_active and expected_sp == 0xFFE0
                    stack_active = True
                else:
                    assert stack_active and before in (0xFFDE, 0xFFE0)
                    stack_active = False
                result = original()
                assert cpu.registers[SP] == expected_sp and cpu.registers[IFF] == iff
                stack_windows[frame, pc, iff] += 1
                return result
            return execute

        def watch_interrupt_control(original, opcode):
            def execute():
                if stack_active:
                    assert cpu.registers[IFF] == 0 and opcode != 0xFB
                result = original()
                if stack_active:
                    assert cpu.registers[IFF] == 0
                return result
            return execute

        def watch_wide_projection(original):
            def execute():
                nonlocal wide_projection
                pc = cpu.registers[PC]
                if pc == WIDE_PROJECT:
                    assert wide_projection is None
                    seed = bytes(memory[0x9BC1:0x9BC5])
                    chosen = bytes(memory[0x9BC6:0x9BCA])
                    count, selected = memory.banks[5][WIDE_COUNT - 0x4000], memory[0x9BCA]
                    assert count == max(((seed[0] ^ seed[1] ^ seed[2] ^ seed[3]) & 7) - 1, 0)
                    wide_projection = (seed.hex(), chosen.hex(), count, selected, [], [])
                elif pc in (WIDE_VISIT, WIDE_PUBLISH):
                    assert wide_projection is not None
                    pointer = 256 * cpu.registers[IYh] + cpu.registers[IYl]
                    wide_projection[4 if pc == WIDE_VISIT else 5].append(pointer)
                elif pc in (WIDE_RETURN, 0x6B25):
                    assert wide_projection is not None
                    seed, chosen, count, selected, visits, published = wide_projection
                    if pc == WIDE_RETURN or count == 0:
                        expected = [0x9B27 + 12 * index for index in range(count)]
                        assert visits == expected
                        assert published == ([expected[selected]] if seed == chosen and selected < count else [])
                        wide_outcomes[seed, chosen, count, selected, tuple(visits), tuple(published)] += 1
                        wide_projection = None
                return original()
            return execute

        def watch_clip_store(original, sites):
            def execute():
                pc = cpu.registers[PC]
                if memory.o7ffd & 7 or pc not in sites:
                    return original()
                address, encoded, mask = sites[pc]
                assert action[pc - 0x6000:pc - 0x6000 + len(encoded)] == encoded
                assert bytes(memory.banks[0][pc - 0xC000:pc - 0xC000 + len(encoded)]) == encoded
                before = memory.banks[0][address - 0xC000]
                result = original()
                after = memory.banks[0][address - 0xC000]
                assert after == (before | mask if mask else 0)
                clip_writes.append(dict(frame=frame, pc=pc, address=address, before=before, after=after))
                return result
            return execute

        original_opcodes = {opcode: cpu.opcodes[opcode]
                            for opcode in (0x32, 0x22, 0x31, 0xFB, 0xED, 0x3E, 0xCD, 0x3A, 0xC8, 0xC9, 0xCB, 0xE5, 0xDD, 0xC3)}
        for pc, opcode in ((PRODUCER, 0x32), (QUEUE_RESTORE, 0x22)):
            cpu.opcodes[opcode] = store_probe(original_opcodes[opcode], pc, opcode)
        cpu.opcodes[0x32] = watch_clip_store(cpu.opcodes[0x32], {
            0xC001: (0xCF03, b'\x32\x03\xCF', 0), 0xC007: (0xCF07, b'\x32\x07\xCF', 0)})
        cpu.opcodes[0xCB] = watch_clip_store(original_opcodes[0xCB], {0xC0E0: (0xCF07, b'\xCB\xDE', 8)})
        cpu.opcodes[0xE5] = watch_header_push(original_opcodes[0xE5])
        cpu.opcodes[0xDD] = watch_local_phase_base(original_opcodes[0xDD])
        cpu.opcodes[0xC3] = watch_local_phase_base(original_opcodes[0xC3])
        cpu.opcodes[0x31] = watch_stack(original_opcodes[0x31])
        for opcode in (0xFB, 0xED):
            cpu.opcodes[opcode] = watch_interrupt_control(original_opcodes[opcode], opcode)
        for opcode in (0x3E, 0xCD, 0x3A, 0xC8, 0xC9):
            cpu.opcodes[opcode] = watch_wide_projection(original_opcodes[opcode])
        cpu.run = capture_frame
        try:
            observe_flight(cpu, stop_after_navigation=True)
        finally:
            cpu.run = original_run
            for opcode, operation in original_opcodes.items():
                cpu.opcodes[opcode] = operation
        assert frame == sum(length for _, length in SEGMENTS)
        assert local_phase_visits
        assert wide_outcomes and any(key[-1] for key in wide_outcomes)
        stack_count = sum(count for (_, pc, _), count in stack_windows.items() if pc == POLYGON_STACK_ENTER)
        assert stack_count > 0
        assert all(stack_windows[frame, POLYGON_STACK_ENTER, 0] == stack_windows[frame, POLYGON_STACK_LEAVE, 0]
                   for frame in range(1, frame + 1))
        mode_writes = Counter({(index, pc): count for index, counts in enumerate(accesses_by_frame, 1)
                               for (operation, address, pc), count in counts.items()
                               if operation == 'write' and address == MODE})
        assert mode_writes == Counter((event['frame'], event['pc']) for event in stores)
        assert stores and all(event['mode'] in (0, 1) for event in stores)
        assert any(event['pc'] == QUEUE_RESTORE and event['frame'] == frame for event in stores)
        assert len(header_round_trips) == sum(event['pc'] == QUEUE_RESTORE for event in stores)
        read_sites = Counter()
        queue_offsets = Counter()
        queue_events = []
        clip_accesses = Counter()
        radar_accesses = Counter()
        tail_accesses = []
        wide_count_accesses = Counter()
        for number, counts in enumerate(accesses_by_frame, 1):
            for (operation, address, pc), count in counts.items():
                if operation == 'read' and address == MODE:
                    read_sites[pc] += count
                if address in CLIP_CORNER_FIELDS:
                    clip_accesses[operation, address, pc] += count
                if address in RADAR_MASKS:
                    radar_accesses[operation, address, pc] += count
                if address in tail_banks:
                    tail_accesses.append(dict(frame=number, access=operation, address=address, PC=pc, count=count))
                assert address not in eye_banks, (number, operation, address, pc)
                if address == WIDE_COUNT:
                    wide_count_accesses[operation, pc] += count
                if address in queue_addresses:
                    offset = ((address & 0xBFFF) - QUEUE_START) % QUEUE_ROW_BYTES
                    queue_offsets[operation, offset] += count
                    if address in queue_skipped:
                        queue_events.append(dict(mode=operation, address=address, PC=pc, count=count))
        assert queue_offsets['write', 0] and queue_offsets['read', 0]
        assert not queue_events
        assert wide_counts_on_entry == {4: frame}
        assert wide_count_accesses == {('read', 0x688A): frame, ('read', 0x69BE): frame,
                                      ('read', 0x6A21): frame, ('read', 0x6B21): frame,
                                      ('read', 0x7DB2): 3, ('read', 0x7EA1): 5}
        assert Counter((event['address'], event['pc']) for event in clip_writes) == {
            (address, pc): count for (operation, address, pc), count in clip_accesses.items() if operation == 'write'}
        assert any(event['pc'] == 0xC0E0 for event in clip_writes)
        assert all(event['after'] < 16 for event in clip_writes)
        assert bytes(memory.banks[1][radar_mask_slice]) == original_masks
        assert radar_accesses and all(operation == 'read' for operation, _, _ in radar_accesses)
        radar_pairs = Counter()
        for (_, address, pc), count in radar_accesses.items():
            phase, offset = divmod(address - RADAR_MASKS.start, 6)
            assert (offset, pc) in ((0, 0xE610), (1, 0xE612))
            radar_pairs[phase, offset] += count
        assert all(radar_pairs[phase, 0] == radar_pairs[phase, 1] for phase in range(8))
        assert read_sites.keys() == {0xC99E, 0xCB29, 0xCB4D, 0xCB9A, 0xCBE7, 0xCC3B,
                                     0xCC8B, 0xCCDB, 0xCD1A, 0xE49F}
        groups = []
        start = 0
        for name, length in SEGMENTS:
            subtotal = sum(accesses_by_frame[start:start + length], Counter())
            groups.append(dict(name=name, frames=length,
                               sites=[dict(access=mode, address=address, pc=pc, count=count)
                                      for (mode, address, pc), count in sorted(subtotal.items())
                                      if address in (MODE, MODEL)]))
            start += length
        return dict(groups=groups, mode_writes=stores, complete_frames=frame,
                    mode_reads_by_PC=dict(sorted(read_sites.items())),
                    local_offset_input_records=[dict(address=ix, state=state, calls=count)
                                                for (ix, state), count in sorted(local_phase_visits.items())],
                    unclassified_ACTION_tail=dict(bank=0, source_map_sha256=sha256(source_map).hexdigest(),
                        ranges=[dict(start=start, end_exclusive=end) for start, end, _ in tail_ranges],
                        bytes=len(tail_banks), frame_boundary_values_match_disk=True, accesses=tail_accesses),
                    archived_eye_state=dict(bank=2, addresses=list(EYE_STATE), upper_aliases=list(EYE_ALIASES),
                        original_bytes=eye_disk_bytes.hex(), accesses=[], count_address=WIDE_COUNT,
                        wide_counts_on_frame_entry=dict(sorted(wide_counts_on_entry.items())),
                        wide_count_accesses=[dict(access=mode, PC=pc, count=count)
                                             for (mode, pc), count in sorted(wide_count_accesses.items())]),
                    radar_clear_masks=dict(bank=1, initial_bytes=original_masks.hex(),
                        usages=[dict(phase=phase, left_reads=radar_pairs[phase, 0], right_reads=radar_pairs[phase, 1])
                                for phase in range(8)], tail_reads=0, writes=0),
                    queue_header_round_trips=header_round_trips,
                    clip_corner_state=dict(bank=0, addresses=CLIP_CORNER_FIELDS,
                        writes=clip_writes,
                        frame_end_values=[dict(CornerBlock=corner, SeenFlags=seen, frames=count)
                                          for (corner, seen), count in sorted(clip_frame_values.items())],
                        accesses=[dict(access=mode, address=address, PC=pc, count=count)
                                  for (mode, address, pc), count in sorted(clip_accesses.items())]),
                    render_queue=dict(row_byte_counts=[dict(mode=mode, row_offset=offset, count=count)
                                                      for (mode, offset), count in sorted(queue_offsets.items())],
                                      skipped_byte_accesses=queue_events),
                    polygon_scratch_windows=dict(count=stack_count, enter=POLYGON_STACK_ENTER,
                        leave=POLYGON_STACK_LEAVE, IFF=0, bank=0,
                        IFF_checked_at_ED_and_no_EI_inside_windows=True,
                        counts_by_frame=[dict(frame=number, entries=count)
                            for (number, pc, _), count in sorted(stack_windows.items())
                            if pc==POLYGON_STACK_ENTER]),
                    wide_projection=dict(calls=sum(wide_outcomes.values()),
                        original_vectors_hex=vectors_on_entry.hex(),
                        vectors_on_entry_match_ACTION_disk=vectors_on_entry == action[0x3B27:0x3B6F],
                        outcomes=[dict(system_key=seed, selected_key=chosen, count=count, selected_index=selected,
                                       visited_rows=list(visits), published_rows=list(published), calls=calls)
                            for (seed, chosen, count, selected, visits, published), calls in sorted(wide_outcomes.items())]))

    with redirect_stdout(io.StringIO()):
        reached = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=trace)
    return dict(passed=True, disk_sha256=sha256(DISK).hexdigest(),
                TRDOS_ROM_sha256=sha256(dos).hexdigest(), target_bank=2, positive_controls=controls,
                **reached['flight_transition'], trdos_substituted=False, native_execution=False,
                assembly_executed=False, global_upper_bit_role_proved=False)


def inspect_rendered_station_mode_bits():
    """Полный достигнутый кадр со ST16k при разных старших битах заголовка из очереди."""
    from CheckPlayerPanelNavigation import steer

    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    symbols = json.loads((ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes())
    action = payload(17)
    assert action[0x84B9:0x84BE] == bytes.fromhex('F9 E1 22 8D 9B')
    assert action[0x84DB] == 0xCD and action[0x84FE] == 0x7E
    masks = (2, 4, 8, 16, 32, 64, 128, 254)

    def trace(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context):
        boot = check_flight(cpu, ports, basic_rom, dos_rom, set_rom, mark_context=mark_context,
                            stock=(7, 0), symbols=symbols, coordinates=(250, 68), finish_first_frame=False)
        assert boot['selected_context'] == DESTINATION and boot['accepted']
        memory, registers = cpu.memory, cpu.registers
        keys = FlightKeys(memory)
        cpu.set_tracer(keys)
        for frame in range(1, 177):
            steer(keys, frame)
            cpu.run(FRAME, FRAME, interrupts=True)
            assert (registers[PC], registers[SP], memory.o7ffd) == (FRAME, 0xBFFC, 16)
        assert memory.banks[2][0x2112] == 0x12
        saved_banks = [bytes(bank) for bank in memory.banks]
        saved_registers = registers.copy()
        opcodes = cpu.opcodes.copy()
        queue_mode = 0x8F03
        original_mode = 1

        def replay(high_bits):
            for bank, saved in zip(memory.banks, saved_banks, strict=True):
                bank[:] = saved
            registers[:] = saved_registers
            memory.out7ffd(16)
            steer(keys, 177)
            keys.events.clear()
            stages = []

            def at_stage(pc):
                assert memory.o7ffd & 7 == 0
                bank = memory.banks[2]
                if pc == 0xE4BA:
                    assert registers[SP] == queue_mode
                    header = bytes(bank[queue_mode - 0x8000:queue_mode - 0x8000 + 2])
                    assert header == b'\x01\x00', header.hex()
                    bank[queue_mode - 0x8000] |= high_bits
                else:
                    assert bank[MODE - 0x8000] == original_mode | high_bits
                    assert bank[MODEL - 0x8000] == 0
                stages.append(pc)

            observe_sites(cpu, (0xE4BA, 0xE4DB, 0xE4FE), at_stage)
            try:
                cpu.run(FRAME, FRAME, interrupts=True)
            finally:
                cpu.opcodes[:] = opcodes
            assert stages == [0xE4BA, 0xE4DB, 0xE4FE]
            assert (registers[PC], registers[SP], memory.o7ffd) == (FRAME, 0xBFFC, 16)
            final_banks = [bytearray(bank) for bank in memory.banks]
            for address in (MODE, queue_mode):
                offset = address - 0x8000
                assert final_banks[2][offset] == original_mode | high_bits
                final_banks[2][offset] = original_mode
            return final_banks, list(registers), list(keys.events), stages

        base = replay(0)
        for mask in masks:
            assert replay(mask) == base, hex(mask)
        return dict(normalized_final_RAM_sha256=sha256(b''.join(base[0])).hexdigest(),
                    render_stages=base[3], paging_writes=base[2], queue_header_address=queue_mode)

    with redirect_stdout(io.StringIO()):
        reached = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=trace)
    report = dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                  complete_frame=177, station_model='ST16k', original_mode=1, model_byte_offset=0,
                  high_bit_masks=masks, final_banks_equal_except_two_mode_bytes=True,
                  final_all_registers_and_ports_equal=True, upper_bits_reach_real_renderer=True,
                  current_global_upper_bit_roles_proved=False, native_execution=False,
                  assembly_executed=False, **reached['flight_transition'])
    (ROOT / 'Tools/Disasm/Reports/ReachedStationRenderModeBitsVerification.json').write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return report


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ReachedRenderHeaderVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"{result['complete_frames']} кадров, {len(result['mode_writes'])} записей ModeBits")
