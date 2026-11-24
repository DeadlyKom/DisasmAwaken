"""Актуальное объединение локальных доказательств всех стековых писателей D3D.

Документация: ../../../Docs/PreviewFrame.md#актуальный-охват-локальных-стековых-областей
"""
from collections import Counter
import ast
from hashlib import sha256
import json
from pathlib import Path
from StationLegacyReturnPublication import FUNCTIONS as LEGACY_RETURNS, inspect_delta

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    inventory_path = reports/'PreviewStackWriterCoverageInspection.json'
    inventory_bytes = inventory_path.read_bytes()
    inventory = json.loads(inventory_bytes)
    flow_hash = sha256((reports/'ControlFlow.json').read_bytes()).hexdigest()
    functions_bytes = (reports/'Functions.json').read_bytes()
    functions_hash = sha256(functions_bytes).hexdigest()
    evidence_functions_hash = inventory['functions_sha256']
    accepted_flow_hashes={flow_hash}
    accepted_function_hashes={functions_hash,evidence_functions_hash}
    delta=None
    if inventory['control_flow_sha256']!=flow_hash:
        # Допускаются только два новых RET станции, прежние реестры восстанавливаются по полному хешу.
        delta=inspect_delta()
        assert delta['previous_control_flow_sha256']==inventory['control_flow_sha256']
        accepted_flow_hashes.add(delta['previous_control_flow_sha256'])
        accepted_function_hashes.add(delta['previous_functions_sha256'])
    registry_scope = dict(full_registry_hash_unchanged=functions_hash==evidence_functions_hash)
    if functions_hash != evidence_functions_hash:
        # Сопоставление с ранее извлечённой проверенной областью не зависит от будущего состояния индекса.
        scope_path=ROOT/'Tools/Disasm/Research/Evidence/PreviewStackFunctionScope.json'
        previous=json.loads(scope_path.read_bytes())
        assert previous['source_registry_sha256']==evidence_functions_hash
        relevant=[row for row in json.loads(functions_bytes) if row['region'] in ('D3D','Station')]
        if delta is not None:
            relevant=[row for row in relevant if row not in LEGACY_RETURNS]
        assert previous['functions']==relevant
        registry_scope.update(checked_regions=['D3D','Station'],
                              relevant_entries_identical_to_hashed_index_snapshot=True,
                              preserved_scope=scope_path.relative_to(ROOT).as_posix(),
                              preserved_scope_sha256=sha256(scope_path.read_bytes()).hexdigest(),
                              git_index_not_required=True)
    disk_hash = sha256((ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest()
    sites = {row['PC']:row for row in inventory['sites']}
    assert len(sites)==inventory['potential_stack_write_sites']==340
    # Проверка исходного инвентаря, его начальное покрытие не является текущим остатком.
    assert inventory['passed'] and inventory['original_disk_sha256']==disk_hash
    assert inventory['control_flow_sha256'] in accepted_flow_hashes
    assert inventory['source_script_sha256']==sha256(
        (Path(__file__).parent/'InspectPreviewStackWriterCoverage.py').read_bytes()).hexdigest()
    angle_path=reports/'PreviewAngleStackDomainsInspection.json'
    angle=json.loads(angle_path.read_bytes())
    assert inventory['local_angle_stack_report_sha256']==sha256(angle_path.read_bytes()).hexdigest()
    assert angle['source_script_sha256']==sha256(
        (Path(__file__).parent/'InspectPreviewAngleStackDomains.py').read_bytes()).hexdigest()
    for name,digest in angle['input_report_sha256'].items():
        assert sha256((reports/name).read_bytes()).hexdigest()==digest
    covered = {pc for pc,row in sites.items() if not row['pending_local_stack_domain']}
    assert len(covered)==33
    inputs = []
    known_reports={sha256(path.read_bytes()).hexdigest():path.name
                   for path in reports.glob('Preview*Stack*Inspection.json')}
    # Поиск только приращений охвата, повторные доказательства тех же помощников не удваивают счётчик.
    for path in sorted(reports.glob('Preview*Stack*Inspection.json')):
        data_bytes = path.read_bytes()
        data = json.loads(data_bytes)
        if 'newly_covered_stack_sites' not in data:
            continue
        script_name = 'Inspect'+path.stem.removesuffix('Inspection')+'.py'
        script = Path(__file__).parent/script_name
        assert data['passed'] and data['original_disk_sha256']==disk_hash
        assert data['control_flow_sha256'] in accepted_flow_hashes
        if 'functions_sha256' in data:
            assert data['functions_sha256'] in accepted_function_hashes
        assert data['source_script_sha256']==sha256(script.read_bytes()).hexdigest()
        imported_hashes={}
        for node in ast.walk(ast.parse(script.read_text(encoding='utf-8-sig'))):
            modules=([node.module] if isinstance(node,ast.ImportFrom) and node.module else
                     [item.name for item in node.names] if isinstance(node,ast.Import) else [])
            for module in modules:
                helper=script.parent/(module.split('.')[0]+'.py')
                if helper.is_file():
                    imported_hashes[sha256(helper.read_bytes()).hexdigest()]=helper.name
        helpers={}
        for key,value in data.items():
            if key.endswith(('_source_sha256','_helper_sha256')):
                assert value in imported_hashes,(path.name,key)
                helpers[key]=imported_hashes[value]
            if key in ('parent_coverage_report_sha256','parent_case_report_sha256','initial_inventory_sha256'):
                assert value in known_reports,(path.name,key)
        for name,digest in data.get('reused_report_sha256',{}).items():
            assert sha256((reports/name).read_bytes()).hexdigest()==digest,(path.name,name)
        added = set(data['newly_covered_stack_sites'])
        assert len(added)==len(data['newly_covered_stack_sites']) and added.issubset(sites)
        assert not added.intersection(covered), path.name
        covered.update(added)
        inputs.append(dict(report=path.relative_to(ROOT).as_posix(),sha256=sha256(data_bytes).hexdigest(),
                           script=script.relative_to(ROOT).as_posix(),added=sorted(added),
                           validated_declared_helpers=helpers,
                           functions_registry_hash_declared='functions_sha256' in data))
    assert len(inputs)==15 and covered==set(sites)
    # Проверка конечного доказательства независимо от суммы всех приращений.
    final = json.loads((reports/'PreviewPriceStackInspection.json').read_bytes())
    assert final['covered_conditionally_in_combined_registry']==340
    assert final['pending_local_domains']==0 and final['pending_stack_sites']==[]
    assert not final['global_stack_safety_proved'] and not final['whole_project_semantics_complete']
    counts = Counter(row['source'] for row in sites.values())
    return dict(passed=True,source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                original_disk_sha256=disk_hash,control_flow_sha256=flow_hash,functions_sha256=functions_hash,
                evidence_functions_sha256=evidence_functions_hash,registry_scope_validation=registry_scope,
                detached_Station_RET_delta_validation=delta,
                initial_inventory_sha256=sha256(inventory_bytes).hexdigest(),
                original_stack_write_sites=340,initial_conditionally_covered=33,
                proof_increments=inputs,current_conditionally_covered=340,current_pending_local_domains=0,
                functions_with_stack_writes=len(counts),
                source_counts=[dict(source=source,sites=count) for source,count in sorted(counts.items())],
                all_increment_producers_current_and_relevant_input_scopes_validated=True,
                stack_domains_are_conditional_on_individual_report_assumptions=True,
                all_actual_caller_SP_values_proved=False,global_stack_safety_proved=False,
                additional_fill_modes_globally_unused_proved=False,whole_project_semantics_complete=False,
                CPU_execution=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result=inspect()
    (ROOT/'Tools/Disasm/Reports/PreviewStackCoverageSummary.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,covered=340,pending=0,functions=result['functions_with_stack_writes'])))
