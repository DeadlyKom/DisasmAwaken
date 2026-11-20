"""Происхождение обычного стека станции после загрузки через ROM TR-DOS.

Документация: ../../../Docs/ShipPreviewCallbacks.md
"""
from collections import Counter
from copy import deepcopy
import contextlib
from hashlib import sha256
import io
import json

from CheckBootBankFileReads import check_intro_transition
from CheckAwakenBasicRun import BasicReadPorts
from CheckIntro import ROOT
from skoolkit.simutils import PC, SP


def inspect(*, open_preview=False):
    reports = ROOT / 'Tools/Disasm/Reports'
    basic_path = 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom'
    dos_path = 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'
    basic = (ROOT / basic_path).read_bytes()
    dos = (ROOT / dos_path).read_bytes()
    assert sha256(basic).hexdigest() == '8d93c3342321e9d1e51d60afcd7d15f6a7afd978c231b43435a7c0757c60b9a3'
    assert sha256(dos).hexdigest() == 'e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13'
    # Исходная команда CALL находится перед операндом MenuCommandState.PeriodicCall по #9A89.
    periodic_pc = 0x9A88
    counts, calls, returns = Counter(), Counter(), Counter()
    basic_stack_initializations = []
    initial = {}
    previous_pc = None
    station_active = False
    input_active, input_stage, frame_steps = False, 0, 0
    input_frames, preview_entries = [], []
    fill_modes = Counter()
    phase_names = {0x7DEA: 'HandleShipControl.Action', 0x7DF1: 'OpenShipPanels.Entry',
                   0x6877: 'DrawShipPreview.Entry', 0x68EA: 'AnimateShipPreview.Entry'}
    phase_entries = []

    def probe(cpu):
        nonlocal previous_pc
        initial.update(PC=cpu.registers[PC], SP=cpu.registers[SP])
        assert initial['PC'] == 0x5D41
        for opcode, operation in enumerate(tuple(cpu.opcodes)):
            def execute(operation=operation):
                nonlocal previous_pc, station_active, frame_steps
                pc, stack = cpu.registers[PC], cpu.registers[SP]
                bank = 5 if pc < 0x8000 else 2 if pc < 0xC000 else cpu.memory.o7ffd & 7
                # Тот же числовой PC встречается во вступлении, наблюдение станции начинается после её реального входа.
                if pc == 0x9A59 and bank == 2 and bytes(cpu.memory[pc:pc + 7]) == bytes.fromhex('af32b79a32999a'):
                    station_active = True
                if input_active:
                    frame_steps += 1
                    assert frame_steps < 4000000, ('input_frame_instruction_limit', input_stage, pc)
                    assert not 0x3D00 <= pc < 0x3E00, ('unexpected_DOS_entry', pc)
                    if bank == 5 and pc in phase_names:
                        phase_entries.append(dict(stage=input_stage, name=phase_names[pc], SP=stack))
                    if pc == 0xE07F and bank == 4:
                        preview_entries.append(dict(stage=input_stage, SP=stack,
                            return_address=cpu.memory[stack] + 256 * cpu.memory[stack + 1]))
                    if pc == 0xD41B and bank == 4:
                        fill_modes[cpu.memory[0xC23B]] += 1
                if station_active and not input_active and (pc, bank) in ((0x9A59, 2), (0x9A81, 2), (periodic_pc, 2), (0xE07F, 4)):
                    counts[(pc, stack)] += 1
                if station_active and not input_active and pc == periodic_pc:
                    assert cpu.memory[pc] == 0xCD
                    target = cpu.memory[pc + 1] + 256 * cpu.memory[pc + 2]
                    calls[(target, stack)] += 1
                if station_active and not input_active and previous_pc == periodic_pc:
                    address = cpu.memory[stack] + 256 * cpu.memory[stack + 1]
                    returns[(pc, stack, address)] += 1
                reset = pc == 0x5D42 and bytes(cpu.memory[pc:pc + 3]) == bytes.fromhex('31ff5f')
                operation()
                if reset:
                    assert cpu.registers[SP] == 0x5FFF
                    basic_stack_initializations.append(dict(PC=pc, SP_before=stack, SP_after=cpu.registers[SP]))
                previous_pc = pc
            cpu.opcodes[opcode] = execute

    def stop_at_station(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context):
        nonlocal input_active, input_stage, frame_steps
        assert not mark_context
        if open_preview:
            memory = cpu.memory
            # Проверка достигнутой геометрии кнопки корабельных панелей, сам элемент не подготавливается.
            assert bytes(memory[0xF16D:0xF171]) == bytes((10, 21, 5, 2))
            assert bytes(memory[0x6307:0x6309]) == bytes(2) and memory[0x9AD0] == 3
            initial_masks = bytes(memory.banks[4][:512])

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

            mouse = MousePorts(memory)
            for key, value in vars(ports).items():
                if key != 'memory':
                    setattr(mouse, key, deepcopy(value))
            cpu.set_tracer(mouse)
            initial_reads = len(mouse.attempts)
            input_active = True
            for input_stage, buttons in enumerate((255, 253, 255, 255, 255, 255), 1):
                mouse.buttons, frame_steps = buttons, 0
                cpu.run(0x9A81, 0x9A81, interrupts=True)
                assert cpu.registers[SP] == 0x5FFF and memory.o7ffd == 0x10
                assert bytes(memory[0x6307:0x6309]) == bytes((96, 176))
                assert bytes(memory.banks[4][:512]) == initial_masks
                input_frames.append(dict(stage=input_stage, buttons=buttons, instructions=frame_steps,
                    SP=cpu.registers[SP], page=memory.o7ffd, pointer=[96, 176],
                    previous_action=memory[0x9AD0],
                    periodic_target=memory[periodic_pc + 1] + 256 * memory[periodic_pc + 2],
                    preview_calls_so_far=len(preview_entries)))
            input_active = False
            assert len(mouse.attempts) == initial_reads
            assert [row['SP'] for row in preview_entries] == [0x5FF7, 0x5FF9, 0x5FFB, 0x5FFB]
            assert [row['return_address'] for row in preview_entries] == [0x68C6, 0x68C6, 0x690A, 0x690A], preview_entries
            assert input_frames[-1]['periodic_target'] == 0x68EA
            assert fill_modes and set(fill_modes) <= set(range(5))
        return dict(PC=cpu.registers[PC], SP=cpu.registers[SP], page=cpu.memory.o7ffd,
                    periodic_target=cpu.memory[periodic_pc + 1] + 256 * cpu.memory[periodic_pc + 2])

    with contextlib.redirect_stdout(io.StringIO()):
        underlying = check_intro_transition(basic, dos, 0, mark_context=False,
            cpu_probe=probe, flight_check=stop_at_station)
    assert underlying['completed_station_frames'] == 7
    final = underlying['flight_transition']
    assert final['PC'] == 0x9A81 and final['SP'] == 0x5FFF and final['page'] == 0x10
    assert counts[0x9A59, 0x5FFF] == 1 and counts[periodic_pc, 0x5FFF] == 7
    assert basic_stack_initializations == [dict(PC=0x5D42, SP_before=initial['SP'], SP_after=0x5FFF)]
    assert sum(calls.values()) == sum(returns.values()) == 7
    assert all(stack == 0x5FFF for target, stack in calls)
    assert all(stack == 0x5FFD and address == periodic_pc + 3 for pc, stack, address in returns)
    result = dict(passed=True,
        script_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckStationPreviewStackOrigin.py').read_bytes()).hexdigest(),
        loader_harness_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckBootBankFileReads.py').read_bytes()).hexdigest(),
        disk_sha256=sha256((ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest(),
        basic_rom=basic_path, basic_rom_sha256=sha256(basic).hexdigest(),
        trdos_rom=dos_path, trdos_rom_sha256=sha256(dos).hexdigest(),
        at_BASIC_USR_entry=initial, baseline_station_frames=7,
        completed_station_frames=7 + len(input_frames), final_station=final,
        basic_stack_initializations=basic_stack_initializations,
        observed_entries=[dict(PC=pc, SP=stack, count=count) for (pc, stack), count in sorted(counts.items())],
        periodic_calls=[dict(target=target, SP=stack, count=count) for (target, stack), count in sorted(calls.items())],
        callback_entries=[dict(PC=pc, SP=stack, return_address=address, count=count)
            for (pc, stack, address), count in sorted(returns.items())],
        entry_and_periodic_counters_scope='seven_baseline_station_frames_before_optional_input',
        observed_preview_frames=sum(count for (pc, stack), count in counts.items() if pc == 0xE07F) + len(preview_entries),
        input_frames=input_frames, input_phase_entries=phase_entries,
        input_preview_entries=preview_entries, input_fill_mode_counts=dict(sorted(fill_modes.items())),
        input_mouse_ports=dict(X=48, Y=168, buttons=[255, 253, 255, 255, 255, 255]) if open_preview else None,
        input_mouse_ports_only_changed=open_preview,
        input_masks_unchanged_at_all_six_frame_returns=open_preview,
        underlying_result_sha256=sha256(json.dumps(underlying, sort_keys=True).encode()).hexdigest(),
        stack_not_assigned_by_observer=True, periodic_callback_not_assigned_by_observer=True,
        preview_or_mouse_UI_path_prepared=False, trdos_calls_substituted=False,
        all_preview_callers_or_IRQ_schedules_proved=False,
        CPU_execution=True, assembly_executed=False, native_execution=False)
    report_name = 'StationPreviewMouseStackVerification.json' if open_preview else 'StationPreviewStackOriginVerification.json'
    (reports / report_name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(final=final, periodic_calls=result['periodic_calls'],
        callback_entries=result['callback_entries'], preview_frames=result['observed_preview_frames'],
        input_preview_entries=preview_entries, fill_modes=dict(fill_modes))))
    return result


if __name__ == '__main__':
    inspect()
