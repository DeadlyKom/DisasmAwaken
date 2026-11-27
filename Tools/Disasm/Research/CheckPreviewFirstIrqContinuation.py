"""Продолжение кадров после одного настоящего IM2 на границе проектора.

Документация: ../../../Docs/PreviewFrame.md#продолжение-кадра-после-первого-isr
"""
from hashlib import sha256
import json
from pathlib import Path
from collections import Counter

from InspectPreviewPushPcLiveness import inspect_periodic_data
from InspectStationIm2Entry import prepare_input_profile
from CheckStationIrqD3DBank import ObservedBank, BankedPorts
from CheckRowHighlight import make_context
from CheckScreenUpdate import put
from CheckIntro import ROOT
from skoolkit.simulator import Simulator
from skoolkit.simutils import PC, SP, I, IFF, IM, T, R


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    timing_bytes = (reports / 'PreviewFrameStackTimingInspection.json').read_bytes()
    timing = json.loads(timing_bytes)
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    assert timing['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert timing['source_script_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewFrameStackTiming.py').read_bytes()).hexdigest()
    entries = {row['slot']: row for row in manifest['entries']}
    allowed, matrix, im2 = set(), bytearray(), bytearray()
    for group in json.loads(flow_bytes):
        for row in group['instructions']:
            boot = group['name'] == 'StationBoot'
            selected = (group['name'] == 'D3D'
                or group['name'] == 'Station' and 0x6364 <= row['address'] < 0x6396
                or boot and (0x40E0 <= row['address'] < 0x4107 or 0x4195 <= row['address'] < 0x41B1))
            if not selected:
                continue
            raw = bytes.fromhex(row['hex'])
            position = entries[row['slot']]['offset'] + row['offset']
            assert disk[position:position + len(raw)] == raw
            allowed.add(row['address'])
            if boot:
                (matrix if row['address'] < 0x4107 else im2).extend(raw)
    assert len(matrix) == 39 and len(im2) == 28
    _, _, template = make_context()
    physical = [*range(12), SP, I, *range(16, 24), PC, IFF, IM]
    results = []
    fill_counts = Counter()

    def finish(cpu):
        path = []
        fill_modes = []
        for _ in range(200000):
            pc = cpu.registers[PC]
            if pc == 0x3FFF:
                return path, fill_modes
            assert pc in allowed
            if pc in (0xDC0E, 0xDD6A):
                fill_modes.append((len(path), pc, cpu.registers[0]))
            path.append(pc)
            cpu.run()
        raise AssertionError('Не завершено продолжение кадра')

    def candidate(flat_memory, context):
        # Копирование настоящей RAM границы в физические банки, без записи в наблюдаемый исходный проход.
        flat = list(flat_memory)
        banks = [bank.copy() for bank in template]
        banks[5], banks[2], banks[4] = flat[0x4000:0x8000], flat[0x8000:0xC000], flat[0xC000:]
        branches = []
        for interrupted in (False, True):
            memory = ObservedBank(banks=[bank.copy() for bank in banks], out7ffd=0x14)
            cpu = Simulator(memory)
            memory.cpu, memory.reads, memory.writes = cpu, [], []
            bindings = [tuple(memory[address:address + 2]) for address in range(0x99B6, 0x99C2, 2)]
            ports = BankedPorts(bindings, 0, 0xA5)
            ports.memory = memory
            cpu.set_tracer(ports)
            # Исполнение исходной настройки IM2 с восстановлением временно занятого фрагмента bitmap.
            saved = list(memory[0x4195:0x41B1])
            put(memory, 0x4195, im2)
            cpu.run(start=0x4195, stop=0x41B1)
            put(memory, 0x4195, saved)
            prepare_input_profile(memory, clear_screen=False)
            cpu.registers[:] = context['registers']
            cpu.registers[I], cpu.registers[IM], cpu.registers[IFF] = 0x80, 2, 1
            before = cpu.registers.copy()
            isr_T, isr_steps = 0, 0
            if interrupted:
                # Доставка одного аппаратного IRQ, тело ISR и возврат не подменяются.
                memory.recording = True
                assert cpu.accept_interrupt(cpu.registers, memory, 0x4195)
                assert [row[1] for row in memory.writes] == context['hardware_PC_addresses']
                memory.writes.clear()
                for isr_steps in range(20000):
                    if cpu.registers[PC] == before[PC]:
                        break
                    cpu.run()
                else:
                    raise AssertionError('ISR не вернулся к проектору')
                assert all(cpu.registers[index] == before[index] for index in physical)
                assert memory.writes == []
                assert [row[1] for row in memory.reads] == context['hardware_PC_addresses']
                isr_T = cpu.registers[T] - before[T]
                assert isr_T == 3405
                memory.recording = False
            path, fill_modes = finish(cpu)
            branches.append((memory, cpu.registers.copy(), path, isr_T, isr_steps, fill_modes))
        # Сравнение полного пути, физических регистров и всех байтов банка D3D после возврата кадра.
        normal, irq = branches
        assert normal[2] == irq[2]
        assert all(normal[1][index] == irq[1][index] for index in physical)
        assert irq[1][T] - normal[1][T] == 3405
        assert bytes(normal[0].banks[4]) == bytes(irq[0].banks[4])
        assert normal[1][SP] == irq[1][SP] == 0x8000
        assert normal[5] == irq[5] and all(mode <= 4 for _, _, mode in irq[5])
        modes = Counter(mode for _, _, mode in irq[5])
        fill_counts.update(modes)
        results.append(dict(context=len(results), case=context['case'], profile_count=context['profile_count'],
            PC=before[PC], SP=before[SP], continuation_instructions=len(normal[2]),
            bank4_sha256=sha256(bytes(normal[0].banks[4])).hexdigest(),
            ISR_steps=irq[4], added_base_T=3405,
            final_R_without_IRQ=normal[1][R], final_R_with_IRQ=irq[1][R],
            bitmap_difference_bytes=sum(a != b for a, b in zip(normal[0].banks[5][:6912], irq[0].banks[5][:6912])),
            final_16K_D3D_equal=True, physical_registers_except_R_equal=True,
            observed_fill_mode_counts=dict(sorted(modes.items())),
            fill_mode_events_equal=True,
            continuation_PC_paths_equal=True))

    liveness = inspect_periodic_data(timing, matrix, allowed, on_candidate=candidate)
    assert len(results) == len(liveness['contexts']) == 556
    assert sum(row['profile_count'] for row in results) == 4096
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(), timing_report_sha256=sha256(timing_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
                       for name in ('InspectPreviewPushPcLiveness.py', 'InspectStationIm2Entry.py')},
        contexts=results, completed_contexts=556, represented_periodic_profiles=4096,
        complete_checkpoint_RAM_copied=True, limited_ISR_input_profile_prepared=True,
        original_checkpoint_bitmap_preserved_before_IRQ=True,
        actual_ISR_and_single_hardware_IRQ_executed=True, physical_banking_modeled=True,
        all_final_D3D_bytes_and_continuation_paths_equal=True,
        observed_fill_mode_counts=dict(sorted(fill_counts.items())),
        original_header_fill_mode_events_equal=True,
        fill_modes_5_to_7_observed=False,
        full_fixed_RAM_or_bitmap_equality_required=False,
        R_and_time_excluded_from_restored_physical_register_comparison=True,
        subsequent_IRQs_delivered=False, full_game_or_native_execution=False,
        assembly_executed=False)
    (reports / 'PreviewFirstIrqContinuationVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', 'utf-8')
    print(json.dumps({key: result[key] for key in
        ('passed', 'completed_contexts', 'represented_periodic_profiles',
         'all_final_D3D_bytes_and_continuation_paths_equal', 'subsequent_IRQs_delivered')}))


if __name__ == '__main__':
    main()
