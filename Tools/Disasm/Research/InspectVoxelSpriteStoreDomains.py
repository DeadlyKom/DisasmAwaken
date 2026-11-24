"""Условные диапазоны всех обычных косвенных писателей спрайта Voxel.

Документация: ../../../Docs/VoxelSpriteClipBounds.md#адреса-всех-косвенных-писателей-voxel
"""
from hashlib import sha256
import json
from pathlib import Path
import re
from CheckIntro import ROOT
from InspectVoxelSpriteRowEntries import inspect as row_entries
from InspectInterfaceFlagAccessors import memory_store_kind
from InspectActionIndexedStoreInventory import destination


def inspect():
    rows=row_entries()
    flow_path=ROOT/'Tools/Disasm/Reports/ControlFlow.json'
    flow=json.loads(flow_path.read_bytes())
    code={r['address']:r for g in flow if g['name']=='Voxel' for r in g['instructions']}
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==rows['original_disk_sha256']==manifest['sha256']
    entries={r['slot']:r for r in manifest['entries']}
    for r in code.values():
        raw=bytes.fromhex(r['hex']);offset=entries[r['slot']]['offset']+r['offset']
        assert disk[offset:offset+len(raw)]==raw
    stores={pc:r for pc,r in code.items() if memory_store_kind(bytes.fromhex(r['hex']))=='indirect_data'
            and destination(bytes.fromhex(r['hex'])) is None}
    pixel={pc for pc,r in stores.items() if r['operation']=='LD (BC),A'}
    masks={pc for pc,r in stores.items() if r['operation'] in ('LD (HL),#00','LD (HL),#F0')}
    assert len(pixel)==256 and len(masks)==2 and set(stores)==pixel|masks
    targets={r[k] for r in rows['targets'] for k in ('even_entry','odd_entry')}
    body={pc:r for pc,r in code.items() if 0xEE73<=pc<0xEE7A or 0xEE7A<=pc<0xF931}
    assert code[0xEE77]['operation']=='JP #0000'
    pending=[(pc,False) for pc in targets];visited=set();dest_mutations=set();seen_stores=set()
    while pending:
        pc,active=pending.pop()
        if (pc,active) in visited:continue
        assert pc in body,(hex(pc),active)
        visited.add((pc,active));r=body[pc];op=r['operation'];following=pc+len(bytes.fromhex(r['hex']))
        if pc in pixel:
            assert active,(hex(pc),'BC does not belong to destination set')
            seen_stores.add(pc)
        if op=='EXX':active=not active
        elif re.match(r'(?:LD|INC|DEC|ADD|ADC|SBC|RLC|RRC|RL|RR|SLA|SRA|SRL|SLL) (?:BC|B|C)(?:,|$)',op) or re.fullmatch(r'(?:SET|RES) [0-7],(?:B|C)',op):
            if active:
                assert op in ('INC C','SET 5,C','SET 6,C','RES 5,C','RES 6,C','LD C,A','INC B'),(pc,op)
                dest_mutations.add((pc,op))
        assert not op.startswith(('CALL','RST'))
        assert op not in ('POP BC','EX (SP),HL')
        if op=='RET':continue
        if pc==0xEE77:
            assert not active
            pending.extend((target,active) for target in targets);continue
        jump=re.fullmatch(r'(JP|JR) (?:(NZ|Z|NC|C|M|P|PE|PO),)?#([0-9A-F]{4})',op)
        if jump:
            pending.append((int(jump[3],16),active))
            if jump[2] is None:continue
        else:assert not op.startswith(('JP ','JR ','DJNZ ')),(pc,op)
        pending.append((following,active))
    assert seen_stores==pixel
    assert {pc for pc,active in visited}==set(body)
    tail=next(pc for pc,r in body.items() if r['operation']=='LD A,IYL')
    pc=tail;ops=[]
    for _ in range(6):
        r=body[pc];ops.append(r['operation']);pc+=len(bytes.fromhex(r['hex']))
    assert ops[:4]==['LD A,IYL','ADD A,#80','LD C,A','LD IYL,A']
    assert ops[4]==f'JR NC,#{pc:04X}' and ops[5]=='INC B'
    assert [(r['operation']) for r in body.values() if re.match(r'(?:LD|INC|DEC) IYL(?:,|$)',r['operation'])]==['LD IYL,A']
    assert [(r['operation']) for r in body.values() if re.match(r'(?:LD|INC|DEC) IXH(?:,|$)',r['operation'])]==['DEC IXH']
    restore=max(masks);pc=restore-7;ops=[]
    while pc<restore:
        r=body[pc];ops.append(r['operation']);pc+=len(bytes.fromhex(r['hex']))
    assert ops==['LD HL,#0000','INC HL','INC HL','INC HL','INC HL']
    # Все адреса четырёх подстрок допустимого окна, без обращения к данным ресурса.
    addresses=set();row_steps=0
    for y in range(24):
        for column in range(32):
            base=0x8000+128*y+column
            for sub in range(4):
                address=(base&0xFF9F)|(sub<<5)
                assert address==0x8000+128*y+32*sub+column
                addresses.add(address)
            if y<23:
                low=(base&255)+128
                following=((base>>8)+int(low>255))*256+(low&255)
                assert following==0x8000+128*(y+1)+column
                row_steps+=1
    assert addresses==set(range(0x8000,0x8C00)) and row_steps==736
    mask_addresses=sorted(r['mask_operand'] for r in rows['targets'])
    assert len(mask_addresses)==32
    domains={pc:dict(range_end_exclusive=[0x8000,0x8C00],destination_pair='BC',
        valid_ClipSprite_visible_context_and_original_code_required=True,
        initial_destination_B_IYL_from_visible_y_and_pair_column_required=True,
        IXH_visible_height_between_1_and_24_minus_y_required=True,
        no_IRQ_or_unregistered_opcode_changes_required=True,arbitrary_RasterizeSprite_entry_covered=False)
        for pc in pixel}
    domains.update({pc:dict(addresses=mask_addresses,
        original_RowEntry_and_FirstPair_preparation_required=True,
        no_IRQ_or_unregistered_opcode_changes_required=True,arbitrary_HL_or_saved_operand_covered=False)
        for pc in masks})
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        row_entry_checker_sha256=sha256((Path(__file__).parent/'InspectVoxelSpriteRowEntries.py').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_path.read_bytes()).hexdigest(),checked_Voxel_instructions=len(code),
        pixel_writer_sites=256,mask_writer_sites=2,store_domains=domains,
        EXX_control_flow_states=len(visited),pixel_writes_use_destination_register_set=True,
        all_original_body_instructions_reached_by_abstract_CFG=True,
        destination_row_update_original_prefix_checked=True,
        IXH_only_decremented_and_IYL_only_row_advanced=True,
        destination_register_mutations=[dict(PC=pc,operation=op) for pc,op in sorted(dest_mutations)],
        visible_pixel_addresses=len(addresses),visible_row_increment_cases=row_steps,
        valid_RowEntry_targets=len(targets),mask_addresses=mask_addresses,
        valid_visible_clip_context_assumed_not_globally_proved=True,
        all_input_geometry_or_generated_code_states_exhausted=False,
        CPU_executed=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    r=inspect()
    (ROOT/'Tools/Disasm/Reports/VoxelSpriteStoreDomainsInspection.json').write_text(
        json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:r[k] for k in ('pixel_writer_sites','mask_writer_sites','EXX_control_flow_states')}))
