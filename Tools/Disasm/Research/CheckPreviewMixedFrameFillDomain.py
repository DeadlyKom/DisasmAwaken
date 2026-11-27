"""Полные кадры смешанных углов, наблюдение каждого входа заливки без правки opcode.

Документация: ../../../Docs/PreviewEdgeMaskPages.md#полные-кадры-смешанных-углов
"""
from array import array
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
import json
from pathlib import Path

from CheckMusic import Simulator
from ProbePreviewPolygon import context, ROOT
from CheckPreviewMixedAngleClosure import advance
from CheckPreviewFaceFill import QUADS, TRIANGLES
from skoolkit import CSimulator
from skoolkit.simutils import PC, SP, T, IFF
import skoolkit.csimulator as csimulator


FILL_ENTRY, RETURN, LIMIT = 0xD41B, 0x3FFF, 200000


class NoPorts:
    border = outfe = out7ffd = outfffd = 0
    ay = [0] * 16

    def read_port(self, *args):
        raise AssertionError('Неожиданное чтение порта в плоском кадре')

    def write_port(self, *args):
        raise AssertionError('Неожиданная запись порта в плоском кадре')


def states():
    reached, pending = {(0, 0, 0)}, deque([(0, 0, 0)])
    while pending:
        state = pending.popleft()
        for special in (False, True):
            following = advance(state, special)
            if following not in reached:
                reached.add(following)
                pending.append(following)
    assert len(reached) == 33024
    return sorted(reached)


