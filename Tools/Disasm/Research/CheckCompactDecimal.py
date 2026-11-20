"""Исходная запись байта десятичными цифрами с безусловным подавлением нулевых десятков."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,SP,PC
from PackedRefreshTrace import PackedRefreshTrace
from CheckPreviewCoordinateMultiply import Memory
from CheckMatrixKey import add_flags


def digits(number):
 hundreds,remainder=divmod(number,100);tens,units=divmod(remainder,10)
 return ((str(hundreds) if hundreds else '')+(str(tens) if tens else '')+str(units)).encode()


def main():
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'));e=next(e for e in manifest['entries'] if e['slot']==7)
 source=(ROOT/(e['path']+'.sectors.bin')).read_bytes();memory=Memory([0]*65536);memory[0xC000:0xC000+len(source)]=source;sim=Simulator(memory)
 initial=get_registers({'SP':0x7FFE,'HL':0x1357,'BC':0x36C9,'AF':0x5A5C,'IX':0x2468,'IY':0x5C3A,
  '^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 rows=[row for region in flow if region['name']=='Map' for row in region['instructions'] if 0xE6F6<=row['address']<0xE721]
 refresh=PackedRefreshTrace(rows,0);seeds=set();costs=set()
 cases=0;nonstandard=[];memory[0x7FFE:0x8000]=bytes([255,63])
 # Проверка всех AF в обычном буфере и на границе его страницы.
 for address in (0xB000,0xB0FF):
  for number in range(256):
   expected=digits(number);units=number%10;hundreds=number//100;tens=(number%100)//10
   cost=24+3*(hundreds+tens+int(hundreds!=0)+int(tens!=0));costs.add(cost)
   if address==0xB000 and expected!=str(number).encode():nonstandard.append(number)
   for flags in range(256):
    memory.recording=False;memory[address-1:address+5]=bytes([0xA7])*6
    sim.registers[:]=initial;r=sim.registers;r[A]=number;r[F]=flags;r[D],r[E]=address>>8,address&255
    seed=flags;r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=number%3;r[16]=(number*17)&255;r[17]=flags^0xA5;r[PC]=0xE6F6;before=r.copy();seeds.add(seed)
    memory.recording=True;memory.writes=[];refresh.initial_r=seed;refresh.m1=refresh.steps=0;refresh.prefix_counts.clear()
    # Проверка каждой исходной команды, точного числа M1 и записи только цифр без терминатора.
    for _ in range(65):
     if r[PC]==0x3FFF:break
     refresh.before(memory,r[PC],r[15]);sim.run();refresh.after(r[15])
    else:raise AssertionError('Не завершена компактная запись числа')
    refresh.finish(r[15]);assert refresh.m1==refresh.steps==cost
    assert bytes(memory[address:address+len(expected)])==expected and memory[address-1]==memory[address+len(expected)]==0xA7
    assert memory.writes==[(address+i,value) for i,value in enumerate(expected)]
    out_de=address+len(expected);wanted=before.copy();wanted[:8]=[48+units,add_flags(units,48),tens,units,out_de>>8,out_de&255,0x13,0x57]
    wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(seed&128)|((seed+cost)&127)
    assert all(r[i]==wanted[i] for i in range(len(r)) if i!=25)
    assert bytes(memory[0x7FFE:0x8000])==bytes([255,63]);cases+=1
 assert cases==131072 and seeds==set(range(256))
 report=dict(passed=True,cases=cases,method='original_compact_decimal_all_AF_and_buffer_page_crossing',
  omitted_zero_tens_values=nonstandard,terminator_written=False,calls_stubbed=False,
  irq_executed=False,native_execution=False,assembly_executed=False)
 report.update(all_65536_input_AF_per_buffer=True,all_registers_except_T_checked=True,
  every_instruction_R_and_original_bytes_checked=True,all_initial_R_values_per_A=True,
  exact_only_digit_writes_checked=True,cpu_stack_not_written=True,
  M1_formula='24 + 3*(hundreds+tens+(hundreds>0)+(tens>0))',commands_equal_M1=True,
  observed_M1_range=[min(costs),max(costs)],R_bit7_and_varied_I_IM_IFF_preserved=True,
  varied_alternate_AF_preserved=True,interrupt_delivery_executed=False)
 (ROOT/'Tools/Disasm/Reports/CompactDecimalVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
