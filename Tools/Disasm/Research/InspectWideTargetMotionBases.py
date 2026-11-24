"""Адреса двенадцати писателей широкого движения относительно WideTargetIndex.

Документация: ../../../Docs/ActionWideVectorState.md#база-широкого-движения
"""
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    action = next(group for group in json.loads(flow_bytes) if group['name'] == 'Action')
    code = {row['address']: row for row in action['instructions']}
    census_bytes = (reports / 'WideTargetIndexedStoresInspection.json').read_bytes()
    census = json.loads(census_bytes)
    assert census['passed'] and census['original_disk_sha256'] == manifest['sha256']
    assert census['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert census['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/InspectWideTargetIndexedStores.py').read_bytes()).hexdigest()
    count_bytes = (reports / 'WideVectorCountDomainVerification.json').read_bytes()
    count = json.loads(count_bytes)
    assert count['passed'] and count['original_disk_sha256'] == manifest['sha256']
    assert count['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert count['functions_sha256'] == sha256((reports / 'Functions.json').read_bytes()).hexdigest()
    assert count['source_script_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/CheckWideVectorCountDomain.py').read_bytes()).hexdigest()
    assert count['returned_A'] == list(range(7)) and count['count_operand'] == 0x688B

    # Проверка непрерывности участка и соответствия каждой инструкции физическим байтам ACTION.
    rows = []
    pc = 0x688A
    while pc < 0x6950:
        row = code[pc]
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        rows.append(row)
        pc += len(raw)
    assert pc == 0x6950
    assert [row['operation'] for row in rows[:4]] == ['LD A,#00', 'OR A', 'RET Z', 'PUSH AF']
    assert code[0x68C8]['operation'] == 'POP AF'
    assert code[0x68C9]['operation'] == 'LD IY,#9B27'
    prefix = [row['operation'] for row in rows if 0x688F <= row['address'] < 0x68C8]
    assert not any(op.startswith(('PUSH ', 'POP ', 'CALL ', 'RET', 'RST ', 'EX (SP)', "EX AF,AF'")) for op in prefix)
    body = [row for row in rows if row['address'] >= 0x68CD]
    operations = [row['operation'] for row in body]
    assert operations[0] == "EX AF,AF'"
    assert operations[-5:] == ['LD BC,#000C', 'ADD IY,BC', "EX AF,AF'", 'DEC A', 'JP NZ,#68CD']
    assert [op for op in operations if "AF'" in op] == ["EX AF,AF'", "EX AF,AF'"]
    assert [op for op in operations if op.startswith(('LD IY', 'ADD IY', 'INC IY', 'DEC IY', 'POP IY', 'EX (SP),IY'))] == ['ADD IY,BC']
    assert not any(op.startswith(('CALL ', 'RET', 'RST ')) for op in operations)
    assert [op for op in operations if op.startswith(('JP ', 'JR ', 'DJNZ '))] == [
        'JR Z,#68DF', 'JR Z,#6907', 'JR Z,#692F', 'JP NZ,#68CD']
    sites = [row for row in census['sites'] if row['source'] == 'Source/Action/UpdateBodyMotion.asm']
    assert len(sites) == 12 and all(row['index_register'] == 'IY' for row in sites)
    assert {row['signed_displacement'] for row in sites} == set(range(12))

    # Расчёт области назначения для каждого байтового количества, нуль отсекается до входа в цикл.
    targets = set(census['fixed_and_upper_alias_targets'])
    profiles = []
    for length in range(256):
        addresses = {0x9B27 + 12 * index + displacement
                     for index in range(length) for displacement in range(12)}
        hits = sorted(targets.intersection(addresses))
        profiles.append(dict(count=length, destination_interval=[min(addresses), max(addresses)] if addresses else None,
                             writes=12 * length, target_hits=hits))
    assert all(not row['target_hits'] for row in profiles[:128])
    assert profiles[128]['target_hits'] == [0xA126]
    assert profiles[6]['destination_interval'] == [0x9B27, 0x9B6E]
    assert profiles[0]['writes'] == 0
    # Проверка отдельного условного производителя расширенного количества без объединения двух трасс.
    spawn_bytes = (reports / 'SpawnGateOpcodeVerification.json').read_bytes()
    spawn = json.loads(spawn_bytes)
    assert spawn['passed'] and spawn['original_disk_sha256'] == manifest['sha256']
    assert spawn['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert spawn['source_script_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/CheckSpawnGateOpcode.py').read_bytes()).hexdigest()
    assert spawn['radar_handoff_BC_derived_from_CPU_produced_object_position']
    assert spawn['radar_handoff_no_register_reassignment_between_radar_and_schedule']
    assert spawn['radar_handoff_basis_coefficients_prepared_not_natively_proved']
    assert not spawn['radar_handoff_full_intervening_frames_or_natural_object_creation_proved']
    witnesses = spawn['radar_handoff_profiles']
    assert len(witnesses) == 16 and {row['radar_phase'] for row in witnesses} == set(range(16))
    for witness in witnesses:
        calls = witness['calls']
        assert len(calls) == 8
        assert [call['wide_count'] for call in calls] == [0] * 7 + [128]
        assert calls[-1]['target_writes'] == [[0x7B60, 5, 0x688B, 128]]
        assert calls[-1]['stop_PC'] == 0x79A8
    continuation_bytes = (reports / 'SpawnCounterWideIndexContinuationVerification.json').read_bytes()
    continuation = json.loads(continuation_bytes)
    assert continuation['passed'] and continuation['original_disk_sha256'] == manifest['sha256']
    assert continuation['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert continuation['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/CheckSpawnCounterWideIndexContinuation.py').read_bytes()).hexdigest()
    assert continuation['parent_script_sha256'] == spawn['source_script_sha256']
    assert continuation['parent_report_sha256'] == sha256(spawn_bytes).hexdigest()
    assert continuation['modified_code_sha256'] == sha256((reports / 'ModifiedCode.json').read_bytes()).hexdigest()
    trace = continuation['continuation']
    assert trace['writes'] == [dict(PC=0x6943, bank=2, address=0xA126, value=255)]
    assert trace['counter_preserved_at_128_at_every_step']
    assert trace['registers_memory_and_page_not_reassigned_after_counter_write']
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        indexed_census_sha256=sha256(census_bytes).hexdigest(), count_domain_report_sha256=sha256(count_bytes).hexdigest(),
        checked_original_instructions=len(rows), indexed_store_positions=sites,
        initial_IY=0x9B27, stride=12, zero_count_returns_before_writes=True,
        conditional_count_domain=list(range(7)), qualified_destination_interval=[0x9B27, 0x9B6E],
        indexed_store_positions_disjoint_under_count_contract=12,
        address_profiles=profiles, first_numerical_alias_count=128, first_numerical_alias_address=0xA126,
        retained_conditional_count_writer=dict(report_sha256=sha256(spawn_bytes).hexdigest(),
            PC=0x7B60, destination=0x688B, physical_bank=5, value=128,
            radar_profiles=len(witnesses), reaches_first_numerical_alias_threshold=True,
            continuous_execution_from_this_write_to_motion_store_proved_under_prepared_context=True,
            continuation_report_sha256=sha256(continuation_bytes).hexdigest(),
            normal_game_reachability_proved=False, CPU_model_reexecuted_here=False),
        assumptions=['Entry through MoveWideVectors, original loop instructions and branch targets',
                     '688B retains a result of the proven BuildSeededIndices/BuildParameterTables chain',
                     'Accessible stack does not overlap code/state, no IRQ or reentrant AF/AF-prime corruption'],
        later_FindFirstNearWideVector_or_other_memory_stores_covered=False,
        count_preserved_over_all_game_paths_proved=False,
        out_of_contract_profiles_are_reachability_or_CPU_execution_proof=False,
        global_WideTargetIndex_domain_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/WideTargetMotionBasesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('WideTargetIndex: 12 motion stores disjoint for the qualified count domain 0..6; numerical alias starts at 128')
