"""Условные локальные области PUSH/CALL/RST без предположения о глубине дочерних вызовов.

Документация: ../../../Docs/Interface.md#локальные-области-push-call-rst
"""
from collections import deque
from hashlib import sha256
import json
from pathlib import Path
import re


ROOT=Path(__file__).resolve().parents[3]
DIRECT=re.compile(r'(CALL|JP|JR|DJNZ) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})')


def coverage_scope(data):
    return dict(control_flow_sha256=data['control_flow_sha256'],functions_sha256=data['functions_sha256'],
        groups=[row for row in data['current_stack_positions_without_global_Flags_destination_exclusion']
            if row['kind']=='implicit_stack'])


def scope_digest(data):
    return sha256(json.dumps(coverage_scope(data),ensure_ascii=False,sort_keys=True).encode('utf-8')).hexdigest()


def inspect():
    reports=ROOT/'Tools/Disasm/Reports'
    coverage_bytes=(reports/'InterfaceFlagCoverageSummary.json').read_bytes()
    coverage=json.loads(coverage_bytes)
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    function_bytes=(reports/'Functions.json').read_bytes()
    assert coverage['control_flow_sha256']==sha256(flow_bytes).hexdigest()
    assert coverage['functions_sha256']==sha256(function_bytes).hexdigest()
    flow=json.loads(flow_bytes)
    functions=json.loads(function_bytes)
    code={r['name']:{i['address']:i for i in r['instructions']} for r in flow
        if r['name'] in ('Station','StationBoot')}
    region_roots={r['name']:set(r['roots']) for r in flow if r['name'] in code}
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    for rows in code.values():
        for row in rows.values():
            raw=bytes.fromhex(row['hex'])
            start=entries[row['slot']]['offset']+row['offset']
            assert disk[start:start+len(raw)]==raw
    groups=[row for row in coverage['current_stack_positions_without_global_Flags_destination_exclusion']
        if row['kind']=='implicit_stack']
    universe={(g['region'],pc) for g in groups for pc in g['PCs']}
    assert len(universe)==1195
    covered=set()
    complete=[]
    pending_functions=[]
    for group in groups:
        owners=[row for row in functions if row['region']==group['region'] and row['path']==group['source']]
        assert len(owners)==1
        function=owners[0]
        rows={pc:row for pc,row in code[group['region']].items() if row['slot']==function['slot'] and
            function['offset']<=row['offset']<function['end_offset']}
        expected=set(group['PCs'])
        unpack=function['name']=='UnpackResource'
        repaint=function['name']=='RepaintItemCore'
        if unpack:
            assert [(pc,rows[pc]['operation']) for pc in (0x9F22,0x9F28,0x9F29,0x9F2A,
                0x9FE3,0x9FE6,0x9FEB)]==[
                (0x9F22,'LD A,#03'),(0x9F28,'PUSH BC'),(0x9F29,'DEC A'),
                (0x9F2A,'JR NZ,#9F24'),(0x9FE3,'LD B,#03'),
                (0x9FE6,'POP DE'),(0x9FEB,'DJNZ #9FE6')]
            assert [rows[pc]['operation'] for pc in (0x9F24,0x9F25,0x9F26,0x9F27)]==[
                'DEC HL','LD B,(HL)','DEC HL','LD C,(HL)']
            assert [rows[pc]['operation'] for pc in (0x9FE5,0x9FE7,0x9FE8,0x9FE9,0x9FEA)]==[
                'EX DE,HL','LD (HL),E','INC HL','LD (HL),D','INC HL']
        if repaint:
            assert [rows[pc]['operation'] for pc in (0xCC04,0xCC07,0xCC08,0xCC09)]==[
                'LD DE,#CC0C','PUSH DE','PUSH HL','JP #A49F']
        roots={function['address']}|region_roots[group['region']].intersection(rows)
        for pc,row in code[group['region']].items():
            branch=DIRECT.fullmatch(row['operation'])
            if branch and int(branch[3],16) in rows and (pc not in rows or branch[1]=='CALL'):
                roots.add(int(branch[3],16))
        profiles=[]
        failures=[]
        found=set()
        for root in sorted(roots):
            queue=deque([(root,'S',0,None,None)])
            visited=set()
            writes={}
            assumptions=set()
            boundaries=set()
            chains=set()
            failure=None
            while queue:
                pc,mode,value,save_count,restore_count=queue.popleft()
                state=(pc,mode,value,save_count,restore_count)
                if state in visited:continue
                if len(visited)>20000 or mode=='S' and abs(value)>256:
                    failure=dict(root=root,PC=pc,reason='own_loop_requires_stack_bound',states=len(visited))
                    break
                visited.add(state)
                row=rows[pc]
                operation=row['operation']
                following=pc+len(bytes.fromhex(row['hex']))
                if pc in expected:
                    assert operation.startswith(('PUSH ','CALL ','RST ')),operation
                    if mode=='unknown':
                        failure=dict(root=root,PC=pc,reason='SP_restore_value_requires_separate_proof')
                        break
                    writes.setdefault(pc,set()).add((mode,value-2,value-1))
                if operation.startswith('PUSH '):value-=2
                elif operation.startswith('POP '):value+=2
                elif operation.startswith('LD SP,'):
                    if pc in (0x9C0C,0xA0C0):mode,value='unknown',0
                    else:
                        match=re.fullmatch(r'LD SP,#([0-9A-F]{4})',operation)
                        assert match,operation
                        mode,value='absolute',int(match[1],16)
                elif operation=='INC SP':value+=1
                elif operation=='DEC SP':value-=1
                if unpack:
                    if pc==0x9F22:save_count=3
                    elif pc==0x9F29 and save_count is not None:save_count=(save_count-1)&255
                    elif pc==0x9FE3:restore_count=3
                    elif pc==0x9FEB and restore_count is not None:restore_count=(restore_count-1)&255
                if operation.startswith(('CALL ','RST ')):
                    assumptions.add((pc,operation))
                if operation.startswith('RET') and operation in ('RET','RETI','RETN'):continue
                branch=DIRECT.fullmatch(operation)
                if branch and branch[1]!='CALL':
                    target=int(branch[3],16)
                    # Два исходных счётчика по три ограничивают PUSH и POP хвоста HR.
                    decision=None
                    if unpack and pc==0x9F2A and save_count is not None:decision=save_count!=0
                    elif unpack and pc==0x9FEB and restore_count is not None:decision=restore_count!=0
                    if repaint and pc==0xCC09:
                        # Два RET последовательно потребляют DrawHandler и AfterDraw, остальные слова кадра сохраняются.
                        queue.append((0xCC0C,mode,value+4,save_count,restore_count))
                        chains.add((pc,0xCC0C,4))
                    if target in rows:
                        if decision is not False:
                            queue.append((target,mode,value,save_count,restore_count))
                    else:boundaries.add((pc,'direct_tail',target))
                    if branch[1]!='DJNZ' and branch[2] is None:continue
                    if decision is True:continue
                elif operation.startswith(('JP ','JR ')):
                    boundaries.add((pc,'computed_tail_not_expanded',operation))
                    continue
                if following in rows:queue.append((following,mode,value,save_count,restore_count))
                else:boundaries.add((pc,'fallthrough_outside_local_scope',following))
            if failure:
                failures.append(failure)
                continue
            symbolic=[bound for values in writes.values() for kind,lo,hi in values
                if kind=='S' for bound in (lo,hi)]
            absolute=[bound for values in writes.values() for kind,lo,hi in values
                if kind=='absolute' for bound in (lo,hi)]
            interval=[0x4000-min(symbolic),0xBFFF-max(symbolic)] if symbolic else None
            if interval is not None and interval[0]>interval[1]:
                failures.append(dict(root=root,reason='no_single_entry_SP_interval_for_fixed_RAM'))
                continue
            if absolute and not all(0x4000<=address<=0xBFFF for address in absolute):
                failures.append(dict(root=root,reason='constant_stack_writes_outside_fixed_RAM'))
                continue
            found.update(writes)
            profiles.append(dict(root=root,states=len(visited),
                sufficient_entry_SP_interval_for_own_symbolic_writes=interval,
                own_write_sites=[dict(PC=pc,domains=[dict(base=kind,first=lo,last=hi)
                    for kind,lo,hi in sorted(values)]) for pc,values in sorted(writes.items())],
                calls_assumed_normal_SP_and_following_PC_return=[dict(PC=pc,operation=op)
                    for pc,op in sorted(assumptions)],
                assumed_screen_and_DrawHandler_RET_chains=[dict(PC=pc,continuation=target,
                    consumed_bytes=consumed) for pc,target,consumed in sorted(chains)],
                unexpanded_local_boundaries=[dict(PC=pc,kind=kind,target=target)
                    for pc,kind,target in sorted(boundaries,key=str)]))
        missing=expected-found
        if failures or missing:
            pending_functions.append(dict(source=group['source'],region=group['region'],
                positions=sorted(expected),failures=failures,unreached_positions=sorted(missing),
                partial_success_profiles_not_counted=len(profiles)))
        else:
            complete.append(dict(source=group['source'],region=group['region'],profiles=profiles))
            covered.update((group['region'],pc) for pc in found)
    pending=universe-covered
    assert len(covered)+len(pending)==1195
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(function_bytes).hexdigest(),
        input_coverage_inventory_sha256=scope_digest(coverage),
        implicit_stack_positions=1195,conditionally_described_positions=len(covered),
        pending_positions=len(pending),complete_function_scopes=complete,pending_function_scopes=pending_functions,
        calls_and_RST_normal_return_are_preconditions_not_reproved=True,
        modified_opcode_shapes_and_computed_tail_reentry_not_proved=True,
        depth_of_callees_and_recursive_calls_not_included=True,
        entry_SP_symbols_are_independent_for_each_root=True,
        analysis_limits_are_not_proved_game_stack_bounds=True,
        actual_entry_SP_values_and_IRQ_NMI_not_proved=True,
        global_Flags_stack_exclusion_proved=False,bit3_role_proved=False,
        CPU_execution=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result=inspect()
    (ROOT/'Tools/Disasm/Reports/StationImplicitStackDomainsInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,covered=result['conditionally_described_positions'],
        pending=result['pending_positions'],complete_functions=len(result['complete_function_scopes']),
        pending_functions=len(result['pending_function_scopes']))))
