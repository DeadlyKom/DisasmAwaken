"""Диапазон классов известных индексированных писателей, без исключения косвенных записей.

Документация: ../../../Docs/ControlsObjectProjection.md#известные-писатели-классов-и-псевдонимы-mmask
"""
from hashlib import sha256
import json
import re
from pathlib import Path

from CheckIntro import ROOT
from CheckActionNoiseExit import ROM48, ROM128, flat_action
from CheckActionNoiseIrqAddressDomain import check_rom, target_accesses


WRITERS={0x6127:'LD (IY+#12),#11',0x61DE:'LD (IY+#12),#14',
         0x64A9:'LD (IY+#12),#13',0x65A8:'LD (IX+#12),#00',
         0x7915:'LD (IY+#12),#12',0x7A67:'LD (IX+#12),#00',
         0x7BDB:'LD (IX+#12),C',0xE8FA:'LD (IY+#12),#09',0xF46E:'LD (IY+#12),#03'}
REGIONS={'Action','ActionBoot','Controls','ThreeD','Voxel'}


def indexed_immediate_mutations(code,writers,registry):
    """Все восемь непосредственных операндов класса, новые изменяемые значения требуют отдельного договора."""
    result=[]
    for pc,op in sorted(writers.items()):
        if op.endswith(',C'):continue
        operand=pc+len(bytes.fromhex(code[pc]['hex']))-1
        bank=5 if pc<0x8000 else 0
        mutations=[row for row in registry if row.get('target_region',row['region'])=='Action'
                   and row['target']<=operand<row['target']+row['size']]
        assert all(row['target_bank']==bank for row in mutations)
        result.append(dict(instruction=pc,operand=operand,target_bank=bank,
                           registered_writers=sorted(row['writer'] for row in mutations)))
    assert len(result)==8
    assert {row['instruction'] for row in result if row['registered_writers']}=={0x7A67}, 'Новый изменяемый операнд ClassCode'
    return result


def alternate_class_operand_domain(code,registry):
    """Исходный ноль и оба значения штатного изменяемого операнда класса SpawnAlternate."""
    assert code[0x7A67]['operation']=='LD (IX+#12),#00'
    mutations=[row for row in registry if row.get('target_region',row['region'])=='Action'
               and row['target']<=0x7A6A<row['target']+row['size']]
    assert len(mutations)==1
    mutation=mutations[0]
    assert (mutation['writer'],mutation['target'],mutation['target_instruction'],mutation['size'],
            mutation['writer_bank'],mutation['target_bank'])==(0x79C9,0x7A6A,0x7A67,1,5,5)
    assert code[0x79B7]['operation']=='LD A,R' and code[0x79B9]['operation']=='RRA'
    assert [code[pc]['operation'] for pc in (0x79BA,0x79BC,0x79BE,0x79C0)]==[
        'LD A,#20','JR C,#79C0','LD A,#00','LD (#79DE),A']
    # Промежуточные LD сохраняют Carry, тот же бит выбирает класс 6 либо 0.
    pending=[(0x79C3,None)];seen=set();values={0};visited=set()
    while pending:
        pc,a=state=pending.pop()
        if state in seen:continue
        seen.add(state);visited.add(pc)
        row=code[pc];op=row['operation'];following=pc+len(bytes.fromhex(row['hex']))
        if match:=re.fullmatch(r'LD A,#([0-9A-F]{2})',op):
            pending.append((following,int(match[1],16)))
        elif match:=re.fullmatch(r'JR C,#([0-9A-F]{4})',op):
            pending.extend(((following,a),(int(match[1],16),a)))
        else:
            assert pc==0x79C9 and op=='LD (#7A6A),A' and a is not None
            values.add(a)
    assert values=={0,6} and visited=={0x79C3,0x79C5,0x79C7,0x79C9}
    return dict(instruction=0x7A67,operand=0x7A6A,original_value=0,
                registered_operand_writer=0x79C9,selector_entry=0x79C3,
                possible_values=sorted(values),both_carry_outcomes_followed=True,
                shared_R_bit_also_selects_model_bias=True,
                original_code_and_registered_operand_writes_required=True,
                unregistered_writers_or_other_loaded_contexts_exhausted=False)


def selection_domain(code):
    pending=[(0x7B8E,None)];seen=set();values=set()
    neutral={'SUB H','XOR A','NEG','LD A,H','NOP','POP DE','LD A,C','LD A,(#9B82)','OR A'}
    while pending:
        pc,c=pending.pop()
        if (pc,c) in seen:continue
        seen.add((pc,c))
        if pc==0x7BDB:
            assert c is not None;values.add(c);continue
        row=code[pc];op=row['operation'];following=pc+len(bytes.fromhex(row['hex']))
        if op=='RET':continue
        if match:=re.fullmatch(r'LD C,#([0-9A-F]{2})',op):
            c=int(match[1],16)
        elif match:=re.fullmatch(r'JR (?:C|NZ|Z),#([0-9A-F]{4})',op):
            pending.append((int(match[1],16),c))
        else:
            assert op in neutral or re.fullmatch(r'CP #[0-9A-F]{2}',op),(pc,op)
        pending.append((following,c))
    assert values==set(range(9))
    return dict(entry=0x7B8E,store=0x7BDB,possible_C_values=sorted(values),abstract_states=len(seen),
                all_conditional_outcomes_followed=True,comparison_operand_values_unrestricted=True)


