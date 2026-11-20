"""Подготовка состояния объекта и передача по EF50 до первой инструкции обработчика."""
from collections import Counter
import json

from CheckIntro import ROOT
from CheckActionParameterActivation import RecordedBanks, flat_action
from CheckMusic import Simulator, get_registers
from CheckScreenUpdate import PortTrace
from ReferenceControlsBcdExact import or_flags
from ReferenceControlsPointRespawn import refresh


def profiles():
    for cls in range(256):
        for state in range(256):
            yield 0xF843, cls, state, cls, (cls + state) & 255
            yield 0xF7C6, cls, state, cls, (cls + state) & 255
            yield 0xF7E6, cls, state, cls, (cls * 73 + state) & 255
    for cls in range(16):
        for linked in (0, 255):
            for r in range(256):
                yield 0xF7E6, cls, 2, linked, r
    for r in range(256):
        yield 0xF075, 18, r, 0, r


def reference(initial, memory, entry, cls, state, linked):
    r = list(initial)
    stack = r[12]
    ix = (r[8] << 8) | r[9]
    writes = []
    m1 = 0

    def state_change(value):
        nonlocal state
        state = value
        writes.append((ix + 10, value))

    if entry == 0xF075:
        state_change(10)
        m1 = 3
    elif entry == 0xF7C6:
        m1 = 4
        if cls == 18:
            state_change(10)
            m1 += 3
        else:
            m1 += 2
            if cls < 16:
                m1 += 4
                if state != 7:
                    m1 += 2
                    if state != 6:
                        state_change(5)
                        m1 += 3
    elif entry == 0xF7E6:
        writes.append((ix + 19, r[0]))
        m1 = 6
        if cls < 16:
            m1 += 4
            if state == 2:
                m1 += 4
                r[3] = (linked + 1) & 255
                select = not r[3]
                if r[3]:
                    m1 += 2
                    select = refresh(r[15], m1) < 10
                    m1 += 2 if select else 3
            else:
                m1 += 2
                select = state < 4
                if not select:
                    m1 += 2
                    select = state >= 10
            if select:
                m1 += 6
                if cls == 3:
                    threshold = 0x70
                else:
                    m1 += 3
                    if cls == 0:
                        threshold = 0x75
                    else:
                        m1 += 3
                        threshold = 0x50
                r[3] = threshold
                m1 += 4
                if state != 7:
                    m1 += 2
                    if state != 6:
                        m1 += 2
                        choose_two = refresh(r[15], m1) < threshold
                        m1 += 3 if choose_two else 4
                        state_change(2 if choose_two else 5)
                        m1 += 2
    writes.append((ix + 12, 0))
    offset = (state << 1) & 255
    pointer = 0xEF50 + offset
    target = memory[pointer] | (memory[pointer + 1] << 8)
    flags = (or_flags(offset) & 0xC4) | ((pointer >> 8) & 0x28) | (16 if (0xEF50 & 4095) + offset > 4095 else 0)
    r[0:2] = [target & 255, flags]
    r[4:8] = [0xF8, 0x5E, target >> 8, target & 255]
    r[12], r[15], r[24] = stack - 4, refresh(r[15], m1 + 19), target
    writes.extend(((stack - 2, ix & 255), (stack - 1, ix >> 8), (stack - 4, 0x5E), (stack - 3, 0xF8)))
    return r, writes, state


