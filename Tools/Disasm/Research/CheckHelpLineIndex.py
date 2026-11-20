"""HELP DB00, независимая раскладка строк, весь буфер указателей и граница завершающего LDIR."""
import collections,json,random
from ProbeShipPreviewCallbacks import Fixture,ROOT,make_context,payload,put
from CheckJustifiedText import reference as layout
from CheckStationFlightCycle import ENTRIES
from skoolkit.simutils import PC,SP
from CheckPreviewFrame import FrameRefreshTrace


def expected(text,selector,width,height,widths,bc):
 pointer=0
 for _ in range(selector+1):pointer=text.index(10,pointer)+1
 pointers=[];x=0
 for number in range(1025):
  pointers.append(0xE3E2+pointer)
  result=layout(0xAD35,text[pointer:],widths,x,8,width,height,bc,number>>8,number&255)
  consumed,x,y,a,f,bc,_,_,_=result
  assert consumed or f&1,('outside_progress_contract',selector,width,height)
  pointer+=consumed
  if f&1:return pointers,x,y,a
 raise AssertionError('outside_capacity_contract')


def main():
 _,_,base=make_context();raw=payload(8);base[7][0x1B00:0x1B00+len(raw)]=list(raw);fixture=Fixture(base);m=fixture.memory;s=fixture.sim;initial=fixture.initial
 widths=list(m[0x8900:0x8A00]);counts=collections.Counter();maximum=0;actual_records=raw[0x8E2:].count(10)-1;rng=random.Random(0xDB00)
 declared_length=ENTRIES[8]['length'];logical_records=raw[0x8E2:declared_length].count(10)-1
 suffix_start=0xDB00+declared_length;suffix_first_lf=0xDB00+raw.index(10,declared_length)
 assert (logical_records,actual_records,suffix_start,suffix_first_lf)==(8,9,0xF221,0xF27B)
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes());opcode_rows=[]
 for region in flow:
  if region['name'] not in ('Help','Station'):continue
  for row in region['instructions']:
   if region['name']=='Station' and row['address']>=0xC000:continue
   code=bytes.fromhex(row['hex']);size=4 if code[:2] in (b'\xdd\xcb',b'\xfd\xcb') else 2 if code[0] in (0xCB,0xDD,0xED,0xFD) else 1
   opcode_rows.append(dict(address=row['address'],hex=code[:size].hex()))
 refresh=FrameRefreshTrace(opcode_rows,0);refresh_runs=0;seeds=set();input_C_values=set();full_costs=[];own_costs=[];boundary_cost=None
 def check(text,selector,width,height,boundary=False):
  nonlocal maximum,refresh_runs,boundary_cost
  m.out7ffd(0x17);m[0x6306]=0x17;put(m,0xE3E2,text);put(m,0xDB7C,bytes([0xA7])*2048)
  for address,value in ((0xAEAB,height),(0xAEB3,width),(0xAEBB,0),(0xAEBF,0),(0xAEC7,0),(0xAECB,0),(0x6320,0xA7),(0x6321,0xA5)):m[address]=value
  put(m,0xAED5,(0x68,0x48,0x26));m[0xBD26]=1;put(m,0x7FFE,(255,63));s.registers[:]=initial;r=s.registers;r[0]=selector;s.run(start=0xDB57,stop=0x3FFF)
  input_bc=initial[2]*256+(refresh_runs&255);input_C_values.add(input_bc&255)
  pointers,x,y,a=expected(list(text),selector,width,height,widths,input_bc);n=len(pointers);maximum=max(maximum,n)
  guard=m[0xE37C];before_screen=bytes(m.banks[5][:6912]);put(m,0x7FFE,(255,63));s.registers[:]=initial;r=s.registers
  seed=refresh_runs&255;r[3]=input_bc&255;r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;system=(r[14],r[26],r[27]);seeds.add(seed)
  refresh.initial_r=seed;refresh.m1=refresh.steps=0;refresh.prefix_counts.clear();r[PC]=0xDB00;own=0
  # Проверка исходного полного прохода, для N=1024 остановка до разрушительного LDIR с BC=FFFF.
  for _ in range(1000000):
   pc=r[PC]
   if pc==(0xDB3E if boundary else 0x3FFF):break
   if pc==0xAD35 and height>=14:refresh.instructions[0xAED5]=bytes((0xC3,0x14,0xB5))
   if pc==0xDB26:
    assert bytes(m[0xAED5:0xAED8])==bytes((0x68,0x48,0x26));refresh.instructions[0xAED5]=bytes((0x68,))
   if 0xDB00<=pc<0xDB42:own+=2 if refresh.instructions[pc][0] in (0xCB,0xDD,0xED,0xFD) else 1
   refresh.before(m,pc,r[15]);s.run();refresh.after(r[15])
  else:raise AssertionError(('instruction_limit',selector,width,height,n))
  refresh.finish(r[15]);assert (r[14],r[26],r[27])==system
  assert own==(24+15*n if boundary else 4120+11*n)
  refresh_runs+=1
  if boundary:
   boundary_cost=refresh.m1
   assert n==1024 and (r[2]*256+r[3],r[6]*256+r[7],r[4]*256+r[5])==(65535,0xE37C,0xE37D)
   assert m[0xE37C]==0 and r[SP]==0x7FFC;counts['capacity_boundary_stopped_before_ldir']+=1;return
  assert 1<=n<=1023
  cache=b''.join(p.to_bytes(2,'little') for p in pointers)+bytes(2048-2*n)
  assert bytes(m[0xDB7C:0xE37C])==cache and m[0xE37C]==guard
  flags=((a&2)<<4)|(a&8)
  assert tuple(r[:8])==(a,flags,0,0,n>>8,n&255,0xE3,0x7B),(selector,width,height,n,r[:8],a,flags)
  assert r[8]*256+r[9]==0xDB7C+2*n and r[10:12]==initial[10:12] and r[16:24]==initial[16:24] and r[SP]==0x8000
  assert (m[0x6320],m[0x6321])==(x,y) and bytes(m[0xAED5:0xAED8])==bytes((0x68,0x48,0x26)) and bytes(m.banks[5][:6912])==before_screen
  counts['normal_index_passes']+=1;counts['rows_indexed']+=n
  full_costs.append(refresh.m1);own_costs.append(own)
  return pointers
 # Проверка всех реально отделённых LF-записей дискового HELP, разных размеров и раннего выхода по высоте.
 text=raw[0x8E2:]+bytes([10])*1024
 for selector in range(actual_records):
  for width in (96,168,248):
   for height in (8,13,24,192):
    pointers=check(text,selector,width,height)
    if selector<logical_records:
     assert all(address<suffix_start for address in pointers)
     counts['logical_help_passes']+=1
    else:
     assert pointers[0]==suffix_start and all(address<=suffix_first_lf for address in pointers)
     counts['physical_suffix_passes']+=1
 # Проверка каждого байта селектора на читаемых искусственных записях, поиск использует настоящий SkipLfRecords.
 for selector in range(256):
  text=bytes([10])*(selector+1)+b'ONE TWO THREE FOUR\rFIVE SIX\n'+bytes([10])*1024
  check(text,selector,96,192)
 # Проверка предельных числа строк, заполнение последнего свободного нулевого слова и исходный счётчик FFFF.
 for number in (1,2,127,128,255,256,511,512,1022,1023,1024):
  text=b'\n'+b'A '*(number-1)+bytes([10])*1024
  check(text,0,8,192,boundary=number==1024)
 # Проверка отсутствия продвижения при высоте 14, остановка после первого повторённого указателя.
 m.out7ffd(0x17);m[0x6306]=0x17;put(m,0xE3E2,b'\nONE TWO THREE FOUR FIVE SIX SEVEN\n'+bytes([10])*1024)
 m[0xDB01]=0;m[0xAEB3]=64;m[0xAEAB]=14;put(m,0x7FFE,(255,63));s.registers[:]=initial
 s.run(start=0xDB00,stop=0xDB13)
 for row in range(16):
  first=s.registers[6]*256+s.registers[7];s.run();s.run(stop=0xDB13)
  if s.registers[6]*256+s.registers[7]==first:break
 else:raise AssertionError('nonprogress_not_reproduced')
 assert s.registers[4]*256+s.registers[5]==row+1
 counts['nonprogress_stopped_before_repeated_store']+=1
 report=dict(passed=True,cases_by_path=dict(counts),actual_disk_records=actual_records,all_256_selector_bytes=True,entire_2048_byte_cache_and_end_guard_checked=True,
  logical_help_records=logical_records,physical_suffix_selector=logical_records,
  physical_suffix_first_line=suffix_start,physical_suffix_first_lf=suffix_first_lf,
  independent_lf_selection_and_justified_row_layout=True,exact_main_index_alternate_context=True,final_flags_from_actual_zero_fill_ldi=True,
  maximum_rows_probed=maximum,safe_complete_domain_rows=[1,1023],n_1024_yields_ldir_count_65535=True,destructive_boundary_ldir_not_executed=True,
  glyph_prefix_restored=True,no_bitmap_writes=True,nonprogress_height_14_proved=True,irq_executed=False,native_execution=False,assembly_executed=False)
 assert seeds==set(range(256)) and input_C_values==set(range(256)) and refresh_runs==counts['normal_index_passes']+1
 report.update(all_initial_R_values_in_complete_domain=True,normal_and_capacity_boundary_instruction_R_checked=True,
  all_256_first_LF_search_limit_C_values=True,
  immutable_opcodes_and_prefixes_checked=True,dry_glyph_JP_checked_from_skip_row_contract=True,
  other_mutable_immediates_not_checked_each_step=True,R_bit7_and_varied_I_IM_IFF_preserved=True,
  own_M1_complete='4120+11*N',own_M1_capacity_boundary_before_LDIR=15384,
  own_M1_observed=dict(min=min(own_costs),max=max(own_costs)),full_M1_observed=dict(min=min(full_costs),max=max(full_costs)),
  full_capacity_boundary_M1_before_LDIR=boundary_cost,nonprogress_probe_R_not_checked=True,
  independent_whole_index_M1_oracle=False)
 (ROOT/'Tools/Disasm/Reports/HelpLineIndexVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
