"""Время до упаковки узла для полного замыкания двух шагов ориентации.

Документация: ../../../Docs/PreviewQueue.md#время-упаковки-при-смешанных-шагах
"""
from array import array
from collections import Counter, deque
from hashlib import sha256
import json
from pathlib import Path

from ProbePreviewPolygon import context, ROOT
from CheckPreviewMixedAngleClosure import advance
from skoolkit import CSimulator
from skoolkit.simulator import Simulator
from skoolkit.simutils import PC, SP, T, IFF
import skoolkit.csimulator as csimulator


STOP = 0xEEEB
RESTORED = 0xEEF1


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    matrix = bytearray()
    original_positions = 0
    for group in json.loads(flow_bytes):
        for row in group['instructions']:
            selected = group['name'] == 'D3D'
            boot = group['name'] == 'StationBoot' and 0x40E0 <= row['address'] < 0x4107
            if not (selected or boot):
                continue
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            if boot:
                matrix.extend(raw)
            else:
                original_positions += 1
    assert original_positions == 4086 and len(matrix) == 39
    # Полное замыкание от исходных нулей, обе реальные CPU-ветви проверяются ниже.
    pending, reachable = deque([(0, 0, 0)]), {(0, 0, 0)}
    while pending:
        state = pending.popleft()
        for special in (False, True):
            following = advance(state, special)
            if following not in reachable:
                reachable.add(following)
                pending.append(following)
    pure = {((n & 255), 2 * n & 255, 3 * n & 255) for n in range(256)}
    mixed = {(a, b, 3 * (a - 8) & 255) for a in range(256) for b in range(0, 256, 2)}
    assert not pure & mixed and reachable == pure | mixed and len(reachable) == 33024
    states = sorted(reachable)
    controls, results, total = 0, [], 0
    for width, height, origin in ((128, 96, (0, 0)), (111, 71, (56, 64))):
        for selector, count in ((0, 7), (1, 4)):
            for model in range(count):
                memory, preparation, initial = context()
                memory.recording = False
                memory[0x40E0:0x4107] = matrix
                preparation.run(start=0x40E0, stop=0x4107)
                memory[0xE146] = model
                preparation.registers[:] = initial
                r = preparation.registers
                r[0], r[6], r[7], r[4], r[5] = selector, height - 1, width - 1, 0, 0
                r[20], r[21] = (origin[0] - 16) & 255, (origin[1] - 8) & 255
                preparation.run(start=0xE13C, stop=0x3FFF)
                baseline = bytearray(memory)
                seed = preparation.registers.copy()
                seed[SP], seed[PC], seed[T], seed[IFF] = 0x7FFE, 0xE07F, 0, 1
                fast = CSimulator(list(baseline), config={'fast_ldir': False, 'fast_djnz': False})
                fast_memory, fast_registers = fast.memory, fast.registers
                seed_array = array(fast_registers.typecode, seed)
                # Проверка ускорителя по всем регистрам и всей RAM на граничных тройках.
                for state in (states[0], states[len(states) // 2], states[-1]):
                    for accumulator in (0, 1):
                        slow_memory = list(baseline)
                        slow_memory[0xCDC7:0xCDCA] = state
                        slow = Simulator(slow_memory)
                        slow.registers[:] = seed
                        slow.registers[0] = accumulator
                        for _ in range(200000):
                            if slow.registers[PC] == STOP:
                                break
                            slow.run()
                        else:
                            raise AssertionError(('Нет первого узла', selector, model, state, accumulator))
                        fast_memory[:] = baseline
                        fast_memory[0xCDC7:0xCDCA] = bytes(state)
                        fast_registers[:] = seed_array
                        fast_registers[0] = accumulator
                        fast.run(0xE07F, STOP)
                        assert list(fast_registers) == slow.registers
                        assert fast_memory == bytes(slow_memory)
                        slow.run(STOP, RESTORED)
                        fast.run(STOP, RESTORED)
                        assert list(fast_registers) == slow.registers
                        assert fast_memory == bytes(slow_memory)
                        controls += 1
                times, restored_times, flags = Counter(), Counter(), Counter()
                witness = None
                for state in states:
                    angular_bytes = bytes(state)
                    for accumulator in (0, 1):
                        fast_memory[:] = baseline
                        fast_memory[0xCDC7:0xCDCA] = angular_bytes
                        fast_registers[:] = seed_array
                        fast_registers[0] = accumulator
                        fast.run(0xE07F, STOP)
                        assert fast_registers[SP] == 0xC701
                        assert (fast_memory[0xCF02], fast_memory[0xCF03], fast_memory[0xC700]) == (0, 14, 1)
                        assert tuple(fast_memory[0xCDC7:0xCDCA]) == advance(state, bool(accumulator))
                        flag = fast_memory[0xC701]
                        assert flag in (0, 1, 128, 129)
                        elapsed = fast_registers[T]
                        fast.run(STOP, RESTORED)
                        assert fast_registers[SP] == 0x7FFC
                        assert (fast_memory[0xCF02], fast_memory[0xCF03], fast_memory[0xC700]) == (0, 14, 1)
                        restored_T = fast_registers[T]
                        if witness is None or restored_T > witness['T']:
                            witness = dict(angles=list(state), accumulator=accumulator,
                                           packing_T=elapsed, T=restored_T, Flags=flag)
                        times[elapsed] += 1
                        restored_times[restored_T] += 1
                        flags[flag] += 1
                cases = sum(times.values())
                assert cases == 66048
                total += cases
                results.append(dict(window=[width, height], origin=list(origin), selector=selector,
                    model=model, cases=cases, prefix_T_counts=dict(sorted(times.items())),
                    restored_stack_T_counts=dict(sorted(restored_times.items())),
                    Flags_counts=dict(sorted(flags.items())), maximum_witness=witness))
                print(json.dumps(dict(window=[width, height], selector=selector, model=model,
                                      cases=cases, packing_max_T=max(times),
                                      restored_SP_max_T=max(restored_times))), flush=True)
    assert len(results) == 22 and controls == 132 and total == 1453056
    maximum = max(row['maximum_witness']['T'] for row in results)
    # Условие временного профиля прежней периодической серии, не общий максимум ISR.
    periodic_raw = (reports / 'PreviewPeriodicIrqVerification.json').read_bytes()
    periodic = json.loads(periodic_raw)
    assert periodic['passed'] and periodic['original_disk_sha256'] == manifest['sha256']
    assert periodic['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert periodic['source_script_sha256'] == sha256(
        Path(__file__).with_name('CheckPreviewPeriodicIrq.py').read_bytes()).hexdigest()
    for name, digest in periodic['helper_sha256'].items():
        assert sha256(Path(__file__).with_name(name).read_bytes()).hexdigest() == digest
    assert periodic['period_T'] == 71680 and periodic['preceding_ISR_profile_T'] == 3405
    latest_elapsed = maximum + 3405 + 163 + 31
    assert latest_elapsed < periodic['period_T']
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        helper_sha256={name: sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                       for name in ('ProbePreviewPolygon.py', 'CheckPreviewMixedAngleClosure.py')},
        accelerator_binary_name=Path(csimulator.__file__).name,
        accelerator_binary_sha256=sha256(Path(csimulator.__file__).read_bytes()).hexdigest(),
        original_D3D_positions_checked=original_positions,
        angle_states=len(states), states_sha256=sha256(b''.join(bytes(s) for s in states)).hexdigest(),
        total_prefix_cases=total, Python_C_full_register_and_64K_controls=controls,
        periodic_profile_report_sha256=sha256(periodic_raw).hexdigest(),
        all_both_step_transitions_equal_to_closure=True, results=results,
        maximum_prefix_T=maximum, parent_first_IRQ_profile_latest_elapsed_T=latest_elapsed,
        parent_IRQ_period_T=periodic['period_T'], selected_boundary_precedes_first_profile_IRQ=True,
        normal_SP_restored_in_all_prefixes=True, normal_SP=0x7FFC,
        all_prefixes_reach_restored_stack_before_parent_first_IRQ=True,
        other_ordinary_IRQ_boundaries_after_restoration_covered=False,
        arbitrary_scene_matrices_windows_and_other_angle_writers_covered=False,
        prefix_only_not_complete_frames=True, IRQ_delivered=False,
        assembly_executed=False, native_execution=False)
    (reports / 'PreviewPackingMixedAnglesVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, total_prefix_cases=total, maximum_prefix_T=maximum,
                          latest_elapsed_T=latest_elapsed)), flush=True)


if __name__ == '__main__':
    main()
