"""Полный перечень неиндексных косвенных записей ACTION и загрузчика.

Документация: ../../../Docs/ActionObjectRecords.md#косвенные-записи-через-обычные-указатели
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectActionIndexedStoreInventory import destination
from InspectActionClassCodeWriters import child_DE_writer
from InspectInterfaceFlagAccessors import memory_store_kind


ROOT = Path(__file__).resolve().parents[3]


def clip_seen_flag_domains(code, sites, module="Action"):
    """Прямые цепочки LD HL,SeenFlags, BIT, необязательный JP NZ, SET."""
    result = {}
    for row in sites:
        if not row['source'].startswith(f'Source/{module}/Clip') or not row['operation'].startswith('SET '):
            continue
        match = re.fullmatch(r'SET ([0-3]),\(HL\)', row['operation'])
        assert match
        bit = int(match[1])
        pc = row['PC']
        start = pc - 5 if code.get(pc - 5, {}).get('operation') == 'LD HL,#CF07' else pc - 8
        cursor = start
        prefix = []
        for expected in ('LD HL,#CF07', f'BIT {bit},(HL)'):
            instruction = code[cursor]
            assert instruction['operation'] == expected
            prefix.append(dict(PC=cursor, operation=expected))
            cursor += len(bytes.fromhex(instruction['hex']))
        if cursor != pc:
            instruction = code[cursor]
            assert re.fullmatch(r'JP NZ,#[0-9A-F]{4}', instruction['operation'])
            prefix.append(dict(PC=cursor, operation=instruction['operation']))
            cursor += len(bytes.fromhex(instruction['hex']))
        assert cursor == pc
        result[pc] = dict(address=0xCF07, bit_set=bit, verified_prefix=prefix,
            excludes_ModelOffset_and_ModelByteOffset=True,
            prefix_entry_original_code_and_no_IRQ_required=True,
            arbitrary_mid_prefix_entry_proved=False)
    assert len(result) == 20
    # Проверка обоих виртуальных окон физических полей банка 2, адрес SeenFlags не совпадает ни с одним.
    targets = {0x9B8E} | {0xA106 + 64 * index for index in range(27)}
    assert 0xCF07 not in targets | {address + 0x4000 for address in targets}
    return result


def bootstrap_pointer_domains(code):
    """Фиксированные seed-записи очистки и четыре полностью обходящихся страницы таблиц."""
    def sequence(start, operations):
        pc = start
        for operation in operations:
            assert code[pc]['operation'] == operation, (pc, operation)
            pc += len(bytes.fromhex(code[pc]['hex']))
        return pc

    assert sequence(0x600B, ['LD HL,#C000','LD DE,#C001','LD BC,#1AFF','LD (HL),L','LDIR']) == 0x6017
    assert sequence(0x601C, ['LD HL,#4000','LD DE,#4001','LD BC,#1800','LD (HL),L',
        'LDIR','LD (HL),#38','LD BC,#0180','LDIR','LD (HL),#07']) == 0x6031
    # Расчёт HL после LDIR, нулевой BC здесь не допускается исходными непосредственными значениями.
    seeds = {0x6014:0xC000,0x6025:0x4000,0x6028:0x4000+0x1800,
             0x602F:0x4000+0x1800+0x180}
    assert sequence(0x43CF, ['LD HL,#9400','LD DE,#8000','LD BC,#0020',
        'LD (HL),D','INC H','LD (HL),E','DEC H','EX DE,HL','ADD HL,BC','EX DE,HL',
        'INC L','JR NZ,#43D8','INC H','INC H','LD A,#80',"EX AF,AF'",'XOR A',
        'LD B,#08','LD (HL),A',"EX AF,AF'",'INC H','LD (HL),A','RRCA','DEC H',
        "EX AF,AF'",'INC L','DJNZ #43EA','INC A','CP #20','JR C,#43E8','RET']) == 0x43FA
    pages = {0x43D8:0x9400,0x43DA:0x9500,0x43EA:0x9600,0x43ED:0x9700}
    # Проверка обхода 256 строк и 32 групп по восемь пикселей без переноса INC L в H.
    assert [(index+1)&255 for index in range(256)].count(0) == 1
    column_indices = [byte*8+bit for byte in range(32) for bit in range(8)]
    assert column_indices == list(range(256))
    result = {pc:dict(addresses=[address],
        excludes_ModelOffset_and_ModelByteOffset=True,
        original_initializer_entry_and_no_IRQ_required=True,
        block_copy_writes_and_arbitrary_mid_entry_covered=False) for pc, address in seeds.items()}
    result.update({pc:dict(range_end_exclusive=[page,page+256], indices_checked=256,
        excludes_ModelOffset_and_ModelByteOffset=True,
        original_generator_entry_and_no_IRQ_required=True,
        stack_writes_and_arbitrary_mid_entry_covered=False) for pc, page in pages.items()})
    targets = {0x9B8E} | {0xA106+64*index for index in range(27)}
    aliases = targets | {address+0x4000 for address in targets}
    for domain in result.values():
        addresses = domain.get('addresses')
        if addresses is None:
            start, end = domain['range_end_exclusive']
            addresses = range(start,end)
        assert not aliases.intersection(addresses)
    return result


def folded_random_pointer_domains(code):
    """Три записи сохранённого курсора только при входе через 15 исходных обёрток."""
    states = []
    wrappers = []
    for start in range(0xEB72,0xEBDB,7):
        assert code[start]['operation']=='EXX'
        match = re.fullmatch(r'LD HL,#([0-9A-F]{4})',code[start+1]['operation'])
        assert match and code[start+4]['operation']=='JP #EC08'
        state = int(match[1],16)
        states.append(state)
        wrappers.append(dict(entry=start,state=state))
    assert sorted(states)==list(range(0xEBDB,0xEC08,3))
    expected_prefix = ['LD C,(HL)','INC HL','LD B,(HL)','INC HL','LD A,(HL)','PUSH HL']
    assert [code[pc]['operation'] for pc in range(0xEC08,0xEC0E)]==expected_prefix
    # Проверка непрерывной арифметики до POP, сохранённый курсор не читается и не перезаписывается.
    pc=0xEC0E
    while pc<0xEC4A:
        row=code[pc];operation=row['operation']
        assert memory_store_kind(bytes.fromhex(row['hex'])) is None
        assert not re.match(r'(?:POP|RET|JP|JR|DJNZ)\b',operation) and not re.search(r'\bSP\b',operation)
        pc+=len(bytes.fromhex(row['hex']))
    assert pc==0xEC4A
    assert [code[pc]['operation'] for pc in range(0xEC4A,0xEC50)]==[
        'POP HL','LD (HL),A','DEC HL','LD (HL),D','DEC HL','LD (HL),E']
    targets={0x9B8E}|{0xA106+64*index for index in range(27)}
    aliases=targets|{address+0x4000 for address in targets}
    domains={}
    for pc,offset in ((0xEC4B,2),(0xEC4D,1),(0xEC4F,0)):
        addresses=sorted(state+offset for state in states)
        assert not aliases.intersection(addresses)
        domains[pc]=dict(addresses=addresses,state_offset=offset,
            excludes_ModelOffset_and_ModelByteOffset=True,
            one_of_15_original_wrappers_disjoint_state_stack_original_code_no_IRQ_required=True,
            arbitrary_direct_HL_or_modified_wrapper_proved=False)
    return domains,wrappers


def projected_classifier_pointer_domains(code, mapping, sites):
    """Конечный анализ значения H по всем собственным ветвям двух классификаторов."""
    domains = {}
    certificates = []
    neutral = {'AND A','CP #60','CP #80','CP B','DEC L',"EX AF,AF'",'INC L',
        'OR (HL)','OR C','PUSH HL','RLCA','SUB #04','XOR #F0','XOR A'}
    for name in ('ClassifyProjectedVertices','ClassifyProjectedPair'):
        path=f'Source/Action/{name}.asm'
        allocations=[row for row in mapping if row['path']==path]
        assert len(allocations)==1
        allocation=allocations[0]
        body={pc:row for pc,row in code.items() if row['slot']==allocation['slot']
              and allocation['offset']<=row['offset']<allocation['offset']+allocation['length']}
        pending=[(allocation['origin'],None)]
        visited=set();stores=set();external_exits=set()
        while pending:
            pc,high=pending.pop()
            if (pc,high) in visited:continue
            if pc not in body:
                external_exits.add(pc)
                continue
            visited.add((pc,high))
            row=body[pc];operation=row['operation']
            following=pc+len(bytes.fromhex(row['hex']))
            if operation=='LD HL,#8E01':high=0x8E
            elif operation=='POP HL':high=None
            elif operation in ('LD (HL),A','LD (HL),C'):
                assert high==0x8E,(name,pc,high)
                stores.add(pc)
            elif operation=='RET':continue
            elif match:=re.fullmatch(r'(JP|JR) (?:(NZ|Z|NC|C|M|P|PE|PO),)?#([0-9A-F]{4})',operation):
                pending.append((int(match[3],16),high))
                if match[2] is None:continue
            else:
                assert (operation in neutral or re.fullmatch(r'LD (A|B|C),.+',operation)
                        or re.fullmatch(r'SET [0-3],C',operation)),(name,pc,operation)
            pending.append((following,high))
        assert {pc for pc,_ in visited}==set(body),name
        expected={row['PC'] for row in sites if row['source']==path}
        assert stores==expected and len(stores)==(5 if name=='ClassifyProjectedVertices' else 2)
        for pc in stores:
            domains[pc]=dict(range_end_exclusive=[0x8E00,0x8F00],
                excludes_ModelOffset_and_ModelByteOffset=True,
                proof_kind='H_value_dataflow_all_own_branches',
                low_byte_wrap_does_not_change_high_byte=True,
                original_entry_code_and_no_IRQ_required=True,
                arbitrary_internal_entry_and_external_exit_effects_proved=False)
        certificates.append(dict(source=path,entry=allocation['origin'],instruction_positions=len(body),
            abstract_states=len(visited),all_own_instructions_visited=True,
            external_exits=sorted(external_exits),store_sites=sorted(stores)))
    return domains,certificates


def clip_output_pointer_domains(code,sites,module="Action"):
    """Локальная повторная загрузка страницы 90 после любых расчётов пересечения."""
    names=('AppendTopClipIntersection','AppendBottomClipIntersection','AppendLeftClipIntersection',
           'AppendRightClipIntersection','AppendSecondClipPoint')
    paths={f'Source/{module}/{name}.asm' for name in names}
    domains={}
    for row in sites:
        if row['source'] not in paths:continue
        pc=row['PC']
        starts=[address for address in range(pc-8,pc) if code.get(address,{}).get('operation')=='LD H,#90']
        assert starts
        start=max(starts)
        assert code[start-4]['operation']=='LD A,(#9BA3)' and code[start-1]['operation']=='LD L,A'
        prefix=[dict(PC=start-4,operation='LD A,(#9BA3)'),dict(PC=start-1,operation='LD L,A')]
        cursor=start
        increments=0
        while cursor<pc:
            instruction=code[cursor];operation=instruction['operation']
            assert (operation in ('LD H,#90','XOR A','INC L')
                    or re.fullmatch(r'LD \(HL\),(A|D|E|#00|#5F|#FF)',operation)),(pc,cursor,operation)
            increments+=operation=='INC L'
            prefix.append(dict(PC=cursor,operation=operation))
            cursor+=len(bytes.fromhex(instruction['hex']))
        assert cursor==pc and increments in (0,1)
        assert len({0x9000+((size+increments)&255) for size in range(256)})==256
        domains[pc]=dict(range_end_exclusive=[0x9000,0x9100],verified_prefix=prefix,
            low_byte_increments=increments,all_256_OutputSize_values_covered=True,
            excludes_ModelOffset_and_ModelByteOffset=True,
            original_local_prefix_and_no_IRQ_required=True,
            arbitrary_mid_prefix_entry_or_all_caller_reachability_proved=False)
    assert len(domains)==22
    return domains


def stock_and_cargo_pointer_domains(code):
    """Два ограниченных указателя, фактическая цепочка выбора ракет и тридцать байтов груза."""
    expected={0x706F:'CALL #70ED',0x7072:'JP #70C6',0x70C6:'DEC (HL)',
        0x70ED:'LD HL,#9C13',0x70F0:'LD A,(HL)',0x70F1:'AND A',0x70F2:'RET NZ',
        0x70F3:'DEC HL',0x70F4:'LD A,(HL)',0x70F5:'RET',
        0x75A4:'LD HL,#9BD3',0x75A7:'LD B,#1E',0x75A9:'INC HL',
        0x75AA:'LD A,(HL)',0x75AB:'AND A',0x75AC:'JR NZ,#75B9',0x75AE:'DJNZ #75A9',
        0x75B9:'LD (HL),#00'}
    for pc,operation in expected.items():assert code[pc]['operation']==operation,(pc,operation)
    selected={0x9C13 if preferred else 0x9C12 for preferred in range(256)}
    assert selected=={0x9C12,0x9C13}
    cargo={0x9BD3+iteration for iteration in range(1,31)}
    targets={0x9B8E}|{0xA106+64*index for index in range(27)}
    assert not (selected|cargo).intersection(targets)
    return {
        0x70C6:dict(addresses=sorted(selected),excludes_ModelOffset_and_ModelByteOffset=True,
            all_256_Preferred_values_covered=True,
            caller_706F_selector_return_and_JP_7072_original_code_no_IRQ_required=True,
            arbitrary_direct_HL_or_all_other_callers_proved=False),
        0x75B9:dict(range_end_exclusive=[0x9BD4,0x9BF2],
            excludes_ModelOffset_and_ModelByteOffset=True,possible_first_nonzero_positions=30,
            prefix_entry_at_75A4_original_code_and_no_IRQ_required=True,
            arbitrary_mid_loop_entry_proved=False)}


def line_raster_pointer_domains(code,sites):
    """Адресный вывод из исходной рекурсии линии, включая равный DrawPacked."""
    writes={row['PC'] for row in sites if row['source']=='Source/Action/DrawLinearLine.asm'}
    assert writes=={0xDE4B,0xDE4F,0xDE57,0xDE73,0xDEAF,0xDEB3,0xDEBB,0xDED7}
    # Проверка трёх побитовых сдвигов упакованной точки с установкой старшего адресного бита.
    assert [code[pc]['operation'] for pc in (0xDE18,0xDE19,0xDE1B,0xDE1D,0xDE1F,
            0xDE21,0xDE22,0xDE24)]==[
        'LD A,L','SRL H','RR L','SRL H','RR L','SCF','RR H','RR L']
    pointer_steps=[]
    for pc,row in sorted(code.items()):
        if not 0xDE26<=pc<0xDEF0:continue
        operation=row['operation']
        if re.match(r'(?:LD|INC|DEC|ADD|ADC|SBC|SUB|AND|OR|XOR|RLC|RRC|RL|RR|SLA|SRA|SRL|SLL) (?:HL|H|L)(?:,|$)',operation):
            assert operation in ('ADD HL,SP','INC L','DEC L'),(pc,operation)
            pointer_steps.append(dict(PC=pc,operation=operation))
        assert operation not in ('EXX','EX DE,HL','EX (SP),HL','POP HL')
    assert sum(row['operation']=='ADD HL,SP' for row in pointer_steps)==4
    # Сверка независимой формулы числа шагов малой координаты с рекурсией ошибки.
    error_cases=0
    for major in range(1,256):
        for minor in range(major+1):
            error=major//2;corrections=0
            for step in range(1,major+1):
                error-=minor
                if error<0:error+=major;corrections+=1
                expected=(step*minor+major-1-major//2)//major
                assert corrections==expected and 0<=corrections<=minor
                assert 0<=error<major
                error_cases+=1
            assert corrections==minor
    # При переходе между допустимыми соседними X младшая адресная часть не оборачивается отдельно от H.
    byte_step_cases=0
    for phase in range(8):
        for x in range(256):
            for direction in (-1,1):
                following=x+direction
                if not 0<=following<=255:continue
                before=phase*32+x//8;after=phase*32+following//8
                if x//8!=following//8:
                    assert ((before+direction)&255)==after
                else:assert before==after
                byte_step_cases+=1
    # Равный дополнительный вход имеет 256 горизонтальных итераций и не меняет H.
    for first in range(256):
        for second in range(256):
            address=0x8000+first*32+second//8
            assert 0x80<=address>>8<=0x9F
    # Проверка пересечения расширенного растра с заголовком, граница A000 исключает записи объектов, но не 9B8E.
    record_targets={0xA106+64*index for index in range(27)}
    extended_addresses=set(range(0x8000,0xA000))
    assert not extended_addresses.intersection(record_targets) and 0x9B8E in extended_addresses
    normal_addresses=set(range(0x8000,0x8C00))
    assert not normal_addresses.intersection(record_targets|{0x9B8E})
    witness=line_model_byte_offset_witness()
    witness['even_to_odd_then_copy_argument']=line_model_byte_offset_witness(copy_argument=True)
    domains={pc:dict(range_end_exclusive=[0x8000,0xA000],
        excludes_ModelOffset_and_ModelByteOffset=False,
        excludes_record_ModelOffset=True,excludes_header_ModelByteOffset=False,
        normal_First_0_to_95_profile=dict(range_end_exclusive=[0x8000,0x8C00],
            excludes_ModelOffset_and_ModelByteOffset=True,
            runtime_endpoint_bounds_proved=False),
        original_line_recurrence_Mode_masks_and_code_no_IRQ_required=True,
        both_endpoint_components_are_bytes=True,
        equal_DrawPacked_256_iterations_keep_address_high_byte=True,
        all_runtime_inputs_modes_or_corrupted_code_proved=False) for pc in writes}
    return domains,dict(error_recurrence_cases=error_cases,valid_neighbor_byte_steps=byte_step_cases,
        packed_equal_initial_points=65536,pointer_step_sites=pointer_steps,
        scope='address_invariant_using_original_DrawLinearLine_algorithm_contract',
        extended_profile_ModelByteOffset_alias=witness,
        new_CPU_execution=True,CPU_execution_scope='24_header_aliases_and_2_even_to_odd_copy_arguments',
        global_mode_mask_validity_proved=False)


def line_model_byte_offset_witness(*,copy_argument=False):
    """Условные пиксели #9B8E, проверка ложного исключения заголовка из расширенного растра."""
    from CheckActionLineRaster import MODES,raster,RecordedBanks,flat_action,Simulator,get_registers,PC,SP
    from skoolkit.simutils import L
    flat=flat_action()
    counts=Counter();changed=0;store_sites=set();copy_inputs=[]
    # Проверка каждого разряда поля во всех трёх исходных режимах на строке First=220.
    for opcode,branch,table_offset,name in MODES:
        for phase in range(8):
            if copy_argument and (phase!=7 or name not in ('or','xor')):continue
            banks=[bytearray(0x4000) for _ in range(8)]
            banks[5]=bytearray(flat[0x4000:0x8000])
            banks[2]=bytearray(flat[0x8000:0xC000])
            banks[0]=bytearray(flat[0xC000:])
            memory=RecordedBanks(banks=banks,out7ffd=16)
            target=0x9B8E;old=0x54 if copy_argument else 0x55;memory[target]=old
            first=(112+phase,220);second=(113+phase,220)
            for address,point in ((0x8D2A,first),(0x8D2C,second)):
                memory[address],memory[address+1]=point
            memory[0x8D4E],memory[0x8D4F],memory[0xDE0F]=opcode,branch,table_offset
            memory[0xBFFE],memory[0xBFFF]=255,63
            expected=[bytearray(bank) for bank in memory.banks]
            reference=raster(first,second,opcode,branch,
                flat[0xE000+table_offset:0xE008+table_offset],expected[2])
            writes=list(reference['writes'])
            for address,value in ((0xDEED,0xFE),(0xDEEE,0xBF),
                    (reference['patch'][0],opcode),(reference['patch'][1],branch)):
                expected[0][address-0xC000]=value;writes.append((0,address-0xC000,value))
            bit=128>>phase
            value=old&(~bit&255) if name=='and' else old|bit if name=='or' else old^bit
            assert expected[2][target-0x8000]==value
            cpu=Simulator(memory)
            cpu.registers[:]=get_registers(dict(PC=0xDDF0,SP=0xBFFE),None,False)
            memory.writes=[];memory.recording=True
            for _ in range(512):
                pc=cpu.registers[PC]
                if pc==0x3FFF:break
                before=len(memory.writes);cpu.run()
                if any(bank==2 and offset==target-0x8000
                       for bank,offset,_ in memory.writes[before:]):store_sites.add(pc)
            else:raise AssertionError('Нет возврата рисователя для ModelByteOffset')
            memory.recording=False
            assert memory.banks==expected and Counter(memory.writes)==Counter(writes)
            assert memory[target]==value and cpu.registers[SP]==0xC000
            assert any(bank==2 and offset==target-0x8000 for bank,offset,_ in memory.writes)
            counts[name]+=1;changed+=value!=old
            # Проверка передачи результата линии, поле после пикселя не подменяется.
            if copy_argument:
                assert old==0x54 and memory[target]==0x55
                assert bytes(memory[0xD5C9:0xD5D0])==bytes.fromhex('3A8E9B6FCDE2AA')
                cpu.registers[PC]=0xD5C9;cpu.registers[SP]=0xBFFE
                before_copy=[bytearray(bank) for bank in memory.banks]
                memory.writes=[];memory.recording=True
                for _ in range(3):cpu.run()
                memory.recording=False
                assert cpu.registers[PC]==0xAAE2 and cpu.registers[SP]==0xBFFC
                assert cpu.registers[L]==0x55 and memory[target]==0x55
                before_copy[2][0x3FFC:0x3FFE]=bytes.fromhex('D0D5')
                assert memory.banks==before_copy
                assert Counter(memory.writes)==Counter(((2,0x3FFC,0xD0),(2,0x3FFD,0xD5)))
                copy_inputs.append(dict(mode=name,initial_ModelByteOffset=old,
                    after_pixel_ModelByteOffset=value,copy_entry=0xAAE2,L=cpu.registers[L],
                    SP=cpu.registers[SP],return_address=0xD5D0))
    assert counts==(Counter({'or':1,'xor':1}) if copy_argument else Counter({'and':8,'or':8,'xor':8}))
    assert changed==(2 if copy_argument else 16)
    return dict(address=0x9B8E,physical_bank=2,First=220,
        Second_values=[119] if copy_argument else list(range(112,120)),
        CPU_profiles=counts.total(),cases_by_mode=dict(counts),changed_value_cases=changed,
        observed_store_sites=sorted(store_sites),full_eight_bank_RAM_and_write_multiplicity_compared=True,
        prepared_extended_endpoints=True,normal_First_0_to_95_profile=False,
        copy_argument_profiles=copy_inputs,copy_body_executed=False,
        copy_prefix_executed=copy_argument,field_override_between_pixel_and_copy_prefix=False,
        actual_game_path_between_entries_proved=False,
        actual_game_path_to_these_endpoints_proved=False,IRQ_executed=False)


