"""Точные экранные преобразования, мигание и альтернативные клавиши RUN.

Документация: ../../../Docs/StartArchiveMenu.md#адрес-и-полный-вызов-стрелки
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckBankStripArchiveConsumer import ArchivePorts, ExtendedMemory
from CheckStartArchiveMenu import DISK_OFFSET, FONT, FONT_BYTES, MENU_ENTRY, MENU_HALT
from CheckStationFlightCycle import DISK, put, run_to
from TraceFlight import A, H, IFF, L, PC, ROOT, SP, T, Simulator
from skoolkit.simutils import D, E, B, C, F, R, I, IM
from CheckMusic import get_registers
from CheckStartArchiveMenu import PagingPorts


RAW = DISK[DISK_OFFSET:DISK_OFFSET + FONT + FONT_BYTES - MENU_ENTRY]
RETURN = 0x5BFF


class MenuPorts(ArchivePorts):
    pressed = ()

    def read_port(self, registers, port, offset=0):
        mask = 0
        for row, bits in self.pressed:
            if port == row:
                mask |= bits
        return mask ^ 255


def init_cpu():
    memory = ExtendedMemory()
    put(memory, MENU_ENTRY, RAW)
    cpu = Simulator(memory, {'PC': MENU_ENTRY, 'SP': 0x6790},
                    config={'fast_ldir': False, 'fast_djnz': False})
    memory.cpu = cpu
    cpu.set_tracer(MenuPorts(memory))
    return cpu


def screen_address(y, column):
    return 0x4000 + ((y & 0xC0) << 5) + ((y & 7) << 8) + ((y & 0x38) << 2) + column


def check_address_contracts():
    cpu = init_cpu()
    memory, registers = cpu.memory, cpu.registers
    put(memory, 0x5FFE, RETURN.to_bytes(2, 'little'))

    def initial(entry, seed):
        state = get_registers(dict(PC=entry, SP=0x5FFE, HL=0x1357, DE=0x2468,
            BC=0x579B, AF=0xA55A, IX=0xABCD, IY=0x5C3A,
            **{'^HL': 0x3579, '^DE': 0x468A, '^BC': 0x579B, '^AF': 0x9669}), None, False)
        state[R], state[I], state[IM], state[IFF] = seed & 255, 0x5E, seed % 3, seed & 1
        return state

    def returned(state, count):
        result = state.copy()
        result[PC], result[SP] = RETURN, 0x6000
        result[R] = (state[R] & 128) | ((state[R] + count) & 127)
        result[T] = state[T] + {14: 84, 22: 109, 37: 206, 179: 1241}[count]
        return result

    def flags(value):
        return (value & 0xA8) | (64 if value == 0 else 0) | (4 if value.bit_count() % 2 == 0 else 0)

    # Проверка всей байтовой области координат, включая выход Y за 191 без отсечения.
    for y in range(256):
        for x in range(256):
            start = initial(0x638F, x ^ y)
            start[D], start[E] = y, x
            wanted = returned(start, 22)
            wanted[H], wanted[L] = divmod(screen_address(y, x // 8), 256)
            wanted[A], wanted[F] = x & 7, flags(x & 7) | 16
            registers[:] = start
            run_to(cpu, RETURN)
            assert registers == wanted, ('PixelAddress', y, x)

    # Проверка переполнения номера строки для каждого Selected и полного регистрового результата.
    for selected in range(256):
        memory[0x62C8] = selected
        y = (112 + 8 * selected) & 255
        address = screen_address(y, 105 // 8) | 0x8000
        start = initial(0x61A7, selected)
        wanted = returned(start, 37)
        wanted[H], wanted[L] = divmod(address, 256)
        wanted[D], wanted[E], wanted[A], wanted[F] = y, 105, address >> 8, flags(address >> 8)
        registers[:] = start
        run_to(cpu, RETURN)
        assert registers == wanted, ('FindSelectionMarker', selected)

    ports = PagingPorts(memory)
    cpu.set_tracer(ports)
    visible_cases = 0
    # Проверка записи Visible и порта для обоих экранов, разрешена только одна запись RAM.
    for screen in (0, 1):
        for seed in range(256):
            memory.out7ffd(0x10)
            memory[0x6228] = screen ^ 1
            put(memory, 0x5FFE, RETURN.to_bytes(2, 'little'))
            expected = [bytearray(bank) for bank in memory.banks]
            expected[5][0x2228] = screen
            start = initial(0x6200, seed)
            start[A] = screen
            wanted = returned(start, 14)
            code = 0x15 if screen == 0 else 0x1F
            wanted[A], wanted[F], wanted[B], wanted[C] = code, flags(code), 0x7F, 0xFD
            registers[:] = start
            ports.writes.clear()
            run_to(cpu, RETURN)
            assert registers == wanted, ('SetVisibleScreen', screen, seed)
            assert ports.writes == [(0x7FFD, code)] and memory.o7ffd == code
            assert all(bytes(bank) == bytes(want) for bank, want in zip(memory.banks, expected))
            visible_cases += 1
    glyph = bytes(memory[0x9ACD:0x9AD5])
    toggles = 0
    # Проверка обоих штатных пунктов, обоих экранов и каждого начального R с независимым XOR-оракулом.
    for selected in (1, 2):
        address = screen_address(112 + 8 * selected, 105 // 8) | 0x8000
        for visible in (0, 1):
            for seed in range(256):
                for page in (5, 7):
                    memory.banks[page][:0x1B00] = bytes((n * 29 + page * 13 + seed) & 255 for n in range(0x1B00))
                memory[0x62C8], memory[0x6228] = selected, visible
                memory.out7ffd(0x15 | (visible << 3))
                put(memory, 0x5FFE, RETURN.to_bytes(2, 'little'))
                expected = [bytearray(bank) for bank in memory.banks]
                for page in (5, 7):
                    for row, value in enumerate(glyph):
                        expected[page][address - 0xC000 + 256 * row] ^= value
                start = initial(0x61E1, seed)
                wanted = returned(start, 179)
                wanted[H], wanted[L] = divmod(address + 0x800, 256)
                wanted[D], wanted[E], wanted[B], wanted[C] = 0x9A, 0xD5, 0, 0xFD
                wanted[A] = expected[7][address - 0xC000 + 7 * 256]
                before_h, after_h = (address >> 8) + 7, wanted[H]
                wanted[F] = (after_h & 0xA8) | (64 if after_h == 0 else 0) | (16 if before_h & 15 == 15 else 0) | (4 if before_h == 127 else 0)
                registers[:] = start
                ports.writes.clear()
                run_to(cpu, RETURN)
                assert registers == wanted, ('ToggleSelectionMarker', selected, visible, seed)
                assert ports.writes == [(0x7FFD, 0x15 | (visible << 3)), (0x7FFD, 0x17 | (visible << 3))]
                assert memory.o7ffd == 0x17 | (visible << 3)
                # Сравнение всей памяти допускает только четыре временных байта ниже входного SP.
                expected[5][0x1FFA:0x1FFE] = memory.banks[5][0x1FFA:0x1FFE]
                assert all(bytes(bank) == bytes(want) for bank, want in zip(memory.banks, expected))
                toggles += 1
    return dict(pixel_cases=65536, selected_cases=256, toggle_cases=toggles, visible_cases=visible_cases,
                M1=dict(PixelAddress=22, FindSelectionMarker=37, ToggleSelectionMarker=179, SetVisibleScreen=14),
                T_states=dict(PixelAddress=109, FindSelectionMarker=206, ToggleSelectionMarker=1241, SetVisibleScreen=84),
                visible_single_RAM_write_and_port_checked=True,
                compared_banks=len(memory.banks),
                toggle_initial_R_values=256, toggle_final_BC=0x00FD,
                full_register_state_compared=True, toggle_all_banks_compared=True,
                toggle_allowed_stack_bytes=[0x5FFA, 0x5FFB, 0x5FFC, 0x5FFD],
                hardware_interrupt_delivery=False)


def check_graphics():
    cpu = init_cpu()
    memory, registers = cpu.memory, cpu.registers
    registers[:] = get_registers(dict(BC=0x579B, IX=0xABCD, IY=0x5C3A,
        **{'^HL': 0x3579, '^DE': 0x468A, '^BC': 0x579B, '^AF': 0x9669}), None, False)
    put(memory, 0x5FFE, RETURN.to_bytes(2, 'little'))

    def call(entry, M1=None, ticks=None):
        registers[SP], registers[PC] = 0x5FFE, entry
        initial = registers.copy()
        initial_R, initial_T = registers[R], registers[T]
        run_to(cpu, RETURN)
        assert registers[SP] == MENU_ENTRY
        if M1 is not None:
            assert registers[R] == (initial_R & 128) | ((initial_R + M1) & 127), (entry, M1)
            assert registers[T] - initial_T == ticks, (entry, ticks)
            changed = {A, F, D, E, R, T, PC, SP} if entry == 0x63B9 else {A, F, H, L, R, T, PC, SP}
            assert all(value == initial[n] for n, value in enumerate(registers) if n not in changed), entry

    for y in range(192):
        for x in range(256):
            registers[D], registers[E] = y, x
            call(0x638F)
            assert registers[H] * 256 + registers[L] == screen_address(y, x // 8)
            assert registers[A] == x & 7
        for column in range(32):
            address = screen_address(y, column)
            following = screen_address(y + 1, column)
            preceding = screen_address(y - 1, column) if y else 0x3FE0 + column
            # Расчёт стоимости по положению строки ULA, независимо от исполняемых переходов.
            next_cost = (4, 26) if y & 7 != 7 else (8, 46) if y & 0x38 == 0x38 else (12, 65)
            prev_cost = (5, 32) if y & 7 else (10, 64) if y & 0x38 else (14, 83)
            registers[H], registers[L] = divmod(address, 256)
            call(0x63AA, *next_cost)
            assert registers[H] * 256 + registers[L] == following
            registers[D], registers[E] = divmod(address, 256)
            call(0x63B9, *next_cost)
            assert registers[D] * 256 + registers[E] == following
            registers[H], registers[L] = divmod(address, 256)
            call(0x63C8, *prev_cost)
            assert registers[H] * 256 + registers[L] == preceding

    memory.out7ffd(0x17)
    screen = memory.banks[7]
    screen[:] = b'\xA5' * len(screen)
    call(0x6144)
    assert bytes(screen) == bytes(6144) + b'\x07' * 769 + b'\xA5' * (len(screen) - 6913)
    return dict(pixel_cases=192 * 256, row_cases=192 * 32 * 3, clear_writes=6913,
                row_M1_and_T_states_checked=True,
                row_unaffected_registers_compared=True,
                next_row_M1_T_states=[[4, 26], [8, 46], [12, 65]],
                previous_row_M1_T_states=[[5, 32], [10, 64], [14, 83]],
                clear_last_address=0xDB00)


def check_menu_keys_and_blink():
    cpu = init_cpu()
    memory, registers = cpu.memory, cpu.registers
    run_to(cpu, MENU_HALT)

    def frame(*keys):
        cpu.tracer.pressed = keys
        assert registers[PC] == MENU_HALT and registers[IFF]
        registers[T] = (registers[T] // cpu.frame_duration + 1) * cpu.frame_duration
        cpu.run()
        assert cpu.accept_interrupt(registers, memory, MENU_HALT) and registers[PC] == 0x5F5F
        run_to(cpu, MENU_HALT)
        assert registers[SP] == MENU_ENTRY

    initial = [bytes(memory.banks[page][0x8ED + 256 * row] for row in range(8)) for page in (5, 7)]
    glyph = RAW[0x3ACD:0x3AD5]
    assert memory[0x61A6] == 8
    for tick in range(1, 18):
        frame()
        assert memory[0x6189] == -tick & 7
        for page, original in zip((5, 7), initial):
            mask = glyph if ((tick - 1) // 8) % 2 == 0 else bytes(8)
            observed = bytes(memory.banks[page][0x8ED + 256 * row] for row in range(8))
            assert observed == bytes(a ^ b for a, b in zip(original, mask))

    previous = (((0xEFFE, 2),), ((0xFBFE, 1),), ((0xFBFE, 2),), ((0xFEFE, 1), (0xEFFE, 8)))
    following = (((0xEFFE, 4),), ((0xFDFE, 1),), ((0xFDFE, 2),), ((0xFEFE, 1), (0xEFFE, 16)))
    for advance, retreat in zip(following, previous):
        frame(*advance)
        assert memory[0x62C8] == 2 and memory[0x609A] == 2
        frame(*advance)
        assert memory[0x62C8] == 2
        frame()
        frame(*retreat)
        assert memory[0x62C8] == 1 and memory[0x609A] == 1
        frame(*retreat)
        assert memory[0x62C8] == 1
        frame()

    confirmations = ((0xEFFE, 1), (0xBFFE, 1), (0x7FFE, 1))
    for expected_mode, key in enumerate(confirmations, 1):
        frame((0xFDFE, 1))
        frame()
        frame(key)
        assert bytes(memory[0x62CA:0x62CC]) == b'\x55\x63'
        frame(key)
        assert memory[0x6330] == (expected_mode - 1) % 3
        frame()
        frame(key)
        assert memory[0x6330] == expected_mode % 3
        frame()
        frame((0xFDFE, 1))
        frame()
        frame(key)
        assert bytes(memory[0x62CA:0x62CC]) == b'\x39\x63' and memory[0x62C8] == 1
        frame()
    return dict(irq_blink_frames=17, blink_period_frames=8, previous_key_profiles=len(previous),
                following_key_profiles=len(following), confirm_key_profiles=len(confirmations))


def main():
    result = dict(passed=True, graphics=check_graphics(), address_contracts=check_address_contracts(),
                  keyboard_and_blink=check_menu_keys_and_blink(),
                  producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  original_disk_sha256=sha256(DISK).hexdigest(),
                  original_RUN_sha256=sha256(RAW).hexdigest(),
                  contract_source_sha256={name: sha256((ROOT / 'Source/ArchiveRun' / (name + '.asm')).read_bytes()).hexdigest()
                                         for name in ('PixelAddress', 'FindSelectionMarker', 'ToggleSelectionMarker',
                                                      'NextBitmapRowHL', 'NextBitmapRowDE', 'PrevBitmapRowHL',
                                                      'SetVisibleScreen')},
                  assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ArchiveRunPrimitivesVerification.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
