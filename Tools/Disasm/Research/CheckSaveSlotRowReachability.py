"""Замыкание номера позиции двух SAVE-панелей, включая позднее изменение PointerY.

Документация: ../../../Docs/SaveSlots.md#замыкание-байта-позиции-и-save5
"""
from collections import Counter
from hashlib import sha256
import json
import re

from CheckPanelHover import PANELS
from CheckRowHighlight import make_context
from CheckScreenUpdate import PortTrace, put
from CheckIntro import ROOT
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers, PC, SP, D


def check():
    _, _, banks = make_context()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    fields={0x7489,0x7512};writers=[];station_code={}
    # Проверка определённых прямых писателей двух изменяемых байтов в станционном контексте.
    for group in flow:
        if group['name']!='Station':continue
        for row in group['instructions']:
            raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
            assert raw==disk[offset:offset+len(raw)]
            station_code[row['address']]=row['operation'].replace(' ','')
            match=re.fullmatch(r'LD\(#([0-9A-F]+)\),(A|BC|DE|HL|IX|IY)',row['operation'].replace(' ',''))
            if match:
                address=int(match[1],16);width=1 if match[2]=='A' else 2
                overlap=fields.intersection(range(address,address+width))
                if overlap:writers.append(dict(pc=row['address'],operation=row['operation'],fields=sorted(overlap)))
    assert {row['pc'] for row in writers}=={0x748E,0x749A,0x7517,0x7523}
    # Начальные и повторно рисуемые панели задают FF, обёртки записывают результат только после RET Z.
    assert all(station_code[pc]=='LDA,#FF' for pc in (0x7488,0x7498,0x7511,0x7521))
    assert [station_code[pc] for pc in (0x7482,0x750B)]==['LDDE,#2803','LDDE,#2803']
    assert [station_code[pc] for pc in (0x748A,0x748D,0x7513,0x7516)]==[
        'CALL#A341','RETZ','CALL#A341','RETZ']
    closed={0,1,2,3,4,40,255};counts=Counter();observed=set();profiles=[]
    panels=[panel for panel in PANELS if panel[2] in (43,44)]
    assert len(panels)==2
    for entry,name,index,draw,area,row_name,operand,pixel,_ in panels:
        assert pixel and area==0x2803 and operand in fields
        cases=Counter();values=set()
        record=0xF0FD+16*index
        initial=get_registers({'PC':entry,'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,
            'AF':0x5A5D,'IX':record,'IY':0x5C3A},None,False)

        def execute(previous, first_y, late_y=None):
            memory=SliceableMemory(banks=[bytearray(bank) for bank in banks],out7ffd=0x10)
            cpu=Simulator(memory);cpu.set_tracer(PortTrace(cpu))
            # Существующая запись нужной панели, исходная геометрия области наведения 40/3.
            put(memory,record,[0,0,12,8,0x26])
            put(memory,0x9CA6,[0,0xE0]);put(memory,0xE000,[draw&255,draw>>8,1,1])
            put(memory,0x8500,[index,0]);put(memory,0x8600,bytes(768))
            put(memory,0x6307,[32,first_y]);memory[0x6306]=0x10
            memory[0x6548]=0xA5;memory[0x9B16]=0x5A;memory[operand]=previous
            put(memory,0x7FFE,[255,63]);cpu.registers[:]=initial
            hit=3<=first_y<43;first_row=(first_y-3)//8 if hit else None
            update=hit and first_row!=previous
            if late_y is not None:
                assert update
                cpu.run(start=entry,stop=0xA364)
                assert cpu.registers[PC]==0xA364 and cpu.registers[D]==40
                memory[0x6308]=late_y
                cpu.run(stop=0x3FFF)
            else:cpu.run(start=entry,stop=0x3FFF)
            final_y=first_y if late_y is None else late_y
            expected=previous if not update else (final_y-3)//8 if 3<=final_y<43 else 40
            actual=memory[operand]
            assert actual==expected and actual in closed,(name,previous,first_y,late_y,actual,expected)
            assert cpu.registers[PC]==0x3FFF and cpu.registers[SP]==0x8000
            cases['stable' if late_y is None else 'late_pointer_change']+=1
            values.add(actual)

        # Проверка всех координат при каждом значении уже замкнутого множества.
        for previous in sorted(closed):
            for pointer_y in range(192):execute(previous,pointer_y)
        # Все вторые координаты для каждого первого номера и обеих ветвей снятия старой полосы.
        for previous in sorted(closed):
            for first_row in range(5):
                if previous==first_row:continue
                for late_y in range(192):execute(previous,3+8*first_row,late_y)
        assert values==closed
        observed.update(values);counts.update(cases)
        profiles.append(dict(entry=entry,name=name,record_index=index,row_operand=operand,
            cases=dict(cases),stored_values=sorted(values)))
    assert counts=={'stable':2688,'late_pointer_change':11520}
    names={str(row):'SAVE'+chr((row+0x30)&255)+'   s' for row in sorted(observed)}
    assert 5 not in observed and names['40']=='SAVEX   s' and names['255']=='SAVE/   s'
    result=dict(passed=True,method='actual_pixel_hover_wrappers_and_closed_previous_row_set',
        original_disk_sha256=manifest['sha256'],cases=sum(counts.values()),counts=dict(counts),
        profiles=profiles,known_station_direct_writers=writers,closed_row_values=sorted(observed),
        original_row_initializers_and_panel_resets_FF_checked=True,
        both_hover_operands_2803_and_store_Z_gate_checked=True,
        filename_formula_examples=names,row_5_not_in_closed_set=True,
        original_40_pixel_parameter_required=True,pointer_y_range=[0,191],
        first_pointer_stable_cases_exhausted_for_closed_set=True,
        late_second_pointer_all_values_for_each_first_row=True,
        late_first_pixel_within_row_all_eight_values_exhausted=False,
        model_mutates_PointerY_without_executing_IRQ=True,
        pointer_owner_and_panel_geometry_prepared=True,full_bitmap_and_general_registers_not_compared=True,
        full_event_dispatch_and_DOS_executed=False,
        arbitrary_indirect_or_generated_row_writers_exhausted=False,
        global_SAVE5_unreachable_proved=False,assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/SaveSlotRowReachabilityVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return result


def check_geometry_row_bound():
    """Пиксельная высота SAVE-наведения остаётся 40 при любом байтовом Y элемента.

    Документация: ../../../Docs/SaveSlots.md#геометрия-панели-и-константа-высоты-наведения
    """
    from pathlib import Path
    from skoolkit.simutils import A,F,B,C,H,L,R
    from CheckGlyphRenderer import compare_flags,and_flags
    reports=ROOT/'Tools/Disasm/Reports'
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entry=next(row for row in manifest['entries'] if row['slot']==4)
    station=disk[entry['offset']:entry['offset']+entry['length']]
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    code={row['address']:row for group in json.loads(flow_bytes) if group['name']=='Station'
          for row in group['instructions'] if 0xA280<=row['address']<0xA28F or 0xA2A4<=row['address']<0xA2B4}
    for row in code.values():
        raw=bytes.fromhex(row['hex']);offset=entry['offset']+row['offset']
        assert row['slot']==4 and disk[offset:offset+len(raw)]==raw
        assert station[row['address']-0x6000:row['address']-0x6000+len(raw)]==raw
    wrapper_rows={row['address']:row for group in json.loads(flow_bytes) if group['name']=='Station'
                  for row in group['instructions'] if row['address'] in (0x7482,0x750B)}
    assert all(row['operation']=='LD DE,#2803' for row in wrapper_rows.values()) and len(wrapper_rows)==2
    for row in wrapper_rows.values():
        raw=bytes.fromhex(row['hex']);offset=entry['offset']+row['offset']
        assert disk[offset:offset+len(raw)]==raw
    record=0xF0FD+44*16
    class Memory(bytearray):
        recording=False
        def __getitem__(self,address):
            value=super().__getitem__(address)
            if self.recording and isinstance(address,int) and (address==0x6308 or record<=address<record+16):
                self.data_reads.append(address)
            return value
        def __setitem__(self,address,value):
            if self.recording:
                assert isinstance(address,int)
                self.writes.append((address,value))
            super().__setitem__(address,value)
    memory=Memory(65536);memory[0x6000:0x10000]=station;memory[0x7FFE:0x8000]=bytes((255,63))
    cpu=Simulator(memory);initial=get_registers(dict(PC=0xA2A4,SP=0x7FFE,HL=0x1357,DE=0x2803,
        BC=0x369C,AF=0x5A5D,IX=record,IY=0x5C3A),None,False)
    counts=Counter();rows=set();cases=0
    # Все значения Y и PointerY, другие геометрические байты варьируются и не должны читаться.
    for y in range(256):
        memory[record:record+4]=bytes(((y*73)&255,y,(y*19)&255,y^255))
        top=(8*y+3)&255
        for pointer_y in range(256):
            memory[0x6308]=pointer_y
            cpu.registers[:]=initial;r=cpu.registers;seed=cases&255;r[R]=seed
            before=list(r);memory.data_reads=[];memory.writes=[];memory.recording=True
            for steps in range(32):
                pc=r[PC]
                if pc==0x3FFF:break
                row=code[pc];raw=bytes.fromhex(row['hex'])
                assert bytes(memory[pc:pc+len(raw)])==raw
                cpu.run()
            else:raise AssertionError(('нет возврата GetPointerRow',y,pointer_y))
            memory.recording=False;delta=(pointer_y-top)&255
            if pointer_y<top:
                kind='above';wanted_a=delta;wanted_c=pointer_y
                wanted_f=(compare_flags(pointer_y,top)&~0x28)|(delta&0x28);m1=15
            elif delta>=40:
                kind='below';wanted_a=delta;wanted_c=pointer_y
                wanted_f=(compare_flags(delta,40)&0xC4)|(delta&0x28)|1;m1=18
            else:
                kind='hit';wanted_a=wanted_c=delta//8;wanted_f=and_flags(wanted_a);m1=24
                assert 0<=wanted_a<=4;rows.add(wanted_a)
            assert (r[A],r[F],r[B],r[C],r[SP])==(wanted_a,wanted_f,top,wanted_c,0x8000)
            assert all(r[index]==before[index] for index in (*range(4,12),13,14,*range(16,24),26,27))
            assert r[R]==(seed&128)|((seed+m1)&127)
            assert memory.data_reads==[0x6308,record+1]
            assert memory.writes==[(0x7FFC,0xA7),(0x7FFD,0xA2)]
            counts[kind]+=1;cases+=1
    assert cases==65536 and rows==set(range(5))
    result=dict(passed=True,method='original_GetPointerRow_all_ItemY_and_PointerY_with_SAVE_height_40',
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        wrapper_height_instructions=list(wrapper_rows.values()),pixel_height=40,pixel_offset=3,
        CPU_cases=cases,outcomes=dict(counts),accepted_rows=sorted(rows),all_input_ItemY_and_PointerY=True,
        data_read_addresses=[0x6308,record+1],ItemX_Width_Height_not_read=True,
        exact_register_flags_and_two_stack_writes_checked=True,
        full_hover_wrappers_XOR_pointer_and_event_dispatch_executed=False,
        dynamic_IRQ_between_wrapper_checks_executed=False,arbitrary_row_operand_writers_exhausted=False,
        global_SAVE5_unreachable_proved=False,assembly_executed=False,native_execution=False)
    (reports/'SaveSlotGeometryRowBoundVerification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,cases=cases,rows=sorted(rows),outcomes=dict(counts))))
    return result


if __name__=='__main__':
    result=check()
    print(json.dumps({key:result[key] for key in ('passed','cases','closed_row_values',
        'row_5_not_in_closed_set','global_SAVE5_unreachable_proved')},indent=2))
