"""Составной договор двух счётчиков, регистры, стек и независимая стоимость.

Документация: [обновление пары](../../../Docs/ArchiveEngineAnimation.md#составной-договор-счётчиков-обоих-бойцов)
"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from CheckArchiveEngineSource import DISK_OFFSET, PHYSICAL_SIZE, compare_source
from CheckFighterRepeatFlags import Writes, cp_flags
from CheckFighterSelectorContract import decrement_flags
from CheckMusic import ROOT, Simulator, get_registers
from skoolkit.simutils import A, F, PC, SP, R, T


def fixture(kind, value):
    fields = {5:value, 6:value, 16:1, 15:3, 24:4, 29:value & ~64,
              72:value, 79:value ^ 0xAA, 77:0xA7}
    if kind == 'new':
        fields[6] = value ^ 1
    elif kind == 'wait':
        fields[16] = value if value != 1 else 2
    elif kind == 'advance':
        fields[15] = 0
    elif kind == 'repeat':
        fields[29] = value | 64
    elif kind == 'wrap':
        fields[15] = 255
    elif kind == 'zero_count':
        fields[15], fields[24] = 255, 0
    else:
        assert kind == 'next'
    return fields


def expected_step(state, fields):
    request, loaded = fields[5], fields[6]
    if request != loaded:
        return (1, cp_flags(request, loaded)), [(state + 77, 1)], 9, 86, 'new'
    ticks = (fields[16] - 1) & 255
    writes = [(state + 16, ticks)]
    if ticks:
        return (ticks, decrement_flags(fields[16])), writes, 11, 98, 'wait'
    index = (fields[15] + 1) & 255
    writes += [(state + 77, 1), (state + 15, index)]
    if index < fields[24]:
        return (index, cp_flags(index, fields[24])), writes, 22, 190, 'advance'
    if fields[29] & 64:
        writes.append((state + 15, fields[72]))
        return (fields[72], 16 | (((state + 29) >> 8) & 0x28)), writes, 30, 259, 'repeat'
    writes += [(state + 5, fields[79]), (state + 15, 0)]
    return (0, 0x44), writes, 33, 287, 'next'


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert len(disk) == 655360 and sha256(disk).hexdigest() == manifest['sha256']
    raw = disk[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    instructions = []
    assert compare_source(raw, instructions_out=instructions) == (1325, 653)
    code = dict(instructions)
    assert code[0x41ED] == code[0x41F4] == 'CALL#41F8'
    memory = Writes(65536)
    memory[0x4000:0x4000 + len(raw)] = raw
    memory[0x7FFE:0x8000] = bytes.fromhex('ff3f')
    expected_memory = bytearray(memory)
    cpu = Simulator(memory)
    cases, pairs, costs = 0, Counter(), set()
    kinds = ('new', 'wait', 'advance', 'repeat', 'next', 'wrap', 'zero_count')
    # Произведение профилей обоих бойцов, каждый значащий байт принимает все 256 значений.
    for first_kind, second_kind, value in product(kinds, kinds, range(256)):
        memory.recording = False
        first, second = fixture(first_kind, value), fixture(second_kind, (73 * value + 19) & 255)
        for state, fields in ((0x4842, first), (0x4895, second)):
            for offset, byte in fields.items():
                memory[state + offset] = expected_memory[state + offset] = byte
        first_af, first_writes, first_m1, first_t, first_path = expected_step(0x4842, first)
        second_af, second_writes, second_m1, second_t, second_path = expected_step(0x4895, second)
        # Размещение возвратов двух CALL, порядок байтов соответствует журналу симулятора.
        writes = [(0x7FFC, 0xF0), (0x7FFD, 0x41)] + first_writes
        writes += [(0x7FFC, 0xF7), (0x7FFD, 0x41)] + second_writes
        initial = get_registers(dict(PC=0x41E9, SP=0x7FFE, HL=0x1357, DE=0x247A,
            BC=0x36C9, AF=(cases * 73) & 65535, IX=0xABCD, IY=0x5C3A,
            **{'^HL':0x369C, '^DE':0x47AD, '^BC':0x58BE, '^AF':(cases * 137) & 65535}), None, False)
        initial[R], initial[14], initial[26], initial[27], initial[T] = cases & 255, (31 * cases) & 255, cases & 1, cases % 3, cases % 1000
        cpu.registers[:] = initial
        wanted = initial.copy()
        wanted[A], wanted[F] = second_af
        wanted[8], wanted[9] = 0x48, 0x95
        m1 = 7 + first_m1 + second_m1
        cycles = 72 + first_t + second_t
        wanted[R] = (initial[R] & 128) | ((initial[R] + m1) & 127)
        wanted[PC], wanted[SP], wanted[T] = 0x3FFF, 0x8000, initial[T] + cycles
        memory.writes, memory.recording = [], True
        observed_m1 = 0
        for _ in range(128):
            pc = cpu.registers[PC]
            if pc == 0x3FFF:
                break
            assert 0x41E9 <= pc < 0x4236 and pc in code
            observed_m1 += 2 if memory[pc] in (0xCB, 0xDD, 0xED, 0xFD) else 1
            cpu.run()
        else:
            raise AssertionError('Обёртка счётчиков не вернулась')
        memory.recording = False
        assert list(cpu.registers) == list(wanted), (first_kind, second_kind, value, cycles,
            [(i, actual, wanted[i]) for i, actual in enumerate(cpu.registers) if actual != wanted[i]])
        assert observed_m1 == m1 and memory.writes == writes
        for address, byte in writes:
            expected_memory[address] = byte
        pairs[first_path + '/' + second_path] += 1
        costs.add((m1, cycles))
        cases += 1
    assert cases == 12544 and len(pairs) == 25 and bytes(memory) == expected_memory
    paths = ['Source/ArchiveEngine/AdvanceFighterFrames.asm', 'Source/ArchiveEngine/AdvanceFighterStep.asm']
    return dict(passed=True, original_disk_sha256=sha256(disk).hexdigest(), ENGINE_sha256=sha256(raw).hexdigest(),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        source_sha256={path:sha256((ROOT / path).read_bytes()).hexdigest() for path in paths},
        helper_sha256={name:sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
                      for name in ('CheckFighterRepeatFlags.py', 'CheckFighterSelectorContract.py')},
        cases=cases, paired_branches=dict(pairs), independent_costs=[dict(M1=m1,T=t) for m1,t in sorted(costs)],
        all_registers_including_T_R_checked=True, exact_simulator_write_sequence_checked=True,
        final_full_RAM_checked=True, final_temporary_stack_word=0x41F7,
        branch_base_costs=dict(new=[9,86],wait=[11,98],advance=[22,190],repeat=[30,259],next=[33,287]),
        full_cartesian_input_state_exhausted=False, physical_bus_write_order_modelled=False,
        IRQ_enabled=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/AdvanceFighterFramesContractVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('passed', 'cases', 'paired_branches')}))
