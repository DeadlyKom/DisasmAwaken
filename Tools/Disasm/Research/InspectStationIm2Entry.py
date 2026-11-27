"""Исходная таблица IM2 и принудительное принятие IRQ при наблюдённых SP.

Документация: ../../../Docs/StationInterrupt.md#вход-im2-и-аппаратная-запись-pc
"""
from hashlib import sha256
import json
from pathlib import Path

from ProbePreviewPolygon import context, ROOT
from CheckStationIrqD3DBank import ObservedBank, BankedPorts
from CheckRowHighlight import make_context
from CheckScreenUpdate import put
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers
from skoolkit.simutils import PC, SP, I, IFF, IM, T


def prepare_input_profile(memory, *, clear_screen=True):
    """Прежняя ограниченная фикстура ввода, экран можно сохранить из снимка кадра."""
    values = {0x6306: 0x14, 0x99B2: 0, 0x9B62: 0x81, 0x9B72: 0x5A,
              0x9B16: 0, 0x9B7E: 1, 0x66CD: 2, 0x66CF: 191, 0x66D1: 255,
              0x6639: 0, 0x65A8: 0, 0x65CC: 0, 0x65D1: 5, 0x6548: 0xA5}
    for address, value in values.items():
        memory[address] = value
    put(memory, 0x65C7, [0, 0])
    put(memory, 0x6585, [0] * 7 + [43, 212])
    put(memory, 0x6307, [100, 100])
    put(memory, 0x8600, [0] * 768)
    if clear_screen:
        put(memory, 0x4000, [0x96] * 6912)


