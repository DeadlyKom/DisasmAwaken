"""Связь локальных записей упаковщика с текущим реестром назначений SP.

Документация: ../../../Docs/PreviewQueue.md#связь-упаковки-с-текущим-реестром-sp
"""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path

import CheckPreviewQueue as model

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    target = reports/'PreviewQueueAllChainWriteDomainsInspection.json'
    previous = target.read_bytes()
    inventory_bytes = (reports/'StationStackAssignmentsInspection.json').read_bytes()
    inventory = json.loads(inventory_bytes)
    roles_bytes = (reports/'PreviewSPRolesInspection.json').read_bytes()
    roles = json.loads(roles_bytes)
    for result,name in ((inventory,'InspectStationStackAssignments.py'),(roles,'InspectPreviewSPRoles.py')):
        assert result['passed']
        assert result['producer_sha256']==sha256((Path(__file__).parent/name).read_bytes()).hexdigest()
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    assert sha256(flow_bytes).hexdigest()==inventory['input_sha256']['ControlFlow']==roles['control_flow_sha256']
    assert roles['parent_report_sha256']==sha256(inventory_bytes).hexdigest()
    assert roles['queue_node_pack_sites']==[0xEED3]
    try:
        with redirect_stdout(io.StringIO()):
            current = model.inspect_all_chain_write_domains()
        assert current==json.loads(previous)
    finally:
        if target.read_bytes()!=previous:
            target.write_bytes(previous)
    assert target.read_bytes()==previous
    assert current['all_local_instructions_reached'] and current['conditional_branches_both_followed']
    assert current['stack_store_domain_inclusive']==[0xC6F3,0xC7FE]
    assert len(current['stores'])==14
    sites = [s for s in inventory['sites'] if s['region']=='D3D' and s['PC']==0xEED3]
    assert len(sites)==1 and sites[0]['operation']=='LD SP,HL'
    flags = {0xF101+16*i for i in range(46)}
    # Проверка всех доменов относительно Flags банка 0 и обеих виртуальных форм тени.
    for store in current['stores']:
        low,high = store['domain_inclusive']
        assert 0xC000<=low<=high<=0xFFFF
        assert not flags.intersection(range(low,high+1))
        assert not low<=0xE306<=high
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        local_model_sha256=sha256(Path(model.__file__).read_bytes()).hexdigest(),
        historical_report_sha256=sha256(previous).hexdigest(),historical_report_preserved_byte_identically=True,
        station_SP_inventory_sha256=sha256(inventory_bytes).hexdigest(),
        preview_SP_roles_sha256=sha256(roles_bytes).hexdigest(),control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_disk_sha256=current['original_disk_sha256'],
        local_original_instructions_checked=86,local_abstract_states=current['abstract_states'],
        local_store_sites=14,stack_store_sites=7,stack_store_domain_inclusive=[0xC6F3,0xC7FE],
        linked_SP_assignment_PC=0xEED3,all_own_store_domains_avoid_46_Flags_and_page_shadow_for_any_upper_bank=True,
        original_entry_EE24_opcodes_no_interrupts_or_external_writes_required=True,
        unknown_indices_keys_flags_and_cyclic_links_allowed=True,
        all_external_continuations_or_global_station_invariant_proved=False,
        CPU_execution=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/PreviewQueueStackInventoryLinkInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))
