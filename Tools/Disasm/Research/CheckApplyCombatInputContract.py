"""Два селектора, перенос альтернативного AF через пустой второй блок и стек.

Документация: [составной селектор](../../../Docs/FighterAssets.md#составной-договор-применения-ввода)
"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from CheckArchiveEngineSource import DISK_OFFSET, PHYSICAL_SIZE, compare_source
from CheckFighterRepeatFlags import Writes
from CheckFighterSelectorContract import expected_selection
from CheckMusic import ROOT, Simulator, get_registers
from skoolkit.simutils import PC, SP, R, T, xA, xF


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert len(disk) == 655360 and sha256(disk).hexdigest() == manifest['sha256']
    raw = disk[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    instructions = []
    assert compare_source(raw, instructions_out=instructions) == (1325, 653)
    code = dict(instructions)
    assert code[0x441A] == code[0x4421] == 'CALL#448B'
    memory = Writes(65536)
    memory[0x4000:0x4000 + len(raw)] = raw
    memory[0x7FFE:0x8000] = bytes.fromhex('ff3f')
    expected_memory = bytearray(memory)
    cpu = Simulator(memory)
    blocks = []
    # Чтение исходных 36 блоков правил, обёртка сама таблицу не изменяет.
    for action in range(36):
        block = int.from_bytes(memory[0x44DE + 2 * action:0x44E0 + 2 * action], 'little')
        blocks.append((block, [tuple(memory[block + 1 + 5 * i:block + 6 + 5 * i]) for i in range(memory[block])]))
    patterns = ((0,0),(1,0),(2,0),(4,0),(8,0),(16,0),(0,1),(0,2),(0,4),(0,8),(31,15))
    cases, branches, alternate_retained = 0, Counter(), 0
    for first_action, second_action, (primary, extra), first_repeated, second_repeated in product(
            range(36), range(36), patterns, (False,True), (False,True)):
        memory.recording = False
        inputs = ((0x4842, first_action, primary, extra, extra if first_repeated else extra ^ 1, 0x1D),
                  (0x4895, second_action, primary ^ 31, extra ^ 15,
                   extra ^ 15 if second_repeated else extra ^ 14, 0x24))
        initial = get_registers(dict(PC=0x4416, SP=0x7FFE, HL=0x1357, DE=0x247A,
            BC=0x36C9, AF=(cases * 73) & 65535, IX=0xABCD, IY=0x5C3A,
            **{'^HL':0x369C, '^DE':0x47AD, '^BC':0x58BE, '^AF':(cases * 137) & 65535}), None, False)
        initial[R], initial[14], initial[26], initial[27] = cases & 255, (31 * cases) & 255, cases & 1, cases % 3
        cpu.registers[:] = initial
        wanted, writes, paths = initial.copy(), [], []
        # Составление уже проверенных договоров, отсутствующие обновления AF' должны сохранить предыдущий результат.
        for state, action, p, e, previous, return_low in inputs:
            for offset, value in ((5,action),(73,p),(74,e),(78,previous)):
                memory[state + offset] = expected_memory[state + offset] = value
            block, rules = blocks[action]
            updates, selected_writes, path = expected_selection(state, block, rules, p, e, previous)
            for register, value in updates.items():
                wanted[register] = value
            writes += [(0x7FFC,return_low),(0x7FFD,0x44)] + selected_writes
            paths.append(path)
        wanted[8], wanted[9], wanted[PC], wanted[SP] = 0x48, 0x95, 0x3FFF, 0x8000
        if paths[1] == 'empty' and (wanted[xA],wanted[xF]) != (initial[xA],initial[xF]):
            alternate_retained += 1
        memory.writes, memory.recording = [], True
        m1 = 0
        for _ in range(512):
            pc = cpu.registers[PC]
            if pc == 0x3FFF:
                break
            assert pc in code and (0x4416 <= pc < 0x4425 or 0x448B <= pc < 0x44DE)
            m1 += 2 if memory[pc] in (0xCB,0xDD,0xED,0xFD) else 1
            cpu.run()
        else:
            raise AssertionError('Обёртка селекторов не вернулась')
        memory.recording = False
        wanted[R] = (initial[R] & 128) | ((initial[R] + m1) & 127)
        assert all(value == wanted[i] for i,value in enumerate(cpu.registers) if i != T), (inputs,paths)
        assert memory.writes == writes
        for address,value in writes:
            expected_memory[address] = value
        branches['/'.join(paths)] += 1
        cases += 1
    assert cases == 57024 and len(branches) == 9 and alternate_retained > 0
    assert bytes(memory) == expected_memory
    paths = ['Source/ArchiveEngine/ApplyCombatInput.asm','Source/ArchiveEngine/SelectFighterAction.asm']
    return dict(passed=True, original_disk_sha256=sha256(disk).hexdigest(), ENGINE_sha256=sha256(raw).hexdigest(),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        source_sha256={path:sha256((ROOT/path).read_bytes()).hexdigest() for path in paths},
        helper_sha256={name:sha256((Path(__file__).parent/name).read_bytes()).hexdigest()
                      for name in ('CheckFighterSelectorContract.py','CheckFighterRepeatFlags.py')},
        cases=cases, paired_branches=dict(branches), input_action_pairs=1296, input_patterns=len(patterns),
        repeated_extra_branch_pairs=4, empty_second_retains_changed_first_AF=alternate_retained,
        all_registers_except_independent_T_checked=True, exact_simulator_write_sequence_checked=True,
        final_full_RAM_checked=True, final_temporary_stack_word=0x4424,
        keyboard_ports_polled=False, full_key_pair_product=False, physical_bus_write_order_modelled=False,
        IRQ_enabled=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/ApplyCombatInputContractVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('passed','cases','paired_branches','empty_second_retains_changed_first_AF')}))