def child_DE_writer(code):
    """Линейная серия после выбора слота, DE изначально указывает начало выровненной записи."""
    pc=0xEA97;offset=0;value=None;writes=[];copies=[]
    bases=[0xA100+64*index for index in range(25)]
    while pc<0xEAD6:
        row=code[pc];op=row['operation']
        if op=='LDI':
            copies.append(dict(pc=pc,record_offset=offset));offset+=1
        elif op=='INC E':
            # Для всех 25 исходных слотов младший байт DE здесь не оборачивается.
            assert all((base & 255)+offset<255 for base in bases)
            offset+=1
        elif match:=re.fullmatch(r'LD A,#([0-9A-F]{2})',op):
            value=int(match[1],16)
        elif op in ('LD A,R','LD A,(BC)'):value=None
        elif op=='XOR A':value=0
        elif match:=re.fullmatch(r'(AND|OR) #([0-9A-F]{2})',op):
            if value is not None:
                mask=int(match[2],16);value=value & mask if match[1]=='AND' else value | mask
        elif op=='LD (DE),A':writes.append(dict(pc=pc,record_offset=offset,constant_value=value))
        else:assert op in ('LD C,A','LD B,#00','INC BC'),(pc,op)
        pc+=len(bytes.fromhex(row['hex']))
    assert pc==0xEAD6 and [row['record_offset'] for row in copies]==list(range(6))
    assert [row['record_offset'] for row in writes]==[6,10,12,13,14,16,18,19,20,21,22]
    assert writes[6]==dict(pc=0xEACA,record_offset=0x12,constant_value=0x10)
    assert writes[0]['constant_value']==0xB8
    model_targets={base+6 for base in bases}
    for row in writes:
        row['possible_destinations']=[base+row['record_offset'] for base in bases]
        hits=sorted(model_targets.intersection(row['possible_destinations']))
        assert bool(hits)==(row['record_offset']==6)
        row['ModelOffset_targets_intersected']=hits
    return dict(entry=0xEA97,stop=pc,aligned_game_slots_checked=25,
                copied_component_bytes=copies,following_pointer_writes=writes,
                ClassCode_writer=0xEACA,ClassCode_value=0x10,
                ModelOffset_writer=writes[0]['pc'],ModelOffset_value=0xB8,
                complete_initialization_pointer_store_count=11,
                source_bytes_and_R_not_required_for_class_value=True,
                initial_DE_must_be_aligned_object_slot=True,unchanged_code_and_no_IRQ_required=True)


def component_copy_domains(code):
    """Точное назначение двух линейных серий LDI, при входе через их исходные подготовители."""
    definitions=(
        (0x6A6E,0x6A86,['LD HL,#9B6F','LD DE,#9B1E']+['LDI']*9,
         list(range(9)),'ActionTransformWorkVector'),
        (0x6BFF,0x6C19,['PUSH IY','POP HL','LD DE,#9B1E']+
         ['LDI']*3+['INC HL']+['LDI']*3+['INC HL']+['LDI']*3,
         [0,1,2,4,5,6,8,9,10],'input_IY'),
    )
    result=[]
    class_addresses={0xA112+64*index for index in range(26)}
    for start,stop,operations,expected_offsets,source_name in definitions:
        pc=start;destination=None;source_offset=0;source_offsets=[];writes=[]
        for operation in operations:
            row=code[pc];assert row['operation']==operation,(pc,row['operation'],operation)
            if operation=='LD DE,#9B1E':destination=0x9B1E
            elif operation=='LDI':
                assert destination is not None
                writes.append(dict(pc=pc,address=destination))
                source_offsets.append(source_offset)
                destination=(destination+1)&65535;source_offset+=1
            elif operation=='INC HL':source_offset+=1
            pc+=len(bytes.fromhex(row['hex']))
        assert pc==stop and source_offsets==expected_offsets
        assert [row['address'] for row in writes]==list(range(0x9B1E,0x9B27))
        assert not class_addresses.intersection(row['address'] for row in writes)
        result.append(dict(entry=start,stop=stop,source=source_name,source_byte_offsets=source_offsets,
                           writes=writes,ClassCode_addresses_intersected=[],
                           BC_input_not_required_for_LDI_count=True,
                           entry_through_initializer_required=True,unchanged_code_and_no_IRQ_required=True))
    return result


