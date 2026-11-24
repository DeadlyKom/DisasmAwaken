"""Условные собственные записи текстовой очереди и знаков Controls.

Документация: ../../../Docs/ActionObjectRecords.md#текстовая-очередь-и-знаки-controls
"""
from hashlib import sha256
import json
from pathlib import Path
import re
from CheckIntro import ROOT
from InspectTemporaryModuleReferences import three_row_glyph_store_domains,text_queue_store_domains
from InspectInterfaceFlagAccessors import memory_store_kind
from InspectActionIndexedStoreInventory import destination


def inspect():
    folder=ROOT/'Tools/Disasm/Reports'
    blobs={n:(folder/n).read_bytes() for n in ('ControlFlow.json','Functions.json')}
    flow=json.loads(blobs['ControlFlow.json']);functions=json.loads(blobs['Functions.json'])
    control=next(g for g in flow if g['name']=='Controls')
    code={r['address']:r for r in control['instructions']}
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256'];entries={r['slot']:r for r in manifest['entries']}
    sites=[]
    for r in code.values():
        raw=bytes.fromhex(r['hex']);off=entries[r['slot']]['offset']+r['offset']
        assert disk[off:off+len(raw)]==raw
        if memory_store_kind(raw)!='indirect_data' or destination(raw) is not None:continue
        owners=[f for f in functions if f['region']=='Controls' and f['slot']==r['slot'] and f['offset']<=r['offset']<f['end_offset']]
        assert len(owners)==1
        sites.append(dict(pc=r['address'],path=owners[0]['path'],kind='indirect_store'))
    glyph=three_row_glyph_store_domains(flow,disk,entries,functions,sites)
    queue=text_queue_store_domains(flow,disk,entries,functions,sites)
    domains={pc:dict(range_end_exclusive=[glyph['destination_start'],glyph['destination_end_exclusive']],
        proof_family='three_row_glyph_all_byte_coordinates',original_Entry_and_opcodes_bank1_no_IRQ_required=True,
        all_game_callers_and_external_stack_writes_proved=False) for pc in glyph['own_indirect_store_pcs']}
    for row in queue['own_stores']:
        domains[row['pc']]=dict(addresses=row['addresses'],proof_family='text_queue_producer',
            original_Entry_and_WriteCursor_aligned_in_EC80_ECA0_required=True,
            disjoint_saved_frame_original_opcodes_bank1_and_no_IRQ_required=True,
            all_game_callers_and_external_stack_writes_proved=False)
    assert len(domains)==8
    owner=next(f for f in functions if f['region']=='Controls' and f['name']=='DrawGlyphRows')
    body={pc:r for pc,r in code.items() if r['slot']==owner['slot'] and owner['offset']<=r['offset']<owner['end_offset']}
    pending=[(owner['address'],0)];seen=set();writers={}
    while pending:
        pc,delta=pending.pop()
        if (pc,delta) in seen:continue
        assert pc in body and 0<=delta<=5
        seen.add((pc,delta));r=body[pc];op=r['operation'];following=pc+len(bytes.fromhex(r['hex']))
        if op=='LD (HL),A':writers.setdefault(pc,set()).add(delta)
        elif op=='INC H':delta+=1
        elif re.match(r'(?:LD|INC|DEC|ADD|ADC|SBC|POP) (?:HL|H|L)(?:,|$)',op) or op in ('EXX','EX DE,HL','EX (SP),HL'):
            raise AssertionError(('Unknown address change',pc,op))
        assert not op.startswith(('CALL','RST'))
        if op=='RET':continue
        jump=re.fullmatch(r'(JP|JR) (?:(NZ|Z|NC|C|M|P|PE|PO),)?#([0-9A-F]{4})',op)
        if jump:
            pending.append((int(jump[3],16),delta))
            if jump[2] is None:continue
        else:assert not op.startswith(('JP ','JR ','DJNZ ')),(pc,op)
        pending.append((following,delta))
    assert {pc for pc,d in seen}==set(body) and len(writers)==12
    assert sorted(next(iter(d)) for d in writers.values())==sorted(list(range(6))*2)
    for pc,delta in writers.items():
        assert len(delta)==1
        domains[pc]=dict(range_end_exclusive=[0x5000,0x5700],proof_family='six_row_glyph_preserved_L_and_five_INC_H',
            initial_H_50_or_51_required=True,original_Entry_opcodes_bank1_and_no_IRQ_required=True,
            arbitrary_direct_HL_and_all_game_callers_proved=False)
    # Проверяем два известных подготовителя страницы назначения, а не предполагаем её по имени рисователя.
    caller_suffixes=[]
    for name,high in (('PrintTextGlyph',0x50),('DrawCounterNibble',0x51)):
        caller=next(f for f in functions if f['region']=='Controls' and f['name']==name)
        caller_body=[r for r in control['instructions'] if r['slot']==caller['slot'] and caller['offset']<=r['offset']<caller['end_offset']]
        start=[i for i,r in enumerate(caller_body) if r['operation']==f'LD H,#{high:02X}']
        assert len(start)==1
        suffix=caller_body[start[0]:];ops=[r['operation'] for r in suffix]
        if name=='PrintTextGlyph':
            assert ops==['LD H,#50','LD A,#F4','SRL B','ADD A,B','LD L,A','INC C','LD A,C','LD (#EFD6),A']
            assert suffix[-1]['address']+len(bytes.fromhex(suffix[-1]['hex']))==owner['address']
        else:
            assert ops==['LD H,#51','EXX','LD A,C','EXX','LD C,A','SRL A','LD L,A','INC C',f"CALL #{owner['address']:04X}",'EXX','RET']
        caller_suffixes.append(dict(source=caller['path'],initial_H=high,
            instructions=[dict(PC=r['address'],operation=r['operation']) for r in suffix]))
    # Перед освобождением элемента рассматриваем только собственный префикс выбора, не побочные эффекты вывода.
    owner=next(f for f in functions if f['region']=='Controls' and f['name']=='ConsumeTextQueue')
    consumer={pc:r for pc,r in code.items() if r['slot']==owner['slot'] and owner['offset']<=r['offset']<owner['end_offset']}
    loads=sorted(pc for pc,r in consumer.items() if r['operation']=='LD HL,#0000')
    assert loads[0]==owner['address'] and len(loads)>=2
    cursor_load=loads[1]
    assert cursor_load==0xECA9
    assert consumer[cursor_load]['operation']=='LD HL,#0000'
    clear=[s['pc'] for s in sites if s['path']==owner['path']]
    assert len(clear)==1 and consumer[clear[0]]['operation']=='LD (HL),#01'
    pending=[(cursor_load+3,c) for c in range(0xEC7E,0xECA0,2)];visited=set();addresses=set()
    while pending:
        pc,hl=pending.pop()
        if (pc,hl) in visited:continue
        assert pc in consumer
        visited.add((pc,hl));r=consumer[pc];op=r['operation'];following=pc+len(bytes.fromhex(r['hex']))
        if pc==clear[0]:addresses.add(hl);continue
        if op=='INC HL':hl=(hl+1)&65535
        elif op=='LD HL,#EC80':hl=0xEC80
        elif op=='RET':continue
        elif op.startswith('RET '):pass
        elif re.fullmatch(r'(JP|JR) (?:(NZ|Z|NC|C|M|P|PE|PO),)?#([0-9A-F]{4})',op):
            jump=re.fullmatch(r'(JP|JR) (?:(NZ|Z|NC|C|M|P|PE|PO),)?#([0-9A-F]{4})',op)
            pending.append((int(jump[3],16),hl))
            if jump[2] is None:continue
        else:assert op in ('LD A,(HL)','CP #02','OR A') or op.startswith('LD (#'),(pc,op)
        pending.append((following,hl))
    assert addresses==set(range(0xEC80,0xECA2,2))
    domains[clear[0]]=dict(addresses=sorted(addresses),proof_family='queue_consumer_selection_prefix',
        ReadCursor_aligned_in_EC7E_EC9E_at_each_queue_fetch_required=True,
        original_fetch_prefix_bank1_and_no_IRQ_required=True,
        child_print_scroll_effects_and_all_cursor_writer_invariants_proved=False)
    assert len(domains)==21
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_source_sha256=sha256((Path(__file__).parent/'InspectTemporaryModuleReferences.py').read_bytes()).hexdigest(),
        input_report_sha256={n:sha256(b).hexdigest() for n,b in blobs.items()},store_domains=domains,
        three_row_glyph_proof=glyph,queue_producer_proof=queue,
        glyph_row_writer_offsets={pc:next(iter(d)) for pc,d in writers.items()},
        glyph_row_CFG_states=len(seen),consumer_prefix_CFG_states=len(visited),
        known_glyph_preparing_caller_suffixes=caller_suffixes,
        consumer_slot_addresses=sorted(addresses),producer_stores=2,consumer_stores=1,
        three_row_glyph_stores=6,six_row_glyph_stores=12,
        own_prefix_and_selected_destination_conditions_only=True,
        CPU_executed=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    r=inspect()
    (ROOT/'Tools/Disasm/Reports/ControlsTextStoreDomainsInspection.json').write_text(
        json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Controls text: '+str(len(r['store_domains']))+' conditional store domains')
