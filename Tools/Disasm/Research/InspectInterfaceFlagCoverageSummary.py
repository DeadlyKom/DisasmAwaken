"""Актуальный охват позиций записи станции и оставшаяся граница Flags.bit3.

Документация: ../../../Docs/Interface.md#актуальный-охват-позиций-записи
"""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from InspectInterfaceFlagAccessors import station_store_census
from StationLegacyReturnPublication import inspect_delta
from InspectStationStackExchanges import inspect as stack_exchanges
from InspectStationImplicitStackDomains import scope_digest as implicit_scope_digest


ROOT=Path(__file__).resolve().parents[3]


def inspect():
    reports=ROOT/'Tools/Disasm/Reports'
    path=reports/'InterfaceFlagAccessorsInspection.json'
    previous_bytes=path.read_bytes()
    previous=json.loads(previous_bytes)
    producer=ROOT/'Tools/Disasm/Research/InspectInterfaceFlagAccessors.py'
    assert previous['passed'] and previous['source_script_sha256']==sha256(producer.read_bytes()).hexdigest()
    delta=inspect_delta()
    assert previous['control_flow_sha256']==delta['previous_control_flow_sha256']
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    flow=json.loads(flow_bytes)
    functions=json.loads((reports/'Functions.json').read_bytes())
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==previous['original_disk_sha256']==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    physical_positions=0
    for region in flow:
        if region['name'] not in ('Station','StationBoot'):
            continue
        for row in region['instructions']:
            raw=bytes.fromhex(row['hex'])
            offset=entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)]==raw
            physical_positions+=1
    current=station_store_census(flow,functions)
    assert current['instruction_positions_decoded']==physical_positions
    old=deepcopy(current)
    old['instruction_positions_decoded']-=2
    assert old==previous['station_potential_store_census']
    counts=current['potential_store_site_counts']
    partition=previous['indirect_scalar_partition']
    assert partition['pairwise_disjoint_groups'] and partition['phase_and_PC_keys_checked']
    assert partition['covered_positions']==counts['indirect_data']==733
    assert partition['known_Flags_writer_positions']==5 and partition['remaining_positions']==[]
    assert previous['block_sites_with_excluded_flags_destination']==counts['block_data']==296
    assert previous['remaining_block_sites_without_this_exclusion']==[]
    assert previous['all_registered_block_sites_conditionally_accounted_for']
    fixed_path=reports/'StationFixedBlockIndexWritesInspection.json'
    fixed_bytes=fixed_path.read_bytes()
    assert sha256(fixed_bytes).hexdigest()==previous['fixed_block_report_sha256']
    fixed=json.loads(fixed_bytes)
    assert fixed['source_script_sha256']==sha256(
        (ROOT/'Tools/Disasm/Research/InspectStationFixedBlockIndexWrites.py').read_bytes()).hexdigest()
    fresh_path=reports/'StationFixedBlockIndexWritesCurrentInspection.json'
    fresh_bytes=fresh_path.read_bytes()
    fresh=json.loads(fresh_bytes)
    assert fresh['passed'] and fresh['source_script_sha256']==fixed['source_script_sha256']
    assert fresh['modified_code_sha256']==sha256((reports/'ModifiedCode.json').read_bytes()).hexdigest()
    assert fresh['control_flow_sha256']==sha256(flow_bytes).hexdigest()
    assert fresh['functions_sha256']==delta['functions_sha256']
    assert fresh['boot_binding_report_sha256']==sha256(
        (reports/'StationBootBoundItemIndicesVerification.json').read_bytes()).hexdigest()
    # Совпадение содержательных результатов, при новом запуске изменились только три хеша входных реестров.
    changed={key for key in fresh if fresh[key]!=fixed.get(key)}
    assert changed=={'modified_code_sha256','control_flow_sha256','functions_sha256'}
    pending=[dict(region=group['region'],source=group['path'],kind=group['kind'],
        positions=len(group['sites']),PCs=[row['PC'] for row in group['sites']])
        for group in current['groups'] if group['kind'] in ('implicit_stack','stack_exchange')]
    assert sum(row['positions'] for row in pending)==1195+13
    local_exchanges=stack_exchanges()
    assert local_exchanges['own_EX_SP_positions_conditionally_covered']==counts['stack_exchange']
    implicit_path=reports/'StationImplicitStackDomainsInspection.json'
    implicit_bytes=implicit_path.read_bytes()
    implicit=json.loads(implicit_bytes)
    assert implicit['passed']
    assert implicit['producer_sha256']==sha256(
        (ROOT/'Tools/Disasm/Research/InspectStationImplicitStackDomains.py').read_bytes()).hexdigest()
    assert implicit['control_flow_sha256']==sha256(flow_bytes).hexdigest()
    assert implicit['functions_sha256']==delta['functions_sha256']
    current_inventory=dict(control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=delta['functions_sha256'],
        current_stack_positions_without_global_Flags_destination_exclusion=pending)
    assert implicit['input_coverage_inventory_sha256']==implicit_scope_digest(current_inventory)
    assert implicit['conditionally_described_positions']==counts['implicit_stack']==1195
    assert implicit['pending_positions']==0
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=delta['functions_sha256'],
        historical_domain_report=path.relative_to(ROOT).as_posix(),
        historical_domain_report_sha256=sha256(previous_bytes).hexdigest(),
        historical_producer_sha256=sha256(producer.read_bytes()).hexdigest(),
        fixed_block_report_sha256=sha256(fixed_bytes).hexdigest(),
        current_fixed_block_report=fresh_path.relative_to(ROOT).as_posix(),
        current_fixed_block_report_sha256=sha256(fresh_bytes).hexdigest(),
        fixed_block_domains_rechecked_with_current_ModifiedCode=True,
        changed_fixed_block_input_hash_fields=sorted(changed),
        exact_registry_delta=delta,
        current_Station_and_StationBoot_instruction_positions_physically_checked=physical_positions,
        current_potential_store_positions=counts,
        old_store_census_identical_after_two_nonwriting_RET_additions=True,
        indirect_scalar_positions_conditionally_accounted=733,
        own_Flags_bit0_writer_positions=5,
        block_positions_conditionally_accounted=296,
        current_pending_indirect_scalar_positions=0,current_pending_block_positions=0,
        domain_assumptions_from_each_original_group_retained=True,
        current_stack_positions_without_global_Flags_destination_exclusion=pending,
        implicit_stack_positions=1195,stack_exchange_positions=13,
        conditional_local_stack_exchange_domains=local_exchanges,
        stack_exchange_positions_without_this_local_model=0,
        implicit_stack_local_report=implicit_path.relative_to(ROOT).as_posix(),
        implicit_stack_local_report_sha256=sha256(implicit_bytes).hexdigest(),
        conditional_local_implicit_stack_positions=1195,
        implicit_stack_positions_without_this_local_model=0,
        IRQ_NMI_stack_writes_not_instruction_positions=True,
        all_original_auxiliary_model_inputs_revalidated=False,
        original_CPU_models_reexecuted=False,
        all_domain_preconditions_globally_discharged=False,
        global_Flags_bit3_invariance_proved=False,bit3_role_proved=False,
        CPU_execution=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result=inspect()
    (ROOT/'Tools/Disasm/Reports/InterfaceFlagCoverageSummary.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,scalar=733,block=296,
        pending_stack_positions=1195+13)))
