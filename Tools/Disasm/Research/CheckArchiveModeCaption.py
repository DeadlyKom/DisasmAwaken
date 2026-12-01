"""Полные вызовы подписи режима RUN с независимым оракулом bitmap.

Документация: ../../../Docs/StartArchiveMenu.md#полные-вызовы-смены-подписи-режима
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckArchiveRunPrimitives import init_cpu, RETURN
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
    assert bytes(memory[0x6000:0x9CDD]) == raw[:0x3CDD]
    ports = PagingPorts(memory)
    cpu.set_tracer(ports)
    captions = []
    # Проверка трёх исходных указателей и подписей до подготовки экранов.
    for mode, text in enumerate((b'256k:Pent', b'256k:Scorp', b'256k:ATM-2')):
        pointer = int.from_bytes(raw[0x332 + 2 * mode:0x334 + 2 * mode], 'little')
        assert raw[pointer - 0x6000:pointer - 0x6000 + len(text) + 1] == text + b'\0'
        captions.append((pointer, text))

    def paint(banks, text):
        # Расчёт XOR напрямую из исходных восьмибайтовых глифов, без вызова рисователя CPU.
        for column, code in enumerate(text):
            glyph = raw[0x39DD + 8 * (code - 32):0x39DD + 8 * (code - 32) + 8]
            assert len(glyph) == 8
            for page in (5, 7):
                for row, value in enumerate(glyph):
                    banks[page][0x8EE + column + 256 * row] ^= value

    cases, profiles = 0, Counter()
    # Проверка обоих полных входов, всех режимов, Visible и каждого начального R.
    for cycle, entry, stack_bytes in ((False, 0x6301, 6), (True, 0x62E6, 8)):
        for mode, (old_pointer, old_text) in enumerate(captions):
            new_mode = (mode + 1) % 3 if cycle else mode
            pointer, text = captions[new_mode]
            n, old_n = len(text), len(old_text)
            M1 = 167 + 118 * (old_n + n) + int(mode == 2) if cycle else 78 + 118 * n
            ticks = 1395 + 826 * (old_n + n) - int(mode == 2) if cycle else 633 + 826 * n
            for visible in (0, 1):
                for seed in range(256):
                    for page in (5, 7):
                        memory.banks[page][:0x1B00] = bytes((index * 29 + page * 13 + seed) & 255 for index in range(0x1B00))
                    if cycle:
                        paint(memory.banks, old_text)
                    memory[0x6330], memory[0x6331], memory[0x6228] = mode, 3, visible
                    put(memory, 0x6359, (old_pointer if cycle else 0xABCD).to_bytes(2, 'little'))
                    put(memory, 0x62C6, (0xC8E0 if cycle else 0xC8EE).to_bytes(2, 'little'))
                    put(memory, 0x5FFE, RETURN.to_bytes(2, 'little'))
                    memory.out7ffd(0x10)
                    expected = [bytearray(bank) for bank in memory.banks]
                    if cycle:
                        paint(expected, old_text)
                    paint(expected, text)
                    expected[5][0x2228] = visible
                    expected[5][0x22C6:0x22C8] = (0xC8EE).to_bytes(2, 'little')
                    expected[5][0x2330] = new_mode
                    expected[5][0x2359:0x235B] = pointer.to_bytes(2, 'little')
                    initial = get_registers(dict(PC=entry, SP=0x5FFE, HL=0x1357, DE=0x2468,
                        BC=0x579B, AF=0xA55A, IX=0xABCD, IY=0x5C3A,
                        **{'^HL': 0x3579, '^DE': 0x468A, '^BC': 0x579B, '^AF': 0x9669}), None, False)
                    initial[R], initial[T], initial[I], initial[IM], initial[IFF] = seed, 0, 0x5E, seed % 3, seed & 1
                    wanted = initial.copy()
                    wanted[PC], wanted[SP] = RETURN, 0x6000
                    wanted[H], wanted[L], wanted[B], wanted[C], wanted[A], wanted[F] = 0xC8, 0xEE, 0x7F, 0xFD, 0, 0x44
                    wanted[D], wanted[E] = divmod(0xC8EE + 0x800 + n - 1, 256)
                    wanted[IXh], wanted[IXl] = divmod(pointer + n, 256)
                    wanted[R], wanted[T] = (seed & 128) | ((seed + M1) & 127), ticks
                    registers[:] = initial
                    ports.writes.clear()
                    run_to(cpu, RETURN)
                    assert registers == wanted, (cycle, mode, visible, seed)
                    page_writes = [(0x7FFD, 0x15 | (visible << 3)), (0x7FFD, 0x17 | (visible << 3))]
                    assert ports.writes == page_writes * (2 if cycle else 1)
                    assert memory.o7ffd == 0x17 | (visible << 3)
                    # Сравнение всех банков допускает только доказанный временный участок CPU-стека.
                    expected[5][0x1FFE - stack_bytes:0x1FFE] = memory.banks[5][0x1FFE - stack_bytes:0x1FFE]
                    assert all(bytes(bank) == bytes(want) for bank, want in zip(memory.banks, expected)), (cycle, mode, visible, seed)
                    cases += 1
                    profiles[cycle, mode, M1, ticks] += 1

    result = dict(passed=True, cases=cases, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=sha256(DISK).hexdigest(), original_RUN_sha256=sha256(raw).hexdigest(),
        helper_sha256=sha256(Path(__file__).with_name('CheckArchiveRunPrimitives.py').read_bytes()).hexdigest(),
        source_sha256={name: sha256((ROOT / 'Source/ArchiveRun' / (name + '.asm')).read_bytes()).hexdigest()
                       for name in ('XorModeCaption', 'CycleMemoryMode')},
        profiles=[dict(cycle=k[0], mode=k[1], M1=k[2], ticks=k[3], cases=v) for k, v in profiles.items()],
        initial_R_values=256, Visible_values=[0, 1], mode_values=[0, 1, 2],
        full_register_state_compared=True, compared_banks=len(memory.banks),
        bitmap_oracle_uses_original_font_not_CPU_text_writer=True,
        temporary_stack_bytes=dict(XorModeCaption=6, CycleMemoryMode=8),
        temporary_stack_byte_values_independently_predicted=False,
        IRQ_NMI_delivered=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ArchiveModeCaptionVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{cases} полных вызовов, bitmap, регистры, R, такты и порты совпали')
    return result


if __name__ == '__main__':
    inspect()
