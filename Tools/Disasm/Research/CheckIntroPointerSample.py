"""Шесть исходных команд PointerSample, независимо от продолжения строки.

Документация: ../../../Docs/IntroPointerSampler.md#одна-полная-копия-pointersample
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
    table=[(index*73+19)&255 for index in range(256)]
    for index,value in enumerate(table):memory[0x9300+index]=value
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
    rows=[row for region in flow if region['name']=='IntroTemplates' for row in region['instructions']
          if 0x6D78<=row['address']<0x6D7E]
    fixtures=chain(((word,(word*37)&255,word&255,0xBFFE) for word in range(65536)),
        ((0xC200|((c*73)&255),c,carry,(0xBFFF,0xFFFE)[carry]) for c in range(256) for carry in (0,1)))
    cases=0;source_highs=set();source_lows=set();flags_seen=set();seeds=set();final_values=set()
    for word,c,flags,stack in fixtures:
        memory.recording=False
        # Создание слова стека данных, дополнительные случаи пересекают BFFF/C000 и оборачивают SP.
        memory[stack],memory[stack+1]=word&255,word>>8
        mapped=(word&0xFF00)|table[word&255];value=memory[mapped]
        initial=get_registers({'PC':0x6D78,'SP':stack,'HL':0x93A5,'DE':0x2486,'BC':0x7000|c,
            'AF':((word*109)&255)*256+flags,'IX':0xABCD,'IY':0x5C3A,
            '^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'^AF':0xDEF0},None,False)
        initial[I],initial[R],initial[IFF],initial[IM]=word>>8,(word^(word>>8))&255,flags&1,flags%3
        next_c=(c+1)&255
        final_f=(next_c&0xA8)|(0x40 if next_c==0 else 0)|(0x10 if c&15==15 else 0)
        final_f|=(4 if c==0x7F else 0)|(flags&1)
        wanted=initial.copy();wanted[0:8]=[value,final_f,0x70,next_c,mapped>>8,mapped&255,0x93,word&255]
        wanted[SP],wanted[PC]=(stack+2)&65535,0x6D7E
        wanted[R]=(initial[R]&128)|((initial[R]+6)&127)
        expected=[bank.copy() for bank in memory.banks];expected[5][0x3000+c]=value
        cpu.registers[:]=initial;r=cpu.registers;trace=PackedRefreshTrace(rows,initial[R])
        memory.writes=[];memory.recording=True
        # Проверка ровно одной копии, PhaseSum по следующему физическому адресу не исполняется.
        for _ in range(6):
            trace.before(memory,r[PC],r[R]);cpu.run();trace.after(r[R])
        memory.recording=False;trace.finish(r[R])
        assert all(r[k]==wanted[k] for k in range(len(r)) if k!=T),(word,c,flags,stack)
        assert trace.m1==6 and trace.steps==6 and memory.banks==expected
        assert memory.writes==[(5,0x3000+c,value)] and memory.o7ffd==0x11
        source_highs.add(word>>8);source_lows.add(word&255);flags_seen.add(flags)
        seeds.add(initial[R]);final_values.add(next_c);cases+=1
    assert all(len(values)==256 for values in (source_highs,source_lows,flags_seen,seeds,final_values))
    report=dict(passed=True,total_cases=cases,all_65536_input_pointer_words=True,
        destination_C_and_initial_carry_pairs=512,all_initial_F_and_R_values=True,
        all_registers_except_time_checked=True,every_original_instruction_and_R_step_checked=True,
        M1_per_copy=6,commands_per_copy=6,all_physical_RAM_compared=True,
        exact_single_write_checked=True,source_stack_word_unchanged=True,
        source_stack_crosses_fixed_selected_bank=True,source_SP_wrap_to_zero_checked=True,
        stopped_before_PhaseSum=True,patched_last_generated_copy_executed=False,
        all_table_and_pixel_combinations_exhausted=False,arbitrary_aliases_proved=False,
        irq_executed=False,native_execution=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/IntroPointerSampleVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
