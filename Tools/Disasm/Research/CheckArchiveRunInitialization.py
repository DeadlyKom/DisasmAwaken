"""Полная начальная фаза RUN до первого HALT, включая сохраняемое состояние повторного входа.

Документация: ../../../Docs/StartArchiveMenu.md#полный-договор-начальной-фазы-run
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckArchiveEngineSource import compare_source
from CheckBankStripArchiveConsumer import ExtendedMemory
from CheckMusic import Simulator, get_registers
from CheckStartArchiveMenu import PagingPorts
from CheckStationFlightCycle import put, DISK, ROOT
from InspectZ80 import decoder
from skoolkit.simutils import A, F, B, C, D, E, H, L, IXh, IXl, PC, SP, R, T, I, IM, IFF


def screen_address(y, column):
    return ((y & 0xC0) << 5) + ((y & 7) << 8) + ((y & 0x38) << 2) + column


def inspect():
    raw = DISK[0x87400:0x8B100]
    assert compare_source(raw, ROOT / 'Source/Files/45_RUN.inc', 0x6000) == (491, 47)
    flat = [0] * 65536
    flat[0x6000:0x6000 + len(raw)] = raw
    disassembler = decoder(flat)
    code = {}

    class Memory(ExtendedMemory):
        recording = False
        def __setitem__(self, address, value):
            if self.recording:
                pc = self.cpu.registers[PC]
                opcode = self[pc]
                if opcode in (0xC5, 0xD5, 0xE5, 0xF5, 0xCD) or opcode in (0xDD, 0xFD) and self[pc + 1] == 0xE5:
                    self.stack_writes.append(address)
            super().__setitem__(address, value)

    memory = Memory()
    put(memory, 0x6000, raw[:0x3CDD])
    baseline = [bytes(bank) for bank in memory.banks]
    cpu = Simulator(memory, config={'fast_ldir': False, 'fast_djnz': False})
    memory.cpu = cpu
    ports = PagingPorts(memory)
    cpu.set_tracer(ports)
    registers = cpu.registers
    cases, profiles, initial_Rs, final_Fs = 0, Counter(), set(), set()

    for mode in range(3):
        for selected in range(3):
            for tag in range(8):
                for bank, data in zip(memory.banks, baseline):
                    bank[:] = data
                memory.out7ffd(0x10)
                memory[0x6330], memory[0x62C8], memory[0x609A], memory[0x6189] = mode, selected, tag & 3, tag
                memory[0x5F5E] = (mode + 1) % 3
                caption = int.from_bytes(raw[0x332 + 2 * mode:0x334 + 2 * mode], 'little')
                put(memory, 0x6359, caption.to_bytes(2, 'little'))
                put(memory, 0x5B40, (0x5BFF).to_bytes(2, 'little'))
                expected = [bytearray(bank) for bank in memory.banks]
                expected[5][:0x1B00], expected[7][:0x1B00] = raw[0x3DD:0x1EDD], raw[0x1EDD:0x39DD]
                # Расчёт очистки прежней стрелки и исходных строк независимо от процедур CPU.
                for page in (5, 7):
                    for row in range(8):
                        expected[page][screen_address(112 + 8 * selected + row, 13)] = 0
                    for y, text in ((120, b'Start'), (128, b'Options')):
                        for column, char in enumerate(text):
                            for row in range(8):
                                expected[page][screen_address(y + row, 14 + column)] ^= raw[0x39DD + 8 * (char - 32) + row]
                    for row in range(8):
                        expected[page][screen_address(120 + row, 13)] ^= raw[0x3ACD + row]
                last_pixel = expected[7][screen_address(127, 13)]
                expected[5][0x1E00:0x1F01] = b'\x5F' * 257
                expected[5][0x1F5F:0x1F62] = bytes.fromhex('C37961')
                expected[5][0x2228] = 1
                expected[5][0x22C6:0x22CC] = bytes.fromhex('2ED001023963')
                initial = get_registers(dict(PC=0x6000, SP=0x5B40, HL=0x1357, DE=0x2468,
                    BC=0x579B, AF=((tag * 29) << 8) | (tag ^ 0xA5), IX=0xABCD, IY=0x5C3A,
                    **{'^HL': 0x3579, '^DE': 0x468A, '^BC': 0x579B, '^AF': 0x9669}), None, False)
                initial[R], initial[T], initial[I], initial[IM], initial[IFF] = (tag * 29 + mode * 83 + selected * 17) & 255, 0, 0xC3, tag % 3, tag & 1
                initial_Rs.add(initial[R])
                wanted = initial.copy()
                wanted[PC], wanted[SP], wanted[I], wanted[IM], wanted[IFF] = 0x6029, 0x6000, 0x5E, 2, 1
                wanted[H], wanted[L], wanted[D], wanted[E], wanted[B], wanted[C], wanted[A] = 0x61, 0x79, 0x5F, 1, 0, 0, 0x5E
                total = (last_pixel + 0x5F) & 255
                wanted[F] = 0x80 | (total & 8) | ((total & 2) << 4)
                wanted[IXh], wanted[IXl] = 0x63, 0x53
                wanted[R], wanted[T] = (initial[R] & 128) | ((initial[R] + 30190) & 127), 310208
                registers[:] = initial
                ports.writes.clear()
                memory.stack_writes = []
                M1 = 0
                for _ in range(40000):
                    pc = registers[PC]
                    if pc == 0x6029:
                        break
                    if pc not in code:
                        code[pc] = bytes(next(iter(disassembler.disassemble(pc, pc + 1, 'h'))).bytes)
                    encoded = code[pc]
                    assert bytes(memory[pc:pc + len(encoded)]) == encoded
                    increment = 2 if encoded[0] in (0xCB, 0xDD, 0xED, 0xFD) else 1
                    before_R = registers[R]
                    memory.recording = True
                    try:
                        cpu.run()
                    finally:
                        memory.recording = False
                    assert registers[R] == (before_R & 128) | ((before_R + increment) & 127)
                    M1 += increment
                else:
                    raise AssertionError('first HALT not reached')
                assert registers == wanted and M1 == 30190, (mode, selected, tag)
                assert min(memory.stack_writes) == 0x5FF4 and max(memory.stack_writes) == 0x5FFF
                expected[5][0x1FF4:0x2000] = memory.banks[5][0x1FF4:0x2000]
                assert all(bytes(bank) == bytes(want) for bank, want in zip(memory.banks, expected)), (mode, selected, tag)
                expected_ports = [(0xFE, 0), (0x7FFD, 0x15), (0x7FFD, 0x1F)]
                expected_ports += [(0x7FFD, 0x1D), (0x7FFD, 0x1F)] * 5
                assert ports.writes == expected_ports and memory.o7ffd == 0x1F
                final_Fs.add(registers[F])
                profiles[mode, selected] += 1
                cases += 1

    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=sha256(DISK).hexdigest(), original_RUN_sha256=sha256(raw).hexdigest(),
        source_sha256=sha256((ROOT / 'Source/ArchiveRun/RunMenu.asm').read_bytes()).hexdigest(),
        const_source_sha256=sha256((ROOT / 'Includes/Const/ArchiveRun.inc').read_bytes()).hexdigest(),
        cases=cases, profiles=[dict(Current=k[0], old_Selected=k[1], cases=v) for k, v in profiles.items()],
        input_LastKey_values=[0, 1, 2, 3], input_BlinkCounter_values=list(range(8)),
        initial_R_values=sorted(initial_Rs), other_inputs_coupled_to_profile=True,
        boundary_PC=0x6029, HALT_executed=False, IRQ_NMI_delivered=False,
        initializer_M1=30190, initializer_ticks=310208, final_F_values=sorted(final_Fs),
        all_registers_and_16_banks_compared=True, independent_screens_and_font_oracle=True,
        bytes_and_R_checked_per_instruction=True, ports_independently_predicted=True,
        observed_temporary_stack_interval=[0x5FF4, 0x6000],
        temporary_stack_byte_values_independently_predicted=False,
        Current_LastKey_ModeCaption_MemoryMode_BlinkCounter_preservation_checked=True,
        reentry_fields_prepared_not_obtained_from_full_ROM_return=True,
        all_keyboard_frames_or_native_run_proved=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ArchiveRunInitializationVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{cases} начальных фаз, оба экрана, состояние, регистры, R, такты и порты совпали')
    return result


if __name__ == '__main__':
    inspect()
