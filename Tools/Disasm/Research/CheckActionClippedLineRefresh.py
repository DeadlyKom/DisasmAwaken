"""Полный DBBD для B2,00,05,00, точные R, полные M1, регистры и RAM.

Документация: ../../../Docs/ActionOverlayPair.md#счёт-r-фиксированной-линии-с-отсечением
Наложение очереди: ../../../Docs/ActionClipIntersections.md#перенос-расширенной-координаты-в-очередь
"""
from collections import Counter
import argparse
from hashlib import sha256
import json
from CheckIntro import ROOT
from CheckActionParameterActivation import flat_action, RecordedBanks
from CheckMusic import Simulator, get_registers
from ReferenceActionPacketRenderer import PacketRenderer
from InspectZ80 import decoder


def prepare_projected_alias_points(memory,cpu,refresh):
    """Раздельные входы исходных процедур с общей RAM и независимым ожидаемым содержимым."""
    from ReferenceActionPerspective import project
    from CheckActionVertexCodes import code,logic_flags
    from ReferenceControlsPointRespawn import cp_flags
    expected=[bytearray(bank) for bank in memory.banks]
    def byte(address,value):
        memory[address]=value
        expected[2 if address<0xC000 else 0][address&0x3FFF]=value
    def word(address,value):
        byte(address,value&255);byte(address+1,value>>8)
    # Общая база двух вершин и одинаковый разрешённый масштаб, без изменения результатов проекции.
    for address,value in ((0xD7A2,39),(0xD7C4,0),(0xD9B6,0)):word(address,value)
    for address in (0xD7AC,0xD7C7,0xD9B9):byte(address,0)
    points=[]
    for index,vertex in enumerate(((0,164,118),(0,0,200))):
        stack=0x8E04+5*index
        initial=get_registers({'PC':0xD7A0,'SP':stack,'HL':0x3FFF,
            'AF':vertex[0]<<8,'DE':vertex[2]<<8|vertex[1],'BC':0x369C,
            '^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'^AF':0xDEF0,
            'IX':0xABCD,'IY':0x5C3A},None,False)
        initial[15]=refresh
        result=project(vertex,(39,0,0),6,stack,tuple(initial[16:18]),0x9ABC)
        assert result['reason']=='accepted' and result['depth']==39
        wanted=list(initial);wanted[0:2]=result['af'];wanted[16:18]=result['alt_af']
        for offset,key in ((18,'alt_bc'),(20,'alt_de'),(22,'alt_hl')):
            value=result[key];wanted[offset:offset+2]=[value>>8,value&255]
        wanted[12],wanted[24]=stack+5,0x3FFF
        writes=[]
        for address,value in ((0xD9C3,39),(stack-2,result['first']),(stack-4,result['second'])):
            for offset,part in enumerate(value.to_bytes(2,'little')):
                page=2 if address<0xC000 else 0
                expected[page][(address+offset)&0x3FFF]=part
                writes.append((page,(address+offset)&0x3FFF,part))
        cpu.registers[:]=initial;memory.writes=[];memory.recording=True
        for _ in range(512):
            if cpu.registers[24]==0x3FFF:break
            memory.instruction_pc=cpu.registers[24];cpu.run()
        else:raise AssertionError('Нет косвенного продолжения проектора')
        memory.recording=False
        assert all(cpu.registers[i]==wanted[i] for i in (*range(13),14,*range(16,25),26,27))
        assert memory.banks==expected and Counter(memory.writes)==Counter(writes)
        points.append((result['second'],result['first']))
    # Классификатор сам записывает коды областей, Python не подставляет их в исследуемую RAM.
    byte(0xD699,14)
    word(0xBFFE,0x3FFF)
    initial=get_registers({'PC':0xDEF3,'SP':0xBFFE,'HL':0x1357,'DE':0x2468,'BC':0x369C,
        '^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'^AF':0xDEF0,
        'IX':0xABCD,'IY':0x5C3A},None,False)
    initial[15]=refresh
    writes=[];aggregate=0;last_sides=0
    for index,point in enumerate(points):
        last_sides,value=code(*point);aggregate|=value
        address=0x8E04+5*index
        expected[2][address&0x3FFF]=value;writes.append((2,address&0x3FFF,value))
    for address,value in ((0xBFFC,0x57),(0xBFFD,0x13)):
        expected[2][address&0x3FFF]=value;writes.append((2,address&0x3FFF,value))
    wanted=list(initial);wanted[0:2]=[aggregate,logic_flags(aggregate)]
    wanted[2:4]=[10,last_sides];wanted[16:18]=[10,cp_flags(10,10)]
    wanted[12],wanted[24]=0xC000,0x3FFF
    cpu.registers[:]=initial;memory.writes=[];memory.recording=True
    for _ in range(512):
        if cpu.registers[24]==0x3FFF:break
        memory.instruction_pc=cpu.registers[24];cpu.run()
    else:raise AssertionError('Нет возврата классификатора')
    memory.recording=False
    assert all(cpu.registers[i]==wanted[i] for i in (*range(13),14,*range(16,25),26,27))
    assert memory.banks==expected and Counter(memory.writes)==Counter(writes)
    assert points==[(24915,(-19277)&65535),((-11635)&65535,49)]
    return expected


