"""Два писателя переходов, указатель на последний записанный байт, не за инструкцией.

Документация: ../../../Docs/IntroJumpWriters.md
"""
import json

from CheckIntro import ROOT,original_memory,Simulator
from PackedRefreshTrace import PackedRefreshTrace
from skoolkit.simutils import get_registers,H,L,PC,SP,R,I,IFF,IM,T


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
          if 0x69FE<=row['address']<0x6A0B]
    assert bytes(memory[0x69FE:0x6A0B])==bytes.fromhex('36c323732372c936dd2336e9c9')
    cases={}
    for entry,offset in ((0x69FE,2),(0x6A05,1)):
        trace=PackedRefreshTrace(rows,0);count=0
        profiles=[(0x7000,value) for value in range(65536)]
        profiles.extend((target,0xA55A) for target in
                        ((0x70FE,0x70FF,0xFFFD) if offset==2 else (0x70FF,0xFFFE)))
        for target,value in profiles:
            initial=get_registers({'PC':entry,'SP':0x5FFE,'HL':target,
                'DE':value if offset==2 else 0x2468,'IX':value if offset==1 else 0x369C,
                'BC':0x1357,'IY':0x47AD,'AF':(((value*73)&255)<<8)|((value^(value>>8))&255),
                '^HL':0x58BE,'^DE':0x69CF,'^BC':0x7AD0,'^AF':0x8BE1},None,False)
            initial[R],initial[I],initial[IFF],initial[IM]=value&255,(value>>8)&255,value&1,value%3
            simulator.registers[:]=initial;r=simulator.registers
            trace.initial_r=initial[R];trace.m1=trace.steps=0;trace.prefix_counts.clear()
            memory.writes=[];memory.recording=True
            for _ in range(7):
                if r[PC]==0x3FFF:break
                trace.before(memory,r[PC],r[R]);simulator.run();trace.after(r[R])
            else:raise AssertionError(('нет возврата',entry,value))
            memory.recording=False;trace.finish(r[R])
            wanted=initial.copy();end=target+offset
            wanted[H],wanted[L],wanted[PC],wanted[SP]=end>>8,end&255,0x3FFF,0x6000
            data=[0xC3,value&255,value>>8] if offset==2 else [0xDD,0xE9]
            writes=[(target+i,byte) for i,byte in enumerate(data)]
            assert memory.writes==writes
            for address,byte in writes:expected[address]=byte
            assert all(r[n]==wanted[n] for n in range(len(r)) if n not in (R,T)),(entry,value)
            assert trace.m1==trace.steps==(6 if offset==2 else 4)
            count+=1
        assert memory==expected
        cases[f'{entry:04X}']=count
    report=dict(passed=True,cases_by_entry=cases,total_cases=sum(cases.values()),
        all_DE_values_for_direct_jump=True,all_IX_values_preserved_for_index_jump=True,
        full_joint_register_inputs_exhausted=False,all_initial_A_F_R_values_separately=True,
        pointer_result_is_last_written_byte=True,page_crossing_and_FFFF_end_checked=True,
        exact_CPU_write_order_address_and_value_checked=True,all_flat_RAM_compared_after_each_series=True,
        all_registers_except_time_checked=True,every_instruction_and_R_step_checked=True,
        M1_by_entry={'69FE':6,'6A05':4},generated_jump_executed=False,
        physical_banking_checked=False,irq_executed=False,native_execution=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/IntroJumpWritersVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
