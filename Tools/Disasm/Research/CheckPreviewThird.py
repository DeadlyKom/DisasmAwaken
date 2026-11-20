"""Окно третьей координаты D3D с проверкой исходных шагов и всех оборачивающихся сумм."""
from pathlib import Path
from itertools import chain
import json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,H,L,D,E,SP
from Analyze import payload
from CheckGlyphRenderer import compare_flags
from PackedRefreshTrace import PackedRefreshTrace


def main():
 raw=payload(6);m=bytearray(65536);m[0xC000:0xC000+len(raw)]=raw;m[0x7FFE:0x8000]=bytes([255,63]);s=Simulator(m);initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False);cases=accepted=wrapped=0;expected=bytearray(m[0xC000:])
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 code=[row for region in flow if region['name']=='D3D' for row in region['instructions'] if 0xE0B5<=row['address']<0xE0C5]
 assert len(code)==9 and sum(len(bytes.fromhex(row['hex'])) for row in code)==16
 for row in code:
  instruction=bytes.fromhex(row['hex']);offset=row['address']-0xC000
  assert raw[offset:offset+len(instruction)]==instruction
 refresh=PackedRefreshTrace(code,0);seeds=set();costs=set();expected_ram=bytearray(m)
 inputs=chain(((word,step) for word in range(65536) for step in (32,65504)),((word,step) for word in (0,512,4095) for step in range(65536)))
 for word,step in inputs:
  m[0xCDC4:0xCDC6]=word.to_bytes(2,'little');s.registers[:]=initial;r=s.registers;r[H],r[L]=step>>8,step&255
  # Независимая модель принимает обёрнутую сумму по всему допустимому числовому интервалу.
  result=(word+step)&65535;valid=512<=result<=4095;stored=result if valid else word;expected[0xDC4:0xDC6]=stored.to_bytes(2,'little')
  high=result>>8;cost=6 if high<2 else 10 if valid else 8;seed=cases&255
  r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;before=r.copy();seeds.add(seed)
  refresh.initial_r=seed;refresh.m1=refresh.steps=0;refresh.prefix_counts.clear();r[24]=0xE0B5
  # Проверка полного счёта M1 по числовой ветви и R после каждой исходной инструкции.
  for _ in range(10):
   if r[24]==0x3FFF:break
   refresh.before(m,r[24],r[15]);s.run();refresh.after(r[15])
  else:raise AssertionError(('instruction_limit',word,step))
  refresh.finish(r[15]);assert refresh.m1==cost and refresh.steps==cost-1
  assert r[15]==(seed&128)|((seed+cost)&127);costs.add(cost)
  high=result>>8;flags=compare_flags(high,2 if high<2 else 16)
  assert (r[H]*256+r[L],r[D]*256+r[E],r[A],r[F],r[SP])==(result,word,high,flags,0x8000)
  assert r[2:4]==initial[2:4] and r[8:12]==initial[8:12] and r[16:24]==initial[16:24] and m[0xC000:]==expected
  expected_ram[0xCDC4:0xCDC6]=stored.to_bytes(2,'little');assert m==expected_ram
  wanted=before.copy();wanted[:2]=[high,flags];wanted[4:8]=[word>>8,word&255,result>>8,result&255]
  wanted[SP]=0x8000;wanted[24]=0x3FFF;wanted[15]=(seed&128)|((seed+cost)&127)
  assert all(r[index]==wanted[index] for index in range(len(r)) if index!=25)
  cases+=1;accepted+=valid;wrapped+=word+step>65535
 report=dict(passed=True,cases=cases,accepted=accepted,wrapped_additions=wrapped,all_words_for_both_original_steps=True,all_step_words_for_three_initial_values=True,full_bank_compared=True,full_flags_checked=True,irq_executed=False,native_execution=False,assembly_executed=False)
 assert seeds==set(range(256)) and costs=={6,8,10}
 report.update(full_RAM_compared=True,all_registers_except_T_checked=True,all_initial_R_values=True,
  every_instruction_R_and_original_bytes_checked=True,R_bit7_and_I_IM_IFF_preserved=True,
  M1_lower_rejection=6,M1_upper_rejection=8,M1_accepted=10,command_count_is_M1_minus_one=True)
 (ROOT/'Tools/Disasm/Reports/PreviewThirdVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
