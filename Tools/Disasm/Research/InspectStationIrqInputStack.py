"""Композиция стека опросов и указателя от фиксированного кадра IRQ.

Документация: ../../../Docs/StationInterrupt.md#стек-дочерних-опросов-и-указателя
"""
from collections import deque
import contextlib
from hashlib import sha256
import io
import json
from pathlib import Path
import re

from InspectStationIrqOwnWrites import inspect as own_irq


ROOT=Path(__file__).resolve().parents[3]
BRANCH=re.compile(r'(CALL|JP|JR|DJNZ) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})')


def inspect():
    reports=ROOT/'Tools/Disasm/Reports'
    old_path=reports/'StationIrqOwnWritesInspection.json'
    old=old_path.read_bytes()
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            irq=own_irq()
        fresh=old_path.read_bytes()
    finally:
        old_path.write_bytes(old)
    (reports/'StationIrqOwnWritesCurrentInspection.json').write_bytes(fresh)
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    functions_bytes=(reports/'Functions.json').read_bytes()
    symbol_bytes=(reports/'Symbols.json').read_bytes()
    flow=json.loads(flow_bytes)
    functions=json.loads(functions_bytes)
    symbols=json.loads(symbol_bytes)
    rows=next(region['instructions'] for region in flow if region['name']=='Station')
    code={row['address']:row for row in rows}
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entry=next(row for row in manifest['entries'] if row['slot']==4)
    assert sha256(disk).hexdigest()==manifest['sha256']
    for row in rows:
        raw=bytes.fromhex(row['hex'])
        first=entry['offset']+row['offset']
        assert disk[first:first+len(raw)]==raw
    source_map=json.loads((reports/'SourceMap.json').read_bytes())
    table=next(row for row in source_map if row['path']=='Source/Station/Data/PointerDirections.asm')
    assert table['slot']==4 and table['length']==32
    raw=disk[entry['offset']+table['offset']:entry['offset']+table['offset']+32]
    targets={int.from_bytes(raw[i:i+2],'little') for i in range(0,32,2)}
    assert len(targets)==9 and all(target in code for target in targets)
    commit=symbols['Station.CommitPointerInput.Entry']
    apply_fn=next(fn for fn in functions if fn['region']=='Station' and fn['name']=='ApplyPointerInput')
    apply_rows={pc:row for pc,row in code.items() if apply_fn['offset']<=row['offset']<apply_fn['end_offset']}
    constant=next(pc for pc,row in apply_rows.items() if row['operation']==f'LD DE,#{commit:04X}')
    push=constant+3
    assert code[push]['operation']=='PUSH DE'
    assert code[0x6426]['operation']=='INC H'
    assert code[0x6427]['operation']=='JR Z,#6462'
    jump=next(pc for pc,row in apply_rows.items() if row['operation']=='JP (HL)')
    configure=next(fn for fn in functions if fn['region']=='Station' and fn['name']=='ConfigureMouseButtons')
    configure_rows=[row for row in rows if configure['offset']<=row['offset']<configure['end_offset']]
    setter=next(row for row in configure_rows if row['operation'].startswith('LD (#') and row['operation'].endswith('),HL'))
    setup=int(re.search(r'#([0-9A-F]{4})',setter['operation'])[1],16)
    assert code[setup]['operation']==f'JR #{configure["address"]:04X}'
    preceding=code[setter['address']-3]
    assert preceding['operation']=='LD HL,#0000'
    roots=[(call['target'],call['return_word_first']) for call in irq['calls'] if call['target']!=0xDB05]
    contexts=deque(roots)
    checked=set()
    writes=set()
    paths=[]
    covered_code=set()
    while contexts:
        root,entry_sp=contexts.popleft()
        if (root,entry_sp) in checked:continue
        checked.add((root,entry_sp))
        queue=deque([(root,entry_sp,((entry_sp,-1),))])
        visited=set()
        exits=set()
        calls=set()
        while queue:
            pc,sp,tagged=queue.popleft()
            state=(pc,sp,tagged)
            if state in visited:continue
            assert len(visited)<20000 and 0x9B00<=sp<=0x9C43,('stack_cycle_or_escape',root,pc,sp)
            visited.add(state)
            covered_code.add(pc)
            row=code[pc]
            operation=row['operation']
            following=pc+len(bytes.fromhex(row['hex']))
            tags=dict(tagged)
            assert not operation.startswith(('LD SP,','INC SP','DEC SP','EX (SP),','RST '))
            assert operation not in ('EI','DI')
            if operation.startswith('PUSH '):
                sp-=2
                tags.pop(sp,None)
                if pc==push:tags[sp]=commit
                writes.add((pc,sp,sp+1,'PUSH'))
            elif operation.startswith('POP '):
                tags.pop(sp,None)
                sp+=2
            tagged=tuple(sorted(tags.items()))
            branch=BRANCH.fullmatch(operation)
            if branch and branch[1]=='CALL':
                target=int(branch[3],16)
                assert target in code
                writes.add((pc,sp-2,sp-1,'CALL'))
                calls.add((pc,target,sp-2))
                contexts.append((target,sp-2))
            if operation.startswith('RET'):
                assert sp in tags,('untyped_return',root,pc,sp)
                target=tags.pop(sp)
                if target==-1:
                    assert sp==entry_sp
                    exits.add((pc,sp+2))
                else:
                    assert target==commit
                    queue.append((target,sp+2,tuple(sorted(tags.items()))))
                if operation in ('RET','RETI','RETN'):continue
            if pc==jump:
                assert operation=='JP (HL)' and tags.get(sp)==commit
                for target in targets:queue.append((target,sp,tagged))
                continue
            if branch and branch[1]!='CALL':
                target=int(branch[3],16)
                assert target in code
                # Предусловие DrawPointer исключает высокий байт FF у индекса ненулевого владельца.
                if pc!=0x6427:queue.append((target,sp,tagged))
                if pc==setup:
                    # Два исходных NOP после настройки дают ту же точку продолжения за словом JR.
                    queue.append((following,sp,tagged))
                if branch[1]!='DJNZ' and branch[2] is None:continue
            elif operation.startswith(('JP ','JR ')):
                raise AssertionError(('unresolved_computed_jump',pc,operation))
            assert following in code
            queue.append((following,sp,tagged))
        assert exits
        paths.append(dict(entry=root,entry_SP=entry_sp,states=len(visited),
            ordinary_return_SPs=sorted({sp for pc,sp in exits}),
            calls=[dict(PC=pc,target=target,entry_SP=sp) for pc,target,sp in sorted(calls)]))
    assert all(0x4000<=first<=last<=0xBFFF for pc,first,last,kind in writes)
    graph={(row['entry'],row['entry_SP']):{(call['target'],call['entry_SP']) for call in row['calls']}
        for row in paths}
    depths={}

    def depth(node,active=frozenset()):
        assert node not in active,('recursive_child_call_context',node)
        if node not in depths:
            assert all(child in graph for child in graph[node])
            depths[node]=max((1+depth(child,active|{node}) for child in graph[node]),default=0)
        return depths[node]

    maximum_depth=max(depth(root) for root in graph)
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(),symbols_sha256=sha256(symbol_bytes).hexdigest(),
        current_own_IRQ_report_sha256=sha256(fresh).hexdigest(),
        retained_historical_own_IRQ_report_sha256=sha256(old).hexdigest(),
        caller_contexts=paths,distinct_caller_contexts=len(paths),instructions_in_composition=len(covered_code),
        direct_child_call_context_graph_acyclic=True,maximum_additional_CALL_depth=maximum_depth,
        stack_write_sites=[dict(PC=pc,first=first,last=last,kind=kind) for pc,first,last,kind in sorted(writes)],
        lowest_stack_write=min(first for pc,first,last,kind in writes),
        highest_stack_write=max(last for pc,first,last,kind in writes),
        original_direction_targets=sorted(targets),mouse_setup_nop_alternative_included=True,
        all_recognized_input_children_return_normal_SP=True,
        valid_six_bit_input_A_and_original_direction_table_required=True,
        valid_nonzero_pointer_owner_index_required=True,
        invalid_index_unbalanced_POP_branch_excluded_under_existing_DrawPointer_contract=0x6427,
        saved_frames_and_code_not_overwritten_by_data_operations_required=True,
        music_stack_and_transient_paging_not_in_this_proof=True,
        hardware_PC_push_and_IRQ_NMI_delivery_not_in_this_proof=True,
        global_Flags_stack_exclusion_proved=False,
        CPU_execution=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result=inspect()
    (ROOT/'Tools/Disasm/Reports/StationIrqInputStackInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,contexts=result['distinct_caller_contexts'],
        first=result['lowest_stack_write'],last=result['highest_stack_write'])))
