"""Условные входы просмотра и описания, точный поиск и настоящий отключающий RET.

Документация: ../../../Docs/ShipPreviewCallbacks.md#условные-входы-и-отключённый-рисователь
"""
from pathlib import Path
import json

from CheckInterfaceLists import pointer_search_cost
from CheckRandomState import RecordedMemory, make_context
from CheckMusic import Simulator, get_registers, PC, SP
from skoolkit.simutils import I, R, IFF, IM
from PackedRefreshTrace import PackedRefreshTrace

ROOT = Path(__file__).resolve().parents[3]


def main():
    _, _, banks = make_context()
    flow = json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_text(encoding='utf-8'))
    rows = [row for region in flow if region['name'] == 'Station'
            for row in region['instructions']
            if 0xCB64 <= row['address'] < 0xCB7F
            or 0x6870 <= row['address'] < 0x6877
            or 0x693E <= row['address'] < 0x6945]
    trace = PackedRefreshTrace(rows, 0)
    results = {}
    for entry, renderer in ((0x6870, 0x6877), (0x693E, 0x6945)):
        memory = RecordedMemory(65536)
        for start, bank in ((0x4000, 5), (0x8000, 2), (0xC000, 0)):
            memory[start:start + 16384] = bytes(banks[bank])
        # Установка штатно допустимого отключающего Opcode, индекс после RET не читается.
        memory[renderer] = 0xC9
        trace.instructions[renderer] = b'\xC9'
        simulator = Simulator(memory)
        seeds = set()
        cases = found_cases = total_m1 = 0

        def execute(pointers, flags, seed):
            nonlocal cases, found_cases, total_m1
            memory.recording = False
            memory[0x9CA6:0x9CA8] = bytes([0xDE, 0xF3])
            memory[0xF3DE:0xF3DE + 2 * len(pointers) + 2] = (
                b''.join(pointer.to_bytes(2, 'little') for pointer in pointers) + b'\xA5\x01')
            memory[0x7FFE:0x8000] = b'\xFF\x3F'
            expected = bytearray(memory)
            expected[0x7FFC:0x7FFE] = (entry + 6).to_bytes(2, 'little')
            expected[0x7FFA:0x7FFC] = b'\x57\x13'
            initial = get_registers({
                'HL': 0x1357, 'DE': 0x2468, 'BC': 0x369C, 'AF': 0x5A00 | flags,
                '^HL': 0x1234, '^DE': 0x5678, '^BC': 0x9ABC, '^AF': 0xDEF0,
                'IX': 0xABCD, 'IY': 0x5C3A, 'SP': 0x7FFE, 'PC': entry,
                'I': flags, 'R': seed,
            }, None, False)
            initial[IFF], initial[IM] = flags & 1, seed % 3
            simulator.registers[:] = initial
            registers = simulator.registers
            oracle = pointer_search_cost(pointers, renderer)
            # Три команды оболочки и ещё один RET только при найденном отключённом рисователе.
            cost = oracle['m1'] + 3 + int(oracle['found'])
            trace.initial_r = registers[R]
            trace.m1 = trace.steps = 0
            trace.prefix_counts.clear()
            seeds.add(registers[R])
            memory.writes = []
            memory.recording = True
            for _ in range(cost):
                trace.before(memory, registers[PC], registers[R])
                simulator.run()
                trace.after(registers[R])
            trace.finish(registers[R])
            memory.recording = False
            assert trace.m1 == trace.steps == cost
            assert registers[PC] == 0x3FFF and registers[SP] == 0x8000
            af = [0, 0x50] if oracle['found'] else [1, int(oracle['last'] < renderer) if oracle['last'] is not None else flags & 1]
            assert registers[:2] == af and registers[4:6] == [renderer >> 8, renderer & 255]
            assert all(registers[i] == initial[i] for i in
                       (2, 3, 6, 7, 8, 9, 10, 11, I, *range(16, 24), IFF, IM))
            assert memory == expected
            assert memory.writes == [(0x7FFC, (entry + 6) & 255), (0x7FFD, (entry + 6) >> 8),
                                     (0x7FFA, 0x57), (0x7FFB, 0x13)]
            cases += 1
            found_cases += oracle['found']
            total_m1 += trace.m1

        # Проверка каждого слова списка, включая старший байт 1 и точное совпадение.
        for pointer in range(65536):
            execute([pointer], pointer & 255, pointer >> 8)
        # Проверка разных позиций, пустого списка и первого совпадения среди дублей.
        for length in (0, 1, 3, 46, 65):
            for position in sorted({-1, 0, length // 2, length - 1}):
                if position >= length:
                    continue
                pointers = [0x4000 + 257 * i for i in range(length)]
                if position >= 0:
                    pointers[position] = renderer
                    if position == 0 and length > 2:
                        pointers[-1] = renderer
                for flags in range(256):
                    execute(pointers, flags, flags)
        assert len(seeds) == 256
        results[f'{entry:04X}'] = dict(cases=cases, found_disabled=found_cases,
                                     full_m1_total=total_m1, renderer=renderer)
    report = dict(passed=True, entries=results, independent_pointer_and_m1_oracle=True,
                  every_instruction_and_R_step_checked=True, all_pointer_words_checked=True,
                  sentinel_before_comparison_checked=True, duplicate_first_match_checked=True,
                  all_initial_R_values_per_entry=True, I_IM_IFF_preserved=True,
                  all_memory_and_four_stack_writes_checked=True, fixed_stack_fixture=True,
                  hardware_stack_bus_order_proved=False, active_graphics_executed=False,
                  full_joint_register_cartesian=False, irq_executed=False,
                  native_execution=False, assembly_executed=False)
    (ROOT / 'Tools/Disasm/Reports/ConditionalPreviewReturnsVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
