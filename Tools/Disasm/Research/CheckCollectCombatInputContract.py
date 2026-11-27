"""Совместный опрос 18 клавиш, два настоящих CALL и договор накопления в IRQ.

Документация: [составной опрос](../../../Docs/FighterAssets.md#составной-договор-опроса-двух-бойцов)
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckArchiveEngineSource import DISK_OFFSET, PHYSICAL_SIZE, compare_source
from CheckFighterKeyboardContract import Ports
from CheckFighterRepeatFlags import Writes
from CheckMusic import ROOT, Simulator, get_registers
from skoolkit.simutils import A, F, B, C, D, E, H, L, PC, SP, R, T, xA, xF


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert len(disk) == 655360 and sha256(disk).hexdigest() == manifest['sha256']
    raw = disk[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    instructions = []
    assert compare_source(raw, instructions_out=instructions) == (1325, 653)
    code = dict(instructions)
    assert code[0x442E] == code[0x4435] == 'CALL#4439'
    memory = Writes(65536)
    memory[0x4000:0x4000 + len(raw)] = raw
    memory[0x7FFE:0x8000] = bytes.fromhex('ff3f')
    expected_memory = bytearray(memory)
    cpu, ports = Simulator(memory), Ports()
    cpu.set_tracer(ports)
    cases, profiles, costs = 0, Counter(), set()
    layouts = {}
    # Чтение двух независимых таблиц из исходных записей, включая ненулевую сторону.
    for state in (0x4842, 0x4895):
        for side in (0, 1, 255):
            offsets = [(0x1E if side == 0 else 0x2D) + 3 * i for i in range(5)]
            offsets += [0x3C + 3 * i for i in range(4)]
            layouts[state, side] = [(int.from_bytes(memory[state + offset:state + offset + 2], 'little'),
                                    memory[state + offset + 2]) for offset in offsets]

    def run(sides, pressed, old, profile):
        nonlocal cases
        memory.recording = False
        keys = layouts[0x4842, sides[0]] + layouts[0x4895, sides[1]]
        assert len(set(keys)) == 18
        for state, side, primary, extra in ((0x4842, sides[0], old[0], old[1]),
                                          (0x4895, sides[1], old[2], old[3])):
            for offset, value in ((0, side), (73, primary), (74, extra)):
                memory[state + offset] = expected_memory[state + offset] = value
        ports.values = {port: 255 for port, _ in keys}
        # Объединение нажатий обоих бойцов на общих электрических строках клавиатуры.
        for index, (port, mask) in enumerate(keys):
            if pressed & (1 << index):
                ports.values[port] &= ~mask
        ports.reads = []
        expected_reads = [(0x7FFE, ports.values[0x7FFE])]
        expected_reads += [(port, ports.values[port]) for port, _ in keys]
        writes, final_extra = [], old[3]
        for fighter, (state, return_low) in enumerate(((0x4842, 0x31), (0x4895, 0x38))):
            # Два CALL используют одни и те же два байта под входным SP.
            # Порядок этих байтов соответствует журналу симулятора, не модели шинных M-циклов Z80.
            writes += [(0x7FFC, return_low), (0x7FFD, 0x44)]
            primary, extra = old[2 * fighter:2 * fighter + 2]
            for index in range(9):
                if pressed & (1 << (9 * fighter + index)):
                    if index < 5:
                        primary |= 1 << index
                        writes.append((state + 73, primary))
                    else:
                        extra |= 1 << (index - 5)
                        writes.append((state + 74, extra))
            if fighter == 1:
                final_extra = extra
        initial = get_registers(dict(PC=0x4425, SP=0x7FFE, HL=0x1357, DE=0x247A,
            BC=0x36C9, AF=(cases * 73) & 65535, IX=0xABCD, IY=0x5C3A,
            **{'^HL':0x369C, '^DE':0x47AD, '^BC':0x58BE, '^AF':(cases * 137) & 65535}), None, False)
        initial[R], initial[14], initial[26], initial[27] = cases & 255, (cases * 31) & 255, cases & 1, cases % 3
        cpu.registers[:] = initial
        wanted = initial.copy()
        wanted[H], wanted[L], wanted[D], wanted[E] = 0x48, 0xDD, 0x48, 0x10
        wanted[B], wanted[C], wanted[A], wanted[F] = 0xDF, 0xFE, 0, 0x42
        wanted[8], wanted[9] = 0x48, 0x95
        wanted[xA] = final_extra if pressed & (1 << 17) else keys[-1][1]
        wanted[xF], wanted[PC], wanted[SP] = 0, 0x3FFF, 0x8000
        memory.writes, memory.recording = [], True
        m1 = 0
        for _ in range(512):
            pc = cpu.registers[PC]
            if pc == 0x3FFF:
                break
            assert 0x4425 <= pc < 0x448B and pc in code
            m1 += 2 if memory[pc] in (0xCB, 0xDD, 0xED, 0xFD) else 1
            cpu.run()
        else:
            raise AssertionError('Составной опрос не вернулся')
        memory.recording = False
        assert m1 == 322 + sum(side != 0 for side in sides) + 5 * pressed.bit_count()
        wanted[R] = (initial[R] & 128) | ((initial[R] + m1) & 127)
        assert all(value == wanted[i] for i, value in enumerate(cpu.registers) if i != T), (sides, pressed, old)
        assert memory.writes == writes and ports.reads == expected_reads
        for address, value in writes:
            expected_memory[address] = value
        cases += 1
        profiles[profile] += 1
        costs.add(m1)

    # Полное произведение всех 18 нажатий при исходных сторонах и пустых накопителях.
    for pressed in range(1 << 18):
        run((0, 1), pressed, (0, 0, 0, 0), 'all_eighteen_keys')
    # Другие стороны и повторные записи в заполненные накопители.
    for sides in ((0, 0), (1, 0), (255, 255)):
        for mask in range(512):
            pressed = mask | ((mask ^ 511) << 9)
            for old in (0, 255):
                run(sides, pressed, (old,) * 4, 'other_sides_and_existing_bits')
    # Все прежние байты каждого накопителя в смешанных профилях, без полного произведения четырёх байтов.
    for old in range(256):
        for pressed in (0, 0x15555, 0x3FFFF):
            run((0, 1), pressed, (old, old ^ 255, (17 * old) & 255, old ^ 0x55), 'old_accumulator_bytes')
    assert cases == 265984 and bytes(memory) == expected_memory
    paths = ['Source/ArchiveEngine/CollectCombatInput.asm', 'Source/ArchiveEngine/PollFighterKeys.asm']
    return dict(passed=True, original_disk_sha256=sha256(disk).hexdigest(), ENGINE_sha256=sha256(raw).hexdigest(),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        source_sha256={path:sha256((ROOT / path).read_bytes()).hexdigest() for path in paths},
        helper_sha256={name:sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
                      for name in ('CheckFighterKeyboardContract.py', 'CheckFighterRepeatFlags.py')},
        cases=cases, profiles=dict(profiles), M1_costs=sorted(costs), input_reads_per_call=19,
        real_original_CALLs_executed=2, final_temporary_stack_word=0x4438,
        exact_main_and_alternative_AF=True, all_registers_except_independent_T_checked=True,
        exact_simulator_write_sequence_checked=True, exact_input_read_sequence_checked=True,
        final_full_RAM_checked=True, bus_cycle_write_order_modelled=False,
        IRQ_enabled=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/CollectCombatInputContractVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('passed', 'cases', 'profiles', 'input_reads_per_call')}))
