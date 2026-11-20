"""Копирование полной текстуры вступления, включая физический синоним банка 2.

Документация: ../../../Docs/IntroTextureBankCopy.md
"""
import json

from CheckIntro import ROOT,original_memory
from CheckActionParameterActivation import RecordedBanks
from CheckScreenUpdate import PortTrace,Simulator
from PackedRefreshTrace import PackedRefreshTrace
from skoolkit.simutils import get_registers,A,F,R,I,IFF,IM,PC,SP,T


def main():
    flat=original_memory()
    assert bytes(flat[0x6757:0x6763])==bytes.fromhex('0100402100801100c0edb0c9')
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
    rows=[row for region in flow if region['name']=='Intro'
          for row in region['instructions'] if 0x6757<=row['address']<0x6763]
    cases=0;counts={}
    # Проверка семи банков, банк 5 исключён из договора из-за синонима исполняемого кода и стека.
    for bank in (0,1,2,3,4,6,7):
        profiles=range(256) if bank==6 else range(16)
        for profile in profiles:
            banks=[bytearray((i*73+k*19+profile)&255 for i in range(16384)) for k in range(8)]
            banks[5][:]=bytes(flat[0x4000:0x8000])
            banks[5][0x1FFE:0x2000]=bytes((255,63))
            banks[2][-1]=(profile+bank*39)&255
            source=bytes(banks[2]);expected=[data.copy() for data in banks]
            expected[bank][:]=source
            memory=RecordedBanks(banks=banks,out7ffd=0x10|bank)
            simulator=Simulator(memory);ports=PortTrace(simulator);simulator.set_tracer(ports)
            initial=get_registers({'PC':0x6757,'SP':0x5FFE,'AF':((profile*73)&255)*256+profile,
                'HL':0x1357,'DE':0x2468,'BC':0x369C,'IX':0x47AD,'IY':0x58BE,
                '^HL':0x69CF,'^DE':0x7AD0,'^BC':0x8BE1,'^AF':0x9CF2},None,False)
            initial[R],initial[I],initial[IFF],initial[IM]=profile,profile^0xA5,profile&1,profile%3
            simulator.registers[:]=initial;r=simulator.registers
            trace=PackedRefreshTrace(rows,initial[R]);memory.writes=[];memory.recording=True
            for _ in range(16389):
                if r[PC]==0x3FFF:break
                trace.before(memory,r[PC],r[R]);simulator.run();trace.after(r[R])
            else:raise AssertionError(('нет возврата',bank,profile))
            memory.recording=False;trace.finish(r[R])
            wanted=initial.copy();wanted[2:8]=[0,0,0,0,0xC0,0]
            # Расчёт флагов последнего LDIR из входных S/Z/C и суммы A с последним исходным байтом.
            value=(initial[A]+source[-1])&255
            wanted[F]=(initial[F]&0xC1)|(value&8)|((value&2)<<4)
            wanted[PC],wanted[SP]=0x3FFF,0x6000
            assert all(r[n]==wanted[n] for n in range(len(r)) if n not in (R,T)),(bank,profile)
            assert trace.m1==32772 and trace.steps==16388
            assert memory.banks==expected and not ports.writes and memory.o7ffd==0x10|bank
            assert memory.writes==[(bank,i,value) for i,value in enumerate(source)],(bank,profile)
            cases+=1;counts[bank]=counts.get(bank,0)+1
    report=dict(passed=True,cases=cases,profiles_by_physical_bank=counts,
        all_initial_A_F_and_R_values_in_bank6=True,joint_AF_and_last_byte_exhausted=False,
        physical_bank2_alias_checked=True,bank5_excluded_by_contract=True,
        M1_per_call=32772,stepped_instructions_per_call=16388,
        every_instruction_and_R_step_checked=True,all_registers_except_time_checked=True,
        all_physical_banks_compared=True,every_write_address_value_and_order_checked=True,
        CPU_stack_writes=0,port_writes=0,irq_executed=False,native_execution=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/IntroTextureBankCopyVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
