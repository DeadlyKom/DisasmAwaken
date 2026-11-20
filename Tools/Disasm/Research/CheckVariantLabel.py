"""Исходная подпись варианта ключа, рабочий ключ, глифы и десятичный хвост."""
from pathlib import Path
import json,sys
from itertools import product
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,PC,SP
from CheckRowHighlight import make_context
from CheckWorldSignature import step_key
from CheckPreviewFrame import FrameRefreshTrace


def main():
 _,source,banks=make_context();memory=bytearray(65536);memory[0x4000:0x8000]=bytes(banks[5]);memory[0x8000:0xC000]=bytes(banks[2]);memory[0xC000:0xC000+len(source)]=source
 sim=Simulator(memory);initial=get_registers({'SP':0x7FFE,'BC':0x36C9,'AF':0x5A5C,'IX':0x2468,'IY':0x5C3A,
  '^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes());rows=[]
 for region in flow:
  for row in region['instructions']:
   if not (region['name']=='Station' and row['address']<0xC000 or region['name']=='Map' and 0xC8C2<=row['address']<0xC908):continue
   code=bytes.fromhex(row['hex']);size=4 if code[:2] in (b'\xdd\xcb',b'\xfd\xcb') else 2 if code[0] in (0xCB,0xDD,0xED,0xFD) else 1
   rows.append(dict(address=row['address'],hex=code[:size].hex()))
 refresh=FrameRefreshTrace(rows,0);seeds=set();costs={0xC8C9:set(),0xC8C2:set()};own_costs=set();entry_seeds={0xC8C9:set(),0xC8C2:set()}
 cases=0;single=0
 # Проверка всех порядковых байтов при каждой из восьми XOR-свёрток исходного ключа.
 for fold in range(8):
  first=0x4B38;second=0x4A00|((first>>8)^(first&255)^0x4A^fold)
  for variant,entry in product(range(256),(0xC8C9,0xC8C2)):
   sim.registers[:]=initial;r=sim.registers;r[A]=variant;r[H],r[L]=first>>8,first&255;r[D],r[E]=second>>8,second&255
   for address,value in ((0x6320,0),(0x6321,0),(0xAEAB,192),(0xAEB3,255),(0xAEBB,0),(0xAEBF,0),(0xAEC7,0),(0xAECB,0),(0xBD26,0)):memory[address]=value
   memory[0x7FFE:0x8000]=bytes([255,63]);memory[0x9844:0x9848]=first.to_bytes(2,'little')+second.to_bytes(2,'little');r[PC]=entry;glyphs=[];steps=0
   if entry==0xC8C2:r[H],r[L],r[D],r[E]=0x13,0x57,0x24,0x7A
   seed=(cases//2)&255;r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;before=r.copy();seeds.add(seed);entry_seeds[entry].add(seed)
   refresh.initial_r=seed;refresh.m1=refresh.steps=0;refresh.prefix_counts.clear();own=wrapper=0
   current_first,current_second=first,second;previous_second=None
   if fold<2:expected=b'-';expected_calls=0
   else:
    for _ in range(variant+1):previous_second=current_second;current_first,current_second,checksum=step_key(current_first,current_second)
    number=((checksum>>4)+1+variant)&255
    expected=bytes([0x80+(checksum&15),45])+str(number).encode();expected_calls=variant+1
   for _ in range(50000):
    if r[PC]==0x3FFF:break
    if r[PC]==0xAE8D:glyphs.append(r[A])
    if r[PC]==0xA9F3:steps+=1
    pc=r[PC];refresh.before(memory,pc,r[15])
    if 0xC8C2<=pc<0xC8C9:wrapper+=refresh.increment
    elif 0xC8C9<=pc<0xC908:own+=refresh.increment
    sim.opcodes[memory[r[PC]]]();refresh.after(r[15])
   else:raise AssertionError(('instruction_limit',fold,variant,hex(r[PC])))
   refresh.finish(r[15]);expected_own=17+int(fold==0) if fold<2 else 32+2*(variant+1)
   assert own==expected_own and wrapper==(3 if entry==0xC8C2 else 0),(fold,variant,own,expected_own,wrapper)
   costs[entry].add(refresh.m1);own_costs.add(own)
   assert bytes(glyphs)==expected and steps==expected_calls,(fold,variant,glyphs,expected)
   assert bytes(memory[0x631C:0x6320])==current_first.to_bytes(2,'little')+current_second.to_bytes(2,'little')
   assert r[8:12]==initial[8:12] and r[16:24]==initial[16:24] and r[SP]==0x8000
   assert (r[A],r[F])==(0,0x45)
   if fold<2:
    assert (r[H]*256+r[L],r[D]*256+r[E],r[B],r[C])==(first,second,(variant+1)&255,variant);single+=1
   else:assert (r[H]*256+r[L],r[D]*256+r[E],r[B]*256+r[C])==(previous_second,current_second,10)
   wanted=before.copy();out_hl=first if fold<2 else previous_second;out_de=second if fold<2 else current_second
   out_bc=(((variant+1)&255)<<8)|variant if fold<2 else 10
   wanted[:8]=[0,0x45,out_bc>>8,out_bc&255,out_de>>8,out_de&255,out_hl>>8,out_hl&255]
   wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(seed&128)|((seed+refresh.m1)&127)
   assert all(r[i]==wanted[i] for i in range(len(r)) if i!=25)
   cases+=1
 report=dict(passed=True,cases=cases,hyphen_only_cases=single,
  method='original_variant_label_all_variant_bytes_all_fold_classes_actual_key_steps_glyphs_and_decimal',
  all_variant_bytes=True,all_fold_classes=True,number_wrap_preserved=True,
  calls_stubbed=False,irq_executed=False,native_execution=False,assembly_executed=False)
 assert seeds==set(range(256)) and all(values==set(range(256)) for values in entry_seeds.values())
 report.update(all_registers_except_T_checked=True,all_initial_R_values=True,all_initial_R_values_per_entry=True,every_instruction_R_and_original_opcode_checked=True,
  mutable_immediate_operands_checked_each_step=False,wrapper_own_M1=3,
  label_own_M1_hyphen='17 + (fold == 0)',label_own_M1_numeric='32 + 2*(variant+1)',
  observed_full_M1_ranges={hex(entry):[min(values),max(values)] for entry,values in costs.items()},
  independent_whole_print_and_step_M1_formula=False,R_bit7_and_varied_I_IM_IFF_preserved=True,interrupt_delivery_executed=False)
 (ROOT/'Tools/Disasm/Reports/VariantLabelVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
