"""Сброс выбора корабельных панелей, полное сравнение банков и пересекающихся записей."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import get_registers,A,F,H,L,SP,PC
from CheckPreviewFrame import FrameRefreshTrace
from CheckHelpNewsOpening import opening_rows
from CheckRowHighlight import make_context
from CheckScreenUpdate import PortTrace,put
from CheckWorldSignature import logical_flags


def main():
 station,_,base=make_context();initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False);cases=0
 rows=opening_rows(station,0x7E1F,0x7E53);costs=set();whole_costs=set()
 for page in (0x10,0x18):
  for selector in (0,1,7,255):
   for set_index,clear_index in ((29,28),(28,29),(0,63),(63,0),(28,28)):
    for flags in range(256):
     m=SliceableMemory(banks=[bank.copy() for bank in base],out7ffd=page);s=Simulator(m);trace=PortTrace(s);s.set_tracer(trace);s.registers[:]=initial;r=s.registers;r[A]=selector
     # Подготовка разных исходных флагов и одинаковых индексов проверяет порядок SET, затем RES.
     put(m,0x7A83,set_index.to_bytes(2,'little'));put(m,0x7A56,clear_index.to_bytes(2,'little'))
     first=0xF101+16*set_index;last=0xF101+16*clear_index;m[first]=flags;m[last]=flags^0xA5
     m[0x6306]=page;m[0x68EB]=0xD3;m[0x7068]=0x81;m[0x67D7]=0x82;m[0x79DD]=0x83;m.banks[4][0x2146]=0x84;put(m,0x7FFE,[255,63]);expected=[b.copy() for b in m.banks]
     # Независимый результат меняет только перечисленные исходным алгоритмом байты и рабочие места CPU-стека.
     expected[5][0x2906]=selector;expected[5][0x28EB]=1;expected[5][0x27D7]=255;expected[5][0x39DD]=0
     expected[0][first-0xC000]|=1;expected[0][last-0xC000]&=254;expected[4][0x2146]=0;expected[5][0x2306]=page
     r[15]=flags;r[14]=flags^0xA5;r[26]=flags&1;r[27]=flags%3;r[PC]=0x7E1F;proof=FrameRefreshTrace(rows,flags);whole=0;lowest=r[SP]
     # Проверка каждого шага R полного сброса без IRQ, свои команды сверяются по полным исходным байтам.
     while r[PC]!=0x3FFF:
      pc=r[PC];own=pc in proof.instructions
      if own:proof.before(m,pc,r[15])
      opcode=m[pc];increment=2 if opcode in (0xCB,0xED,0xDD,0xFD) else 1
      assert not (opcode==0xED and m[pc+1] in (0x4F,0x5F))
      before_r=r[15];s.run();whole+=increment;lowest=min(lowest,r[SP])
      assert r[15]==(before_r&128)|((before_r+increment)&127)
      if own:proof.after(r[15])
     costs.add(proof.m1);whole_costs.add(whole)
     assert r[14]==flags^0xA5 and r[26]==flags&1 and r[27]==flags%3
     assert lowest==0x7FFA
     assert r[H]*256+r[L]==last and r[A]==page and r[F]==logical_flags(page) and r[SP]==0x8000
     assert r[2:6]==initial[2:6] and r[8:12]==initial[8:12] and r[16:24]==initial[16:24]
     assert trace.writes==[(0x7FFD,page|4),(0x7FFD,page)] and m.o7ffd==page
     # Проверка точных четырёх остаточных байтов стека после последнего банкового CALL и сохранения BC.
     expected[5][0x3FFA:0x3FFE]=[0xC9,0x36,0x52,0x7E]
     assert all(actual==want for actual,want in zip(m.banks,expected)),(page,selector,set_index,clear_index,flags)
     cases+=1
 report=dict(passed=True,own_original_full_bytes_each_R_checked=True,whole_execution_each_R_checked=True,own_M1=sorted(costs),whole_M1=sorted(whole_costs),initial_R_values=256,all_eight_banks_including_exact_stack_bytes_compared=True,lowest_SP=0x7FFA,cases=cases,all_frame_flag_bytes=True,aliased_records_set_then_clear=True,original_banked_write_and_port_trace=True,irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/ShipPanelResetVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
