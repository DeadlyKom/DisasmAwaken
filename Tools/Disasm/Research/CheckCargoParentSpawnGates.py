"""Исходные R-зависимые ветви двух родителей и создаваемые ими виды груза.

Документация: ../../../Docs/ActionClass19Spawn.md#случайные-границы-двух-родительских-вызовов
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckActionParameterActivation import flat_action
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    baseline = flat_action()
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {r['address']: r for g in json.loads(flow_bytes) if g['name'] == 'Action' for r in g['instructions']}
    # Проверка оригинальных команд перед созданием условных входов родительского суффикса.
    for pc, row in code.items():
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        if pc >= 0x6000:
            assert bytes(baseline[pc:pc + len(raw)]) == raw
    assert code[0xF1BB]['operation'] == 'CALL #6417'
    assert code[0xF302]['operation'] == 'CALL #6417'
    groups = []
    zero_counter_repeats = 0
    parent = 0xA700
    # Исполнение обеих R-зависимых ветвей с обычным классом и исключением класса 8.
    for state, start, fallback in ((2, 0xF188, 0xF1CD), (0x10, 0xF2CF, 0xF314)):
        for cls in (1, 8):
            counts = Counter()
            pairs = Counter()
            kind18 = []
            for seed in range(256):
                memory = baseline.copy()
                for index in range(25):
                    address = 0xA100 + 64 * index
                    memory[address:address + 2] = [0, 0x80]
                    memory[address + 24] = 0
                memory[0xA740:0xA742] = [0x80, 0x80]
                memory[0xA01C] = 0xFE
                for axis in range(3):
                    memory[parent + 2 * axis:parent + 2 * axis + 2] = [0x38, 0xFF]
                for offset in (7, 8, 9, 16, 19):
                    memory[parent + offset] = 0
                memory[parent + 10], memory[parent + 18], memory[parent + 24] = state, cls, 1
                memory[0xBFFE:0xC000] = [255, 63]
                cpu = Simulator(memory)
                cpu.registers[:] = get_registers(dict(PC=start, SP=0xBFFE, IX=parent, R=seed), None, False)
                gate_R = creator_R = None
                called = False
                for _ in range(2500):
                    pc = cpu.registers[PC]
                    if pc in (fallback, 0xF0F8):
                        break
                    if pc == start + 2:
                        gate_R = cpu.registers[0]
                    elif pc == 0x6417:
                        called = True
                    elif pc == 0x6429:
                        creator_R = cpu.registers[0]
                    cpu.run()
                else:
                    raise AssertionError(('step_limit', state, cls, seed))
                assert cpu.registers[SP] == 0xBFFE
                assert gate_R is not None
                if called:
                    assert memory[parent + 24] == 0
                    assert memory[parent + 10] == (state if cls == 8 else 0x0F)
                    kind, amount = memory[0xA123], memory[0xA111]
                    assert kind == ((creator_R & 31) if (creator_R & 31) < 27 else (creator_R & 31) - 5)
                    assert amount == ((creator_R & 0x70) >> 4) + 1
                    pairs[kind, amount] += 1
                    if kind == 18:
                        kind18.append(dict(initial_R=seed, parent_read_R=gate_R,
                            creator_read_R=creator_R, amount=amount, parent_state_after=memory[parent + 10]))
                    if cls == 8:
                        before_repeat = memory.copy()
                        cpu.registers[:] = get_registers(dict(PC=start, SP=0xBFFE, IX=parent, R=seed), None, False)
                        repeat_calls = 0
                        # Проверка повторного допущенного вызова после расходования единственной попытки.
                        for _ in range(2500):
                            repeat_pc = cpu.registers[PC]
                            if repeat_pc == 0xF0F8:
                                break
                            assert repeat_pc != fallback
                            if repeat_pc == 0x6417:
                                repeat_calls += 1
                            cpu.run()
                        else:
                            raise AssertionError(('repeat_step_limit', state, seed))
                        assert repeat_calls == 1 and cpu.registers[SP] == 0xBFFE
                        assert memory == before_repeat, (state, seed, 'zero_counter_repeat_changed_RAM')
                        zero_counter_repeats += 1
                else:
                    assert memory[parent + 24] == 1
                counts['spawn_called' if called else 'fallback' if cpu.registers[PC] == fallback else 'state06'] += 1
            groups.append(dict(parent_state=state, parent_class=cls, initial_R_cases=256,
                outcomes=dict(counts), created_kind_amount_pairs=[dict(kind=k, amount=a, occurrences=n)
                    for (k, a), n in sorted(pairs.items())], kind18_inputs=kind18))
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_Action_instructions_checked=len(code), CPU_cases=1024, groups=groups,
        all_256_initial_R_values_per_group=True, actual_child_creator_search_and_record_writes=True,
        zero_counter_class8_repeat_executions=zero_counter_repeats,
        zero_counter_class8_repeats_full_RAM_unchanged=True,
        total_parent_suffix_executions=1024 + zero_counter_repeats,
        conditional_suffix_entries=[0xF188, 0xF2CF], stop_before_continuation=0xF0F8,
        stop_before_fallbacks=[0xF1CD, 0xF314], parent_ReuseByte_prepared=1,
        ordinary_class_changes_to_State0F_after_attempt=True, class8_retains_parent_state_after_attempt=True,
        one_attempt_decrements_low_counter=True,
        full_parent_prefix_and_continuations_executed=False,
        all_parent_class_codes_or_real_frame_R_schedule_exhausted=False,
        natural_repeated_parent_request_source_proved=False,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'CargoParentSpawnGatesVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, CPU_cases=1024,
        kind18_amounts=[dict(state=g['parent_state'], cls=g['parent_class'],
            amounts=sorted({r['amount'] for r in g['kind18_inputs']})) for g in groups])))


if __name__ == '__main__':
    check()
