"""Полный кадр с периодическими IM2, группировка только совпадающих расписаний.

Документация: ../../../Docs/PreviewFrame.md#периодические-irq-в-полном-кадре
"""
from bisect import bisect_left
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from InspectPreviewPushPcLiveness import inspect_periodic_data
from InspectStationIm2Entry import prepare_input_profile
from CheckStationIrqD3DBank import ObservedBank, BankedPorts
from CheckRowHighlight import make_context
from CheckScreenUpdate import put
from CheckIntro import ROOT
from skoolkit.simulator import Simulator
from skoolkit.simutils import PC, SP, I, IFF, IM, T, R


PERIOD, PULSE = 71680, 32
PHYSICAL = [*range(12), SP, I, *range(16, 24), PC, IFF, IM]


def schedule(trace, continuation, phase):
    """Расписание по исходному пути, его предпосылки проверяются в каждом исполнении ISR."""
    eligible = [(index, row[1]) for index, row in enumerate(trace) if row[3] and not row[4]]
    times = [row[1] for row in eligible]
    events, overhead = [], 0
    for pulse in range(1, 32):
        start = pulse * PERIOD - 3405 - continuation - phase - overhead
        position = bisect_left(times, start)
        if position == len(times):
            return tuple(events)
        index, base_T = eligible[position]
        elapsed = base_T + overhead + 3405 + continuation + phase
        if elapsed < pulse * PERIOD + PULSE:
            assert not events or index > events[-1]
            events.append(index)
            overhead += 3405 if len(events) == 1 else 3211
    raise AssertionError('Не ограничено число импульсов в кадре')


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    timing_bytes = (reports / 'PreviewFrameStackTimingInspection.json').read_bytes()
    timing = json.loads(timing_bytes)
    assert timing['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    allowed, matrix, im2 = {}, bytearray(), bytearray()
    for group in json.loads(flow_bytes):
        for row in group['instructions']:
            boot = group['name'] == 'StationBoot'
            if not (group['name'] == 'D3D'
                    or group['name'] == 'Station' and 0x6364 <= row['address'] < 0x6396
                    or boot and (0x40E0 <= row['address'] < 0x4107 or 0x4195 <= row['address'] < 0x41B1)):
                continue
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            allowed[row['address']] = raw
            if boot:
                (matrix if row['address'] < 0x4107 else im2).extend(raw)
    assert len(matrix) == 39 and len(im2) == 28
    _, _, template = make_context()
    cases, groups = [], []

    def frame(flat_memory, registers, case_index):
        # Копирование снимка начала кадра, дальнейшие ветви не меняют исходную последовательность моделей.
        flat = list(flat_memory)
        banks = [bank.copy() for bank in template]
        banks[5], banks[2], banks[4] = flat[0x4000:0x8000], flat[0x8000:0xC000], flat[0xC000:]

        def machine():
            memory = ObservedBank(banks=[bank.copy() for bank in banks], out7ffd=0x14)
            cpu = Simulator(memory)
            memory.cpu, memory.reads, memory.writes = cpu, [], []
            ports = BankedPorts([tuple(memory[a:a + 2]) for a in range(0x99B6, 0x99C2, 2)], 0, 0xA5)
            ports.memory = memory
            cpu.set_tracer(ports)
            saved = list(memory[0x4195:0x41B1])
            put(memory, 0x4195, im2)
            cpu.run(start=0x4195, stop=0x41B1)
            put(memory, 0x4195, saved)
            prepare_input_profile(memory, clear_screen=False)
            cpu.registers[:] = registers
            cpu.registers[I], cpu.registers[IM], cpu.registers[IFF] = 0x80, 2, 1
            return memory, cpu

        normal_memory, normal = machine()
        trace, fills, previous_EI = [], [], False
        for _ in range(200000):
            r = normal.registers
            pc = r[PC]
            if pc == 0x3FFF:
                break
            assert pc in allowed
            trace.append((pc, r[T], r[SP], r[IFF], previous_EI))
            if pc in (0xDC0E, 0xDD6A):
                fills.append((len(trace) - 1, pc, r[0]))
            previous_EI = allowed[pc] == b'\xFB'
            normal.run()
        else:
            raise AssertionError('Не завершён исходный кадр')
        assert len(trace) == timing['cases'][case_index]['instructions']
        assert normal.registers[T] == timing['cases'][case_index]['base_T']
        schedules = {}
        for continuation in (30, 163):
            for phase in range(PULSE):
                schedules.setdefault(schedule(trace, continuation, phase), []).append([continuation, phase])
        for predicted, profiles in schedules.items():
            memory, cpu = machine()
            r = cpu.registers
            observed, observed_fills, overhead = [], [], 0
            previous_pc = 0x4195
            continuation, phase = profiles[0]
            for index, row in enumerate(trace):
                pc, base_T, expected_sp, expected_iff, previous_EI = row
                assert (r[PC], r[T], r[SP], r[IFF]) == (pc, base_T + overhead, expected_sp, expected_iff)
                elapsed = r[T] + 3405 + continuation + phase
                accepting = r[IFF] and not previous_EI and elapsed >= PERIOD and elapsed % PERIOD < PULSE
                assert bool(accepting) == (index in predicted)
                if accepting:
                    before = r.copy()
                    before_bank = bytes(memory.banks[4])
                    addresses = [(r[SP] - 2) & 65535, (r[SP] - 1) & 65535]
                    expected_bank = bytearray(before_bank)
                    for address, value in zip(addresses, (pc & 255, pc >> 8)):
                        if address >= 0xC000:
                            expected_bank[address - 0xC000] = value
                    memory.reads.clear()
                    memory.writes.clear()
                    prior_opcode = memory[previous_pc]
                    memory.recording = True
                    assert cpu.accept_interrupt(r, memory, previous_pc)
                    # Проверка служебного чтения prev_pc самим API, это не чтение тела ISR.
                    expected_API_reads = [(pc, previous_pc, prior_opcode)] if previous_pc >= 0xC000 else []
                    assert memory.reads == expected_API_reads
                    memory.reads.clear()
                    hardware_writes = memory.writes.copy()
                    memory.writes.clear()
                    for _ in range(20000):
                        if r[PC] == pc:
                            break
                        cpu.run()
                    else:
                        raise AssertionError('Периодический ISR не вернулся')
                    expected_addresses = [address for address in addresses if address >= 0xC000]
                    assert [x[1] for x in hardware_writes] == expected_addresses
                    assert [x[1] for x in memory.reads] == expected_addresses and not memory.writes
                    assert bytes(memory.banks[4]) == expected_bank
                    assert all(r[i] == before[i] for i in PHYSICAL)
                    cost = r[T] - before[T]
                    assert cost == (3405 if not observed else 3211)
                    overhead += cost
                    observed.append(dict(instruction=index, PC=pc, SP=before[SP], base_T=cost,
                                         hardware_PC_addresses=addresses,
                                         verified_previous_opcode_API_reads=len(expected_API_reads)))
                    memory.recording = False
                if pc in (0xDC0E, 0xDD6A):
                    observed_fills.append((index, pc, r[0]))
                cpu.run()
                previous_pc = pc
            assert r[PC] == 0x3FFF and r[SP] == 0x8000
            assert all(r[i] == normal.registers[i] for i in PHYSICAL)
            assert r[T] == normal.registers[T] + overhead
            differences = [(0xC000 + offset, old, new) for offset, (old, new) in
                enumerate(zip(normal_memory.banks[4], memory.banks[4])) if old != new]
            last_hardware = {address: (event['PC'] >> (8 * byte_index)) & 255
                for event in observed for byte_index, address in enumerate(event['hardware_PC_addresses'])}
            allocated_end = 0xC000 + entries[6]['allocated_length']
            assert all(address >= allocated_end and last_hardware.get(address) == new
                       for address, old, new in differences), (case_index, profiles, observed, differences[:24])
            assert observed_fills == fills and all(mode <= 4 for _, _, mode in fills)
            assert tuple(x['instruction'] for x in observed) == predicted
            groups.append(dict(case=case_index, profiles=profiles, IRQs=observed, added_base_T=overhead,
                full_foreground_PC_SP_IFF_and_base_T_matched=True, final_allocated_D3D_equal=True,
                full_bank4_difference_bytes=[dict(address=a, without_IRQ=old, with_IRQ=new)
                                             for a, old, new in differences],
                residual_differences_are_last_hardware_PC_bytes_outside_allocated_D3D=True,
                fill_mode_events_equal=True, final_R=r[R], normal_R=normal.registers[R],
                bitmap_difference_bytes=sum(a != b for a, b in
                    zip(memory.banks[5][:6912], normal_memory.banks[5][:6912]))))
        cases.append(dict(case=case_index, instructions=len(trace), groups=len(schedules), profiles=64,
            original_base_T=normal.registers[T], fill_modes=dict(Counter(mode for _, _, mode in fills)),
            final_D3D_sha256=sha256(bytes(normal_memory.banks[4])).hexdigest()))
        if len(cases) % 8 == 0:
            print(json.dumps(dict(completed_frames=len(cases), schedule_groups=len(groups))), flush=True)

    evidence = inspect_periodic_data(timing, matrix, set(allowed), on_frame=frame)
    assert len(cases) == 88 and sum(len(row['profiles']) for row in groups) == 5632
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(), timing_report_sha256=sha256(timing_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest() for name in
            ('InspectPreviewPushPcLiveness.py', 'InspectStationIm2Entry.py')},
        period_T=PERIOD, pulse_T=PULSE, preceding_ISR_profile_T=3405,
        phase_columns=['HALT_continuation_T', 'preceding_IRQ_acceptance_phase'],
        cases=cases, schedule_groups=groups, represented_profiles=5632,
        groups_verified=len(groups), actual_ISR_executions=sum(len(row['IRQs']) for row in groups),
        original_uninterrupted_liveness_check_passed=evidence['passed'],
        all_group_representatives_verified_instruction_by_instruction=True,
        predicted_ISR_times_verified_on_every_actual_entry=True,
        full_16K_bank4_equality_claimed=False,
        residual_work_RAM_liveness_globally_proved=False,
        full_fixed_RAM_equality_claimed=False, full_game_or_native_execution=False,
        limited_nonmusical_input_profile_prepared=True,
        arbitrary_entry_states_or_hardware_waits_covered=False, assembly_executed=False)
    (reports / 'PreviewPeriodicIrqVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', 'utf-8')
    print(json.dumps({key: result[key] for key in
        ('passed', 'represented_profiles', 'groups_verified', 'actual_ISR_executions')}))


if __name__ == '__main__':
    main()
