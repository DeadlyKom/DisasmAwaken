"""SP локальных корней, стековые записи и принятые IRQ в достигнутом станционном сценарии.

Документация: ../../../Docs/ContractMap.md#достигнутые-sp-и-прерывания-станционного-сценария
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import CheckShipRepurchaseMouseOrigin as parent
from skoolkit.simutils import PC,SP

ROOT = Path(__file__).resolve().parents[3]


def check():
    reports = ROOT/'Tools/Disasm/Reports'
    baseline_bytes = (reports/'ShipRepurchaseMouseOriginVerification.json').read_bytes()
    baseline = json.loads(baseline_bytes)
    assert baseline['producer_sha256']==sha256(Path(parent.__file__).read_bytes()).hexdigest()
    local_bytes = (reports/'StationImplicitStackDomainsInspection.json').read_bytes()
    local = json.loads(local_bytes)
    safe_bytes = (reports/'StationShadowStackDomainsInspection.json').read_bytes()
    safe = json.loads(safe_bytes)
    assert safe['parent_report_sha256']==sha256(local_bytes).hexdigest()
    assert safe['producer_sha256']==sha256((Path(__file__).parent/'InspectStationShadowStackDomains.py').read_bytes()).hexdigest()
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    assert sha256(flow_bytes).hexdigest()==safe['control_flow_sha256']==local['control_flow_sha256']
    code = {r['address']:r for g in json.loads(flow_bytes) if g['name']=='Station' for r in g['instructions']}
    roots = {p['root'] for s in local['complete_function_scopes'] if s['region']=='Station' for p in s['profiles']}
    stack_sites = {w['PC'] for s in local['complete_function_scopes'] if s['region']=='Station'
                   for p in s['profiles'] for w in p['own_write_sites']}
    watched_pcs = roots|stack_sites
    root_entries,modified_roots = Counter(),Counter()
    stack_writes,shadow_writes,irq_entries,irq_writes = Counter(),Counter(),Counter(),Counter()
    original_transition = parent.sale.opening.check_intro_transition
    active = running = irq_accepting = eligible_stack = False
    current_pc = 0

    def is_shadow(address,page):
        return address==0x6306 or address==0xE306 and page&7==5

    def transition(*args,**kwargs):
        original_probe = kwargs['cpu_probe']

        def probe(cpu):
            original_probe(cpu)
            memory = cpu.memory

            class Watched(type(memory)):
                def __setitem__(self,address,value):
                    if active and isinstance(address,int) and (running or irq_accepting):
                        page = self.o7ffd
                        if irq_accepting:
                            irq_writes[address,page] += 1
                        elif eligible_stack:
                            stack_writes[current_pc,address,page] += 1
                        if is_shadow(address,page):
                            old = super().__getitem__(address)
                            shadow_writes['IRQ' if irq_accepting else 'opcode',current_pc,page,old,value] += 1
                    return super().__setitem__(address,value)

            memory.__class__ = Watched
            original_accept = cpu.accept_interrupt

            def accept(registers,irq_memory,previous_pc):
                nonlocal irq_accepting,current_pc
                before_sp,page = registers[SP],memory.o7ffd
                current_pc = registers[PC]
                irq_accepting = active
                try:
                    accepted = original_accept(registers,irq_memory,previous_pc)
                finally:
                    irq_accepting = False
                if active and accepted:
                    assert registers[SP]==(before_sp-2)&65535
                    irq_entries[before_sp,registers[SP],page,registers[PC]] += 1
                return accepted

            cpu.accept_interrupt = accept
            for opcode,operation in enumerate(tuple(cpu.opcodes)):
                def execute(operation=operation):
                    nonlocal active,running,current_pc,eligible_stack
                    pc = cpu.registers[PC]
                    if not active and pc in (0x9A59,0x9A81) and memory.o7ffd==0x10 and cpu.registers[SP]==0x5FFF:
                        raw = bytes.fromhex(code[pc]['hex'])
                        active = bytes(memory[pc:pc+len(raw)])==raw
                    current_pc = pc
                    own_page = pc<0xC000 or memory.o7ffd&7==0
                    same_shape = False
                    if active and own_page and pc in watched_pcs:
                        raw = bytes.fromhex(code[pc]['hex'])
                        same_shape = memory[pc]==raw[0] and (raw[0] not in (0xDD,0xFD,0xED) or memory[pc+1]==raw[1])
                        if pc in roots:
                            if same_shape:
                                root_entries[pc,cpu.registers[SP]] += 1
                            else:
                                modified_roots[pc,memory[pc]] += 1
                    eligible_stack = active and own_page and pc in stack_sites and same_shape
                    running = active
                    try:
                        operation()
                    finally:
                        running = eligible_stack = False
                cpu.opcodes[opcode] = execute

        kwargs['cpu_probe'] = probe
        return original_transition(*args,**kwargs)

    parent.sale.opening.check_intro_transition = transition
    try:
        result = parent.check()
    finally:
        parent.sale.opening.check_intro_transition = original_transition
    assert json.loads(json.dumps(result))==baseline
    assert (reports/'ShipRepurchaseMouseOriginVerification.json').read_bytes()==baseline_bytes
    assert root_entries and stack_writes and irq_entries and active
    unsafe_entries = [(pc,sp,n) for (pc,sp),n in root_entries.items()
                      if not any(a<=sp<=b for a,b in safe['sufficient_independent_entry_S_intervals'])]
    assert not unsafe_entries,unsafe_entries
    assert not any(is_shadow(address,page) for _,address,page in stack_writes)
    assert not any(is_shadow(address,page) for address,page in irq_writes)
    assert sum(irq_writes.values())==2*sum(irq_entries.values())
    assert {target for _,_,_,target in irq_entries}=={0x8181}
    assert {pc for kind,pc,page,old,new in shadow_writes}=={0x63A0}
    assert not any(kind=='IRQ' or not new&0x10 for kind,pc,page,old,new in shadow_writes)
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_script_sha256=sha256(Path(parent.__file__).read_bytes()).hexdigest(),
        parent_report_sha256=sha256(baseline_bytes).hexdigest(),parent_result_byte_semantics_identical=True,
        local_stack_report_sha256=sha256(local_bytes).hexdigest(),safe_stack_report_sha256=sha256(safe_bytes).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),original_disk_sha256=baseline['original_disk_sha256'],
        observation_starts_at_original_MainLoop_boundary=True,
        original_root_candidates=len(roots),observed_roots=len({pc for pc,sp in root_entries}),
        original_Station_stack_site_candidates=len(stack_sites),
        observed_entry_SP_envelope=[min(sp for pc,sp in root_entries),max(sp for pc,sp in root_entries)],
        root_entries=[dict(PC=pc,entry_SP=sp,count=n) for (pc,sp),n in sorted(root_entries.items())],
        changed_first_opcode_root_entries=[dict(PC=pc,opcode=op,count=n) for (pc,op),n in sorted(modified_roots.items())],
        all_observed_root_SP_pass_local_shadow_condition=True,
        actual_stack_write_sites=len({pc for pc,a,p in stack_writes}),actual_stack_byte_writes=sum(stack_writes.values()),
        stack_shadow_writes=0,accepted_IRQs=sum(irq_entries.values()),IRQ_shadow_writes=0,
        actual_IRQ_byte_writes=sum(irq_writes.values()),
        accepted_IRQs_with_upper_window_SP=sum(n for (b,a,p,t),n in irq_entries.items() if b>=0xC000),
        accepted_IRQ_profiles=[dict(SP_before=b,SP_after=a,page=p,vector_target=t,count=n)
            for (b,a,p,t),n in sorted(irq_entries.items())],
        actual_shadow_writes=[dict(kind=k,PC=pc,page=p,before=b,after=a,count=n)
            for (k,pc,p,b,a),n in sorted(shadow_writes.items())],
        host_input_or_snapshot_writes_excluded=True,
        game_fields_CPU_context_or_inputs_not_changed_by_observer=True,
        all_other_call_paths_root_preconditions_or_future_frames_proved=False,
        CPU_execution=True,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result = check()
    (ROOT/'Tools/Disasm/Reports/ReachedStationShadowStackVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('passed','observed_roots','actual_stack_write_sites','accepted_IRQs')}))
