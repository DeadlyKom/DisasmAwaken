"""Наблюдение заголовка MODE после гиперперехода и при появлении ST16k.

Документация: ../../../Docs/ActionRenderHeaderPhysicalData.md#заголовок-в-достигнутом-полёте
"""
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json

from CheckActionStationTemplateFlight import DESTINATION, FRAME, observe_flight
from CheckBootBankFileReads import check_intro_transition, watch_addresses
from CheckPurchasedHyperJump import QUEUE_END, QUEUE_ROW_BYTES, QUEUE_START, check_flight
from CheckStationFlightCycle import DISK, ROOT, payload
from CheckStationMapStackOrigin import observer_controls
from skoolkit.simutils import A, H, IFF, IYh, IYl, L, PC, SP


MODE, MODEL = 0x9B8D, 0x9B8E
PHASE0, PHASE2 = 0x9B12, 0x9B14
PRODUCER, QUEUE_RESTORE = 0xE142, 0xE4BB
POLYGON_STACK_ENTER, POLYGON_STACK_LEAVE = 0xD5C3, 0xD263
WIDE_PROJECT, WIDE_VISIT, WIDE_PUBLISH, WIDE_RETURN = 0x6B16, 0x6B3C, 0x6B52, 0x6B6A
SEGMENTS = (('idle', 256), ('straight_boost', 64), ('navigation', 177))


def inspect():
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    symbols = json.loads((ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes())
    action = payload(17)
    for pc, raw in ((PRODUCER, '328d9b'), (QUEUE_RESTORE, '228d9b')):
        assert action[pc - 0x6000:pc - 0x6000 + 3] == bytes.fromhex(raw)
    queue_addresses = (*range(QUEUE_START, QUEUE_END), *range(QUEUE_START + 0x4000, QUEUE_END + 0x4000))
    queue_skipped = {address for address in queue_addresses
                     if ((address & 0xBFFF) - QUEUE_START) % QUEUE_ROW_BYTES in (1, 2)}
    watched = dict.fromkeys((MODE, MODEL, *queue_addresses), 2)
    controls = observer_controls(basic, dict.fromkeys({MODE, MODEL} | queue_skipped, 2))

    def trace(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context):
        boot = check_flight(cpu, ports, basic_rom, dos_rom, set_rom, mark_context=mark_context,
                            stock=(7, 0), symbols=symbols, coordinates=(250, 68), finish_first_frame=False)
        assert boot['selected_context'] == DESTINATION and boot['accepted']
        memory = cpu.memory
        bank = memory.banks[2]
        frame = 0
        accesses_by_frame = []
        stores = []
        stack_windows = Counter()
        stack_active = False
        wide_projection = None
        wide_outcomes = Counter()
        vectors_on_entry = bytes(memory[0x9B27:0x9B6F])
        original_run = cpu.run

        def capture_frame(*args, **kwargs):
            nonlocal frame
            assert args == (FRAME, FRAME) and kwargs == {'interrupts': True}
            frame += 1
            with watch_addresses(cpu, watched, watched) as accesses:
                original_run(*args, **kwargs)
            assert not stack_active and wide_projection is None
            accesses_by_frame.append(Counter(accesses))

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
                    stores.append(dict(frame=frame, pc=pc, prior=previous, mode=stored, model=model))
                return result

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
                    count, selected = memory[0x688B], memory[0x9BCA]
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

        original_opcodes = {opcode: cpu.opcodes[opcode]
                            for opcode in (0x32, 0x22, 0x31, 0xFB, 0xED, 0x3E, 0xCD, 0x3A, 0xC8, 0xC9)}
        for pc, opcode in ((PRODUCER, 0x32), (QUEUE_RESTORE, 0x22)):
            cpu.opcodes[opcode] = store_probe(original_opcodes[opcode], pc, opcode)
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
        read_sites = Counter()
        queue_offsets = Counter()
        queue_events = []
        for counts in accesses_by_frame:
            for (operation, address, pc), count in counts.items():
                if operation == 'read' and address == MODE:
                    read_sites[pc] += count
                if address in queue_addresses:
                    offset = ((address & 0xBFFF) - QUEUE_START) % QUEUE_ROW_BYTES
                    queue_offsets[operation, offset] += count
                    if address in queue_skipped:
                        queue_events.append(dict(mode=operation, address=address, PC=pc, count=count))
        assert queue_offsets['write', 0] and queue_offsets['read', 0]
        assert not queue_events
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


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ReachedRenderHeaderVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"{result['complete_frames']} кадров, {len(result['mode_writes'])} записей ModeBits")
