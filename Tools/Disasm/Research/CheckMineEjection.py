"""Сравнение полёта после покупки мины, с одиночным нажатием E и без ввода.

Документация: ../../../Docs/ActionObjectRecords.md
"""
import contextlib
from collections import Counter
from hashlib import sha256
import io
import json

from CheckIntro import ROOT
from CheckMinePurchaseFlight import inspect as purchase
from CheckRealDosFlightContinuation import inspect as continuation


def inspect():
    snapshots = []
    with contextlib.redirect_stdout(io.StringIO()):
        parent = purchase(flight_checkpoint_observer=snapshots.append)
    assert parent['passed'] and len(snapshots) == 1
    checkpoint = snapshots[0], parent
    results = {}
    # Сравнение двух независимых продолжений одного достигнутого состояния.
    for mine_input in (False, True):
        with contextlib.redirect_stdout(io.StringIO()):
            result = continuation(512, mine_input=mine_input, checkpoint=checkpoint, trace_candidate_links=True)
        results[result['input_profile']] = result
    idle, eject = results['idle'], results['eject_mine']
    assert idle['checkpoint_RAM_sha256'] == eject['checkpoint_RAM_sha256']
    assert idle['checkpoint_registers'] == eject['checkpoint_registers']
    assert all(row['value'] == 1 for row in idle['mine_stock_values'])
    assert eject['mine_stock_values'][0]['value'] == 1
    assert all(row['value'] == 0 for row in eject['mine_stock_values'][1:])
    assert idle['watched_entry_visits']['Action.EjectMine.Entry'] == 0
    assert eject['watched_entry_visits']['Action.EjectMine.Entry'] == 1
    assert eject['watched_entry_visits']['Action.CreateCargoAndUpdateList.SpawnPrepared'] == 1
    binding = eject['key_bindings']['eject_mine']
    assert binding['index'] == 0x16 and binding['row'] == 0xFB and binding['mask'] == 4
    # Проверка достигнутой связи, а не только входа в создатель объекта.
    assert idle['candidate_list']['final_hex'] == 'fffffffffffffffffffffe'
    assert eject['candidate_list']['final_hex'] == '36fffffffffffffffffffe'
    child = eject['final_records'][2]
    assert child['ClassCode'] == 0x13 and child['Unknown11'] == 1
    field11_reads = {name: sum(event['count'] for event in branch['events']
        if event['kind'] == 'read' and event['field_offset'] == 0x11)
        for name, branch in results.items()}
    assert field11_reads['idle'] == 0 and field11_reads['eject_mine'] > 0
    assert eject['watched_entry_visits']['Action.HandleLinkedTargetState.CheckLinked'] > 0
    traces = {name:branch['field11_branch_trace'] for name,branch in results.items()}
    comparisons = traces['eject_mine']['comparisons']
    assert not traces['idle']['comparisons']
    branches = Counter()
    for row in comparisons:
        branches[row['threshold'],row['next_PC']] += row['count']
    overlay_returns = traces['eject_mine']['linked_overlay_returns']
    missile_window = traces['eject_mine']['initial_missile_window_test']
    assert sum(branches.values()) == field11_reads['eject_mine'] == 118
    assert sum(row['count'] for row in overlay_returns) == sum(
        count for (_,pc),count in branches.items() if pc==0xF217)
    assert sum(row['count'] for row in missile_window) == sum(
        count for (_,pc),count in branches.items() if pc==0xF222)
    idle_panel, eject_panel = idle['player_panel_trace'], eject['player_panel_trace']
    assert idle_panel['before_hex'] == idle_panel['after_hex'] == eject_panel['before_hex'] == eject_panel['after_hex']
    extra_panel_reads = [row for row in eject_panel['accesses'] if row not in idle_panel['accesses']]
    assert extra_panel_reads == [dict(operation='read',address=0xA790,PC=0x6494,code_bank=5,value=0,count=1)]
    assert [row for row in eject_panel['accesses'] if row not in extra_panel_reads] == idle_panel['accesses']
    assert all(row['operation']=='read' and row['address'] in (0xA78C,0xA78F,0xA790,0xA794)
               for row in eject_panel['accesses'])
    # Проверка фактического чтения производного адреса, код списка не указывает созданную мину.
    indirection = eject['candidate_indirection']
    assert indirection['enabled'] and indirection['alias_base'] == 0xAE80
    conversions = indirection['conversions']
    assert sum(row['count'] for row in conversions if row['phase'] == 'before_call') == 50
    assert all(row['input_code'] == 0x36 for row in conversions if row['phase'] == 'before_call')
    assert sum(row['count'] for row in conversions if row['phase'] == 'after_call') == 50
    assert all(row['result_address'] == 0xAE80 for row in conversions if row['phase'] == 'after_call')
    availability = [row for row in indirection['alias_reads'] if row['pc'] == 0xE9DA and row['code_bank'] == 0]
    assert availability == [dict(pc=0xE9DA, code_bank=0, address=0xAE81, value=0x1D, count=50)]
    assert sum(row['count'] for row in indirection['selection_results']) == 50
    assert all(row['chosen_index'] == 0x36 for row in indirection['selection_results'])
    stores = [row for row in indirection['linked_index_stores'] if row['value'] == 0x36]
    assert stores == [dict(pc=0xE930, code_bank=0, record_index=1, value=0x36, count=50)]
    original_action = (ROOT / 'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    assert indirection['initial_alias_hex'] == original_action[0x4E80:0x4EC0].hex()
    assert indirection['final_alias_hex'] == indirection['initial_alias_hex']
    reports = ROOT / 'Tools/Disasm/Reports'
    result = dict(passed=True,
        script_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckMineEjection.py').read_bytes()).hexdigest(),
        continuation_script_sha256=eject['source_script_sha256'],
        purchase_report_sha256=sha256((reports / 'MinePurchaseFlightVerification.json').read_bytes()).hexdigest(),
        idle_report_sha256=sha256((reports / 'RealDosMineIdleContinuation512Verification.json').read_bytes()).hexdigest(),
        eject_report_sha256=sha256((reports / 'RealDosMineEjectContinuation512Verification.json').read_bytes()).hexdigest(),
        checkpoint_RAM_sha256=eject['checkpoint_RAM_sha256'],
        original_disk_sha256=eject['original_disk_sha256'], keyboard_binding=binding,
        field11_reads=field11_reads, mine_record_at_frame_512=child,
        field11_branch_counts=[dict(threshold=threshold,next_PC=pc,count=count)
                               for (threshold,pc),count in sorted(branches.items())],
        linked_overlay_returns=overlay_returns, initial_missile_window_test=missile_window,
        later_missile_window_checks=traces['eject_mine']['later_missile_window_checks'],
        player_panel_extra_reads_after_ejection=extra_panel_reads,
        player_panel_unchanged_in_both_profiles=True,
        candidate_code=0x36, candidate_address=0xAE80, mine_address=0xA180,
        availability_reads=availability, candidate_link_stores=stores,
        candidate_alias_matches_original_code_at_start_and_end=True,
        same_checkpoint_and_controller=True, only_keyboard_input_changed=True,
        game_fields_assigned_after_checkpoint=False,
        all_game_paths_or_unknown_field_roles_proved=False,
        assembly_executed=False, native_execution=False)
    (reports / 'MineEjectionVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('PASS: mine purchase checkpoint, identical idle/eject branches through frame 512')
    for name, branch in results.items():
        print(json.dumps(dict(profile=name, instructions=branch['continuation_instructions'],
            candidate_final=branch['candidate_list']['final_hex'], entries=branch['watched_entry_visits'],
            field11_reads=sum(e['count'] for e in branch['events'] if e['kind']=='read' and e['field_offset']==0x11)),
            ensure_ascii=False))
    return result


if __name__ == '__main__':
    inspect()
