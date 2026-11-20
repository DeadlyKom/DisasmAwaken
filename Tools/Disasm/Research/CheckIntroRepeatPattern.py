"""Повторение шаблона вступления с восстановлением источника и счётчика на CPU-стеке.

Документация: ../../../Docs/IntroRepeatPattern.md
"""
from collections import Counter
import json

from CheckIntro import ROOT,original_memory,Simulator
from PackedRefreshTrace import PackedRefreshTrace
from skoolkit.simutils import get_registers,A,F,H,L,D,E,PC,SP,R,I,IFF,IM,T


class WriteMemory(list):
    recording=False

    def __setitem__(self,key,value):
        if self.recording:self.writes.append((key,value))
        super().__setitem__(key,value)


def main():
    flat=original_memory()
    assert bytes(flat[0x6A1E:0x6A2C])==bytes.fromhex('780600e5c5edb0c1e13d20f7ebc9')
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
    rows=[row for region in flow if region['name']=='Intro' for row in region['instructions']
          if 0x6A1E<=row['address']<0x6A2C]
    profiles=[(b,1+(b%31),0x7000,0x8000,False) for b in range(256)]
    profiles.extend((2,c,0x7000,0x8000,False) for c in range(1,256))
    profiles.extend(((64,7,0x6722,0x7E00,True),(64,25,0x6B5A,0xD000,True),
                     (64,6,0x6D78,0x9100,True),(0,15,0x6D7E,0x9900,True)))
    profiles.append((2,1,0x7000,0xFFFE,False))
    zero_b=0
    for index,(b,c,source,target,original_pattern) in enumerate(profiles):
        repeats=b or 256
        memory=WriteMemory(flat)
        if not original_pattern:memory[source:source+c]=[(i*73+index*19)&255 for i in range(c)]
        memory[0x5FFE:0x6000]=[255,63]
        pattern=list(memory[source:source+c]);expected=list(memory)
        expected[target:target+repeats*c]=pattern*repeats
        expected[0x5FFA:0x5FFE]=[c,0,source&255,source>>8]
        initial=get_registers({'PC':0x6A1E,'SP':0x5FFE,'HL':source,'DE':target,'BC':b*256+c,
            'AF':(((index*73)&255)<<8)|(index&255),'IX':0x2468,'IY':0x369C,
            '^HL':0x47AD,'^DE':0x58BE,'^BC':0x69CF,'^AF':0x7AD0},None,False)
        initial[R],initial[I],initial[IFF],initial[IM]=index&255,(index^0xA5)&255,index&1,index%3
        simulator=Simulator(memory);simulator.registers[:]=initial;r=simulator.registers
        trace=PackedRefreshTrace(rows,initial[R]);memory.writes=[];memory.recording=True
        steps=4+repeats*(6+c)
        for _ in range(steps+1):
            if r[PC]==0x3FFF:break
            trace.before(memory,r[PC],r[R]);simulator.run();trace.after(r[R])
        else:raise AssertionError(('нет возврата',b,c))
        memory.recording=False;trace.finish(r[R])
        wanted=initial.copy();end=target+repeats*c
        wanted[A],wanted[F]=0,0x42|(initial[F]&1)
        wanted[H],wanted[L],wanted[D],wanted[E]=(end&65535)>>8,end&255,source>>8,source&255
        wanted[2],wanted[3]=0,c;wanted[PC],wanted[SP]=0x3FFF,0x6000
        assert all(r[n]==wanted[n] for n in range(len(r)) if n not in (R,T)),(b,c)
        assert trace.m1==4+repeats*(6+2*c) and trace.steps==steps
        assert memory==expected
        copied=[(address,value) for address,value in memory.writes if target<=address<end]
        assert copied==[(target+i,pattern[i%c]) for i in range(repeats*c)]
        frames=Counter((address,value) for address,value in memory.writes if 0x5FFA<=address<0x5FFE)
        assert frames==Counter({(0x5FFA,c):repeats,(0x5FFB,0):repeats,
                               (0x5FFC,source&255):repeats,(0x5FFD,source>>8):repeats})
        assert len(memory.writes)==repeats*(c+4)
        zero_b+=b==0
    report=dict(passed=True,profiles=len(profiles),all_repeat_B_values=True,
        all_nonzero_length_C_values=True,all_initial_A_F_R_values_separately=True,
        joint_inputs_exhausted=False,original_caller_pattern_profiles=4,
        zero_B_256_repeat_profiles=zero_b,zero_C_excluded_by_contract=True,
        all_registers_except_time_checked=True,every_instruction_and_R_step_checked=True,
        all_flat_RAM_compared=True,destination_write_order_checked=True,
        temporary_stack_write_multiplicities_checked=True,hardware_stack_bus_order_checked=False,
        M1_formula='4+n*(6+2*C), n=B if B!=0 else 256',
        physical_banking_checked=False,irq_executed=False,native_execution=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/IntroRepeatPatternVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
