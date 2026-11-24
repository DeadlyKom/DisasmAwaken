"""Происхождение HL для добавления рисователя через RestoreItemBounds."""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectStationComputedIconEntries import inspect as inspect_initial_handlers

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    seed = inspect_initial_handlers()
    assert seed['passed']
    allowed = {row['stored_word'] for row in seed['original_item_handlers']['fields']['DrawHandler']}
    assert len(allowed) == 46
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    # Поведение обеих ветвей берётся из прежней CPU-проверки тех же физических байтов.
    move_evidence_path = reports / 'MoveDrawItemVerification.json'
    move_evidence_bytes = move_evidence_path.read_bytes()
    move_evidence = json.loads(move_evidence_bytes)
    original = entries[4]
    physical_station = disk[original['offset']:original['offset'] + original['allocated_length']]
    assert move_evidence['passed'] and move_evidence['cases'] == 29580
    assert move_evidence['source_sha256'] == sha256(physical_station).hexdigest()
    assert move_evidence['entire_tail_buffer_compared']
    assert move_evidence['method'] == 'original_draw_list_insert_move_against_physical_128_byte_shift'
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    station = next(group for group in flow if group['name'] == 'Station')
    code = {row['address']: row for row in station['instructions']}
    checked = set()

    def verify(group, row):
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        checked.add((group, row['address']))

    def callers(target):
        pattern = re.compile(r'(?:CALL|JP|JR)(?: (?:NZ|Z|NC|C|PO|PE|P|M),| )#' + f'{target:04X}' + r'$')
        result = []
        for group in flow:
            for index, row in enumerate(group['instructions']):
                if pattern.fullmatch(row['operation']):
                    verify(group['name'], row)
                    result.append((group, index, row))
        return result

    # Полный перечень прямых вызовов не заменяется выборкой удобных известных процедур.
    move_calls = callers(0xBE38)
    expected = [0x68E1, 0x78CA, 0x7F22, 0x9E80, 0xCBB3, 0xCBFE, 0xCC36, 0xCC81]
    assert [(group['name'], row['address']) for group, _, row in move_calls] == [('Station', pc) for pc in expected]
    prepared = []
    restore_calls = callers(0xCBA9)
    assert len(restore_calls) == 35
    for group, index, call in restore_calls:
        previous = group['instructions'][index - 1]
        match = re.fullmatch(r'LD HL,#([0-9A-F]{4})', previous['operation'])
        assert match and group['name'] == 'Station'
        assert previous['address'] + len(bytes.fromhex(previous['hex'])) == call['address']
        verify(group['name'], previous)
        target = int(match[1], 16)
        assert target in allowed
        prepared.append(dict(caller_PC=call['address'], setup_PC=previous['address'],
                             setup=previous['operation'], candidate=target))

    # Два INC и два DEC возвращают HL к началу той же обёртки, её слово индекса попадает в DE.
    prefix = [code[address] for address in sorted(code) if 0xCBA9 <= address < 0xCBB6]
    assert [row['operation'] for row in prefix] == ['XOR A', 'LD (#9A82),A', 'INC HL',
        'LD E,(HL)', 'INC HL', 'LD D,(HL)', 'DEC HL', 'DEC HL', 'CALL #BE38']
    for row in prefix:
        verify('Station', row)
    # Независимый перебор указателей проверяет восстановление HL и чтение слова с оборачиванием.
    for initial in range(65536):
        pointer = initial
        pointer = (pointer + 1) & 65535
        low_address = pointer
        pointer = (pointer + 1) & 65535
        high_address = pointer
        pointer = (pointer - 1) & 65535
        pointer = (pointer - 1) & 65535
        assert pointer == initial
        assert low_address == (initial + 1) & 65535
        assert high_address == (initial + 2) & 65535

    # Диспетчер оставляет в HL тот же адрес EventHandler+3, которому передаёт управление.
    def original_operations(low, high):
        result = [code[address] for address in sorted(code) if low <= address < high]
        cursor = low
        for row in result:
            assert row['address'] == cursor
            verify('Station', row)
            cursor += len(bytes.fromhex(row['hex']))
        assert cursor == high
        return [row['operation'] for row in result]

    assert original_operations(0x9DFD, 0x9E0A) == ['LD A,(HL)', 'INC HL', 'LD H,(HL)',
        'LD L,A', 'INC HL', 'INC HL', 'INC HL', 'POP AF', 'DEC A', 'LD (#9839),A', 'JP (HL)']
    event_targets = {row['dispatch_target'] for row in seed['original_item_handlers']['fields']['EventHandler']}
    repaint_entries = []
    for target in (0xCBE0, 0xCBE2, 0xCBEB):
        for group, _, call in callers(target):
            assert group['name'] == 'Station'
            assert call['operation'] == f'CALL #{target:04X}'
            assert call['address'] in event_targets
            assert not 0xA020 <= call['address'] < 0xA05B
            repaint_entries.append(dict(action_entry=call['address'], gate=target, transfer='CALL',
                input_HL_from_dispatcher=call['address']))
    assert len(repaint_entries) == 21
    assert sum(row['gate'] == 0xCBE0 for row in repaint_entries) == 1
    assert sum(row['gate'] == 0xCBE2 for row in repaint_entries) == 2
    assert sum(row['gate'] == 0xCBEB for row in repaint_entries) == 18
    assert {row['action_entry'] for row in repaint_entries if row['gate'] == 0xCBE2} == {0x6C0D, 0xAA58}
    # Проверяются прямые ссылки на каждую позицию тела, а не только на публичные Entry.
    gate_branch = re.compile(r'(?:CALL|JP|JR)(?: (?:NZ|Z|NC|C|PO|PE|P|M),| )#([0-9A-F]{4})$')
    gate_body_references = []
    for group in flow:
        for row in group['instructions']:
            match = gate_branch.fullmatch(row['operation'])
            if match and 0xCBE0 <= int(match[1], 16) <= 0xCBF2:
                verify(group['name'], row)
                gate_body_references.append(dict(phase=group['name'], PC=row['address'],
                    operation=row['operation'], target=int(match[1], 16)))
    station_gate_references = [row for row in gate_body_references if row['phase'] == 'Station']
    assert len(station_gate_references) == 22
    assert {(row['PC'], row['target']) for row in station_gate_references} == {
        *((row['action_entry'], row['gate']) for row in repaint_entries), (0xCBE9, 0xCBF2)}
    other_gate_references = [row for row in gate_body_references if row['phase'] != 'Station']
    assert {(row['phase'], row['PC'], row['target']) for row in other_gate_references} == {
        ('Controls', 0xCBA4, 0xCBF0), ('Controls', 0xCBB2, 0xCBE4)}
    assert original_operations(0xCBE0, 0xCC01) == ['RES 7,A', "EX AF,AF'", 'LD A,#A7',
        'LD (#CC17),A', "EX AF,AF'", 'JR #CBF2', "EX AF,AF'", 'LD A,#37',
        'LD (#CC17),A', "EX AF,AF'", 'BIT 7,A', 'SCF', 'RET NZ', 'OR A',
        'PUSH IX', 'PUSH DE', 'PUSH AF', 'CALL #9E77', 'CALL #BE38']
    # Сохранённый HL восстанавливается и после реального пути закрытия, если дочерние кадры исправны.
    assert original_operations(0x9E77, 0x9E97) == ['LD A,#00', 'AND A', 'RET Z',
        'PUSH DE', 'PUSH HL', 'LD DE,#0000', 'CALL #BE38', 'CALL #9EA5', 'XOR A',
        'LD (#9E78),A', 'CALL #9A58', 'LD HL,#9A58', 'LD (#9E8B),HL',
        'POP HL', 'POP DE', 'SCF', 'RET']
    # Сохранение HL геометрией используется как договор, его CPU-проверка не расширяется до всех входов.
    geometry_bytes = (reports / 'TrackGeometryVerification.json').read_bytes()
    geometry = json.loads(geometry_bytes)
    assert geometry['passed'] and geometry['cases'] == 18432
    assert geometry['source_sha256'] == sha256(physical_station).hexdigest()
    assert original_operations(0xC87C, 0xC882) == ['PUSH IX', 'PUSH AF', 'PUSH HL', 'PUSH DE', 'PUSH BC']
    assert original_operations(0xCA04, 0xCA11) == ['XOR A', 'LD (#9A82),A', 'POP BC',
        'POP DE', 'POP HL', 'POP AF', 'POP IX', 'AND A', 'SCF', 'RET']
    assert original_operations(0xCA17, 0xCA1F) == ['POP BC', 'POP DE', 'POP HL',
        'POP AF', 'POP IX', 'AND A', 'RET']
    # При достижении статусного переноса оба возможных вызова сохраняют входной HL действия.
    assert original_operations(0x7F1A, 0x7F25) == ['CALL Z,#C87C', 'RET C', 'PUSH AF',
        'CALL #9E77', 'CALL #BE38']
    assert 0x7F1A in event_targets

    # Отделяются станционные вызывающие интерфейса от совпадающих адресов других фаз.
    activation_entries = []
    other_phase_calls = []
    for group, index, call in callers(0xCC21):
        if group['name'] != 'Station':
            other_phase_calls.append(dict(phase=group['name'], PC=call['address']))
            continue
        previous = group['instructions'][index - 1]
        verify('Station', previous)
        assert previous['address'] + len(bytes.fromhex(previous['hex'])) == call['address']
        match = re.fullmatch(r'LD HL,#([0-9A-F]{4})', previous['operation'])
        if match:
            candidate = int(match[1], 16)
            origin = 'immediate_LD_HL'
        else:
            assert call['address'] == 0x7E56 and previous['operation'] == 'JP #7E56'
            assert call['address'] in event_targets
            candidate = call['address']
            origin = 'original_EventHandler_plus_3_from_dispatcher'
        assert candidate in code and not 0xA020 <= candidate < 0xA05B
        activation_entries.append(dict(caller_PC=call['address'], candidate=candidate, origin=origin))
    assert len(activation_entries) == 23 and len(other_phase_calls) == 4
    assert original_operations(0xCC21, 0xCC39) == ['LD (#CCA4),HL', 'BIT 7,A',
        'JR NZ,#CC81', 'OR A', 'CALL Z,#C87C', 'RET C', 'AND A', 'JR NZ,#CC81',
        'XOR A', 'LD (#9A82),A', 'PUSH DE', 'PUSH DE', 'CALL #BE38']
    assert code[0xCC81]['operation'] == 'CALL #BE38'
    verify('Station', code[0xCC81])
    # Полный перечень прямых закрытий разделяется по происхождению входного HL.
    close_calls = callers(0x9E77)
    assert [(group['name'], row['address']) for group, _, row in close_calls] == [
        ('Station', 0x7F1F), ('Station', 0x9ADE), ('Station', 0xCBFB), ('Station', 0xCC8F)]
    assert original_operations(0xCC89, 0xCC92) == ['LD HL,#9A58', 'LD (#9E8B),HL', 'CALL #9E77']
    # После рисунка счётчика до главного закрытия HL больше не меняется.
    assert original_operations(0x9AC2, 0x9AE4) == ['CALL #A3FF', 'CALL #A6EE', 'CALL #A436',
        'CALL #9C43', 'LD C,A', 'LD D,#00', 'LD A,C', 'LD (#9AD0),A', 'OR D',
        'JP Z,#9A81', 'LD A,C', 'CP D', 'JP NC,#9AE4', 'CALL #9E77', 'JP #9A81']
    restore_text = original_operations(0xA436, 0xA464)
    assert len(restore_text) == 19 and restore_text[-1] == 'RET'
    assert all(re.fullmatch(r'LD A,#[0-9A-F]{2}|LD \(#[0-9A-F]{4}\),A|RET', operation)
               for operation in restore_text)
    assert original_operations(0x9C43, 0x9C59) == ['PUSH BC', 'LD A,(#66EC)', 'LD C,A',
        'LD A,(#6585)', 'OR C', 'ADD A,A', 'LD C,A', 'LD A,(#66ED)', 'LD B,A',
        'LD A,(#658A)', 'OR B', 'OR C', 'POP BC', 'RET']
    counter = original_operations(0xA6EE, 0xA770)
    assert [operation for operation in counter if 'HL' in operation] == ['LD HL,#0000']
    assert counter.count('CALL #BFF5') == 1 and counter.count('CALL #AE8D') == 10
    assert all(operation in ('CALL #BFF5', 'CALL #AE8D')
               for operation in counter if operation.startswith('CALL '))
    # После callback записывается новый HL, нулевой Pulse обходит весь вызов LANG.
    assert original_operations(0x9A92, 0x9AC2) == ['LD HL,#9A58', 'LD (#9A90),HL',
        'LD A,#00', 'OR A', 'JR Z,#9AB6', 'XOR A', 'LD (#9A99),A', 'LD (#9A82),A',
        'LD A,#16', 'CALL #6396', 'LD A,#10', 'LD (#983A),A', 'CALL #C000',
        'LD A,#10', 'CALL #6396', 'LD A,#00', 'DEC A', 'JP M,#9AC2',
        'LD (#9AB7),A', 'JP NZ,#7E5A']
    save_text = original_operations(0xA3FF, 0xA436)
    assert len(save_text) == 19 and save_text[-1] == 'RET'
    assert all(re.fullmatch(r'LD A,\(#[0-9A-F]{4}\)|LD \(#[0-9A-F]{4}\),A|RET', operation)
               for operation in save_text)
    # Условная форма выходов исходного события 16 дополняет конечный набор CPU-профилей.
    parking_bytes = (reports / 'ParkingScriptReturnHLVerification.json').read_bytes()
    parking = json.loads(parking_bytes)
    assert parking['passed'] and parking['cases'] == 254
    assert parking['original_disk_sha256'] == manifest['sha256']
    assert parking['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert parking['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/CheckParkingScriptReturnHL.py').read_bytes()).hexdigest()
    parking_flow = parking['periodic_source_flow']
    assert parking_flow['source_path'] == 'Source/Text/Data/MarketScript.asm'
    assert parking_flow['source_sha256'] == sha256((ROOT / parking_flow['source_path']).read_bytes()).hexdigest()
    assert parking_flow['full_DB_stream_equals_original_LANG']
    assert parking_flow['M_flag_is_checked_at_CR_not_before_following_W']
    assert parking_flow['normal_exit_cases_under_contracts'] == [
        dict(condition='c-L.u!=0', terminal='^', returning_HL=0xC0E7),
        dict(condition='c-L.u=0 and ShipType=FF', terminal='W', returning_HL=0xC103),
        dict(condition='c-L.u=0 and ShipType!=FF', terminal='W', handoff_PC=0x4200)]
    assert original_operations(0x6396, 0x63AA) == ['PUSH BC', 'LD C,A', 'LD A,(#6306)',
        'AND #F8', 'OR C', 'POP BC', 'PUSH BC', 'LD (#6306),A', 'LD BC,#7FFD',
        'OUT (C),A', 'POP BC', 'RET']
    main_candidates = set(range(46)) | {0x9A58, 0xC0E7, 0xC103}
    close_candidates = main_candidates | {0x7F1A} | {row['action_entry'] for row in repaint_entries}
    assert not close_candidates.intersection(range(0xA020, 0xA05B))
    proven = [0xCBB3, 0xCBFE, 0x7F22, 0xCC36, 0xCC81, 0x9E80]
    pending = [pc for pc in expected if pc not in proven]
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        seed_inspector_sha256=seed['producer_sha256'], checked_original_instructions=len(checked),
        direct_MoveItemToTail_callers=expected,
        RestoreItemBounds_prepared_direct_entries=prepared, prepared_entry_count=35,
        restored_HL_pointer_cases=65536, index_read_offsets=[1, 2],
        proven_call_PC=0xCBB3, proven_candidate_set=sorted(allowed),
        repaint_dispatched_candidates=dict(proven_call_PC=0xCBFE, entries=repaint_entries,
            all_registered_direct_gate_body_references=gate_body_references,
            interior_KeepSelector_calls_included=True,
            other_phase_numeric_targets_not_treated_as_Station_entries=True,
            candidate_equals_incoming_event_action_address=True,
            candidate_is_DrawHandler_claimed=False,
            CloseActiveItem_saved_HL_restoration_checked=True,
            original_EventHandler_words_and_dispatcher_path_required=True,
            child_calls_preserve_saved_stack_words_required=True,
            arbitrary_indirect_or_direct_non_dispatch_entries_covered=False),
        status_dispatched_candidate=dict(proven_call_PC=0x7F22, action_entry=0x7F1A,
            candidate=0x7F1A, original_dispatcher_entry_required=True,
            TrackItemGeometry_preserves_HL_contract_required=True,
            CloseActiveItem_saved_HL_restoration_required=True),
        activation_candidates=dict(proven_call_PCs=[0xCC36, 0xCC81],
            station_entries=activation_entries, separate_program_phase_calls=other_phase_calls,
            immediate_HL_entries=22, dispatcher_flight_entry=0x7E56,
            TrackItemGeometry_preserves_HL_contract_required=True,
            unknown_indirect_entries_exhausted=False),
        geometry_contract_evidence=dict(path='Tools/Disasm/Reports/TrackGeometryVerification.json',
            sha256=sha256(geometry_bytes).hexdigest(), cases=geometry['cases'],
            original_physical_station_sha256_checked=True, saved_HL_push_pop_code_checked=True,
            CPU_reexecuted=False, all_possible_native_inputs_proved=False),
        conditionally_proven_candidate_call_PCs=proven,
        CloseActiveItem_candidate_contexts=dict(internal_MoveItemToTail_call=0x9E80,
            direct_close_callers=[row['address'] for _, _, row in close_calls],
            status_call=dict(PC=0x7F1F, candidate=0x7F1A, original_dispatcher_path_required=True),
            repaint_call=dict(PC=0xCBFB, candidates=[row['action_entry'] for row in repaint_entries],
                              original_dispatcher_path_required=True),
            activate_call=dict(PC=0xCC8F, candidate=0x9A58),
            main_loop_call=dict(PC=0x9ADE, counter_call=0x9AC5,
                active_counter_candidate='word stored at A6EF', normal_initialized_counter_index=1,
                active_counter_children_preserve_HL_contracts_required=['FillItemBitmap', 'DrawGlyph'],
                RestoreTextWindow_and_MergeActionInputs_do_not_modify_HL=True,
                disabled_counter_preserves_pre_counter_HL=True,
                disabled_counter_candidate_bounded=False,
                disabled_counter_pulse_zero_candidate=0x9A58,
                disabled_counter_return_candidates_under_original_script_contracts=[0x9A58, 0xC0E7, 0xC103],
                active_counter_canonical_item_index_range_required=[0, 45],
                allowed_counter_opcodes_required=[0x21, 0xC9],
                conditional_candidate_set=sorted(main_candidates),
                earlier_periodic_and_hover_HL_erased_at=0x9A92,
                pulse_zero_skips_LANG_at=0x9A9B,
                reaching_PollActions_without_transition_handoff_required=True,
                SaveTextWindow_does_not_modify_HL=True,
                remaining_disabled_counter_frontier='Runtime preservation of original script and helper contracts',
                runtime_counter_index_and_opcode_invariant_proved=False),
            conditional_candidate_set=sorted(close_candidates),
            conditionally_bounded_under_declared_entry_contracts=True,
            parking_evidence=dict(path='Tools/Disasm/Reports/ParkingScriptReturnHLVerification.json',
                sha256=sha256(parking_bytes).hexdigest(), CPU_profiles=254, CPU_reexecuted=False,
                source_flow_assumptions=parking_flow['assumptions']),
            saved_HL_is_passed_to_internal_move_before_callback=True,
            all_four_caller_contexts_unconditionally_closed=False,
            arbitrary_indirect_entries_covered=False),
        unknown_index_values_do_not_change_candidate_pointer=True,
        found_branch_uses_existing_list_pointer=True,
        append_branch_uses_incoming_candidate=True,
        retained_CPU_evidence=dict(path='Tools/Disasm/Reports/MoveDrawItemVerification.json',
            sha256=sha256(move_evidence_bytes).hexdigest(), cases=move_evidence['cases'],
            original_physical_station_sha256_checked=True, CPU_reexecuted=False),
        candidate_excluded_from_CopyWindowIcon=True,
        remaining_direct_callers_without_candidate_proof=pending,
        assumptions=['Вход RestoreItemBounds получен из одного из 35 проверенных прямых вызовов',
                     'Исходные opcode, непосредственные операнды и стек не повреждены',
                     'MoveItemToTail и список удовлетворяют своим отдельным предусловиям',
                     'Нет вмешательства IRQ/NMI и посторонних писателей в рассматриваемом префиксе'],
        arbitrary_indirect_entry_to_RestoreItemBounds_covered=False,
        candidate_index_matches_original_item_proved=False,
        runtime_draw_list_membership_invariant_proved=False,
        CopyWindowIcon_globally_unused_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = inspect()
    (ROOT / 'Tools/Disasm/Reports/MoveItemAppendCandidatesInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('MoveItemToTail: происхождение кандидатов условно ограничено в 6 из 8 мест, осталось 2 отложенных вызова.')
