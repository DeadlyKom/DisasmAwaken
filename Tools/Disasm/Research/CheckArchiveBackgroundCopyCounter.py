"""Исходные счётчики восстановления фона, байтовые ширина и граница строк.

Документация: ../../../Docs/Scene1PixelPairs.md#нулевая-ширина-восстановления-фона
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckSecondaryPointOrder import Simulator, ROOT
from skoolkit.simutils import get_registers, A, F, B, C, D, E, H, L, PC, R, T, xA, xF


class Writes(bytearray):
    def __setitem__(self, address, value):
        if isinstance(address, int):
            self.writes.append((address, value))
        super().__setitem__(address, value)


def check_row_boundary(disk):
    """Оригинальный хвост строки и отдельное замыкание байтовой границы."""
    original = disk[0x8B100 + 0x73D:0x8B100 + 0x743]
    assert original == bytes.fromhex('08 3C FE 00 38 DE')
    memory = Writes(65536)
    memory.writes = []
    memory[0x473D:0x4743] = original
    cpu = Simulator(memory)
    initial = get_registers({'PC': 0x473D, 'SP': 0x7FFE, 'AF': 0x5AC3,
                             'HL': 0x8640, 'DE': 0x7740, 'BC': 0,
                             'IX': 0x6150, 'IY': 0x2468, '^AF': 0,
                             '^HL': 0x1357, '^DE': 0x2468, '^BC': 0x369A}, None, False)
    continued = stopped = 0
    # Проверка всех номеров строки и всех значений изменяемого операнда LastRow.
    for end in range(256):
        memory[0x4740] = end
        memory.writes.clear()
        for row in range(256):
            cpu.registers[:] = initial
            r = cpu.registers
            r[xA], r[xF], r[R] = row, row ^ 0xA5, row
            for pc in (0x473D, 0x473E, 0x473F, 0x4741):
                assert r[PC] == pc
                cpu.run()
            next_row = (row + 1) & 255
            repeat = next_row < end
            expected = initial.copy()
            expected[A], expected[xA], expected[xF] = next_row, initial[A], initial[F]
            # Флаги CP, биты 3 и 5 берутся из сравниваемой границы.
            difference = next_row - end
            expected[F] = ((difference & 128) | (64 if difference == 0 else 0)
                           | ((next_row ^ end ^ difference) & 16) | (end & 40) | 2
                           | (4 if ((next_row ^ end) & (next_row ^ difference) & 128) else 0)
                           | int(repeat))
            expected[R] = (row & 128) | ((row + 4) & 127)
            expected[T] = initial[T] + (27 if repeat else 22)
            expected[PC] = 0x4721 if repeat else 0x4743
            assert r == expected, (row, end, r, expected)
            continued += repeat
            stopped += not repeat
        assert not memory.writes
    expected_memory = bytearray(65536)
    expected_memory[0x473D:0x4743] = bytes.fromhex('08 3C FE FF 38 DE')
    assert memory == expected_memory
    # Расчёт полного числа строк по доказанной локальной развилке, без исполнения тела строки.
    minimum, maximum = 256, 0
    for start in range(256):
        for height in range(256):
            end = (start + height) & 255
            row, count = start, 0
            while True:
                count += 1
                row = (row + 1) & 255
                if row >= end:
                    break
                assert count < 256
            first_next = (start + 1) & 255
            formula = 1 + max(0, end - first_next)
            assert count == formula
            if height == 0:
                assert count == (256 if start == 255 else 1)
            minimum, maximum = min(minimum, count), max(maximum, count)
    return dict(passed=True, original_pc_start=0x473D, stop_before_pc=[0x4721, 0x4743],
                native_cases=65536, continued=continued, stopped=stopped,
                checked_registers_flags_refresh_base_tstates_and_no_writes=True,
                arithmetic_start_height_cases=65536, minimum_rows=minimum, maximum_rows=maximum,
                zero_height_rows='256 при start=255, иначе 1',
                formula='1 + max(0, ((start + height) & 255) - ((start + 1) & 255))',
                scope='Хвост одной строки исполнен, полное число строк рассчитано отдельно',
                prerequisites=['Тело строки возвращает исходный номер в AF\'',
                               'Операнд LastRow и команды хвоста не меняются внутри прохода'])


def check():
    disk_path = ROOT / 'Tools/Disasm/Disk/original.trd'
    disk = disk_path.read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    # Проверка исходных команд архивного ENGINE, отдельно от активного кода игры.
    raw = disk[0x8B100 + 0x72C:0x8B100 + 0x730]
    assert raw == bytes.fromhex('ED A0 10 FC')
    profiles = []
    for width in range(256):
        memory = Writes(65536)
        memory.writes = []
        memory[0x4000:0x5100] = disk[0x8B100:0x8C200]
        # Подготовка раздельных областей модели, реальные адреса игры не изменяются.
        source = bytes((index * 73 + 19) & 255 for index in range(512))
        memory[0x8000:0x8200] = source
        memory[0x9000:0x9200] = bytes((0xCD,)) * 512
        cpu = Simulator(memory, config={'fast_djnz': False})
        cpu.registers[:] = get_registers({
            'PC': 0x472C, 'SP': 0x7FFE, 'HL': 0x8000, 'DE': 0x9000,
            'BC': (width << 8) | 255, 'A': 0xA5, 'F': width ^ 0xA5,
            'IX': 0x6150, 'IY': 0x2468, 'I': 0x5E, 'R': width,
            '^AF': 0x1234, '^BC': 0x5678, '^DE': 0x9ABC, '^HL': 0xDEF0,
        }, None, False)
        initial = cpu.registers.copy()
        before = bytes(memory)
        # Независимый счётчик учитывает уменьшение всего BC и затем только B.
        reference_bc = (width << 8) | 255
        copies = 0
        while True:
            reference_bc = (reference_bc - 1) & 65535
            reference_bc = ((((reference_bc >> 8) - 1) & 255) << 8) | (reference_bc & 255)
            copies += 1
            if reference_bc < 256:
                break
            assert copies < 512
        assert copies == (width if width else 511)
        # Исполнение оригинальных двух команд до первого адреса после цикла.
        steps = 0
        while cpu.registers[PC] != 0x4730:
            pc = cpu.registers[PC]
            assert pc in (0x472C, 0x472E)
            assert bytes(memory[0x472C:0x4730]) == raw
            cpu.run()
            steps += 1
            assert steps <= 1022
        assert steps == copies * 2
        expected_memory = bytearray(before)
        expected_memory[0x9000:0x9000 + copies] = source[:copies]
        assert bytes(memory) == expected_memory
        assert memory.writes == [(0x9000 + index, source[index]) for index in range(copies)]
        # Проверка регистров и флагов непосредственно после DJNZ, до обработки шага строки.
        expected = initial.copy()
        expected[PC] = 0x4730
        expected[B], expected[C] = reference_bc >> 8, reference_bc & 255
        expected[H], expected[L] = (0x8000 + copies) >> 8, copies & 255
        expected[D], expected[E] = (0x9000 + copies) >> 8, copies & 255
        added = (initial[A] + source[copies - 1]) & 255
        expected[F] = (initial[F] & 0xC1) | 4 | (added & 8) | ((added & 2) << 4)
        expected[R] = (initial[R] & 128) | ((initial[R] + 3 * copies) & 127)
        expected[T] = initial[T] + 29 * copies - 5
        assert cpu.registers == expected, (width, cpu.registers, expected)
        profiles.append(dict(width=width, copies=copies, final_BC=reference_bc,
                             m1=3 * copies, tstates=29 * copies - 5))
    row_boundary = check_row_boundary(disk)
    report = dict(
        passed=True, original_disk_sha256=sha256(disk).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_pc_start=0x472C, stop_before_pc=0x4730, original_opcodes=raw.hex(),
        native_cases=len(profiles), checked_full_memory_and_ordered_writes=True,
        checked_registers_flags_refresh_and_base_tstates=True, profiles=profiles,
        row_boundary=row_boundary,
        scope='Изолированный цикл LDI/DJNZ и хвост строки, подготовленные буферы модели',
        excluded=['Вход полной процедуры', 'Банковое переключение', 'IRQ', 'Полный игровой запуск'],
        assembly_executed=False,
    )
    output = ROOT / 'Tools/Disasm/Reports/ArchiveBackgroundCopyCounterVerification.json'
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return dict(passed=True, native_cases=len(profiles), zero_width=profiles[0],
                row_boundary=row_boundary)


if __name__ == '__main__':
    print(json.dumps(check(), ensure_ascii=False))