def check_queue_alias(projected=False):
    """Подготовленные согласованные точки проходят настоящий DBBD и меняют байт очереди."""
    flat=flat_action()
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entry=next(row for row in manifest['entries'] if row['slot']==17)
    source=(ROOT/(entry['path']+'.sectors.bin')).read_bytes()
    assert source==disk[entry['offset']:entry['offset']+entry['allocated_length']]
    assert sha256(source).hexdigest()==entry['sectors_sha256']
    baseline=[bytearray([0xA0+i]*0x4000) for i in range(8)]
    for bank,address in ((5,0x4000),(2,0x8000),(0,0xC000)):
        baseline[bank][:]=bytes(flat[address:address+0x4000])
    target=0x8F1E if projected else 0x8F7F
    class AliasMemory(RecordedBanks):
        def __getitem__(self,address):
            if getattr(self,'recording',False) and address==target:
                self.alias_reads.append(self.instruction_pc)
            return super().__getitem__(address)
        def __setitem__(self,address,value):
            if getattr(self,'recording',False) and address==target:
                self.alias_stores.append((self.instruction_pc,value))
            super().__setitem__(address,value)
    memory=AliasMemory(banks=[bytearray(bank) for bank in baseline],out7ffd=16)
    cpu=Simulator(memory)
    ops={i.address:dict(operation=i.operation,hex=i.bytes.hex()) for i in decoder(flat).disassemble(0xC07A,0xC477,'h')}
    points=((24915,-19277),(-11635,49)) if projected else ((16950,-27980),(-20132,39))
    counts=Counter();read_sites=set();store_sites=set();changed=0;costs=set();division_inputs=set()
    translated_words=set();target_results=set()
    for refresh in range(256):
        for pattern in (0,0x55,255):
            memory.recording=False
            for bank in range(8):memory.banks[bank][:]=baseline[bank]
            for offset in range(252):memory[0x8F00+offset]=pattern
            for index,value in enumerate((0xB2,0,5,0)):memory[0xA000+index]=value
            for index,(x,y) in enumerate(() if projected else points):
                region=(2 if x<0 else 1 if x>255 else 0)|(8 if y<0 else 4 if y>95 else 0)
                data=(x&65535).to_bytes(2,'little')+(y&65535).to_bytes(2,'little')+bytes((((region^15)<<4)|region,))
                for offset,value in enumerate(data):memory[0x8E00+5*index+offset]=value
            memory[0xCF07]=refresh
            memory[0xBFFE],memory[0xBFFF]=255,63
            expected_input=prepare_projected_alias_points(memory,cpu,refresh) if projected else memory.banks
            initial=get_registers({'PC':0xDBBD,'SP':0xBFFE,'HL':0xA000,'AF':0xA55A,
                'DE':0x2468,'BC':0x369C,'IX':0xABCD,'IY':0x5C3A,
                '^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'^AF':0xDEF0},None,False)
            initial[15]=refresh
            oracle=PacketRenderer(expected_input,initial,ops,24,12)
            oracle.render(clipped=True)
            cpu.registers[:]=initial
            memory.writes=[];memory.alias_reads=[];memory.alias_stores=[];memory.recording=True
            measured=0;divisions=0
            for _ in range(10000):
                r=cpu.registers
                if r[24]==0x3FFF:break
                memory.instruction_pc=r[24]
                # Проверка действительного договора каждого делителя, без подмены его исполнения.
                if r[24]==0xC88C:
                    numerator=(r[6]*256+r[7])*65536+r[0]*256+r[16]
                    if numerator&0x80000000:numerator-=1<<32
                    divisor=r[4]*256+r[5]
                    if divisor&32768:divisor-=65536
                    magnitude=numerator if numerator>=0 else -numerator-1
                    assert divisor and magnitude<abs(divisor)*65536
                    assert bool(r[1]&128)==(divisor<0)
                    division_inputs.add((numerator,divisor));divisions+=1
                if r[24] in (0xC5A8,0xC604):
                    translated_words.add((r[24],r[6]*256+r[7]))
                before=r[15];cpu.run();increment=(r[15]-before)&127
                assert increment in (1,2)
                measured+=increment
            else:raise AssertionError('Нет возврата DBBD')
            memory.recording=False
            assert divisions==2 and [memory[0x9000+i] for i in range(4)]==[255,121 if projected else 124,0,95]
            assert memory[0x9BA3]==4 and memory.alias_reads and memory.alias_stores
            assert all(cpu.registers[i]==oracle.r[i] for i in (*range(25),26,27))
            assert measured==oracle.refresh_m1
            assert memory.banks==oracle.banks and Counter(memory.writes)==Counter(oracle.writes)
            changed+=memory[target]!=pattern
            target_results.add((pattern,memory[target]))
            read_sites.update(memory.alias_reads);store_sites.update(pc for pc,_ in memory.alias_stores)
            costs.add(measured);counts[pattern]+=1
    result=dict(passed=True,cases=sum(counts.values()),original_disk_sha256=manifest['sha256'],
        original_ACTION_sectors_sha256=entry['sectors_sha256'],points=points,consistent_region_codes=True,
        packet=[0xB2,0,5,0],entry=0xDBBD,output_points=[[255,121 if projected else 124],[0,95]],
        target=target,target_node=(target-0x8F00)//14,target_field_offset=(target-0x8F00)%14,changed_target_cases=changed,
        target_initial_patterns=list(counts),target_read_sites=sorted(read_sites),target_store_sites=sorted(store_sites),
        division_inputs=[dict(N=n,d=d) for n,d in sorted(division_inputs)],all_division_contract_guards_checked=True,
        translated_coordinate_words=[dict(pc=pc,value=value) for pc,value in sorted(translated_words)],
        target_results=[dict(before=old,after=new) for old,new in sorted(target_results)],
        all_initial_R_values=True,exact_registers_including_R=True,M1_counts=sorted(costs),
        exact_R_and_M1_scope='DBBD_to_return_only',projection_classifier_R_and_T_independently_proved=False,
        all_eight_banks_and_write_multiplicity=True,original_clip_cases_division_and_raster_executed=True,
        oracle_numeric_helpers_not_CPU_stubs=True,prepared_points_not_full_game_reachability=not projected,
        full_game_reachability_proved=False,
        original_projection_and_classifier_executed=projected,
        projection_base=[39,0,0] if projected else None,projection_exponent=6 if projected else None,
        prepared_local_vertices=[[0,164,118],[0,0,200]] if projected else None,
        projection_and_classifier_each_phase_full_RAM_and_writes_checked=projected,
        fixture_sets_call_frames_between_projection_classifier_and_renderer=projected,
        fixture_prepares_entry_registers_between_phases=projected,
        source_model_vertex_membership_and_full_callers_proved=False,
        live_queue_invariants_after_pixel_overwrite_proved=False,exact_T_claimed=False,
        irq_executed=False,assembly_executed=False,native_execution=False)
    name='ActionProjectedClippedLineQueueAliasVerification' if projected else 'ActionClippedLineQueueAliasVerification'
    (ROOT/'Tools/Disasm/Reports'/(name+'.json')).write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Непрерывный DBBD, отсечение и линия:',result['cases'],'профилей, изменено поле узла',changed,flush=True)


def check_original_st11_gate(accepted_base_first=None, *, projection_base=None):
    """Исходное ребро St11 не отменяет ранний отказ другой вершины полного объекта."""
    from ActionModelPhysicalData import model_path,parse
    from CheckActionRenderMatrix import OUTPUT
    from CheckScreenUpdate import PortTrace
    from PreviewVertexProductsOracle import general
    from ReferenceActionVertexGroup import group
    reports=ROOT/'Tools/Disasm/Reports'
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entry=next(row for row in manifest['entries'] if row['slot']==24)
    source=(ROOT/(entry['path']+'.sectors.bin')).read_bytes()
    assert source==disk[entry['offset']:entry['offset']+entry['allocated_length']]
    assert sha256(source).hexdigest()==entry['sectors_sha256']
    packets=json.loads((reports/'ActionModelPacketsVerification.json').read_bytes())
    packet=next(row for row in packets['packets'] if row['offset']==0x2152)
    assert packet['pointer_indices']==[0xEC,0xEE] and packet['scale_exponent']==5
    raw,_=parse((ROOT/model_path(0x2152)).read_text('utf-8'))
    assert raw==source[packet['offset']:packet['end']]
    primitive=next(row for row in packet['records'] if row['offset']==0x2175)
    assert source[0x2175:0x2179]==bytes((0xA3,10,80,60))
    assert primitive['indices']==[10,80,60]
    coefficients=((90,166,0),(90,90,0),(0,0,127))
    base=(38,1248,232) if accepted_base_first is None else (472,accepted_base_first&65535,0)
    if projection_base is not None:
        assert accepted_base_first is not None and len(projection_base)==3
        base=tuple(projection_base)
    expected=[];vertices=[];offset=4
    for record in packet['fixed_groups']:
        words,depths=general(coefficients,record['components'])
        result=group(words,depths,record['mask'],base,5,offset,((0,0),0,0,0))
        for packed,depth in result['vertices']:vertices.append((depth,packed&255,packed>>8))
        expected.extend((point['second'],point['first'],point['reason']) for _,point in result['points'])
        offset=result['stack']&255
    assert len(expected)==18 and offset==94
    assert vertices[16]==(254,148,27) and vertices[12]==(255,178,178)
    first_bad=next((index for index,(second,_,_) in enumerate(expected) if second>>8==128),None)
    assert first_bad==(7 if accepted_base_first is None else None)
    flat=flat_action()
    assert bytes(flat[0xE4E1:0xE4E9])==bytes.fromhex('cdc9d5cdf3de2814')
    banks=[bytearray([0xA0+i]*0x4000) for i in range(8)]
    for page,address in ((5,0x4000),(2,0x8000),(0,0xC000)):
        banks[page][:]=bytes(flat[address:address+0x4000])
    banks[4][:len(source)]=source
    skipped={0x8F00+14*node+field for node in range(18) for field in (1,2)}
    class WatchedMemory(RecordedBanks):
        def __getitem__(self,address):
            if getattr(self,'recording',False) and isinstance(address,int) and address in skipped:
                self.skipped_accesses.append(('read',self.instruction_pc,address))
            return super().__getitem__(address)
        def __setitem__(self,address,value):
            if getattr(self,'recording',False) and isinstance(address,int) and address in skipped:
                self.skipped_accesses.append(('write',self.instruction_pc,address))
            super().__setitem__(address,value)
    # Положительный контроль наблюдателя настоящими чтением и записью каждого поля.
    probe=WatchedMemory(banks=[bytearray(bank) for bank in banks],out7ffd=16)
    probe[0x4000],probe[0x4001]=0x7E,0x77
    probe_cpu=Simulator(probe);probe.skipped_accesses=[];probe.writes=[]
    for address in sorted(skipped):
        probe_cpu.registers[:]=get_registers({'PC':0x4000,'HL':address},None,False)
        for pc in (0x4000,0x4001):
            probe.instruction_pc=pc;probe.recording=True;probe_cpu.run();probe.recording=False
    assert len(probe.skipped_accesses)==72
    assert {address for _,_,address in probe.skipped_accesses}==skipped
    memory=WatchedMemory(banks=[bytearray(bank) for bank in banks],out7ffd=16)
    cpu=Simulator(memory);cases=0;reached=set();ports=set()
    for refresh in (range(256) if accepted_base_first is None else (0,127,128,255)):
        for pattern in (0,0x55,255):
            memory.recording=False
            for page in range(8):memory.banks[page][:]=banks[page]
            memory.out7ffd(16)
            for row in range(3):
                for column in range(3):memory[OUTPUT[row][column]]=coefficients[row][column]
            for address,value in zip((0xD7A2,0xD7C4,0xD9B6),base):
                memory[address],memory[address+1]=value&255,value>>8
            memory[0x9B8E]=0xEC
            for address in range(0x8F00,0x8FFC):memory[address]=pattern
            for address,value in ((0xBFFC,0),(0xBFFD,0x8F),(0xBFFE,255),(0xBFFF,63)):
                memory[address]=value
            initial=get_registers({'PC':0xE4E1,'SP':0xBFFC,'BC':0,'IY':0x5C3A},None,False)
            initial[15]=refresh;cpu.registers[:]=initial
            tracer=PortTrace(cpu);cpu.set_tracer(tracer)
            memory.writes=[];memory.skipped_accesses=[];memory.recording=True
            for _ in range(20000 if accepted_base_first is None else 100000):
                pc=cpu.registers[24]
                if pc==0xE4FD:break
                if accepted_base_first is None:
                    assert pc not in (0xDBBD,0xDD23),'Неожиданное рисование отвергнутой модели'
                reached.add(pc);memory.instruction_pc=pc
                cpu.run()
            else:raise AssertionError('Нет раннего выхода RenderQueuedObject')
            memory.recording=False
            assert cpu.registers[12]==0xBFFC
            if accepted_base_first is None:assert cpu.registers[0:2]==[0,0x44]
            assert memory[0xD699]==94
            for index,(second,first,reason) in enumerate(expected):
                address=0x8E00+5*index
                assert memory[address]+256*memory[address+1]==second
                assert memory[address+2]+256*memory[address+3]==first
            assert bytes(memory[0x9F1C+i] for i in range(len(raw)))==raw
            assert not memory.skipped_accesses
            assert all(memory[address]==pattern for address in (
                range(0x8F00,0x8FFC) if accepted_base_first is None else skipped))
            ports.add(tuple(tracer.writes));cases+=1
    assert 0xE4E7 in reached
    assert (0xDBBD in reached)==(accepted_base_first is not None)
    assert ports=={((0x7FFD,0x14),(0x7FFD,0x10))}
    result=dict(passed=True,cases=cases,original_disk_sha256=manifest['sha256'],
        original_OBJECT3D_sectors_sha256=entry['sectors_sha256'],model='St11',model_offset=0x2152,
        model_source_path=model_path(0x2152),original_primitive_offset=0x2175,
        original_primitive=[0xA3,10,80,60],edge_vertex_indices=[16,12],derived_edge_vertices=[vertices[16],vertices[12]],
        prepared_coefficients=coefficients,prepared_projection_base=base,source_scale_exponent=5,
        projected_point_count=18,all_numeric_projected_words_compared=True,
        first_rejected_point=first_bad,first_rejected_reason=expected[first_bad][2] if first_bad is not None else None,
        first_rejected_local_vertex=vertices[first_bad] if first_bad is not None else None,
        entry=0xE4E1,stop=0xE4FD,original_copy_groups_projection_classifier_and_skip_executed=True,
        renderer_entered=accepted_base_first is not None,all_36_skipped_bytes_untouched=True,all_initial_R_values=accepted_base_first is None,
        queue_observer_CPU_positive_control_accesses=72,
        full_R_or_T_or_general_register_contract_proved=False,all_RAM_write_multiplicity_proved=False,
        full_callers_and_natural_prepared_base_reachability_proved=False,
        assembly_executed=False,irq_executed=False,native_execution=False)
    if accepted_base_first is not None:
        result.pop('original_copy_groups_projection_classifier_and_skip_executed')
        result.update(profile='accepted_original_St11',initial_R_values=[0,127,128,255],
            original_copy_groups_projection_and_classifier_executed=True,
            original_rejection_branch_taken=False,original_primitive_renderer_executed=True,
            all_projected_vertices_accepted=True)
        return result
    (reports/'ActionOriginalSt11QueueAliasGateVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Полный исходный St11:',cases,'профилей, отказ вершины 7 исключает рисование выбранного ребра.',flush=True)


def check_original_st11_accepted_profiles():
    """Исходная модель проходит допуск и рисование, пропускаемые байты наблюдаются.

    Документация: ../../../Docs/ActionRenderQueueInsert.md#допущенная-исходная-st11
    """
    profiles=[check_original_st11_gate(x) for x in (-1423,-1420,-1416,620,623)]
    assert sum(profile['cases'] for profile in profiles)==60
    assert all(profile['renderer_entered'] and profile['all_projected_vertices_accepted']
               and profile['all_36_skipped_bytes_untouched'] for profile in profiles)
    report=dict(passed=True,method='original_model_copy_projection_classification_and_renderer',
        cases=60,model='St11',profiles=profiles,
        five_distinct_prepared_bases=True,source_model_vertices_and_primitives_preserved=True,
        skipped_byte_observer_covers_all_18_nodes=True,
        actual_live_queue_not_built=True,all_R_values_exhausted=False,
        full_renderer_register_and_RAM_contract_proved=False,
        natural_game_placement_proved=False,all_poses_and_bases_exhausted=False,
        global_skipped_byte_unusedness_proved=False,irq_executed=False,
        assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ActionOriginalSt11AcceptedQueueBytesVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Исходная St11: 60 допущенных профилей, нет чтений и записей 36 пропускаемых байтов.')


def main(unconditional_branch=False):
    flat = flat_action()
    baseline = [bytearray([0xA0 + i] * 0x4000) for i in range(8)]
    baseline[5], baseline[2], baseline[0] = bytearray(flat[0x4000:0x8000]), bytearray(flat[0x8000:0xC000]), bytearray(flat[0xC000:])
    if unconditional_branch:baseline[0][0xC94B-0xC000]=0x18
    memory = RecordedBanks(banks=[bytearray(b) for b in baseline], out7ffd=16)
    cpu = Simulator(memory)
    pairs = [((0, 0), (0, 0)), ((0, 0), (255, 95)), ((255, 0), (0, 95)),
             ((127, 0), (127, 95)), ((0, 47), (255, 47))]
    zones=[(x,y) for x in (-64,7,319) for y in (-64,11,159)]
    pairs += [(first,second) for first in zones for second in zones for seen in range(256)]
    pairs += [(((i*73)%1280-512,(i*109)%1280-512),((i*137)%1280-512,(i*197)%1280-512)) for i in range(4096)]
    ops={i.address:dict(operation=i.operation,hex=i.bytes.hex()) for i in decoder(flat).disassemble(0xC07A,0xC477,'h')}
    zero_code_start=len(pairs)
    pairs += [((0,0),(255,95))]*3
    refresh_values, costs = set(), set()
    for serial, (first, second) in enumerate(pairs):
        memory.recording = False
        for bank in (0, 2, 5):
            memory.banks[bank][:] = baseline[bank]
        pointer = (0xA000, 0xA0FE, 0x9FFE)[serial % 3]
        for i, byte in enumerate((0xB2, 0, 5, 0)):memory[pointer+i]=byte
        for i, (x, y) in enumerate((first, second)):
            region=(2 if x<0 else 1 if x>255 else 0)|(8 if y<0 else 4 if y>95 else 0)
            code=((region^15)<<4)|region
            if serial>=zero_code_start and (serial-zero_code_start==2 or i==serial-zero_code_start):code=0
            for j, byte in enumerate((x&255,(x>>8)&255,y&255,(y>>8)&255,code)):memory[0x8E00+5*i+j]=byte
        memory[0xBFFE],memory[0xBFFF]=255,63
        initial = get_registers({'PC': 0xDBBD, 'SP': 0xBFFE, 'HL': pointer,
            'DE': 0x2468, 'BC': 0x369C, 'AF': serial & 65535, 'IX': 0xABCD, 'IY': 0x5C3A,
            '^HL': 0x1234, '^DE': 0x5678, '^BC': 0x9ABC, '^AF': 0xDEF0}, None, False)
        initial[14], initial[15], initial[26], initial[27] = serial & 255, serial * 73 & 255, serial & 1, serial % 3
        refresh_values.add(initial[15])
        memory[0xCF07]=serial&255
        oracle = PacketRenderer(memory.banks, initial, ops, 24, 12)
        oracle.render(clipped=True)
        assert oracle.refresh_proved
        cpu.registers[:] = initial
        memory.writes, memory.recording = [], True
        measured = 0
        # Сверка полного числа M1, не только остатка R по модулю 128.
        for _ in range(10000):
            if cpu.registers[24] == 0x3FFF:
                break
            before = cpu.registers[15]
            cpu.run()
            increment = (cpu.registers[15] - before) & 127
            assert increment in (1, 2)
            measured += increment
        else:
            raise AssertionError(('нет внешнего возврата', serial))
        memory.recording = False
        compared = (*range(25), 26, 27)
        assert all(cpu.registers[i] == oracle.r[i] for i in compared), (serial, first, second, 'registers',
            [(i, oracle.r[i], cpu.registers[i]) for i in compared if oracle.r[i] != cpu.registers[i]])
        assert measured == oracle.refresh_m1, (serial, measured, oracle.refresh_m1)
        assert memory.banks == oracle.banks and Counter(memory.writes) == Counter(oracle.writes), (serial, 'RAM')
        costs.add(measured)
    assert refresh_values == set(range(256))
    result = dict(passed=True, total_cases=len(pairs), fixed_packet=[178, 0, 5, 0],
         M1_range=[min(costs), max(costs)],
        all_initial_R_values=True, exact_registers_including_R=True, full_M1_count_compared=True,
        all_eight_banks_and_write_multiplicity=True, fixed_clipped_packet_proved=True,explicit_zero_clip_code_branches=True,unconditional_C94B_branch=unconditional_branch,
        arbitrary_polygon_streams_proved=False, all_endpoint_pairs_exhausted=False,
        exact_T_claimed=False, irq_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / ('Tools/Disasm/Reports/ActionClippedLineUnconditionalRefreshVerification.json' if unconditional_branch else 'Tools/Disasm/Reports/ActionClippedLineRefreshVerification.json')).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result))


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--queue-alias',action='store_true')
    parser.add_argument('--projected-queue-alias',action='store_true')
    parser.add_argument('--original-st11-gate',action='store_true')
    parser.add_argument('--original-st11-accepted-profiles',action='store_true')
    args=parser.parse_args()
    if args.original_st11_accepted_profiles:check_original_st11_accepted_profiles()
    elif args.original_st11_gate:check_original_st11_gate()
    elif args.queue_alias or args.projected_queue_alias:check_queue_alias(projected=args.projected_queue_alias)
    else:main()
