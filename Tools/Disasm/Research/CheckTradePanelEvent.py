"""Развилки торгового действия, реальные список и снятие полосы, выходы к отдельно проверенным дочерним входам.

Документация: ../../../Docs/TradePanel.md#изоляция-тестового-списка
"""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from ScratchCodeIsolation import GuardedScratchSimulator as Simulator
from skoolkit.simulator import Simulator as FlatSimulator
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import get_registers,A,F,H,L,D,E,PC,SP
from CheckRowHighlight import make_context
from CheckScreenUpdate import PortTrace,put
from CheckPreviewFrame import FrameRefreshTrace
from CheckGlyphRenderer import compare_flags


def main():
    Simulator.reset_guard_stats()
    station,_,banks=make_context();initial=get_registers({'SP':0x7FFE,'HL':0x7071,'DE':34,'BC':0x36C9,'AF':0x5A5D,'IX':0xF31D,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
    flat=bytearray(65536);flat[0x4000:0x8000]=bytes(banks[5]);flat[0x8000:0xC000]=bytes(banks[2]);flat[0xC000:]=bytes(banks[0]);s=FlatSimulator(flat);gates=0;codes={9:0,10:0};no_row=0
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes());prefixes={};gate_rows=[]
    for region in flow:
        if region['name'] not in ('Station','Map'):continue
        rows=[]
        for row in region['instructions']:
            raw=bytes.fromhex(row['hex']);size=4 if raw[:2] in (b'\xdd\xcb',b'\xfd\xcb') else 2 if raw[0] in (0xCB,0xDD,0xED,0xFD) else 1
            rows.append(dict(address=row['address'],hex=raw[:size].hex()))
            if region['name']=='Station' and 0x702F<=row['address']<0x7044:
                assert station[row['offset']:row['offset']+len(raw)]==raw;gate_rows.append(row)
        prefixes[region['name']]={r['address']:bytes.fromhex(r['hex']) for r in rows}
    prefixes['Station'][0xCC17]=bytes([0x37])
    gate_trace=FrameRefreshTrace(gate_rows,0);full_trace=FrameRefreshTrace([],0);gate_seeds=set();whole_seeds=set();whole_costs=set();own_costs=set()
    def gate(origin,x,row):
        nonlocal gates,no_row
        flat[0xAEBB]=origin;flat[0x6307:0x6309]=bytes([x,83]);flat[0x7068]=row;flat[0x7FFE:0x8000]=bytes([255,63]);s.registers[:]=initial;r=s.registers;r[PC]=0x702F
        seed=gates&255;r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;r[F]=seed^0xA5;before=r.copy()
        gate_trace.initial_r=seed;gate_trace.m1=gate_trace.steps=0;gate_trace.prefix_counts.clear()
        for _ in range(25):
            if r[PC] in (0x7044,0x3FFF):break
            gate_trace.before(flat,r[PC],r[15]);s.run();gate_trace.after(r[15])
        else:raise AssertionError('Не завершается выбор торговой колонки')
        if row==255:assert r[PC]==0x3FFF and r[A]==0 and r[SP]==0x8000;no_row+=1
        else:
            expected=10 if ((x-origin)&255)<135 else 9
            assert r[PC]==0x7044 and r[A]==expected and r[H]*256+r[L]==83*256+x and r[SP]==0x7FFE;codes[expected]+=1
        relative=(x-origin)&255;cost=3 if row==255 else 11 if relative<135 else 12
        gate_trace.finish(r[15]);assert gate_trace.m1==cost
        wanted=before.copy()
        if row==255:wanted[:2]=[0,0x50|(before[F]&1)];wanted[PC]=0x3FFF;wanted[SP]=0x8000
        else:
            wanted[:2]=[10,compare_flags(relative,135)] if relative<135 else [9,0x0A]
            wanted[H],wanted[L]=83,x;wanted[PC]=0x7044
        wanted[15]=(seed&128)|((seed+cost)&127)
        assert all(r[i]==wanted[i] for i in range(len(r)) if i!=25)
        gate_seeds.add(seed);gates+=1
    for origin in range(256):
        for x in range(256):gate(origin,x,0)
    for row in range(256):
        for x in (0,134,135,255):gate(0,x,row)
    whole=early=closed=scrolled=script=empty=0
    for selector in range(256):
        for same_row in (False,True):
            for selected in (0,255):
                m=SliceableMemory(banks=[b.copy() for b in banks],out7ffd=0x10);s=Simulator(m);s.set_tracer(PortTrace(s));s.registers[:]=initial;r=s.registers;r[A]=selector;r[PC]=0x6FF1
                put(m,0x7072,[34,0]);put(m,0x7D78,[35,0]);put(m,0x5F00,[0x21,63,0,0xC9]);put(m,0x9CA6,[0,0xB4]);put(m,0xB400,[0,0x5F,0x77,0x7D,0x71,0x70,1,1]+[0]*128)
                put(m,0xF31D,[0,0,24,12,6,5]);put(m,0x8500,bytes([0x80,255])*128);put(m,0x8600,bytes(768));put(m,0x6307,[50,3 if same_row else 80]);m[0xAEC7]=3;m[0xAECB]=0;m[0xAEBB]=3;m[0x6306]=0x10
                m[0x9E78]=0;m[0xCA20]=6;m[0x9A82]=0xA7;m[0x6548]=1;m[0x9B16]=0;put(m,0x9A90,[0x58,0x9A]);put(m,0x9A8D,[255,255]);m[0x7068]=selected;m[0x7063]=30;put(m,0x7026,[5,0]);put(m,0x7FFE,[255,63])
                # Проверка отсутствия исполнения искусственного списка и его физического хвоста вместо кода глифа.
                s.guard_scratch(((0xB400,0xB488),))
                seed=whole&255;r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;system=(r[14],r[26],r[27])
                full_trace.initial_r=seed;full_trace.m1=full_trace.steps=0;full_trace.prefix_counts.clear();own=0
                for _ in range(40000):
                    if r[PC] in (0xA1D6,0x7044,0x3FFF):break
                    pc=r[PC];full_trace.instructions=prefixes['Map' if pc>=0xC000 and m.o7ffd&7==1 else 'Station']
                    full_trace.before(m,pc,r[15]);own+=full_trace.increment if 0x6FF1<=pc<0x7044 else 0
                    s.run();full_trace.after(r[15])
                else:raise AssertionError(('instruction_limit',selector,same_row,selected,hex(r[PC])))
                full_trace.finish(r[15]);assert system==(r[14],r[26],r[27]);whole_seeds.add(seed);whole_costs.add(full_trace.m1);own_costs.add(own)
                expected_own=2 if selector&128 else (7 if selected==255 else 15) if selector==1 else 9 if same_row else 20
                assert own==expected_own,(selector,same_row,selected,own,expected_own)
                if selector&128:
                    assert r[PC]==0x3FFF and (r[A],r[F])==(selector,(selector&0xA8)|1) and m[0x9A82]==0xA7;early+=1
                elif selector==1:
                    if selected==255:assert r[PC]==0x3FFF and (r[A],r[F])==(0,0x50);empty+=1
                    else:assert r[PC]==0x7044 and r[A]==10;script+=1
                elif same_row:
                    assert r[PC]==0x3FFF and m[0xB400:0xB404]==[0,0x5F,1,1] and m[0x9A82]==0 and r[D]*256+r[E]==35;closed+=1
                else:
                    assert r[PC]==0xA1D6 and (r[A],r[H]*256+r[L],r[SP])==(32,5,0x7FFC)
                    assert m[0x7068]==255 and m[0xA235:0xA237]==[29,0] and m[0xA265:0xA267]==[0x8E,0x70];scrolled+=1
                whole+=1
    report=dict(passed=True,column_gate_cases=gates,column_event_codes=codes,no_selection_gate_cases=no_row,whole_dispatch_cases=whole,
                early_bit7_cases=early,two_panel_close_cases=closed,scroll_dispatch_cases=scrolled,event_dispatch_cases=script,no_selection_returns=empty,
                all_pointer_x_and_origin_low_bytes=True,all_selector_bytes=True,real_repaint_list_and_row_toggle=True,
                child_scroll_report='ScrollWindowVerification.json',script_body_not_executed=True,
                irq_executed=False,native_execution=False,assembly_executed=False)
    assert gate_seeds==whole_seeds==set(range(256))
    report.update(column_gate_all_registers_except_T_checked=True,column_gate_original_full_instruction_bytes_and_R_checked=True,
                  column_gate_M1={'no_row':3,'sell':11,'buy':12},all_initial_R_in_gate_and_dispatch=True,
                  partial_dispatch_every_opcode_prefix_bank_and_R_checked=True,partial_dispatch_mutable_immediate_operands_checked=False,
                  partial_dispatch_M1_range=[min(whole_costs),max(whole_costs)],partial_own_M1=sorted(own_costs),
                  varied_I_IM_IFF_preserved=True,full_script_scroll_and_repaint_R_proved=False)
    report['scratch_code_isolation']=Simulator.guard_stats()
    (ROOT/'Tools/Disasm/Reports/TradePanelEventVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
