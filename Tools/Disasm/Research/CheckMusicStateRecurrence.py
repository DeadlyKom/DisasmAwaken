"""Повторение состояния исходной композиции без зависимости от R и времени модели.

Документация: ../../../Docs/MusicAyOutput.md#повторение-состояния-исходной-композиции
"""
from hashlib import sha256
import json
from pathlib import Path

from InspectMusicRuntimeFlow import ROOT, ObservedPorts
from CheckMusic import Simulator, get_registers, PC, SP, word
from InspectZ80 import decoder
from skoolkit.simutils import R, T, IFF
from MusicInputDependencies import Dependencies, check_controls


def check(*, input_dependencies=False):
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 10)
    source = (ROOT / 'Tools/Disasm/Extracted/Active/10_MUZ1.C.bin').read_bytes()
    assert disk[entry['offset']:entry['offset'] + len(source)] == source
    memory = [0] * 65536
    memory[0xDB00:0xDB00 + len(source)] = source
    cpu = Simulator(memory)
    cpu.registers[:] = get_registers({'IY': 0x5C3A}, None, False)
    dependency_controls = check_controls(cpu) if input_dependencies else 0
    ports = ObservedPorts(source)
    cpu.set_tracer(ports)
    disassembler = decoder(memory.copy())
    cache, variants, boundaries = {}, set(), []
    retained = tuple(index for index in range(len(cpu.registers)) if index not in (R, T))
    previous_position = None
    snapshots, boundary_counters = [], []
    steps_total = 0
    dependency_steps = 0
    dependency_writes = set()
    for tick in range(-1, 32 * 6000):
        # Создание одинаковой внешней рамки вызова, состояние музыки между кадрами не сбрасывается.
        call_sp = 0x9C2B if input_dependencies and tick >= 0 else 0xBFFE
        return_pc = 0x9B7D if input_dependencies and tick >= 0 else 0x3FFF
        memory[call_sp:call_sp + 2] = [return_pc & 255, return_pc >> 8]
        cpu.registers[SP] = call_sp
        cpu.registers[PC] = 0xDB00 if tick < 0 else 0xDB05
        dependencies = Dependencies(cpu) if input_dependencies and tick >= 0 else None
        for steps in range(100000):
            pc = cpu.registers[PC]
            if pc == return_pc:
                break
            assert 0xDB00 <= pc < 0xE700
            key = (pc, bytes(memory[pc:pc + 4]))
            if key not in cache:
                disassembler.snapshot[pc:pc + 4] = list(key[1])
                instruction = disassembler.disassemble(pc, pc + 1, 'h')[0]
                operation = instruction.operation
                assert not operation.startswith(('DEFB', 'IN ', 'INI', 'IND', 'HALT', 'EI'))
                assert operation not in ('LD A,R', 'RETI', 'RETN')
                cache[key] = operation
            variants.add(key)
            if dependencies is not None:
                try:
                    dependencies.step(cache[key])
                except AssertionError as error:
                    raise AssertionError((tick, hex(pc), cache[key], error.args)) from error
            cpu.run()
            steps_total += 1
            assert cpu.registers[IFF] == 0
        else:
            raise AssertionError(('tick_did_not_return', tick))
        assert cpu.registers[SP] == call_sp + 2
        if dependencies is not None:
            dependency_steps += dependencies.checked
            dependency_writes.update(dependencies.writes)
        position = word(memory, 0xDF98)
        if previous_position is not None and position < previous_position:
            # Сравнение всех байтов RAM, прочих регистров и состояния приёмника AY, без хеш-подмены равенства.
            state = (bytes(memory), tuple(cpu.registers[index] for index in retained),
                     ports.selected, tuple(ports.registers))
            boundaries.append(tick)
            boundary_counters.append(dict(tick=tick, R=cpu.registers[R], T=cpu.registers[T]))
            print('Граница музыкальной петли:', tick, flush=True)
            for old_tick, old_state in snapshots:
                if state == old_state:
                    repeated = (old_tick, tick)
                    break
            else:
                snapshots.append((tick, state))
                assert len(snapshots) < 32
                previous_position = position
                continue
            break
        previous_position = position
    else:
        raise AssertionError('Повтор состояния не найден в установленной границе')
    assert repeated[1] > repeated[0]
    dependency_paths = ('Tools/Disasm/Research/InspectMusicRuntimeFlow.py',
                    'Tools/Disasm/Research/MusicInputDependencies.py',
                    'Tools/Disasm/Research/CheckMusic.py', 'Tools/Disasm/InspectZ80.py',
                    'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/simulator.py',
                    'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/simutils.py')
    report = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        dependencies_sha256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in dependency_paths},
        original_disk_sha256=manifest['sha256'], source_sha256=sha256(source).hexdigest(),
        last_tick_index=tick, executed_ticks=tick + 1, executed_instructions=steps_total,
        first_repeated_boundary_tick=repeated[0], next_equal_boundary_tick=repeated[1],
        period_ticks=repeated[1] - repeated[0], loop_boundary_ticks=boundaries,
        boundary_counters=boundary_counters,
        compared_RAM_bytes=65536, compared_register_indices=list(retained),
        excluded_register_indices=[R, T], every_executed_instruction_decoded=True,
        executed_instruction_variants=len(variants),
        no_R_read_or_input_or_interrupt_enable_in_executed_prefix=True,
        all_actual_port_events_checked=True, port_counts=dict(sorted(ports.port_counts.items())),
        no_7FFD_decode_in_prefix_and_repeating_cycle=True,
        recurrence_scope='deterministic_flat_Simulator_with_same_external_call_frame',
        external_memory_writes_and_IRQ_NMI_excluded=True,
        hardware_or_full_station_IRQ_preservation_proved=False,
        input_register_dependency_check_enabled=input_dependencies,
        music_call_SP=call_sp, music_return_PC=return_pc,
        general_register_inputs_and_common_RAM_symbolically_unknown=input_dependencies,
        unloaded_upper_window_prefix_C000_DAFF_symbolically_unknown=input_dependencies,
        upper_window_writes_control_flow_addresses_and_OUT_independent_of_them=input_dependencies,
        arbitrary_other_music_memory_states_proved=False,
        dependency_instructions_checked=dependency_steps,
        dependency_negative_controls_rejected=dependency_controls,
        dependency_write_addresses=sorted(dependency_writes),
        dependency_common_RAM_write_addresses=sorted(address for address in dependency_writes if address < 0xC000),
        assembly_executed=False, native_execution=False)
    output = 'MusicInputDependenciesVerification' if input_dependencies else 'MusicStateRecurrenceVerification'
    (ROOT / f'Tools/Disasm/Reports/{output}.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Повтор состояния:', repeated, 'период', report['period_ticks'], flush=True)
    return report


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-dependencies', action='store_true')
    check(input_dependencies=parser.parse_args().input_dependencies)
