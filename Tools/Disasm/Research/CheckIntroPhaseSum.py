"""Одна полная копия PhaseSum, обмен указателей, флаги INC E и единственная запись.

Документация: ../../../Docs/IntroPhaseSum.md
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
    table=[(n*37+19)&255 for n in range(256)]
    for n,value in enumerate(table):memory[0x6500+n]=value
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
    rows=[row for region in flow if region['name']=='IntroTemplates' for row in region['instructions']
          if 0x6D7E<=row['address']<0x6D8D]
    fixtures=chain(((s,v,s^v) for s in range(256) for v in range(256)),
                   ((255 if carry else 0,1 if carry else 0,q) for q in range(256) for carry in (0,1)))
    cases=0;results=set();carries=set();destination_lows=set();seeds=set()
    pointer_lows=[set() for _ in range(4)]
    for subtotal,fourth,destination_low in fixtures:
        memory.recording=False
        # Создание трёх первых байтов с заданной суммой modulo 256, без совпадения источников.
        second=(subtotal*37+fourth*19)&255;third=(-second)&255
        lows=(subtotal,fourth,(subtotal*73+fourth)&255,(subtotal*37+fourth)&255)
        pointers=[0x6000|lows[0],0x6100|lows[1],0x6200|lows[2],0x6300|lows[3]]
        for pointer,value in zip(pointers,(subtotal,second,third,fourth)):memory[pointer]=value
        initial=get_registers({'PC':0x6D7E,'SP':0xBFFE,'AF':((subtotal*73)&255)*256+fourth,
            'HL':pointers[1],'DE':pointers[2],'BC':pointers[0],'IX':0xABCD,'IY':0x5C3A,
            '^HL':pointers[3],'^DE':0x7000|destination_low,'^BC':0x6500|((subtotal+fourth*19)&255),
            '^AF':0xFEDC},None,False)
        initial[I],initial[R],initial[IFF],initial[IM]=subtotal,subtotal^fourth,fourth&1,fourth%3
        total=(subtotal+fourth)&255;carry=int(subtotal+fourth>255)
        value=table[total];next_destination=(destination_low+1)&255
        flags=(next_destination&0xA8)|(0x40 if next_destination==0 else 0)
        flags|=(0x10 if destination_low&15==15 else 0)|(4 if destination_low==0x7F else 0)|carry
        wanted=initial.copy();wanted[0:2]=[value,flags]
        def pair(index,address):wanted[index],wanted[index+1]=address>>8,address&255
        def advance(address):return (address&0xFF00)|((address+1)&255)
        pair(2,advance(pointers[0]));pair(4,advance(pointers[1]));pair(6,advance(pointers[2]))
        pair(18,0x6500|total);pair(20,0x7000|next_destination);pair(22,advance(pointers[3]))
        wanted[PC]=0x6D8D;wanted[R]=(initial[R]&128)|((initial[R]+15)&127)
        expected=[bank.copy() for bank in memory.banks];expected[5][0x3000+destination_low]=value
        cpu.registers[:]=initial;r=cpu.registers;trace=PackedRefreshTrace(rows,initial[R])
        memory.writes=[];memory.recording=True
        # Проверка 15 исходных команд, без добавления RET в шаблон и без исполнения следующего фрагмента.
        for _ in range(15):
            trace.before(memory,r[PC],r[R]);cpu.run();trace.after(r[R])
        memory.recording=False;trace.finish(r[R])
        assert all(r[k]==wanted[k] for k in range(len(r)) if k!=T),(subtotal,fourth,destination_low)
        assert trace.m1==15 and trace.steps==15 and memory.banks==expected
        assert memory.writes==[(5,0x3000+destination_low,value)] and memory.o7ffd==0x11
        results.add(total);carries.add(carry);destination_lows.add(destination_low);cases+=1
        seeds.add(initial[R])
        for values,low in zip(pointer_lows,lows):values.add(low)
    assert len(results)==256 and carries=={0,1} and len(destination_lows)==256
    assert len(seeds)==256 and all(len(values)==256 for values in pointer_lows)
    report=dict(passed=True,total_cases=cases,subtotal_and_fourth_byte_pairs=65536,
        destination_low_and_final_carry_pairs=512,all_result_indices_and_initial_R_values=True,
        all_pointer_low_values_covered_separately=True,all_registers_except_time_checked=True,
        every_original_instruction_and_R_step_checked=True,M1_per_copy=15,commands_per_copy=15,
        all_physical_RAM_compared=True,exact_single_write_checked=True,CPU_stack_unchanged=True,
        stopped_before_next_fragment=True,patched_last_generated_copy_executed=False,
        all_four_input_byte_combinations_exhausted=False,arbitrary_aliases_proved=False,
        irq_executed=False,native_execution=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/IntroPhaseSumVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