def fixed_block_domains(codes):
    """Фиксированные назначения, включая последовательные LDIR с продолжающимся DE."""
    spans={
        'ActionBoot':((0x600E,0x6017),(0x601F,0x6036),(0x6039,0x6042),
                      (0x4204,0x420C),(0x4219,0x4221),(0x423A,0x4242),
                      (0x4248,0x4250),(0x4284,0x428C),(0x42AB,0x42B3)),
        'Action':((0x606D,0x607A),(0x71B4,0x71BD),(0x71C0,0x71C8),
                  (0x4218,0x4220),(0x4223,0x422B),(0x4238,0x4240),(0xA836,0xA83E)),
        'Controls':((0xDC9E,0xDCA6),(0x401C,0x4024),(0xDCE6,0xDCEF),
                    (0xDD03,0xDD0B),(0xDD0E,0xDD17),(0x420E,0x4216),
                    (0x4223,0x422B),(0xDDA7,0xDDAF)),
    }
    aliases={base+64*index for base in (0xA112,0xE112) for index in range(26)}
    output=[]
    for region,ranges in spans.items():
        for start,stop in ranges:
            pc=start;de=None;bc=None
            while pc<stop:
                row=codes[region][pc];op=row['operation']
                if match:=re.fullmatch(r'LD (DE|BC),#([0-9A-F]{4})',op):
                    if match[1]=='DE':de=int(match[2],16)
                    else:bc=int(match[2],16)
                elif op=='LDIR':
                    assert de is not None and bc is not None
                    count=bc or 65536
                    touched=[address for address in aliases if (address-de)&65535<count]
                    assert not touched,(region,pc,de,count,touched)
                    output.append(dict(region=region,pc=pc,initializer=start,destination=de,
                        bytes=count,end_exclusive=(de+count)&65535,ClassCode_aliases_intersected=[]))
                    de=(de+count)&65535;bc=0
                else:
                    assert op in ('PUSH DE','LD (HL),L','LD (HL),#38','LD (HL),#07',
                                  'LD A,R','LD L,A','LD H,#05'),(region,pc,op)
                pc+=len(bytes.fromhex(row['hex']))
            assert pc==stop
    assert len(output)==26
    return output


def object_copy_direct_entries(flow,disk,entries):
    """Прямые входы в CopyObjectData, числовой станционный псевдоним учитывается отдельно.

    Документация: ../../../Docs/ActionObjectCopy.md#прямые-входы-в-копировщик
    """
    calls=[];internal=[];other_contexts=[]
    for group in flow:
        for row in group['instructions']:
            match=re.fullmatch(r'(CALL|JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]+)',row['operation'])
            if not match or not 0xAAE2<=int(match[3],16)<0xAB1B:continue
            raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)]==raw
            item=dict(region=group['name'],pc=row['address'],operation=row['operation'],
                      target=int(match[3],16),slot=row['slot'],source_offset=row['offset'])
            if group['name']=='Action' and 0xAAE2<=row['address']<0xAB1B:
                internal.append(item)
            elif group['name'] in REGIONS:
                calls.append(item)
            else:other_contexts.append(item)
    assert {(r['region'],r['pc'],r['target'],r['operation']) for r in calls}=={
        ('Action',0xD5CD,0xAAE2,'CALL #AAE2'),('ThreeD',0xD5CD,0xAAE2,'CALL #AAE2')}, \
        'Изменился набор прямых входов в CopyObjectData'
    assert len(calls)==2 and len(internal)==4
    assert len(other_contexts)==1 and other_contexts[0]['region']=='Station'
    assert (other_contexts[0]['pc'],other_contexts[0]['target'])==(0xAB5D,0xAB16)
    # Проверка подготовки L, обе версии передают полный байт без маски чётности.
    for region in ('Action','ThreeD'):
        code={r['address']:r for g in flow if g['name']==region for r in g['instructions']}
        assert [code[pc]['operation'] for pc in (0xD5C9,0xD5CC,0xD5CD)]==[
            'LD A,(#9B8E)','LD L,A','CALL #AAE2']
        for pc in (0xD5C9,0xD5CC):
            row=code[pc];raw=bytes.fromhex(row['hex'])
            offset=entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)]==raw
    return dict(direct_entries=calls,internal_branches=internal,
                same_numeric_targets_in_other_contexts=other_contexts,
                original_ModelByteOffset_address=0x9B8E,index_passed_without_parity_mask=True,
                direct_mid_procedure_entries_found=False,
                registered_instructions_only=True,indirect_or_generated_entries_exhausted=False,
                global_caller_index_invariant_proved=False,assembly_executed=False)


