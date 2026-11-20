"""Контуры периодов двух шагов ориентации для одиннадцати исходных моделей.

Документация: ../../../Docs/PreviewPolygonFill.md#контуры-полного-периода-ориентации
"""
from collections import Counter
import argparse
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT
from CheckMusic import PC, SP
from ProbePreviewPolygon import context


def check(*, special=False):
    period = 128 if special else 256
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    allocations = {}
    for slot in (4, 6, 7):
        raw = (ROOT / (entries[slot]['path'] + '.sectors.bin')).read_bytes()
        assert raw == disk[entries[slot]['offset']:entries[slot]['offset'] + entries[slot]['allocated_length']]
        allocations[str(slot)] = sha256(raw).hexdigest()
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    initialization = bytearray()
    d3d_instructions = 0
    # Проверка исходных машинных команд D3D и реального фрагмента инициализации матрицы.
    for group in flow:
        for row in group['instructions']:
            if group['name'] == 'D3D':
                raw = bytes.fromhex(row['hex'])
                start = entries[6]['offset'] + row['offset']
                assert disk[start:start + len(raw)] == raw
                d3d_instructions += 1
            if group['name'] == 'StationBoot' and 0x40E0 <= row['address'] < 0x4107:
                raw = bytes.fromhex(row['hex'])
                start = entries[4]['offset'] + row['offset']
                assert disk[start:start + len(raw)] == raw
                assert row['address'] == 0x40E0 + len(initialization)
                initialization.extend(raw)
    assert len(initialization) == 0x27 and d3d_instructions == 4086
    profiles = []
    modes, lengths = Counter(), Counter()
    violations = []
    total_contours = total_frames = total_steps = 0
    for selector, count in ((0, 7), (1, 4)):
        for model in range(count):
            memory, cpu, initial = context()
            memory[0x40E0:0x4107] = initialization
            cpu.run(start=0x40E0, stop=0x4107)
            memory[0xE146] = model
            cpu.registers[:] = initial
            r = cpu.registers
            r[0], r[6], r[7], r[4], r[5] = selector, 71, 111, 0, 0
            r[20], r[21] = 80, 88
            cpu.run(start=0xE13C, stop=0x3FFF)
            initial_angles = bytes(memory[0xCDC7:0xCDCA])
            initial_masks = bytes(memory[0xC000:0xC200])
            observed_angles = set()
            contours = 0
            minimum_x = minimum_y = 255
            maximum_x = maximum_y = 0
            profile_modes = Counter()
            for frame in range(period):
                memory[0x7FFE:0x8000] = [255, 63]
                r[PC], r[SP], r[0] = 0xE07F, 0x7FFE, int(special)
                for steps in range(200000):
                    pc = r[PC]
                    if pc == 0x3FFF:
                        break
                    if pc == 0xE0AD:
                        # Параметры выбранной исходной ветви проверяются до построения очереди.
                        angles = bytes(memory[0xCDC7:0xCDCA])
                        expected_angles = (bytes((8, (initial_angles[1] + 2 * (frame + 1)) & 255, 0))
                                           if special else bytes((value + (frame + 1) * delta) & 255
                                               for value, delta in zip(initial_angles, (1, 2, 3))))
                        assert angles == expected_angles
                        observed_angles.add(angles)
                    if pc == 0xD41B:
                        # Наблюдение входного контура не заменяет ни отсечение, ни саму заливку.
                        size, mode = memory[0xC22B], memory[0xC23B]
                        raw = memory[0xC800:0xC800 + size]
                        assert size % 2 == 0
                        vertices = list(zip(raw[0::2], raw[1::2]))
                        if size < 6 or any(x > 111 or y > 71 for x, y in vertices) or mode > 4:
                            if len(violations) < 32:
                                violations.append(dict(selector=selector, model=model, frame=frame,
                                                       size=size, mode=mode, vertices=vertices))
                        for x, y in vertices:
                            minimum_x, maximum_x = min(minimum_x, x), max(maximum_x, x)
                            minimum_y, maximum_y = min(minimum_y, y), max(maximum_y, y)
                        modes[mode] += 1
                        lengths[size] += 1
                        profile_modes[mode] += 1
                        contours += 1
                    cpu.run()
                else:
                    raise AssertionError(('frame_limit', selector, model, frame, hex(r[PC])))
                assert r[SP] == 0x8000
                assert bytes(memory[0xC000:0xC200]) == initial_masks
                total_steps += steps
                total_frames += 1
            assert len(observed_angles) == period
            orbit_base = bytes((8, initial_angles[1], 0)) if special else initial_angles
            final_angles = bytes(memory[0xCDC7:0xCDCA])
            assert final_angles == orbit_base
            total_contours += contours
            profiles.append(dict(selector=selector, model=model, frames=period,
                angle_states=period, initial_angles=list(initial_angles), orbit_base=list(orbit_base),
                final_angles=list(final_angles), angles_returned_to_initial=final_angles == initial_angles,
                angles_returned_to_orbit_base=True, contours=contours,
                coordinate_envelope=[minimum_x, maximum_x, minimum_y, maximum_y],
                modes=dict(sorted(profile_modes.items())), all_512_mask_bytes_preserved=True))
            print(json.dumps(dict(models_checked=len(profiles), frames=total_frames, contours=total_contours)), flush=True)
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), allocation_sha256=allocations,
        helper_source_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
                              for name in ('ProbePreviewPolygon.py', 'CheckRowHighlight.py')},
        original_D3D_instructions_checked=d3d_instructions, profiles=profiles,
        CPU_frames=total_frames, CPU_steps=total_steps, observed_contours=total_contours,
        fill_mode_counts=dict(sorted(modes.items())), contour_byte_counts=dict(sorted(lengths.items())),
        observed_sufficient_coordinate_and_mode_condition_violations=violations,
        violations_stored_at_most=32, all_observed_coordinate_mode_and_size_conditions_met=not violations,
        initial_clip_bounds=dict(min_x=0, max_x=111, min_y=0, max_y=71),
        initial_screen_origin=dict(x=88, y=80), initial_scene_matrix_from_original_boot=True,
        input_A=int(special), frames_per_model=period,
        general_orientation_step_period_256_checked=not special,
        special_A_1_same_initial_second_parity_orbit_checked=special,
        special_A_1_branch_exhausted=False,
        all_512_mask_bytes_preserved=True, fill_and_clipping_not_stubbed=True,
        flat_bank4_fixture=True, physical_paging_executed=False,
        EI_executed_but_interrupt_delivery_disabled=True,
        convexity_and_chain_contracts_independently_proved=False,
        arbitrary_windows_matrices_frames_or_global_extra_mask_nonuse_proved=False,
        assembly_executed=False, native_execution=False)
    assert total_frames == 11 * period and total_contours > 0
    report_name = ('PreviewSpecialRotationContourDomainVerification.json' if special
                   else 'PreviewRotationContourDomainVerification.json')
    (reports / report_name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, frames=total_frames, contours=total_contours,
                         conditions_met=not violations, all_masks_preserved=True)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--special', action='store_true', help='Проверить период исходной ветви A=1')
    check(special=parser.parse_args().special)
