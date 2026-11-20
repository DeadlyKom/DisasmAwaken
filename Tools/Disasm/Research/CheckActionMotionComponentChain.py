"""Три компоненты скорости, временный масштаб и полное обновление координат.

Документация: ../../../Docs/ActionComponentContexts.md#скорость-и-три-компоненты
"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from CheckActionParameterActivation import flat_action
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    baseline = flat_action()
    code = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'Action'
            for row in group['instructions']}
    # Проверка исходных инструкций и их перенесённой копии перед подготовкой входов.
    for pc, row in code.items():
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        if pc >= 0x6000:
            assert bytes(baseline[pc:pc + len(raw)]) == raw

    class Memory(list):
        def __init__(self, data):
            super().__init__(data)
            self.writes = []

        def __setitem__(self, address, value):
            if isinstance(address, int):
                self.writes.append(address)
            super().__setitem__(address, value)

    cases = []
    coefficients = ((127, 64, 192), (1, 255, 128), (0, 127, 129))
    speeds = (-255, -128, -20, -1, 0, 1, 20, 128, 255)
    initial_components = (0x1000, 0x2000, -0x3000)
    active_addresses = (0xE5B3, 0xE5D2, 0xE5ED)
    original_addresses = (0xE68C, 0xE692, 0xE698)
    # Расчёт эталона в целых числах, с усечением произведения и отдельным округлением половины.
    for speed, coefficients_row, class_code, bases in product(
            speeds, coefficients, (1, 0x14), ((0, 0, 0), (7, -9, 11))):
        memory = Memory(baseline)

        def put(address, value):
            memory[address:address + 2] = (value & 65535).to_bytes(2, 'little')

        for address, coefficient in zip((0xCBD8, 0xCBEE, 0xCC09), coefficients_row):
            memory[address] = coefficient
        put(0xA78F, speed)
        put(0xBFFE, 0x3FFF)
        cpu = Simulator(memory)
        cpu.registers[:] = get_registers(dict(PC=0x6E72, SP=0xBFFE,
            IX=0xA100, IY=0x5C3A), None, False)

        def word(address):
            return memory[address] | memory[address + 1] << 8

        def run(start, stop):
            cpu.registers[PC] = start
            for _ in range(2000):
                if cpu.registers[PC] == stop:
                    return
                cpu.run()
            raise AssertionError(('step_limit', start, stop, cpu.registers[PC]))

        products = []
        for byte in coefficients_row:
            coefficient = byte - 256 if byte & 128 else byte
            magnitude = (abs(coefficient) & 127) * abs(speed) // 128
            products.append(-magnitude if (coefficient < 0) != (speed < 0) else magnitude)
        # Исполнение хвоста управления с тремя настоящими вызовами умножителя.
        run(0x6E72, 0x3FFF)
        assert [word(a) for a in active_addresses] == [v & 65535 for v in products]
        for index, value in enumerate(initial_components):
            put(0xA100 + 2 * index, value)
        for address, value in zip((0xE5B0, 0xE5CF, 0xE5EA), bases):
            put(address, value)
        memory[0xA112] = class_code
        memory[0x9B82] = 0
        cpu.registers[8:10] = [0xA1, 0]
        cpu.registers[SP] = 0xBFFE
        # Подготовка деления класса 14, остановка перед выбором заголовка модели.
        run(0xE55C, 0xE58E)
        effective = [v // 2 if class_code == 0x14 else v for v in products]
        assert [word(a) for a in active_addresses] == [v & 65535 for v in effective]
        if class_code == 0x14:
            assert [word(a) for a in original_addresses] == [v & 65535 for v in products]
        record_before = list(memory[0xA100:0xA140])
        memory.writes.clear()
        # Допустимый вход масштаба e=1, весь трёхкомпонентный проход и восстановитель выполняются без подмены.
        cpu.registers[6:8] = [0, 200]
        run(0xE5A4, 0x3FFF)
        expected = [(value + base - active) & 65535 for value, base, active in
                    zip(initial_components, bases, effective)]
        assert [word(0xA100 + 2 * i) for i in range(3)] == expected
        assert memory[0xA106:0xA140] == record_before[6:]
        assert Counter(a for a in memory.writes if 0xA100 <= a < 0xA140) == Counter(range(0xA100, 0xA106))
        assert [word(a) for a in active_addresses] == [v & 65535 for v in products]
        assert cpu.registers[SP] == 0xC000
        cases.append(dict(speed=speed, coefficients=list(coefficients_row), class_code=class_code,
            bases=list(bases), products=products, effective_active=effective,
            final_components=[v - 65536 if v & 32768 else v for v in expected]))
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_Action_instructions_checked=len(code), CPU_cases=len(cases), cases=cases,
        initial_components=list(initial_components), each_of_six_coordinate_bytes_written_once=True,
        remaining_record_bytes_unchanged=True, all_three_Active_words_restored=True,
        model_header_selection_executed=False, assumed_valid_model_scale=1,
        explicit_register_setup_at_fragment_boundaries=True, ThirdGate_forced_zero=True,
        complete_three_component_pass_and_RestoreHalvedOffsets_executed=True,
        whole_game_frame_executed=False, full_register_contract_checked=False,
        physical_distance_or_time_units_proved=False, IRQ_executed=False,
        assembly_executed=False, native_execution=False)
    (reports / 'ActionMotionComponentChainVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, CPU_cases=len(cases), all_three_components=True)))


if __name__ == '__main__':
    check()