def profile(task):
    width, height, origin, selector, model, matrix = task
    memory, preparation, initial = context()
    memory.recording = False
    memory[0x40E0:0x4107] = matrix
    preparation.run(start=0x40E0, stop=0x4107)
    memory[0xE146] = model
    preparation.registers[:] = initial
    r = preparation.registers
    r[0], r[6], r[7], r[4], r[5] = selector, height - 1, width - 1, 0, 0
    r[20], r[21] = (origin[0] - 16) & 255, (origin[1] - 8) & 255
    preparation.run(start=0xE13C, stop=RETURN)
    seed = preparation.registers.copy()
    seed[SP], seed[PC], seed[T], seed[IFF] = 0x7FFE, 0xE07F, 0, 1
    fast = CSimulator(list(memory), config={'fast_ldir': False, 'fast_djnz': False})
    fast.set_tracer(NoPorts())
    m, r = fast.memory, fast.registers
    seed_array = array(r.typecode, seed)
    baselines = [bytes(m)]
    # Состояния заголовков создаёт исходный переключатель, его данные не имитируются.
    for _ in range(2):
        r[:] = seed_array
        fast.run(0x6364, RETURN)
        baselines.append(bytes(m))
    assert all(baselines[1][address] == 0x44 for address in QUADS)
    assert all(baselines[1][address] == 0x43 for address in TRIANGLES)
    assert all(baselines[2][address] == 0x24 for address in QUADS)
    assert all(baselines[2][address] == 0x23 for address in TRIANGLES)
    count, controls, fill_calls = 0, 0, 0
    fill_modes, timing, phases = Counter(), Counter(), Counter()
    maximum_T = 0
    for state in states():
        # Каждый шаг прибавляет два к второму углу, его bit1 задаёт чётность числа кадров.
        phase_list = [1 if state[1] & 2 else 2]
        if state == (0, 0, 0):
            phase_list.insert(0, 0)
        for phase in phase_list:
            baseline = baselines[phase]
            for accumulator in (0, 1):
                witness = dict(window=[width, height], origin=list(origin), selector=selector,
                               model=model, angles=list(state), header_phase=phase, accumulator=accumulator)
                m[:] = baseline
                m[0xCDC7:0xCDCA] = bytes(state)
                r[:] = seed_array
                r[0] = accumulator
                condition, operations = fast.trace(0xE07F, RETURN, LIMIT, 0, False, None, None, None, None, None)
                if condition != 3 or r[PC] != RETURN:
                    return dict(passed=False, witness=witness, reason='full_frame_does_not_return',
                                PC=r[PC], SP=r[SP], T=r[T], operations=operations)
                if r[SP] != 0x8000 or r[IFF] != 1:
                    return dict(passed=False, witness=witness, reason='external_frame_return_contract',
                                PC=r[PC], SP=r[SP], IFF=r[IFF], T=r[T])
                # Две опорные группы должны получить результат настоящего завершающего помощника.
                expected_quad = baseline[0xF0F0] ^ 0x60
                expected_triangle = baseline[0xF2B7] ^ 0x60
                assert all(m[address] == expected_quad for address in QUADS)
                assert all(m[address] == expected_triangle for address in TRIANGLES)
                final_registers, final_memory = list(r), bytes(m)
                final_T = r[T]
                # Контроль другого движка на исходных и крайних тройках, включая обе фазы.
                if state in ((0, 0, 0), (255, 254, 253)):
                    slow_memory = list(baseline)
                    slow_memory[0xCDC7:0xCDCA] = state
                    slow = Simulator(slow_memory)
                    slow.registers[:] = seed
                    slow.registers[0] = accumulator
                    for _ in range(LIMIT):
                        if slow.registers[PC] == RETURN:
                            break
                        slow.run()
                    else:
                        return dict(passed=False, witness=witness, reason='Python_control_does_not_return')
                    assert slow.registers == final_registers
                    assert bytes(slow_memory) == final_memory
                    controls += 1
                m[:] = baseline
                m[0xCDC7:0xCDCA] = bytes(state)
                r[:] = seed_array
                r[0] = accumulator
                observed_operations, local_modes = 0, Counter()
                while True:
                    condition, part = fast.trace(r[PC], FILL_ENTRY, LIMIT, final_T, False,
                                                 None, None, None, None, None)
                    observed_operations += part
                    if r[PC] == RETURN and r[T] == final_T:
                        break
                    if condition != 3 or r[PC] != FILL_ENTRY:
                        return dict(passed=False, witness=witness, reason='observer_boundary_mismatch',
                                    PC=r[PC], SP=r[SP], T=r[T])
                    mode = m[0xC23B]
                    local_modes[mode] += 1
                    if mode >= 5:
                        return dict(passed=False, witness=witness, reason='additional_fill_mode_reached',
                                    PC=r[PC], SP=r[SP], T=r[T], mode=mode)
                assert list(r) == final_registers and m == final_memory
                assert observed_operations == operations
                assert tuple(m[0xCDC7:0xCDCA]) == advance(state, bool(accumulator))
                fill_modes.update(local_modes)
                fill_calls += sum(local_modes.values())
                timing[final_T] += 1
                maximum_T = max(maximum_T, final_T)
                phases[phase] += 1
                count += 1
    assert count == 66050
    return dict(passed=True, window=[width, height], selector=selector, model=model,
                frames=count, Python_full_register_and_64K_controls=controls,
                header_phase_counts=dict(phases), fill_mode_counts=dict(fill_modes),
                observed_fill_calls=fill_calls, min_T=min(timing), max_T=maximum_T,
                distinct_frame_times=len(timing), observer_full_register_RAM_and_operation_counts_equal=True)


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_raw = (reports / 'ControlFlow.json').read_bytes()
    matrix, code_positions = bytearray(), 0
    for group in json.loads(flow_raw):
        for row in group['instructions']:
            boot = group['name'] == 'StationBoot' and 0x40E0 <= row['address'] < 0x4107
            if group['name'] != 'D3D' and not boot:
                continue
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            if boot:
                matrix.extend(raw)
            else:
                code_positions += 1
    assert len(matrix) == 39 and code_positions == 4086
    tasks = [(w, h, origin, selector, model, matrix)
             for w, h, origin in ((128, 96, (0, 0)), (111, 71, (56, 64)))
             for selector, count in ((0, 7), (1, 4)) for model in range(count)]
    results = []
    with ProcessPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(profile, task) for task in tasks]
        for future in as_completed(futures):
            row = future.result()
            results.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
            if not row['passed']:
                for pending in futures:
                    pending.cancel()
                break
    passed = len(results) == 22 and all(row['passed'] for row in results)
    result = dict(passed=passed, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_raw).hexdigest(),
        original_D3D_positions_checked=code_positions, results=results,
        completed_frames=sum(row.get('frames', 0) for row in results),
        helper_sha256={name: sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                       for name in ('ProbePreviewPolygon.py', 'CheckPreviewMixedAngleClosure.py', 'CheckPreviewFaceFill.py')},
        accelerator_binary_name=Path(csimulator.__file__).name,
        accelerator_binary_sha256=sha256(Path(csimulator.__file__).read_bytes()).hexdigest(),
        full_angular_closure=33024, coupled_header_states=33025, expected_frames=1453100,
        only_frame_tail_header_changes_assumed=True, other_angle_writers_excluded=True,
        expected_external_return_SP=0x8000, expected_external_return_IFF=1,
        all_13_final_header_values_checked=True,
        original_matrix_two_windows_and_supported_models=True,
        trace_stops_only_not_opcode_patches=True, IRQ_executed=False,
        all_other_scenes_or_native_execution_proved=False, assembly_executed=False, native_execution=False)
    if passed:
        assert result['completed_frames'] == result['expected_frames']
    (reports / 'PreviewMixedFrameFillDomainVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=passed, completed_profiles=len(results), frames=result['completed_frames'])), flush=True)


if __name__ == '__main__':
    main()
