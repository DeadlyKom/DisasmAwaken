"""Одна копия ScrolledSample, адресная маска после сложения и флаги INC E.

Документация: ../../../Docs/IntroScrolledSampler.md#одна-полная-копия-scrolledsample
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
    banks[5][:]=bytes(flat[0x4000:0x8000])
    banks[2][:]=bytes(((i*37)^((i>>8)*19)^0x5A)&255 for i in range(16384))
    memory=RecordedBanks(banks=banks,out7ffd=0x11)
    rom=[((i*73)^((i>>8)*11)^0xA5)&255 for i in range(16384)]
    memory.roms=(rom.copy(),rom.copy());memory.out7ffd(0x11);cpu=Simulator(memory)
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
    rows=[row for region in flow if region['name']=='IntroTemplates' for row in region['instructions']
          if 0x6722<=row['address']<0x6729]
    fixtures=chain(((word,0x2345,word&255,0xBFFE) for word in range(65536)),
        ((0x4567,offset,offset&255,0xBFFE) for offset in range(65536)),
        ((65535 if carry else 0,1,e,(0xBFFF,0xFFFE)[carry]) for e in range(256) for carry in (0,1)))
    cases=0;flags_seen=set();seeds=set();destination_carries=set();mapped_halves=set()
    for word,offset,e,stack in fixtures:
        memory.recording=False
        # Создание слова источника, сложение и маскирование рассчитываются отдельно от CPU.
        memory[stack],memory[stack+1]=word&255,word>>8
        summed=(word+offset)&65535;mapped=summed&0xBFFF;carry=int(word+offset>65535)
        value=memory[mapped];flags=(word^offset)&255
        initial=get_registers({'PC':0x6722,'SP':stack,'HL':0x1357,'DE':0x7000|e,'BC':offset,
            'AF':((word*109)&255)*256+flags,'IX':0xABCD,'IY':0x5C3A,
            '^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'^AF':0xDEF0},None,False)
        initial[I],initial[R],initial[IFF],initial[IM]=word>>8,(word^(offset>>8))&255,flags&1,flags%3
        next_e=(e+1)&255
        final_f=(next_e&0xA8)|(0x40 if next_e==0 else 0)|(0x10 if e&15==15 else 0)
        final_f|=(4 if e==0x7F else 0)|carry
        wanted=initial.copy();wanted[0:2]=[value,final_f]
        wanted[4:8]=[0x70,next_e,mapped>>8,mapped&255]
        wanted[SP],wanted[PC]=(stack+2)&65535,0x6729
        wanted[R]=(initial[R]&128)|((initial[R]+7)&127)
        expected=[bank.copy() for bank in memory.banks];expected[5][0x3000+e]=value
        cpu.registers[:]=initial;r=cpu.registers;trace=PackedRefreshTrace(rows,initial[R])
        memory.writes=[];memory.recording=True
        # Проверка шести исходных команд, CB-префикс RES даёт дополнительный M1.
        for _ in range(6):
            trace.before(memory,r[PC],r[R]);cpu.run();trace.after(r[R])
        memory.recording=False;trace.finish(r[R])
        assert all(r[k]==wanted[k] for k in range(len(r)) if k!=T),(word,offset,e,stack)
        assert trace.m1==7 and trace.steps==6 and memory.banks==expected
        assert memory.writes==[(5,0x3000+e,value)] and memory.o7ffd==0x11
        flags_seen.add(flags);seeds.add(initial[R]);destination_carries.add((e,carry))
        mapped_halves.add(mapped>>15);cases+=1
    assert len(flags_seen)==len(seeds)==256 and len(destination_carries)==512 and mapped_halves=={0,1}
    report=dict(passed=True,total_cases=cases,all_65536_input_words=True,
        all_65536_offsets_separately=True,destination_E_and_addition_carry_pairs=512,
        all_initial_F_and_R_values=True,all_registers_except_time_checked=True,
        every_original_instruction_and_R_step_checked=True,M1_per_copy=7,commands_per_copy=6,
        all_physical_RAM_compared=True,exact_single_write_checked=True,
        controlled_ROM_and_RAM_source_patterns=True,address_bit14_cleared_after_word_addition=True,
        source_stack_crosses_fixed_selected_bank=True,source_SP_wrap_to_zero_checked=True,
        all_word_offset_combinations_exhausted=False,arbitrary_aliases_proved=False,
        irq_executed=False,native_execution=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/IntroScrolledSampleVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