def main():
    flat = flat_action()
    baseline = [bytearray([0xA0 + index] * 0x4000) for index in range(8)]
    baseline[5], baseline[2], baseline[0] = bytearray(flat[0x4000:0x8000]), bytearray(flat[0x8000:0xC000]), bytearray(flat[0xC000:])
    memory = RecordedBanks(banks=[bytearray(bank) for bank in baseline], out7ffd=16)
    simulator = Simulator(memory)
    counts, chosen = Counter(), Counter()
    touched = set()
    for entry, cls, state, linked, refresh_value in profiles():
        serial = counts.total()
        memory.recording = False
        for bank, offset in touched:
            memory.banks[bank][offset] = baseline[bank][offset]
        ix = 0xA100 + 0x40 * (serial % 16)
        stack = (0x9008, 0xBFFE)[serial & 1]
        for displacement, value in ((10, state), (11, linked), (12, serial & 255), (18, cls), (19, 0x5A)):
            memory[ix + displacement] = value
        initial = get_registers({'AF': serial & 65535, 'HL': 0x1357, 'DE': 0x2468, 'BC': 0x369C,
            '^HL': 0x1234, '^DE': 0x5678, '^BC': 0x9ABC, '^AF': 0xDEF0, 'IX': ix, 'IY': 0x5C3A,
            'SP': stack, 'PC': entry}, None, False)
        initial[14], initial[15], initial[26], initial[27] = serial & 255, refresh_value, serial & 1, serial % 3
        wanted, writes, selected = reference(initial, memory, entry, cls, state, linked)
        expected = [(2, address & 0x3FFF, value) for address, value in writes]
        simulator.registers[:] = initial
        trace = PortTrace(simulator)
        simulator.set_tracer(trace)
        memory.writes = []
        memory.recording = True
        simulator.run(start=entry, stop=0xF85D)
        simulator.run()
        memory.recording = False
        compared = (*range(25), 26, 27)
        assert all(wanted[reg] == simulator.registers[reg] for reg in compared), (serial, hex(entry), cls, state, linked, refresh_value,
            [(reg, wanted[reg], simulator.registers[reg]) for reg in compared if wanted[reg] != simulator.registers[reg]])
        assert Counter(expected) == Counter(memory.writes), (serial, 'writes')
        assert all(memory[address] == value for address, value in writes)
        assert not trace.writes and memory.o7ffd == 16
        touched = {(bank, offset) for bank, offset, _ in expected}
        touched.update((2, (ix + displacement) & 0x3FFF) for displacement in (10, 11, 12, 18, 19))
        counts[f'{entry:04X}'] += 1
        chosen[f'{selected:02X}'] += 1
    report = dict(passed=True, total_cases=counts.total(), cases_by_entry=dict(counts), selected_state_counts=dict(chosen),
        exact_registers_including_R=True, exact_record_and_stack_writes=True, stopped_after_indirect_JP=True,
        all_byte_codes_preserve_original_offset_wrap=True, known_table_words=22, handler_execution_proved=False,
        assembly_executed=False, irq_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ActionObjectStateDispatchVerification.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: value for key, value in report.items() if key != 'selected_state_counts'}, indent=2))


