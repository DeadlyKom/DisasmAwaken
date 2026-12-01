"""Граница передачи START в ROM, флаги LDIR и отбрасывание кадра InvokeSelection.

Документация: ../../../Docs/StartArchiveMenu.md#граница-loadstartfile-перед-rom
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
from skoolkit.simutils import A, F, B, C, D, E, H, L, PC, SP, R, T, I, IM, IFF, xA, xF


def inspect():
    raw = DISK[0x87400:0x8B100]
    assert compare_source(raw, ROOT / 'Source/Files/45_RUN.inc', 0x6000) == (491, 47)
    key = b'START   C'
    assert raw[0x132:0x13B] == key
    flat = [0] * 65536
    flat[0x6000:0x6000 + len(raw)] = raw
    disassembler = decoder(flat)
    expected_code = {}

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
    profiles, direct, dispatched = Counter(), 0, 0

    for through_invoke in (False, True):
        for mode in range(3):
            for seed in range(16 if through_invoke else 256):
                for bank, data in zip(memory.banks, baseline):
                    bank[:] = data
                memory.out7ffd(0x1F)
                memory[0x6330] = mode
                input_SP = 0x5B40 if through_invoke else 0x5B20 + 2 * (seed & 31)
                put(memory, input_SP, (0x5BFF).to_bytes(2, 'little'))
                if through_invoke:
                    memory[0x609A], memory[0x62C8] = 0, 1
                    put(memory, 0x62CA, (0x6339).to_bytes(2, 'little'))
                expected = [bytearray(bank) for bank in memory.banks]
                expected[5][0x1F5E] = mode
                expected[5][0x1CDD:0x1CE6] = key
                expected[5][0x1FFE:0x2000] = bytes((0, 0x60))
                expected_writes = [(0x6112, 0x5F5E, mode)]
                expected_writes += [(0x6125, 0x5CDD + n, value) for n, value in enumerate(key)]
                expected_writes += [(0x612A, 0x5FFE, 0), (0x612A, 0x5FFF, 0x60)]
                if through_invoke:
                    # Расчёт брошенной рамки, сохранённый AF после CP 3 при исходном LastKey=0 равен #0093.
                    frame = bytes((6, 0x61, 0x93, 0, 3, 0x24))
                    expected[5][input_SP - 6 - 0x4000:input_SP - 0x4000] = frame
                    expected_writes += [(0x60EF, input_SP - 6, 6), (0x60EF, input_SP - 5, 0x61),
                        (0x60EB, input_SP - 4, 0x93), (0x60EB, input_SP - 3, 0),
                        (0x60EA, input_SP - 2, 3), (0x60EA, input_SP - 1, 0x24)]
                initial = get_registers(dict(PC=0x60DF if through_invoke else 0x610A, SP=input_SP,
                    HL=0x1357, DE=0x2468, BC=0x579B, AF=(seed << 8) | seed, IX=0xABCD, IY=0x5C3A,
                    **{'^HL': 0x3579, '^DE': 0x468A, '^BC': 0x579B, '^AF': 0x9669}), None, False)
                initial[R], initial[T], initial[I], initial[IM], initial[IFF] = seed, 0, 0x5E, seed % 3, seed & 1
                wanted = initial.copy()
                wanted[PC], wanted[SP], wanted[IM] = 0x3D13, 0x5FFE, 1
                wanted[H], wanted[L], wanted[D], wanted[E], wanted[B], wanted[C], wanted[A] = 0x60, 0, 0x5C, 0xE6, 0, 0x0E, 0xFF
                wanted[F] = 0x20 if through_invoke else (seed & 0xC1) | 0x20
                M1, ticks = (61, 527) if through_invoke else (35, 332)
                wanted[R], wanted[T] = (seed & 128) | ((seed + M1) & 127), ticks
                if through_invoke:
                    wanted[xA], wanted[xF] = initial[A], initial[F]
                registers[:] = initial
                memory.writes = []
                ports.writes.clear()
                total_M1, executed = 0, []
                # Исполнение прекращается до первого опкода ROM, байты и R каждой исходной команды сверяются отдельно.
                for _ in range(80):
                    pc = registers[PC]
                    if pc == 0x3D13:
                        break
                    assert 0x60DF <= pc < 0x6132 if through_invoke else 0x610A <= pc < 0x6132
                    if pc not in expected_code:
                        expected_code[pc] = bytes(next(iter(disassembler.disassemble(pc, pc + 1, 'h'))).bytes)
                    encoded = expected_code[pc]
                    assert bytes(memory[pc:pc + len(encoded)]) == encoded
                    increment = 2 if encoded[0] in (0xCB, 0xDD, 0xED, 0xFD) else 1
                    before_R = registers[R]
                    memory.recording = True
                    try:
                        cpu.run()
                    finally:
                        memory.recording = False
                    assert registers[R] == (before_R & 128) | ((before_R + increment) & 127)
                    total_M1 += increment
                    executed.append(pc)
                else:
                    raise AssertionError('ROM boundary not reached')
                assert registers == wanted and total_M1 == M1, (through_invoke, mode, seed)
                assert sorted(memory.writes) == sorted(expected_writes)
                assert all(bytes(bank) == bytes(want) for bank, want in zip(memory.banks, expected))
                assert ports.writes == [(0x7FFD, 0x10)] and memory.o7ffd == 0x10
                assert not through_invoke or 0x6106 not in executed
                profiles[through_invoke, mode, M1, ticks] += 1
                direct += not through_invoke
                dispatched += through_invoke

    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=sha256(DISK).hexdigest(), original_RUN_sha256=sha256(raw).hexdigest(),
        source_sha256={name: sha256((ROOT / 'Source/ArchiveRun' / (name + '.asm')).read_bytes()).hexdigest()
                       for name in ('LoadStartFile', 'InvokeSelection')},
        direct_cases=direct, through_InvokeSelection_cases=dispatched,
        profiles=[dict(through_InvokeSelection=k[0], mode=k[1], M1=k[2], ticks=k[3], cases=v) for k, v in profiles.items()],
        direct_all_initial_F_and_R_values_covered=True, initial_F_and_R_coupled=True,
        all_registers_and_all_banks_compared=True, compared_banks=len(memory.banks),
        all_CPU_writes_predicted_without_stack_exclusion=True, own_bytes_and_R_checked_per_instruction=True,
        old_input_stack_word_preserved_but_not_consumed=True, Invoke_AfterCallback_not_executed=True,
        stop_PC=0x3D13, ROM_execution=False, IRQ_NMI_delivered=False,
        assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ArchiveLoadStartPrefixVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{direct} прямых передач и {dispatched} через InvokeSelection, все записи и регистры совпали')
    return result


if __name__ == '__main__':
    inspect()
