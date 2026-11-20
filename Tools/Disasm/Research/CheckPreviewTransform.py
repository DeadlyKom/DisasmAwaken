"""Три скалярных произведения EB7E, перенос отрицательного помощника и раннее переполнение."""
from pathlib import Path
import json,sys,random,collections
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,H,L,D,E,SP
from Analyze import payload
from CheckPreviewCoordinateMultiply import Memory,signed,refresh_cost as multiply_M1
from PackedRefreshTrace import PackedRefreshTrace
INPUTS=(0xEB7F,0xEB8D,0xEBA0)
COEFFICIENTS=((0xD567,0xD574,0xD586),(0xD599,0xD5A6,0xD5B8),(0xD5CB,0xD5D8,0xD5EA))
OUTPUTS=(0xDAF6,0xDA38,0xDA16)
CONTINUATIONS=((0xEB8B,0xEB99,0xEBAC),(0xEBC2,0xEBD1,0xEBE5),(0xEBFB,0xEC0A,0xEC1E))
OWN_M1={None:80,(0,1):16,(0,2):25,(1,1):42,(1,2):52,(2,1):69,(2,2):79}


def adc16(x,y,carry):
 total=x+y+carry;value=total&65535
 flags=((value>>8)&0xA8)|(0x40 if value==0 else 0)|(0x10 if (x&4095)+(y&4095)+carry>4095 else 0)|(4 if (~(x^y)&(x^value)&32768) else 0)|int(total>65535)
 return value,flags


