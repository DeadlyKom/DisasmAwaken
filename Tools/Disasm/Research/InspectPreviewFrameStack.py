"""Условная композиция обычного стека внешнего кадра и восстановленной очереди.

Документация: ../../../Docs/PreviewFrame.md#стек-внешнего-кадра
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT
from InspectPreviewFaceTraversalStack import BRANCH, compose


def saved_stack_prefix(code, entry):
    pending = [(entry, False)]
    seen, captures, switches = set(), set(), set()
    while pending:
        pc, saved = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        row = code[pc]
        op = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        if op == 'LD (#EEEF),SP':
            assert not saved
            captures.add(pc)
            pending.append((following, True))
        elif op.startswith('LD SP,'):
            assert saved
            switches.add(pc)
        elif branch := BRANCH.fullmatch(op):
            mnemonic, condition, target = branch.groups()
            assert mnemonic in ('JR', 'JP')
            pending.append((int(target, 16), saved))
            if condition:
                pending.append((following, saved))
        else:
            assert 'SP' not in op
            assert not op.startswith(('PUSH', 'POP', 'CALL', 'RET', 'RST', 'JP', 'JR', 'DJNZ'))
            pending.append((following, saved))
    assert len(captures) == 1 and switches
    return dict(capture_sites=sorted(captures), first_work_SP_sites=sorted(switches),
                visited=sorted(pc for pc, _ in seen), all_paths_capture_unmodified_entry_SP=True)


def observed_station_stacks(proof, interval, flow, allocations, disk):
    """Подстановка наблюдённых SP, без повторного исполнения станционного ввода."""
    path = ROOT/'Tools/Disasm/Reports/StationPreviewMouseStackVerification.json'
    raw = path.read_bytes()
    observed = json.loads(raw)
    assert observed['passed'] and observed['disk_sha256'] == sha256(disk).hexdigest()
    for key, name in (('script_sha256', 'CheckStationPreviewStackOrigin.py'),
                      ('loader_harness_sha256', 'CheckBootBankFileReads.py')):
        assert observed[key] == sha256((Path(__file__).parent/name).read_bytes()).hexdigest()
    assert observed['stack_not_assigned_by_observer']
    assert observed['periodic_callback_not_assigned_by_observer']
    assert observed['input_mouse_ports_only_changed'] and not observed['trdos_calls_substituted']
    # Проверка обоих физических CALL исключает неверное приписывание
    # отложенного DrawShipPreview прямому вызову AnimateShipPreview.
    callers = {row['address']: row for group in flow if group['name'] == 'Station'
               for row in group['instructions'] if row['address'] in (0x68C3, 0x6907)}
    assert len(callers) == 2
    for pc, row in callers.items():
        opcode = bytes.fromhex(row['hex'])
        start = allocations[row['slot']]['offset']+row['offset']
        assert row['operation'] == 'CALL #E07F' and opcode == bytes.fromhex('CD 7F E0')
        assert disk[start:start+3] == opcode
    entries = observed['input_preview_entries']
    builds = observed['input_queue_build_restore_observations']
    assert observed['queue_build_restore_proved_for_observed_frames']
    assert not observed['queue_restore_observer_changes_CPU_or_scene']
    assert len(builds) == len(entries) == 4
    assert [(row['stage'], row['SP'], row['return_address']) for row in entries] == [
        (4, 0x5FF7, 0x68C6), (4, 0x5FF9, 0x68C6),
        (5, 0x5FFB, 0x690A), (6, 0x5FFB, 0x690A)]
    offsets = proof['normal_write_offsets']
    assert offsets == list(range(-28, 0))
    profiles, combined = [], set()
    for row, build in zip(entries, builds):
        stack = row['SP']
        assert build['stage'] == row['stage'] and build['entry_return'] == 0xE0B0
        assert build['entry_SP'] == build['capture_SP'] == build['saved_operand'] == build['restored_SP'] == stack-2
        assert build['records'] == [dict(address=0xCDC0, first_word=0, SP_after_POP=0xCDC2),
                                     dict(address=0xCE00, first_word=0x8080, SP_after_POP=0xCE02)]
        assert build['restore_entry'] == dict(work_SP=0xCE02, saved_SP=stack-2)
        assert build['queue'] == dict(head=0, next_free=14, first_next=1)
        assert interval[0] <= stack <= interval[1]
        assert row['return_address']-3 in callers
        addresses = [stack+offset for offset in offsets]
        assert min(addresses) >= 0x4000 and max(addresses) < 0xC000
        combined.update(addresses)
        profiles.append(dict(stage=row['stage'], entry_SP=stack,
            return_address=row['return_address'], write_addresses=addresses,
            expected_return_SP=stack+2, entry_SP_precondition_met=True,
            build_entry_and_restored_SP=stack-2, build_reached_restore=True,
            restored_queue_has_one_node_ending_in_marker=True))
    assert sorted(combined) == list(range(0x5FDB, 0x5FFB))
    return dict(passed=True, observation_report=path.relative_to(ROOT).as_posix(),
        observation_report_sha256=sha256(raw).hexdigest(), profiles=profiles,
        combined_normal_write_addresses=sorted(combined),
        selected_entry_SP_precondition_discharged=True,
        selected_build_restore_boundary_observed=True,
        selected_restored_single_node_queue_acyclic=True,
        ordinary_writes_outside_banked_model_headers=True,
        ordinary_write_domain_remains_conditional_on_callee_contracts=True,
        working_stack_domains_included=False, IRQ_stack_writes_included=False,
        CPU_observation_reexecuted=False, all_station_paths_proved=False,
        callee_preconditions_proved=False, unused_mask_modes_proved=False)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocations = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    keys = {('D3D', 'RenderPreviewFrame'), ('D3D', 'BuildPreviewQueue'),
            ('D3D', 'RestorePreviewStack'), ('Station', 'TogglePreviewFaceFill')}
    selected = [row for row in functions if (row['region'], row['name']) in keys]
    assert len(selected) == len(keys)
    flow = json.loads(flow_bytes)
    code, bodies = {}, {}
    for function in selected:
        bodies[function['name']] = set()
        for group in flow:
            if group['name'] != function['region']:
                continue
            for row in group['instructions']:
                if row['slot'] == function['slot'] and function['offset'] <= row['offset'] < function['end_offset']:
                    raw = bytes.fromhex(row['hex'])
                    start = allocations[row['slot']]['offset'] + row['offset']
                    assert disk[start:start + len(raw)] == raw
                    assert row['address'] not in code
                    code[row['address']] = row
                    bodies[function['name']].add(row['address'])
    inputs = {}
    def read(name):
        raw = (reports / (name + '.json')).read_bytes()
        value = json.loads(raw)
        assert value['passed']
        if 'control_flow_sha256' in value:
            assert value['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
        inputs[name + '.json'] = sha256(raw).hexdigest()
        return value
    queue = read('PreviewQueueRenderStackInspection')
    build = read('PreviewQueueBuildSavedStackDomainsInspection')
    insert = read('PreviewQueueAllChainWriteDomainsInspection')
    restore = read('PreviewStackRestoreVerification')
    assert build['saved_SP_captured_before_work_SP'] and build['temporary_frame_released_before_bounds']
    assert build['own_stack_write_domain_relative_to_entry_SP'] == [-4, -1]
    assert set(insert['external_continuations']) == {0xECAE, 0xEEEE}
    assert restore['contract_boundary_is_next_queue_entry'] and restore['no_memory_writes']
    prefix = saved_stack_prefix(code, 0xEC28)
    assert code[0xEEEE]['operation'] == 'LD SP,#0000'
    assert 0xEEEE + len(bytes.fromhex(code[0xEEEE]['hex'])) == 0xEEF1
    assert any(code[pc]['operation'] == 'JP M,#EEEE' for pc in bodies['BuildPreviewQueue'])
    # Переключатель заголовков проходит настоящие команды, собственного стекового кадра нет.
    toggle = compose(code, 0x6364, bodies['TogglePreviewFaceFill'], {})
    assert not toggle['normal_write_offsets'] and not toggle['own_stack_sites']
    assert toggle['full_exit_SP_delta'] == 2
    assert queue['result']['normal_write_offsets'] == list(range(-26, 0))
    # Этот договор условен: построитель должен дойти до EEEE с сохранённым словом S.
    # Восстановление возвращает тот же S перед EEF1, поэтому глубины фаз берутся по максимуму.
    build_and_render = sorted(set(range(-4, 0)) | set(queue['result']['normal_write_offsets']))
    proof = compose(code, 0xE07F, bodies['RenderPreviewFrame'],
                    {0xEC28: build_and_render, 0x6364: toggle['normal_write_offsets']})
    assert proof['normal_write_offsets'] == list(range(-28, 0))
    assert proof['own_stack_sites'] == [0xE0AD, 0xE0B1]
    assert code[0xE0B0]['operation'] == 'EI'
    assert code[0xE0B1]['operation'] == 'CALL #6364'
    first, last = 0x401C, 0xBFFE
    low, high = queue['sufficient_fixed_RAM_entry_SP_interval']
    for stack in range(first, last + 1):
        assert low <= stack - 2 <= high
        assert 0x4000 <= stack - 28 and stack + 1 < 0xC000
    # Проверка отказа при потере сохранения SP и неожиданном изменении SP помощником.
    for pc, operation, check in ((prefix['capture_sites'][0], 'NOP', 'capture'),
                                 (0x6364, 'LD SP,#C000', 'toggle')):
        changed = dict(code)
        changed[pc] = dict(code[pc], operation=operation)
        try:
            if check == 'capture':
                saved_stack_prefix(changed, 0xEC28)
            else:
                compose(changed, 0x6364, bodies['TogglePreviewFaceFill'], {})
        except AssertionError:
            pass
        else:
            raise AssertionError(('negative_control_not_rejected', pc))
    covered = set(proof['own_stack_sites'])
    pending = set(queue['pending_stack_sites'])
    assert covered.issubset(pending)
    station_stacks = observed_station_stacks(proof, (first, last), flow, allocations, disk)
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        composition_helper_sha256=sha256((Path(__file__).parent / 'InspectPreviewFaceTraversalStack.py').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        original_local_instructions_checked=len(code), saved_stack_prefix=prefix,
        restore_address=0xEEEE, restored_queue_entry=0xEEF1,
        toggle_result=toggle, result=proof, reused_report_sha256=inputs,
        sufficient_fixed_RAM_entry_SP_interval=[first, last],
        negative_controls_rejected=2, newly_covered_stack_sites=sorted(covered),
        newly_covered_stack_site_count=2,
        covered_conditionally_in_combined_registry=queue['covered_conditionally_in_combined_registry'] + 2,
        pending_stack_sites=sorted(pending - covered), pending_local_domains=len(pending - covered),
        working_stack_domains_separate_from_ordinary=True,
        observed_station_entry_stack_composition=station_stacks,
        assumptions=['Все предусловия построения, вставки и рисования очереди соблюдены',
            'Построение достигает EEEE, сохранённое слово EEEF..EEF0 и внешний адрес возврата не повреждены',
            'Обычные и рабочие стековые записи, пиксельные и прочие записи не повреждают код и необходимые данные',
            'IRQ/NMI не вмешиваются во весь проход, включая CALL после EI'],
        build_reaches_restore_proved=False, cyclic_queue_termination_proved=False,
        callee_preconditions_proved_by_caller=False, actual_frame_entry_SP_proved=False,
        mode='conditional_static_contract_composition_not_whole_frame_execution',
        CPU_execution=False, assembly_executed=False, native_execution=False)
    assert result['covered_conditionally_in_combined_registry'] == 328 and result['pending_local_domains'] == 12
    (reports / 'PreviewFrameStackInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, ordinary_depth=28, newly_covered_stack_sites=2,
                         covered_conditionally=328, pending_local_domains=12)))


if __name__ == '__main__':
    inspect()