def renderer_pointer_domains(code,mapping,sites):
    """Консервативное значение DE и DE' в рисователях и выборе слота цели."""
    domains={};certificates=[]
    for name,count in (('RenderClippedRecords',2),('RenderInsideRecords',2),('FollowProjectedTarget',1)):
        path=f'Source/Action/{name}.asm'
        allocations=[row for row in mapping if row['path']==path]
        assert len(allocations)==1
        allocation=allocations[0]
        body={pc:row for pc,row in code.items() if row['slot']==allocation['slot']
              and allocation['offset']<=row['offset']<allocation['offset']+allocation['length']}
        pending=[(allocation['origin'],None,None)]
        visited=set();stores={};external=set()
        while pending:
            pc,de,alternate=pending.pop()
            if (pc,de,alternate) in visited:continue
            if pc not in body:
                external.add(pc);continue
            visited.add((pc,de,alternate))
            assert len(visited)<200000,(name,'unbounded abstract state space')
            row=body[pc];operation=row['operation'];following=pc+len(bytes.fromhex(row['hex']))
            if match:=re.fullmatch(r'LD DE,#([0-9A-F]{4})',operation):de=int(match[1],16)
            elif operation=='EXX':de,alternate=alternate,de
            elif operation=='INC E':de=None if de is None else (de&0xFF00)|((de+1)&255)
            elif operation=='DEC E':de=None if de is None else (de&0xFF00)|((de-1)&255)
            elif operation in ('INC DE','DEC DE'):
                de=None if de is None else (de+(1 if operation=='INC DE' else -1))&65535
            elif operation=='LD (DE),A':
                assert de is not None,(name,pc,'unknown DE at store')
                stores.setdefault(pc,set()).add(de)
            elif operation=='EX DE,HL' or operation=='POP DE':de=None
            elif (re.match(r'(?:LD|IN) (?:DE|D|E),',operation)
                    or re.fullmatch(r'(?:INC|DEC|RLC|RRC|RL|RR|SLA|SRA|SRL|SLL) [DE]',operation)
                    or re.fullmatch(r'(?:SET|RES) [0-7],[DE]',operation)
                    or operation in ('LDI','LDIR','LDD','LDDR')):de=None
            elif operation.startswith('CALL '):de=alternate=None
            elif operation=='RET':continue
            elif operation.startswith('RET '):pass
            elif match:=re.fullmatch(r'(JP|JR|DJNZ) (?:(NZ|Z|NC|C|M|P|PE|PO),)?#([0-9A-F]{4})',operation):
                pending.append((int(match[3],16),de,alternate))
                if match[1]!='DJNZ' and match[2] is None:continue
            else:
                assert not operation.startswith(('JP ','JR ','DJNZ ','EX ')) or operation=="EX AF,AF'",(name,pc,operation)
            pending.append((following,de,alternate))
        expected={row['PC'] for row in sites if row['source']==path}
        assert set(stores)==expected and len(stores)==count,(name,stores,expected)
        assert {pc for pc,_,_ in visited}==set(body),name
        for pc,addresses in stores.items():
            if name=='FollowProjectedTarget':assert addresses<={0x9B1B,0x9B1C,0x9B1D}
            else:assert addresses<=set(range(0x9000,0x9100))
            domains[pc]=dict(addresses=sorted(addresses),
                excludes_ModelOffset_and_ModelByteOffset=True,
                proof_kind='DE_and_alternate_DE_dataflow_all_own_branches',
                child_CALL_discards_both_known_DE_values=True,
                original_entry_code_stack_and_no_IRQ_required=True,
                arbitrary_mid_entry_or_external_exit_effects_proved=False)
        certificates.append(dict(source=path,entry=allocation['origin'],
            abstract_states=len(visited),instruction_positions_visited=len({pc for pc,_,_ in visited}),
            registered_instruction_positions=len(body),external_exits=sorted(external),store_sites=sorted(stores)))
    return domains,certificates


