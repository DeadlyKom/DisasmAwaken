"""Локальные смещения 13 EX (SP) и явные замены SP станции.

Документация: ../../../Docs/Interface.md#локальные-области-ex-sp
"""
from collections import deque
from hashlib import sha256
import json
from pathlib import Path
import re


ROOT=Path(__file__).resolve().parents[3]


def inspect():
    reports=ROOT/'Tools/Disasm/Reports'
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    functions_bytes=(reports/'Functions.json').read_bytes()
    functions=json.loads(functions_bytes)
    flow=json.loads(flow_bytes)
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    code={region['name']:{row['address']:row for row in region['instructions']}
        for region in flow if region['name'] in ('Station','StationBoot')}
    physical_positions=0
    setters=[]
    exchanges=[]
    for region,rows in code.items():
        for pc,row in rows.items():
            raw=bytes.fromhex(row['hex'])
            start=entries[row['slot']]['offset']+row['offset']
            assert disk[start:start+len(raw)]==raw
            physical_positions+=1
            if re.match(r'LD SP,|INC SP$|DEC SP$',row['operation']):
                setters.append(dict(region=region,PC=pc,operation=row['operation']))
            if row['operation'].startswith('EX (SP),'):
                exchanges.append((region,pc))
    assert setters==[dict(region='Station',PC=pc,operation=op) for pc,op in (
        (0x9AEF,'LD SP,#9C43'),(0x9C0C,'LD SP,#0000'),
        (0xA09F,'LD SP,#A104'),(0xA0C0,'LD SP,#0000'))]
    assert len(exchanges)==13
    captures=[dict(PC=pc,operation=row['operation']) for pc,row in code['Station'].items()
        if row['operation'] in ('LD (#9C0D),SP','LD (#A0C1),SP')]
    assert captures==[dict(PC=0x9AEB,operation='LD (#9C0D),SP'),
        dict(PC=0xA09B,operation='LD (#A0C1),SP')]
    owners={}
    for region,pc in exchanges:
        matches=[f for f in functions if f['region']==region and f['address']<=pc<
            f['address']+f['end_offset']-f['offset']]
        assert len(matches)==1
        owner=matches[0]
        owners[owner['path']]=owner
    results=[]
    all_sites=set()
    for path,function in sorted(owners.items()):
        rows={pc:row for pc,row in code[function['region']].items()
            if row['slot']==function['slot'] and function['offset']<=row['offset']<function['end_offset']}
        pending=deque([(function['address'],0)])
        visited=set()
        sites={}
        calls=set()
        tails=set()
        while pending:
            pc,offset=pending.popleft()
            if (pc,offset) in visited:continue
            assert abs(offset)<=256,('unbounded_own_stack_path',path,pc,offset)
            visited.add((pc,offset))
            row=rows[pc]
            operation=row['operation']
            following=pc+len(bytes.fromhex(row['hex']))
            assert not operation.startswith(('LD SP,','INC SP','DEC SP'))
            if operation.startswith('EX (SP),'):
                sites.setdefault(pc,set()).add(offset)
            if operation.startswith('PUSH '):offset-=2
            elif operation.startswith('POP '):offset+=2
            if operation.startswith(('CALL ','RST ')):
                # Продолжение CALL рассматривается только при обычном возврате с прежним SP.
                calls.add((pc,operation))
            if operation.startswith('RET'):
                if operation in ('RET','RETI','RETN'):continue
                # При условном RET остаётся также ребро невзятого выхода.
            branch=re.fullmatch(r'(JP|JR|DJNZ) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})',operation)
            if branch:
                target=int(branch[3],16)
                if target in rows:pending.append((target,offset))
                else:tails.add((pc,target))
                if branch[1]!='DJNZ' and branch[2] is None:continue
            elif operation.startswith(('JP ','JR ')):
                # Вычисленный переход завершает локальный участок, его цели здесь не подставляются.
                tails.add((pc,operation))
                continue
            if following in rows:pending.append((following,offset))
            else:tails.add((pc,following))
        expected={pc for region,pc in exchanges if region==function['region'] and pc in rows}
        assert set(sites)==expected
        assert all(len(offsets)==1 for offsets in sites.values())
        writes=[value+byte for offsets in sites.values() for value in offsets for byte in (0,1)]
        low,high=0x4000-min(writes),0xBFFF-max(writes)
        assert low<=0x5FFF<=high
        all_sites.update((function['region'],pc) for pc in sites)
        results.append(dict(source=path,entry=function['address'],
            symbolic_states=len(visited),
            exchanges=[dict(PC=pc,SP_offset=next(iter(offsets)),
                write_offsets=[next(iter(offsets)),next(iter(offsets))+1]) for pc,offsets in sorted(sites.items())],
            sufficient_entry_SP_interval_for_own_exchanges_in_fixed_RAM=[low,high],
            calls_assumed_to_return_with_previous_SP=[dict(PC=pc,operation=op) for pc,op in sorted(calls)],
            local_tail_boundaries=[dict(PC=pc,target=target) for pc,target in sorted(tails,key=str)]))
    assert all_sites==set(exchanges) and len(results)==5
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(),
        instruction_positions_physically_checked=physical_positions,
        explicit_SP_setters=setters,SP_capture_stores=captures,
        own_EX_SP_positions_conditionally_covered=13,functions=results,
        initial_entry_only_not_all_internal_entries=True,
        callee_normal_SP_return_is_a_precondition_not_reproved_here=True,
        original_commands_and_noninterfering_stack_frames_are_preconditions=True,
        other_writers_of_saved_SP_operands_exhausted=False,
        entry_SP_intervals_not_all_actual_callers_proved=True,
        no_game_memory_or_stack_placement_assigned=True,
        IRQ_NMI_and_callee_stack_writes_excluded_from_this_local_proof=True,
        global_Flags_stack_exclusion_proved=False,bit3_role_proved=False,
        CPU_execution=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result=inspect()
    (ROOT/'Tools/Disasm/Reports/StationStackExchangesInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,functions=5,EX_SP_positions=13,
        offsets={row['source']:[site['SP_offset'] for site in row['exchanges']] for row in result['functions']})))
