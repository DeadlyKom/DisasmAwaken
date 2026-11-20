"""Пары указателей в соседних страницах, отдельно от их дальнейших потребителей.

Документация: ../../../Docs/IntroPairedPointers.md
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
    memory=WriteMemory(original_memory());memory[0x5FFE:0x6000]=[255,63]
    expected=list(memory);simulator=Simulator(memory)
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
    rows=[row for region in flow if region['name']=='Intro' for row in region['instructions']
          if 0x69A3<=row['address']<0x69B6]
    profiles=[(0x7000|((count*73)&255),0xA55A,0x1357,count) for count in range(256)]
    profiles.extend((0x7003,(step*25173)&65535,step,1) for step in range(65536))
    profiles.extend((0xFEFF,0xFFFF,1,count) for count in (1,64,65,255,0))
    wrapped_profiles=0
    for index,(table,value,step,count) in enumerate(profiles):
        n=count or 256;page=table&0xFF00;column=table&255
        writes=[]
        # Расчёт каждой записи из независимого индекса, старший байт таблицы не получает перенос младшего.
        for i in range(n):
            low=(column+4*i)&255;high=(low+1)&255;word=(value+i*step)&65535
            writes.extend(((page|low,word&255),(page|high,word>>8),
                           ((page+256)|high,word>>8),((page+256)|low,word&255)))
        for address,byte in writes:expected[address]=byte
        initial=get_registers({'PC':0x69A3,'SP':0x5FFE,'HL':table,'DE':value,'BC':step,
            'AF':count*256+(index&255),'IX':0x2468,'IY':0x369C,
            '^HL':0x47AD,'^DE':0x58BE,'^BC':0x69CF,'^AF':0x7AD0},None,False)
        initial[R],initial[I],initial[IFF],initial[IM]=index&255,(index>>8)&255,index&1,index%3
        simulator.registers[:]=initial;r=simulator.registers
        trace=PackedRefreshTrace(rows,initial[R]);memory.writes=[];memory.recording=True
        for _ in range(17*n+2):
            if r[PC]==0x3FFF:break
            trace.before(memory,r[PC],r[R]);simulator.run();trace.after(r[R])
        else:raise AssertionError(('нет возврата',index))
        memory.recording=False;trace.finish(r[R])
        wanted=initial.copy();end=(value+n*step)&65535
        carry=int(((value+(n-1)*step)&65535)+step>65535)
        wanted[A],wanted[F]=0,0x42|carry
        wanted[H],wanted[L],wanted[D],wanted[E]=table>>8,(column+4*n)&255,end>>8,end&255
        wanted[PC],wanted[SP]=0x3FFF,0x6000
        assert all(r[k]==wanted[k] for k in range(len(r)) if k not in (R,T)),index
        assert trace.m1==trace.steps==17*n+1 and memory.writes==writes
        wrapped_profiles+=n>64
    assert memory==expected
    report=dict(passed=True,profiles=len(profiles),all_count_A_values=True,all_table_low_byte_values=True,
        all_initial_DE_and_step_BC_values_separately=True,joint_inputs_exhausted=False,
        all_initial_F_R_values=True,profiles_with_repeated_table_slots=wrapped_profiles,
        exact_write_order_address_and_value_checked=True,all_flat_RAM_compared_after_series=True,
        all_registers_except_time_checked=True,every_instruction_and_R_step_checked=True,
        M1_formula='17*n+1, n=A if A!=0 else 256',CPU_stack_writes=0,
        physical_banking_checked=False,irq_executed=False,native_execution=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/IntroPairedPointersVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
