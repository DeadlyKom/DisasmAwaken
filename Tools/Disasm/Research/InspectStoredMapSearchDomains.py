"""Все ветви трёх поисков карты при сохранном конечном маркере.

Документация: ../../../Docs/StoredMapPoints.md#статические-области-поиска
"""
from collections import deque
from hashlib import sha256
import json
import re

from CheckIntro import ROOT
from VerifySources import structure_symbols


def inspect():
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    functions=json.loads((reports/'Functions.json').read_bytes())
    flow=json.loads((reports/'ControlFlow.json').read_bytes())
    paths={'Source/Map/ReadStoredMapVariant.asm','Source/Map/FindStoredMapPoint.asm',
           'Source/Map/FindSecondaryMapPoint.asm'}
    owners=[row for row in functions if row['path'] in paths]
    assert len(owners)==3 and structure_symbols()['FSTOREDMAPPOINT']==5
    code={}
    for region in flow:
        for row in region['instructions']:
            if not any(region['name']==owner['region'] and row['slot']==owner['slot']
                       and owner['offset']<=row['offset']<owner['end_offset'] for owner in owners):continue
            raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
            assert raw==disk[offset:offset+len(raw)]
            code[row['address']]=(row['operation'].replace(' ',''),row['address']+len(raw))
    profiles=[]
    for root,base,mode in ((0xC40F,0x990A,'IX'),(0xC894,0x990A,'DE'),(0xC88F,0x993D,'DE')):
        pending=deque();queued=set();seen=set();reads=set();writes=set();exits=set()
        def enqueue(pc,pointer,a,z,s):
            # Старый A не влияет на LOAD, за которым непосредственно идут AND A или INC A.
            if pc in code and code[pc][0].startswith('LDA,(') and code.get(code[pc][1],('',0))[0] in ('ANDA','INCA'):
                a=z=s=None
            state=(pc,pointer,a,z,s)
            if state not in seen and state not in queued:pending.append(state);queued.add(state)
        enqueue(root,None,None,None,None)
        while pending:
            state=pending.popleft();queued.remove(state)
            if state in seen:continue
            seen.add(state);assert len(seen)<200000
            pc,pointer,a,z,s=state;op,next_pc=code[pc]
            targets=[next_pc]
            if match:=re.fullmatch(r'LDIX,#([0-9A-F]+)',op):
                assert mode=='IX' and int(match[1],16)==base-5;pointer=-5
            elif match:=re.fullmatch(r'LDDE,#([0-9A-F]+)',op):
                assert mode=='DE' and int(match[1],16)==base;pointer=0
            elif op=='ADDIX,BC':
                assert mode=='IX' and pointer is not None;pointer+=5
            elif op=='INCDE':
                assert mode=='DE' and pointer is not None;pointer+=1
            elif '(IX+' in op or op=='LDA,(DE)':
                if mode=='IX':
                    match=re.fullmatch(r'LD([AHL]),\(IX\+#([0-9A-F]+)\)',op)
                    assert match and pointer is not None
                    field=pointer+int(match[2],16);destination=match[1]
                else:
                    assert op=='LDA,(DE)' and pointer is not None
                    field=pointer;destination='A'
                assert 0<=field<=50,(hex(pc),field)
                reads.add(base+field)
                if destination=='A':
                    if field==50:values=(128,)
                    elif field%5==0:values=range(256)
                    else:values=(None,)
                    for value in values:enqueue(next_pc,pointer,value,z,s)
                    continue
            elif match:=re.fullmatch(r'LD(?:BC|DE),\(#([0-9A-F]+)\)',op):
                address=int(match[1],16);assert address in (0x9844,0x9846)
                assert mode!='IX' or op.startswith('LDDE,')
                reads.update((address,address+1))
            elif match:=re.fullmatch(r'LD\(#([0-9A-F]+)\),A',op):
                address=int(match[1],16);assert mode=='IX' and address==0x9848;writes.add(address)
            elif op in ('ANDA','ORA'):
                z=None if a is None else a==0;s=None if a is None else bool(a&128)
            elif op=='XORA':a,z,s=0,True,False
            elif op in ('INCA','DECA'):
                a=None if a is None else (a+(1 if op=='INCA' else -1))&255
                z=None if a is None else a==0;s=None if a is None else bool(a&128)
            elif op=='CP#FF':
                z=None if a is None else a==255;s=None if a is None else bool(((a-255)&255)&128)
            elif op in ('SBCHL,BC','SBCHL,DE'):z=s=None
            elif op.startswith('RET'):
                assert op in ('RET','RETM')
                condition=True if op=='RET' else s
                if condition is not False:exits.add(pc)
                if condition is True:targets=[]
            elif match:=re.fullmatch(r'(JP|JR)(?:(NZ|Z|M),)?#([0-9A-F]+)',op):
                target=int(match[3],16);condition=match[2]
                flag=True if condition is None else s if condition=='M' else z if condition=='Z' else None if z is None else not z
                targets=([target] if flag is True else [next_pc] if flag is False else [next_pc,target])
            else:
                assert op in ('LDBC,#0005','LDL,A','LDH,A'),(hex(pc),op)
            for target in targets:enqueue(target,pointer,a,z,s)
        assert reads and exits and not set(range(0x9904,0x990A)).intersection(reads|writes)
        assert max(address for address in reads if address>=base)==base+50
        profiles.append(dict(root=root,pointer_register=mode,base=base,states=len(seen),
            read_addresses=sorted(reads),write_addresses=sorted(writes),exit_instructions=sorted(exits),
            list_read_bytes=sum(base<=address<=base+50 for address in reads)))
    # Проверка исходных маркеров, нулевая заготовка SAVE5 не выдаётся за выполненную предпосылку.
    markers=[]
    for slot in (4,11,12,13,14,15,16):
        offsets=(0x393C,0x396F) if slot==4 else (0x101,0x134)
        values=[disk[entries[slot]['offset']+offset] for offset in offsets]
        markers.append(dict(slot=slot,file_offsets=list(offsets),values=values,
            terminator_precondition_met=all(0x80<=value<0xFF for value in values)))
    assert all(row['terminator_precondition_met']==(row['slot']!=15) for row in markers)
    return dict(passed=True,method='abstract_pointer_and_marker_branch_walk_of_original_searches',
        original_disk_sha256=manifest['sha256'],original_instructions_checked=len(code),
        profiles=profiles,record_size=5,records_before_terminator=10,
        arbitrary_record_payloads_and_keys=True,end_marker_80_required=True,
        original_terminator_observations=markers,SAVE5_zero_terminators_outside_this_proof=True,
        before_first_list_addresses=list(range(0x9904,0x990A)),before_first_list_not_accessed=True,
        external_return_stack_must_not_alias_data=True,irq_excluded=True,
        full_game_end_marker_preservation_proved=False,initial_unknown_pair_purpose_proved=False,
        CPU_execution=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    report=inspect()
    (ROOT/'Tools/Disasm/Reports/StoredMapSearchDomainsInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:report[key] for key in ('passed','original_instructions_checked',
        'before_first_list_not_accessed','SAVE5_zero_terminators_outside_this_proof')},indent=2))