def main():
 m=Memory([0]*65536);raw=payload(6);m[0xC000:0xC000+len(raw)]=raw;s=Simulator(m);initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x3FFF,'^HL':0x47AD,'^DE':0x369C,'^BC':0x58BE,'^AF':0x69CF},None,False);outcomes=collections.Counter();cases=0
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 code=[row for region in flow if region['name']=='D3D' for row in region['instructions'] if 0xEB10<=row['address']<0xEC28]
 for item in code:
  instruction=bytes.fromhex(item['hex']);offset=item['address']-0xC000
  assert raw[offset:offset+len(instruction)]==instruction
 trace=PackedRefreshTrace(code,0);seeds=set();costs=[];traced=collections.Counter()
 def check(coords,matrix):
  nonlocal cases
  m.recording=False
  for ptr,value in zip(INPUTS,coords):m[ptr]=value&255;m[ptr+1]=value>>8
  for ptrs,values in zip(COEFFICIENTS,matrix):
   for ptr,value in zip(ptrs,values):m[ptr]=value
  expected_outputs=[0xA15B,0xB26C,0xC37D]
  for ptr,value in zip(OUTPUTS,expected_outputs):m[ptr]=value&255;m[ptr+1]=value>>8
  expected_writes=[];stop=None;child_m1=0
  # Расчёт трёх строк с тем самым Carry знакового помощника, а не обычное матричное сложение.
  for row in range(3):
   for term in range(3):
    coefficient=matrix[row][term];word=coords[term];cv=signed(coefficient,8);vv=signed(word,16);product=0 if coefficient==128 else abs(cv)*abs(vv);magnitude=product//128;negative=bool((coefficient^(word>>8))&128);part=(-magnitude if negative else magnitude)&65535;carry=int(negative and magnitude!=0);de=magnitude if negative else abs(vv);a=coefficient^(word>>8);upper=product>>15;alt_flags=(upper&0x28)|(0x40 if upper==0 else 0)|(0x10 if ((product>>16)&15)*2+((product>>15)&1)>15 else 0);continuation=CONTINUATIONS[row][term];expected_writes.extend(((0xEB7C,continuation&255),(0xEB7D,continuation>>8)))
    child_m1+=multiply_M1(coefficient,word)
    if term==0:stack=part
    else:
     result,flags=adc16(part,stack,carry)
     if flags&4:stop=(row,term);break
     if term==1:stack=result
   if stop is not None:break
   expected_outputs[row]=result;expected_writes.extend(((OUTPUTS[row],result&255),(OUTPUTS[row]+1,result>>8)))
  s.registers[:]=initial;m.writes=[];m.recording=True;r=s.registers;seed=cases&255;target=0x3F00|seed
  r[15]=seed;r[14]=seed^0xA5;r[27]=seed%3;r[2]=seed;r[10:12]=[target>>8,target&255];before=r.copy();seeds.add(seed)
  cost=child_m1+OWN_M1[stop]
  # Проверка полного R по числовой композиции, пошаговая трасса дополнительно охватывает каждый вид раннего выхода.
  outcome='complete' if stop is None else f'overflow_row_{stop[0]+1}_term_{stop[1]+1}'
  if cases%256==0 or traced[outcome]<32:
   trace.initial_r=seed;trace.m1=trace.steps=0;trace.prefix_counts.clear();r[24]=0xEB7E
   for _ in range(1024):
    pc=r[24]
    if pc==target:break
    if pc==0xEB10:
     return_word=r[D]*256+r[E];trace.instructions[0xEB7B]=bytes((0xC3,return_word&255,return_word>>8))
    if pc==0xEB7E:
     for ptr,value in zip(INPUTS,coords):trace.instructions[ptr-1]=bytes((0x11,value&255,value>>8))
    trace.before(m,pc,r[15]);s.run();trace.after(r[15])
   else:raise AssertionError(('instruction_limit',coords,matrix))
   trace.finish(r[15]);assert trace.m1==cost;traced[outcome]+=1
  else:s.run(start=0xEB7E,stop=target)
  assert r[15]==(seed&128)|((seed+cost)&127);costs.append(cost)
  assert (r[H]*256+r[L],r[D]*256+r[E],r[2]*256+r[3],r[A],r[F],r[16],r[17],r[SP])==(result,de,seed*256,a,flags,upper,alt_flags,stack),(coords,matrix,stop,tuple(r[:8]),result,flags,r[SP],stack)
  assert r[18:24]==[0x58,0xBE,continuation>>8,continuation&255,0x47,0xAD] and r[8:12]==before[8:12] and m.writes==expected_writes
  assert [m[p]+256*m[p+1] for p in OUTPUTS]==expected_outputs
  wanted=before.copy();wanted[:8]=[a,flags,seed,0,de>>8,de&255,result>>8,result&255];wanted[SP]=stack
  wanted[15]=(seed&128)|((seed+cost)&127);wanted[16:24]=[upper,alt_flags,0x58,0xBE,continuation>>8,continuation&255,0x47,0xAD];wanted[24]=target
  assert all(r[index]==wanted[index] for index in range(len(r)) if index!=25)
  outcomes[outcome]+=1;cases+=1
 identity=((127,0,0),(0,127,0),(0,0,127));all_positive=((127,127,127),)*3
 # Проверка всех слов в координатах для разреженной и максимально плотной положительной матрицы.
 for value in range(65536):
  check((value,value,value),identity);check((value,value,value),all_positive)
 # Проверка смешанных знаков, порядка ранних выходов и нештатного коэффициента 80 на воспроизводимой выборке.
 rng=random.Random(0xEB7E)
 for _ in range(16384):check(tuple(rng.randrange(65536) for _ in range(3)),tuple(tuple(rng.randrange(256) for _ in range(3)) for _ in range(3)))
 report=dict(passed=True,cases=cases,outcomes=dict(outcomes),all_coordinate_words_in_two_matrix_families=True,independent_integer_product_and_adc16_flags=True,negative_helper_carry_included=True,untouched_outputs_after_overflow_checked=True,exact_self_modification_and_output_writes=True,sp_is_partial_sum_not_cpu_stack=True,alternate_and_index_registers_checked=True,irq_executed=False,native_execution=False,assembly_executed=False)
 assert seeds==set(range(256)) and set(traced)==set(outcomes)
 report.update(all_registers_except_T_checked=True,all_initial_R_values=True,independent_composed_M1_in_all_cases=True,
  instruction_R_and_original_bytes_sampled_by_outcome=dict(traced),changed_immediates_checked_from_input_coordinates=True,
  return_operand_checked_from_captured_multiplier_DE=True,all_256_IY_continuation_low_bytes=True,
  own_M1={'complete':80,**{f'overflow_row_{row+1}_term_{term+1}':OWN_M1[row,term] for row in range(3) for term in (1,2)}},
  full_M1=dict(min=min(costs),max=max(costs)),R_bit7_and_I_IM_preserved=True,IFF_stays_disabled=True)
 (ROOT/'Tools/Disasm/Reports/PreviewTransformVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