def fuel_and_fixed_pointer_domains(code):
    """Два результата выбора топлива и две локальные загрузки буквального адреса."""
    expected={0x74FB:'LD HL,#9C10',0x74FE:'LD A,(HL)',0x74FF:'AND A',0x7500:'RET NZ',
        0x7501:'INC HL',0x7502:'LD A,(HL)',0x7503:'RET',
        0x6844:'CALL #74FB',0x6847:'INC A',0x6848:'LD C,A',0x6849:'LD DE,(#9BD2)',
        0x684D:'INC E',0x684E:'LD A,D',0x684F:'CP E',0x6850:'JR C,#6857',
        0x6852:'LD (#9BD2),DE',0x6856:'LD (HL),C',
        0x7504:'CALL #74FB',0x7507:'LD C,A',0x7508:'DEC C',0x7509:'JP M,#6172',
        0x750C:'LD A,#00',0x750E:'INC A',0x750F:'LD (#750D),A',0x7512:'JR NZ,#752B',
        0x7514:'LD A,#00',0x7516:'INC A',0x7517:'AND #07',0x7519:'LD (#7515),A',
        0x751C:'JR NZ,#752B',0x751E:'LD (HL),C',
        0x71B1:'LD HL,#5800',0x71B4:'LD DE,#5801',0x71B7:'LD BC,#02FF',0x71BA:'LD (HL),L',
        0xE54A:'LD HL,#E507',0xE54D:'DEC (HL)'}
    for pc,operation in expected.items():assert code[pc]['operation']==operation,(pc,operation)
    selected=sorted({0x9C10 if preferred else 0x9C11 for preferred in range(256)})
    domains={pc:dict(addresses=selected,excludes_ModelOffset_and_ModelByteOffset=True,
        all_256_Preferred_values_covered=True,
        phase_immediate_values_do_not_affect_HL=True,
        original_selector_and_local_caller_path_no_IRQ_required=True,
        arbitrary_mid_path_entry_or_all_other_callers_proved=False) for pc in (0x6856,0x751E)}
    domains.update({pc:dict(addresses=[address],excludes_ModelOffset_and_ModelByteOffset=True,
        original_local_literal_pointer_prefix_and_no_IRQ_required=True,
        arbitrary_mid_prefix_entry_or_following_child_effects_proved=False)
        for pc,address in ((0x71BA,0x5800),(0xE54D,0xE507))})
    targets={0x9B8E}|{0xA106+64*index for index in range(27)}
    aliases=targets|{address+0x4000 for address in targets}
    assert all(not aliases.intersection(row['addresses']) for row in domains.values())
    return domains


