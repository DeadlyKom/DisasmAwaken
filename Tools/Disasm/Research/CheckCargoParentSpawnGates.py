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


def check_dispatch(baseline, code, disk, slot_start):
    """Проверка двух выборок R от входа UpdateObjects с контролем другого состояния #10."""
    # привязка к физической таблице через LD DE,nn перед JP (HL)
    table = int.from_bytes(baseline[0xF850:0xF852], 'little')
    assert table == 0xEF50 and code[0xF85D]['operation'] == 'JP (HL)'
    handlers = {2: 0xF138, 5: 0xF289, 0x10: 0xF3C8}
    pointers = []
    for state, target in handlers.items():
        address = table + 2 * state
        pos = slot_start + address - 0x6000
        assert disk[pos:pos+2] == bytes(baseline[address:address+2]) == target.to_bytes(2, 'little')
        pointers.append(dict(state=state, address=address, disk_offset=pos, target=target))

    # один и тот же полный класс проверяется после возврата E863 и перед BIT 2
    # между F179 и F1B5 нет вызова или записи ClassCode при исходном коде без прерываний
    assert [code[pc]['operation'] for pc in (0xF179, 0xF17C, 0xF17E, 0xF1A6, 0xF1B1, 0xF1B3)] == [
        'LD A,(IX+#12)', 'CP #08', 'JP Z,#F6BD', 'LD A,(IX+#12)', 'CP #08', 'JR NZ,#F1BB']
    assert code[0xF1B5]['operation'] == code[0xF2FC]['operation'] == 'BIT 2,(IX+#18)'
    assert code[0xF2E9]['operation'] == 'CP #28' and code[0xF1A2]['operation'] == 'CP #32'

    # вторая серия начинается с потока 11 после 48 вызовов исходной процедуры
    warm = baseline.copy()
    warm[0xBFFE:0xC000] = [255, 63]
    cpu = Simulator(warm)
    draws = []
    for _ in range(48):
        cpu.registers[:] = get_registers(dict(PC=0xEBBF, SP=0xBFFE), None, False)
        cpu.run(0xEBBF, 0x3FFF)
        draws.append(cpu.registers[7])
    assert draws[0] == 60 and min(draws) >= 10
    # проверка заполненного пула, маркер A740 остаётся по исходному адресу
    parent = 0xA100
    profiles = [(s, c, b, 0) for s in (2, 5) for c in (1, 8) for b in (1, 5)]
    profiles.extend([(2, 8, 1, 48), (0x10, 8, 1, 0)])
    groups = []
    for state, cls, reuse, advance in profiles:
        setup = (warm if advance else baseline).copy()
        for a in range(parent, 0xA740, 64):
            setup[a + 1] = 0
        assert bytes(setup[0xA740:0xA742]) == bytes.fromhex('80 80')
        setup[parent:parent+64] = [0]*64
        setup[parent+10], setup[parent+11], setup[parent+18] = state, 1, cls
        setup[parent+24], setup[parent+34] = reuse, 1
        outcomes = Counter()
        tests = Counter()
        values = set()
        for seed in range(256):
            m = setup.copy()
            cpu = Simulator(m)
            cpu.registers[:] = get_registers(dict(PC=0xF729, SP=0xBFFE, R=seed), None, False)
            r = cpu.registers
            trace = []
            gate = None
            # до общего продолжения обрабатываем ровно одну запись без подмены перехода или указателя
            for _ in range(2000):
                pc = r[PC]
                trace.append(pc)
                if pc in (0xF0F8, 0xF1CD, 0xF314, 0xF6BD, 0xF3C8):
                    break
                if pc in (0xF18A, 0xF2D1):
                    assert gate is None
                    gate = r[0]
                    values.add(gate)
                if pc == 0xE879:
                    assert r[0] == (9 if advance else 60)
                if pc == 0xE888:
                    assert r[1] & 0x40 and m[parent + 24] == 5
                cpu.run()
            else:
                raise AssertionError(('dispatcher_step_limit', state, cls, reuse, seed))
            assert trace[trace.index(0xF85D)+1] == handlers[state] and trace.count(0xF85D) == 1
            assert r[SP] == 0xBFFA and bytes(m[0xBFFA:0xBFFE]) == bytes.fromhex('5E F8 00 A1')
            assert 0xF1B5 not in trace and m[parent+18] == cls
            # у состояния 02 с полным классом 8 запрос дочерней записи предшествует JP Z
            if state == 2 and cls == 8:
                assert trace[-4:] == [0xF179, 0xF17C, 0xF17E, 0xF6BD]
                assert 0xE86B in trace and (0xEBBF in trace) == (reuse == 1)
                assert (0xE87A in trace) == (0xE888 in trace) == bool(advance)
                assert gate is None and m[parent+24] == (5 if advance else reuse)
                outcomes['state12'] += 1
            elif state == 0x10:
                assert pc == 0xF3C8 and gate is None and m[parent+24] == reuse
                outcomes['timed_overlay_entry'] += 1
            else:
                # при классе 8 в состоянии 05 допускаются все R от #28 до #FF
                assert gate is not None
                tested = state == 5 and cls == 8 and gate >= 0x28
                assert (0xF2FC in trace) == tested
                if state == 2:
                    called = gate < 0x32
                elif cls == 8:
                    called = tested and not (reuse & 4)
                else:
                    called = 0x28 <= gate < 0x64
                assert (0x6417 in trace) == called
                assert m[parent+24] == reuse - int(called)
                effect = cls == 1 and gate >= 0x64
                assert m[parent+10] == (6 if effect else 15 if called and cls == 1 else state)
                assert pc == (0xF0F8 if effect or called else 0xF1CD if state == 2 else 0xF314)
                outcomes['cargo_call' if called else 'state06' if effect else 'fallback'] += 1
            for test in (0xE86B, 0xE87A, 0xF1B5, 0xF2FC):
                tests[f'{test:04X}'] += trace.count(test)
        assert values == (set(range(256)) if state == 5 or cls == 1 else set())
        assert sum(outcomes.values()) == 256
        groups.append(dict(state=state, parent_class=cls, reuse=reuse, previous_stream11_calls=advance,
                           gate_values=len(values), outcomes=dict(outcomes), bit_sites=dict(tests)))
    return dict(entry=0xF729, table=table, pointers=pointers, cases=256*len(groups), groups=groups,
                prepared_records_and_full_pool=True, linked_index=1, full_frame=False)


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
    dispatched = check_dispatch(baseline, code, disk, entries[17]['offset'])
    groups = []
    zero_counter_repeats = 0
    parent = 0xA700
    # Исполнение обеих R-зависимых ветвей с обычным классом и исключением класса 8.
    for state, start, fallback in ((2, 0xF188, 0xF1CD), (5, 0xF2CF, 0xF314)):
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
        dispatcher=dispatched, total_with_dispatch=1024 + zero_counter_repeats + dispatched['cases'],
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
    print(json.dumps(dict(passed=True, CPU_cases=1024, dispatcher_cases=dispatched['cases'],
        kind18_amounts=[dict(state=g['parent_state'], cls=g['parent_class'],
            amounts=sorted({r['amount'] for r in g['kind18_inputs']})) for g in groups])))


if __name__ == '__main__':
    check()
