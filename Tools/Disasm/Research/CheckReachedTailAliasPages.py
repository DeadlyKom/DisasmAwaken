"""Банки буквальных псевдонимов хвостов после ROM-загрузки ACTION.

Документация: ../../../Docs/ActionObjectRecords.md#страницы-кандидатов-в-достигнутом-полёте
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import CheckMouseDepartureObjectGlyphs as parent
from InspectActionRecordTailBankAliases import inspect as inspect_aliases
from skoolkit.simutils import PC

ROOT = Path(__file__).resolve().parents[3]


def check():
    census = inspect_aliases()
    sites = {row['PC']:row for row in census['absolute_access_candidates'] if row['PC']<0xC000}
    assert len(sites)==17
    flow = json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    raw = {r['address']:bytes.fromhex(r['hex']) for g in flow if g['name']=='Action'
           for r in g['instructions'] if r['address'] in sites}
    original_transition,original_rom = parent.check_intro_transition,parent.run_with_rom
    active = False
    phase = ''
    events = Counter()

    def transition(*args,**kwargs):
        original_probe = kwargs['cpu_probe']

        def probe(cpu):
            original_probe(cpu)
            memory = cpu.memory
            for opcode,operation in enumerate(tuple(cpu.opcodes)):
                def execute(operation=operation):
                    pc = cpu.registers[PC]
                    if active and pc in sites:
                        # Проверка фактических команд до отнесения адреса к исходному ACTION.
                        assert bytes(memory[pc:pc+len(raw[pc])])==raw[pc],hex(pc)
                        events[phase,pc,memory.o7ffd] += 1
                    operation()
                cpu.opcodes[opcode] = execute

        kwargs['cpu_probe'] = probe
        return original_transition(*args,**kwargs)

    def run_rom(*args,**kwargs):
        nonlocal active,phase
        cpu = args[0]
        if cpu.registers[PC]==0x4200:
            active,phase = True,'ACTION_loader'
        result = original_rom(*args,**kwargs)
        if active and cpu.registers[PC]==0xA85E:
            phase = 'flight'
        return result

    parent.check_intro_transition,parent.run_with_rom = transition,run_rom
    try:
        baseline = parent.inspect(frames=256,watch_record_fields=True)
    finally:
        parent.check_intro_transition,parent.run_with_rom = original_transition,original_rom
    assert events and active and baseline['radar_entries']==256
    assert not any(page&7==2 for _,_,page in events)
    observed = {pc for _,pc,_ in events}
    # Проверка оставшегося линейного тела, без вызовов, передач и портовых операций до RET.
    missing = set(sites)-observed
    reverse = [r for g in flow if g['name']=='Action' for r in g['instructions']
               if 0x6EDE<=r['address']<0x6F1D]
    assert missing=={0x6EE3,0x6EED,0x6EF0,0x6EFA}
    assert reverse[0]['address']==0x6EDE and reverse[-1]['operation']=='RET'
    expected_pc = 0x6EDE
    for row in reverse:
        assert row['address']==expected_pc
        expected_pc += len(bytes.fromhex(row['hex']))
        if row is not reverse[-1]:
            assert row['operation'].split()[0] not in {'CALL','RST','JP','JR','DJNZ','RET','RETI','RETN','HALT','IN','OUT'}
    assert expected_pc==0x6F1D
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_script_sha256=sha256(Path(parent.__file__).read_bytes()).hexdigest(),
        alias_inspector_sha256=census['producer_sha256'],control_flow_sha256=census['control_flow_sha256'],
        original_disk_sha256=baseline['original_disk_sha256'],frames=256,
        original_fixed_code_candidates=17,observed_candidate_sites=len(observed),
        candidate_execution_count=sum(events.values()),
        observed_pages=[dict(phase=p,PC=pc,operation=sites[pc]['operation'],page=page,
                             physical_bank=page&7,count=n) for (p,pc,page),n in sorted(events.items())],
        unobserved_candidate_PCs=sorted(set(sites)-observed),
        ReverseScaledVector_static_bank_preservation=dict(entry=0x6EDE,end_exclusive=0x6F1D,
            instructions=len(reverse),no_calls_branches_or_port_operations_before_final_RET=True,
            bank0_at_entry_and_no_IRQ_or_external_paging_required=True,
            actual_entry_into_this_function_not_proved=True),
        observed_candidates_with_bank2=0,actual_opcode_bytes_checked=True,
        loader_and_flight_scope=True,all_other_input_or_call_paths_proved=False,
        fixed_tail_observer_result=baseline['record_field_totals'],
        parent_result_sha256=sha256(json.dumps(baseline,sort_keys=True).encode()).hexdigest(),
        game_fields_CPU_context_or_paging_not_assigned=True,TRDOS_calls_substituted=False,
        native_execution=False,assembly_executed=False)


if __name__=='__main__':
    result = check()
    (ROOT/'Tools/Disasm/Reports/ReachedTailAliasPagesVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('passed','observed_candidate_sites',
        'candidate_execution_count','observed_candidates_with_bank2','unobserved_candidate_PCs')}))
