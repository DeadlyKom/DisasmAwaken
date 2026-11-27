"""Периодический IM2 на полном угловом замыкании подготовленных моделей.

Документация: ../../../Docs/PreviewFrame.md#периодический-im2-на-полном-угловом-замыкании
"""
from array import array
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
import json
from pathlib import Path

from CheckPreviewPeriodicEngine import (
    PeriodicFixture, original_fragments, ROOT, RETURN, LIMIT, PERIOD, PULSE)
from CheckPreviewMixedFrameFillDomain import states
from skoolkit import CSimulator
from skoolkit.simutils import PC, SP, T
import skoolkit.csimulator as csimulator


class ReusableFrame:
    def __init__(self, fixture):
        self.fixture = fixture
        self.snapshots = [[bytes(bank) for bank in banks] for banks in fixture.banks]
        self.memory, self.cpu, self.ports = fixture.make(CSimulator, (0, 0, 0), 0, 0, 30, 0)
        self.seed = array(self.cpu.registers.typecode, self.cpu.registers)

    def reset(self, state, accumulator, phase):
        # Восстановление физических банков на месте сохраняет связи отображённого окна.
        for target, snapshot in zip(self.memory.banks, self.snapshots[phase]):
            target[:] = snapshot
        self.memory.out7ffd(0x14)
        self.memory.banks[4][0xDC7:0xDCA] = bytes(state)
        self.cpu.registers[:] = self.seed
        self.cpu.registers[0] = accumulator
        self.ports.ay[:] = [0] * 16
        self.ports.ay[7:11] = [0xA5, 7, 8, 9]
        self.ports.selected = self.ports.outfffd = 0
        self.ports.out7ffd = 0x14
        self.ports.border = self.ports.outfe = 0
        self.ports.reads.clear()
        self.ports.outputs.clear()

    def result(self, operations):
        return (list(self.cpu.registers), [bytes(bank) for bank in self.memory.banks],
                list(self.ports.reads), list(self.ports.outputs), operations)

    def run(self, interrupts):
        condition, operations = self.cpu.trace(self.cpu.registers[PC], RETURN, LIMIT, 0,
            interrupts, None, None, None, None, None)
        assert condition == 3 and self.cpu.registers[PC] == RETURN
        assert self.cpu.registers[SP] == 0x8000
        return operations


def profile(task):
    width, height, origin, selector, model, fragments = task
    fixture = PeriodicFixture(fragments, selector, model, width, height, origin)
    bench = ReusableFrame(fixture)
    modes, irq_counts = Counter(), Counter()
    frames = controls = 0
    # Проверка повторного использования против свежего снимка, включая состояние портов.
    for state, accumulator, phase in (((0, 0, 0), 0, 0), ((9, 4, 3), 1, 2),
                                       ((47, 30, 117), 0, 1)):
        memory, cpu, ports = fixture.make(CSimulator, state, accumulator, phase, 30, 0)
        condition, operations = cpu.trace(cpu.registers[PC], RETURN, LIMIT, 0, True,
            None, None, None, None, None)
        assert condition == 3
        expected = (list(cpu.registers), [bytes(bank) for bank in memory.banks],
                    ports.reads, ports.outputs, operations)
        bench.reset(state, accumulator, phase)
        assert bench.result(bench.run(True)) == expected
        controls += 1
    for state in states():
        phases = [1 if state[1] & 2 else 2]
        if state == (0, 0, 0):
            phases.insert(0, 0)
        for phase in phases:
            for accumulator in (0, 1):
                witness = dict(window=[width, height], origin=list(origin), selector=selector,
                    model=model, angles=list(state), header_phase=phase, accumulator=accumulator)
                bench.reset(state, accumulator, phase)
                operations = bench.run(True)
                final = bench.result(operations)
                final_T = bench.cpu.registers[T]
                paging = [value for port, value in bench.ports.outputs if port == 0x7FFD]
                assert len(paging) % 2 == 0 and paging == [0x10, 0x14] * (len(paging) // 2)
                irq_counts[len(paging) // 2] += 1
                # Наблюдение входов заливки без изменения байтов исполняемых команд.
                bench.reset(state, accumulator, phase)
                observed_operations = 0
                while True:
                    condition, count = bench.cpu.trace(bench.cpu.registers[PC], 0xD41B,
                        LIMIT, final_T, True, None, None, None, None, None)
                    observed_operations += count
                    if bench.cpu.registers[PC] == RETURN and bench.cpu.registers[T] == final_T:
                        break
                    assert condition == 3 and bench.cpu.registers[PC] == 0xD41B, witness
                    assert observed_operations <= LIMIT, witness
                    mode = bench.memory[0xC23B]
                    modes[mode] += 1
                    if mode >= 5:
                        return dict(passed=False, witness=witness, reason='extra_fill_mode',
                            mode=mode, completed_frames=frames)
                assert bench.result(observed_operations) == final, witness
                # Сравнение графики с тем же банковым кадром без доставки прерываний.
                bench.reset(state, accumulator, phase)
                bench.run(False)
                differences = sum(a != b for a, b in zip(bench.memory.banks[5][:6912], final[1][5][:6912]))
                if differences:
                    return dict(passed=False, witness=witness, reason='IRQ_image_difference',
                        differing_bytes=differences, completed_frames=frames)
                frames += 1
    assert frames == 66050
    return dict(passed=True, window=[width, height], origin=list(origin), selector=selector,
        model=model, completed_frames=frames, fresh_snapshot_controls=controls,
        fill_modes=dict(modes), IRQ_count_distribution=dict(irq_counts),
        all_observers_equal=True, all_bitmap_and_attributes_equal=True)


def main():
    fragments, disk_hash, flow_hash = original_fragments()
    tasks = [(w, h, origin, selector, model, fragments)
        for w, h, origin in ((128, 96, (0, 0)), (111, 71, (56, 64)))
        for selector, count in ((0, 7), (1, 4)) for model in range(count)]
    results = []
    with ProcessPoolExecutor(max_workers=2) as pool:
        pending = [pool.submit(profile, task) for task in tasks]
        for future in as_completed(pending):
            row = future.result()
            results.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
    result = dict(passed=len(results) == 22 and all(row['passed'] for row in results),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=disk_hash, control_flow_sha256=flow_hash,
        helper_sha256={name: sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
            for name in ('CheckPreviewPeriodicEngine.py', 'CheckPreviewMixedFrameFillDomain.py',
                         'ProbePreviewPolygon.py', 'CheckRowHighlight.py', 'CheckStationIrqD3DBank.py',
                         'InspectStationIm2Entry.py', 'CheckStationInterrupt.py', 'CheckPointerInputs.py')},
        accelerator_binary_name=Path(csimulator.__file__).name,
        accelerator_binary_sha256=sha256(Path(csimulator.__file__).read_bytes()).hexdigest(),
        period=PERIOD, pulse=PULSE, initial_T=3435, continuation=30, acceptance_phase=0,
        angle_states=33024, joint_angle_header_states=33025, profiles=results,
        completed_frames=sum(row['completed_frames'] for row in results),
        actual_station_IM2_executed=True, prepared_nonmusic_input_profile=True,
        all_clock_phases_covered=False, assembly_executed=False, native_execution=False)
    path = ROOT / 'Tools/Disasm/Reports/PreviewPeriodicMixedAnglesVerification.json'
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=result['passed'], frames=result['completed_frames'])), flush=True)


if __name__ == '__main__':
    main()
