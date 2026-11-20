"""Полное исходное формирование имени системы, включая обмен наборов регистров."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,SP,PC
from PackedRefreshTrace import PackedRefreshTrace
from CheckRowHighlight import make_context
from CheckScreenUpdate import put
from CheckCompactDecimal import digits


def main():
 _,source,banks=make_context();banks=[bytearray(b) for b in banks]
 memory=SliceableMemory(banks=[b.copy() for b in banks],out7ffd=0x11);sim=Simulator(memory)
 initial=get_registers({'SP':0x7FFE,'AF':0x5A5C,'IX':0x2468,'IY':0x5C3A,
  '^HL':0x369C,'^DE':0x47AD,'^BC':0,'^AF':0x69CF},None,False)
 starts=[];prefixes=[];cursor=0x2722
 for _ in range(16):
  end=source.index(10,cursor);starts.append(cursor+0xC000);prefixes.append(source[cursor:end]);cursor=end+1
 assert cursor==0x2779
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 rows=[row for region in flow for row in region['instructions'] if region['name']=='Map' and 0xE6AB<=row['address']<0xE722 or region['name']=='Station' and 0xA390<=row['address']<0xA3A1]
 refresh=PackedRefreshTrace(rows,0);seeds={prefix:set() for prefix in range(16)};own_costs=set();full_costs=set()
 cases=maximum=zero_alt_bc_cases=0
 for prefix in range(16):
  for value in range(256):
   first=(value<<8)|((value*193)&255);second=((value^0xA5)<<8)|((value&0xF0)|prefix);bc=((value*257)^0xA65C)&65535
   memory.banks=[b.copy() for b in banks];memory.memory=[None,memory.banks[5],memory.banks[2],None];memory.out7ffd(0x11)
   put(memory,0x7FFE,[255,63]);put(memory,0x630A,bytes([0xA7])*23)
   sim.registers[:]=initial;r=sim.registers;r[H],r[L]=first>>8,first&255;r[D],r[E]=second>>8,second&255;r[B],r[C]=bc>>8,bc&255
   n1=(second&0xF0)|((first>>8)&15);n2=((first>>8)&0xF0)|((second>>8)&15);letter=0x80+(second>>12)
   expected=prefixes[prefix]+b'-'+digits(n1)+b'/'+digits(n2)+b'-'+bytes([letter,10])
   seed=value;r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;r[1]=seed^0x53;r[16]=seed^0x96;r[17]=seed^0x69;r[18]=0 if value==0 else seed^0xAA;r[19]=value;r[PC]=0xE6AB;before=r.copy();seeds[prefix].add(seed)
   zero_alt_bc_cases+=before[18:20]==[0,0]
   refresh.initial_r=seed;refresh.m1=refresh.steps=0;refresh.prefix_counts.clear();own=skip=decimal=0
   # Проверка исходного поиска LF, всех копируемых байтов и двух настоящих числовых помощников.
   for _ in range(3000):
    pc=r[PC]
    if pc==0x3FFF:break
    refresh.before(memory,pc,r[15])
    if 0xE6AB<=pc<0xE6F6:own+=refresh.increment
    elif 0xE6F6<=pc<0xE722:decimal+=refresh.increment
    else:skip+=refresh.increment
    sim.run();refresh.after(r[15])
   else:raise AssertionError('Не завершено построение имени')
   refresh.finish(r[15]);own_expected=47+5*len(prefixes[prefix])
   skip_expected=9+2*(prefix+1)+2*(starts[prefix]-0xE721)
   decimal_expected=sum(24+3*(number//100+(number%100)//10+int(number>=100)+int((number%100)//10!=0)) for number in (n1,n2))
   assert (own,skip,decimal)==(own_expected,skip_expected,decimal_expected)
   assert refresh.m1==own_expected+skip_expected+decimal_expected
   own_costs.add(own);full_costs.add(refresh.m1)
   assert bytes(memory[0x630B:0x630B+len(expected)])==expected and memory[0x630A]==memory[0x630B+len(expected)]==0xA7
   assert (r[H]*256+r[L],r[D]*256+r[E],r[B],r[C],r[A],r[F],r[SP])==(starts[prefix]+len(prefixes[prefix]),0x630B+len(expected)-1,(n2%100)//10,n2%10,10,0x80|((second>>12)&8),0x8000),(first,second,list(r),expected)
   assert (r[22]*256+r[23],r[20]*256+r[21],r[18]*256+r[19])==(first&0xF0FF,second&0xFFF0,bc)
   assert r[8:12]==initial[8:12] and r[16:18]==before[16:18]
   out_hl=starts[prefix]+len(prefixes[prefix]);out_de=0x630B+len(expected)-1
   wanted=before.copy();wanted[:8]=[10,0x80|((second>>12)&8),(n2%100)//10,n2%10,out_de>>8,out_de&255,out_hl>>8,out_hl&255]
   wanted[18:24]=[bc>>8,bc&255,(second&0xFFF0)>>8,second&0xF0,(first&0xF0FF)>>8,first&255]
   wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(seed&128)|((seed+refresh.m1)&127)
   assert all(r[i]==wanted[i] for i in range(len(r)) if i!=25)
   cases+=1;maximum=max(maximum,len(expected))
 report=dict(passed=True,cases=cases,method='original_system_name_prefix_copy_two_compact_numbers_letter_and_LF',
  all_sixteen_prefixes=True,all_byte_values_for_both_numbers=True,zero_alternative_BC_tested=True,
  output_register_set_swapped=True,maximum_output_bytes=maximum,calls_stubbed=False,
  irq_executed=False,native_execution=False,assembly_executed=False)
 assert all(values==set(range(256)) for values in seeds.values()) and zero_alt_bc_cases==16
 report.update(all_registers_except_T_checked=True,zero_alternate_BC_cases=zero_alt_bc_cases,all_initial_R_values_per_prefix=True,all_input_alternate_C_values_per_prefix=True,
  every_instruction_R_and_original_bytes_checked=True,own_M1_formula='47 + 5*prefix_length',
  skip_M1_formula='9 + 2*(prefix_index+1) + 2*(prefix_start-E721)',
  decimal_M1_formula='24 + 3*(hundreds+tens+(hundreds>0)+(tens>0)) for each number',
  independent_full_M1_formula_checked=True,observed_own_M1_range=[min(own_costs),max(own_costs)],
  observed_full_M1_range=[min(full_costs),max(full_costs)],R_bit7_and_varied_I_IM_IFF_preserved=True,
  varied_AF_and_alternate_AF_checked=True,interrupt_delivery_executed=False)
 (ROOT/'Tools/Disasm/Reports/SystemNameVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
