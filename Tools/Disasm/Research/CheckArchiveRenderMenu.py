"""Полное рисование обоих списков RUN и переходы между ними.

Документация: ../../../Docs/StartArchiveMenu.md#полное-рисование-списков-и-переходы
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckArchiveRunPrimitives import init_cpu, RETURN, screen_address
from CheckArchiveEngineSource import compare_source
from CheckMusic import get_registers
from CheckStartArchiveMenu import PagingPorts
from CheckStationFlightCycle import put, run_to, DISK, ROOT
from skoolkit.simutils import A, F, B, C, D, E, H, L, IXh, IXl, PC, SP, R, T, I, IM, IFF


def inspect():
    raw = DISK[0x87400:0x8B100]
    assert compare_source(raw, ROOT / 'Source/Files/45_RUN.inc', 0x6000) == (491, 47)
    cpu = init_cpu()
    memory, registers = cpu.memory, cpu.registers
    ports = PagingPorts(memory)
    cpu.set_tracer(ports)

    def caption(pointer):
        offset = pointer - 0x6000
        end = raw.index(0, offset)
        return raw[offset:end]

    def records(table, mode):
        offset = table - 0x6000
        assert raw[offset] == 3
        result = []
        for item in range(3):
            address = offset + 1 + 4 * item
            pointer = int.from_bytes(raw[address:address + 2], 'little')
            if table == 0x6354 and item == 1:
                pointer = int.from_bytes(raw[0x332 + 2 * mode:0x334 + 2 * mode], 'little')
            result.append((pointer, caption(pointer)))
        return result

    def paint(banks, items):
        # Расчёт исходных глифов по координатам ULA, без исполнения XorMenuText в оракуле.
        for item, (_, text) in enumerate(items):
            for column, code in enumerate(text):
                for row in range(8):
                    value = raw[0x39DD + 8 * (code - 32) + row]
                    offset = screen_address(112 + 8 * item + row, 14 + column) - 0x4000
                    for page in (5, 7):
                        banks[page][offset] ^= value

    def clear_arrow(banks, selected):
        # Расчёт восьми обнуляемых байтов, старое содержимое под стрелкой не восстанавливается.
        for row in range(8):
            offset = screen_address(112 + 8 * selected + row, 105 // 8) - 0x4000
            for page in (5, 7):
                banks[page][offset] = 0

    cases, profiles, initial_Rs = 0, Counter(), set()
    entries = (('RenderMain', 0x6229, 0x6338, None), ('RenderOptions', 0x6229, 0x6354, None),
               ('ShowOptions', 0x62CC, 0x6354, 0x6338), ('ShowMainMenu', 0x62D9, 0x6338, 0x6354))
    for name, entry, table, old_table in entries:
        for mode in range(3):
            output = records(table, mode)
            old_items = records(old_table, mode) if old_table else []
            symbols = sum(len(text) for _, text in output)
            M1, ticks = 368 + 118 * symbols, 2842 + 826 * symbols
            if old_table:
                old_symbols = sum(len(text) for _, text in old_items)
                M1 += 5 + 368 + 118 * old_symbols
                ticks += 64 + 2842 + 826 * old_symbols
            for visible in (0, 1):
                for selected in (1, 2):
                    seeds = range(256) if (mode, visible, selected) == (0, 0, 1) else range(16)
                    for seed in seeds:
                        for page in (5, 7):
                            memory.banks[page][:0x1B00] = bytes((n * 29 + page * 13 + seed) & 255 for n in range(0x1B00))
                        if old_table:
                            paint(memory.banks, old_items)
                        mode_pointer = records(0x6354, mode)[1][0]
                        memory[0x6330], memory[0x6331], memory[0x6228], memory[0x62C8] = mode, 3, visible, selected
                        put(memory, 0x6359, mode_pointer.to_bytes(2, 'little'))
                        put(memory, 0x62C6, (0xC8CE).to_bytes(2, 'little'))
                        put(memory, 0x5FFE, RETURN.to_bytes(2, 'little'))
                        memory.out7ffd(0x10)
                        expected = [bytearray(bank) for bank in memory.banks]
                        clear_arrow(expected, selected)
                        if old_table:
                            paint(expected, old_items)
                            clear_arrow(expected, 1)
                        paint(expected, output)
                        expected[5][0x22C6:0x22CC] = (0xD02E).to_bytes(2, 'little') + bytes((1, 2)) + (table + 1).to_bytes(2, 'little')
                        initial = get_registers(dict(PC=entry, SP=0x5FFE, HL=table, DE=0x2468,
                            BC=0x579B, AF=0xA55A, IX=0xABCD, IY=0x5C3A,
                            **{'^HL': 0x3579, '^DE': 0x468A, '^BC': 0x579B, '^AF': 0x9669}), None, False)
                        initial[R], initial[T], initial[I], initial[IM], initial[IFF] = seed, 0, 0x5E, seed % 3, seed & 1
                        initial_Rs.add(seed)
                        wanted = initial.copy()
                        wanted[PC], wanted[SP] = RETURN, 0x6000
                        wanted[H], wanted[L] = divmod(table + 13, 256)
                        wanted[D], wanted[E] = divmod(0xD00E + 0x800 + len(output[-1][1]) - 1, 256)
                        wanted[B], wanted[C], wanted[A], wanted[F] = 0, 0xFD, 0x2E, 0x28
                        wanted[IXh], wanted[IXl] = divmod(output[-1][0] + len(output[-1][1]), 256)
                        wanted[R], wanted[T] = (seed & 128) | ((seed + M1) & 127), ticks
                        registers[:] = initial
                        ports.writes.clear()
                        run_to(cpu, RETURN)
                        assert registers == wanted, (name, mode, visible, selected, seed)
                        per_item_ports = [(0x7FFD, 0x15 | (visible << 3)), (0x7FFD, 0x17 | (visible << 3))]
                        assert ports.writes == per_item_ports * (8 if old_table else 4)
                        assert memory.o7ffd == 0x17 | (visible << 3)
                        stack_bytes = 12 if old_table else 10
                        # Сравнение всей памяти исключает только установленный временный участок стека.
                        expected[5][0x1FFE - stack_bytes:0x1FFE] = memory.banks[5][0x1FFE - stack_bytes:0x1FFE]
                        assert all(bytes(bank) == bytes(want) for bank, want in zip(memory.banks, expected)), (name, mode, visible, selected, seed)
                        cases += 1
                        profiles[name, mode, M1, ticks] += 1

    result = dict(passed=True, cases=cases, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=sha256(DISK).hexdigest(), original_RUN_sha256=sha256(raw).hexdigest(),
        helper_sha256=sha256(Path(__file__).with_name('CheckArchiveRunPrimitives.py').read_bytes()).hexdigest(),
        source_sha256={name: sha256((ROOT / 'Source/ArchiveRun' / (name + '.asm')).read_bytes()).hexdigest()
                       for name in ('RenderMenu', 'ShowOptions', 'ShowMainMenu')},
        profiles=[dict(entry=k[0], mode=k[1], M1=k[2], ticks=k[3], cases=v) for k, v in profiles.items()],
        initial_R_values=sorted(initial_Rs), all_R_values_per_entry_for_one_profile=True,
        all_combinations_of_R_mode_Visible_Selected_exhausted=False,
        compared_banks=len(memory.banks), full_register_state_compared=True,
        bitmap_oracle_uses_original_font_not_CPU_text_writer=True,
        temporary_stack_bytes=dict(RenderMenu=10, ShowOptions=12, ShowMainMenu=12),
        temporary_stack_byte_values_independently_predicted=False,
        IRQ_NMI_delivered=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ArchiveRenderMenuVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{cases} полных вызовов списков, bitmap, поля, регистры, R, такты и порты совпали')
    return result


if __name__ == '__main__':
    inspect()
