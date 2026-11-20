"""Частичная страница фазовой таблицы, приращение только L и точные флаги INC D.

Документация: ../../../Docs/IntroPhaseTable.md
"""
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
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
    rows=[row for region in flow if region['name']=='Intro' for row in region['instructions']
          if 0x6D6A<=row['address']<0x6D78]
    profiles=[(step,(step*73)&255,(step*37)&255,0x94) for step in range(256)]
    profiles.extend((step,255,1,page) for page in range(0x40,0x100)
                    if page not in (0x5F,0x6D,0x70) for step in (0,255))
    for index,(step,first_e,first_l,page) in enumerate(profiles):
        memory=WriteMemory(flat);memory[0x5FFE:0x6000]=[255,63]
        source=[(i*37+index*73)&255 for i in range(256)]
        memory[0x7000:0x7100]=source
        n=256-first_e;target=page*256+first_e
        data=[source[(first_l+i*step)&255]>>2 for i in range(n)]
        expected=list(memory);expected[target:target+n]=data
        initial=get_registers({'PC':0x6D6A,'SP':0x5FFE,'HL':0x7000+first_l,'DE':target,
            'BC':0xA500|step,'AF':(((index*73)&255)<<8)|(index&255),'IX':0x2468,'IY':0x369C,
            '^HL':0x47AD,'^DE':0x58BE,'^BC':0x69CF,'^AF':0x7AD0},None,False)
        initial[R],initial[I],initial[IFF],initial[IM]=index&255,(index^0xA5)&255,index&1,index%3
        simulator=Simulator(memory);simulator.registers[:]=initial;r=simulator.registers
        trace=PackedRefreshTrace(rows,initial[R]);memory.writes=[];memory.recording=True
        for _ in range(9*n+3):
            if r[PC]==0x3FFF:break
            trace.before(memory,r[PC],r[R]);simulator.run();trace.after(r[R])
        else:raise AssertionError(('нет возврата',index))
        memory.recording=False;trace.finish(r[R])
        end_l=(first_l+n*step)&255;end_d=(page+1)&255
        carry=int(((first_l+(n-1)*step)&255)+step>255)
        flags=(end_d&0xA8)|(0x40 if end_d==0 else 0)|(0x10 if page&15==15 else 0)
        flags|=(4 if page==0x7F else 0)|carry
        wanted=initial.copy();wanted[A],wanted[F],wanted[L],wanted[D],wanted[E]=end_l,flags,end_l,end_d,0
        wanted[PC],wanted[SP]=0x3FFF,0x6000
        assert all(r[k]==wanted[k] for k in range(len(r)) if k not in (R,T)),index
        assert trace.m1==11*n+2 and trace.steps==9*n+2
        assert memory==expected and memory.writes==[(target+i,value) for i,value in enumerate(data)]
    report=dict(passed=True,profiles=len(profiles),all_step_C_and_initial_E_L_values_separately=True,
        all_safe_tested_destination_pages_with_both_final_Carry_values=True,
        excluded_destination_pages=['5F stack','6D code','70 source'],joint_inputs_exhausted=False,
        exact_write_order_address_and_value_checked=True,all_flat_RAM_compared=True,
        all_registers_except_time_checked=True,every_instruction_and_R_step_checked=True,
        M1_formula='11*(256-initial_E)+2',CPU_stack_writes=0,
        physical_banking_checked=False,irq_executed=False,native_execution=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/IntroPhaseTableVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