def object_copy_domains(code,disk,entries):
    """Девять позиций копирования, только исходные чётные указатели и неизменный банк 4."""
    expected='''LD H,#9E|LD A,(HL)|INC L|LD H,(HL)|LD L,A|LD A,#14|CALL #AB1B|LD DE,#9F1C|LDI|LDI|LD A,(HL)|OR A|JR Z,#AB03|LDI|LDI|LDI|LDI|JP #AAF4|LDI|LD A,(HL)|AND #0F|JR Z,#AB13|INC A|LD C,A|LD B,#00|LDIR|JP #AB05|LDI|LD A,#10|CALL #AB1B|RET'''.split('|')
    rows=[row for pc,row in sorted(code.items()) if 0xAAE2<=pc<0xAB1B]
    assert [row['operation'] for row in rows]==expected
    selector=[row['operation'] for pc,row in sorted(code.items()) if 0xAB1B<=pc<0xAB23]
    assert selector==['PUSH BC','LD BC,#7FFD','OUT (C),A','POP BC','RET']
    source=disk[entries[17]['offset']:entries[17]['offset']+entries[17]['length']]
    objects=disk[entries[24]['offset']:entries[24]['offset']+entries[24]['length']]
    aliases={base+64*index for base in (0xA112,0xE112) for index in range(26)}
    sites={pc:set() for pc in (0xAAF0,0xAAF2,0xAAF8,0xAAFA,0xAAFC,0xAAFE,0xAB03,0xAB0E,0xAB13)}
    profiles=[]
    for index in range(0,256,2):
        pointer=int.from_bytes(source[0x3E00+index:0x3E02+index],'little')
        assert 0xC000<=pointer<0xC000+len(objects)
        position=pointer-0xC000;begin=position;destination=0x9F1C
        def copy(pc,count):
            nonlocal position,destination
            assert position+count<=len(objects)
            addresses=set(range(destination,destination+count))
            assert not addresses.intersection(aliases)
            sites[pc].update(addresses);position+=count;destination+=count
        copy(0xAAF0,1);copy(0xAAF2,1)
        while objects[position]:
            for pc in (0xAAF8,0xAAFA,0xAAFC,0xAAFE):copy(pc,1)
        copy(0xAB03,1)
        while objects[position]&15:copy(0xAB0E,1+(objects[position]&15))
        copy(0xAB13,1)
        profiles.append(dict(index=index,pointer=pointer,bytes=position-begin,end_exclusive=destination))
    assert len({row['pointer'] for row in profiles})==95
    assert max(row['bytes'] for row in profiles)==238
    assert max(row['end_exclusive'] for row in profiles)==0xA00A
    # Длинная копия действительно достигает ClassCode, общего ограничения ёмкости нет.
    assert 0xA112 in range(0x9F1C,0x9F1C+0x200)
    return dict(entry=0xAAE2,destination=0x9F1C,profiles=profiles,
        pointer_table_sha256=sha256(source[0x3E00:0x3F00]).hexdigest(),
        OBJECT3D_sha256=sha256(objects).hexdigest(),selector_preserves_DE_HL_BC=True,
        sites=[dict(pc=pc,minimum_destination=min(addresses),maximum_destination=max(addresses),
                    distinct_destinations=len(addresses)) for pc,addresses in sites.items()],
        original_even_pointer_table_and_bank4_required=True,unchanged_code_and_no_IRQ_required=True,
        buffer_does_not_overlap_original_source_or_executed_code=True,
        input_BC_does_not_limit_fixed_copies=True,variable_LDIR_count_between_2_and_16=True,
        ClassCode_aliases_intersected=[],arbitrary_indices_or_modified_streams_covered=False,
        arbitrary_long_stream_can_reach_ClassCode=True,global_caller_index_invariant_proved=False)


