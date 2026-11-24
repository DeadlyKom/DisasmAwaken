"""Адресные обращения к двум байтам заголовка, без подмены анализа косвенных адресов.

Документация: ../../../Docs/ActionRenderHeaderPhysicalData.md#явные-адресные-обращения
"""
from collections import Counter
from hashlib import sha256
import json
import re
from pathlib import Path
from CheckIntro import ROOT
from StationLegacyReturnPublication import inspect_delta


def absolute_operand(raw):
    """Возвращает вид обращения, адрес и ширину при явно закодированном nn."""
    cursor=0
    while cursor<len(raw) and raw[cursor] in (0xDD,0xFD):cursor+=1
    if cursor>=len(raw):return None
    op=raw[cursor]
    if op==0xED:
        if cursor+3>=len(raw):return None
        sub=raw[cursor+1]
        mode='read' if sub in (0x4B,0x5B,0x6B,0x7B) else 'write' if sub in (0x43,0x53,0x63,0x73) else None
        if mode is None:return None
        return mode,int.from_bytes(raw[cursor+2:cursor+4],'little'),2
    modes={0x3A:('read',1),0x32:('write',1),0x2A:('read',2),0x22:('write',2),
           0x01:('immediate_word',0),0x11:('immediate_word',0),0x21:('immediate_word',0),0x31:('immediate_word',0)}
    if op not in modes or cursor+2>=len(raw):return None
    mode,width=modes[op]
    return mode,int.from_bytes(raw[cursor+1:cursor+3],'little'),width


