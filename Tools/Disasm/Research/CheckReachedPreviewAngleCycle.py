"""Непрерывный цикл просмотра после ROM-загрузки и исходного мышиного действия.

Документация: ../../../Docs/ShipPreviewCallbacks.md#полный-цикл-углов-достигнутого-просмотра
"""
from collections import Counter
from copy import deepcopy
import contextlib
from hashlib import sha256
import io
import json
from pathlib import Path

from CheckBootBankFileReads import check_intro_transition, watch_addresses
from CheckAwakenBasicRun import BasicReadPorts
from CheckStationPreviewStackOrigin import verify_preview_watch_controls
from CheckIntro import ROOT
from PreviewModelGroups import records
from skoolkit.simutils import A, E, PC, SP, T, IFF


def main():
    basic_path = 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom'
    dos_path = 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'
    basic, dos = (ROOT / basic_path).read_bytes(), (ROOT / dos_path).read_bytes()
    assert sha256(basic).hexdigest() == '8d93c3342321e9d1e51d60afcd7d15f6a7afd978c231b43435a7c0757c60b9a3'
    assert sha256(dos).hexdigest() == 'e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 6)
    d3d = disk[entry['offset']:entry['offset'] + entry['length']]
    headers = set()
    for offset in range(0, 44, 2):
        cursor = records(d3d, offset)['terminator'] - 0xC000 + 1
        while d3d[cursor]:
            headers.add(0xC000 + cursor)
            count = d3d[cursor] & 15
            assert count
            cursor += count + 1
    assert len(headers) == 223
    working_flags = 0xCEFA
    node_flags = {0xC701 + index * 14 for index in range(18)}
    flag_addresses = node_flags | {working_flags}
    flag_sites = {
        0xED07: '32face', 0xED48: 'b6', 0xED49: '77',
        0xEEE7: '2aface', 0xEEEA: 'e5', 0xEEFB: '5e', 0xEEFF: 'ed53face',
    }
    for pc, opcodes in flag_sites.items():
        expected = bytes.fromhex(opcodes)
        assert d3d[pc-0xC000:pc-0xC000+len(expected)] == expected
    watched = frozenset(range(0xC000, 0xC200)) | headers | flag_addresses
    controls = verify_preview_watch_controls(basic, watched)
    frames, modes, stack_values, irqs = [], Counter(), Counter(), Counter()
    mask_reads = header_writes = 0
    active = None
    stage = steps = 0
    continuation = {}
    music_calls, irq_modes, irq_times = Counter(), Counter(), Counter()
    packing_phases, packing_offsets = Counter(), Counter()
    flag_accesses = Counter()
    irq_pending = None
    flow_raw = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    music_callers = {row['address'] + 3 for group in json.loads(flow_raw) if group['name'] == 'Station'
                     for row in group['instructions'] if row['operation'] == 'CALL #DB05'}
    assert len(music_callers) == 1

    class MousePorts(BasicReadPorts):
        buttons = 255

        def read_port(self, registers, port, offset=0):
            if registers[PC] >= 0x4000:
                if port == 0xFADF:
                    return self.buttons
                if port == 0xFBDF:
                    return 48
                if port == 0xFFDF:
                    return 168
            return super().read_port(registers, port, offset)

    def follow(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context):
        nonlocal active, stage, steps, mask_reads, header_writes, irq_pending
        assert not mark_context
        memory = cpu.memory
        assert bytes(memory[0xF16D:0xF171]) == bytes((10, 21, 5, 2))
        mouse = MousePorts(memory)
        for key, value in vars(ports).items():
            if key != 'memory':
                setattr(mouse, key, deepcopy(value))
        cpu.set_tracer(mouse)
        initial_reads = len(mouse.attempts)
        initial_masks = bytes(memory.banks[4][:512])
        original_accept = cpu.accept_interrupt

        def accept(registers, mem, previous_pc):
            nonlocal irq_pending
            # Наблюдение принятого аппаратного IRQ не меняет его таймер или контекст.
            inside = active is not None and registers[PC] != active['return_address']
            interrupted = dict(PC=registers[PC], SP=registers[SP], T=registers[T], inside_preview=inside)
            accepted = original_accept(registers, mem, previous_pc)
            if accepted:
                assert irq_pending is None
                irq_pending = interrupted
                irq_modes[mem[0x99B2]] += 1
                irqs['all'] += 1
                if inside:
                    active['IRQs'] += 1
                    irqs['inside_preview'] += 1
            return accepted

        cpu.accept_interrupt = accept
        for opcode, operation in enumerate(tuple(cpu.opcodes)):
            def execute(operation=operation):
                nonlocal active, steps, irq_pending
                steps += 1
                assert steps < 4000000, (stage, cpu.registers[PC])
                pc, stack = cpu.registers[PC], cpu.registers[SP]
                bank = 5 if pc < 0x8000 else 2 if pc < 0xC000 else memory.o7ffd & 7
                if irq_pending is not None and pc == irq_pending['PC'] and stack == irq_pending['SP']:
                    irq_times[cpu.registers[T] - irq_pending['T']] += 1
                    irq_pending = None
                if bank == 3 and pc == 0xDB05:
                    assert irq_pending is not None
                    assert memory[stack] + 256 * memory[stack + 1] in music_callers
                    music_calls['all'] += 1
                    if irq_pending['inside_preview']:
                        music_calls['inside_preview'] += 1
                        active['music_ticks'] += 1
                if active is not None and bank == 5 and pc == active['return_address']:
                    assert stack == active['SP'] + 2
                    active['elapsed_T'] = cpu.registers[T] - active['entry_T']
                    active['exit_angles'] = list(memory.banks[4][0xDC7:0xDCA])
                    assert active['exit_angles'] == [(active['angles'][0] + 1) & 255,
                        (active['angles'][1] + 2) & 255, (active['angles'][2] + 3) & 255]
                    frames.append(active)
                    active = None
                if bank == 4 and pc == 0xE07F:
                    assert active is None
                    active = dict(stage=stage, SP=stack, return_address=memory[stack] + 256 * memory[stack + 1],
                        angles=list(memory[0xCDC7:0xCDCA]), accumulator=cpu.registers[0],
                        entry_T=cpu.registers[T], IRQs=0, music_ticks=0)
                    assert active['accumulator'] == 0
                    stack_values[stack] += 1
                if bank == 4 and pc == 0xD41B:
                    modes[memory[0xC23B]] += 1
                if bank == 4 and pc in flag_sites:
                    assert active is not None
                    # Чтение физического банка напрямую не добавляет обращения CPU.
                    flags_before = memory.banks[4][working_flags-0xC000]
                    input_a = cpu.registers[A]
                operation()
                if bank == 4 and pc in flag_sites:
                    flags_after = memory.banks[4][working_flags-0xC000]
                    first_node_flags = memory.banks[4][0x701]
                    trace = active.setdefault('flag_trace', [])
                    assert pc == tuple(flag_sites)[len(trace)]
                    if pc == 0xED07:
                        assert flags_after == input_a and flags_after in (0, 1)
                    if pc == 0xED48:
                        assert input_a in (0, 0x80)
                        assert cpu.registers[A] == flags_before | input_a
                    if pc == 0xED49:
                        assert flags_after == flags_before | (input_a & 0x80)
                        assert flags_after in (0, 1, 0x80, 0x81)
                    if pc in (0xEEEA, 0xEEFB, 0xEEFF):
                        assert first_node_flags == flags_after
                    if pc in (0xEEFB, 0xEEFF):
                        assert cpu.registers[E] == first_node_flags
                    trace.append(dict(PC=pc, working_flags=flags_after,
                                      node_flags=first_node_flags))
                if bank == 4 and pc == 0xEEEA:
                    # Проверка действительного SP и фазы именно после последнего PUSH первого узла.
                    assert active is not None and cpu.registers[SP] == 0xC701
                    assert 'packing_phase' not in active
                    phase = cpu.registers[T] % cpu.frame_duration
                    active['packing_phase'] = phase
                    active['packing_offset_T'] = cpu.registers[T] - active['entry_T']
                    packing_phases[phase] += 1
                    packing_offsets[active['packing_offset_T']] += 1
                    assert not (cpu.registers[IFF] and phase < cpu.int_active)
            cpu.opcodes[opcode] = execute
        # Первые шесть проходов воспроизводят ранее достигнутое открытие панели.
        for stage, buttons in enumerate([255, 253, 255, 255, 255, 255] + [255] * 256, 1):
            mouse.buttons, steps = buttons, 0
            with watch_addresses(cpu, watched, 4) as accesses:
                cpu.run(0x9A81, 0x9A81, interrupts=True)
            assert active is None
            assert cpu.registers[SP] == 0x5FFF and memory.o7ffd == 0x10
            assert bytes(memory.banks[4][:512]) == initial_masks
            assert bytes(memory[0x6307:0x6309]) == bytes((96, 176))
            for mode, address, pc in accesses:
                if address < 0xC200:
                    assert mode == 'read', (stage, mode, address, pc)
                    assert address % 16 < 10, (stage, address, pc)
                    mask_reads += 1
                elif mode == 'write':
                    if address in headers:
                        assert 0x6364 <= pc < 0x6396, (stage, address, pc)
                        header_writes += 1
                if address in flag_addresses:
                    flag_accesses[mode, address, pc] += 1
            if stage % 32 == 0:
                print(json.dumps(dict(station_passes=stage, preview_frames=len(frames))), flush=True)
        assert len(mouse.attempts) == initial_reads
        assert irq_pending is None and sum(irq_times.values()) == irqs['all']
        assert music_calls['all'] == irq_modes[0x81]
        assert len(frames) == 260 and header_writes == 260 * 13
        assert all(len(row['flag_trace']) == len(flag_sites) for row in frames)
        assert {key: count for key, count in flag_accesses.items() if key[0] == 'write'} == {
            ('write', working_flags, 0xED07): 260, ('write', working_flags, 0xED49): 260,
            ('write', 0xC701, 0xEEEA): 260, ('write', working_flags, 0xEEFF): 260,
        }
        assert {key: count for key, count in flag_accesses.items()
                if key[0] == 'read' and key[1] in node_flags} == {('read', 0xC701, 0xEEFB): 260}
        assert {pc: count for (mode, address, pc), count in flag_accesses.items()
                if mode == 'read' and address == working_flags} == {
            0xED48: 260, 0xEEE7: 260, 0xEF61: 260, 0xD552: 260,
            0xD56D: 259, 0xD59F: 259, 0xD5D1: 259, 0xD60A: 259,
            0xD63F: 259, 0xD674: 259, 0xD6A1: 259,
        }
        assert sum(packing_phases.values()) == 260
        assert [row['SP'] for row in frames[:4]] == [0x5FF7, 0x5FF9, 0x5FFB, 0x5FFB]
        cycle = frames[4:]
        assert len({tuple(row['angles']) for row in cycle}) == 256
        assert cycle[-1]['exit_angles'] == cycle[0]['angles']
        assert all(row['SP'] == 0x5FFB and row['return_address'] == 0x690A for row in cycle)
        continuation.update(period=cpu.frame_duration, pulse=cpu.int_active,
            mouse_ports=dict(X=48, Y=168, initial_buttons=[255, 253, 255, 255, 255, 255],
                             continuation_buttons=255, continuation_passes=256),
            first_four_frames=frames[:4], cycle_first=cycle[0], cycle_last=cycle[-1],
            cycle_angles_sha256=sha256(bytes(value for row in cycle for value in row['angles'])).hexdigest(),
            IRQs_per_preview=dict(Counter(row['IRQs'] for row in frames)),
            music_ticks_per_preview=dict(Counter(row['music_ticks'] for row in frames)),
            frame_entry_T_modulo_period_range=[min(row['entry_T'] % cpu.frame_duration for row in frames),
                                              max(row['entry_T'] % cpu.frame_duration for row in frames)],
            last_node_PUSH_phase_range=[min(packing_phases), max(packing_phases)],
            last_node_PUSH_offset_T_range=[min(packing_offsets), max(packing_offsets)],
            last_node_PUSH_SP=0xC701,
            no_observed_last_node_PUSH_in_active_IRQ_pulse=True,
            preview_T_range=[min(row['elapsed_T'] for row in frames), max(row['elapsed_T'] for row in frames)])
        return dict(PC=cpu.registers[PC], SP=cpu.registers[SP], page=memory.o7ffd)

    # Старый загрузочный сценарий печатает большие сводки, они не сохраняются вторым отчётом.
    with contextlib.redirect_stdout(io.StringIO()):
        underlying = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=follow)
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], basic_ROM=basic_path, basic_ROM_sha256=sha256(basic).hexdigest(),
        DOS_ROM=dos_path, DOS_ROM_sha256=sha256(dos).hexdigest(),
        helper_sha256={name: sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
            for name in ('CheckBootBankFileReads.py', 'CheckAwakenBasicRun.py',
                         'CheckStationPreviewStackOrigin.py', 'PreviewModelGroups.py')},
        baseline_station_passes=7, input_station_passes=262, preview_frames=len(frames),
        fill_modes=dict(modes), stack_values=dict(stack_values), IRQ_counts=dict(irqs),
        music_calls=dict(music_calls), music_mode_at_IRQ=dict(irq_modes),
        IRQ_duration_including_hardware_entry=dict(sorted(irq_times.items())),
        control_flow_sha256=sha256(flow_raw).hexdigest(),
        mask_reads=mask_reads, extra_mask_reads=0, mask_writes=0, header_writes=header_writes,
        watch_controls=controls, continuation=continuation, final=underlying['flight_transition'],
        Flags=dict(working_address=working_flags, physical_node_field_addresses=sorted(node_flags),
            original_D3D_opcodes={f'{pc:04X}': raw for pc, raw in flag_sites.items()},
            accesses=[dict(operation=op, address=address, PC=pc, count=count)
                      for (op, address, pc), count in sorted(flag_accesses.items())],
            built_values=dict(Counter(row['flag_trace'][2]['working_flags'] for row in frames)),
            returned_values=dict(Counter(row['flag_trace'][-1]['working_flags'] for row in frames)),
            observed_flags_preserved_through_pack_and_reload=True,
            upper_bits_6_to_1_observed_nonzero=False),
        underlying_result_sha256=sha256(json.dumps(underlying, sort_keys=True).encode()).hexdigest(),
        additional_disk_reads=0, stack_scene_angles_callback_not_assigned=True,
        original_ROM_and_DOS_calls_executed=True, continuous_original_IRQ_clock=True,
        all_models_inputs_and_timing_profiles_covered=False,
        assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ReachedPreviewAngleCycleVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, frames=len(frames), IRQ_counts=dict(irqs), modes=dict(modes))), flush=True)


if __name__ == '__main__':
    main()