def temporary_copy_domains(code):
    """Условная фиксированная копия RunTemporaryModule, без доказательства её штатного вызова.

    Документация: ../../../Docs/ControlsObjectProjection.md#копирования-временной-обёртки-и-поля-классов
    """
    expected={0xDAE4:'LD A,#16',0xDAE6:'LD BC,#7FFD',0xDAE9:'OUT (C),A',
        0xDAEB:'EXX',0xDAF7:'EXX',0xDAFC:'EXX',0xDB31:'EXX',0xDB3D:'EXX',0xDB42:'EXX',0xDB46:'EXX',
        0xDAEC:'LD HL,#8C00',0xDAEF:'LD DE,#C000',0xDAF2:'LD BC,#3400',0xDAF5:'LDIR',
        0xDAF8:'LD A,#11',0xDAFA:'OUT (C),A',0xDAFD:'LD HL,#C600',0xDB00:'LD BC,#0000',
        0xDB03:'LD DE,#8000',0xDB06:'PUSH BC',0xDB07:'PUSH DE',0xDB08:'LDIR',
        0xDB0A:'LD DE,#E000',0xDB0D:'LD HL,#6000',0xDB10:'LD BC,#2000',0xDB13:'LDIR',
        0xDB15:'POP HL',0xDB16:'POP BC',0xDB17:'LD DE,#6400',0xDB1A:'PUSH DE',0xDB1B:'LDIR',
        0xDB2A:'LD BC,#7FFD',0xDB2D:'LD A,#16',0xDB2F:'OUT (C),A',
        0xDB32:'LD HL,#C000',0xDB35:'LD DE,#8C00',0xDB38:'LD BC,#3400',0xDB3B:'LDIR',
        0xDB4F:'LD HL,#E000',0xDB52:'LD DE,#6000',0xDB55:'LD BC,#2000',0xDB58:'LDIR'}
    for pc,operation in expected.items():assert code[pc]['operation']==operation,(pc,operation)
    targets=[0xA112+64*index for index in range(26)]
    physical_targets={(2,address-0x8000) for address in targets}
    def physical(address,upper):
        if address>=0xC000:return upper,address-0xC000
        if address>=0x8000:return 2,address-0x8000
        if address>=0x4000:return 5,address-0x4000
        return None
    # Проверка фиксированных областей назначения с учётом физических банков, а не только виртуальных адресов.
    fixed=[]
    for pc,destination,length,upper in ((0xDAF5,0xC000,0x3400,6),
                                      (0xDB13,0xE000,0x2000,1),
                                      (0xDB58,0x6000,0x2000,None)):
        hits=[address for address in range(destination,destination+length)
              if physical(address,upper) in physical_targets]
        assert hits==[]
        fixed.append(dict(region='Controls',pc=pc,destination=destination,bytes=length,
                          end_exclusive=destination+length,upper_bank=upper,
                          ClassCode_aliases_intersected=[]))
    # Установление тождества резервного байта и источника его обратного копирования.
    restoration=[]
    for address in targets:
        backup=0xC000+(address-0x8C00)
        assert 0xC000<=backup<0xF400 and backup-0xC000==address-0x8C00
        restoration.append(dict(ClassCode=address,backup_bank=6,backup_address=backup,
                                restore_source=backup,identity_if_backup_preserved=True))
    # Полный домен BC для двух переменных LDIR, ноль обозначает 65536 переносов.
    variable=[]
    for pc,destination in ((0xDB08,0x8000),(0xDB1B,0x6400)):
        rows=[]
        for address in targets:
            offset=(address-destination)&65535
            hits=sum((length or 65536)>offset for length in range(65536))
            assert hits==65536-offset
            rows.append(dict(ClassCode=address,first_nonzero_BC_that_writes=offset+1,
                             BC_values_that_write=hits,zero_BC_writes=True))
        variable.append(dict(pc=pc,destination=destination,raw_BC_values_checked=65536,
                             ClassCode_conditions=rows))
    return dict(fixed_non_ClassCode_copies=fixed,restoration_pc=0xDB3B,
                restoration=restoration,variable_copies=variable,
                original_PackedLength=0,zero_BC_copy_bytes=65536,
                fixed_relocated_code_and_original_OUT_sequence_required=True,
                backup_preservation_required_for_restore_identity=True,
                copy_address_domains_only=True,CPU_execution=False,
                natural_invocation_or_successful_full_wrapper_proved=False)


def unpack_external_control_entries(codes):
    """Все виды прямого управления в распаковщик и его помощник.

    Документация: ../../../Docs/ActionUnpack.md#внешние-прямые-входы
    """
    entries=[]
    for region,code in sorted(codes.items()):
        for pc,row in sorted(code.items()):
            match=re.fullmatch(r'(CALL|JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]+)',row['operation'])
            if not match:continue
            target=int(match[3],16)
            if not 0xAB23<=target<0xAC44:continue
            if region=='Action' and 0xAB23<=pc<0xAC44:continue
            entries.append(dict(region=region,pc=pc,operation=row['operation'],target=target,
                                source_slot=row['slot'],source_offset=row['offset']))
    assert {(row['region'],row['pc'],row['operation'],row['target']) for row in entries}=={
        ('ActionBoot',0x422F,'CALL #AB23',0xAB23),
        ('Controls',0x5E2E,'CALL #AB23',0xAB23),
        ('Controls',0xDB20,'CALL #AB23',0xAB23)}, 'Новый внешний прямой вход в распаковщик'
    return entries


