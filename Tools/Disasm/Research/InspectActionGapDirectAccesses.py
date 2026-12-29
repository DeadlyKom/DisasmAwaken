"""Прямые обращения к исходному промежутку ACTION FF7F..FFDD во всех фазах.

Документация: ../../../Docs/UnclassifiedRanges.md#промежуток-action-между-шумовым-irq-и-временным-стеком
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckIntro import ROOT


def vector_arithmetic_SP_domain(flow, functions):
    """SP как числовой аккумулятор двух тел, до внешнего JP (IY)."""
    action={row['address']:row for phase in flow if phase['name']=='Action'
        for row in phase['instructions']}
    bodies={};all_rows=[]
    for name in ('ComputePatchedVector','MultiplySignedScaled'):
        owner=next(row for row in functions if row['region']=='Action' and row['name']==name)
        rows=sorted((row for row in action.values() if row['slot']==owner['slot']
            and owner['offset']<=row['offset']<owner['end_offset']),key=lambda row:row['offset'])
        cursor=owner['offset']
        for row in rows:
            assert row['offset']==cursor
            cursor+=len(bytes.fromhex(row['hex']))
            assert not re.match(r'^(?:CALL|RET|RST|PUSH|POP)\b|^EX \(SP\)',row['operation'])
        assert cursor==owner['end_offset']
        bodies[name]=dict(path=owner['path'],rows=rows)
        all_rows.extend(rows)
    addresses={row['address'] for row in all_rows}
    compute_addresses={row['address'] for row in bodies['ComputePatchedVector']['rows']}
    SP_sites=[row for row in bodies['ComputePatchedVector']['rows'] if row['operation']=='LD SP,HL']
    assert len(SP_sites)==6
    assert not any('SP' in row['operation'] for row in bodies['MultiplySignedScaled']['rows'])
    indirect=[]
    for row in all_rows:
        operation=row['operation']
        if operation not in ('JP (IX)','JP (IY)'):
            assert all(re.fullmatch(r'#[0-9A-F]{4}',operand)
                for operand in re.findall(r'\(([^)]+)\)',operation))
        branch=re.fullmatch(r'(?:JP|JR|DJNZ) (?:(?:[A-Z]+),)?#([0-9A-F]{4})',operation)
        if branch:assert int(branch[1],16) in addresses
        if operation.startswith(('JP (','JR (')):
            assert operation in ('JP (IX)','JP (IY)')
            indirect.append(row)
    multiplier=bodies['MultiplySignedScaled']['rows']
    assert all('IX' not in row['operation'] or row['operation']=='JP (IX)' for row in multiplier)
    assert not any(row['operation']=='JP (IY)' for row in multiplier)
    assert not any(row['operation']=='JP (IX)' for row in bodies['ComputePatchedVector']['rows'])
    continuations=[]
    for row in bodies['ComputePatchedVector']['rows']:
        match=re.fullmatch(r'LD IX,#([0-9A-F]{4})',row['operation'])
        if match and int(match[1],16)!=0:
            target=int(match[1],16);assert target in compute_addresses
            continuations.append(dict(PC=row['address'],target=target))
    assert len(continuations)==9
    assert {row['operation'] for row in indirect}=={'JP (IX)','JP (IY)'}
    return dict(bodies=bodies,numeric_SP_store_sites=SP_sites,numeric_SP_store_count=6,
        checked_instruction_count=len(all_rows),checked_bytes=sum(len(bytes.fromhex(row['hex'])) for row in all_rows),
        original_IX_continuation_setups=continuations,indirect_transfers=indirect,
        no_original_SP_based_RAM_access_before_external_continuation=True,
        all_data_memory_operands_in_both_bodies_are_absolute=True,
        SP_numeric_value_can_overlap_gap_without_dereferencing_it=True,
        assumptions=['normal ComputePatchedVector entry, original opcodes and immediate IX continuations',
            'multiplier returns through the IX set by its caller, no IRQ/NMI or external modification'],
        scope_ends_before_external_JP_IY_target=True,external_stack_restoration_not_proved=True,
        arithmetic_SP_values_or_all_other_stack_switches_proved=False,CPU_execution=False)


def face_coordinate_SP_domain(flow):
    """Три временных SP для чтения четырёх байтов выбранных экранных точек."""
    code={row['address']:row for phase in flow if phase['name']=='Action' for row in phase['instructions']}
    rows=[row for pc,row in sorted(code.items()) if 0xDFCC<=pc<0xDFE6]
    expected=['LD H,#8E','LD L,D','LD (#DFE4),SP','LD SP,HL','POP BC','EXX','POP BC',
        'EXX','LD L,E','LD SP,HL','POP DE','EXX','POP DE','EXX','LD L,A','LD SP,HL',
        'POP HL','EXX','POP HL','LD SP,#0000']
    assert [row['operation'] for row in rows]==expected
    assert rows[0]['address']==0xDFCC and rows[-1]['address']==0xDFE3
    for before,after in zip(rows,rows[1:]):
        assert before['address']+len(bytes.fromhex(before['hex']))==after['address']
    groups=((0xDFD3,(0xDFD4,0xDFD6)),(0xDFD9,(0xDFDA,0xDFDC)),(0xDFDF,(0xDFE0,0xDFE2)))
    all_reads=set();profiles=0;per_pop={pc:set() for _,pops in groups for pc in pops}
    for load,pops in groups:
        assert code[load]['operation']=='LD SP,HL'
        for index in range(256):
            sp=0x8E00+index
            for pc in pops:
                per_pop[pc].update((sp,sp+1));all_reads.update((sp,sp+1));sp+=2
            assert sp==0x8E00+index+4
            profiles+=1
    assert all_reads==set(range(0x8E00,0x8F03))
    assert not all_reads.intersection(range(0xFF7F,0xFFDE))
    return dict(original_instruction_rows=rows,SP_load_sites=[load for load,_ in groups],
        separable_byte_index_profiles=profiles,byte_read_events=profiles*4,
        combined_read_interval=[0x8E00,0x8F02],
        per_POP={f'{pc:04X}':dict(minimum=min(values),maximum=max(values),distinct_addresses=len(values))
            for pc,values in sorted(per_pop.items())},
        first_two_point_loads_preserve_main_H_8E=True,
        last_POP_HL_changes_H_after_last_working_SP_is_already_set=True,
        saved_CPU_SP_word_is_restored_at_DFE3=True,
        assumptions=['normal read-points sequence and original instructions',
            'SavedSP operand is not overwritten except by the original LD (DFE4),SP',
            'no IRQ/NMI or external register modification during coordinate reads'],
        arbitrary_byte_indices_included=True,alignment_or_point_count_not_assumed=True,
        original_CPU_stack_value_and_post_restore_accesses_proved=False,
        CPU_execution=False)


def inspect():
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    map_bytes=(reports/'SourceMap.json').read_bytes()
    # Полная область поиска включает открытый байт #FF7F и 94 исходных байта до PolygonScratch.
    spans=[row for row in json.loads(map_bytes) if row['slot']==17
           and row['offset']<0x9FDE and row['offset']+row['length']>0x9F7F]
    assert [(row['offset'],row['length'],row['kind'],row['path']) for row in spans]==[
        (0x9F7F,1,'unclassified','Source/Resources/17_ACTION/Unclassified9F7F_9F80.bin'),
        (0x9F80,94,'binary_resource','Source/Action/Resources/InitialVertexDecrementLow.bin')]
    assert spans[1]['format']=='INITIAL_ACTION_VERTEX_DECREMENT'
    # Сверка каждого фрагмента по его смещению и всей последовательности с оригинальным TRD.
    position=entries[17]['offset']+0x9F7F
    physical=disk[position:position+95]
    fragments=[]
    for span in spans:
        raw=(ROOT/span['path']).read_bytes()
        begin=span['offset']-0x9F7F
        assert raw==physical[begin:begin+span['length']] and sha256(raw).hexdigest()==span['sha256']
        fragments.append(raw)
    assert physical==bytes(95)==b''.join(fragments)
    flow_bytes=(reports/'ControlFlow.json').read_bytes();flow=json.loads(flow_bytes)
    target=set(range(0xFF7F,0xFFDE))
    absolute=re.compile(r'LD (?:(A|BC|DE|HL|SP|IX|IY),\(#([0-9A-F]{4})\)|\(#([0-9A-F]{4})\),(A|BC|DE|HL|SP|IX|IY))')
    immediate=re.compile(r'LD (HL|DE|BC|SP|IX|IY),#([0-9A-F]{4})')
    hits=[];literals=[];checked=0;absolute_count=0
    for phase in flow:
        for row in phase['instructions']:
            raw=bytes.fromhex(row['hex'])
            position=entries[row['slot']]['offset']+row['offset']
            assert disk[position:position+len(raw)]==raw
            checked+=1
            match=absolute.fullmatch(row['operation'])
            raw_absolute=(raw[0] in (0x22,0x2A,0x32,0x3A) or raw[:2] in (
                b'\xdd\x22',b'\xdd\x2a',b'\xfd\x22',b'\xfd\x2a',
                b'\xed\x43',b'\xed\x4b',b'\xed\x53',b'\xed\x5b',
                b'\xed\x63',b'\xed\x6b',b'\xed\x73',b'\xed\x7b'))
            assert bool(match)==raw_absolute
            if match:
                absolute_count+=1
                register=match[1] or match[4];address=int(match[2] or match[3],16)
                width=1 if register=='A' else 2
                touched=[(address+byte)&65535 for byte in range(width)]
                if target.intersection(touched):
                    hits.append(dict(region=phase['name'],instruction=row,addresses=touched))
            literal=immediate.fullmatch(row['operation'])
            if literal and (int(literal[2],16) in target or ((int(literal[2],16)+1)&65535) in target):
                literals.append(dict(region=phase['name'],instruction=row))
    assert checked==50959 and hits==[]
    assert {(row['region'],row['instruction']['address']) for row in literals}=={
        ('Music',0xE310),('Action',0x6768),('Action',0x6C7E),('Action',0x734C),
        ('Action',0x736A),('Action',0x7388),('Action',0xE7B2)}
    music={row['address']:row for phase in flow if phase['name']=='Music' for row in phase['instructions']}
    expected={0xE310:'LD DE,#FFBF',0xE313:'LD BC,#FFFD',0xE316:'LD HL,#DC00',
        0xE319:'OUT (C),L',0xE31B:'LD B,E',0xE31C:'OUTI',0xE31E:'LD B,D',0xE31F:'OUT (C),L'}
    for pc,operation in expected.items():assert music[pc]['operation']==operation
    functions_bytes=(reports/'Functions.json').read_bytes()
    numeric_SP=vector_arithmetic_SP_domain(flow,json.loads(functions_bytes))
    face_SP=face_coordinate_SP_domain(flow)
    result=dict(passed=True,source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        source_map_sha256=sha256(map_bytes).hexdigest(),resource_spans=spans,resource_sha256=sha256(physical).hexdigest(),
        slot=17,file_offset=0x9F7F,length=95,loaded_address_interval=[0xFF7F,0xFFDD],
        instructions_physically_checked=checked,absolute_LD_positions_checked=absolute_count,
        absolute_access_overlaps=hits,word_predecessor_and_16bit_wrap_checked=True,
        immediate_pair_references=literals,music_port_setup=[music[pc] for pc in sorted(expected)],
        functions_sha256=sha256(functions_bytes).hexdigest(),vector_arithmetic_SP_domain=numeric_SP,
        face_coordinate_SP_domain=face_SP,
        music_FFBF_is_port_high_byte_pair=True,
        all_indirect_block_stack_generated_code_or_unknown_phases_exhausted=False,
        gap_unused_or_historical_role_proved=False,CPU_execution=False,assembly_executed=False,native_execution=False)
    (reports/'ActionGapDirectAccessesInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,instructions=checked,absolute_positions=absolute_count,
        overlaps=len(hits),immediate_pairs=len(literals))))


if __name__=='__main__':
    inspect()