def inspect_tail_targets():
    """Косвенные цели нулевого хвоста для всех байтов состояния, до исполнения цели.

    Документация: ../../../Docs/ActionArchivedFileEnd.md#условные-переходы-в-нулевой-хвост
    """
    from hashlib import sha256
    from pathlib import Path
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    action = next(row for row in manifest['entries'] if row['slot'] == 17)
    original = disk[action['offset']:action['offset'] + action['length']]
    flat = flat_action()
    # Проверка исходной таблицы вместе с соседними командами и всего нулевого хвоста.
    table = original[0xEF50 - 0x6000:0xF050 - 0x6000]
    assert bytes(flat[0xEF50:0xF050]) == table and len(table) == 256
    assert original[0x9866:0xA000] == bytes(1946)
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'Action'
            for row in group['instructions']}
    checked = set()

    def verify(pc):
        row = code[pc]
        raw = bytes.fromhex(row['hex'])
        assert row['slot'] == 17
        offset = action['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw == bytes(flat[pc:pc + len(raw)])
        checked.add(pc)

    assert code[0xF843]['operation'] == 'LD (IX+#0C),#00'
    assert code[0xF85D]['operation'] == 'JP (HL)'
    unresolved_bytes = (reports / 'UnclassifiedRangeReferences.json').read_bytes()
    unresolved = json.loads(unresolved_bytes)['entries']
    cases, tail_targets = [], []
    for state in range(256):
        offset = (state * 2) & 255
        target = table[offset] | table[offset + 1] << 8
        banks = [bytearray([0xA0 + page] * 0x4000) for page in range(8)]
        banks[5], banks[2], banks[0] = (bytearray(flat[0x4000:0x8000]),
                                      bytearray(flat[0x8000:0xC000]), bytearray(flat[0xC000:]))
        memory = RecordedBanks(banks=banks, out7ffd=0x10)
        ix, stack = 0xA100, 0xBFFE
        memory[ix + 10], memory[ix + 12] = state, 0xA5
        expected = [bytearray(bank) for bank in memory.banks]
        expected[2][ix + 12 - 0x8000] = 0
        expected[2][stack - 4 - 0x8000:stack - 0x8000] = bytes((0x5E, 0xF8, 0, 0xA1))
        cpu = Simulator(memory, {'PC': 0xF843, 'IX': ix, 'SP': stack, 'IY': 0x5C3A})
        ports = PortTrace(cpu)
        cpu.set_tracer(ports)
        memory.writes, memory.recording = [], True
        # Проверка исходного суффикса до JP (HL), сама выбранная цель не исполняется.
        for steps in range(32):
            pc = cpu.registers[24]
            verify(pc)
            cpu.run()
            if pc == 0xF85D:
                break
        else:
            raise AssertionError(('нет косвенного перехода', state))
        memory.recording = False
        assert cpu.registers[24] == target and cpu.registers[12] == stack - 4
        assert cpu.registers[6] * 256 + cpu.registers[7] == target
        assert memory.banks == expected and memory.o7ffd == 0x10 and not ports.writes
        assert Counter(memory.writes) == Counter([(2, ix + 12 - 0x8000, 0),
            (2, stack - 1 - 0x8000, 0xA1), (2, stack - 2 - 0x8000, 0),
            (2, stack - 3 - 0x8000, 0xF8), (2, stack - 4 - 0x8000, 0x5E)])
        row = dict(StateCode=state, wrapped_index=offset, pointer_address=0xEF50 + offset,
                   target=target, outside_22_records=offset >= 44, CPU_steps=steps + 1)
        cases.append(row)
        if 0xF866 <= target <= 0xFFFF:
            assert row['outside_22_records'] and flat[target] == 0
            owners = [dict(PC=pc, operation=ins['operation']) for pc, ins in code.items()
                      if set(range(pc, pc + len(bytes.fromhex(ins['hex'])))).intersection(
                          (row['pointer_address'], row['pointer_address'] + 1))]
            assert owners
            for owner in owners:
                verify(owner['PC'])
            ranges = [e['path'] for e in unresolved if e['slot'] == 17
                      and e['offset'] <= target - 0x6000 < e['offset'] + e['length']]
            tail_targets.append(dict(**row, raw_pointer_instruction_owners=owners,
                                     unresolved_resource_paths=ranges, original_target_byte=0))
    assert len(tail_targets) == 26 and len({row['wrapped_index'] for row in tail_targets}) == 13
    result = dict(passed=True, method='all_byte_state_targets_and_original_dispatch_suffix',
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        unresolved_ranges_sha256=sha256(unresolved_bytes).hexdigest(), cases=cases,
        CPU_cases=len(cases), tail_target_cases=len(tail_targets), tail_targets=tail_targets,
        original_instruction_positions_checked=len(checked), original_lookup_bytes_checked=256,
        original_zero_tail_bytes_checked=1946, exact_all_eight_banks_compared=True,
        exact_five_RAM_writes_compared=True, hardware_bus_write_order_proved=False, final_page=0x10,
        StateCode_prepared=True, continuous_game_origin_of_invalid_states_proved=False,
        target_instruction_executed=False, new_handlers_or_tail_purpose_proved=False,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'ActionObjectStateTailTargetsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=len(cases), tail_targets=len(tail_targets))))
    return result


def inspect_direct_state_tail_origins():
    """Прямые индексные назначения состояния и связь с условными целями хвоста.

    Документация: ../../../Docs/ActionObjectStateDispatch.md#прямые-источники-состояний-и-цели-хвоста
    """
    import re
    from hashlib import sha256
    from pathlib import Path
    tail = inspect_tail_targets()
    reports = ROOT / 'Tools/Disasm/Reports'
    tail_bytes = (reports / 'ActionObjectStateTailTargetsInspection.json').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    rows = [row for group in json.loads(flow_bytes) if group['name'] == 'Action'
            for row in group['instructions']]
    writers, immediate, register = [], [], []
    # Проверка физических байтов всего просматриваемого набора, не только найденных записей.
    for row in rows:
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        operation = row['operation']
        if re.search(r'\((?:IX|IY)\+#0A\)', operation):
            assert not re.match(r'(?:INC|DEC|RES|SET|RLC|RRC|RL|RR|SLA|SRA|SRL|SLL) ', operation)
        match = re.fullmatch(r'LD \((IX|IY)\+#0A\),(#[0-9A-F]{2}|[A-Z])', operation)
        if not match:
            continue
        item = dict(PC=row['address'], slot=row['slot'], offset=row['offset'],
                    operation=operation, index_register=match[1], source=match[2])
        writers.append(item)
        if match[2].startswith('#'):
            immediate.append(dict(**item, value=int(match[2][1:], 16)))
        else:
            register.append(item)
    assert len(writers) == 49 and len(immediate) == 43 and len(register) == 6
    assert all(1 <= row['value'] <= 0x15 for row in immediate)
    tail_states = {row['StateCode'] for row in tail['tail_targets']}
    assert not tail_states.intersection(row['value'] for row in immediate)
    roles = {0x65CD: 'guarded_SavedStateCode_0D', 0x6940: 'wide_vector_not_typed_record',
             0xEFAF: 'full_SavedStateCode_restore', 0xEFF9: 'full_SavedStateCode_restore',
             0xF3D4: 'full_TimedResumeCode_restore', 0xF840: 'selected_state_02_or_05'}
    assert {row['PC'] for row in register} == set(roles)
    for row in register:
        row['role_from_documented_algorithm'] = roles[row['PC']]
    # Проверка исходного StateCode во всех 25 записях и отдельном маркере конца.
    action = entries[17]
    initial = []
    for index in range(26):
        offset = 0x4100 + 64 * index + 10
        value = disk[action['offset'] + offset]
        assert value == 0 and value not in tail_states
        initial.append(dict(record_index=index, file_offset=offset, StateCode=value))
    result = dict(passed=True, method='original_indexed_state_store_inventory_and_tail_target_intersection',
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        tail_targets_report_sha256=sha256(tail_bytes).hexdigest(),
        original_Action_instructions_checked=len(rows), indexed_offset_0A_stores=writers,
        immediate_stores=immediate, register_stores=register, initial_record_states=initial,
        immediate_store_values=sorted({row['value'] for row in immediate}),
        immediate_store_values_lead_to_tail=False, initial_record_states_lead_to_tail=False,
        full_byte_restore_sites=[0xEFAF, 0xEFF9, 0xF3D4],
        register_source_roles_reproved_by_this_inventory=False,
        invalid_state_game_origin_or_unreachability_proved=False,
        absolute_indirect_block_stack_writes_and_aliasing_exhausted=False,
        assembly_executed=False, native_execution=False)
    (reports / 'ActionObjectStateTailOriginsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, instructions=len(rows), immediate=len(immediate),
                         register=len(register), immediate_tail_hits=0)))
    return result


