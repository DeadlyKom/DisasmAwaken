"""Исходный ISR с реальным опросом и указателем, музыкальный тик заменён договором, физические банки не переключаются."""
from pathlib import Path
from itertools import product
import hashlib
import json
import sys

ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm'),str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1')]
from InspectZ80 import decoder
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,PC,SP,I,IFF
from CheckPointerInputs import Ports,advance
from CheckScreenUpdate import pointer_image


class InterruptPorts(Ports):
    def __init__(self,bindings,bits,mixer):
        super().__init__(bindings,bits)
        self.values.update({0xFADF:255,0xFBDF:43,0xFFDF:212})
        self.ay=[0]*16;self.ay[7:11]=[mixer,7,8,9]
        self.selected=0;self.outputs=[]

    def read_port(self,registers,port,offset=0):
        if port==0xFFFD:
            self.reads.append(port)
            return self.ay[self.selected]
        return super().read_port(registers,port,offset)

    def write_port(self,registers,port,value,offset=0):
        self.outputs.append((port,value))
        if port==0xFFFD:self.selected=value
        elif port==0xBFFD:self.ay[self.selected]=value
        else:assert port==0x7FFD


def bcd(value):return (value//10)*16+value%10


def packed(value):
    result=[]
    for index in range(4):result.append(bcd(value%100));value//=100
    return result


def inspect_map_marker_tail_accesses(*, with_music=False, sequence=False, owner_fixtures=False, follow_hover=False,
                                    check_music_stack_iff=False, watch_arc_workspace=False):
    """Физические ресурсы KARTA при ISR, настоящая музыкальная ветвь включается отдельно.

    Документация: ../../../Docs/MapMarkerSprites.md
    Документация: ../../../Docs/StationInterrupt.md
    Документация: ../../../Docs/StationInterrupt.md#музыкальные-загрузки-sp-и-запрет-вложенного-irq
    Документация: ../../../Docs/ArcWorkspace.md#станционный-isr-и-физический-банк-дуги
    """
    from CheckRowHighlight import make_context
    from CheckScreenUpdate import put
    from skoolkit.pagingtracer import SliceableMemory
    from collections import Counter
    assert not sequence or with_music
    assert not owner_fixtures or not sequence
    assert not follow_hover or owner_fixtures
    assert not (follow_hover and with_music)
    assert not check_music_stack_iff or (with_music and sequence)
    assert not watch_arc_workspace or (not sequence and not owner_fixtures and not check_music_stack_iff)
    music_stack_loads={};music_stack_observations={};music_instruction_observations=0
    if check_music_stack_iff:
        # Перечень исходных команд загрузки SP, без смешивания одинаковых адресов других банков.
        flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
        music_code={row['address']:row for region in flow if region['name']=='Music'
                    for row in region['instructions']}
        music_stack_loads={pc:row for pc,row in music_code.items() if row['operation'].startswith('LD SP,')}

    def observe_music_stack(cpu,memory,phase):
        pc=cpu.registers[PC]
        if pc not in music_stack_loads:return
        # Проверка запрета маскируемого IRQ непосредственно перед исходной загрузкой SP.
        assert memory.o7ffd&7==3 and cpu.registers[IFF]==0
        row=music_stack_loads[pc];raw=bytes.fromhex(row['hex'])
        assert row['operation']=='LD SP,HL' or row['operation'].startswith('LD SP,#')
        assert memory[pc]==raw[0]  # Операнды восстановления изменяемы, opcode должен сохраниться.
        value=(cpu.registers[6]<<8|cpu.registers[7]) if raw[0]==0xF9 else memory[pc+1]|memory[pc+2]<<8
        key=(phase,pc)
        observed=music_stack_observations.setdefault(key,dict(count=0,minimum_loaded_SP=value,maximum_loaded_SP=value))
        observed['count']+=1
        observed['minimum_loaded_SP']=min(observed['minimum_loaded_SP'],value)
        observed['maximum_loaded_SP']=max(observed['maximum_loaded_SP'],value)

    class MarkerMemory(SliceableMemory):
        recording=False
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            self.arc_reads=[];self.arc_writes=[]
        def __getitem__(self,index):
            if isinstance(index,slice):
                return [self[i] for i in range(*index.indices(65536))]
            value=super().__getitem__(index)
            if self.recording and self.o7ffd&7==1 and 0xCDC3<=index<0xD0C3:
                self.reads.append((self.registers[PC],index,value))
            if watch_arc_workspace and self.recording and self.o7ffd&7==1 and 0xDFAB<=index<0xDFC3:
                self.arc_reads.append((self.registers[PC],index,value))
            return value
        def __setitem__(self,index,value):
            if isinstance(index,slice):
                addresses=list(range(*index.indices(65536)));values=list(value)
                assert len(addresses)==len(values)
                for address,byte in zip(addresses,values):self[address]=byte
                return
            if self.recording and self.o7ffd&7==1 and 0xCDC3<=index<0xD0C3:
                self.writes.append((self.registers[PC],index,value))
            if watch_arc_workspace and self.recording and self.o7ffd&7==1 and 0xDFAB<=index<0xDFC3:
                self.arc_writes.append((self.registers[PC],index,value))
            super().__setitem__(index,value)

    class BankedPorts(InterruptPorts):
        def write_port(self,registers,port,value,offset=0):
            if port==0x7FFD:
                self.outputs.append((port,value));self.memory.out7ffd(value)
            elif port&0xC002==0xC000:
                self.outputs.append((port,value));self.selected=value&15
            elif port&0xC002==0x8000:
                self.outputs.append((port,value));self.ay[self.selected]=value
            else:super().write_port(registers,port,value,offset)

    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
    station,map_source,banks=make_context()
    for slot,data in ((4,station),(7,map_source)):
        entry=next(row for row in manifest['entries'] if row['slot']==slot)
        assert bytes(data)==disk[entry['offset']:entry['offset']+entry['allocated_length']]
    resources=bytes(banks[1][0xDC3:0x10C3])
    assert len(resources)==768
    tails=[0xCDC3+16*phase+offset for phase in range(48) for offset in (14,15)]
    # Проверка наблюдателя реальными XOR (HL) и LD (DE),A каждого хвостового байта.
    probe_memory=MarkerMemory(banks=[bank.copy() for bank in banks],out7ffd=0x11)
    probe_memory.reads=[];probe_memory.writes=[]
    for address in tails:
        cpu=Simulator(probe_memory)
        cpu.registers[:]=get_registers(dict(PC=0xC27B,HL=address,DE=address,AF=0),None,False)
        probe_memory.registers=cpu.registers;probe_memory.recording=True
        cpu.run();cpu.run();probe_memory.recording=False
    assert len(probe_memory.reads)==len(probe_memory.writes)==96
    assert {row[1] for row in probe_memory.reads}==set(tails)
    assert {row[1] for row in probe_memory.writes}==set(tails)
    assert all(pc==0xC27B and value==0 for pc,_,value in probe_memory.reads)
    assert all(pc==0xC27C and value==0 for pc,_,value in probe_memory.writes)
    arc_original=bytes(banks[1][0x1FAB:0x1FC3])
    if watch_arc_workspace:
        # Проверка каждого байта дуги теми же исходными командами, запись возвращает прочитанное значение.
        assert len(arc_original)==24 and bytes(map_source[0x27B:0x27D])==bytes.fromhex('ae12')
        for address in range(0xDFAB,0xDFC3):
            cpu=Simulator(probe_memory)
            cpu.registers[:]=get_registers(dict(PC=0xC27B,HL=address,DE=address,AF=0),None,False)
            probe_memory.registers=cpu.registers;probe_memory.recording=True
            cpu.run();cpu.run();probe_memory.recording=False
        assert probe_memory.arc_reads==[(0xC27B,0xDFAB+i,value) for i,value in enumerate(arc_original)]
        assert probe_memory.arc_writes==[(0xC27C,0xDFAB+i,value) for i,value in enumerate(arc_original)]
        assert bytes(probe_memory.banks[1][0x1FAB:0x1FC3])==arc_original
        # Контроль того же виртуального адреса при другом физическом банке.
        probe_memory.out7ffd(0x10)
        cpu.registers[:]=get_registers(dict(PC=0xC27B,HL=0xDFAD,DE=0xDFAD,AF=0),None,False)
        probe_memory.registers=cpu.registers
        # Команды положительного контроля принадлежат KARTA, для другого окна выполняются из фиксированной копии.
        put(probe_memory,0x5000,bytes.fromhex('ae12'))
        cpu.registers[PC]=0x5000;probe_memory.recording=True
        cpu.run();cpu.run();probe_memory.recording=False
        assert len(probe_memory.arc_reads)==len(probe_memory.arc_writes)==24
    bindings=[tuple(station[a-0x6000:a-0x6000+2]) for a in range(0x99B6,0x99C2,2)]
    music_initialize_steps=0;initialized_ay=None
    if with_music:
        # Подготовка исходного MUZ1 в банке 3 через настоящий публичный Initialize.
        entry=next(row for row in manifest['entries'] if row['slot']==10)
        music=disk[entry['offset']:entry['offset']+entry['allocated_length']]
        assert entry['parameter']==0xDB00
        if check_music_stack_iff:
            for row in music_stack_loads.values():
                raw=bytes.fromhex(row['hex'])
                assert row['slot']==10 and music[row['offset']:row['offset']+len(raw)]==raw
        banks[3][0x1B00:0x1B00+len(music)]=list(music)
        init_memory=MarkerMemory(banks=[bank.copy() for bank in banks],out7ffd=0x13)
        put(init_memory,0xBFFE,[255,63])
        cpu=Simulator(init_memory)
        cpu.registers[:]=get_registers(dict(PC=0xDB00,SP=0xBFFE,IY=0x5C3A),None,False)
        if check_music_stack_iff:cpu.registers[IFF]=1
        ports=BankedPorts(bindings,0,0xA5);ports.memory=init_memory;cpu.set_tracer(ports)
        for _ in range(100000):
            if cpu.registers[PC]==0x3FFF:break
            if check_music_stack_iff:observe_music_stack(cpu,init_memory,'initialize')
            cpu.run();music_initialize_steps+=1
        else:raise AssertionError('Музыкальная инициализация не вернулась')
        assert cpu.registers[SP]==0xC000 and cpu.registers[IFF]==0
        assert ports.ay[:14]==[0]*14
        initialized_ay=ports.ay.copy();banks[3]=init_memory.banks[3].copy()
    initial=get_registers(dict(HL=0x1357,DE=0x247A,BC=0x36C9,AF=0xA5CF,
        IX=0x2468,IY=0x5C3A,I=0x9A,SP=0x7FFE,PC=0x9AEA),None,False)
    cases=steps=music_calls=0;music_ports=set()
    modes=(0x81,) if with_music else (0,7,255)
    caches=(0,0x81) if with_music else (None,)
    profiles=(tuple(row)+(None,) for row in product(range(32),modes,(0,1),(0,1,2,4,8,15,16,32,63),caches))
    if sequence:profiles=((0x11,0x81,0,0,None,None) for _ in range(12000))
    if owner_fixtures:
        profiles=((old,mode,0,bits,cached,(item,placement))
            for old,mode,bits,item,placement,cached in product((0x10,) if follow_hover else (0x10,0x11),modes,(1,2),(11,25),('top','body','bottom'),caches))
    previous_position=banks[3][0x1F98]+256*banks[3][0x1F99]
    positions=[];position_loop=False;first_ay_frames=[];ay_frame_digest=hashlib.sha256()
    pointer_shapes=Counter()
    callback_entries=selection_band_calls=hover_steps=0
    interrupt_return=0x9A88 if follow_hover else 0x5000
    for old,mode,blocked,bits,cached,owner_spec in profiles:
        if not sequence or cases==0:
            memory=MarkerMemory(banks=[bank.copy() for bank in banks],out7ffd=old)
            memory.reads=[];memory.writes=[]
            memory[0x6306]=old;memory[0x99B2]=mode
            memory[0x9B62]=mode^0x81 if cached is None else cached
            memory[0x9B72]=0x5A;memory[0x9B16]=blocked;memory[0x9B7E]=1
            memory[0x66CD]=2;memory[0x66CF]=191;memory[0x66D1]=255
            memory[0x6639]=0;memory[0x65A8]=0;put(memory,0x65C7,[0,0])
            memory[0x65CC]=0;memory[0x65D1]=5;put(memory,0x6585,[0]*7+[43,212])
            put(memory,0x6307,[100,100]);memory[0x6548]=0xA5
            put(memory,0x8600,[0]*768);put(memory,0x4000,[0x96]*6912)
            if owner_spec is not None:
                # Подготовка исходной записи владельца в банке станции, независимо от выбранного окна.
                item,placement=owner_spec;record=0xF0FD+16*item;offset=record-0xC000
                original_record=bytes(memory.banks[0][offset:offset+16])
                x,y,width,height=original_record[8:12]
                assert original_record[4]==1 and width>=8 and height>=10
                memory.banks[0][offset:offset+4]=list((x,y,width,height))
                put(memory,0x8500,[item,0])
                for cy in range(y,y+height):
                    for cx in range(x,x+width):memory[0x8600+32*cy+cx]=1
                put(memory,0x9CA6,[0,0xE0])
                memory.banks[0][0x2000:0x2004]=list(original_record[12:14])+[1,1]
                row={'top':0,'body':height//2,'bottom':height-1}[placement]
                put(memory,0x6307,[(x+width//2)*8+4,(y+row)*8+4])
            cpu=Simulator(memory);cpu.registers[:]=initial;memory.registers=cpu.registers
            ports=BankedPorts(bindings,bits,0xA5);ports.memory=memory;cpu.set_tracer(ports)
            if initialized_ay is not None:ports.ay=initialized_ay.copy()
        # Создание только аппаратного кадра следующего IRQ, музыкальное состояние не сбрасывается.
        put(memory,0x7FFE,[interrupt_return&255,interrupt_return>>8])
        cpu.registers[SP]=0x7FFE;cpu.registers[PC]=0x9AEA;cpu.registers[IFF]=0
        ports.outputs.clear();ports.reads.clear()
        memory.recording=True
        ticks=0
        for _ in range(20000 if with_music else 2500):
            if cpu.registers[PC]==interrupt_return:break
            if cpu.registers[PC]==0xDB05:
                assert with_music and memory.o7ffd&7==3
                ticks+=1
            if check_music_stack_iff and memory.o7ffd&7==3 and cpu.registers[PC] in music_code:
                # Проверка IFF на каждой наблюдаемой музыкальной инструкции, а не только на входе тика.
                assert cpu.registers[IFF]==0
                music_instruction_observations+=1
                observe_music_stack(cpu,memory,'frame')
            cpu.run();steps+=1
        else:raise AssertionError(('ISR не вернулся',old,mode,blocked,bits))
        memory.recording=False
        assert cpu.registers[SP]==0x8000 and cpu.registers[IFF]==1
        assert all(cpu.registers[i]==initial[i] for i in (*range(12),*range(16,24),I))
        assert memory.o7ffd==old and memory[0x6306]==old
        assert memory.reads==[] and memory.writes==[]
        assert bytes(memory.banks[1][0xDC3:0x10C3])==resources
        if watch_arc_workspace:
            assert memory.arc_reads==memory.arc_writes==[]
            assert bytes(memory.banks[1][0x1FAB:0x1FC3])==arc_original
        if owner_spec is not None:
            # Проверка реального выбора формы и установки исходного обработчика наведения.
            shape=memory[0x64B3]+256*memory[0x64B4]
            assert shape=={'top':0x6100,'body':0x6000,'bottom':0x6200}[owner_spec[1]]
            assert memory[0x9A8D]+256*memory[0x9A8E]==record
            assert memory[0x9A90]+256*memory[0x9A91]==original_record[6]+256*original_record[7]
            pointer_shapes[shape]+=1
        if follow_hover:
            # Продолжение той же CPU по аппаратному возврату, без подмены callback или переназначения PC.
            handler=original_record[6]+256*original_record[7]
            local_callbacks=0;memory.recording=True
            for _ in range(20000):
                pc=cpu.registers[PC]
                if pc==0x9A98:break
                if pc==handler:
                    assert cpu.registers[8]*256+cpu.registers[9]==record
                    local_callbacks+=1
                if pc==0xC908 and memory.o7ffd&7==1:selection_band_calls+=1
                cpu.run();steps+=1;hover_steps+=1
            else:raise AssertionError(('Наведение не вернулось в MainLoop',owner_spec))
            memory.recording=False
            assert local_callbacks==1;callback_entries+=local_callbacks
            assert cpu.registers[SP]==0x8000 and memory.o7ffd&7==0
            assert memory[0x9A90]+256*memory[0x9A91]==0x9A58
            assert memory.reads==[] and memory.writes==[]
            assert bytes(memory.banks[1][0xDC3:0x10C3])==resources
        assert ticks==int(with_music)
        music_calls+=ticks
        if with_music:music_ports.update(port for port,_ in ports.outputs if port!=0x7FFD)
        if sequence:
            ay_frame_digest.update(bytes(ports.ay[:14]))
            if cases<150:first_ay_frames.append(ports.ay[:14])
            current_position=memory.banks[3][0x1F98]+256*memory.banks[3][0x1F99]
            if current_position!=previous_position:
                positions.append(dict(tick=cases,next_position_pointer=current_position))
                if current_position<previous_position:
                    loop=memory.banks[3][0x1F9F]+256*memory.banks[3][0x1FA0]
                    assert current_position==loop+1
                    position_loop=True
                previous_position=current_position
        cases+=1
        if sequence and position_loop:break
        if sequence and cases%1024==0:print(json.dumps(dict(sequence_IRQ_ticks=cases)),flush=True)
    if sequence:
        prior_music=json.loads((ROOT/'Tools/Disasm/Reports/MusicVerification.json').read_bytes())
        assert prior_music['passed'] and prior_music['position_list_loop_verified']
        music_entry=next(row for row in manifest['entries'] if row['slot']==10)
        assert prior_music['source_sha256']==music_entry['payload_sha256']
        assert position_loop and cases==prior_music['ticks_checked']
        assert positions==prior_music['positions']
        assert first_ay_frames==[row['ay_registers'] for row in prior_music['frames'][:150]]
    else:
        # Проверка полного произведения владельцев, положений, направлений и состояний музыкального кэша.
        expected_owned_cases=12*(1 if follow_hover else 2)*len(modes)*len(caches)
        assert cases==(expected_owned_cases if owner_fixtures else 1152 if with_music else 1728)
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],cases=cases,
        original_CPU_steps=steps,physical_banks=True,original_KARTA_loaded_in_bank1=True,
        positive_tail_CPU_read_probes=96,positive_tail_CPU_write_probes=96,
        marker_resource_reads=0,marker_resource_writes=0,all_768_resource_bytes_preserved=True,
        original_pages=[0x10] if follow_hover else [0x10,0x11] if owner_fixtures else [0x11] if sequence else list(range(32)),music_modes=list(modes),
        blocked_values=[0] if sequence or owner_fixtures else [0,1],
        pointer_owner_fixture=1 if owner_fixtures else 0,music_81_branch_executed=with_music,
        hardware_PUSH_PC_supplied_explicitly=True,IM2_vector_or_IRQ_timing_executed=False,
        whole_game_or_all_resource_consumers_proved=False,assembly_executed=False,native_execution=False)
    if with_music:
        report.update(original_music_initialize_executed=True,music_initialize_steps=music_initialize_steps,
            real_music_frame_calls=music_calls,music_frame_replaced=False,
            cached_mode_values=list(caches),observed_AY_ports=sorted(music_ports),
            each_case_starts_from_same_initialized_music_state=not sequence,
            later_music_ticks_or_complete_composition_exhausted=False)
    name='StationMusicIrqMapMarkerAccessVerification' if with_music else 'StationIrqMapMarkerAccessVerification'
    if owner_fixtures:
        shape_cases=expected_owned_cases//3
        assert pointer_shapes=={0x6000:shape_cases,0x6100:shape_cases,0x6200:shape_cases}
        name='StationOwnedPointerMapMarkerAccessVerification'
        report.update(owner_item_indices=[11,25],original_saved_geometry_activated_in_fixture=True,
            input_bits=[1,2],pointer_placements=['top','body','bottom'],
            pointer_shapes=dict(pointer_shapes),original_hover_item_and_callback_checked=True,
            ordinary_top_and_bottom_shapes_executed=True,all_owner_items_exhausted=False)
        if with_music:
            name='StationMusicOwnedPointerMapMarkerAccessVerification'
            report.update(source_script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                owner_and_music_executed_in_same_ISR=True,
                original_music_payload_sha256=hashlib.sha256(music).hexdigest(),
                foreground_hover_after_ISR_executed=False)
        if follow_hover:
            assert callback_entries==36 and selection_band_calls==6
            name='StationIrqHoverContinuationMapMarkerAccessVerification'
            report.update(IRQ_return_PC=0x9A88,foreground_hover_stop_PC=0x9A98,
                original_hover_callback_entries=callback_entries,bank1_selection_band_calls=selection_band_calls,
                original_hover_CPU_steps=hover_steps,CPU_PC_not_reassigned_after_IRQ_return=True,
                hover_callback_bodies_replaced=False,callback_reset_to_EmptyCallback_checked=True,
                further_IRQ_during_hover_executed=False,whole_MainLoop_executed=False)
    if sequence:
        name='StationMusicSequenceMapMarkerAccessVerification'
        report.update(sequential_IRQ_calls=True,position_list_loop_verified=True,
            positions=positions,isolated_music_position_trace_matched=True,
            music_RAM_and_AY_preserved_between_IRQ_calls=True,
            only_PC_SP_IFF_and_hardware_stack_word_supplied_between_IRQ_calls=True,
            first_150_AY_frames_match_isolated_player=True,
            AY_register_frames_sha256=ay_frame_digest.hexdigest(),
            foreground_game_code_between_IRQ_calls_executed=False)
    if check_music_stack_iff:
        observed_sites={pc for phase,pc in music_stack_observations}
        report['music_stack_irq_gate']=dict(
            initialize_entry_IFF=1,initialize_exit_IFF=0,
            observed_music_instructions_with_IFF_zero=music_instruction_observations,
            registered_SP_load_sites=sorted(music_stack_loads),
            unobserved_SP_load_sites=sorted(set(music_stack_loads)-observed_sites),
            SP_load_observations=[dict(phase=phase,pc=pc,**row)
                for (phase,pc),row in sorted(music_stack_observations.items())],
            all_observed_SP_loads_have_IFF_zero=True,
            arbitrary_music_callers_or_other_compositions_exhausted=False,
            NMI_or_hardware_interrupt_timing_executed=False)
        name='StationMusicStackIrqGateVerification'
    if watch_arc_workspace:
        name='StationMusicIrqArcWorkspaceVerification' if with_music else 'StationIrqArcWorkspaceVerification'
        report['arc_workspace']=dict(physical_bank=1,first=0xDFAB,last=0xDFC2,bytes=24,
            source_sha256=hashlib.sha256(arc_original).hexdigest(),
            positive_CPU_read_controls=24,positive_same_value_CPU_write_controls=24,
            other_bank_negative_control=True,CPU_reads=0,CPU_writes=0,
            all_24_bytes_preserved_after_each_ISR=True)
        report['source_script_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    (ROOT/('Tools/Disasm/Reports/'+name+'.json')).write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,cases=cases,steps=steps,marker_resource_reads=0)))


def inspect_saved_context_cc_return_reads():
    """Условное чтение байта SAVE +CC через аппаратное слово возврата ISR.

    Документация: ../../../Docs/ActionArchivedBodyContext.md#байт-cc-в-аппаратном-слове-возврата-станционного-isr
    """
    from CheckRowHighlight import make_context
    from CheckScreenUpdate import put
    from skoolkit.pagingtracer import SliceableMemory

    class ContextMemory(SliceableMemory):
        recording=False

        def is_target(self,address):
            return address==0x9907 or (self.o7ffd&7==2 and address==0xD907)

        def __getitem__(self,address):
            if isinstance(address,slice):
                return [self[i] for i in range(*address.indices(65536))]
            value=super().__getitem__(address)
            if self.recording and self.is_target(address):
                self.target_reads.append((self.registers[PC],address,value))
            return value

        def __setitem__(self,address,value):
            if isinstance(address,slice):
                positions=list(range(*address.indices(65536)));values=list(value)
                assert len(positions)==len(values)
                for offset,byte in zip(positions,values):self[offset]=byte
                return
            if self.recording and self.is_target(address):
                self.target_writes.append((self.registers[PC],address,value))
            super().__setitem__(address,value)

    station,_,banks=make_context()
    # Проверка исходного STATIONF непосредственно по физическому размещению в оригинальном TRD.
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    disk_hash=hashlib.sha256(disk).hexdigest()
    assert disk_hash==manifest['sha256']=='55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    entry=next(row for row in manifest['entries'] if row['slot']==4)
    assert station==disk[entry['offset']:entry['offset']+entry['allocated_length']]
    bindings=[tuple(station[a-0x6000:a-0x6000+2]) for a in range(0x99B6,0x99C2,2)]
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    code={row['address']:row for region in flow if region['name']=='Station'
          for row in region['instructions']}
    # Сверка исходных инструкций чтения аппаратного PC, а не одноимённых исходников другой редакции.
    for pc,operation,raw in ((0x9BBA,'LD HL,(#9C0D)','2a0d9c'),
                             (0x9BBD,'LD E,(HL)','5e'),(0x9BBE,'INC HL','23'),
                             (0x9BBF,'LD D,(HL)','56'),(0x9BC0,'INC HL','23'),
                             (0x9BC1,'LD (#9C0D),HL','220d9c'),
                             (0x9BC4,'LD (#9C11),DE','ed53119c')):
        row=code[pc]
        assert row['operation']==operation and row['hex']==raw
        assert station[row['offset']:row['offset']+len(bytes.fromhex(raw))]==bytes.fromhex(raw)
    initial=get_registers(dict(HL=0x1357,DE=0x247A,BC=0x36C9,AF=0xA5CF,
        IX=0x2468,IY=0x5C3A,I=0x9A,**{'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF}),None,False)
    profiles=[]
    for word_address,read_pc in ((0x9907,0x9BBD),(0x9906,0x9BBF)):
        baseline=None;commands=None
        for value in range(256):
            memory=ContextMemory(banks=[bank.copy() for bank in banks],out7ffd=0x10)
            cpu=Simulator(memory);memory.registers=cpu.registers
            # Подготовка одной немузыкальной ветви, ввод и дочерние процедуры исполняются без подмены.
            memory[0x6306]=0x10;memory[0x99B2]=0;memory[0x9B62]=0
            memory[0x9B16]=1;memory[0x9B7E]=2;memory[0x6639]=0;memory[0x65A8]=0
            memory[0x66CD],memory[0x66CF],memory[0x66D1]=2,191,255
            put(memory,0x65C7,[0,0]);memory[0x65CC]=0;memory[0x65D1]=5
            put(memory,0x6585,[0]*7+[43,212]);put(memory,0x66E8,[0xA5]*6)
            put(memory,0x6307,[100,100]);memory[0x6548]=0xA5
            put(memory,0x8600,[0]*768)
            # Модель аппаратного PUSH PC, само достижение такого прерванного SP не предполагается доказанным.
            return_pc=(0x5000|value) if word_address==0x9907 else (value<<8|0x50)
            put(memory,word_address,return_pc.to_bytes(2,'little'))
            cpu.registers[:]=initial;r=cpu.registers;r[PC]=0x9AEA;r[SP]=word_address
            ports=InterruptPorts(bindings,0,0xA5);cpu.set_tracer(ports)
            memory.target_reads=[];memory.target_writes=[];memory.recording=True
            visited=[]
            for _ in range(1800):
                pc=r[PC];visited.append(pc);cpu.run()
                if pc==0x9C10:break
            else:raise AssertionError('ISR не дошёл до последнего JP')
            memory.recording=False
            assert memory.target_reads==[(read_pc,0x9907,value)]
            assert not memory.target_writes
            assert r[PC]==return_pc and r[SP]==word_address+2 and r[IFF]==1
            assert all(r[i]==initial[i] for i in (*range(12),*range(16,24),I))
            assert ports.outputs==[(0x7FFD,0x10),(0x7FFD,0x10)]
            assert memory[0x9C11:0x9C13]==list(return_pc.to_bytes(2,'little'))
            # Сравнение всех физических банков при исключении только двух слов с заданным аппаратным PC.
            normalized=[bank.copy() for bank in memory.banks]
            for address in (word_address,word_address+1,0x9C11,0x9C12):
                normalized[2][address-0x8000]=0
            if baseline is None:baseline=normalized;commands=visited
            else:assert normalized==baseline and visited==commands
        profiles.append(dict(hardware_word_address=word_address,
            interrupted_SP=word_address+2,target_read_pc=read_pc,cases=256,
            instruction_count=len(commands),full_eight_bank_RAM_compared=True,
            original_commands_equal_for_all_values=True))
    report=dict(passed=True,cases=512,original_disk_sha256=disk_hash,
        source_station_sha256=hashlib.sha256(station).hexdigest(),
        saved_context_offset=0xCC,target_address=0x9907,physical_bank=2,profiles=profiles,
        full_original_nonmusic_ISR_and_input_children_executed=True,
        target_read_once_and_no_CPU_target_writes=True,all_saved_registers_and_return_PC_checked=True,
        hardware_PC_push_is_fixture=True,hardware_interrupt_entry=False,
        interrupted_SP_reachable_in_game_proved=False,other_inputs_or_music_modes_exhausted=False,
        semantic_field_purpose_proved=False,assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/SavedContextCCStationIrqReturnVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


def main():
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'))
    entry=next(e for e in manifest['entries'] if e['slot']==4)
    source=(ROOT/(entry['path']+'.sectors.bin')).read_bytes()
    memory=[0]*65536;memory[0x6000:]=source
    memory[0x6322:0x7F8C]=source[0x5CE:0x2238]
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
    for region in flow:
        if region['name']=='StationBoot':
            for instruction in region['instructions']:
                if 0x41B7<=instruction['address']<0x41E3:
                    raw=bytes.fromhex(instruction['hex']);assert raw==source[instruction['offset']:instruction['offset']+len(raw)]
                    memory[instruction['address']:instruction['address']+len(raw)]=raw
    simulator=Simulator(memory);simulator.run(start=0x41B7,stop=0x41E3)
    original=memory[:];dis=decoder(original)
    bindings=[tuple(memory[a:a+2]) for a in range(0x99B6,0x99C2,2)]
    initial=get_registers({'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0xA5CF,
                          'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,
                          '^BC':0x58BE,'^AF':0x69CF,'I':0x9A},None,False)
    words=bytes(memory[0xA104:0xA116]);assert words==b''.join(a.to_bytes(2,'little') for a in range(0xA0A6,0xA0B8,2))
    clock_addresses=(0x983E,0x983D,0x983B,0x983C)
    counters=(0,1,2,50,255);times=(0,98,99,9999,999999,99999999)
    cases=music_calls=stack_repairs=0;observed={}
    mutable={0x9B15,0x9B61,0x9B71,0x9B7D,0x9C0C,0x9C10}

    def execute(old,mode,cached,blocked,counter,time,cpu_sp,bits,mixer):
        nonlocal cases,music_calls,stack_repairs
        memory[0x6306]=old;memory[0x99B2]=mode
        memory[0x9B62],memory[0x9B72],memory[0x9B16],memory[0x9B7E]=cached,0x5A,blocked,counter
        for address,value in zip(clock_addresses,packed(time)):memory[address]=value
        memory[0x9A99]=0xA5
        memory[0x66CD],memory[0x66CF],memory[0x66D1]=2,191,255
        memory[0x6639]=0;memory[0x65A8]=0
        memory[0x65C7:0x65C9]=[0,0];memory[0x65CC],memory[0x65D1]=0,5
        memory[0x6585:0x658E]=[0]*7+[43,212]
        memory[0x66E8:0x66EE]=[0xA5]*6
        memory[0x6307:0x6309]=[100,100]
        memory[0x6548]=0xA5;memory[0x8600:0x8900]=[0]*768
        screen=[0x96]*6912;memory[0x4000:0x5B00]=screen
        memory[0xA104:0xA116]=words
        # Создание только аппаратного PUSH PC в исходном стеке, SP может указывать внутрь таблицы возвратов рисователя.
        interrupt_sp=cpu_sp-2;memory[interrupt_sp:interrupt_sp+2]=[0,0x50]
        ports=InterruptPorts(bindings,bits,mixer);simulator.set_tracer(ports)
        simulator.registers[:]=initial;r=simulator.registers;r[SP]=interrupt_sp;r[PC]=0x9AEA
        ticks=0
        for step in range(1800):
            pc=r[PC]
            if pc==0x5000:break
            if pc==0xDB05:
                ticks+=1
                assert r[IFF]==0
                # Подмена музыкального тика намеренно меняет все сохраняемые ISR регистры.
                for reg in (*range(12),*range(16,24)):r[reg]=(reg*37+0x51)&255
                sp=r[SP];r[PC]=memory[sp]+256*memory[sp+1];r[SP]=sp+2
                continue
            if 0x9AEA<=pc<0x9C13:
                instruction=dis.disassemble(pc,pc+1,'h')[0]
                raw=bytes(memory[pc:pc+len(instruction.bytes)])
                if raw==bytes(original[pc:pc+len(raw)]):observed[f'{pc:04X}']=raw.hex()
                else:assert pc in mutable,hex(pc)
            simulator.run()
        else:raise AssertionError('ISR не завершился')
        assert r[SP]==cpu_sp and r[I]==initial[I] and r[IFF]==1
        for reg in (*range(12),*range(16,24)):assert r[reg]==initial[reg],(reg,r[reg],initial[reg])
        assert memory[0xA104:0xA116]==list(words)
        assert memory[0x9C0D:0x9C0F]==list(cpu_sp.to_bytes(2,'little')) and memory[0x9C11:0x9C13]==[0,0x50]
        assert memory[0x6306]==old
        pages=[value for port,value in ports.outputs if port==0x7FFD]
        assert pages==[(old&0xF8)|0x10]+([(old&0xF8)|0x13] if mode==0x81 else [])+[old]
        assert ticks==int(mode==0x81)
        assert memory[0x9B62]==(0x81 if mode==0x81 else cached)
        if mode==0x81:
            assert ports.ay[7:11]==([0x5A if cached!=0x81 else mixer,7,8,9])
            assert memory[0x9B72]==0x5A
        elif cached!=mode:
            assert ports.ay[7:11]==[255,0,0,0] and memory[0x9B72]==mixer
        else:
            assert ports.ay[7:11]==[mixer,7,8,9] and memory[0x9B72]==0x5A
        updated_time=(time+1)%100000000 if counter==1 else time
        assert [memory[a] for a in clock_addresses]==packed(updated_time)
        assert memory[0x9B7E]==(50 if counter==1 else (counter-1)&255)
        assert memory[0x9A99]==(int(time%100==99) if counter==1 else 0xA5)
        xy=advance(*advance(100,100,bits),bits)
        assert tuple(memory[0x6307:0x6309])==xy
        assert memory[0x66E8:0x66EE]==[(bits>>b)&1 for b in range(6)]
        drawn=not blocked and bool(bits&15)
        assert memory[0x4000:0x5B00]==(pointer_image(screen,source,*xy) if drawn else screen)
        music_calls+=ticks;stack_repairs+=cpu_sp!=0x8000;cases+=1

    # Проверка ветвей звука, делителя и переноса BCD при обычном и заимствованном CPU-стеке.
    for old,mode,cached,blocked,counter,time in product((0,8,16,31),(0,7,0x81),(0,7,0x81),(0,1),counters,times):
        index=cases
        execute(old,mode,cached,blocked,counter,time,0x8000 if index&1 else 0xA104+2*(index%10),
                (0,1,2,4,8,15,16,32,63)[index%9],(0,0xA5,255)[index%3])
    # Проверка всех 256 значений делителя, полных байтов режима и всех незаблокированных исходных страниц.
    for value in range(256):execute(value%32,value,value^0x81,value&1,value,99999999,0xA104+2*(value%10),value&63,0xA5)
    report=dict(method='original_station_isr_with_real_inputs_and_pointer_music_contract_stub',passed=True,cases=cases,
                source_sha256=hashlib.sha256(source).hexdigest(),music_contract_calls=music_calls,borrowed_stack_cases=stack_repairs,
                original_visited=observed,physical_bank_switching=False,hardware_interrupt_entry=False,
                modeled_hardware_pc_push=True,irq_hardware_timing=False,native_execution=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/StationInterruptVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='original_visited'},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
