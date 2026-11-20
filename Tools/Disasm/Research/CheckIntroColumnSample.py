"""Полная копия ColumnSample, две фазы таблицы и семь последовательных страниц.

Документация: ../../../Docs/IntroColumnSample.md
"""
from itertools import chain
import json

from CheckIntro import ROOT,original_memory
from CheckActionParameterActivation import RecordedBanks
from CheckMusic import Simulator,get_registers
from PackedRefreshTrace import PackedRefreshTrace
from skoolkit.simutils import PC,SP,R,I,IFF,IM,T


def main():
    flat=original_memory();banks=[bytearray([0xA0+n]*16384) for n in range(8)]
    for bank,start in ((5,0x4000),(2,0x8000),(1,0xC000)):
        banks[bank][:]=bytes(flat[start:start+16384])
    memory=RecordedBanks(banks=banks,out7ffd=0x11);cpu=Simulator(memory)
    coordinates=[(n*73+19)&255 for n in range(256)]
    for n in range(256):memory[0x6100+n]=coordinates[n];memory[0x6000+n]=0x80+(n*37)%122
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
    rows=[row for region in flow if region['name']=='IntroTemplates' for row in region['instructions']
          if 0x6B5A<=row['address']<0x6B73]
    base=coordinates[0x35]
    fixtures=chain(
        ((word,0x1234,(word*37)&255,word>>8,word&255,None,None) for word in range(65536)),
        ((0x4567,step,(step*37)&255,step>>8,step&255,None,None) for step in range(65536)),
        ((0x2468,0x1111,(index-base)&255,c,index^c,None,None) for index in range(256) for c in range(256)),
        ((0x2468,0x1111,((255 if carry else 0)-base)&255,1,e,None,None) for e in range(256) for carry in (0,1)),
        ((0x2468,0x1111,(1-base)&255,1,(value*73)&255,0x80,value) for value in range(256)),
        ((0x2468,0x1111,(1-base)&255,1,(page*37)&255,page,0x5A) for page in range(0x80,0xFA)))
    cases=0;seeds=set();flags_seen=set();phase_pairs=set();destination_carries=set();pixels=set();pages=set()
    for coordinate,step,b,c,e,page_override,pixel_override in fixtures:
        memory.recording=False
        # Расчёт координатной выборки и двух байтовых индексов до единой серии записей.
        updated=(coordinate+step)&65535;first=coordinates[updated>>8]
        index1=(first+b)&255;index2=(index1+c)&255;carry=int(index1+c>255)
        if page_override is not None:
            assert index1!=index2
            memory[0x6000+index1],memory[0x6000+index2]=page_override,pixel_override
        page,value=memory[0x6000+index1],memory[0x6000+index2]
        assert 0x80<=page<=0xF9
        flags=(coordinate^step)&255
        initial=get_registers({'PC':0x6B5A,'SP':0xBFFE,'HL':coordinate,'DE':0x61A5,'BC':step,
            'AF':((coordinate*109)&255)*256+flags,'IX':0xABCD,'IY':0x5C3A,
            '^HL':0x60AA,'^DE':0x35*256+e,'^BC':b*256+c,'^AF':0xFEDC},None,False)
        initial[I],initial[R],initial[IFF],initial[IM]=coordinate>>8,(coordinate^(step>>8))&255,flags&1,flags%3
        next_e=(e+1)&255
        final_f=(next_e&0xA8)|(0x40 if next_e==0 else 0)|(0x10 if e&15==15 else 0)
        final_f|=(4 if e==0x7F else 0)|carry
        wanted=initial.copy();wanted[0:2]=[value,final_f]
        wanted[4:8]=[0x61,updated>>8,updated>>8,updated&255]
        wanted[20:24]=[page+6,next_e,0x60,index2]
        wanted[PC]=0x6B73;wanted[R]=(initial[R]&128)|((initial[R]+25)&127)
        expected=[bank.copy() for bank in memory.banks];writes=[]
        for n in range(7):
            address=(page+n)*256+e;bank=2 if address<0xC000 else 1
            expected[bank][address&0x3FFF]=value;writes.append((bank,address&0x3FFF,value))
        cpu.registers[:]=initial;r=cpu.registers;trace=PackedRefreshTrace(rows,initial[R])
        memory.writes=[];memory.recording=True
        # Проверка всех 25 исходных команд без RET и без следующей копии.
        for _ in range(25):
            trace.before(memory,r[PC],r[R]);cpu.run();trace.after(r[R])
        memory.recording=False;trace.finish(r[R])
        assert all(r[k]==wanted[k] for k in range(len(r)) if k!=T),(coordinate,step,b,c,e)
        assert trace.m1==25 and trace.steps==25 and memory.banks==expected
        assert memory.writes==writes and memory.o7ffd==0x11
        seeds.add(initial[R]);flags_seen.add(flags);phase_pairs.add((index1,c))
        destination_carries.add((e,carry));pixels.add(value);pages.add(page);cases+=1
    assert len(seeds)==len(flags_seen)==len(pixels)==256
    assert len(phase_pairs)==65536 and len(destination_carries)==512 and len(pages)==122
    report=dict(passed=True,total_cases=cases,all_65536_coordinates=True,
        all_65536_steps_separately=True,all_65536_first_index_and_second_offset_pairs=True,
        all_512_destination_E_and_final_carry_pairs=True,all_pixel_byte_values=True,
        destination_start_page_range_inclusive=[0x80,0xF9],all_initial_F_and_R_values=True,
        every_original_instruction_and_R_step_checked=True,all_registers_except_time_checked=True,
        M1_per_copy=25,commands_per_copy=25,exact_seven_write_order_checked=True,
        all_physical_RAM_compared=True,SP_unchanged_and_unused=True,
        source_and_lookup_pages=[0x61,0x60],full_joint_input_space_exhausted=False,
        arbitrary_aliases_and_ROM_destinations_proved=False,irq_executed=False,
        native_execution=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/IntroColumnSampleVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