def linked_record_pointer_domains(code):
    """Поля #0B/#0C выровненных записей, независимо от содержимого кода модели."""
    expected={0x6133:'LD A,C',0x6134:'CALL #E6A7',0x6137:'LD A,L',0x6138:'ADD A,#0C',
        0x613A:'LD L,A',0x613B:'SET 1,(HL)',0x613D:'DEC L',0x613E:'EX DE,HL',
        0x613F:'CALL #E6BE',0x6142:'LD (DE),A',
        0xE6A7:'LD L,#00',0xE6A9:'SRL A',0xE6AB:'RR L',0xE6AD:'SRL A',
        0xE6AF:'RR L',0xE6B1:'ADD A,#A1',0xE6B3:'LD H,A',0xE6B4:'RET',
        0xE6BE:'PUSH HL',0xE6BF:'PUSH IY',0xE6C1:'POP HL',0xE6C2:'CALL #E6C7',
        0xE6C5:'POP HL',0xE6C6:'RET',0xE6C7:'LD A,H',0xE6C8:'SUB #A1',
        0xE6CA:'SLA L',0xE6CC:'RLA',0xE6CD:'SLA L',0xE6CF:'RLA',0xE6D0:'RET',
        0x635B:'LD HL,#0000',0x635E:'LD A,L',0x635F:'OR H',0x6360:'RET Z',
        0x6361:'LD BC,#000C',0x6364:'ADD HL,BC',0x6365:'SET 0,(HL)',
        0x6367:'DEC HL',0x6368:'LD C,(HL)',0x6369:'LD (HL),#1A'}
    for pc,operation in expected.items():assert code[pc]['operation']==operation,(pc,operation)
    targets={0x9B8E}|{0xA106+64*index for index in range(27)}
    aliases=targets|{address+0x4000 for address in targets}
    result={}
    for pc,offset in ((0x613B,12),(0x6142,11)):
        addresses=[]
        for index in range(256):
            base=0xA100+64*index
            assert (base&255)+12<256
            addresses.append(base+offset)
        assert not aliases.intersection(addresses)
        result[pc]=dict(addresses=addresses,record_offset=offset,
            all_256_record_indices_covered=True,excludes_ModelOffset_and_ModelByteOffset=True,
            RecordIYToIndex_preserves_DE_by_exact_instruction_sequence=True,
            original_conversion_and_local_path_disjoint_stack_no_IRQ_required=True,
            arbitrary_mid_path_entry_proved=False)
    for pc,offset in ((0x6365,12),(0x6369,11)):
        addresses=[base+offset for base in range(64,65536,64)]
        assert not aliases.intersection(addresses)
        result[pc]=dict(record_base_alignment=64,record_offset=offset,
            nonzero_aligned_base_values_checked=1023,
            addresses_modulo_64=sorted({address&63 for address in addresses}),
            excludes_ModelOffset_and_ModelByteOffset=True,
            PendingRecord_must_be_64_byte_aligned_original_code_no_IRQ_required=True,
            zero_PendingRecord_returns_before_store=True,
            all_runtime_PendingRecord_writers_preserve_alignment_proved=False)
    return result


def queue_next_pointer_domains(code):
    """Три локальных писателя Next, только явные записи через HL, без PUSH тела узла."""
    prefixes={
        0xE45A:(0xE454,['LD L,A','LD H,#8F','LD A,(#9BA1)']),
        0xE46F:(0xE46C,['LD L,A','LD H,#8F']),
        0xE484:(0xE47B,['LD L,A','LD H,#8F','LD A,(IX+#00)','LD (IX+#00),L'])}
    domains={}
    for pc,(start,operations) in prefixes.items():
        cursor=start;verified=[]
        for operation in operations:
            row=code[cursor];assert row['operation']==operation,(cursor,operation)
            verified.append(dict(PC=cursor,operation=operation))
            cursor+=len(bytes.fromhex(row['hex']))
        assert cursor==pc and code[pc]['operation']==('LD (HL),#01' if pc==0xE46F else 'LD (HL),A')
        domains[pc]=dict(range_end_exclusive=[0x8F00,0x9000],verified_prefix=verified,
            all_256_free_offset_values_address_bounded=True,
            excludes_ModelOffset_and_ModelByteOffset=True,
            original_local_prefix_and_no_IRQ_required=True,
            indexed_predecessor_stores_and_SP_payload_writes_covered=False,
            all_queue_links_termination_or_capacity_validity_proved=False)
    return domains


def direct_print_pointer_domains(code,control_instruction):
    """LD HL,(opcode, column), INC HL, запись по xx0F при сохранённом opcode #0E."""
    assert control_instruction['address']==0xEFD5
    assert control_instruction['operation']=='LD C,#00' and control_instruction['hex']=='0e00'
    expected={0x6011:'LD A,#11',0x6013:'CALL #AB1B',0x6017:'CALL #ECF3',
        0x601A:'CALL #ED28',0x601D:'LD HL,(#EFD5)',0x6020:'INC HL',0x6021:'LD (HL),#00',
        0x602A:'LD A,#11',0x602C:'CALL #AB1B',0x6030:'CALL #ECF3',
        0x6033:'LD HL,(#EFD5)',0x6036:'INC HL',0x6037:'LD A,(HL)',
        0x6038:'INC A',0x6039:'LD (HL),A'}
    for pc,operation in expected.items():assert code[pc]['operation']==operation,(pc,operation)
    addresses=[(column<<8)+0x0F for column in range(256)]
    targets={0x9B8E}|{0xA106+64*index for index in range(27)}
    aliases=targets|{address+0x4000 for address in targets}
    assert not aliases.intersection(addresses)
    assert all(((column<<8)+0x0E)+1==address for column,address in enumerate(addresses))
    return {pc:dict(addresses=addresses,all_256_TextColumn_values_address_checked=True,
        excludes_ModelOffset_and_ModelByteOffset=True,
        CONTROL_bank1_word_read_and_opcode_EFD5_0E_preserved_required=True,
        original_load_increment_store_sequence_and_no_IRQ_required=True,
        ordinary_columns_1_to_24_write_only_ROM=True,
        every_column_value_writes_ROM=False,
        global_column_opcode_or_child_paging_validity_proved=False) for pc in (0x6021,0x6039)}