def inspect_banked_returns(disk, entries, initialization, cases, *, sequence=False):
    """Немузыкальный ISR, исходный D3D и действительная аппаратная запись PC."""
    station, _, banks = make_context()
    assert bytes(station) == disk[entries[4]['offset']:entries[4]['offset'] + len(station)]
    allocated = entries[6]['allocated_length']
    banks[4][:allocated] = disk[entries[6]['offset']:entries[6]['offset'] + allocated]
    bindings = [tuple(station[address - 0x6000:address - 0x6000 + 2])
                for address in range(0x99B6, 0x99C2, 2)]
    results = []
    sequence_prefixes, sequence_suffixes = [], []
    for ordinal, case in enumerate(cases):
        if not sequence or ordinal == 0:
            memory = ObservedBank(banks=[bank.copy() for bank in banks], out7ffd=0x14)
            cpu = Simulator(memory)
            memory.cpu, memory.reads, memory.writes = cpu, [], []
            ports = BankedPorts(bindings, 0, 0xA5)
            ports.memory = memory
            cpu.set_tracer(ports)
            put(memory, 0x4195, initialization)
            cpu.run(start=0x4195, stop=0x41B1)
            # Подготовка того же ограниченного состояния ввода, что и в проверке банка D3D.
            prepare_input_profile(memory)
        # Использование снимка регистров либо прежнего контрольного набора, RAM кадра здесь не воспроизводится.
        initial = case['registers'].copy() if 'registers' in case else get_registers({'PC': case['PC'], 'SP': case['SP'], 'I': 0x80,
                                 'IY': 0x5C3A, 'IX': 0x2468,
                                 'HL': 0x1357, 'DE': 0x247A, 'BC': 0x36C9, 'AF': 0xA5CF,
                                 '^HL': 0x369C, '^DE': 0x47AD, '^BC': 0x58BE, '^AF': 0x69CF}, None, False)
        initial[I] = 0x80
        if not sequence or ordinal == 0:
            cpu.registers[:] = initial
            cpu.registers[IM], cpu.registers[IFF] = 2, 1
        else:
            assert cpu.registers[PC] == case['PC'] and cpu.registers[SP] == case['SP']
        initial = cpu.registers.copy()
        assert initial[I] == 0x80
        assert list(memory[0x8181:0x8184]) == [0xC3, 0xEA, 0x9A]
        before = bytes(memory.banks[4])
        expected = bytearray(before)
        for address, value in zip(case['hardware_PC_addresses'], case['written_bytes']):
            if address >= 0xC000:
                expected[address - 0xC000] = value
        memory.recording = True
        memory.reads.clear()
        memory.writes.clear()
        ports.outputs.clear()
        ports.reads.clear()
        assert cpu.accept_interrupt(cpu.registers, memory, 0x4195)
        assert cpu.registers[PC] == 0x8181
        hardware_writes = memory.writes.copy()
        memory.writes.clear()
        trace = []
        divider_before = memory[0x9B7E]
        for steps in range(20000):
            if cpu.registers[PC] == case['PC']:
                break
            pc, before_T = cpu.registers[PC], cpu.registers[T]
            cpu.run()
            if sequence:
                trace.append((pc, cpu.registers[T] - before_T))
        else:
            raise AssertionError(('ISR не вернулся', case))
        memory.recording = False
        assert cpu.registers[SP] == case['SP'] and cpu.registers[IFF] == 1
        assert cpu.registers[IM] == 2 and memory.o7ffd == memory[0x6306] == 0x14
        assert all(cpu.registers[index] == initial[index]
                   for index in (*range(12), *range(16, 24), I))
        expected_addresses = [address for address in case['hardware_PC_addresses'] if address >= 0xC000]
        assert [row[1] for row in hardware_writes] == expected_addresses
        assert [row[1] for row in memory.reads] == expected_addresses
        assert memory.writes == [] and bytes(memory.banks[4]) == expected
        assert [value for port, value in ports.outputs if port == 0x7FFD] == [0x10, 0x14]
        results.append(dict(SP=case['SP'], PC=case['PC'], ISR_steps=steps,
                            hardware_vector_and_ISR_base_T=cpu.registers[T] - initial[T],
                            hardware_bank4_writes=len(hardware_writes),
                            ISR_bank4_reads=len(memory.reads), ISR_bank4_writes=0,
                            final_bank4_changed_addresses=[0xC000 + index for index, (a, b)
                                in enumerate(zip(before, expected)) if a != b],
                            registers_and_SP_restored=True))
        if sequence:
            clock_start = next(index for index, row in enumerate(trace) if row[0] == 0x9B7D)
            clock_end = next(index for index, row in enumerate(trace) if row[0] == 0x9BB6)
            sequence_prefixes.append(trace[:clock_start])
            sequence_suffixes.append(trace[clock_end:])
            results[-1].update(ordinal=ordinal + 1, divider_before=divider_before,
                divider_after=memory[0x9B7E],
                clock_path=[dict(PC=pc, base_T=t) for pc, t in trace[clock_start:clock_end]],
                clock_base_T=sum(t for _, t in trace[clock_start:clock_end]))
    return dict(cases=results, mode=0, supplied_input_bits=0, pointer_owner=0,
                pointer_update_blocked=False, interrupted_frame_state_recreated=False,
                actual_frame_register_contexts_supplied=all('registers' in case for case in cases),
                original_D3D_allocated_bytes=allocated, hardware_PC_word_preserved=True,
                D3D_continuation_executed=False,
                consecutive_ISR_state_preserved=sequence,
                equal_prefix_paths_and_base_T=(all(row == sequence_prefixes[0] for row in sequence_prefixes)
                                              if sequence else None),
                equal_suffix_paths_and_base_T=(all(row == sequence_suffixes[0] for row in sequence_suffixes)
                                              if sequence else None))


