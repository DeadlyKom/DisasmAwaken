"""Исходный выбор четырёх ресурсов варианта и подготовка шести изменяемых указателей."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,SP,PC
from PackedRefreshTrace import PackedRefreshTrace
from CheckWorldSignature import logical_flags
from CheckRowHighlight import make_context


def check_route_layers(original):
 """Сравнение обоих списков при всех позициях и совпадении отдельных полей ключа."""
 class Seen(bytearray):
  def __getitem__(self,addr):
   if isinstance(addr,int) and 0x990A <= addr <= 0x996F:
    self.seen.append(addr)
   return super().__getitem__(addr)
 mem=Seen(original)
 sim=Simulator(mem)
 key=bytes.fromhex('39 4B 06 00')
 # Приоритет текущего и выбранного варианта проверяется до входа в цикл по #993D.
 categories=dict(current=0,selected=0,route=0,default=0)
 for slot in range(10):
  for variant in range(6):
   for mode in ('route','memory','planet','early_ff','current','selected'):
    if mode=='early_ff' and not slot:continue
    mem[:]=original
    mem[0x7FFE:0x8000]=bytes.fromhex('FF 3F')
    record=key+bytes([variant])
    mem[0x9844:0x9849]=key+bytes([variant if mode=='selected' else (variant+1)%6])
    mem[0x983F:0x9844]=record if mode=='current' else bytes.fromhex('38 4B 06 00 00')
    mem[0xC7B6]=6
    # Пятибайтовая запись в памяти систем совпадает с запрошенной при любом режиме.
    mem[0x990A:0x993D]=bytes([0xFF])*50+b'\x80'
    mem[0x990A+slot*5:0x990F+slot*5]=record
    # Позиции до исследуемой отличаются первым словом, после неё сразу идёт конец маршрута.
    start=0x993D+slot*5
    mem[0x993D:0x9970]=bytes.fromhex('38 4B 06 00 00')*10+b'\x80'
    if mode!='memory':mem[start:start+5]=record
    if mode=='planet':mem[start+4]=(variant+1)%6
    if mode=='early_ff':mem[start-5]=255
    mem[start+5]=128
    mem.seen=[]
    sim.registers[:]=get_registers(dict(SP=0x7FFE,BC=(6-variant)*256+0x5B,IX=0x1357),None,False)
    for count in range(400):
     if count==0:sim.registers[PC]=0xC7B4
     if sim.registers[PC]==0x3FFF:break
     sim.run()
    else:raise AssertionError((slot,variant,mode))
    category=mode if mode in ('route','current','selected') else 'default'
    expected={'current':0xCD33,'selected':0xCD93,'route':0xCD63,'default':0xCD03}[category]
    regs=sim.registers
    assert regs[H]*256+regs[L]==expected and regs[SP]==0x8000
    assert (regs[B],regs[C])==(6-variant,0x5B)
    reads=[]
    if category in ('current','selected'):ix=0x1357
    else:
     ix=start+{'planet':5,'memory':5,'early_ff':-5}.get(mode,0)
     for pos in range(0x993D,ix+1,5):
      reads.append(pos)
      if pos==ix and category=='default':break
      reads.extend([pos+2,pos+3,pos+1])
      if pos==start and mode!='memory':reads.append(pos+4)
    assert regs[8]*256+regs[9]==ix and mem.seen==reads,(slot,variant,mode,mem.seen,reads)
    categories[category]+=1
 assert categories==dict(current=60,selected=60,route=60,default=174)
 return dict(cases=sum(categories.values()),categories=categories,positions=10,planet_numbers=6,
             exact_list_reads=True,first_list_reads=0,prepared_inputs=True)


def main():
 _,source,banks=make_context();original=bytearray(65536);original[0x4000:0x8000]=bytes(banks[5]);original[0x8000:0xC000]=bytes(banks[2]);original[0xC000:0xC000+len(source)]=source
 memory=original.copy();sim=Simulator(memory);initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5C,
  'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 targets=(0xC6C1,0xC6DE,0xC6FB,0xC718,0xC735,0xC752);direct=prepared=0
 modes=('current','selected','stored','empty_before_match','end','wrong_value','wrong_second','wrong_first','second_key_diff')
 def prepare(mode,wanted):
  memory[:]=original;memory[0x7FFE:0x8000]=bytes([255,63])
  memory[0x9844:0x9848]=bytes([0x38,0x4B,0xF3,0x4A]);memory[0x983F:0x9843]=bytes([0x38 if mode=='current' else 0x39,0x4B,0xF3,0x4A]);memory[0x9843]=wanted
  memory[0x9848]=wanted if mode=='selected' else (wanted+1)&255
  table=bytearray([128]+[255]*50)
  if mode in ('stored','wrong_value'):
   table[:5]=bytes([0x38,0x4B,0xF3,0x4A,wanted if mode=='stored' else (wanted+1)&255]);table[5]=128
  if mode in ('wrong_second','wrong_first'):
   table[:6]=bytes([0x39 if mode=='wrong_first' else 0x38,0x4B,0xF2 if mode=='wrong_second' else 0xF3,0x4A,wanted,128])
  if mode=='second_key_diff':memory[0x9841]=0xF2
  if mode=='empty_before_match':table[:11]=bytes([255]*5+[0x38,0x4B,0xF3,0x4A,wanted,128])
  memory[0x993D:0x9970]=table
  return table
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 direct_rows=[dict(row) for region in flow if region['name']=='Map' for row in region['instructions'] if 0xC7B4<=row['address']<0xC827]
 for row in direct_rows:
  code=bytes.fromhex(row['hex']);offset=row['address']-0xC000;assert bytes(source[offset:offset+len(code)])==code
 direct_refresh=PackedRefreshTrace(direct_rows,0);direct_seeds=set();direct_costs={mode:set() for mode in modes}
 # Проверка всех порядковых байтов, четырёх счётчиков и приоритета трёх совпадающих категорий.
 for count in (0,1,6,255):
  for wanted in range(256):
   for mode in modes:
    prepare(mode,wanted);sim.registers[:]=initial;r=sim.registers;r[B]=(count-wanted)&255;memory[0xC7B6]=count
    seed=direct&255;r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;r[PC]=0xC7B4;before=r.copy();direct_seeds.add(seed)
    direct_refresh.initial_r=seed;direct_refresh.m1=direct_refresh.steps=0;direct_refresh.prefix_counts.clear()
    direct_refresh.instructions[0xC7B5]=bytes((0x3E,count));direct_refresh.instructions[0xC816]=bytes((0x3E,wanted))
    # Проверка полного исходного селектора, включая обе изменяемые непосредственные величины.
    for _ in range(200):
     if r[PC]==0x3FFF:break
     direct_refresh.before(memory,r[PC],r[15]);sim.run();direct_refresh.after(r[15])
    else:raise AssertionError('Не завершён прямой выбор ресурса')
    direct_refresh.finish(r[15]);cost={'current':24,'selected':23,'stored':60,'empty_before_match':39,'end':39,'wrong_value':68,'wrong_second':53,'wrong_first':64,'second_key_diff':32}[mode]
    assert direct_refresh.m1==cost,(mode,direct_refresh.m1,cost);direct_costs[mode].add(cost)
    expected={'current':0xCD33,'selected':0xCD93,'stored':0xCD63}.get(mode,0xCD03)
    assert r[H]*256+r[L]==expected and (r[B],r[C])==((count-wanted)&255,0xC9)
    assert r[10:12]==initial[10:12] and r[16:24]==initial[16:24] and r[SP]==0x8000
    if mode in ('current','selected'):assert r[8:10]==initial[8:10] and r[A]==wanted
    else:assert memory[0xC817]==wanted
    # Расчёт точных основных регистров и IX для независимых физических профилей.
    if mode in ('current','selected','stored'):
     out_a=wanted;out_f=0x42|(wanted&0x28);out_de=0x4B39 if mode=='selected' else 0x4B38
     out_ix=0x993D if mode=='stored' else 0x2468
    else:
     out_a=255 if mode=='empty_before_match' else 128;out_f=logical_flags(out_a);out_de=0x4AF3
     out_ix=0x9942 if mode in ('wrong_value','wrong_second','wrong_first') else 0x993D
    wanted_context=before.copy();wanted_context[:8]=[out_a,out_f,(count-wanted)&255,0xC9,out_de>>8,out_de&255,expected>>8,expected&255]
    wanted_context[8:10]=[out_ix>>8,out_ix&255];wanted_context[12]=0x8000;wanted_context[PC]=0x3FFF;wanted_context[15]=(seed&128)|((seed+cost)&127)
    assert all(r[i]==wanted_context[i] for i in range(len(r)) if i!=25),(mode,count,wanted,r,wanted_context)
    if mode in ('current','selected'):assert memory[0xC817]==original[0xC817]
    direct+=1
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 rows=[dict(row) for region in flow if region['name']=='Map' for row in region['instructions'] if 0xC781<=row['address']<0xC827]
 for row in rows:
  code=bytes.fromhex(row['hex']);offset=row['address']-0xC000
  assert bytes(source[offset:offset+len(code)])==code
  # Проверка opcode и префиксов, изменяемые Count и Wanted не сравниваются пошагово как неизменные операнды.
  row['hex']=code[:2 if code[0] in (0xCB,0xDD,0xED,0xFD) else 1].hex()
 refresh=PackedRefreshTrace(rows,0);seeds=set();own_costs=set();full_costs=set()
 # Проверка всех входных количеств и ограничения подготовки шестью физическими операндами.
 for count in range(256):
  for mode in ('current','selected','stored','empty_before_match'):
   prepare(mode,0);sim.registers[:]=initial;r=sim.registers;r[A]=count
   for address in targets:memory[address:address+2]=bytes([0xA5,0x5A])
   number=count if 1<=count<=5 else 6
   seed=prepared&255;r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;r[PC]=0xC781;before=r.copy();seeds.add(seed)
   refresh.initial_r=seed;refresh.m1=refresh.steps=0;refresh.prefix_counts.clear();own=0
   # Проверка всей подготовки с настоящими селекторами и возвратами после DEC B.
   for _ in range(2000):
    if r[PC]==0x3FFF:break
    pc=r[PC];refresh.before(memory,pc,r[15])
    if pc<0xC7B4:own+=refresh.increment
    sim.run();refresh.after(r[15])
   else:raise AssertionError('Не завершена подготовка ресурсов')
   refresh.finish(r[15]);assert own==(2+4*number if number<=5 else 25)
   own_costs.add(own);full_costs.add(refresh.m1)
   for index,address in enumerate(targets):
    pointer=int.from_bytes(memory[address:address+2],'little')
    expected=0x5AA5 if index>=number else {'current':0xCD33,'selected':0xCD93,'stored':0xCD63}.get(mode,0xCD03) if index==0 else 0xCD93 if index==1 and mode!='selected' else 0xCD03
    assert pointer==expected,(count,mode,index,hex(pointer),hex(expected))
   assert memory[0xC7B6]==count and r[C]==0xC9 and r[B]==(0 if 1<=count<=5 else (count-5)&255)
   assert r[10:12]==initial[10:12] and r[16:24]==initial[16:24] and r[SP]==0x8000
   # Расчёт конечных регистров по категории последнего варианта в заданных физических таблицах.
   index=number-1;out_ix=0x2468
   if index==0 and mode=='current':out_hl,out_de,out_a,out_f=0xCD33,0x4B38,0,0x42
   elif index==0 and mode=='selected':out_hl,out_de,out_a,out_f=0xCD93,0x4B39,0,0x42
   elif index==0 and mode=='stored':out_hl,out_de,out_a,out_f,out_ix=0xCD63,0x4B38,0,0x42,0x993D
   elif index==1 and mode!='selected':
    out_hl,out_de,out_a,out_f=0xCD93,0x4B38 if mode=='current' else 0x4B39,1,0x42
    if mode in ('stored','empty_before_match'):out_ix=0x993D
   else:
    out_hl,out_de,out_a=0xCD03,0x4AF3,255 if mode=='empty_before_match' else 128
    out_f=logical_flags(out_a);out_ix=0x9942 if mode=='stored' else 0x993D
   if number<=5:out_f=0x42
   out_b=0 if number<=5 else (count-5)&255;wanted=before.copy()
   wanted[:8]=[out_a,out_f,out_b,0xC9,out_de>>8,out_de&255,out_hl>>8,out_hl&255]
   wanted[8:10]=[out_ix>>8,out_ix&255];wanted[12]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(seed&128)|((seed+refresh.m1)&127)
   assert all(r[i]==wanted[i] for i in range(len(r)) if i!=25),(count,mode,wanted,r)
   prepared+=1
 report=dict(passed=True,direct_cases=direct,prepare_cases=prepared,
  route_layers=check_route_layers(original),
  method='original_variant_resource_priority_all_variant_bytes_and_all_prepare_counts',
  negative_empty_byte_terminates_secondary_scan=True,count_zero_prepares_six=True,
  max_pointers_written=6,calls_stubbed=False,irq_executed=False,native_execution=False,assembly_executed=False)
 assert seeds==set(range(256)) and own_costs=={6,10,14,18,22,25}
 assert direct_seeds==set(range(256))
 report['direct_refresh']=dict(cases=direct,all_initial_R_values=True,every_instruction_R_and_original_bytes_checked=True,
  input_Count_and_Wanted_operands_checked=True,all_final_registers_except_T_checked=True,
  fixed_profile_M1={mode:sorted(values) for mode,values in direct_costs.items()},
  current_key_second_word_mismatch_and_record_word_mismatches_checked=True,
  R_bit7_and_varied_I_IM_IFF_preserved=True,arbitrary_list_length_proved_by_model=False,interrupt_delivery_executed=False)
 report['prepare_refresh']=dict(cases=prepared,all_initial_R_values=True,every_instruction_R_and_original_opcode_checked=True,
  mutable_immediate_operands_checked_each_step=False,all_final_registers_except_T_checked=True,
  own_M1_formula='2+4*n for n=1..5, otherwise 25 for six pointers',own_M1_values=sorted(own_costs),
  observed_full_M1_range=[min(full_costs),max(full_costs)],independent_whole_selector_M1_formula=False,
  R_bit7_and_varied_I_IM_IFF_preserved=True,interrupt_delivery_executed=False)
 (ROOT/'Tools/Disasm/Reports/VariantResourcesVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
