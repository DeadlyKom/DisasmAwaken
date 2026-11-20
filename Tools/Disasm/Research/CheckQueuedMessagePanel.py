"""Исходная панель уведомлений и независимая компоновка текста после рамки."""
from pathlib import Path
import json, sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers, A,F,B,C,D,E,H,L,PC,SP
from CheckRowHighlight import make_context
from CheckJustifiedText import reference
from CheckInsetFrame import bitmap_address
from CheckPreviewFrame import FrameRefreshTrace


def main():
    station,_,banks=make_context();base=bytearray(65536)
    base[0x4000:0x8000]=bytes(banks[5]);base[0x8000:0xC000]=bytes(banks[2]);base[0xC000:]=bytes(banks[0])
    initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
    starts=[];cursor=0xCE19;rows=[]
    # Проверка всех семнадцати записей до отдельного начального LF описаний оснащения.
    for _ in range(17):
        assert base[cursor]==10;start=cursor+1;end=base.index(10,start)
        starts.append(start);rows.append(bytes(base[start:end]).decode('cp866'));cursor=end
    assert cursor==0xD1B9 and base[cursor+1]==10
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes());instructions=[row for region in flow if region['name']=='Station' for row in region['instructions']]
    own_rows=[row for row in instructions if 0x6E8A<=row['address']<0x6E99]
    for row in own_rows:
        raw=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(raw)]==raw
    own_trace=FrameRefreshTrace(own_rows,0);prefixes=[]
    for row in instructions:
        raw=bytes.fromhex(row['hex']);size=4 if raw[:2] in (b'\xdd\xcb',b'\xfd\xcb') else 2 if raw[0] in (0xCB,0xDD,0xED,0xFD) else 1
        prefixes.append(dict(address=row['address'],hex=raw[:size].hex()))
    tail_trace=FrameRefreshTrace(prefixes,0);tail_costs=set();own_commands=0
    cases=glyphs=0
    for row,start in enumerate(starts):
        for x,y,w,h in ((7,5,18,8),(2,1,28,20),(4,3,12,3)):
            for flags in (0,1):
                m=bytearray(base);s=Simulator(m);s.registers[:]=initial;r=s.registers;r[PC]=0x6E8A
                m[0x6E8B:0x6E8D]=bytes([10,0]);m[0x6E91]=row
                m[0xF0FD+160:0xF0FD+166]=bytes([x,y,w,h,flags,20]);m[0x8500:0x8600]=bytes([0x80,255])*128;m[0x8600:0x8900]=bytes(768)
                m[0x7FFE:0x8000]=bytes([255,63]);expected=None;caption_af=None;wakes=0
                r[15]=(cases*73+19)&255;tail_active=False;tail_before=None
                own_trace.instructions[0x6E8A]=bytes.fromhex('210A00');own_trace.instructions[0x6E90]=bytes([0x3E,row])
                own_trace.m1=own_trace.steps=0;own_trace.prefix_counts.clear()
                for _ in range(150000):
                    pc=r[PC]
                    if pc==0x3FFF:break
                    if pc==0x6E90:
                        caption_af=list(r[16:18]);tail_before=r.copy();tail_active=True
                        tail_trace.initial_r=r[15];tail_trace.m1=tail_trace.steps=0;tail_trace.prefix_counts.clear()
                    if pc==0xADCD:
                        assert r[H]*256+r[L]==start
                        widths=m[0x8900:0x8A00];positions=[];origin=(m[0xAEBB]+256*m[0xAEBF],m[0xAEC7]+256*m[0xAECB])
                        layout=reference(pc,m[start:],widths,m[0x6320],m[0x6321],m[0xAEB3],m[0xAEAB],r[B]*256+r[C],r[D],r[E],positions,origin)
                        expected=bytearray(m[0x4000:0x5B00])
                        for code,gx,gy in positions:
                            if gy>=m[0xAEAB] or gx+widths[code]>255 or gx+widths[code]>=m[0xAEB3]:continue
                            px=(origin[0]+gx)&65535;py=(origin[1]+gy)&65535
                            if px>255 or py>184:continue
                            for line,bits in enumerate(m[0x8A00+8*code:0x8A08+8*code]):
                                for bit in range(8):
                                    if px+bit<256 and bits&(128>>bit):expected[bitmap_address(py+line,(px+bit)//8)-0x4000]^=128>>((px+bit)&7)
                            glyphs+=1
                    if pc==0xC089:assert m[pc]==0x76;r[PC]+=1;wakes+=1
                    else:
                        own=0x6E8A<=pc<0x6E99
                        # Проверка подготовленных операндов собственного кода и R каждого шага текстового хвоста.
                        if own:own_trace.before(m,pc,r[15])
                        if tail_active:tail_trace.before(m,pc,r[15])
                        s.run()
                        if own:own_trace.after(r[15]);own_commands+=1
                        if tail_active:tail_trace.after(r[15])
                else:raise AssertionError(('instruction_limit',row,x,y,w,h,flags,hex(r[PC])))
                offset,ex,ey,a,f,bc,d,e,_=layout
                actual=(r[H]*256+r[L],m[0x6320],m[0x6321],r[A],r[F],r[B]*256+r[C],r[D],r[E])
                assert actual==(start+offset,ex,ey,a,f,bc,d,e),(row,x,y,w,h,flags,actual,layout)
                assert expected is not None and m[0x4000:0x5B00]==expected
                assert wakes==1 and r[SP]==0x8000 and r[8:12]==initial[8:12] and r[18:24]==initial[18:24] and r[16:18]==caption_af
                assert own_trace.m1==own_trace.steps==6
                tail_trace.finish(r[15]);tail_costs.add(tail_trace.m1)
                wanted=tail_before.copy();ptr=start+offset;wanted[:8]=[a,f,bc>>8,bc&255,d,e,ptr>>8,ptr&255];wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(tail_before[15]&128)|((tail_before[15]+tail_trace.m1)&127)
                assert all(r[i]==wanted[i] for i in range(len(r)) if i!=25)
                assert m[0x6E91]==row and m[0xBD26]==0;cases+=1
    report=dict(passed=True,cases=cases,source_rows_checked=rows,row_indices_checked=list(range(17)),
                independently_composed_glyphs=glyphs,whole_content_bitmap_and_attributes_compared=True,
                frame_uses_separate_caption_contract=True,real_caption_justify_and_glyph_code=True,
                explicit_halt_wakeups=cases,physical_table_records=17,table_end_exclusive=0xD1BA,
                arbitrary_row_indices_valid=False,
                irq_executed=False,native_execution=False,assembly_executed=False)
    report.update(own_M1=6,own_runtime_instructions_checked=own_commands,
                  own_physical_and_prepared_Index10_Row_bytes_checked=True,own_instruction_R_checked=True,
                  text_tail_all_registers_except_T_checked=True,text_tail_every_instruction_opcode_prefix_and_R_checked=True,
                  text_tail_mutable_immediate_operands_checked_per_instruction=False,
                  text_tail_full_M1_range=[min(tail_costs),max(tail_costs)],whole_frame_R_proved=False,
                  HALT_is_skipped_in_model=True,actual_IRQ_and_wait_time_proved=False)
    (ROOT/'Tools/Disasm/Reports/QueuedMessagePanelVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='source_rows_checked'},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