def tractor_collect_pointer_domains(code):
    """Пять локальных назначений притягивания, включая полный байтовый вид груза."""
    expected={0x731D:'LD A,(#9B1B)',0x7320:'OR A',0x7321:'RET M',0x7322:'CALL #E6A7',
        0x7325:'INC L',0x732B:'LD A,L',0x732C:'ADD A,#09',0x732E:'LD L,A',
        0x733A:'LD A,L',0x733B:'ADD A,#06',0x733D:'LD L,A',0x733E:'LD (HL),#00',
        0x7340:'SUB #10',0x7342:'LD L,A',
        0x73D2:'LD D,#00',0x73D4:'LD HL,#741D',0x73D7:'ADD HL,DE',0x73D8:'LD C,A',
        0x73D9:'LD A,(#9BD2)',0x73DC:'LD B,A',0x73DD:'LD A,(HL)',0x73DE:'POP HL',
        0x73DF:'AND #C0',0x73E1:'JR NZ,#73EB',0x73E3:'LD A,B',0x73E4:'ADD A,C',
        0x73E5:'LD B,A',0x73E6:'LD A,(#9BD3)',0x73E9:'CP B',0x73EA:'RET C',
        0x73EB:'PUSH HL',0x73EC:'LD HL,#9BD4',0x73EF:'ADD HL,DE',
        0x73F0:'EX DE,HL',0x73F1:'POP HL',0x73F2:'LD A,(DE)',0x73F3:'ADD A,C',
        0x73F4:'CP #C9',0x73F6:'RET NC',0x73F7:'LD (DE),A',0x73F8:'LD A,B',
        0x73F9:'LD (#9BD2),A',0x73FC:'LD (HL),#00',0x73FE:'INC L',
        0x73FF:'LD (HL),#80',0x7409:'LD HL,#A78C',0x740C:'SET 2,(HL)'}
    for pc,operation in expected.items():assert code[pc]['operation']==operation,(pc,operation)
    # Код знакового отказа допускает только индексы 0..127, сумма младшего байта до #10 не оборачивается.
    scale_addresses=[]
    for index in range(128):
        base=0xA100+64*index
        assert (base&255)+1+9+6<256
        scale_addresses.append(base+16)
    domains={
        0x733E:dict(addresses=scale_addresses,record_offset=16,
            nonnegative_Target0_and_original_RecordIndexToAddress_path_required=True,
            all_128_nonnegative_indices_covered=True),
        0x73F7:dict(addresses=list(range(0x9BD4,0x9CD4)),
            all_256_PickupKind_bytes_covered=True,index_is_byte_not_pair_number=True,
            original_D_zero_kind_preservation_and_local_path_required=True),
        0x740C:dict(addresses=[0xA78C],original_LD_HL_A78C_prefix_required=True)}
    for pc,offset in ((0x73FC,0),(0x73FF,1)):
        domains[pc]=dict(record_base_alignment=64,record_offset=offset,
            addresses_modulo_64=[offset],all_1024_aligned_bases_address_checked=True,
            HL_at_73EB_must_be_aligned_base_and_saved_stack_disjoint=True,
            runtime_restored_base_alignment_globally_proved=False)
    targets={0x9B8E}|{0xA106+64*index for index in range(27)}
    aliases=targets|{address+0x4000 for address in targets}
    for pc,domain in domains.items():
        addresses=domain.get('addresses')
        if addresses is None:addresses=[base+domain['record_offset'] for base in range(0,65536,64)]
        assert not aliases.intersection(addresses)
        domain.update(excludes_ModelOffset_and_ModelByteOffset=True,
            original_code_and_no_IRQ_required=True,arbitrary_mid_path_entries_proved=False)
    return domains


def frame_marker_pointer_domain(code):
    """Маркер #80 по смещению #1B выровненного курсора, без предположения о длине списка."""
    expected={0xE0D1:'LD BC,#0040',0xE0D4:'LD HL,#A100',0xE0D7:'LD (#E4A7),SP',
        0xE0DB:'JR #E0E4',0xE0E2:'EXX',0xE0E3:'ADD HL,BC',
        0xE0E4:'LD SP,HL',0xE0E5:'EX DE,HL',0xE0E6:'LD HL,#001B',
        0xE0E9:'ADD HL,DE',0xE0EA:'LD A,#80',0xE0EC:'LD (HL),A'}
    for pc,operation in expected.items():assert code[pc]['operation']==operation,(pc,operation)
    targets={0x9B8E}|{0xA106+64*index for index in range(27)}
    aliases=targets|{address+0x4000 for address in targets}
    addresses=[base+0x1B for base in range(0,65536,64)]
    assert not aliases.intersection(addresses)
    assert {(base+64)&63 for base in range(0,65536,64)}=={0}
    return {0xE0EC:dict(record_offset=0x1B,record_base_alignment=64,
        all_1024_aligned_bases_checked=True,addresses_modulo_64=[0x1B],
        excludes_ModelOffset_and_ModelByteOffset=True,
        original_first_iteration_base_and_step_verified=True,
        HL_at_E0E4_must_be_aligned_original_code_no_IRQ_required=True,
        all_child_EXX_context_preservation_and_runtime_marker_validity_proved=False)}


def candidate_list_pointer_domains(code,initial_list):
    """Локальное сохранение первого FE тремя писателями, без исключения внешнего повреждения списка."""
    assert initial_list==bytes([0xFF]*10+[0xFE])
    expected={0x64C5:'LD HL,#A01B',0x64C8:'INC HL',0x64C9:'LD A,(HL)',0x64CA:'CP #FE',
        0x64CC:'JR C,#64D1',0x64CE:'RET Z',0x64CF:'LD (HL),E',0x64D0:'RET',
        0x64D1:'EXX',0x64D2:'CALL #E6A7',0x64D5:'INC L',0x64D6:'LD A,(HL)',
        0x64D7:'CP #80',0x64D9:'EXX',0x64DA:'JP NZ,#64C8',0x64DD:'LD (HL),E',0x64DE:'RET',
        0xE9C7:'LD HL,#A01B',0xE9CA:'INC HL',0xE9CB:'LD A,(HL)',0xE9CC:'CP #FE',
        0xE9CE:'JR Z,#E9FD',0xE9D0:'INC A',0xE9D1:'JP Z,#E9CA',0xE9D4:'DEC A',
        0xE9D5:'EXX',0xE9D6:'CALL #E6A7',0xE9D9:'INC L',0xE9DA:'LD A,(HL)',
        0xE9DB:'CP #80',0xE9DD:'JR Z,#E9F7',0xE9DF:'DEC L',0xE9E0:'PUSH HL',
        0xE9E1:'POP IY',0xE9E3:'CALL #EAE9',0xE9E6:'CP #FF',0xE9E8:'JR NC,#E9F3',
        0xE9EA:'LD (#E9E7),A',0xE9ED:'EXX',0xE9EE:'LD A,(HL)',0xE9EF:'EXX',
        0xE9F0:'LD (#E9FE),A',0xE9F3:'EXX',0xE9F4:'JP #E9CA',
        0xE9F7:'EXX',0xE9F8:'LD (HL),#FF',0xE9FA:'JP #E9CA'}
    for pc,operation in expected.items():assert code[pc]['operation']==operation,(pc,operation)
    # Дети не используют EXX и не вызывают другие процедуры, альтернативный HL сохраняет курсор списка.
    child_instructions=0
    for start,end in ((0xE6A7,0xE6B5),(0xEAE9,0xEB41)):
        pc=start
        while pc<end:
            row=code[pc];operation=row['operation']
            assert operation!='EXX' and not operation.startswith(('CALL ','RST '))
            assert memory_store_kind(bytes.fromhex(row['hex'])) in (None,'implicit_stack')
            if match:=re.fullmatch(r'(?:JP|JR) (?:(?:\w+),)?#([0-9A-F]{4})',operation):
                assert start<=int(match[1],16)<end
            pc+=len(bytes.fromhex(row['hex']));child_instructions+=1
        assert pc==end
    # Проверка всех локальных значений до первого FE, граничный FE не становится назначением записи.
    cases=0
    for boundary in range(11):
        for position in range(boundary+1):
            values=[0xFE] if position==boundary else [value for value in range(256) if value!=0xFE]
            for value in values:
                for unavailable in (False,True):
                    cargo_writes=value==0xFF or value<0xFE and unavailable
                    nearest_writes=value<0xFE and unavailable
                    assert not (cargo_writes or nearest_writes) or position<boundary
                    cases+=1
            if position<boundary:
                for replacement in range(256):
                    next_boundary=position if replacement==0xFE else boundary
                    assert 0<=next_boundary<=boundary<=10
    return {pc:dict(range_end_exclusive=[0xA01C,0xA026],
        excludes_ModelOffset_and_ModelByteOffset=True,
        local_first_FE_preservation_cases=cases,child_instructions_checked=child_instructions,
        original_loop_entry_first_FE_by_A026_disjoint_stack_and_no_external_list_writes_required=True,
        these_three_loop_writers_never_replace_first_FE=True,
        replacement_FE_can_only_shorten_list=True,
        all_runtime_external_marker_writers_exhausted=False,
        arbitrary_initial_marker_loss_proved=False) for pc in (0x64CF,0x64DD,0xE9F8)}


