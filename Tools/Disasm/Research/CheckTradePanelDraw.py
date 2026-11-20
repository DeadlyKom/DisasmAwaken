"""Полная торговая панель, заголовок и содержимое против независимых текстовых моделей."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,H,L,D,E,B,C,PC,SP
from CheckRowHighlight import make_context
from CheckTextStream import reference
from CheckTradeNumericColumns import expected as trade_expected
from CheckInsetFrame import bitmap_address
from CheckPreviewFrame import FrameRefreshTrace
from CheckPreviewCoordinateMultiply import Memory


def main():
    station,_,banks=make_context();base=bytearray(65536);base[0x4000:0x8000]=bytes(banks[5]);base[0x8000:0xC000]=bytes(banks[2]);base[0xC000:]=bytes(banks[0])
    initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes());all_rows=[row for region in flow if region['name']=='Station' for row in region['instructions']]
    own_rows=[row for row in all_rows if 0x7071<=row['address']<0x7096]
    for row in own_rows:
        raw=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(raw)]==raw
    own_trace=FrameRefreshTrace(own_rows,0);own_trace.instructions[0x7071]=bytes.fromhex('212200');prefixes=[]
    for row in all_rows:
        raw=bytes.fromhex(row['hex']);size=4 if raw[:2] in (b'\xdd\xcb',b'\xfd\xcb') else 2 if raw[0] in (0xCB,0xDD,0xED,0xFD) else 1
        prefixes.append(dict(address=row['address'],hex=raw[:size].hex()))
    tail_trace=FrameRefreshTrace(prefixes,0);tail_costs=set();own_costs=set()
    cases=numeric=skipped=0
    for height in (3,6,12,24):
        for flags in (0,1):
            for index in (0,1,29):
                for stock in (1,255):
                    m=bytearray(base);s=Simulator(m);s.registers[:]=initial;r=s.registers;r[PC]=0x7071;m[0x7072:0x7074]=bytes([34,0]);m[0x7026:0x7028]=index.to_bytes(2,'little')
                    m[0xF0FD+34*16:0xF0FD+34*16+6]=bytes([0,0,24,height,flags,5]);m[0x8500:0x8600]=bytes([0x80,255])*128;m[0x8600:0x8900]=bytes(768)
                    for row in range(30):m[0x9555+row*2:0x9557+row*2]=bytes([1,3]);m[0x9852+row*2:0x9854+row*2]=bytes([2,4])
                    m[0x9555+2*index]=stock;m[0x9555+60]=255;m[0x7FFE:0x8000]=bytes([255,63]);expected=None;wakes=0;expected_count=None
                    r[15]=(cases*73+19)&255;tail_active=False;own_trace.m1=own_trace.steps=0;own_trace.prefix_counts.clear()
                    for _ in range(220000):
                        pc=r[PC]
                        if pc==0x3FFF:break
                        if pc==0x7077:
                            tail_active=True;tail_trace.initial_r=r[15];tail_trace.m1=tail_trace.steps=0;tail_trace.prefix_counts.clear()
                        if pc==0x707F:
                            widths=m[0x8900:0x8A00];positions=[];origin=(m[0xAEBB]+256*m[0xAEBF],m[0xAEC7]+256*m[0xAECB]);width=m[0xAEB3];height_px=m[0xAEAB]
                            offset,ex,ey,a,f,_=reference(m[0xEBF3:],widths,m[0x6320],m[0x6321],width,height_px,0,(96,114,136,154,176),origin,32,positions=positions)
                            expected=bytearray(m[0x4000:0x5B00])
                            for code,gx,gy in positions:
                                if gy>=height_px or gx+widths[code]>255 or gx+widths[code]>=width:continue
                                px=origin[0]+gx;py=origin[1]+gy
                                if px>255 or py>184:continue
                                for line,bits in enumerate(m[0x8A00+8*code:0x8A08+8*code]):
                                    for bit in range(8):
                                        if px+bit<256 and bits&(128>>bit):expected[bitmap_address(py+line,(px+bit)//8)-0x4000]^=128>>((px+bit)&7)
                            if f&1:
                                expected_count=0;expected_hl=0xEBF3+offset;expected_de=0x247A;expected_cursor=(ex,ey);skipped+=1
                            else:
                                virtual=bytearray(m);virtual[0x4000:0x5B00]=expected;virtual[0x6320],virtual[0x6321]=ex,ey
                                expected,_,expected_cursor,expected_count,expected_de,expected_hl,_,_=trade_expected(virtual,index,width,height_px,origin);numeric+=1
                        if pc==0xC089:assert m[pc]==0x76;r[PC]+=1;wakes+=1
                        else:
                            own=0x7071<=pc<0x7096
                            # Проверка подготовленного собственного кода и R текстового хвоста без HALT рамки.
                            if own:own_trace.before(m,pc,r[15])
                            if tail_active:tail_trace.before(m,pc,r[15])
                            s.run()
                            if own:own_trace.after(r[15])
                            if tail_active:tail_trace.after(r[15])
                    else:raise AssertionError(('instruction_limit',height,flags,index,stock,hex(r[PC])))
                    expected_own=14 if f&1 else 16;assert own_trace.m1==own_trace.steps==expected_own;own_costs.add(expected_own)
                    tail_trace.finish(r[15]);tail_costs.add(tail_trace.m1)
                    count_flags=0x44 if expected_count==0 else ((expected_count&0xA8)|(0x40 if expected_count==0 else 0)|(0x10 if expected_count%16==0 else 0)|(4 if expected_count==128 else 0))
                    assert (r[A],r[F],m[0x7063],m[0x7068])==(expected_count,count_flags,expected_count,255)
                    assert (r[H]*256+r[L],r[D]*256+r[E],m[0x6320],m[0x6321])==(expected_hl,expected_de,*expected_cursor)
                    assert m[0x4000:0x5B00]==expected and wakes==1 and r[SP]==0x8000
                    assert r[8:12]==initial[8:12] and r[18:24]==initial[18:24] and m[0xBD26]==0;cases+=1
    # Проверка стандартного отключающего RET в первом байте, callback DrawColumns остаётся отдельным входом.
    for flags in range(256):
        m=bytearray(base);m[0x7071]=0xC9;m[0x7063]=0xA7;m[0x7068]=0x5A;m[0x7FFE:0x8000]=bytes([255,63]);s=Simulator(m);s.registers[:]=initial;r=s.registers;r[F]=flags;before=bytes(m)
        r[15]=flags;r[14]=flags^0xA5;r[26]=flags&1;r[27]=flags%3;before_registers=r.copy()
        s.run(start=0x7071,stop=0x3FFF)
        wanted=before_registers.copy();wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(flags&128)|((flags+1)&127)
        assert all(r[i]==wanted[i] for i in range(len(r)) if i!=25)
        assert bytes(m)==before and r[A]==initial[A] and r[F]==flags and r[2:12]==initial[2:12] and r[16:24]==initial[16:24] and r[SP]==0x8000
    # Проверка самостоятельного FinishCounts для всех AF' и всех начальных R без вызова рисователей.
    memory=Memory(base);memory[0x7FFE:0x8000]=[255,63];sim=Simulator(memory)
    finish_trace=FrameRefreshTrace([row for row in own_rows if row['address']>=0x7091],0)
    for af in range(65536):
        sim.registers[:]=initial;r=sim.registers;r[A]=(af>>8)^0xA5;r[F]=(af&255)^0x5A;r[16],r[17]=af>>8,af&255
        seed=(af>>8)^(af&255);r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;r[PC]=0x7091;wanted=r.copy()
        memory.recording=True;memory.writes=[];finish_trace.initial_r=seed;finish_trace.m1=finish_trace.steps=0;finish_trace.prefix_counts.clear()
        for _ in range(3):finish_trace.before(memory,r[PC],r[15]);sim.run();finish_trace.after(r[15])
        finish_trace.finish(r[15]);assert finish_trace.m1==finish_trace.steps==3 and memory.writes==[(0x7063,af>>8)]
        wanted[:2]=[af>>8,af&255];wanted[16:18]=[(af>>8)^0xA5,(af&255)^0x5A];wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(seed&128)|((seed+3)&127)
        assert all(r[i]==wanted[i] for i in range(len(r)) if i!=25)
    report=dict(passed=True,cases=cases,numeric_paths=numeric,header_rejection_paths=skipped,disabled_entry_cases=256,
                row_count_written_to_hover_operand=True,selection_reset_to_ff=True,header_and_numeric_bitmap_compared=True,
                caption_uses_separate_contract=True,real_caption_header_names_numbers_and_glyphs=True,
                explicit_halt_wakeups=cases,irq_executed=False,native_execution=False,assembly_executed=False)
    report.update(own_original_and_prepared_Index34_bytes_checked=True,own_instruction_R_checked=True,own_active_M1=sorted(own_costs),
                  tail_every_instruction_opcode_prefix_and_R_checked=True,tail_mutable_immediate_operands_checked_per_instruction=False,
                  tail_full_M1_range=[min(tail_costs),max(tail_costs)],whole_frame_R_proved=False,
                  disabled_RET_all_R_and_context_except_T_checked=True,disabled_RET_M1=1,
                  finish_counts_all_65536_alternate_AF_checked=True,finish_counts_all_registers_except_T_checked=True,
                  finish_counts_exact_single_write_checked=True,finish_counts_M1=3,finish_counts_AF_pairs_not_full_cartesian=True,
                  HALT_is_skipped_in_model=True,all_active_final_registers_proved=False)
    (ROOT/'Tools/Disasm/Reports/TradePanelDrawVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
