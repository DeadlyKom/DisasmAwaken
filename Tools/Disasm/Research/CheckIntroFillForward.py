"""Безопасные длины FillForward и отдельная граница самоперезаписи при BC=0.

Документация: ../../../Docs/IntroFillForward.md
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
    assert bytes(flat[0x6A17:0x6A1E])==bytes.fromhex('545d1377edb0c9')
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
    rows=[row for region in flow if region['name']=='Intro' for row in region['instructions']
          if 0x6A17<=row['address']<0x6A1E]
    profiles=[(0x7000,1+(value&15),value,(value*73)&255) for value in range(256)]
    profiles.extend((start,count,0xA5,0xD7) for start,count in
                    ((0x4000,1),(0x7FFF,1),(0x8000,0x7FFF),(0xC000,0x3FFF),(0xFFFE,1)))
    for index,(start,count,value,flags) in enumerate(profiles):
        memory=WriteMemory(flat);expected=list(memory)
        expected[start:start+count+1]=[value]*(count+1)
        initial=get_registers({'PC':0x6A17,'SP':0xBFFE,'HL':start,'DE':0x1357,
            'BC':count,'AF':value*256+flags,'IX':0x2468,'IY':0x369C,
            '^HL':0x47AD,'^DE':0x58BE,'^BC':0x69CF,'^AF':0x7AD0},None,False)
        # Большие заполнения не должны затрагивать внешний адрес возврата, стек переносится в фиксированную RAM.
        initial[SP]=0x5FFE;memory[0x5FFE:0x6000]=[255,63];expected[0x5FFE:0x6000]=[255,63]
        initial[R],initial[I],initial[IFF],initial[IM]=index&255,(index^0xA5)&255,index&1,index%3
        simulator=Simulator(memory);simulator.registers[:]=initial;r=simulator.registers
        trace=PackedRefreshTrace(rows,initial[R]);memory.writes=[];memory.recording=True
        for _ in range(count+6):
            if r[PC]==0x3FFF:break
            trace.before(memory,r[PC],r[R]);simulator.run();trace.after(r[R])
        else:raise AssertionError(('нет возврата',start,count))
        memory.recording=False;trace.finish(r[R])
        wanted=initial.copy();end=start+count
        wanted[H],wanted[L],wanted[D],wanted[E]=end>>8,end&255,((end+1)&65535)>>8,(end+1)&255
        wanted[2],wanted[3]=0,0
        t=(2*value)&255;wanted[F]=(flags&0xC1)|(t&8)|((t&2)<<4)
        wanted[PC],wanted[SP]=0x3FFF,0x6000
        assert all(r[n]==wanted[n] for n in range(len(r)) if n not in (R,T)),(start,count)
        assert trace.m1==2*count+5 and trace.steps==count+5
        assert memory==expected and memory.writes==[(start+i,value) for i in range(count+1)]
    # Проверка BC=0 на исходном коде до первого изменения исполняемого LDIR, полное завершение не подставляется.
    memory=WriteMemory(flat);memory[0x5FFE:0x6000]=[255,63]
    simulator=Simulator(memory);simulator.registers[:]=get_registers(
        {'PC':0x6A17,'SP':0x5FFE,'HL':0x8000,'BC':0,'AF':0xA500},None,False)
    r=simulator.registers;transfers=0
    for _ in range(65541):
        pc=r[PC]
        if pc==0x6A1B and bytes(memory[pc:pc+2])!=bytes.fromhex('edb0'):break
        assert pc!=0x3FFF
        if pc==0x6A1B:transfers+=1
        simulator.run()
    else:raise AssertionError('не обнаружена граница самоперезаписи')
    assert transfers==59931 and r[PC]==0x6A1B and memory[0x6A1B]==0
    assert r[2]*256+r[3]==65536-transfers
    report=dict(passed=True,safe_profiles=len(profiles),all_A_F_R_values_separately=True,
        joint_register_inputs_exhausted=False,all_memory_and_write_order_checked=True,
        all_registers_except_time_checked=True,every_safe_instruction_and_R_step_checked=True,
        M1_formula='2*n+5',safe_length_definition='n=BC, 1<=n, start+n<=FFFF, no code/stack overlap',
        zero_counter_transfers_before_current_opcode_change=transfers,
        zero_counter_stopped_before_modified_opcode_execution=True,zero_counter_completed=False,
        zero_counter_ROM_fixture='zeros, no native ROM execution',
        physical_banking_checked=False,irq_executed=False,native_execution=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/IntroFillForwardVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