def main():
    reports=ROOT/'Tools/Disasm/Reports'
    flow_bytes=(reports/'ControlFlow.json').read_bytes();flow=json.loads(flow_bytes)
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    found={};checked=0;code={};external=[];copies=[];codes={}
    write=re.compile(r'^(?:(?:LD|INC|DEC|RLC|RRC|RL|RR|SLA|SRA|SLL|SRL) |(?:SET|RES) [0-7],)\((?:IX|IY)\+#12\)')
    for region in flow:
        if region['name'] not in REGIONS:continue
        for row in region['instructions']:
            raw=bytes.fromhex(row['hex']);start=entries[row['slot']]['offset']+row['offset']
            assert disk[start:start+len(raw)]==raw;checked+=1
            codes.setdefault(region['name'],{})[row['address']]=row
            if region['name']=='Action':code[row['address']]=row
            if row['operation'] in ('LDI','LDIR','LDD','LDDR','INI','INIR','IND','INDR'):
                copies.append(dict(region=region['name'],pc=row['address'],operation=row['operation']))
            if write.match(row['operation']):
                assert region['name']=='Action'
                found[row['address']]=row['operation']
            match=re.fullmatch(r'(?:CALL|JP|JR|DJNZ) (?:(?:[A-Z]+),)?#([0-9A-F]{4})',row['operation'])
            if match and 0x7B90<=int(match[1],16)<=0x7BDB:
                if region['name']!='Action' or not 0x7B8E<=row['address']<0x7BDB:
                    external.append(dict(region=region['name'],pc=row['address'],operation=row['operation']))
    assert found==WRITERS and not external
    unpack_entries=unpack_external_control_entries(codes)
    altered_entries={name:dict(rows) for name,rows in codes.items()}
    altered_entries['Action'][0x6127]=dict(codes['Action'][0x6127],operation='JP #AB3C')
    try:unpack_external_control_entries(altered_entries)
    except AssertionError as error:
        assert 'Новый внешний прямой вход' in str(error)
    else:raise AssertionError('Не обнаружен прямой JP в середину распаковщика')
    selection=selection_domain(code)
    changed=dict(code)
    changed[0x7BC8]=dict(code[0x7BC8],operation='LD C,#19')
    try:
        selection_domain(changed)
    except AssertionError:
        pass
    else:raise AssertionError('Не обнаружено расширение диапазона классов')
    registry_bytes=(reports/'ModifiedCode.json').read_bytes();registry=json.loads(registry_bytes)
    mutations=[row for row in registry if row.get('target_region',row['region'])=='Action'
               and 0x7B8E<=row['target']<0x7BDB]
    assert len(mutations)==9
    for row in mutations:
        assert row['target_bank']==5 and row['size']==1
        assert row['target']==row['target_instruction']+1
        assert re.fullmatch(r'CP #[0-9A-F]{2}',code[row['target_instruction']]['operation'])
    immediate_mutations=indexed_immediate_mutations(code,found,registry)
    unexpected=dict(next(row for row in registry if row.get('target_region',row['region'])=='Action'
                         and row['target']==0x7A6A),target=0x65AB,target_instruction=0x65A8)
    try:indexed_immediate_mutations(code,found,registry+[unexpected])
    except AssertionError as error:
        assert 'Новый изменяемый операнд ClassCode' in str(error)
    else:raise AssertionError('Не обнаружен новый писатель непосредственного класса')
    alternate_class=alternate_class_operand_domain(code,registry)
    changed=dict(code)
    changed[0x79C3]=dict(code[0x79C3],operation='LD A,#19')
    try:alternate_class_operand_domain(changed,registry)
    except AssertionError:pass
    else:raise AssertionError('Не обнаружено расширение изменяемого класса SpawnAlternate')
    values=set(selection['possible_C_values'])
    writers=[]
    for pc,op in sorted(found.items()):
        domain=(selection['possible_C_values'] if pc==0x7BDB else
                alternate_class['possible_values'] if pc==0x7A67 else [int(op.rsplit('#',1)[1],16)])
        values.update(domain);writers.append(dict(pc=pc,operation=op,possible_values=domain))
    indexed_values=set(values)
    pointer_writer=child_DE_writer(code)
    component_copies=component_copy_domains(code)
    fixed_copies=fixed_block_domains(codes)
    temporary_copies=temporary_copy_domains(codes['Controls'])
    object_copies=object_copy_domains(code,disk,entries)
    object_copies['direct_entry_audit']=object_copy_direct_entries(flow,disk,entries)
    # Проверка отказа при новом прямом переходе внутрь копировщика.
    changed_flow=[dict(group,instructions=[dict(row,operation='JP #AAE3')
        if group['name']=='Action' and row['address']==0x6127 else row
        for row in group['instructions']]) for group in flow]
    try:object_copy_direct_entries(changed_flow,disk,entries)
    except AssertionError as error:
        assert 'Изменился набор прямых входов' in str(error)
    else:raise AssertionError('Не обнаружен новый вход в середину CopyObjectData')
    panel_path=reports/'ActionPanelUnpackDomainVerification.json'
    panel_bytes=panel_path.read_bytes();panel=json.loads(panel_bytes)
    assert panel['passed'] and panel['original_disk_sha256']==manifest['sha256']
    assert len(panel['profiles'])==8 and all(row['ClassCode_writes']==0 for row in panel['profiles'])
    legacy_path=reports/'ControlsLegacyLoadChainVerification.json'
    legacy_bytes=legacy_path.read_bytes();legacy=json.loads(legacy_bytes)
    assert legacy['passed'] and legacy['original_disk_sha256']==manifest['sha256']
    assert legacy['control0_stops_after_Record00_ClassCode_write']
    legacy_profiles=legacy['original_control0_profiles']
    assert len(legacy_profiles)==2
    for profile in legacy_profiles:
        assert (profile['copy_steps_through_first_ClassCode'],profile['first_ClassCode_address'],
                profile['first_ClassCode_value'])==(23,0xA4D2,0xFF)
        assert profile['copy_steps_through_Record00_ClassCode']==983
        assert [row['record_index'] for row in profile['ClassCode_writes']]==list(range(15,-1,-1))
        assert profile['full_eight_bank_RAM_compared']
    complete_legacy_path=reports/'ControlsLegacyCompletePackedMoveVerification.json'
    complete_legacy_bytes=complete_legacy_path.read_bytes()
    complete_legacy=json.loads(complete_legacy_bytes)
    assert complete_legacy['passed'] and complete_legacy['original_disk_sha256']==manifest['sha256']
    assert complete_legacy['source_script_sha256']==sha256(
        (ROOT/'Tools/Disasm/Research/CheckControlsLegacyLoadChain.py').read_bytes()).hexdigest()
    assert complete_legacy['control0_stops_after_complete_packed_move']
    assert not complete_legacy['control0_decoder_executed']
    assert len(complete_legacy['original_control0_profiles'])==2
    for old,full in zip(legacy_profiles,complete_legacy['original_control0_profiles']):
        assert full['retry_first']==old['retry_first']
        assert full['complete_packed_move_steps']==0xDCDE and full['final_PC']==0xAB3E
        assert full['complete_move_full_eight_bank_RAM_compared']
        assert full['complete_move_ClassCode_writes']==[
            {key:row[key] for key in ('record_index','address','value')} for row in old['ClassCode_writes']]
    decoder_path=reports/'ControlsLegacyControl0DecoderObservation.json'
    decoder_bytes=decoder_path.read_bytes();decoder=json.loads(decoder_bytes)
    assert decoder['passed'] and decoder['original_disk_sha256']==manifest['sha256']
    assert decoder['source_script_sha256']==complete_legacy['source_script_sha256']
    assert decoder['control0_decoder_executed'] and len(decoder['original_control0_profiles'])==2
    decoder_values=set()
    for profile in decoder['original_control0_profiles']:
        observation=profile['decoder_observation']
        assert observation['stop_reason']=='unpacker_code_changed'
        assert observation['first_code_damage']==dict(step=410624,writer_PC=0xABC0,
                                                      address=0xAB23,original=0xD5,value=0x6E)
        assert [row['address'] for row in observation['ClassCode_writes']]==[0xA112+64*i for i in range(26)]
        assert {row['PC'] for row in observation['ClassCode_writes']}=={0xAB5F,0xABC0}
        assert sum(row['PC']==0xABC0 for row in observation['ClassCode_writes'])==24
        decoder_values.update(observation['ClassCode_value_union'])
    changed_object_code=dict(code)
    changed_object_code[0xAAED]=dict(code[0xAAED],operation='LD DE,#A112')
    try:object_copy_domains(changed_object_code,disk,entries)
    except AssertionError:pass
    else:raise AssertionError('Не обнаружено изменение назначения CopyObjectData')
    changed_codes={name:dict(rows) for name,rows in codes.items()}
    changed_codes['ActionBoot'][0x6011]=dict(codes['ActionBoot'][0x6011],operation='LD BC,#0000')
    try:fixed_block_domains(changed_codes)
    except AssertionError:pass
    else:raise AssertionError('Нулевой BC ошибочно признан пустым LDIR')
    excluded={('Action',row['pc']) for row in pointer_writer['copied_component_bytes']}
    excluded.update(('Action',write['pc']) for row in component_copies for write in row['writes'])
    excluded.update((row['region'],row['pc']) for row in fixed_copies)
    assert len(excluded)==50
    excluded.update((row['region'],row['pc']) for row in temporary_copies['fixed_non_ClassCode_copies'])
    assert len(excluded)==53
    remaining=[row for row in copies if (row['region'],row['pc']) not in excluded]
    assert len(remaining)==15
    values.add(pointer_writer['ClassCode_value'])
    model_path=reports/'ActionFullLargeEffectVerification.json';model_bytes=model_path.read_bytes()
    model=json.loads(model_bytes)
    assert model['passed'] and model['total_cases']==16384
    assert model['full_eight_bank_ram_and_write_multiplicity_compared']
    initial=[]
    for index in range(26):
        offset=0x4100+64*index+0x12;value=disk[entries[17]['offset']+offset]
        assert value==0;initial.append(value)
    rom_checks=[]
    for path,extended in ((ROM48,False),(ROM128[1],True)):
        profile=check_rom(path,flat_action(),extended=extended)
        for index in range(26):assert not target_accesses(profile,0xA112+64*index)['access_possible']
        rom_checks.append(dict(rom_sha256=profile['sha256'],ClassCode_addresses_checked=26,
                               conservative_noise_IRQ_access_candidates=0))
    aliases=json.loads((reports/'ObjectClearMaskPointerAliasesVerification.json').read_bytes())
    assert aliases['passed'] and aliases['original_disk_sha256']==manifest['sha256']
    assert not values.intersection(aliases['tail_alias_classes'])
    legacy_class_values={row['value'] for profile in legacy_profiles for row in profile['ClassCode_writes']}
    assert not legacy_class_values.intersection(aliases['tail_alias_classes'])
    assert not decoder_values.intersection(aliases['tail_alias_classes'])
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(),modified_code_sha256=sha256(registry_bytes).hexdigest(),
        registered_unpack_external_control_entries=unpack_entries,
        unpack_external_middle_entry_negative_control_rejected=True,
        unpack_external_direct_entry_scope=dict(regions=sorted(REGIONS),instructions_checked=checked,
            target_begin=0xAB23,target_end_exclusive=0xAC44,
            CALL_JP_JR_DJNZ_and_conditions_included=True,
            registered_direct_middle_entries=[],indirect_entries_exhausted=False,
            runtime_modified_control_operands_or_generated_code_exhausted=False),
        instructions_checked=checked,indexed_writers=writers,known_indexed_writer_value_union=sorted(indexed_values),
        alternate_class_immediate=alternate_class,changed_alternate_class_immediate_rejected=True,
        indexed_immediate_operand_mutation_audit=immediate_mutations,
        unexpected_immediate_mutation_negative_control_rejected=True,
        qualified_DE_writer=pointer_writer,known_qualified_writer_value_union=sorted(values),
        existing_full_child_model=dict(report=model_path.relative_to(ROOT).as_posix(),sha256=sha256(model_bytes).hexdigest(),
            cases=16384,rerun_in_this_inspection=False,synthetic_ROM_used=model['synthetic_ROM_used']),
        registered_block_copy_sites=copies,
        fixed_component_copy_domains=component_copies,
        fixed_LDIR_destination_domains=fixed_copies,
        temporary_module_copy_domains=temporary_copies,
        original_even_pointer_CopyObjectData_domains=object_copies,
        changed_CopyObjectData_destination_rejected=True,
        conditionally_qualified_block_copy_sites=62,
        CopyObjectData_odd_indices_and_modified_streams_still_open=True,
        qualified_PANEL_unpack_call=dict(report=panel_path.relative_to(ROOT).as_posix(),
            sha256=sha256(panel_bytes).hexdigest(),caller=0x422F,block_sites=[0xAB3C,0xABC0,0xABD9],
            all_other_unpack_inputs_still_open=True,rerun_in_this_inspection=False),
        conditional_legacy_CONTROL0_ClassCode_write=dict(report=legacy_path.relative_to(ROOT).as_posix(),
            sha256=sha256(legacy_bytes).hexdigest(),caller=0x5E2E,writer=0xAB3C,
            destination=0xA4D2,value=0xFF,copy_step=23,profiles=2,
            extended_copy_steps=983,records_overwritten=list(range(15,-1,-1)),
            extended_value_union=sorted(legacy_class_values),MMASK_tail_alias_class_intersection=[],
            actual_game_entry_proved=False,remaining_LDDR_not_executed=True,
            not_included_in_active_indexed_and_child_writer_union=True),
        completed_legacy_CONTROL0_packed_move=dict(report=complete_legacy_path.relative_to(ROOT).as_posix(),
            sha256=sha256(complete_legacy_bytes).hexdigest(),copy_steps=0xDCDE,profiles=2,
            ClassCode_writes_equal_previously_verified_prefix=True,
            records_overwritten=list(range(15,-1,-1)),decoder_executed=False,
            actual_game_entry_proved=False,MMASK_tail_alias_class_intersection=[]),
        observed_legacy_CONTROL0_decoder_writes=dict(report=decoder_path.relative_to(ROOT).as_posix(),
            sha256=sha256(decoder_bytes).hexdigest(),writers=[0xAB5F,0xABC0],profiles=2,
            LDIR_ClassCode_writes_per_profile=24,literal_ClassCode_writes_per_profile=2,
            ClassCode_writes_per_profile=26,value_union=sorted(decoder_values),
            stopped_at_first_unpacker_code_change=True,changed_code_executed=False,
            independent_decoder_oracle=False,valid_HR_input_contract_satisfied=False,
            active_game_generation_proved=False,MMASK_tail_alias_class_intersection=[]),
        classified_block_copy_sites_without_ClassCode_writes=len(excluded),
        remaining_block_copy_sites_for_ClassCode_audit=remaining,
        upper_bank2_ClassCode_aliases_checked=True,zero_BC_full_65536_byte_copy_rejected=True,
        fixed_prefix_entry_and_unchanged_code_without_IRQ_required=True,
        non_block_and_CPU_stack_writes_not_covered_by_fixed_LDIR_domains=True,
        classified_non_ClassCode_LDI_sites=len(pointer_writer['copied_component_bytes'])+
            sum(len(row['writes']) for row in component_copies),
        initial_ClassCode_values=initial,selection=selection,registered_threshold_operand_writers=len(mutations),
        changed_class_immediate_rejected=True,
        external_registered_direct_entries_after_C_initialization=external,noise_IRQ_checks=rom_checks,
        MMASK_tail_alias_class_intersection=[],indirect_writes_and_bulk_copies_exhausted=False,
        global_ClassCode_invariant_proved=False,natural_alias_class_generation_proved=False,
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        assembly_executed=False,native_execution=False)
    (reports/'ActionClassCodeWriterDomainInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Квалифицированные писатели ClassCode: диапазон',sorted(values),'не содержит классов чтения хвостов MMASK.')


if __name__=='__main__':main()