def inspect():
    controls=(('3a8d9b',('read',0x9B8D,1)),('2a8c9b',('read',0x9B8C,2)),
        ('228e9b',('write',0x9B8E,2)),('fd2a8d9b',('read',0x9B8D,2)),
        ('dd228c9b',('write',0x9B8C,2)),('ed4b8d9b',('read',0x9B8D,2)),
        ('ed738e9b',('write',0x9B8E,2)),('fd218d9b',('immediate_word',0x9B8D,0)),
        ('c38d9b',None),('7e',None),('dd7e00',None),('edb0',None))
    for encoded,wanted in controls:assert absolute_operand(bytes.fromhex(encoded))==wanted
    folder=ROOT/'Tools/Disasm/Reports'
    inputs={name:(folder/name).read_bytes() for name in ('ControlFlow.json','Functions.json')}
    flow=json.loads(inputs['ControlFlow.json']);functions=json.loads(inputs['Functions.json'])
    # Проверка точной публикации двух исходных RET, произвольное изменение реестров новым числом не принимается.
    publication=inspect_delta()
    assert publication['previous_full_registries_reconstructed_byte_identically']
    assert publication['only_added_two_Station_RET_rows_and_analysis_roots']
    assert publication['control_flow_sha256']==sha256(inputs['ControlFlow.json']).hexdigest()
    assert publication['functions_sha256']==sha256(inputs['Functions.json']).hexdigest()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    rows=[];checked=Counter()
    for group in flow:
        for row in group['instructions']:
            raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)]==raw
            checked[group['name']]+=1
            decoded=absolute_operand(raw)
            if decoded is None:continue
            mode,address,width=decoded
            touched=[value for value in (0x9B8D,0x9B8E) if value in range(address,address+width)]
            if mode=='immediate_word':
                if address not in (0x9B8C,0x9B8D,0x9B8E):continue
            elif not touched:continue
            owners=[f for f in functions if f['region']==group['name'] and f['slot']==row['slot']
                    and f['offset']<=row['offset']<f['end_offset']]
            assert len(owners)==1,(group['name'],row)
            rows.append(dict(region=group['name'],PC=row['address'],slot=row['slot'],file_offset=row['offset'],
                hex=row['hex'],operation=row['operation'],source=owners[0]['path'],mode=mode,
                encoded_address=address,width=width,touched_header_addresses=touched,
                source_header_alias_used=group['name'] in ('Action','ThreeD'),runtime_preparation_context_required=True))
    # Проверяем конкретные продолжения четырёх загрузок адреса, без обобщения на иные указатели.
    pointer_paths=[]
    source_hashes={}
    for phase in ('Action','ThreeD'):
        instructions={r['address']:r for g in flow if g['name']==phase for r in g['instructions']}
        initial=((0xC99B,'LD HL,#9B8D'),(0xC99E,'BIT 0,(HL)'),(0xC9A0,'JR Z,#C9CF'))
        for pc,op in initial:assert instructions[pc]['operation']==op
        # До замены H обе ветви содержат только одно чтение старого указателя.
        short=[r for pc,r in sorted(instructions.items()) if 0xC9A2<=pc<=0xC9A8]
        general=[r for pc,r in sorted(instructions.items()) if 0xC9CF<=pc<=0xC9D2]
        assert [r['operation'] for r in short]==['LD A,(#9B13)','LD B,A','ADD A,#40','LD H,#99']
        assert [r['operation'] for r in general]==['LD A,(#9B12)','LD H,#99']
        compose=[r for pc,r in sorted(instructions.items()) if 0xCB23<=pc<0xCEE3]
        assert len(compose)==527
        iy=[r for r in compose if re.search(r'IY',r['operation'])]
        assert iy[0]['address']==0xCB25 and iy[0]['operation']=='LD IY,#9B8D'
        assert len(iy)==9 and all(r['operation']=='BIT 0,(IY+#00)' for r in iy[1:])
        for r in compose:
            op=r['operation']
            assert not op.startswith(('CALL','RST','JP ('))
            if op.startswith(('JP ','JR ')):
                target=re.search(r'#([0-9A-F]{4})$',op)
                assert target and 0xCB23<=int(target[1],16)<0xCEE3
        pointer_paths.append(dict(region=phase,HL_load=0xC99B,HL_bit0_read=0xC99E,
            HL_high_byte_replaced_on_short_path=0xC9A8,
            HL_high_byte_replaced_on_general_path=0xC9D2,
            IY_load=0xCB25,IY_bit0_reads=[r['address'] for r in iy[1:]],
            composition_instructions=len(compose),IY_preserved_after_load_in_entire_composition=True,
            composition_has_no_calls_or_external_jumps=True))
        for name in ('BuildRenderCoefficients','ComposeRenderMatrix'):
            name=f'Source/{phase}/{name}.asm'
            source_hashes[name]=sha256((ROOT/name).read_bytes()).hexdigest()
    assert sum(checked.values())==50959
    assert len(rows)==12
    assert Counter(r['region'] for r in rows)=={'Action':9,'ThreeD':3}
    assert Counter(r['mode'] for r in rows)=={'immediate_word':4,'read':4,'write':4}
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        input_report_sha256={p:sha256(b).hexdigest() for p,b in inputs.items()},
        legacy_return_publication=publication,
        checked_instructions_by_phase=dict(checked),checked_instructions=sum(checked.values()),
        pointer_consumers=pointer_paths,pointer_consumer_source_sha256=source_hashes,
        known_pointer_bit0_tests=18,known_pointer_other_memory_instructions_before_replacement=0,
        decoder_controls=len(controls),sites=len(rows),counts_by_mode=dict(Counter(r['mode'] for r in rows)),
        counts_by_phase=dict(Counter(r['region'] for r in rows)),accesses=rows,
        explicit_memory_operands_and_immediate_words_only=True,
        immediate_word_is_not_memory_access_proof=True,preceding_word_overlap_included=True,
        modified_operands_and_indirect_block_stack_generated_accesses_exhausted=False,
        unrelated_phase_address_match_is_not_header_identity=True,
        upper_mode_bits_globally_unused_proved=False,CPU_execution=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    r=inspect()
    (ROOT/'Tools/Disasm/Reports/RenderHeaderAbsoluteAccessesInspection.json').write_text(
        json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:r[k] for k in ('checked_instructions','sites','counts_by_mode','counts_by_phase')}))
    for a in r['accesses']:print(a['region'],hex(a['PC']),a['operation'],a['source'])
