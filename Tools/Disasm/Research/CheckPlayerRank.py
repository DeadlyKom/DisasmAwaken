"""Все слова счётчика ранга и исходный вывод на пограничных значениях."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,SP,PC
from CheckRowHighlight import make_context
from CheckPreviewFrame import FrameRefreshTrace
from CheckPreviewCoordinateMultiply import Memory


def main():
 station,_,banks=make_context();memory=Memory([0]*65536)
 for address,bank in ((0x4000,5),(0x8000,2),(0xC000,0)):memory[address:address+16384]=bytes(banks[bank])
 original=memory.copy();sim=Simulator(memory)
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 rows=[row for region in flow if region['name']=='Station' for row in region['instructions'] if 0xAC74<=row['address']<0xACE3]
 for row in rows:
  raw=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(raw)]==raw
 proof=FrameRefreshTrace(rows,0);selection_costs=set();full_costs=set()
 def expected_m1(score):
  # Расчёт выборки отдельно от исполнения, ED-чтение слова учитывает две M1.
  cost=5
  for threshold in thresholds:
   same_high=score>>8==threshold>>8
   if score>=threshold:
    cost+=7 if same_high else 4
    break
   cost+=10 if same_high else 9
  return cost+5+2*min(index(score),5)
 def step(own=True):
  r=sim.registers;pc=r[PC];old=r[15];opcode=memory[pc]
  assert not (opcode==0xED and memory[pc+1] in (0x4F,0x5F))
  assert opcode!=0x76
  if own:proof.before(memory,pc,old)
  sim.opcodes[opcode]()
  if own:proof.after(r[15])
  increment=2 if opcode in (0xCB,0xED,0xDD,0xFD) else 1
  assert r[15]==((old&128)|((old+increment)&127))
  return increment
 initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5C,'IX':0x2468,'IY':0x5C3A,
  '^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 thresholds=[int.from_bytes(memory[a:a+2],'big') for a in range(0xAD21,0xAD2D,2)]
 assert thresholds==[10000,3000,1000,300,100,30]
 texts=(0xACEB,0xACF4,0xACFD,0xAD06,0xAD0F,0xAD17,0xACE3);selection=rendered=0
 def index(score):return next((i for i,value in enumerate(thresholds) if score>=value),6)
 for score in range(65536):
  sim.registers[:]=initial;r=sim.registers;memory[0x984C:0x984E]=score.to_bytes(2,'little')
  seed=score&255;r[15]=seed;r[14]=seed^0x5A;r[26]=seed&1;r[27]=seed%3;r[PC]=0xAC7A;before=r.copy()
  proof.initial_r=seed;proof.m1=proof.steps=0;proof.prefix_counts.clear();memory.writes=[];memory.recording=True
  while r[PC]!=0xBD08:step()
  memory.recording=False;proof.finish(r[15]);assert proof.m1==expected_m1(score);selection_costs.add(proof.m1)
  assert not memory.writes and all(r[i]==before[i] for i in range(len(r)) if i not in (A,F,B,C,D,E,H,L,15,PC,25))
  rank=index(score)
  assert (r[H]*256+r[L],r[D]*256+r[E],r[B],r[C],r[A],r[F],r[SP])==(texts[rank],score,6-rank,rank,rank,0x44 if rank==0 else 0x42 if rank<6 else 2,0x7FFE)
  assert r[8:12]==initial[8:12] and r[16:24]==initial[16:24];selection+=1
 # Проверка полного префикса и выбранного имени с настоящим PrintText без заглушек.
 for score in sorted({0,65535,*[n+d for n in thresholds for d in (-1,0,1)]}):
  memory[:]=original;memory[0x984C:0x984E]=score.to_bytes(2,'little');memory[0x7FFE:0x8000]=bytes([255,63])
  for address,value in ((0x6320,0),(0x6321,0),(0xAEAB,192),(0xAEB3,255),(0xAEBB,0),(0xAEBF,0),(0xAEC7,0),(0xAECB,0),(0xBD26,1)):memory[address]=value
  sim.registers[:]=initial;r=sim.registers;r[PC]=0xAC74;r[15]=score&255;seen=[];previous=None;total=0
  proof.m1=proof.steps=0;proof.prefix_counts.clear()
  for _ in range(30000):
   if r[PC]==0x3FFF:break
   if r[PC]==0xBD08 and previous in (0xAC77,0xACBC,0xACC2,0xACC8,0xACCE,0xACD4,0xACDA,0xACE0):seen.append(r[H]*256+r[L])
   previous=r[PC];total+=step(0xAC74<=previous<0xACE3)
  else:raise AssertionError(('limit',score))
  assert proof.m1==expected_m1(score)+2;full_costs.add(total)
  rank=index(score);end=memory.index(10,texts[rank])+1
  assert seen==[0xAD2D,texts[rank]] and (r[H]*256+r[L],r[D]*256+r[E],r[B],r[C],r[A],r[F],r[SP])==(end,score,6-rank,rank,10,0x4A,0x8000)
  assert r[8:12]==initial[8:12] and r[16:24]==initial[16:24];rendered+=1
 report=dict(passed=True,selection_cases=selection,full_print_cases=rendered,
  each_original_own_instruction_checked=True,selection_initial_R_values=256,selection_M1=sorted(selection_costs),
  selection_no_RAM_or_stack_writes=True,selection_all_preserved_registers_checked=True,
  full_print_each_step_R_checked_without_IRQ=True,full_print_M1=sorted(full_costs),
  full_own_M1_is_selection_plus_two=True,
  method='original_big_endian_threshold_scan_all_words_and_actual_rank_print',thresholds=thresholds,
  equality_chooses_higher_rank=True,calls_stubbed=False,irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/PlayerRankVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