def inspect_saved_state_tail_origins():
    """Писатели сохраняемых состояний и исходный декремент счётчика State0B.

    Документация: ../../../Docs/ActionObjectStateDispatch.md#сохранённые-коды-и-счётчик-state0b
    """
    import re
    from hashlib import sha256
    from pathlib import Path
    direct = inspect_direct_state_tail_origins()
    reports = ROOT / 'Tools/Disasm/Reports'
    dependency = (reports / 'ActionObjectStateTailOriginsInspection.json').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    action = next(row for row in manifest['entries'] if row['slot'] == 17)
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'Action'
            for row in group['instructions']}
    writers = []
    # Поиск прямых индексных писателей двух сохраняемых полей во всём исходном ACTION.
    for pc, row in code.items():
        match = re.fullmatch(r'LD \((IX|IY)\+#(16|19)\),(.+)', row['operation'])
        if match:
            raw = bytes.fromhex(row['hex'])
            offset = action['offset'] + row['offset']
            assert row['slot'] == 17 and disk[offset:offset + len(raw)] == raw
            writers.append(dict(PC=pc, field='SavedStateCode' if match[2] == '16' else 'TimedResumeCode',
                                operation=row['operation'], file_offset=row['offset']))
    expected = {0x62BB, 0x7925, 0x7AB5, 0x7E60, 0xE8F2, 0xE945,
                0xE970, 0xF466, 0xF490, 0xF50E, 0xF56E, 0xF782}
    assert {row['PC'] for row in writers} == expected
    assert [row['PC'] for row in writers if row['field'] == 'TimedResumeCode'] == [0x62BB]
    assert [code[pc]['operation'] for pc in (0x62B8, 0x62BB)] == [
        'LD A,(IX+#0A)', 'LD (IX+#19),A']
    flat = flat_action()
    expected_ops = ['LD A,(IX+#16)', 'DEC A', 'LD (IX+#16),A',
                    'JR NZ,#F499', 'LD (IX+#0A),#09']
    counter_code = [row for pc, row in sorted(code.items()) if 0xF48C <= pc < 0xF499]
    assert [row['operation'] for row in counter_code] == expected_ops
    for row in counter_code:
        raw = bytes.fromhex(row['hex'])
        offset = action['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw == bytes(flat[row['address']:row['address'] + len(raw)])
    tail = json.loads((reports / 'ActionObjectStateTailTargetsInspection.json').read_bytes())
    tail_states = {row['StateCode'] for row in tail['tail_targets']}
    profiles = []
    for value in range(256):
        banks = [bytearray([0xA0 + page] * 0x4000) for page in range(8)]
        banks[5], banks[2], banks[0] = (bytearray(flat[0x4000:0x8000]),
                                      bytearray(flat[0x8000:0xC000]), bytearray(flat[0xC000:]))
        memory = RecordedBanks(banks=banks, out7ffd=0x10)
        ix = 0xA100
        memory[ix + 10], memory[ix + 22] = 0x0B, value
        wanted = (value - 1) & 255
        wanted_state = 0x09 if wanted == 0 else 0x0B
        expected_banks = [bytearray(bank) for bank in memory.banks]
        expected_banks[2][ix + 10 - 0x8000] = wanted_state
        expected_banks[2][ix + 22 - 0x8000] = wanted
        expected_writes = [(2, ix + 22 - 0x8000, wanted)]
        if wanted == 0:
            expected_writes.append((2, ix + 10 - 0x8000, 9))
        cpu = Simulator(memory, {'PC': 0xF48C, 'IX': ix, 'SP': 0xBFFE, 'IY': 0x5C3A})
        ports = PortTrace(cpu)
        cpu.set_tracer(ports)
        memory.writes, memory.recording = [], True
        # Проверка полного собственного декремента до общего продолжения, без создания ребёнка.
        for steps in range(6):
            if cpu.registers[24] == 0xF499:
                break
            assert cpu.registers[24] in {row['address'] for row in counter_code}
            cpu.run()
        else:
            raise AssertionError(('нет выхода счётчика', value))
        memory.recording = False
        assert memory.banks == expected_banks and memory.writes == expected_writes
        assert cpu.registers[12] == 0xBFFE and memory.o7ffd == 0x10 and not ports.writes
        profiles.append(dict(initial_SavedStateCode=value, final_SavedStateCode=wanted,
                             final_StateCode=wanted_state, CPU_steps=steps,
                             saved_byte_is_tail_code=wanted in tail_states))
    assert sum(row['saved_byte_is_tail_code'] for row in profiles) == 26
    assert all(row['final_StateCode'] not in tail_states for row in profiles)
    chains = []
    for start in (2, 3):
        chain, value = [start], start
        while value:
            value = profiles[value]['final_SavedStateCode']
            chain.append(value)
        assert chain == list(range(start, -1, -1))
        chains.append(chain)
    result = dict(passed=True, method='saved_field_writer_inventory_and_original_State0B_decrement',
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        direct_origins_report_sha256=sha256(dependency).hexdigest(), saved_field_writers=writers,
        counter_CPU_cases=len(profiles), counter_profiles=profiles, initialized_counter_chains=chains,
        counter_results_matching_tail_codes=26, counter_immediate_StateCode_tail_hits=0,
        exact_all_eight_banks_and_write_sequence_compared=True,
        TimedResumeCode_copies_full_old_StateCode=True,
        complete_child_creation_or_later_restore_executed=False,
        interleaved_field_writes_and_global_reachability_exhausted=False,
        register_writer_roles_other_than_counter_and_timed_copy_reproved=False,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'ActionSavedStateTailOriginsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, writers=len(writers), counter_cases=len(profiles),
                         immediate_StateCode_tail_hits=0)))
    return result


if __name__ == '__main__':
    main()