def polygon_extra_entry_context(flow,mapping,modified,disk,entries):
    """Входы на #D1C0, отсутствие прямого ребра не подменяет доказательство отсутствия косвенного."""
    direct=[];checked=0
    code={row['address']:row for group in flow if group['name']=='Action' for row in group['instructions']}
    for group in flow:
        for row in group['instructions']:
            encoded=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(encoded)]==encoded
            checked+=1
            match=re.fullmatch(r'(CALL|JP|JR|DJNZ) (?:(\w+),)?#D1C0',row['operation'])
            if match:direct.append(dict(region=group['name'],PC=row['address'],operation=row['operation']))
    assert not direct
    padding=[row for row in mapping if row['slot']==17 and row['origin']==0xD194]
    assert len(padding)==1
    padding=padding[0]
    assert padding['length']==44 and padding['kind']=='binary_resource'
    start=entries[17]['offset']+padding['offset'];raw=disk[start:start+padding['length']]
    assert raw==bytes(44) and sha256(raw).hexdigest()==padding['sha256']
    previous=code[0xD192]
    assert previous['operation']=='JP (IX)' and previous['address']+len(bytes.fromhex(previous['hex']))==0xD194
    # Проверка владельца JP (IX) и всех прямых входов в умножитель, продолжение задаётся непосредственно перед переходом.
    multiply=[row for row in mapping if row['path']=='Source/Action/MultiplySignedScaled.asm']
    assert len(multiply)==1 and multiply[0]['origin']==0xD12C and multiply[0]['length']==0x68
    body={pc:row for pc,row in code.items() if 0xD12C<=pc<0xD194}
    cursor=0xD12C
    for pc,row in sorted(body.items()):
        assert pc==cursor
        cursor+=len(bytes.fromhex(row['hex']))
    assert cursor==0xD194
    assert [(pc,row['operation']) for pc,row in body.items() if 'IX' in row['operation']]==[(0xD192,'JP (IX)')]
    callers=[];protected=[(0xD12C,0xD194)]
    for pc,row in sorted(code.items()):
        match=re.fullmatch(r'(CALL|JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]+)',row['operation'])
        if not match or not 0xD12C<=int(match[3],16)<0xD194 or pc in body:continue
        assert row['operation']=='JP #D12C'
        continuation=pc+3;load=code[pc-4]
        assert load['operation']==f'LD IX,#{continuation:04X}'
        assert bytes.fromhex(load['hex'])==bytes.fromhex('DD21')+continuation.to_bytes(2,'little')
        assert bytes.fromhex(row['hex'])==bytes.fromhex('C32CD1')
        assert continuation in code and continuation!=0xD1C0 and not 0xD194<=continuation<0xD1C0
        owners=[part for part in mapping if part['slot']==row['slot'] and
                part['offset']<=row['offset']<part['offset']+part['length']]
        assert len(owners)==1
        callers.append(dict(jump=pc,IX_loaded_at=pc-4,continuation=continuation,source=owners[0]['path']))
        protected.append((pc-4,pc+3))
    assert [row['jump'] for row in callers]==[0x6D14,0x6D22,0x6D2F,0x6E7F,0x6E92,0x6EA5,
        0xAF51,0xAF5F,0xAF72,0xAF88,0xAF97,0xAFAB,0xAFC1,0xAFD0,0xAFE4]
    # Проверка известных изменений кодовых байтов умножителя и пар LD IX,JP.
    multiply_patches=[row for row in modified if row.get('target_region',row['region'])=='Action'
        and any(row['target']<end and row['target']+row['size']>start for start,end in protected)]
    assert not multiply_patches
    patches=[row for row in modified if row.get('target_region',row['region'])=='Action'
             and row['target']<0xD246 and row['target']+row['size']>0xD243]
    assert [(row['writer'],row['target'],row['size'],row['target_bank']) for row in patches]==[
        (0xD239,0xD244,1,0)]
    assert code[0xD234]['operation']=='SUB IYH' and code[0xD238]['operation']=='ADD A,A'
    assert code[0xD239]['operation']=='LD (#D244),A' and code[0xD243]['operation']=='JP #D100'
    targets=sorted({0xD100|((-2*difference)&255) for difference in range(1,32)})
    assert targets==list(range(0xD1C2,0xD200,2)) and 0xD1C0 not in targets
    return dict(registered_direct_control_references=direct,all_region_instructions_physically_checked=checked,
        preceding_instruction=dict(PC=0xD192,operation='JP (IX)',ordinary_fallthrough=False,
            owner='Source/Action/MultiplySignedScaled.asm'),
        multiply_return_context=dict(all_registered_direct_Action_callers=callers,
            every_IX_literal_is_address_after_JP=True,multiplier_does_not_modify_IX=True,
            all_registered_direct_returns_avoid_D1C0_and_alignment=True,
            registered_mutations_of_multiplier_or_call_prefixes=multiply_patches,
            original_local_LD_IX_then_JP_entry_no_IRQ_required=True,
            indirect_or_mid_prefix_entries_or_unregistered_writes_excluded=False),
        intervening_alignment=dict(source=padding['path'],origin=0xD194,bytes=44,all_zero=True,
                                   original_bytes_sha256=padding['sha256']),
        registered_dispatch_writer=dict(PC=0xD239,operand=0xD244,target_bank=0),
        normal_1_to_31_column_difference_targets=targets,
        original_normal_dispatch_selects_D1C0=False,
        arbitrary_IX_RET_generated_or_modified_dispatch_entries_excluded=False,
        indirect_entry_into_zero_alignment_excluded=False,
        global_unused_or_arbitrary_BC_address_bound_proved=False)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    mapping_bytes = (reports / 'SourceMap.json').read_bytes()
    indexed_bytes = (reports / 'ActionIndexedStoreInventoryInspection.json').read_bytes()
    flow = json.loads(flow_bytes)
    mapping = json.loads(mapping_bytes)
    indexed = json.loads(indexed_bytes)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    assert indexed['passed'] and indexed['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert indexed['original_disk_sha256'] == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    sites = []
    indexed_sites = set()
    counts = Counter()
    checked = 0
    # Поиск всех потенциальных записей, условие CALL не исключает его стековую запись из учёта.
    for group in flow:
        if group['name'] not in ('Action', 'ActionBoot'):
            continue
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            physical = entries[row['slot']]['offset'] + row['offset']
            assert disk[physical:physical + len(raw)] == raw
            checked += 1
            kind = memory_store_kind(raw)
            operation = row['operation']
            text_write = bool(re.match(r'LD \([^)]*\),|(?:INC|DEC) \(|(?:SET|RES) [0-7],\(|'
                r'(?:RLC|RRC|RL|RR|SLA|SRA|SRL|SLL) \(|EX \(SP\),|CALL |PUSH |RST ', operation)
                or operation in ('RLD', 'RRD', 'LDI', 'LDIR', 'LDD', 'LDDR', 'INI', 'INIR', 'IND', 'INDR'))
            assert (kind is not None) == text_write, (group['name'], row)
            if kind:
                counts[group['name'], kind] += 1
            if kind != 'indirect_data':
                continue
            if destination(raw) is not None:
                indexed_sites.add((group['name'], row['address']))
                continue
            owners = [item for item in mapping if item['slot'] == row['slot']
                      and item['offset'] <= row['offset'] < item['offset'] + item['length']]
            assert len(owners) == 1
            sites.append(dict(region=group['name'], PC=row['address'], operation=operation,
                slot=row['slot'], file_offset=row['offset'], disk_offset=physical,
                original_hex=row['hex'], source=owners[0]['path'], destination_domain_proved=False))
    # Сверка разделения с существующим независимым реестром индексных записей.
    assert indexed_sites == {(row['region'], row['PC']) for row in indexed['sites']}
    assert len(indexed_sites) == 377 and len(sites) == 151
    # Сопоставление условного адресного доказательства с конкретными позициями пиксельных записей.
    polygon_path = reports / 'ActionPolygonAddressDomainInspection.json'
    polygon_bytes = polygon_path.read_bytes()
    polygon = json.loads(polygon_bytes)
    assert polygon['passed'] and polygon['original_disk_sha256'] == manifest['sha256']
    assert polygon['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert polygon['source_script_sha256'] == sha256(
        (Path(__file__).parent / 'CheckActionPolygonAddressDomain.py').read_bytes()).hexdigest()
    certificate = polygon['ModelOffset_nonintersection']
    qualified_sites = set(certificate['qualified_pixel_sites'])
    assert len(qualified_sites) == 33 and certificate['internal_entry_not_covered_by_normal_dispatch'] == 0xD1C0
    bound = polygon['conservative_pixel_address_range']
    assert bound == [0x8000,0x9700]
    matched = set()
    for row in sites:
        if row['region'] == 'Action' and row['PC'] in qualified_sites:
            assert row['source'] == 'Source/Action/PolygonFillRows.asm' and row['operation'] == 'LD (BC),A'
            row['conditional_destination_domain'] = dict(range_end_exclusive=bound,
                excludes_ModelOffset_and_ModelByteOffset=True,
                original_prepared_convex_geometry_tables_and_no_IRQ_required=True,
                arbitrary_internal_entry_or_global_game_validity_proved=False)
            matched.add(row['PC'])
    assert matched == qualified_sites
    # Проверка всей линейной инициализации дочернего объекта, поле модели получает исходный #B8.
    action_code = {row['address']: row for group in flow if group['name'] == 'Action'
                   for row in group['instructions']}
    child = child_DE_writer(action_code)
    child_writes = {row['pc']: row for row in child['following_pointer_writes']}
    child_matched = set()
    for row in sites:
        if row['region'] == 'Action' and row['PC'] in child_writes:
            assert row['source'] == 'Source/Action/AllocateLargeEffect.asm' and row['operation'] == 'LD (DE),A'
            write = child_writes[row['PC']]
            row['conditional_destination_domain'] = dict(addresses=write['possible_destinations'],
                record_offset=write['record_offset'], constant_value=write['constant_value'],
                writes_ModelOffset=write['record_offset'] == 6,
                ModelOffset_value=0xB8 if write['record_offset'] == 6 else None,
                aligned_normal_slot_at_EA97_original_code_and_no_IRQ_required=True,
                global_slot_selection_and_arbitrary_internal_entry_proved=False)
            child_matched.add(row['PC'])
    assert child_matched == set(child_writes) and len(child_matched) == 11
    matched.update(child_matched)
    seen_domains = clip_seen_flag_domains(action_code, sites)
    for row in sites:
        if row['region'] == 'Action' and row['PC'] in seen_domains:
            assert 'conditional_destination_domain' not in row
            row['conditional_destination_domain'] = seen_domains[row['PC']]
            matched.add(row['PC'])
    boot_code = {row['address']:row for group in flow if group['name']=='ActionBoot'
                 for row in group['instructions']}
    boot_domains = bootstrap_pointer_domains(boot_code)
    boot_matched = set()
    for row in sites:
        if row['region']=='ActionBoot' and row['PC'] in boot_domains:
            assert 'conditional_destination_domain' not in row
            row['conditional_destination_domain'] = boot_domains[row['PC']]
            boot_matched.add(row['PC'])
    assert boot_matched == set(boot_domains) and len(boot_matched)==8
    # Сопоставление четырёх PC записи логарифма с наблюдением адресов во всех 256 профилях CPU.
    log_path = reports / 'ActionLogarithmTableVerification.json'
    log_bytes = log_path.read_bytes()
    logarithm = json.loads(log_bytes)
    assert logarithm['passed'] and logarithm['total_cases']==256
    assert logarithm['original_disk_sha256']==manifest['sha256']
    assert logarithm['control_flow_sha256']==sha256(flow_bytes).hexdigest()
    assert logarithm['source_script_sha256']==sha256(
        (Path(__file__).parent/'CheckActionLogarithmTable.py').read_bytes()).hexdigest()
    assert logarithm['every_profile_pointer_store_PC_and_address_order_verified']
    log_domains = {row['PC']:row['addresses'] for row in logarithm['pointer_store_destinations']}
    assert log_domains == {0x4395:[0x9100],0x4397:[0x9200],
        0x439B:list(range(0x9101,0x9200)),0x439D:list(range(0x9201,0x9300))}
    log_matched = set()
    for row in sites:
        if row['region']=='ActionBoot' and row['PC'] in log_domains:
            assert row['source']=='Source/ActionBoot/BuildLogarithmTable.asm'
            assert 'conditional_destination_domain' not in row
            row['conditional_destination_domain'] = dict(addresses=log_domains[row['PC']],
                excludes_ModelOffset_and_ModelByteOffset=True,
                certificate_kind='CPU_profiles_with_exact_RAM_and_store_PC_address_order',
                execution_profiles=256, all_initial_flags_covered=True,
                original_prepared_entry_fixed_stack_no_IRQ_required=True,
                arbitrary_stack_internal_entry_or_all_register_combinations_proved=False)
            log_matched.add(row['PC'])
    assert log_matched == set(log_domains) and len(log_matched)==4
    boot_matched.update(log_matched)
    random_domains,random_wrappers=folded_random_pointer_domains(action_code)
    random_matched=set()
    for row in sites:
        if row['region']=='Action' and row['PC'] in random_domains:
            assert row['source']=='Source/Action/StepFoldedRandom.asm'
            assert 'conditional_destination_domain' not in row
            row['conditional_destination_domain']=random_domains[row['PC']]
            random_matched.add(row['PC'])
    assert random_matched==set(random_domains)
    matched.update(random_matched)
    classifier_domains,classifier_proofs=projected_classifier_pointer_domains(action_code,mapping,sites)
    classifier_matched=set()
    for row in sites:
        if row['region']=='Action' and row['PC'] in classifier_domains:
            assert 'conditional_destination_domain' not in row
            row['conditional_destination_domain']=classifier_domains[row['PC']]
            classifier_matched.add(row['PC'])
    assert classifier_matched==set(classifier_domains)
    matched.update(classifier_matched)
    output_domains=clip_output_pointer_domains(action_code,sites)
    output_matched=set()
    for row in sites:
        if row['region']=='Action' and row['PC'] in output_domains:
            assert 'conditional_destination_domain' not in row
            row['conditional_destination_domain']=output_domains[row['PC']]
            output_matched.add(row['PC'])
    assert output_matched==set(output_domains)
    matched.update(output_matched)
    inventory_domains=stock_and_cargo_pointer_domains(action_code)
    inventory_matched=set()
    for row in sites:
        if row['region']=='Action' and row['PC'] in inventory_domains:
            assert 'conditional_destination_domain' not in row
            row['conditional_destination_domain']=inventory_domains[row['PC']]
            inventory_matched.add(row['PC'])
    assert inventory_matched==set(inventory_domains)
    matched.update(inventory_matched)
    line_domains,line_proof=line_raster_pointer_domains(action_code,sites)
    line_matched=set()
    for row in sites:
        if row['region']=='Action' and row['PC'] in line_domains:
            assert 'conditional_destination_domain' not in row
            row['conditional_destination_domain']=line_domains[row['PC']]
            line_matched.add(row['PC'])
    assert line_matched==set(line_domains)
    matched.update(line_matched)
    renderer_domains,renderer_proofs=renderer_pointer_domains(action_code,mapping,sites)
    renderer_matched=set()
    for row in sites:
        if row['region']=='Action' and row['PC'] in renderer_domains:
            assert 'conditional_destination_domain' not in row
            row['conditional_destination_domain']=renderer_domains[row['PC']]
            renderer_matched.add(row['PC'])
    assert renderer_matched==set(renderer_domains)
    matched.update(renderer_matched)
    fuel_domains=fuel_and_fixed_pointer_domains(action_code)
    fuel_matched=set()
    for row in sites:
        if row['region']=='Action' and row['PC'] in fuel_domains:
            assert 'conditional_destination_domain' not in row
            row['conditional_destination_domain']=fuel_domains[row['PC']]
            fuel_matched.add(row['PC'])
    assert fuel_matched==set(fuel_domains)
    matched.update(fuel_matched)
    link_domains=linked_record_pointer_domains(action_code)
    link_matched=set()
    for row in sites:
        if row['region']=='Action' and row['PC'] in link_domains:
            assert 'conditional_destination_domain' not in row
            row['conditional_destination_domain']=link_domains[row['PC']]
            link_matched.add(row['PC'])
    assert link_matched==set(link_domains)
    matched.update(link_matched)
    queue_domains=queue_next_pointer_domains(action_code)
    queue_matched=set()
    for row in sites:
        if row['region']=='Action' and row['PC'] in queue_domains:
            assert row['source']=='Source/Action/InsertRenderQueue.asm'
            assert 'conditional_destination_domain' not in row
            row['conditional_destination_domain']=queue_domains[row['PC']]
            queue_matched.add(row['PC'])
    assert queue_matched==set(queue_domains)
    matched.update(queue_matched)
    control_instructions=[row for group in flow if group['name']=='Controls'
                          for row in group['instructions'] if row['address']==0xEFD5]
    assert len(control_instructions)==1
    control_instruction=control_instructions[0]
    control_raw=bytes.fromhex(control_instruction['hex'])
    control_offset=entries[control_instruction['slot']]['offset']+control_instruction['offset']
    assert disk[control_offset:control_offset+len(control_raw)]==control_raw
    print_domains=direct_print_pointer_domains(action_code,control_instruction)
    print_matched=set()
    for row in sites:
        if row['region']=='Action' and row['PC'] in print_domains:
            assert 'conditional_destination_domain' not in row
            row['conditional_destination_domain']=print_domains[row['PC']]
            print_matched.add(row['PC'])
    assert print_matched==set(print_domains)
    matched.update(print_matched)
    tractor_domains=tractor_collect_pointer_domains(action_code)
    tractor_matched=set()
    for row in sites:
        if row['region']=='Action' and row['PC'] in tractor_domains:
            assert row['source']=='Source/Action/RequestAimOrCollectTarget.asm'
            assert 'conditional_destination_domain' not in row
            row['conditional_destination_domain']=tractor_domains[row['PC']]
            tractor_matched.add(row['PC'])
    assert tractor_matched==set(tractor_domains)
    matched.update(tractor_matched)
    marker_domains=frame_marker_pointer_domain(action_code)
    marker_matched=set()
    for row in sites:
        if row['region']=='Action' and row['PC'] in marker_domains:
            assert row['source']=='Source/Action/RenderSceneFrame.asm'
            assert 'conditional_destination_domain' not in row
            row['conditional_destination_domain']=marker_domains[row['PC']]
            marker_matched.add(row['PC'])
    assert marker_matched==set(marker_domains)
    matched.update(marker_matched)
    initial_candidate_list=disk[entries[17]['offset']+0x401C:entries[17]['offset']+0x4027]
    candidate_domains=candidate_list_pointer_domains(action_code,initial_candidate_list)
    candidate_matched=set()
    for row in sites:
        if row['region']=='Action' and row['PC'] in candidate_domains:
            assert 'conditional_destination_domain' not in row
            row['conditional_destination_domain']=candidate_domains[row['PC']]
            candidate_matched.add(row['PC'])
    assert candidate_matched==set(candidate_domains)
    matched.update(candidate_matched)
    # Сопоставление пяти PC распаковщика с полной физической CPU-проверкой штатного PANEL.
    panel_path=reports/'ActionPanelUnpackDomainVerification.json'
    panel_bytes=panel_path.read_bytes();panel=json.loads(panel_bytes)
    assert panel['passed'] and panel['original_disk_sha256']==manifest['sha256']
    assert panel['control_flow_sha256']==sha256(flow_bytes).hexdigest()
    assert panel['source_script_sha256']==sha256(
        (Path(__file__).parent/'CheckActionPanelUnpackDomain.py').read_bytes()).hexdigest()
    assert panel['destination']==0xC000 and panel['unpacked_size']==0x1B00
    assert len(panel['profiles'])==8 and {p['upper_bank'] for p in panel['profiles']}==set(range(8))
    unpack_sites={0xAB5F,0xABE0,0xAC0B,0xAC0D,0xAC32}
    for profile in panel['profiles']:
        assert profile['ModelOffset_and_ModelByteOffset_writes']==0
        assert profile['full_eight_bank_RAM_compared']
        assert {event['PC'] for event in profile['pointer_store_sites']}==unpack_sites
        for event in profile['pointer_store_sites']:
            assert event['executed_stores']>0 and event['physical_banks']==[profile['upper_bank']]
            assert 0<=event['minimum_bank_offset']<=event['maximum_bank_offset']<0x1B00
    unpack_matched=set()
    for row in sites:
        if row['region']=='Action' and row['PC'] in unpack_sites:
            assert row['source']=='Source/Action/UnpackResource.asm'
            assert 'conditional_destination_domain' not in row
            row['conditional_destination_domain']=dict(virtual_range_end_exclusive=[0xC000,0xDB00],
                tested_upper_banks=list(range(8)),excludes_ModelOffset_and_ModelByteOffset=True,
                certificate_kind='CPU_PANEL_all_eight_upper_banks_all_RAM_compared',
                original_PANEL_source_destination_and_fixed_stack_profile_required=True,
                legacy_temporary_callers_other_resources_or_corrupted_headers_covered=False)
            unpack_matched.add(row['PC'])
    assert unpack_matched==unpack_sites
    matched.update(unpack_matched)
    modified_bytes=(reports/'ModifiedCode.json').read_bytes()
    extra_context=polygon_extra_entry_context(flow,mapping,json.loads(modified_bytes),disk,entries)
    extra_rows=[row for row in sites if row['region']=='Action' and row['PC']==0xD1C0]
    assert len(extra_rows)==1 and 'conditional_destination_domain' not in extra_rows[0]
    extra_rows[0]['unqualified_entry_context']=extra_context
    owners = Counter(row['source'] for row in sites)
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), source_map_sha256=sha256(mapping_bytes).hexdigest(),
        indexed_store_report_sha256=sha256(indexed_bytes).hexdigest(),
        modified_code_registry_sha256=sha256(modified_bytes).hexdigest(),
        helper_source_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
            for name in ('InspectActionIndexedStoreInventory.py', 'InspectInterfaceFlagAccessors.py',
                         'InspectActionClassCodeWriters.py', 'CheckActionLineRaster.py')},
        instructions_physically_checked=checked,
        write_site_counts=[dict(region=region, kind=kind, count=count)
                           for (region, kind), count in sorted(counts.items())],
        indirect_sites=528, indexed_sites=377, nonindexed_indirect_sites=len(sites),
        nonindexed_owners=[dict(source=source, count=count) for source, count in sorted(owners.items())],
        polygon_address_certificate_report_sha256=sha256(polygon_bytes).hexdigest(),
        allocated_child_ModelOffset_writer=child['ModelOffset_writer'],
        allocated_child_ModelOffset_value=child['ModelOffset_value'],
        clip_SeenFlags_conditional_store_sites=len(seen_domains),
        bootstrap_conditional_store_sites=len(boot_matched),
        logarithm_pointer_CPU_certificate_report_sha256=sha256(log_bytes).hexdigest(),
        folded_random_qualified_wrappers=random_wrappers,
        projected_classifier_H_dataflow_certificates=classifier_proofs,
        clip_output_conditional_store_sites=len(output_domains),
        stock_and_cargo_qualified_pointer_sites=len(inventory_domains),
        linear_raster_address_invariant=line_proof,
        renderer_DE_dataflow_certificates=renderer_proofs,
        fuel_and_literal_pointer_store_sites=len(fuel_domains),
        linked_record_qualified_pointer_store_sites=len(link_domains),
        queue_next_nonindexed_store_sites=len(queue_domains),
        direct_print_nonindexed_store_sites=len(print_domains),
        tractor_collect_qualified_pointer_store_sites=len(tractor_domains),
        render_frame_marker_conditional_store_sites=len(marker_domains),
        candidate_list_local_marker_store_sites=len(candidate_domains),
        PANEL_pointer_CPU_certificate_report_sha256=sha256(panel_bytes).hexdigest(),
        PANEL_profile_qualified_unpack_pointer_sites=len(unpack_matched),
        nonindexed_sites_with_conditional_address_certificate=len(matched)+len(boot_matched),
        nonindexed_sites_without_conditional_address_certificate=len(sites)-len(matched)-len(boot_matched),
        sites=sites, raw_and_mnemonic_store_classification_agree=True,
        address_domains_and_ModelOffset_aliases_not_yet_proved=True,
        unchanged_registered_opcodes_required=True,
        generated_code_modified_opcodes_IRQ_NMI_writes_exhausted=False,
        no_global_parity_or_unused_field_claim=True, CPU_execution=True,
        CPU_execution_scope='24_header_aliases_and_2_even_to_odd_copy_arguments',assembly_executed=False)
    return report


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/ActionPointerStoresInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: result[key] for key in
        ('passed', 'instructions_physically_checked', 'indirect_sites', 'indexed_sites', 'nonindexed_indirect_sites')}))
