"""Полный AF селектора строки F000+16*A, без исполнения будущего переноса.

Документация: ../../../Docs/IntroPointerRow.md
"""
import json

from CheckIntro import ROOT,original_memory,Simulator
from CheckActionParameterActivation import RecordedBanks
from PackedRefreshTrace import PackedRefreshTrace
from skoolkit.simutils import get_registers,A,F,H,L,D,E,PC,SP,R,I,IFF,IM,T


def main():
    flat=original_memory()
    banks=[bytearray([0xA0+i]*0x4000) for i in range(8)]
    for bank,start in ((5,0x4000),(2,0x8000),(0,0xC000)):banks[bank][:]=bytes(flat[start:start+0x4000])
    banks[5][0x1FFE:0x2000]=bytes((255,63))
    memory=RecordedBanks(banks=banks,out7ffd=0x10);simulator=Simulator(memory)
    expected=[bytearray(bank) for bank in memory.banks]
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
    rows=[row for region in flow if region['name']=='Intro' for row in region['instructions']
          if 0x6C53<=row['address']<0x6C62]
    trace=PackedRefreshTrace(rows,0)
    for af in range(65536):
        initial=get_registers({'PC':0x6C53,'SP':0x5FFE,'AF':af,'HL':0x1357,'DE':0x2468,
            'BC':0x369C,'IX':0x47AD,'IY':0x58BE,
            '^HL':0x69CF,'^DE':0x7AD0,'^BC':0x8BE1,'^AF':0x9CF2},None,False)
        initial[R],initial[I],initial[IFF],initial[IM]=af&255,(af>>8)&255,af&1,af%3
        simulator.registers[:]=initial;r=simulator.registers
        trace.initial_r=initial[R];trace.m1=trace.steps=0;trace.prefix_counts.clear()
        memory.writes=[];memory.recording=True
        for _ in range(11):
            if r[PC]==0x3FFF:break
            trace.before(memory,r[PC],r[R]);simulator.run();trace.after(r[R])
        else:raise AssertionError(('нет возврата',af))
        memory.recording=False;trace.finish(r[R])
        pointer=0xF000+16*initial[A]
        wanted=initial.copy();wanted[H],wanted[L],wanted[D],wanted[E]=pointer>>8,pointer&255,0xF0,0
        # Расчёт сохраняемых S/Z/PV и двух недокументированных битов по старшему байту итогового адреса.
        wanted[F]=(initial[F]&0xC4)|((pointer>>8)&0x28)
        wanted[PC],wanted[SP]=0x3FFF,0x6000
        assert all(r[k]==wanted[k] for k in range(len(r)) if k not in (R,T)),af
        assert trace.m1==trace.steps==10
        assert memory.writes==[(5,0x2BB2,pointer&255),(5,0x2BB3,pointer>>8)]
        expected[5][0x2BB2:0x2BB4]=pointer.to_bytes(2,'little')
    assert memory.banks==expected and memory.o7ffd==0x10
    report=dict(passed=True,profiles=65536,all_initial_AF_combinations=True,
        all_initial_R_values=True,exact_CPU_write_order_address_and_value_checked=True,
        all_physical_RAM_compared_after_series=True,all_registers_except_time_checked=True,
        every_instruction_and_R_step_checked=True,M1_per_call=10,CPU_stack_writes=0,
        source_pointer_rows_read=False,generated_transfer_executed=False,
        irq_executed=False,native_execution=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/IntroPointerRowVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
