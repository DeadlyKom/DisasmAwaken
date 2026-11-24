"""Исходный селектор и настоящий станционный ISR в окне между тенью и OUT.

Документация: ../../../Docs/StationInterrupt.md#irq-между-тенью-страницы-и-out
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckStationIrqD3DBank import BankedPorts
from CheckRowHighlight import ROOT, make_context
from CheckMusic import Simulator, get_registers, PC, SP
from InspectStationLangIrqComposition import inspect as inspect_stable_irq
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import IFF, I, IM


class Memory(SliceableMemory):
    recording = False

    def __setitem__(self, address, value):
        if isinstance(address, slice):
            for index, byte in zip(range(*address.indices(65536)), value):
                self[index] = byte
            return
        if self.recording and self.o7ffd & 7 == 6 and address >= 0xC000:
            self.lang_writes.append((self.cpu.registers[PC], address, value))
        super().__setitem__(address, value)


def check():
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    stable = inspect_stable_irq()
    assert stable['physical_LANG_bank6_preserved_by_whole_ISR_under_conditions']
    stable_path = 'Tools/Disasm/Reports/StationLangIrqCompositionInspection.json'
    stable_digest = sha256((ROOT / stable_path).read_bytes()).hexdigest()
    entries = {entry['slot']: entry for entry in manifest['entries']}
    station, _, banks = make_context()
    assert bytes(station) == disk[entries[4]['offset']:entries[4]['offset'] + entries[4]['allocated_length']]
    lang = disk[entries[5]['offset']:entries[5]['offset'] + entries[5]['allocated_length']]
    assert entries[5]['name'] == 'LANG' and len(lang) == 4096
    banks[6] = [(index * 73 + 19) & 255 for index in range(0x4000)]
    banks[6][:len(lang)] = lang
    music = disk[entries[10]['offset']:entries[10]['offset'] + entries[10]['allocated_length']]
    banks[3][0x1B00:0x1B00 + len(music)] = music
    bindings = [tuple(station[address - 0x6000:address - 0x6000 + 2])
                for address in range(0x99B6, 0x99C2, 2)]
    prepared = Memory(banks=[bank.copy() for bank in banks], out7ffd=0x13)
    prepared_cpu = Simulator(prepared)
    prepared.cpu, prepared.lang_writes = prepared_cpu, []
    prepared_ports = BankedPorts(bindings, 1, 0xA5)
    prepared_ports.memory = prepared
    prepared_cpu.set_tracer(prepared_ports)
    flow_data = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    station_code = {row['address']: row for group in json.loads(flow_data) if group['name'] == 'Station'
                    for row in group['instructions']}
    expected_driver = {0x639F: 'PUSH BC', 0x63A0: 'LD (#6306),A', 0x63A3: 'LD BC,#7FFD',
                       0x63A6: 'OUT (C),A', 0x63A8: 'POP BC', 0x63A9: 'RET'}
    for pc, operation in expected_driver.items():
        row = station_code[pc]
        raw = bytes.fromhex(row['hex'])
        assert row['operation'] == operation
        assert bytes(prepared[pc:pc + len(raw)]) == raw
        assert station[row['offset']:row['offset'] + len(raw)] == raw
    # Проверка эквивалентности префикса IRQ, прежний верхний банк не читается до подключения банка 0.
    prefix = [station_code[pc] for first, last in ((0x9AEA, 0x9B06), (0x6396, 0x63A6))
              for pc in sorted(station_code) if first <= pc <= last]
    for row in prefix:
        pc, operation = row['address'], row['operation']
        assert 0x4000 <= pc < 0xC000
        assert not operation.startswith(('IN ', 'INI', 'IND', 'HALT', 'EI', 'LD A,R', 'LD A,I'))
        for operand in re.findall(r'\(([^)]+)\)', operation):
            if operation == 'OUT (C),A':
                assert pc == 0x63A6 and operand == 'C'
            else:
                assert operand.startswith('#') and 0x4000 <= int(operand[1:], 16) < 0xC000
        if operation.startswith('CALL '):
            assert pc == 0x9B06 and operation == 'CALL #6396'
        assert not operation.startswith(('JP ', 'JR ', 'RET', 'RST', 'DJNZ'))
    assert prefix[-1]['address'] == 0x63A6
    prepared[0xBFFE:0xC000] = [0xFF, 0x3F]
    prepared_cpu.registers[:] = get_registers(dict(PC=0xDB00, SP=0xBFFE, IY=0x5C3A), None, False)
    for _ in range(100000):
        if prepared_cpu.registers[PC] == 0x3FFF:
            break
        prepared_cpu.run()
    else:
        raise AssertionError('Музыкальная инициализация не вернулась')
    banks = [bank.copy() for bank in prepared.banks]
    # Проверка наблюдателя настоящей записью прежнего значения, сравнение снимков само её не обнаружило бы.
    prepared.out7ffd(0x16)
    value = prepared[0xC123]
    prepared_cpu.registers[:] = get_registers(dict(PC=0x66DC, HL=0xC123, A=value), None, False)
    assert prepared[0x66DC] == 0x77
    prepared.recording = True
    prepared_cpu.run()
    prepared.recording = False
    assert prepared.lang_writes == [(0x66DC, 0xC123, value)] and prepared[0xC123] == value
    general_indices = (*range(12), *range(16, 24))
    cases, mismatches, musical_calls, profiles = 0, 0, 0, []
    total_irq_steps = 0
    for mode in (0, 0x81):
        for old in range(0x10, 0x20):
            for new in range(0x10, 0x20):
                for boundary in (0x63A3, 0x63A6):
                    memory = Memory(banks=[bank.copy() for bank in banks], out7ffd=old)
                    cpu = Simulator(memory)
                    memory.cpu, memory.lang_writes = cpu, []
                    ports = BankedPorts(bindings, 1, 0xA5)
                    ports.memory = memory
                    cpu.set_tracer(ports)
                    # Создание допустимого ввода и указателя, реальные дочерние вызовы не заменяются.
                    for address, value in {0x6306: old, 0x99B2: mode, 0x9B62: mode ^ 0x81,
                                           0x9B72: 0x5A, 0x9B16: 0, 0x9B7E: 1,
                                           0x6639: 1, 0x65A8: 1, 0x6548: 0xA5,
                                           0x66CD: 2, 0x66CF: 191, 0x66D1: 255}.items():
                        memory[address] = value
                    memory[0x6585:0x658E] = [0] * 7 + [43, 212]
                    memory[0x6307:0x6309] = [100, 100]
                    memory[0x8600:0x8900] = [0] * 768
                    memory[0x4000:0x5B00] = [0x96] * 6912
                    memory[0x5FFE:0x6000] = [0, 0x50]
                    initial = get_registers(dict(PC=0x639F, SP=0x5FFE, BC=0x36C9, AF=(new << 8) | 0xCF,
                                                HL=0x1357, DE=0x247A, IX=0x2468, IY=0x5C3A,
                                                I=0x9A), None, False)
                    initial[IFF] = 1
                    initial[IM] = 2
                    cpu.registers[:] = initial
                    memory.recording = True
                    for _ in range(10):
                        if cpu.registers[PC] == boundary:
                            break
                        cpu.run()
                    else:
                        raise AssertionError('Граница селектора не достигнута')
                    assert memory[0x6306] == new and memory.o7ffd == old
                    assert cpu.registers[0] == new
                    if boundary == 0x63A6:
                        assert cpu.registers[2:4] == [0x7F, 0xFD]
                    interrupted = cpu.registers[:]
                    # Создание только аппаратной рамки IRQ, подтверждение IM2 и такты принятия не исполняются.
                    irq_sp = interrupted[SP] - 2
                    memory[irq_sp:irq_sp + 2] = [boundary & 255, boundary >> 8]
                    cpu.registers[SP], cpu.registers[PC], cpu.registers[IFF] = irq_sp, 0x9AEA, 0
                    lang_before = bytes(memory.banks[6])
                    calls = 0
                    for steps in range(20000):
                        if cpu.registers[PC] == boundary and cpu.registers[SP] == interrupted[SP]:
                            break
                        if cpu.registers[PC] == 0xDB05:
                            calls += 1
                        cpu.run()
                    else:
                        raise AssertionError(('IRQ не вернулся', mode, old, new, boundary))
                    assert all(cpu.registers[index] == interrupted[index] for index in (*general_indices, I, IM))
                    assert cpu.registers[IFF] == 1 and memory.o7ffd == memory[0x6306] == new
                    assert bytes(memory.banks[6]) == lang_before and not memory.lang_writes
                    assert calls == int(mode == 0x81)
                    irq_paging = [value for port, value in ports.outputs if port == 0x7FFD]
                    expected = [(new & 0xF8) | 0x10]
                    if mode == 0x81:
                        expected.append((new & 0xF8) | 0x13)
                    expected.append(new)
                    assert irq_paging == expected
                    # Продолжение оригинального селектора до внешнего RET, без подмены завершающего OUT.
                    for _ in range(10):
                        if cpu.registers[PC] == 0x5000:
                            break
                        cpu.run()
                    else:
                        raise AssertionError('Селектор не вернулся')
                    memory.recording = False
                    assert cpu.registers[SP] == 0x6000 and cpu.registers[IFF] == 1
                    assert all(cpu.registers[index] == initial[index] for index in (*general_indices, I, IM))
                    assert memory.o7ffd == memory[0x6306] == new
                    assert [value for port, value in ports.outputs if port == 0x7FFD] == expected + [new]
                    assert bytes(memory.banks[6]) == lang_before and not memory.lang_writes
                    cases += 1
                    mismatches += int(old != new)
                    musical_calls += calls
                    total_irq_steps += steps
                    if old == 0x16 and new in (0x10, 0x16, 0x1B):
                        profiles.append(dict(mode=mode, old=old, new=new, boundary=boundary,
                                             IRQ_paging=irq_paging, final_foreground_OUT=new))
        print('Проверен режим', hex(mode), 'случаев', cases, flush=True)
    assert cases == 1024 and mismatches == 960 and musical_calls == 512
    paths = ('Tools/Disasm/Research/CheckStationIrqD3DBank.py', 'Tools/Disasm/Research/CheckStationInterrupt.py',
             'Tools/Disasm/Research/CheckRowHighlight.py', 'Tools/Disasm/Research/CheckMusic.py',
             'Tools/Disasm/Research/CheckPointerInputs.py', 'Tools/Disasm/Research/CheckScreenUpdate.py',
             'Tools/Disasm/Research/InspectStationLangIrqComposition.py',
             'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/simulator.py',
             'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/pagingtracer.py',
             'Source/Station/Interrupt.asm', 'Source/Station/SelectMemoryPage.asm', 'Source/Station/SelectRamBank.asm')
    report = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        dependencies_sha256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in paths},
        original_disk_sha256=manifest['sha256'], cases=cases, mismatching_page_cases=mismatches,
        control_flow_sha256=sha256(flow_data).hexdigest(), stable_IRQ_proof=stable_path,
        stable_IRQ_proof_sha256=stable_digest,
        LANG_allocated_sha256=sha256(lang).hexdigest(),
        physical_bank6_fixture_sha256=sha256(bytes(banks[6])).hexdigest(),
        original_music_calls=musical_calls, IRQ_instructions=total_irq_steps,
        original_actual_pages=[0x10, 0x1F], requested_shadow_pages=[0x10, 0x1F],
        boundaries=[0x63A3, 0x63A6], hardware_frame_SP=0x5FFA,
        caller_SP=0x5FFE, caller_return_PC=0x5000, profiles=profiles,
        real_ISR_and_children_executed=True, real_music_initialize_and_first_tick_executed=True,
        whole_music_period_or_all_input_states_executed=False,
        positive_same_value_store_observer_control=True, physical_bank6_bytes_preserved_per_case=16384,
        physical_bank6_store_events=0, general_registers_I_and_IM_preserved=True,
        IM_fixture=2, boundary_A_equals_requested_shadow=True,
        BC_is_7FFD_before_original_OUT=True,
        prefix_equivalence_to_matching_shadow_case=dict(
            instruction_addresses=[row['address'] for row in prefix],
            instruction_count=len(prefix), first_OUT_PC=0x63A6,
            no_upper_window_instruction_fetch_or_data_access=True,
            stack_accesses_common_under_stable_IRQ_contract=True,
            page_after_first_OUT_depends_on_new_shadow_only=True),
        conditional_window_extension_from_common_prefix_and_saved_register_proof=True,
        arbitrary_unrelated_shadow_mismatch_excluded=True,
        actual_hardware_IRQ_acceptance_and_timing_executed=False,
        hardware_frame_supplied=True, original_foreground_selector_resumed=True,
        assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/PagingIrqWindowVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Окно тень/OUT проверено, случаев:', cases, flush=True)
    return report


if __name__ == '__main__':
    check()
