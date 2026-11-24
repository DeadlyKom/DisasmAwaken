"""Условные адреса собственных записей точек Controls и построителя параметров.

Документация: ../../../Docs/ActionObjectRecords.md#записи-точек-controls-и-таблиц-параметров
"""
from hashlib import sha256
import json
from pathlib import Path
from CheckIntro import ROOT
from InspectTemporaryModuleReferences import buffer_point_store_domains
from CheckControlsParameterStoreBounds import derive_domains
from InspectInterfaceFlagAccessors import memory_store_kind
from InspectActionIndexedStoreInventory import destination


def inspect():
    reports=ROOT/'Tools/Disasm/Reports'
    inputs={n:(reports/n).read_bytes() for n in ('ControlFlow.json','Functions.json','Symbols.json')}
    flow=json.loads(inputs['ControlFlow.json']);functions=json.loads(inputs['Functions.json'])
    symbols=json.loads(inputs['Symbols.json'])
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={r['slot']:r for r in manifest['entries']}
    control=next(g for g in flow if g['name']=='Controls')
    sites=[]
    for r in control['instructions']:
        raw=bytes.fromhex(r['hex']);offset=entries[r['slot']]['offset']+r['offset']
        assert disk[offset:offset+len(raw)]==raw
        if memory_store_kind(raw)!='indirect_data' or destination(raw) is not None:continue
        owners=[f for f in functions if f['region']=='Controls' and f['slot']==r['slot']
                and f['offset']<=r['offset']<f['end_offset']]
        assert len(owners)==1
        sites.append(dict(pc=r['address'],path=owners[0]['path'],kind='indirect_store'))
    assert len(sites)==201
    points=buffer_point_store_domains(flow,disk,entries,functions,sites,symbols)
    domains={}
    for name in ('initialization','drawing','update'):
        proof=points[name]
        pcs=(proof['high_byte_provenance']['own_indirect_store_pcs'] if name=='update' else proof['indirect_store_pcs'])
        for pc in pcs:
            assert pc not in domains
            domains[pc]=dict(range_end_exclusive=[proof['destination_start'],proof['destination_end_exclusive']],
                proof_family='buffer_points_'+name,original_entry_opcodes_and_mutable_operands_required=True,
                bank1_original_tables_disjoint_temporary_stack_and_no_IRQ_required=True,
                all_game_callers_satisfy_preconditions_proved=False)
    assert len(domains)==21
    rows=[r for r in control['instructions'] if 0xDE10<=r['address']<0xDE9A]
    parameters=derive_domains(rows)
    assert parameters['field_count']==15 and parameters['extra_rows']==8 and parameters['row_stride']==6
    assert entries[23]['parameter']==0xDADE
    masks=parameters['coefficient_shift_mask_addresses']
    for address in masks:
        source=entries[23]['offset']+(address-0xDADE)
        assert disk[source] in (1,2,4,8)
    own=[s for s in sites if s['path']=='Source/Controls/BuildParameterTables.asm']
    assert {r['pc'] for r in own}=={0xDE88,0xDE93}
    destinations=[parameters['first_row_address']]+parameters['other_row_addresses']
    for s in own:
        domains[s['pc']]=dict(addresses=destinations,proof_family='parameter_table_rows',
            Entry_and_BuildSeededIndices_return_original_code_coefficients_and_bank1_required=True,
            disjoint_temporary_stack_and_no_IRQ_required=True,all_game_callers_satisfy_preconditions_proved=False)
    assert len(domains)==23
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_source_sha256={n:sha256((Path(__file__).parent/n).read_bytes()).hexdigest() for n in
            ('InspectTemporaryModuleReferences.py','CheckControlsParameterStoreBounds.py')},
        input_report_sha256={n:sha256(b).hexdigest() for n,b in inputs.items()},
        checked_Control_instructions=len(control['instructions']),Controls_nonindexed_store_sites=201,
        buffer_point_store_sites=21,parameter_row_store_sites=2,store_domains=domains,
        point_proofs=points,parameter_counter_and_pointer_proof=parameters,
        parameter_IX_store_is_separate_indexed_category=True,
        scalar_store_domain_does_not_cover_child_stack_or_all_other_effects=True,
        CPU_executed=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    r=inspect()
    (ROOT/'Tools/Disasm/Reports/ControlsStateStoreDomainsInspection.json').write_text(
        json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:r[k] for k in ('buffer_point_store_sites','parameter_row_store_sites')}))
