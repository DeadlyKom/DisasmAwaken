"""Исходный общий выход прокрутки с сохранённой парой координат на стеке."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import get_registers,A,F,SP,D,E,PC
from CheckPreviewFrame import FrameRefreshTrace
from CheckRowHighlight import make_context
from CheckScreenUpdate import put,PortTrace,pointer_image


def main():
    station,_,banks=make_context();initial=get_registers({'SP':0x7FFC,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
    baseline=[(i*73+(i>>8)*19+17)&255 for i in range(8192)];cases=0
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    rows=[row for region in flow if region['name']=='Station' for row in region['instructions'] if 0xA1CD<=row['address']<0xA1D6]
    assert len(rows)==4
    for row in rows:
        raw=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(raw)]==raw
    full_costs=set();stack_max=0
    for page in (0x10,0x18):
        for x in (0,7,248,255):
            for y in range(192):
                m=SliceableMemory(banks=[b.copy() for b in banks],out7ffd=page);s=Simulator(m);ports=PortTrace(s);s.set_tracer(ports)
                put(m,0x4000,baseline);put(m,0x8500,bytes([0x80,255])*128);put(m,0x8600,bytes(768));m[0x6306]=page
                put(m,0x6307,[10,20]);m[0x6548]=1;m[0x9B16]=1;put(m,0x7FFC,[x,y,255,63]);s.registers[:]=initial
                r=s.registers;seed=(cases*73+19)&255;r[A:F+1]=[seed,seed^0xA5];r[15]=seed;r[14]=seed^0x5A;r[26]=seed&1;r[27]=seed%3;r[PC]=0xA1CD;before=r.copy();proof=FrameRefreshTrace(rows,seed);whole=0;lowest=r[SP]
                # Проверка каждого шага R выхода и указателя без IRQ, собственные инструкции сверяются с исходными байтами.
                while r[PC]!=0x3FFF:
                    pc=r[PC];own=pc in proof.instructions
                    if own:proof.before(m,pc,r[15])
                    opcode=m[pc];increment=2 if opcode in (0xCB,0xED,0xDD,0xFD) else 1
                    assert not (opcode==0xED and m[pc+1] in (0x4F,0x5F))
                    previous_r=r[15];s.run();whole+=increment;lowest=min(lowest,r[SP])
                    assert r[15]==(previous_r&128)|((previous_r+increment)&127)
                    if own:proof.after(r[15])
                assert proof.m1==5 and proof.steps==4
                assert r[15]==(seed&128)|((seed+whole)&127)
                assert r[14]==seed^0x5A and r[26]==seed&1 and r[27]==seed%3
                assert not ports.writes and bytes(m[0x7FFC:0x8000])==bytes((0xD5,0xA1,255,63))
                full_costs.add(whole);stack_max=max(stack_max,0x7FFC-lowest)
                assert m[0x6307:0x6309]==[x,y] and m[0x9B16]==0 and m[0x6548]==0
                assert m[0x4000:0x6000]==pointer_image(baseline,station,x,y)
                assert (r[D],r[E])==(y,x) and r[A:F+1]==before[A:F+1] and r[2:4]==initial[2:4] and r[6:12]==initial[6:12] and r[18:24]==initial[18:24]
                assert r[SP]==0x8000 and m[0x6306]==page and m.o7ffd==page;cases+=1
    report=dict(passed=True,own_original_full_bytes_each_R_checked=True,own_M1=5,whole_execution_each_R_checked_without_IRQ=True,whole_M1=sorted(full_costs),initial_R_and_AF_values=256,own_return_word_and_external_return_checked=True,no_port_writes=True,observed_stack_depth_below_entry_max=stack_max,cases=cases,all_pointer_y_0_191=True,pointer_x=[0,7,248,255],saved_xy_popped_before_return=True,
                bitmap_and_attributes_compared=True,real_resume_pointer=True,owner_zero_fixture=True,
                irq_executed=False,native_execution=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/ScrollPointerExitVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
