"""Матрица восьми младших и восьми старших полубайтов, точный контекст и стек.

Документация: ../../../Docs/IntroAttributeNibbles.md
"""
from collections import Counter
import json

from CheckIntro import ROOT,original_memory,Simulator
from PackedRefreshTrace import PackedRefreshTrace
from skoolkit.simutils import get_registers,A,F,H,L,D,E,IXh,IXl,IYl,PC,SP,R,I,IFF,IM,T


class WriteMemory(list):
    recording=False

    def __setitem__(self,key,value):
        if self.recording:self.writes.append((key,value))
        super().__setitem__(key,value)


def main():
    flat=original_memory()
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
    rows=[row for region in flow if region['name']=='Intro' for row in region['instructions']
          if 0x6964<=row['address']<0x6983]
    profiles=[(0x7000,0x7100,0x7400|phase,False) for phase in range(256)]
    profiles.extend(((0x6993,0x6993,0x60C0,True),(0x699B,0x699B,0x61C0,True),
                     (0x70FC,0x71FC,0x74FF,False)))
    values=set()
    for index,(low_address,high_address,target,original) in enumerate(profiles):
        memory=WriteMemory(flat);memory[0x5FFE:0x6000]=[255,63]
        if not original:
            memory[low_address:low_address+8]=[(r*37+index)&255 for r in range(8)]
            memory[high_address:high_address+8]=[(c*73+index*19)&255 for c in range(8)]
        low=list(memory[low_address:low_address+8]);high=list(memory[high_address:high_address+8])
        writes=[((target&0xFF00)|((target+8*r+c)&255),(high[c]&0xF0)|(low[r]&15))
                for r in range(8) for c in range(8)]
        expected=list(memory)
        for address,byte in writes:expected[address]=byte;values.add(byte)
        expected[0x5FFC:0x5FFE]=[high_address&255,high_address>>8]
        initial=get_registers({'PC':0x6964,'SP':0x5FFE,'HL':low_address,'BC':high_address,'DE':target,
            'AF':(((index*73)&255)<<8)|(index&255),'IX':0x2468,'IY':0x369C,
            '^HL':0x47AD,'^DE':0x58BE,'^BC':0x69CF,'^AF':0x7AD0},None,False)
        initial[R],initial[I],initial[IFF],initial[IM]=index&255,(index^0xA5)&255,index&1,index%3
        simulator=Simulator(memory);simulator.registers[:]=initial;r=simulator.registers
        trace=PackedRefreshTrace(rows,initial[R]);memory.writes=[];memory.recording=True
        for _ in range(587):
            if r[PC]==0x3FFF:break
            trace.before(memory,r[PC],r[R]);simulator.run();trace.after(r[R])
        else:raise AssertionError(('нет возврата',index))
        memory.recording=False;trace.finish(r[R])
        wanted=initial.copy();end=(low_address+8)&65535
        wanted[H],wanted[L],wanted[E]=end>>8,end&255,(target+64)&255
        wanted[A],wanted[F],wanted[IXh],wanted[IXl],wanted[IYl]=writes[-1][1],0x42,0,0,low[7]&15
        wanted[PC],wanted[SP]=0x3FFF,0x6000
        assert all(r[k]==wanted[k] for k in range(len(r)) if k not in (R,T)),index
        assert trace.m1==739 and trace.steps==586 and memory==expected
        copied=[(address,byte) for address,byte in memory.writes if address&0xFF00==target&0xFF00]
        assert copied==writes
        frames=Counter((address,byte) for address,byte in memory.writes if 0x5FFC<=address<0x5FFE)
        assert frames==Counter({(0x5FFC,high_address&255):8,(0x5FFD,high_address>>8):8})
        assert len(memory.writes)==80
    assert values==set(range(256))
    report=dict(passed=True,profiles=len(profiles),all_destination_initial_E_values=True,
        all_attribute_output_values_observed=True,all_joint_input_bytes_exhausted=False,
        original_shared_seed_profiles=2,source_pointer_page_crossing_checked=True,
        all_registers_except_time_checked=True,every_instruction_and_R_step_checked=True,
        all_flat_RAM_compared=True,destination_write_order_checked=True,
        temporary_stack_write_multiplicities_checked=True,hardware_stack_bus_order_checked=False,
        M1_per_call=739,stepped_instructions_per_call=586,
        physical_banking_checked=False,irq_executed=False,native_execution=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/IntroAttributeNibblesVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
