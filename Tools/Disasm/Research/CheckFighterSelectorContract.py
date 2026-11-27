"""Полный договор селектора на исходных правилах и штатных битах клавиш.

Документация: [договор селектора](../../../Docs/FighterAssets.md#договор-селектора-действий)
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckArchiveEngineSource import DISK_OFFSET, PHYSICAL_SIZE, compare_source
from CheckFighterRepeatFlags import Writes
from CheckMusic import ROOT, Simulator, get_registers, PC, SP
from skoolkit.simutils import A, F, B, C, D, E, H, L, R, T, xA, xF


def logic_flags(value):
    return (value & 0xA8) | (64 if value == 0 else 0) | (4 if value.bit_count() % 2 == 0 else 0)


def decrement_flags(before):
    value = (before - 1) & 255
    return (value & 0xA8) | 2 | (64 if value == 0 else 0) | (16 if before & 15 == 0 else 0) | (4 if before == 128 else 0)


def expected_selection(state, block, rules, primary, extra, previous):
    """Формула одного селектора, отсутствующие регистры в результате сохраняются."""
    count = len(rules)
    repeated = extra == previous
    effective = 0 if repeated else extra
    writes = [(state + 74, 0)] if repeated else [(state + 78, extra)]
    writes += [(state + 73, 0), (state + 74, 0)]
    updates = {B:effective, C:primary, D:block >> 8, E:block & 255,
               A:0, F:0x44 if count == 0 else 0x42}
    out_hl, path = block if count == 0 else block + 1 + 5 * count, 'empty' if count == 0 else 'no_match'
    # Расчёт первого совпадения и альтернативного AF, хранящего счётчик либо последний отказ.
    for index, (pm, pv, em, ev, target) in enumerate(rules):
        failed = (primary & pm) ^ pv
        if failed == 0:
            failed = (effective & em) ^ ev
        if failed == 0:
            updates[A], updates[F] = target, 0x44
            updates[xA], updates[xF] = count - index, logic_flags(count) if index == 0 else decrement_flags(count - index + 1)
            out_hl, path = block + 5 * (index + 1), 'match'
            writes.append((state + 5, target))
            break
        updates[xA], updates[xF] = failed, logic_flags(failed)
    updates[H], updates[L] = out_hl >> 8, out_hl & 255
    return updates, writes, path


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert len(disk) == 655360 and sha256(disk).hexdigest() == manifest['sha256']
    raw = disk[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    instructions = []
    assert compare_source(raw, instructions_out=instructions) == (1325, 653)
    code = dict(instructions)
    memory = Writes(65536)
    memory[0x4000:0x4000 + len(raw)] = raw
    memory[0x7FFE:0x8000] = bytes.fromhex('ff3f')
    expected_memory = bytearray(memory)
    cpu = Simulator(memory)
    cases, paths, m1_costs = 0, Counter(), set()
    # Контроль наблюдателя, запись прежнего нуля должна попадать в журнал.
    probe = Writes(65536)
    probe[0x3000:0x3003] = bytes.fromhex('320070')
    control = Simulator(probe)
    control.registers[PC] = 0x3000
    probe.writes, probe.recording = [], True
    control.run()
    assert probe.writes == [(0x7000, 0)]
    for state in (0x4842, 0x4895):
        assert int.from_bytes(memory[state + 75:state + 77], 'little') == 0x44DE
        for action in range(36):
            block = int.from_bytes(memory[0x44DE + 2 * action:0x44E0 + 2 * action], 'little')
            count = memory[block]
            rules = [tuple(memory[block + 1 + 5 * i:block + 6 + 5 * i]) for i in range(count)]
            for primary in range(32):
                for extra in range(16):
                    for repeated in (False, True):
                        previous = extra if repeated else extra ^ 1
                        memory.recording = False
                        for offset, value in ((5, action), (73, primary), (74, extra), (78, previous)):
                            memory[state + offset] = expected_memory[state + offset] = value
                        initial = get_registers(dict(PC=0x448B, SP=0x7FFE, HL=0x1357, DE=0x247A,
                            BC=0x36C9, AF=(cases * 73) & 65535, IX=state, IY=0x5C3A,
                            **{'^HL':0x369C, '^DE':0x47AD, '^BC':0x58BE, '^AF':(cases * 137) & 65535}), None, False)
                        initial[R] = (cases * 19) & 255
                        initial[14], initial[26], initial[27] = (cases * 31) & 255, cases & 1, cases % 3
                        cpu.registers[:] = initial
                        updates, writes, path = expected_selection(state, block, rules, primary, extra, previous)
                        wanted = initial.copy()
                        for register, value in updates.items():
                            wanted[register] = value
                        wanted[PC], wanted[SP] = 0x3FFF, 0x8000
                        memory.writes, memory.recording = [], True
                        m1 = 0
                        for _ in range(512):
                            pc = cpu.registers[PC]
                            if pc == 0x3FFF:
                                break
                            assert 0x448B <= pc < 0x44DE and pc in code
                            m1 += 2 if memory[pc] in (0xCB, 0xDD, 0xED, 0xFD) else 1
                            cpu.run()
                        else:
                            raise AssertionError('Селектор не вернулся')
                        memory.recording = False
                        wanted[R] = (initial[R] & 128) | ((initial[R] + m1) & 127)
                        assert all(value == wanted[i] for i, value in enumerate(cpu.registers) if i != T), (state, action, primary, extra, repeated, path)
                        assert memory.writes == writes
                        for address, value in writes:
                            expected_memory[address] = value
                        paths[path] += 1
                        m1_costs.add(m1)
                        cases += 1
    # Проверка всей RAM после индуктивной сверки каждой CPU-записи.
    assert bytes(memory) == expected_memory and cases == 73728
    return dict(passed=True, original_disk_sha256=sha256(disk).hexdigest(),
        ENGINE_sha256=sha256(raw).hexdigest(), producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        source_sha256=sha256((ROOT / 'Source/ArchiveEngine/SelectFighterAction.asm').read_bytes()).hexdigest(),
        write_observer_sha256=sha256((Path(__file__).parent / 'CheckFighterRepeatFlags.py').read_bytes()).hexdigest(),
        cases=cases, paths=dict(paths), M1_costs=sorted(m1_costs),
        states=[0x4842, 0x4895], Request_domain=[0, 35], PrimaryBits_domain=[0, 31], ExtraBits_domain=[0, 15],
        previous_extra_equality_branches=2, exact_main_and_alternative_AF=True,
        all_registers_except_independent_T_checked=True, exact_write_sequence_checked=True,
        unchanged_value_write_control=True, final_full_RAM_checked=True,
        own_stack_writes=0, assembly_executed=False, IRQ_enabled=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/FighterSelectorContractVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: result[key] for key in ('passed', 'cases', 'paths', 'M1_costs')}))
