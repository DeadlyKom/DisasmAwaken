"""Свёртка ResetFlightContext и условная косвенная запись opcode 02.

Документация: ../../../Docs/ModifiedOpcodeDomains.md#opcode-планировщика-из-свёртки-ключа
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckActionParameterActivation import flat_action
from CheckActionTextQueueCalls import Memory,Ports
from CheckControlsTextQueue import base_memory
from CheckEffects import memory_image
from CheckMusic import ROOT,Simulator,get_registers,PC,SP
from InspectZ80 import decoder
from skoolkit.simutils import A,B,C


def check(*, counter_observer=None):
    counter_context=None
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={r['slot']:r for r in manifest['entries']}
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    codes={g['name']:{r['address']:r for r in g['instructions']} for g in json.loads(flow_bytes)}
    action=flat_action()
    controls=base_memory()
    bank_template=[bytearray(0x4000) for _ in range(8)]
    for bank,address in ((5,0x4000),(2,0x8000),(0,0xC000)):
        bank_template[bank][:]=action[address:address+0x4000]
    bank_template[1][:]=controls[0xC000:]
    voxel=memory_image()
    bank_template[3][:]=bytes(voxel[0xC000:])
    objects_entry=entries[24]
    objects=disk[objects_entry['offset']:objects_entry['offset']+objects_entry['allocated_length']]
    assert sha256(objects).hexdigest()==objects_entry['sectors_sha256']
    bank_template[4][:len(objects)]=objects
    # Проверка всех команд свёртки и допуска планировщика по диску и исполняемым снимкам.
    instruction_count=0
    for region,first,last,flat in (('Controls',0xDDFB,0xDE0A,controls),('Action',0x7B58,0x7B66,action)):
        for pc,row in codes[region].items():
            if not first<=pc<last:
                continue
            raw=bytes.fromhex(row['hex'])
            offset=entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)]==raw==bytes(flat[pc:pc+len(raw)])
            instruction_count+=1
    assert bytes(action[0x7B58:0x7B66])==bytes.fromhex('3e800f32597bd0003e003df2a879')
    assert action[0x688B]==0

    class WatchedMemory(Memory):
        observing=False
        def __setitem__(self,address,value):
            if self.observing:
                assert isinstance(address,int)
                bank=5 if address<0x8000 else 2 if address<0xC000 else self.o7ffd&7
                self.events.append((self.cpu.registers[PC],bank,address,value))
            super().__setitem__(address,value)

    selectors=[]
    chosen=None
    expected_operations={1:'LD BC,#3D00',2:'LD (BC),A',3:'INC BC',4:'INC B',
        5:'DEC B',6:'LD B,#00',7:'RLCA',0xC9:'RET'}
    for fold in range(8):
        memory=WatchedMemory(banks=[bytearray(b) for b in bank_template],out7ffd=0x11)
        cpu=Simulator(memory)
        memory.cpu=cpu
        cpu.registers[:]=get_registers(dict(PC=0xDDFB,SP=0xBFFE,HL=fold,DE=0,BC=0),None,False)
        before=[bytearray(b) for b in memory.banks]
        memory.events=[]
        memory.observing=True
        # Исполнение исходной свёртки до вызова следующего построителя параметров.
        for _ in range(20):
            if cpu.registers[PC]==0xDE0A:
                break
            cpu.run()
        else:
            raise AssertionError(('Свёртка не завершилась',fold))
        memory.observing=False
        opcode=fold if fold else 0xC9
        assert memory.events==[(0xDE07,5,0x7B60,opcode)]
        assert cpu.registers[A]==opcode and cpu.registers[B]*256+cpu.registers[C]==opcode
        before[5][0x3B60]=opcode
        assert memory.banks==before and memory[0x7B61]==0
        flat=[memory[address] for address in range(65536)]
        decoded,*_=decoder(flat).disassemble(0x7B60,0x7B61,'h')
        assert decoded.operation==expected_operations[opcode]
        selectors.append(dict(prepared_HL=fold,prepared_DE=0,fold=fold,opcode=opcode,
            decoded_operation=decoded.operation,decoded_bytes=bytes(decoded.bytes).hex()))
        if fold==2:
            chosen=memory
    assert chosen is not None
    memory=chosen
    memory.out7ffd(0x10)
    cpu=Simulator(memory)
    memory.cpu=cpu
    assert memory[0x7B59]==0x80 and memory[0x7B60]==2 and memory[0x7B61]==0
    phases=[]
    for number in range(1,9):
        # Подготовка адреса возврата для отдельного модельного вызова.
        memory[0xBFFE]=0xFF
        memory[0xBFFF]=0x3F
        before=[bytearray(b) for b in memory.banks]
        old_phase=memory[0x7B59]
        cpu.registers[:]=get_registers(dict(PC=0x7B58,SP=0xBFFE,BC=0x688B,AF=0),None,False)
        memory.events=[]
        memory.observing=True
        # Повторные допуски используют одну память, opcode, фазу и счётчик между вызовами не подставляют.
        for _ in range(20):
            if cpu.registers[PC] in (0x3FFF,0x79A8,0x7B66):
                break
            cpu.run()
        else:
            raise AssertionError(('Не завершился допуск планировщика',number))
        memory.observing=False
        phase=(old_phase>>1)|((old_phase&1)<<7)
        expected=[(0x7B5B,5,0x7B59,phase)]
        before[5][0x3B59]=phase
        if number<8:
            assert cpu.registers[PC]==0x3FFF and cpu.registers[SP]==0xC000
            assert memory[0x688B]==0
        else:
            expected.append((0x7B60,5,0x688B,0x80))
            before[5][0x288B]=0x80
            assert cpu.registers[PC]==0x79A8 and cpu.registers[SP]==0xBFFE
            assert memory[0x688B]==0x80 and cpu.registers[A]==0x7F
        assert memory.events==expected and memory.banks==before
        assert memory[0x7B60]==2 and memory[0x7B61]==0
        phases.append(dict(call=number,old_phase=old_phase,new_phase=phase,stop_PC=cpu.registers[PC],
            wide_count=memory[0x688B],writes=[dict(PC=p,bank=b,address=a,value=v) for p,b,a,v in memory.events]))
    # Проверка исходных байтов радара, хвоста кадра, главного цикла и настоящего paging перед составным исполнением.
    bridge_instruction_count=0
    for region,first,last,flat in (('Controls',0xE291,0xE65D,controls),
        ('Action',0xA859,0xA86A,action),('Action',0xAABE,0xAAC4,action),
        ('Action',0xAB1B,0xAB23,action)):
        for pc,row in codes[region].items():
            if first<=pc<last:
                raw=bytes.fromhex(row['hex'])
                offset=entries[row['slot']]['offset']+row['offset']
                assert disk[offset:offset+len(raw)]==raw==bytes(flat[pc:pc+len(raw)])
                bridge_instruction_count+=1
    # Проверка получения и физической записи трёх старших байтов без переполнения, матрица подготовлена моделью.
    producer_instructions=0
    for first,last in ((0xAF43,0xAFF5),(0xD12C,0xD194),(0xE14C,0xE1B9)):
        for pc,row in codes['Action'].items():
            if first<=pc<last:
                raw=bytes.fromhex(row['hex'])
                offset=entries[row['slot']]['offset']+row['offset']
                assert disk[offset:offset+len(raw)]==raw==bytes(action[pc:pc+len(raw)])
                producer_instructions+=1
    m=WatchedMemory(banks=[bytearray(b) for b in bank_template],out7ffd=0x10)
    matrix=((-78,-78,0),(70,69,0),(-85,-85,0))
    coefficient_addresses=((0xCB3E,0xCB54,0xCB6F),(0xCB8B,0xCBA1,0xCBBC),(0xCBD8,0xCBEE,0xCC09))
    for address in (0xAF48,0xAF56,0xAF69):
        m[address]=0
        m[address+1]=0x60
    for addresses,values in zip(coefficient_addresses,matrix):
        for address,value in zip(addresses,values):
            m[address]=value&255
    s=Simulator(m)
    m.cpu=s
    s.registers[:]=get_registers(dict(PC=0xAF43,IY=0xE14C,IX=0xABCD,SP=0xBFFE,
        **{'^HL':0xA100,'^BC':0x0040}),None,False)
    m.events=[]
    m.observing=True
    transform_flags=None
    for _ in range(3000):
        if s.registers[PC]==0xE14C:
            transform_flags=s.registers[1]
            assert not transform_flags&4
        if s.registers[PC]==0xE0E2:
            break
        s.run()
    else:
        raise AssertionError('Не завершилась запись преобразованной позиции')
    m.observing=False
    assert transform_flags is not None
    output_words=[m[a]+256*m[a+1] for a in (0xD9B6,0xD7C4,0xD7A2)]
    record_words=[m[a]+256*m[a+1] for a in (0xA11A,0xA11C,0xA11E)]
    assert output_words==record_words==[0x8B01,0x6840,0x8081]
    record_writes=[(bank,address,value) for pc,bank,address,value in m.events if 0xA11A<=address<0xA120]
    # Проверка порядка присваиваний памяти этой CPU-моделью, порядок шинных тактов PUSH не моделируется.
    assert record_writes==[(2,0xA11E,0x81),(2,0xA11F,0x80),(2,0xA11C,0x40),
        (2,0xA11D,0x68),(2,0xA11A,1),(2,0xA11B,0x8B)],record_writes
    producer=dict(input_words=[0x6000]*3,prepared_matrix=[list(row) for row in matrix],
        original_instructions_checked=producer_instructions,output_words=output_words,
        record_words=record_words,model_record_assignment_order=record_writes,record_base_fixture=0xA100,
        Z80_bus_cycle_write_order_proved=False,
        transform_PV_clear=True,real_RenderSceneFrame_continuation_executed=True,
        stored_before_negative_depth_rejection=True,stopped_before_AdvanceRecord=True,
        component_high_magnitude_below_render_limit_0x70=True,
        matrix_is_prepared_not_proved_reachable_from_game_basis=True,
        full_RenderSceneFrame_initialization_and_game_path_proved=False)
    produced_banks=[bytearray(b) for b in m.banks]
    # Проверка исходного поворота и переноса коэффициентов перед получением позиции PLAYER-профиля.
    rotation_instruction_count=0
    for region,first,last,flat in (('Action',0xADB7,0xADC5,action),
        ('Action',0xE05D,0xE0C0,action),('Voxel',0xE500,0xEA00,voxel)):
        for pc,row in codes[region].items():
            if first<=pc<last:
                raw=bytes.fromhex(row['hex'])
                offset=entries[row['slot']]['offset']+row['offset']
                assert disk[offset:offset+len(raw)]==raw==bytes(flat[pc:pc+len(raw)])
                rotation_instruction_count+=1
    def produce_rotated_record(rotation_angles,input_words,expected_basis,expected_coefficients,expected_record):
        m=WatchedMemory(banks=[bytearray(b) for b in bank_template],out7ffd=0x10)
        initial_basis=[m[a]+256*m[a+1] for a in range(0x9B00,0x9B12,2)]
        assert initial_basis==[0x7FFF,0,0,0,0x7FFF,0,0,0,0x7FFF]
        for address,value in zip(range(0x9B12,0x9B15),rotation_angles):
            m[address]=value
        m[0xBFFE],m[0xBFFF]=0xFF,0x3F
        s=Simulator(m)
        m.cpu=s
        ports=Ports(m)
        s.set_tracer(ports)
        s.registers[:]=get_registers(dict(PC=0xADB7,SP=0xBFFE,IY=0),None,False)
        s.run(0xADB7,0x3FFF)
        rotated_basis=[m[a]+256*m[a+1] for a in range(0x9B00,0x9B12,2)]
        assert rotated_basis==expected_basis
        assert ports.events==[(0x7FFD,0x13),(0x7FFD,0x10)] and m.o7ffd==0x10
        s.run(0xE05D,0xE0C0)
        copied_coefficients=[[m[a] for a in row] for row in coefficient_addresses]
        assert copied_coefficients==expected_coefficients
        # Подготовка только входного вектора, матрица и выходная позиция создаются инструкциями игры.
        for address,value in zip((0xAF48,0xAF56,0xAF69),input_words):
            assert abs((value>>8) if value<0x8000 else (value>>8)-256)<0x70
            m[address],m[address+1]=value&255,value>>8
        s.registers[:]=get_registers(dict(PC=0xAF43,SP=0xBFFE,IY=0xE14C,
            **{'^HL':0xA100,'^BC':0x40}),None,False)
        m.events=[]
        m.observing=True
        reached_render=False
        for _ in range(3000):
            if s.registers[PC]==0xE14C:
                assert not s.registers[1]&4
                reached_render=True
            if s.registers[PC]==0xE0E2:
                break
            s.run()
        else:
            raise AssertionError('Не завершился производитель позиции')
        m.observing=False
        record=[m[a]+256*m[a+1] for a in (0xA11A,0xA11C,0xA11E)]
        assert reached_render and record==expected_record
        producer=dict(initial_basis=initial_basis,prepared_angles=list(rotation_angles),prepared_initial_IY=0,
            rotated_basis=rotated_basis,copied_coefficients=copied_coefficients,input_words=list(input_words),
            record_words=record,rotation_and_copy_original_instructions_checked=rotation_instruction_count,
            actual_banked_rotation_coefficient_copy_and_record_store_executed=True,
            matrix_and_position_not_directly_prepared=True,
            angle_seed_vector_joint_game_reachability_and_full_frame_proved=False)
        return producer,[bytearray(b) for b in m.banks]
    player_producer,player_produced_banks=produce_rotated_record((176,17,151),(27800,27784,27401),
        [33791,58818,3497,59836,10415,35178,4773,35274,54142],
        [[131,233,18],[229,40,137],[13,137,211]],[0x9182,0xA781,0x8082])
    marker_producer,marker_produced_banks=produce_rotated_record((254,85,200),(27684,25969,27999),
        [61027,32059,4518,15417,6386,37599,37175,64011,49366],
        [[238,60,145],[125,24,250],[17,146,192]],[0xC180,0x7781,0x8082])
    # Проверка физического End05, 32 байта указателей и восемь байтов первой строки предшествуют ограничителю.
    spawn_map=next(r for r in json.loads((reports/'SourceMap.json').read_bytes())
        if r['path']=='Source/Action/Data/SpawnTemplates.asm')
    assert spawn_map['slot']==17 and spawn_map['origin']==0x7799 and spawn_map['length']==192
    marker_offset=spawn_map['offset']+32+8
    marker_disk_offset=entries[17]['offset']+marker_offset
    assert 0x7799+32+8==0x77C1 and disk[marker_disk_offset:marker_disk_offset+2]==bytes.fromhex('ff80')
    assert marker_produced_banks[5][0x37C1:0x37C3]==bytes.fromhex('ff80')
    bridges=[]
    for radar_phase,target_address,free_slot in (
        [(phase,0x688B,False) for phase in range(16)]+[(0,0xA791,False),(0,0x77C1,False),(0,0x77C1,True)]):
        source_banks={0x688B:produced_banks,0xA791:player_produced_banks,0x77C1:marker_produced_banks}[target_address]
        m=WatchedMemory(banks=[bytearray(b) for b in source_banks],out7ffd=0x11)
        s=Simulator(m)
        m.cpu=s
        s.registers[:]=get_registers(dict(PC=0xDDFB,SP=0xBFFE,HL=2,DE=0,BC=0),None,False)
        m.events=[]
        for _ in range(20):
            if s.registers[PC]==0xDE0A:
                break
            s.run()
        assert s.registers[PC]==0xDE0A and m[0x7B60]==2
        # Подготовка заголовка и маркера, шесть байтов позиции уже записаны настоящим продолжением рендера.
        expected_record={0x688B:producer,0xA791:player_producer,0x77C1:marker_producer}[target_address]['record_words']
        assert [m[a]+256*m[a+1] for a in (0xA11A,0xA11C,0xA11E)]==expected_record
        original_target=m[target_address]
        assert original_target==(0xFF if target_address==0x77C1 else 0)
        if target_address==0x77C1:
            assert m[0x77C2]==0x80
        fixtures={0xA78F:0,0xA790:0,0xE2B0:0,0xE2BC:radar_phase,0xA101:1,
            0xA112:0,0xA140:0x80,0xA141:0x80}
        if free_slot:
            fixtures.update({0xA140:0,0xA141:0x80,0xA158:0,0xA180:0x80,0xA181:0x80})
        for address,value in fixtures.items():
            m[address]=value
        ports=Ports(m)
        s.set_tracer(ports)
        calls=[]
        for number in range(1,9):
            m.out7ffd(0x11)
            # Подготовка рамки возврата радара в хвост кадра и кадра в MainLoop.
            for address,value in ((0xBFFC,0xBE),(0xBFFD,0xAA),(0xBFFE,0x5C),(0xBFFF,0xA8)):
                m[address]=value
            s.registers[:]=get_registers(dict(PC=0xE291,SP=0xBFFC,BC=0),None,False)
            m.events=[]
            m.observing=True
            milestones=[]
            for _ in range(30000):
                pc=s.registers[PC]
                if pc in (0xAABE,0xA85C,0xA859,0xA85E,0xA867,0x7B58):
                    assert s.registers[B]*256+s.registers[C]==target_address
                    milestones.append(pc)
                if pc in (0xA86A,0x79A8,0x7B66):
                    break
                s.run()
            else:
                raise AssertionError(('Не завершилась цепочка радара',radar_phase,number))
            m.observing=False
            assert milestones==[0xAABE,0xA85C,0xA859,0xA85E,0xA867,0x7B58]
            assert m.o7ffd==0x10 and s.registers[B]*256+s.registers[C]==target_address
            target_writes=[e for e in m.events if e[2]==target_address]
            if number<8:
                assert not target_writes and m[target_address]==original_target
                assert s.registers[PC]==0xA86A and s.registers[SP]==0xBFFE
            else:
                target_bank=5 if target_address<0x8000 else 2
                assert target_writes==[(0x7B60,target_bank,target_address,0x80)] and m[target_address]==0x80
                assert s.registers[PC]==0x79A8 and s.registers[SP]==0xBFFC
            assert m[0x7B60]==2 and m[0x7B61]==0
            calls.append(dict(call=number,stop_PC=s.registers[PC],BC=s.registers[B]*256+s.registers[C],
                milestones=milestones,wide_count=m[0x688B],spawn_phase=m[0x7B59],
                target_address=target_address,target_value=m[target_address],target_writes=target_writes))
        assert ports.events==[(0x7FFD,0x10)]*8
        if target_address==0x688B:
            bridges.append(dict(radar_phase=radar_phase,calls=calls))
            if radar_phase==0:
                counter_context=(s,m,disk,entries,codes)
        elif target_address==0xA791:
            player_byte_witness=dict(target_address=target_address,physical_bank=2,radar_phase=radar_phase,
                CPU_produced_X_high=0x91,CPU_produced_Y_high=0xA7,CPU_produced_Depth_high=0x80,calls=calls,
                BC_not_prepared_between_radar_and_schedule=True,real_frame_tail_and_MainLoop_executed=True,
                producer=player_producer,object_coordinates_prepared_not_computed=False,
                field_role_and_native_reachability_proved=False)
        elif not free_slot:
            # Проверка исходного отказа создания после записи, контекст восьмой передачи не подменяется.
            assert s.registers[PC]==0x79A8 and s.registers[SP]==0xBFFC
            m.events=[]
            m.observing=True
            tail_visited=[]
            for _ in range(1000):
                pc=s.registers[PC]
                if pc==0xA86A:
                    break
                row=codes['Action'][pc]
                raw=bytes.fromhex(row['hex'])
                offset=entries[row['slot']]['offset']+row['offset']
                assert disk[offset:offset+len(raw)]==raw==bytes(m[pc:pc+len(raw)])
                tail_visited.append(pc)
                if pc==0x79CF:
                    assert s.registers[1]&0x40 and s.registers[A]==0x80
                    assert s.registers[10]*256+s.registers[11]==0xA140
                s.run()
            else:
                raise AssertionError('Продолжение планировщика не вернулось после отказа поиска')
            m.observing=False
            assert s.registers[PC]==0xA86A and s.registers[SP]==0xBFFE
            assert all(pc in tail_visited for pc in (0x79A8,0x79CC,0xE9A1,0x79CF))
            non_stack_writes=[event for event in m.events if event[2] not in (0xBFFA,0xBFFB)]
            assert non_stack_writes==[(0x79A8,5,0x7B61,0x7F)]
            assert m[0x77C1]==m[0x77C2]==0x80
            failure_tail=dict(start=0x79A8,stop=s.registers[PC],SP=s.registers[SP],
                visited_original_instructions=tail_visited,non_stack_writes=non_stack_writes,
                final_Count_operand=m[0x7B61],no_free_record_marker=0xA140,
                registers_or_memory_reassigned_after_eighth_handoff=False,
                free_record_success_path_executed=False)
            marker_byte_witness=dict(target_address=target_address,physical_bank=5,radar_phase=radar_phase,
                field='SpawnTemplates.End05.Unknown00',original_value=original_target,after_value=m[target_address],
                original_source_slot=17,original_file_offset=marker_offset,original_disk_offset=marker_disk_offset,
                EndCode_address=0x77C2,EndCode_after=m[0x77C2],calls=calls,producer=marker_producer,
                original_allocation_failure_tail=failure_tail,
                BC_not_prepared_between_radar_and_schedule=True,
                real_frame_tail_and_MainLoop_executed=True,
                field_role_and_joint_native_reachability_proved=False)
            assert m[0x77C2]==0x80
        else:
            # Проверка успешного пути со свободной записью, подготовленной до восьми передач радара.
            assert target_address==0x77C1 and s.registers[PC]==0x79A8
            mutations=json.loads((reports/'ModifiedCode.json').read_bytes())
            mutable={region:set() for region in codes}
            for mutation in mutations:
                region=mutation.get('target_region')
                if region in mutable:
                    mutable[region].update(range(mutation['target'],mutation['target']+mutation['size']))
            m.events=[]
            m.observing=True
            visited=set()
            success_steps=0
            for _ in range(100000):
                pc=s.registers[PC]
                if pc==0xA86A:
                    break
                region='Action' if pc<0xC000 else {0:'Action',1:'Controls',3:'Voxel',4:'ThreeD'}[m.o7ffd&7]
                row=codes[region][pc]
                raw=bytes.fromhex(row['hex'])
                offset=entries[row['slot']]['offset']+row['offset']
                assert disk[offset:offset+len(raw)]==raw
                runtime=bytes(m[pc:pc+len(raw)])
                assert all(a==b or pc+i in mutable[region] for i,(a,b) in enumerate(zip(raw,runtime)))
                visited.add((region,pc))
                success_steps+=1
                if pc==0x79CF:
                    assert not s.registers[1]&0x40
                    assert s.registers[10]*256+s.registers[11]==0xA140
                s.run()
            else:
                raise AssertionError('Успешная ветвь создания не вернулась в MainLoop')
            m.observing=False
            assert s.registers[SP]==0xBFFE and m.o7ffd==0x10
            assert m[0x77C1]==m[0x77C2]==0x80
            assert m[0xA141]!=0x80 and m[0xA152]==m[0x7A6A]==0
            assert m[0xA180]==m[0xA181]==0x80 and m[0x7B61]==0x7F
            assert any(0xA140<=event[2]<0xA180 for event in m.events)
            marker_success_witness=dict(target_address=0x77C1,physical_bank=5,
                free_record=0xA140,list_end_marker=0xA180,producer=marker_producer,calls=calls,
                instruction_steps=success_steps,
                visited_instruction_addresses=[dict(region=region,address=pc) for region,pc in sorted(visited)],
                writes=m.events,stop_PC=s.registers[PC],final_SP=s.registers[SP],
                record_after=bytes(m[0xA140:0xA180]).hex(),
                End05_after=bytes(m[0x77C1:0x77C3]).hex(),
                created_ClassCode=m[0xA152],list_end_marker_after=bytes(m[0xA180:0xA182]).hex(),
                Count_operand_after=m[0x7B61],creation_port_writes=ports.events[8:],
                original_OBJECT3D_sectors_sha256=objects_entry['sectors_sha256'],
                original_OBJECT3D_sectors_loaded=True,
                registers_or_memory_reassigned_after_eighth_handoff=False,
                joint_native_reachability_and_all_creation_paths_proved=False)
    report=dict(passed=True,source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_instructions_checked=instruction_count,selector_cases=8,selectors=selectors,
        selector_opcode_domain=[1,2,3,4,5,6,7,0xC9],eight_representative_seed_words_not_all_32bit_combinations=True,
        opcode_02_from_real_selector=True,schedule_calls=8,phases=phases,
        caller_BC_fixture=0x688B,wide_count_written_value=0x80,write_PC=0x7B60,write_physical_bank=5,
        all_eight_RAM_banks_and_write_events_compared=True,
        original_phase_and_count_not_reassigned_between_schedule_calls=True,
        ResetFlightContext_prefix_only=True,bank_switch_between_prefixes_prepared=True,
        natural_caller_BC_and_full_ResetFlightContext_or_scheduler_body_proved=False,
        nonzero_count_operand_other_opcode_execution_and_IRQ_exhausted=False,
        radar_handoff_original_instructions_checked=bridge_instruction_count,
        radar_handoff_profiles=bridges,radar_handoff_profile_count=16,radar_handoff_calls=128,
        radar_handoff_BC_derived_from_CPU_produced_object_position=True,
        radar_handoff_position_bytes_not_reassigned_after_producer=True,
        radar_handoff_CPU_producer_banks_cloned_for_each_radar_phase=True,
        radar_handoff_no_register_reassignment_between_radar_and_schedule=True,
        radar_handoff_real_paging_tail_MainLoop_and_UpdateFrame_prefix_executed=True,
        radar_handoff_object_header_marker_and_stack_prepared=True,
        radar_handoff_basis_coefficients_prepared_not_natively_proved=True,
        radar_handoff_full_intervening_frames_or_natural_object_creation_proved=False,
        transformed_record_producer_witness=producer,
        player_panel_Byte0_conditional_writer=player_byte_witness,
        spawn_template_End05_low_byte_conditional_writer=marker_byte_witness,
        spawn_template_End05_writer_success_tail=marker_success_witness,
        CPU_execution=True,IRQ_executed=False,assembly_executed=False,native_execution=False)
    (reports/'SpawnGateOpcodeVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    if counter_observer is not None:
        assert counter_context is not None
        counter_observer(*counter_context)
    return report


if __name__=='__main__':
    result=check()
    print(json.dumps(dict(passed=True,selector_cases=result['selector_cases'],schedule_calls=result['schedule_calls'],
        write_PC=result['write_PC'],wide_count=result['wide_count_written_value'])))
