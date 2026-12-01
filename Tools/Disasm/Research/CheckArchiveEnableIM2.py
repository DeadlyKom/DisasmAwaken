"""Подготовка IM2 RUN, флаги заполнения и принятие IRQ после EI/RET.

Документация: ../../../Docs/StartArchiveMenu.md#полный-договор-подготовки-im2
"""
from hashlib import sha256
from inspect import getsource
import json
from pathlib import Path

from CheckArchiveEngineSource import compare_source
from CheckBankStripArchiveConsumer import ExtendedMemory
from CheckMusic import Simulator, get_registers
from CheckStartArchiveMenu import PagingPorts
from CheckStationFlightCycle import put, DISK, ROOT
from InspectZ80 import decoder
from skoolkit.simutils import A, F, B, C, D, E, H, L, PC, SP, R, T, I, IM, IFF

RETURN, ENTRY, EI_PC, RET_PC = 0x5BFF, 0x6159, 0x6177, 0x6178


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
                self.writes.append((self.cpu.registers[PC], address, value))
            super().__setitem__(address, value)

    memory = Memory()
    put(memory, 0x6000, raw[:0x3CDD])
    baseline = [bytes(bank) for bank in memory.banks]
    cpu = Simulator(memory, config={'fast_ldir': False, 'fast_djnz': False})
    memory.cpu = cpu
    ports = PagingPorts(memory)
    cpu.set_tracer(ports)
    registers = cpu.registers
    cases, EI_rejections, IRQ_routes = 0, 0, 0
    R_values, F_values = set(), set()

    # Перебор всех A и восьми сочетаний сохраняемых S/Z/Carry, прочие биты F и R варьируются совместно с ними.
    for input_A in range(256):
        for szc in range(8):
            for bank, data in zip(memory.banks, baseline):
                bank[:] = data
            memory.out7ffd(0x10)
            memory[0x62C8], memory[0x6228] = 1, 0
            put(memory, 0x5FFE, RETURN.to_bytes(2, 'little'))
            expected = [bytearray(bank) for bank in memory.banks]
            expected[5][0x1E00:0x1F01] = b'\x5F' * 257
            expected[5][0x1F5F:0x1F62] = bytes.fromhex('C37961')
            input_F = (input_A & 0x3E) | (szc & 1) | ((szc & 2) << 5) | ((szc & 4) << 5)
            initial = get_registers(dict(PC=ENTRY, SP=0x5FFE, HL=0x1357, DE=0x2468,
                BC=0x579B, AF=(input_A << 8) | input_F, IX=0xABCD, IY=0x5C3A,
                **{'^HL': 0x3579, '^DE': 0x468A, '^BC': 0x579B, '^AF': 0x9669}), None, False)
            initial[R], initial[T], initial[I], initial[IM], initial[IFF] = (input_A * 73 + szc * 17) & 255, 0, input_A ^ 0xC3, input_A % 3, 0
            R_values.add(initial[R])
            F_values.add(input_F)
            wanted = initial.copy()
            wanted[H], wanted[L], wanted[D], wanted[E], wanted[B], wanted[C], wanted[A] = 0x61, 0x79, 0x5F, 1, 0, 0, 0x5E
            total = (input_A + 0x5F) & 255
            wanted[F] = (input_F & 0xC1) | (total & 8) | ((total & 2) << 4)
            wanted[PC], wanted[SP], wanted[I], wanted[IM], wanted[IFF] = RETURN, 0x6000, 0x5E, 2, 1
            wanted[R], wanted[T] = (initial[R] & 128) | ((initial[R] + 529) & 127), 5499
            registers[:] = initial
            ports.writes.clear()
            memory.writes = []
            M1 = 0
            for _ in range(400):
                pc = registers[PC]
                if pc == RETURN:
                    break
                assert ENTRY <= pc <= RET_PC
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
                if pc == EI_PC:
                    # Проверка задержки EI, отклонённое принятие IRQ не должно менять регистры или память.
                    before = registers.copy()
                    writes = list(memory.writes)
                    memory.recording = True
                    try:
                        assert not cpu.accept_interrupt(registers, memory, EI_PC)
                    finally:
                        memory.recording = False
                    assert registers == before and memory.writes == writes
                    EI_rejections += 1
            else:
                raise AssertionError('IM2 setup did not return')
            assert registers == wanted and M1 == 529, (input_A, input_F)
            expected_writes = [(0x615F, 0x5E00, 0x5F)] + [(0x6164, address, 0x5F) for address in range(0x5E01, 0x5F01)]
            expected_writes += [(0x6168, 0x5F5F, 0xC3), (0x616E, 0x5F60, 0x79), (0x616E, 0x5F61, 0x61)]
            assert sorted(memory.writes) == sorted(expected_writes)
            assert all(bytes(bank) == bytes(want) for bank, want in zip(memory.banks, expected))
            assert not ports.writes and memory.o7ffd == 0x10
            # Проверка всех двухбайтовых векторов, включая FF с верхним байтом по 5F00.
            assert all(memory[0x5E00 + bus] | (memory[0x5E01 + bus] << 8) == 0x5F5F for bus in range(256))
            memory.writes = []
            memory.recording = True
            try:
                assert cpu.accept_interrupt(registers, memory, RET_PC)
                irq = wanted.copy()
                irq[PC], irq[SP], irq[IFF] = 0x5F5F, 0x5FFE, 0
                irq[R], irq[T] = (wanted[R] & 128) | ((wanted[R] + 1) & 127), wanted[T] + 19
                assert registers == irq
                cpu.run()
            finally:
                memory.recording = False
            irq[PC], irq[R], irq[T] = 0x6179, (irq[R] & 128) | ((irq[R] + 1) & 127), irq[T] + 10
            assert registers == irq
            assert sorted(memory.writes) == [(RETURN, 0x5FFE, RETURN & 255), (RETURN, 0x5FFF, RETURN >> 8)]
            assert all(bytes(bank) == bytes(want) for bank, want in zip(memory.banks, expected))
            IRQ_routes += 1
            cases += 1

    assert len(R_values) == len(F_values) == 256
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=sha256(DISK).hexdigest(), original_RUN_sha256=sha256(raw).hexdigest(),
        source_sha256=sha256((ROOT / 'Source/ArchiveRun/EnableMenuInterrupts.asm').read_bytes()).hexdigest(),
        interrupt_acceptor_sha256=sha256(getsource(Simulator.accept_interrupt).encode('utf-8')).hexdigest(),
        cases=cases, input_A_values=256, independent_input_SZC_combinations=8,
        input_F_values=sorted(F_values), input_R_values=sorted(R_values),
        other_F_bits_and_R_coupled_to_profile=True, full_joint_AF_R_domain_exhausted=False,
        setup_M1=529, setup_ticks=5499, setup_byte_writes=260, no_own_stack_writes=True,
        compared_banks=len(memory.banks), all_registers_and_CPU_writes_compared=True,
        temporary_stack_exclusion=False, all_256_bus_vectors_checked_statically=True,
        rejected_IRQ_immediately_after_EI=EI_rejections, accepted_IRQ_after_RET=IRQ_routes,
        Simulator_interrupt_bus_value=255, relay_JP_executed=True, ISR_body_executed=False,
        NMI_delivered=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ArchiveEnableIM2Verification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{cases} подготовок IM2, {EI_rejections} задержек EI, {IRQ_routes} переходов через вектор и JP')
    return result


if __name__ == '__main__':
    inspect()
