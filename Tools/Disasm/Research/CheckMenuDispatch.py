"""Развилка действия меню, явный договор RepaintAndFlag и исходное удаление элементов."""
from pathlib import Path
from itertools import product
import json
import sys

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'))
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,D,E,H,L,PC,SP
from CheckRowHighlight import make_context
from CheckScreenUpdate import put
from CheckPreviewFrame import FrameRefreshTrace


def main():
    station,_,base=make_context()
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    station_rows=[row for region in flow if region['name']=='Station' for row in region['instructions']]
    own_rows=[row for row in station_rows if 0x753C<=row['address']<0x7573]
    for row in own_rows:
        data=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(data)]==data
    prefixes=[dict(address=row['address'],hex=bytes.fromhex(row['hex'])[:2 if bytes.fromhex(row['hex'])[0] in (0xCB,0xDD,0xED,0xFD) else 1].hex()) for row in station_rows]
    own_costs=set();partial_costs=set();input_R=set()
    initial=get_registers({'SP':0x7FFE,'HL':0x7583,'DE':40,'BC':0x36C9,
                           'IX':0xF37D,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,
                           '^BC':0x58BE,'^AF':0x69CF},None,False)
    targets=(0xA770,0xA781,0xA7B7,0xA7E0,0xA7E3,0xA7E9,0xA7EF,0xCBA9)
    cases=dispatched=empty=early=row_checks=0
    rows={}
    def fixture():
        memory=SliceableMemory(banks=[bank.copy() for bank in base],out7ffd=0x10)
        simulator=Simulator(memory);simulator.registers[:]=initial;r=simulator.registers
        put(memory,0x7FFE,[255,63]);put(memory,0x9CA6,[0,0xE0])
        put(memory,0x7000,[0x21,40,0]);put(memory,0xE000,[0,0x70,1,1]+[0xA5]*256)
        memory[0x9A82]=0x5A;return memory,simulator,r
    inputs=list(product(range(256),(0,1),(0,7,64,255)))
    inputs+=list(product((0,1,2,0x80,255),(0,1),range(256)))
    for selector,carry,previous in inputs:
        memory,simulator,r=fixture();memory[0x757A]=previous;memory[0x6308]=11;memory[0xAEC7]=3
        r[PC]=0x753C;visited_repaint=0
        seed=(cases*73+19)&255;r[15]=seed;input_R.add(seed)
        partial=FrameRefreshTrace(prefixes,seed);own=FrameRefreshTrace(own_rows,seed)
        for _ in range(2000):
            if r[PC]==0x3FFF or r[PC] in targets:break
            if r[PC]==0xCBEB:
                # Подмена только договора перерисовки, байты исходной развилки и удаления не меняются.
                r[A],r[F]=selector,carry
                sp=r[SP];r[PC]=memory[sp]+256*memory[sp+1];r[SP]+=2;visited_repaint+=1
            else:
                # Проверка отсутствия исполнения двух исходных фикстур, их адреса не переносились.
                pc=r[PC];assert not (0xE000<=pc<0xE104 or 0x7000<=pc<0x7003)
                partial.before(memory,pc,r[15])
                is_own=0x753C<=pc<0x7573
                if is_own:own.before(memory,pc,r[15])
                simulator.run()
                partial.after(r[15])
                if is_own:own.after(r[15])
        else:raise AssertionError('Развилка меню не завершилась')
        assert visited_repaint==1
        expected_own=2 if carry else 7 if selector!=1 else 8 if previous==255 else 10+2*previous if previous<7 else 24
        assert own.steps==own.m1==expected_own
        own_costs.add(own.m1);partial_costs.add(partial.m1);partial.finish(r[15])
        if carry:
            assert r[PC]==0x3FFF and memory[0xE000:0xE004]==[0,0x70,1,1]
            assert (r[A],r[F])==(selector,carry);early+=1
        elif selector==1:
            assert memory[0xE000:0xE002]==[1,1] and memory[0x9A82]==0
            if previous==255:
                assert r[PC]==0x3FFF and r[A]==0 and r[F]&0x40;empty+=1
            else:
                expected=targets[previous] if previous<7 else 0xCBA9
                assert r[PC]==expected
                if previous>=7:assert r[H]*256+r[L]==0x7492
                rows[str(previous)]=f'{expected:04X}';dispatched+=1
        else:
            assert r[PC]==0x3FFF and memory[0xE000:0xE004]==[0,0x70,1,1]
            assert not r[F]&0x40
        assert r[SP]==(0x8000 if r[PC]==0x3FFF else 0x7FFE)
        cases+=1
    # Проверка всех пар пиксельных Y, сравниваются лишь целые номера восьмипиксельных строк.
    for pointer_y,top in product(range(256),repeat=2):
        memory,simulator,r=fixture();memory[0x6308]=pointer_y;memory[0xAEC7]=top
        simulator.run(start=0xC85E,stop=0x3FFF)
        match=pointer_y//8==top//8
        assert memory[0xE000:0xE004]==([1,1,0xA5,0xA5] if match else [0,0x70,1,1])
        assert r[SP]==0x8000 and r[D]*256+r[E]==40 and r[H]*256+r[L]==0x7583
        assert r[3]==pointer_y//8 and bool(r[F]&0x40)==match
        row_checks+=1
    report=dict(passed=True,method='original_menu_dispatch_with_explicit_repaint_contract_and_real_remove_code',
                dispatch_cases=cases,command_transfers=dispatched,empty_selection_returns=empty,
                repaint_carry_returns=early,row_comparison_cases=row_checks,
                selected_targets=rows,repaint_is_explicit_stub=True,command_bodies_executed=False,
                own_original_full_bytes_and_each_R_checked=True,own_M1=sorted(own_costs),
                partial_real_instruction_R_verified=True,partial_M1_range=[min(partial_costs),max(partial_costs)],
                initial_R_values=len(input_R),repaint_R_excluded=True,command_body_R_excluded=True,
                original_fixture_addresses_guarded=True,
                irq_executed=False,native_execution=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/MenuDispatchVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='selected_targets'},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
