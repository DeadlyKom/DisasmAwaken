"""Точное состояние E8A1, входной IY, игнорируемые биты и исходные M1."""
from pathlib import Path
from itertools import product
import json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,SP,PC
from CheckEffects import memory_image,signed,seeded_formula
from CheckWorldSignature import logical_flags
from CheckPreviewFrame import FrameRefreshTrace
from CheckGeometryReturnEntries import Memory


def main():
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 entry=next(row for row in manifest['entries'] if row['slot']==20)
 source=(ROOT/(entry['path']+'.sectors.bin')).read_bytes()
 m=Memory(65536);m[:]=bytes(memory_image());s=Simulator(m)
 rows=[row for region in json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
       if region['name']=='Voxel' for row in region['instructions'] if 0xE8A1<=row['address']<0xE965]
 for row in rows:
  raw=bytes.fromhex(row['hex']);assert source[row['offset']:row['offset']+len(raw)]==raw
 proof=FrameRefreshTrace(rows,0)
 # Проверка неизменного opcode LD A,n отдельно от сохраняемого байта младших битов.
 assert proof.instructions[0xE912]==b'\x3e\x00';proof.instructions[0xE912]=b'\x3e'
 initial=get_registers({'SP':0xBFFE,'DE':0x1357,'AF':0x247A,'IX':0x369C,
  '^HL':0x47AD,'^DE':0x58BE,'^BC':0x69CF,'^AF':0x7AE0},None,False)
 cases=0;costs=set();seeds=set();alternate_carries=set()
 def check(left,right,seed):
  nonlocal cases
  s.registers[:]=initial;r=s.registers;r[H],r[L]=left>>8,left&255;r[B],r[C]=right>>8,right&255;r[10],r[11]=seed>>8,seed&255
  refresh=(cases*73+19)&255;r[15]=refresh;r[14]=refresh^0x5A;r[17]=refresh^0xA5;r[26]=refresh&1;r[27]=refresh%3;r[PC]=0xE8A1
  before=r.copy();seeds.add(refresh);alternate_carries.add(r[17]&1)
  x,y=abs(signed(left)),abs(signed(right));negative=bool((left^right)&0x8000)
  high=(2*x*((y>>6)&255))&0xFFFF0000;wide=(high+seed)*64+2*x*(y&63)
  magnitude=(wide>>15)&65535;answer=seeded_formula(left,right,seed);low=wide&65535
  sign=(left>>8)^(right>>8);sign_flags=logical_flags(sign)
  a=(~(magnitude>>8))&255 if negative else sign
  f=((sign_flags&0xC5)|(a&0x28)|0x12) if negative else sign_flags
  # Расчёт флагов последнего ADC HL,HL независимо от исполнения этой команды.
  upper=(wide>>16)&65535;carry=low>>15;full=2*upper+carry
  alt_f=((magnitude>>8)&0xA8)|(0x40 if magnitude==0 else 0)|(0x10 if 2*(upper&4095)+carry>4095 else 0)
  alt_f|=(4 if (~(upper^upper)&(upper^magnitude)&0x8000) else 0)|int(full>65535)
  patch=((y<<2)|((before[17]&1)<<1)|(y>>15))&255
  wanted_m1=115+7*bool(left&0x8000)+7*bool(right&0x8000)+8*negative+2*((y>>6)&255).bit_count()+4*(y&63).bit_count()
  m.writes=[];m.recording=True;proof.initial_r=refresh;proof.m1=proof.steps=0;proof.prefix_counts.clear()
  while r[PC]!=0x3FFF:
   if r[PC]==0xE912:assert m[0xE913]==patch
   proof.before(m,r[PC],r[15]);s.run();proof.after(r[15])
  m.recording=False;proof.finish(r[15])
  expected=before.copy()
  for register,value in ((H,answer),(D,x),(B,0),(10,low)):
   expected[register],expected[register+1]=value>>8,value&255
  expected[A],expected[F]=a,f;expected[16],expected[17]=(2*(low>>8))&255,alt_f
  expected[15]=(refresh&128)|((refresh+wanted_m1)&127);expected[SP],expected[PC]=0xC000,0x3FFF
  assert all(r[i]==expected[i] for i in range(len(r)) if i!=25),(left,right,seed,[(i,r[i],expected[i]) for i in range(len(r)) if i!=25 and r[i]!=expected[i]])
  assert proof.m1==wanted_m1 and m.writes==[(0xE913,patch)]
  assert bytes(m[0xBFFE:0xC000])==b'\xff\x3f'
  costs.add(proof.m1);cases+=1
 words=(0,1,1000,16383,16384,32767,32768,64536,65535)
 for left,right,seed in product(words,words,(0,1,0x5C3A,0x7FFF,0x8000,65535)):check(left,right,seed)
 boundary_cases=cases
 print('Boundary states passed:',boundary_cases,flush=True)
 # Проверка двух перестановок слов, каждая координата отдельно охватывает все 65536 значений.
 for mode in (0,1):
  for value in range(65536):check(value,(313*value+mode*0x5A3D)&65535,(257*value+mode*0x1379)&65535)
  print('Paired sweep passed:',mode,flush=True)
 assert seeds==set(range(256)) and alternate_carries=={0,1}
 report=dict(passed=True,cases=cases,boundary_cases=boundary_cases,paired_sweeps=2,
  every_word_value_per_coordinate_in_each_sweep=True,full_48_bit_Cartesian_input_exhausted=False,
  every_original_instruction_and_each_R_checked=True,mutable_operand_checked_separately=True,
  initial_R_values=len(seeds),input_alternate_Carry_values=2,full_register_context_checked=True,
  exact_only_E913_byte_written=True,no_stack_writes=True,external_return_preserved=True,
  M1_formula='115+7*negative_HL+7*negative_BC+8*negative_result+2*popcount((abs_BC>>6)&255)+4*popcount(abs_BC&63)',
  M1_range=[min(costs),max(costs)],irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/SignedSeededProductVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