def inspect_callback_prefixes(disk, entries, flow):
    """Время двух исходных продолжений после HALT до первой инструкции E07F."""
    _, _, banks = make_context()
    rows = {row['address']: row for group in flow if group['name'] == 'Station'
            for row in group['instructions']}
    results = []
    for start, page, expected_T in ((0x68C0, 0x14, 30), (0x6900, 0x10, 163)):
        memory = ObservedBank(banks=[bank.copy() for bank in banks], out7ffd=page)
        cpu = Simulator(memory)
        memory.cpu = cpu
        ports = BankedPorts([], 0, 0)
        ports.memory = memory
        cpu.set_tracer(ports)
        memory[0x6306] = page
        cpu.registers[:] = get_registers({'PC': start, 'SP': 0xBFFE}, {'iff': 1}, False)
        for steps in range(100):
            pc = cpu.registers[PC]
            if pc == 0xE07F:
                break
            row = rows[pc]
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert bytes(memory[pc:pc + len(raw)]) == raw == disk[offset:offset + len(raw)]
            cpu.run()
        else:
            raise AssertionError(('Не достигнут E07F', start))
        assert cpu.registers[T] == expected_T and cpu.registers[IFF] == 1
        assert memory.o7ffd == 0x14
        results.append(dict(start=start, D3D_entry=0xE07F, base_T=cpu.registers[T],
                            instructions=steps, IRQ_delivered=False))
    return results


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    boot = next(group['instructions'] for group in flow if group['name'] == 'StationBoot')
    initialization = bytearray()
    for row in boot:
        if 0x4195 <= row['address'] < 0x41B1:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            assert row['address'] == 0x4195 + len(initialization)
            initialization.extend(raw)
    assert len(initialization) == 28
    # Проверка исходного завершения настройки режима, без исполнения предшествующих загрузок ресурсов.
    for address, raw in ((0x42AF, bytes.fromhex('ed5e')),
                         (0x42B1, bytes.fromhex('fb'))):
        row = next(row for row in boot if row['address'] == address)
        offset = entries[row['slot']]['offset'] + row['offset']
        assert bytes.fromhex(row['hex']) == raw == disk[offset:offset + len(raw)]
    memory, cpu, _ = context()
    memory[0x4195:0x41B1] = initialization
    cpu.run(start=0x4195, stop=0x41B1)
    assert cpu.registers[I] == 0x80 and cpu.registers[IFF] == 0
    assert all(memory[address] == 0x81 for address in range(0x8000, 0x8101))
    assert list(memory[0x8181:0x8184]) == [0xC3, 0xEA, 0x9A]
    assert all(memory[0x8000 + bus] + 256 * memory[0x8001 + bus] == 0x8181
               for bus in range(256))
    timing_bytes = (reports / 'PreviewFrameStackTimingInspection.json').read_bytes()
    timing = json.loads(timing_bytes)
    assert timing['passed'] and timing['original_disk_sha256'] == manifest['sha256']
    assert timing['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert timing['source_script_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewFrameStackTiming.py').read_bytes()).hexdigest()
    # Поиск различных пар SP/PC среди первых и последних наблюдённых наложений.
    events = {(0x7FFE, 0xE07F), (0xFFE0, 0xD4DC), (0xFFDA, 0xE869)}
    for case in timing['cases']:
        for name in ('first_hypothetical_overlap', 'last_hypothetical_overlap'):
            events.update((event['SP'], event['pc']) for event in case[name].values())
    cases = []
    for sp, pc in sorted(events):
        low, high = (sp - 2) & 65535, (sp - 1) & 65535
        assert low >= 0x4000 and high >= 0x4000
        assert not {low, high}.intersection(range(0x8000, 0x8101))
        assert not {low, high}.intersection(range(0x8181, 0x8184))
        previous = memory[low], memory[high]
        registers = cpu.registers
        registers[SP], registers[PC] = sp, pc
        registers[I], registers[IM], registers[IFF], registers[T] = 0x80, 2, 1, 0
        memory.writes, memory.recording = [], True
        # Принудительное принятие вне задержки EI, prev_pc указывает на проверенный DI.
        assert cpu.accept_interrupt(registers, memory, 0x4195)
        assert registers[PC] == 0x8181 and registers[SP] == low
        assert registers[IFF] == 0 and registers[T] == 19
        assert memory.writes == [(low, pc & 255), (high, pc >> 8)]
        # Исполнение только исходного JP-вектора, тело ISR здесь не запускается.
        cpu.run()
        assert registers[PC] == 0x9AEA and registers[SP] == low
        assert registers[IFF] == 0 and registers[T] == 29
        assert memory.writes == [(low, pc & 255), (high, pc >> 8)]
        memory.recording = False
        cases.append(dict(SP=sp, PC=pc, hardware_PC_addresses=[low, high],
                          written_bytes=[pc & 255, pc >> 8], ISR_entry=registers[PC]))
        memory[low], memory[high] = previous
    banked_returns = inspect_banked_returns(disk, entries, initialization, cases)
    callback_prefixes = inspect_callback_prefixes(disk, entries, flow)
    # Чтение настоящих регистров границ первого IRQ, фиксированное состояние ввода ISR остаётся прежним.
    liveness_path = reports / 'PreviewPushPcLivenessInspection.json'
    liveness_bytes = liveness_path.read_bytes()
    liveness = json.loads(liveness_bytes)
    assert liveness['passed'] and liveness['original_disk_sha256'] == sha256(disk).hexdigest()
    assert liveness['timing_report_sha256'] == sha256(timing_bytes).hexdigest()
    assert liveness['source_script_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewPushPcLiveness.py').read_bytes()).hexdigest()
    projector_cases = []
    for row in liveness['first_periodic_IRQ_data_liveness']['contexts']:
        registers = row['registers']
        pc, sp = registers[PC], registers[SP]
        assert row['hardware_PC_addresses'] == [(sp - 2) & 65535, (sp - 1) & 65535]
        projector_cases.append(dict(PC=pc, SP=sp, registers=registers,
            hardware_PC_addresses=row['hardware_PC_addresses'], written_bytes=[pc & 255, pc >> 8]))
    assert len(projector_cases) == 556
    projector_returns = inspect_banked_returns(disk, entries, initialization, projector_cases)
    assert all(row['hardware_vector_and_ISR_base_T'] == 3405 for row in projector_returns['cases'])
    consecutive_returns = inspect_banked_returns(disk, entries, initialization,
        [projector_cases[0]] * 52, sequence=True)
    assert [row['hardware_vector_and_ISR_base_T'] for row in consecutive_returns['cases']] == [
        3405 if index in (0, 50) else 3211 for index in range(52)]
    assert consecutive_returns['equal_prefix_paths_and_base_T']
    assert consecutive_returns['equal_suffix_paths_and_base_T']
    assert [row['clock_base_T'] for row in consecutive_returns['cases']] == [
        230 if index in (0, 50) else 36 for index in range(52)]
    report = dict(passed=True, original_disk_sha256=sha256(disk).hexdigest(),
                  control_flow_sha256=sha256(flow_bytes).hexdigest(),
                  timing_report_sha256=sha256(timing_bytes).hexdigest(),
                  source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  original_initialization_bytes=28, vector_bus_values=256,
                  vector_target=0x8181, ISR_entry=0x9AEA, cases=cases,
                  forced_IRQ_acceptance=True, IRQ_phase_modeled=False,
                  EI_delay_excluded=True, flat_entry_ISR_body_executed=False,
                  banked_returns=banked_returns, callback_prefixes=callback_prefixes,
                  projector_liveness_report_sha256=sha256(liveness_bytes).hexdigest(),
                  projector_first_IRQ_banked_returns=projector_returns,
                  consecutive_nonmusical_returns=consecutive_returns,
                  assembly_executed=False,
                  native_execution=False)
    (reports / 'StationIm2EntryInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return dict(passed=True, vector_bus_values=256, forced_entry_cases=len(cases),
                banked_ISR_returns=len(banked_returns['cases']),
                projector_first_IRQ_returns=len(projector_returns['cases']),
                consecutive_nonmusical_returns=len(consecutive_returns['cases']))


if __name__ == '__main__':
    print(json.dumps(inspect(), ensure_ascii=False))
