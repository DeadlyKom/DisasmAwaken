"""Два входа управления 7FFD вступления с реальным общим хвостом.

Документация: ../../../Docs/IntroPaging.md
"""
import json

from CheckIntro import ROOT,original_memory
from CheckScreenUpdate import PortTrace,SliceableMemory,Simulator
from PackedRefreshTrace import PackedRefreshTrace
from skoolkit.simutils import get_registers,A,F,B,C,R,I,IFF,IM,PC,SP,T


def main():
    flat = original_memory()
    flow = json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
    rows = [row for region in flow if region['name']=='Intro'
            for row in region['instructions'] if 0x6A0B<=row['address']<0x6A13]
    assert [row['hex'] for row in rows]==['3e11','01fd7f','ed79','c9']
    banks = [bytearray(0x4000) for _ in range(8)]
    for bank,start in ((5,0x4000),(2,0x8000),(0,0xC000)):
        banks[bank][:]=bytes(flat[start:start+0x4000])
    original_banks=[bytes(bank) for bank in banks]
    counts={0x6A0B:0,0x6A0D:0}
    # Проверка обоих входов при разрешённом переключении и при уже установленной блокировке 7FFD.
    for previous in (0x10,0x30):
        memory=SliceableMemory(banks=[bank.copy() for bank in banks],out7ffd=previous)
        simulator=Simulator(memory)
        ports=PortTrace(simulator)
        simulator.set_tracer(ports)
        for entry in counts:
            trace=PackedRefreshTrace(rows,0)
            # Полный перебор AF общего входа, у фиксированного входа перебирается каждый сохраняемый F.
            for af in (range(65536) if entry==0x6A0D else range(256)):
                initial=get_registers({'PC':entry,'SP':0xBFFE,'AF':af,
                    'HL':0x1357,'DE':0x2468,'BC':0x369C,'IX':0x47AD,'IY':0x58BE,
                    '^HL':0x69CF,'^DE':0x7AD0,'^BC':0x8BE1,'^AF':0x9CF2},None,False)
                initial[R]=(af^(af>>8))&255
                initial[I],initial[IFF],initial[IM]=af&255,af&1,af%3
                simulator.registers[:]=initial
                r=simulator.registers
                memory.out7ffd(previous);ports.out7ffd=previous;ports.writes.clear()
                trace.initial_r=initial[R];trace.m1=trace.steps=0;trace.prefix_counts.clear()
                for _ in range(5):
                    if r[PC]==0x3FFF:break
                    trace.before(memory,r[PC],r[R]);simulator.run();trace.after(r[R])
                else:raise AssertionError(('нет возврата',entry,af))
                trace.finish(r[R])
                value=0x11 if entry==0x6A0B else af>>8
                expected=initial.copy()
                expected[A],expected[B],expected[C]=value,0x7F,0xFD
                expected[PC],expected[SP]=0x3FFF,0xC000
                assert all(r[n]==expected[n] for n in range(len(r)) if n not in (R,T)),(entry,af)
                assert trace.m1==(5 if entry==0x6A0B else 4)
                assert ports.writes==[(0x7FFD,value)]
                assert memory.o7ffd==(previous if previous&32 else value)
                counts[entry]+=1
        # Проверка физической RAM после всех переключений, никакого заполняющего кода в этих входах нет.
        assert [bytes(bank) for bank in memory.banks]==original_banks
    report=dict(passed=True,cases=sum(counts.values()),cases_by_entry={f'{k:04X}':v for k,v in counts.items()},
        full_AF_of_general_entry=True,all_F_of_fixed_entry=True,
        paging_lock_profiles=[0x10,0x30],M1_by_entry={'6A0B':5,'6A0D':4},
        all_registers_except_time_checked=True,every_instruction_and_R_step_checked=True,
        all_physical_RAM_preserved=True,exact_port_write_checked=True,
        implicit_fallthrough_executed=True,irq_executed=False,native_execution=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/IntroPagingVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
