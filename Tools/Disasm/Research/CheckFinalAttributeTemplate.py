"""Исполнение реальных позиций 23-байтового шаблона атрибутов, без IRQ и следующего элемента.

Документация: ../../../Docs/FinalAttributeTemplate.md
"""
from collections import Counter
import json
from Analyze import payload
from CheckFinal import ROOT,Simulator,get_registers,original_memory,run
from CheckActionParameterActivation import RecordedBanks
from PackedRefreshTrace import PackedRefreshTrace


def main():
 raw=payload(29);template=bytes(raw[0x27D:0x294]);assert len(template)==23
 flat=original_memory();proof=Simulator(flat);run(proof,{'PC':0x61DF,'HL':0x8004})
 slots=[];cursor=0x8004
 # Позиции копий берутся из фактического исходного построителя, новые области кода не выбираются.
 for row in range(24):
  cursor+=8*52;code=bytearray(template);code[5:7]=(0x5820+32*row).to_bytes(2,'little')
  assert bytes(flat[cursor:cursor+23])==code
  slots.append(cursor);cursor+=23
  if row+1 in (10,18):cursor+=4
 assert cursor==0x8004+0x2930
 banks=[bytearray((i*73+(i>>8)*19+bank*53)&255 for i in range(0x4000)) for bank in range(8)]
 memory=RecordedBanks(banks=banks,out7ffd=16);cpu=Simulator(memory)
 initial=get_registers({'SP':0x5FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 cases=0;seeds=set();paging_values=set()
 for row,slot in enumerate(slots):
  code=bytearray(template);end=0x5820+32*row;code[5:7]=end.to_bytes(2,'little')
  rows=[dict(address=slot+i,hex=code[i:i+1].hex()) for i in range(23) if i not in (5,6)]
  rows[4]=dict(address=slot+4,hex=code[4:7].hex());refresh=PackedRefreshTrace(rows,0)
  for attribute in range(256):
   memory.recording=False;paging=(attribute+row)&63;memory.out7ffd(paging);paging_values.add(paging)
   memory.banks[2][slot-0x8000:slot-0x8000+23]=code
   expected=[bank.copy() for bank in memory.banks];expected[5][end-32-0x4000:end-0x4000]=bytes([attribute])*32
   writes=[(5,end-32-0x4000+i,attribute) for i in range(32)]
   cpu.registers[:]=initial;r=cpu.registers;r[:2]=[(attribute*37+row)&255,attribute^0x5A];r[16:18]=[attribute,(attribute*73+row)&255]
   seed=attribute;r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;r[24]=slot;before=r.copy();seeds.add(seed)
   refresh.initial_r=seed;refresh.m1=refresh.steps=0;refresh.prefix_counts.clear();memory.writes=[];memory.recording=True
   # Проверка всей копии до следующего байта цепочки, PUSH заполняют фиксированную RAM банка 5.
   for _ in range(24):
    if r[24]==slot+23:break
    refresh.before(memory,r[24],r[15]);cpu.run();refresh.after(r[15])
   else:raise AssertionError(('instruction_limit',row,attribute))
   refresh.finish(r[15]);assert refresh.m1==refresh.steps==21
   wanted=before.copy();wanted[6:8]=[attribute,attribute];wanted[12]=end-32;wanted[24]=slot+23;wanted[15]=(seed&128)|((seed+21)&127)
   assert all(r[i]==wanted[i] for i in range(len(r)) if i!=25),(row,attribute)
   assert memory.banks==expected and Counter(memory.writes)==Counter(writes)
   assert memory.o7ffd==paging
   cases+=1
 assert seeds==set(range(256)) and paging_values==set(range(64))
 report=dict(passed=True,cases=cases,all_24_generated_attribute_slots_verified=True,all_256_attribute_bytes_per_row=True,
  original_builder_executed_only_in_model=True,original_template_bytes_and_expected_SP_patch_checked=True,
  exact_all_registers_except_T=True,all_physical_banks_and_write_multiplicity_checked=True,
  all_six_bit_paging_values_preserved=True,all_initial_R_values=True,every_instruction_R_checked=True,
  M1=21,commands=21,writes_per_case=32,final_SP='attribute_row_end_minus_32',
  main_and_alternate_AF_preserved=True,old_CPU_SP_not_restored=True,next_chain_element_not_executed=True,
  hardware_bus_write_order_proved=False,assembly_executed=False,native_execution=False,irq_executed=False)
 (ROOT/'Tools/Disasm/Reports/FinalAttributeTemplateVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
