"""Документация оснащения, сухой счётчик, байтовый пропуск, рисование и действие."""
import collections,json
from ProbeShipPreviewCallbacks import Fixture,ROOT,make_context,put
from CheckTextPagination import reference
from CheckShipModelActions import remove
from CheckPreviewDescriptions import paint_positions
from CheckScrollBodyClear import rectangle
from CheckScreenUpdate import pointer_image
from skoolkit.simutils import PC,SP


def check_noops():
 from skoolkit.simutils import R,I,IM,IFF
 station,_,base=make_context();counts=collections.Counter()
 # Проверка физических байтов JP, пустого RET и исходного начала отключаемого рисователя.
 assert station[0xD2F:0xD32]==bytes.fromhex('C3AE6A') and station[0xD5A]==0xC9
 for entry,cost,sequence in ((0x6A83,2,(0x6A83,0x6AAE)),(0x6AAE,1,(0x6AAE,)),(0x6AB6,1,(0x6AB6,))):
  f=Fixture(base);m=f.memory;s=f.sim
  # Создание штатного временного RET рисователя только в проверяемом случае отключения.
  if entry==0x6AB6:m[entry]=0xC9
  before_memory=[bytes(b) for b in m.banks];page=m.o7ffd
  for seed in range(256):
   s.registers[:]=f.initial;r=s.registers;r[1]=seed;r[R]=seed;r[I]=seed^0xA5;r[IM]=seed%3;r[IFF]=seed&1;r[PC]=entry;before=r.copy()
   # Проверка точной последовательности исходных команд и отсутствия побочных записей.
   for pc in sequence:
    assert r[PC]==pc
    expected=bytes.fromhex('C3AE6A') if pc==0x6A83 else bytes([0xC9])
    assert bytes(m[pc:pc+len(expected)])==expected
    s.run()
   wanted=before.copy();wanted[PC]=0x3FFF;wanted[SP]=0x8000;wanted[R]=(seed&128)|((seed+cost)&127)
   assert all(r[i]==wanted[i] for i in range(len(r)) if i!=25)
   assert [bytes(b) for b in m.banks]==before_memory and m.o7ffd==page
   counts['noop_and_disabled_returns']+=1
 report=dict(passed=True,cases=768,all_initial_R_and_F_per_entry=True,all_registers_except_T_checked=True,
  original_hover_instruction_bytes_checked=True,disabled_drawer_RET_is_fixture=True,all_RAM_and_page_preserved=True,
  M1_by_entry={'6A83':2,'6AAE':1,'6AB6_disabled':1},R_bit7_and_varied_I_IM_IFF_preserved=True,
  interrupt_delivery_executed=False,assembly_executed=False,native_execution=False)
 (ROOT/'Tools/Disasm/Reports/EquipmentInfoNoopVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 return counts


def check_text_refresh():
 from CheckPreviewFrame import FrameRefreshTrace
 from skoolkit.simutils import R,I,IM,IFF
 station,_,base=make_context();data=list(base[0][0x11BA:])+[10]*1024;widths=list(base[2][0x900:0xA00])
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes());rows=[]
 for region in flow:
  if region['name']!='Station':continue
  for row in region['instructions']:
   raw=bytes.fromhex(row['hex']);size=4 if raw[:2] in (b'\xdd\xcb',b'\xfd\xcb') else 2 if raw[0] in (0xCB,0xDD,0xED,0xFD) else 1
   rows.append(dict(address=row['address'],hex=raw[:size].hex()))
 refresh=FrameRefreshTrace(rows,0);counts=collections.Counter();costs=collections.defaultdict(set);seeds=collections.defaultdict(set)
 def execute(entry,selector,width,height,skip=0,synthetic=False):
  f=Fixture(base);m=f.memory;s=f.sim;r=s.registers
  text=list(bytes([10])*(selector+1)+b'ONE TWO THREE FOUR\n'+bytes([10])*1024) if synthetic else data
  if synthetic:put(m,0xD1BA,text)
  offset=0
  for _ in range(selector+1):offset=text.index(10,offset)+1
  for a,v in ((0xAEB3,width),(0xAEAB,height),(0xAEBB,3),(0xAEBF,0),(0xAEC7,3),(0xAECB,0)):m[a]=v
  put(m,0xAED5,(0x68,0x48,0x26));m[0x6ACC]=selector
  # Подготовка выбранного текста и исходного полного TopRow без вызова сборочных генераторов.
  positions=[];seed=counts[entry]&255;r[R]=seed;r[I]=seed^0xA5;r[IM]=seed%3;r[IFF]=seed&1
  if entry==0x6ADE:
   put(m,0x6AE0,(0xD1BA+offset).to_bytes(2,'little'));r[6:8]=[skip>>8,skip&255]
   expected=reference(0xA843,text[offset:],widths,0x0800,width,height,skip&255,skip>>8,positions,(3,3))
  else:expected=reference(0xA82D,text[offset:],widths,r[2]*256+r[3],width,height,0)
  consumed,x,y,a,flags,bc,d,e,calls=expected;before=r.copy();screen=bytes(m[0x4000:0x5B00]);page=m.o7ffd
  if entry==0x6ADE:
   flat=bytearray(m[0:65536]);expected_screen,_=paint_positions(flat,positions,width,height,(3,3))
  # Проверка каждого opcode и M1 исходной цепочки, изменяемые операнды не сравниваются с дисковыми значениями.
  refresh.initial_r=seed;refresh.m1=refresh.steps=0;refresh.prefix_counts.clear();r[PC]=entry;own=0
  for _ in range(300000):
   pc=r[PC]
   if pc==0x3FFF:break
   # Проверка двух штатных состояний самомодификации начала глифового ядра.
   if pc==0xAED5:
    assert bytes(m[pc:pc+3]) in (bytes.fromhex('684826'),bytes.fromhex('C314B5'))
    refresh.instructions[pc]=bytes([m[pc]])
   refresh.before(m,pc,r[R]);own+=refresh.increment if entry<=pc<(0x6ADE if entry==0x6AC6 else 0x6AE9) else 0
   s.run();refresh.after(r[R])
  else:raise AssertionError(('equipment_text_instruction_limit',entry,selector))
  refresh.finish(r[R]);assert own==(10 if entry==0x6AC6 else 5),(entry,own)
  wanted=before.copy();ptr=0xD1BA+offset+consumed;wanted[:8]=[a,flags,bc>>8,bc&255,d,e,ptr>>8,ptr&255]
  wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[R]=(seed&128)|((seed+refresh.m1)&127)
  assert all(r[i]==wanted[i] for i in range(len(r)) if i!=25),(entry,selector,skip,[(i,r[i],wanted[i]) for i in range(len(r)) if i!=25 and r[i]!=wanted[i]])
  assert m.o7ffd==page and (m[0x6320],m[0x6321])==(x,y)
  if entry==0x6AC6:
   assert bytes(m[0x4000:0x5B00])==screen and m[0xBD26]==1
   assert m[0x6AE0]+256*m[0x6AE1]==0xD1BA+offset and m[0x6A9C]+256*m[0x6A9D]==d*256+e
  else:assert bytes(m[0x4000:0x5B00])==bytes(expected_screen)
  counts[entry]+=1;costs[entry].add(refresh.m1);seeds[entry].add(seed)
 # Проверка всех 34 исходных записей при разных геометриях, в том числе без продвижения текста по высоте.
 for selector in range(34):
  for width in (64,92,188):
   for height in (8,13,24,192):execute(0x6AC6,selector,width,height)
 # Проверка всех селекторов только на явно подготовленном читаемом потоке.
 for selector in range(256):execute(0x6AC6,selector,92,192,synthetic=True)
 # Проверка полного слова TopRow и всех начальных R при реальной печати выбранных описаний.
 skips=(0,1,2,255,256,257,65535)
 for selector in (0,7,17,23):
  for skip in skips:execute(0x6ADE,selector,92,29,skip)
 for seed in range(256):execute(0x6ADE,(0,7,17,23)[seed%4],92,29,skips[seed%7])
 assert all(v==set(range(256)) for v in seeds.values())
 report=dict(passed=True,cases_by_entry={format(k,'04X'):v for k,v in counts.items()},
  all_registers_except_T_checked=True,every_instruction_opcode_prefix_and_R_checked=True,
  mutable_immediate_operands_checked_per_instruction=False,independent_result_and_print_bitmap=True,
  all_initial_R_per_entry=True,own_M1={'6AC6':10,'6ADE':5},
  observed_full_M1={format(k,'04X'):[min(v),max(v)] for k,v in costs.items()},
  R_bit7_and_varied_I_IM_IFF_preserved=True,interrupt_delivery_executed=False,
  assembly_executed=False,native_execution=False,all_input_register_values_proved=False)
 (ROOT/'Tools/Disasm/Reports/EquipmentInfoTextRefreshVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


def check_conditional_entry():
 from CheckPreviewFrame import FrameRefreshTrace
 from skoolkit.simutils import R,I,IM,IFF
 station,_,base=make_context();flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 rows=[row for region in flow if region['name']=='Station' for row in region['instructions'] if 0x6AAF<=row['address']<0x6AB6 or 0xCB64<=row['address']<0xCB7F]
 # Проверка физических байтов условного входа до проверки его поведения.
 assert station[0xD5B:0xD62]==bytes.fromhex('11B66ACD64CBC0')
 refresh=FrameRefreshTrace(rows,0);counts=collections.Counter();costs=collections.defaultdict(set)
 lists=((),(0x5F00,),(0x7F55,0x5000),(0x6AB5,),(0x6AB7,),(0x6AB5,0x6AB7,0x7F55),
        (0x6AB6,),(0x5F00,0x6AB6),(0x6AB5,0x7F55,0x6AB6),(0x6AB6,0x6AB6))
 for page in (0x10,0x18):
  for disabled in (False,True):
   for pointers in lists:
    f=Fixture(base,page=page);m=f.memory;s=f.sim
    blob=b''.join(v.to_bytes(2,'little') for v in pointers)+bytes((0xA5,1))
    put(m,0x9CA6,(0xDE,0xF3));put(m,0xF3DE,blob)
    if disabled:m[0x6AB6]=0xC9
    # Расчёт числа проверенных указателей и сравнений младшего байта независимо от трассы CPU.
    seen=low=0;found=False;carry=None
    for pointer in pointers:
     seen+=1;high=pointer>>8;carry=int(high<0x6A)
     if high==0x6A:
      low+=1;carry=int((pointer&255)<0xB6)
      if pointer==0x6AB6:found=True;break
    helper=8*seen+7*low+(6 if found else 9);cost=helper+3+int(found and disabled)
    before_banks=[bytes(v) for v in m.banks]
    for seed in range(256):
     s.registers[:]=f.initial;r=s.registers;r[1]=seed;r[R]=seed;r[I]=seed^0xA5;r[IM]=seed%3;r[IFF]=seed&1
     r[6:8]=[seed,seed^0x5A];r[2:4]=[seed^0x3C,seed^0xA5];r[PC]=0x6AAF;before=r.copy()
     refresh.initial_r=seed;refresh.m1=refresh.steps=0;refresh.prefix_counts.clear()
     # Проверка исходного поиска до обычного рисователя либо полного возврата без его исполнения.
     for _ in range(200):
      pc=r[PC]
      if pc==0x3FFF or pc==0x6AB6 and not disabled:break
      if pc==0x6AB6:
       assert m[pc]==0xC9;refresh.instructions[pc]=bytes([0xC9])
      refresh.before(m,pc,r[R]);s.run();refresh.after(r[R])
     else:raise AssertionError('conditional_equipment_pointer_search_not_finished')
     refresh.finish(r[R]);assert refresh.m1==cost
     wanted=before.copy();wanted[4:6]=[0x6A,0xB6];wanted[:2]=[0,0x50] if found else [1,(seed&1) if carry is None else carry]
     wanted[SP]=0x7FFE if found and not disabled else 0x8000;wanted[PC]=0x6AB6 if found and not disabled else 0x3FFF
     wanted[R]=(seed&128)|((seed+cost)&127)
     assert all(r[i]==wanted[i] for i in range(len(r)) if i!=25)
     assert m.o7ffd==page and bytes(m[0xF3DE:0xF3DE+len(blob)])==blob
     # Проверка единственных записей временной рамки CALL и сохранённого HL, внешний возврат сохранён.
     assert m[0x7FFA:0x7FFE]==[before[7],before[6],0xB5,0x6A] and m[0x7FFE:0x8000]==[255,63]
     for bank in range(8):
      current=bytes(m.banks[bank]);old=before_banks[bank]
      if bank==5:assert current[:0x3FFA]==old[:0x3FFA] and current[0x3FFE:]==old[0x3FFE:]
      else:assert current==old
     kind='found_disabled_return' if found and disabled else 'found_original_body_boundary' if found else 'absent_return'
     counts[kind]+=1;costs[kind].add(cost)
 report=dict(passed=True,cases=sum(counts.values()),cases_by_path=dict(counts),all_initial_R_and_F_per_fixture=True,
  all_registers_except_T_checked=True,original_entry_and_helper_bytes_checked=True,
  only_four_temporary_stack_bytes_changed=True,list_and_page_preserved=True,
  M1_formula='3 + 8*S + 7*L + (6 if found else 9) + (1 if found and disabled else 0)',
  observed_M1_by_path={k:sorted(v) for k,v in costs.items()},R_bit7_and_varied_I_IM_IFF_preserved=True,
  original_draw_body_executed=False,disabled_drawer_RET_is_fixture=True,interrupt_delivery_executed=False,
  assembly_executed=False,native_execution=False)
 (ROOT/'Tools/Disasm/Reports/EquipmentInfoConditionalVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


def check_caption_refresh():
 from CheckPreviewFrame import FrameRefreshTrace
 from skoolkit.simulator import Simulator
 from skoolkit.simutils import R,I,IM,IFF
 _,_,base=make_context();data=list(base[0][0x11BA:])+[10]*1024;widths=list(base[2][0x900:0xA00])
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes());rows=[]
 for region in flow:
  if region['name']!='Station':continue
  for row in region['instructions']:
   raw=bytes.fromhex(row['hex']);size=4 if raw[:2] in (b'\xdd\xcb',b'\xfd\xcb') else 2 if raw[0] in (0xCB,0xDD,0xED,0xFD) else 1
   rows.append(dict(address=row['address'],hex=raw[:size].hex()))
 rows.append(dict(address=0x8181,hex='C3'))
 class CheckedCPU(Simulator):
  refresh=None
  def run(self,*args,**kwargs):
   if self.refresh is None:return super().run(*args,**kwargs)
   assert not args and not kwargs
   r=self.registers;m=self.memory;pc=r[PC];trace=self.refresh
   # Проверка реального JP вектора IM2 и обоих штатных состояний глифового ядра.
   if pc==0x8181:assert bytes(m[pc:pc+3])==bytes.fromhex('C3EA9A')
   if pc==0xAED5:
    assert bytes(m[pc:pc+3]) in (bytes.fromhex('684826'),bytes.fromhex('C314B5'))
    trace.instructions[pc]=bytes([m[pc]])
   trace.before(m,pc,r[R]);self.own+=trace.increment if 0x6AB6<=pc<0x6AC6 else 0
   self.halt+=int(m[pc]==0x76)
   result=super().run();trace.after(r[R]);return result
  def accept_interrupt(self,r,m,prev_pc):
   before=r[R];accepted=super().accept_interrupt(r,m,prev_pc)
   if self.refresh is not None and accepted:
    # Проверка отдельного цикла подтверждения IRQ, который не является исполнением opcode ISR.
    assert r[R]==(before&128)|((before+1)&127)
    self.refresh.m1+=1;self.acks+=1
   return accepted
 costs=set();halts=set();cases=0;acks=0;seeds=set()
 for seed in range(256):
  selector=(0,7,17,23)[seed%4];top=(0,1,257)[seed%3];page=(0x10,0x18)[seed&1]
  f=Fixture(base,page=page,cpu_type=CheckedCPU);m=f.memory;s=f.sim;r=s.registers
  put(m,0x6AB7,(39,0));record=0xF0FD+39*16;put(m,record,(0,0,12,5,7,m[record+5]));put(m,0x6AA4,top.to_bytes(2,'little'))
  put(m,0x9CA6,(0xDE,0xF3));put(m,0xF3DE,(0xB6,0x6A,1,1));m[0x6ACC]=selector
  for a,v in ((0xAEB3,92),(0xAEAB,29),(0xAEBB,3),(0xAEBF,0),(0xAEC7,3),(0xAECB,0)):m[a]=v
  put(m,0xAED5,(0x68,0x48,0x26));r[R]=seed;before=r.copy()
  s.refresh=FrameRefreshTrace(rows,seed);s.own=s.halt=s.acks=0;expected_out=None;expected_screen=None
  def observe(f,pc):
   nonlocal expected_out,expected_screen
   # Расчёт независимого результата только текстового хвоста после реально выполненной рамки.
   if pc!=0x6ADE:return
   offset=0
   for _ in range(selector+1):offset=data.index(10,offset)+1
   assert m[0x6AE0]+256*m[0x6AE1]==0xD1BA+offset
   width=m[0xAEB3];height=m[0xAEAB];origin=(m[0xAEBB],m[0xAEC7]);positions=[]
   result=reference(0xA843,data[offset:],widths,0x0800,width,height,top&255,top>>8,positions,origin)
   consumed,x,y,a,flags,bc,d,e,calls=result;ptr=0xD1BA+offset+consumed;expected_out=[a,flags,bc>>8,bc&255,d,e,ptr>>8,ptr&255]
   expected_screen,_=paint_positions(bytearray(m[0:65536]),positions,width,height,origin)
  f.run(0x6AB6,observe);s.refresh.finish(r[R])
  assert s.own==6 and s.acks==f.wakes==1 and s.halt>0
  assert list(r[:8])==expected_out and bytes(m[0x4000:0x5B00])==bytes(expected_screen)
  assert r[8:12]==before[8:12] and r[18:24]==before[18:24] and r[I]==before[I] and r[IM]==2 and r[IFF]==1
  assert m.o7ffd==page and m[0xBD26]==1 and m[0x6AA4]+256*m[0x6AA5]==top
  cases+=1;acks+=s.acks;costs.add(s.refresh.m1);halts.add(s.halt);seeds.add(seed)
 assert seeds==set(range(256))
 report=dict(passed=True,cases=cases,all_initial_R_values=True,own_M1=6,
  real_IM2_acknowledgements=acks,irq_only_at_caption_HALT=True,music_disabled=True,
  every_instruction_opcode_prefix_and_R_checked=True,mutable_immediate_operands_checked_per_instruction=False,
  IRQ_acknowledgement_adds_one_M1=True,HALT_repeated_fetches_counted=True,
  full_M1_range=[min(costs),max(costs)],HALT_fetch_count_range=[min(halts),max(halts)],
  independent_text_tail_registers_and_bitmap=True,caption_bitmap_independently_proved=False,
  all_final_registers_proved=False,alternate_AF_not_independently_predicted=True,
  alternate_general_and_index_registers_preserved=True,R_bit7_preserved=True,
  arbitrary_interrupt_timing_proved=False,assembly_executed=False,native_execution=False)
 (ROOT/'Tools/Disasm/Reports/EquipmentInfoCaptionRefreshVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


def main():
 station,_,base=make_context();counts=collections.Counter();data=list(base[0][0x11BA:])+[10]*1024;widths=list(base[2][0x900:0xA00])
 def selected(text,selector):
  offset=0
  for _ in range(selector+1):offset=text.index(10,offset)+1
  return offset
 def prepare(width=92,height=29,page=0x10):
  f=Fixture(base,page=page);m=f.memory;r=f.sim.registers;put(m,0x6AB7,(39,0));record=0xF0FD+39*16;put(m,record,(0,0,12,5,7,m[record+5]));put(m,0x6AA4,(1,0));put(m,0x9CA6,(0xDE,0xF3));put(m,0xF3DE,(0xB6,0x6A,1,1))
  for a,v in ((0xAEB3,width),(0xAEAB,height),(0xAEBB,3),(0xAEBF,0),(0xAEC7,3),(0xAECB,0)):m[a]=v
  put(m,0xAED5,(0x68,0x48,0x26));return f
 def context(f,caption=False):
  r=f.sim.registers;assert r[8:12]==f.initial[8:12] and r[18:24]==f.initial[18:24] and (caption or r[16:18]==f.initial[16:18]) and r[SP]==0x8000
 def update(text,selector,width,height,synthetic=False):
  f=prepare(width,height);m=f.memory;s=f.sim;r=s.registers
  if synthetic:put(m,0xD1BA,text)
  m[0x6ACC]=selector;offset=selected(list(text),selector)
  expected=reference(0xA82D,list(text)[offset:],widths,f.initial[2]*256+f.initial[3],width,height,0)
  consumed,x,y,a,flags,bc,d,e,calls=expected;ptr=0xD1BA+offset+consumed;screen=bytes(m[0x4000:0x5B00]);s.run(start=0x6AC6,stop=0x3FFF)
  assert tuple(r[:8])==(a,flags,bc>>8,bc&255,d,e,ptr>>8,ptr&255) and m[0x6AE0]+256*m[0x6AE1]==0xD1BA+offset
  assert m[0x6A9C]+256*m[0x6A9D]==d*256+e and m[0xBD26]==1 and (m[0x6320],m[0x6321])==(x,y) and bytes(m[0x4000:0x5B00])==screen;context(f)
  counts['synthetic_all_selector_update' if synthetic else 'original_text_update']+=1
 # Проверка всех 34 физических LF-записей и раннего выхода по высоте.
 assert bytes(base[0][0x11BA:0x1E53]).count(10)==35
 for selector in range(34):
  for width in (64,92,188):
   for height in (8,13,24,192):update(data,selector,width,height)
 # Проверка всего байтового селектора на подготовленном запасе LF, без выдумывания отсутствующих исходных записей.
 for selector in range(256):update(list(bytes([10])*(selector+1)+b'ONE TWO THREE FOUR\n'+bytes([10])*1024),selector,92,192,True)
 # Проверка полного HL пропуска, только E участвует в числе сухих проходов.
 for selector in (0,7,17,23):
  for skip in (0,1,2,255,256,257,65535):
   f=prepare();m=f.memory;r=f.sim.registers;offset=selected(data,selector);put(m,0x6AE0,(0xD1BA+offset).to_bytes(2,'little'));r[6],r[7]=skip>>8,skip&255;positions=[]
   expected=reference(0xA843,data[offset:],widths,0x0800,92,29,skip&255,skip>>8,positions,(3,3));consumed,x,y,a,flags,bc,d,e,calls=expected;ptr=0xD1BA+offset+consumed
   flat=bytearray(m[0:65536]);screen,_=paint_positions(flat,positions,92,29,(3,3));f.run(0x6ADE)
   assert tuple(r[:8])==(a,flags,bc>>8,bc&255,d,e,ptr>>8,ptr&255) and bytes(m[0x4000:0x5B00])==bytes(screen) and (m[0x6320],m[0x6321])==(x,y);context(f);counts['print_full_skip_words']+=1
 # Проверка рамки, выбранного описания и общего контракта прямого рисователя.
 for page in (0x10,0x18):
  for selector in (0,7,17,23):
   for top in (0,1,257):
    f=prepare(page=page);m=f.memory;m[0x6ACC]=selector;put(m,0x6AA4,top.to_bytes(2,'little'));f.run(0x6AB6)
    assert f.wakes==1 and m.o7ffd==page and m[0xBD26]==1 and m[0x6AE0]+256*m[0x6AE1]==0xD1BA+selected(data,selector)
    assert m[0x6AA4]+256*m[0x6AA5]==top;context(f,True);counts['real_caption_draws']+=1;counts['caption_im2_wakes']+=1
 # Проверка точного адреса рисователя, алиас с тем же индексом не считается присутствием.
 for matched in (False,True):
  for disabled in (False,True):
   f=prepare();m=f.memory;r=f.sim.registers;put(m,0x5F00,(0x21,39,0,0xC9));put(m,0xF3DE,bytes((0xB6,0x6A,1,1)) if matched else bytes((0,0x5F,1,1)));m[0x6ACC]=0
   if disabled:m[0x6AB6]=0xC9
   f.run(0x6AAF);assert f.wakes==int(matched and not disabled)
   if not matched or disabled:assert r[4:6]==[0x6A,0xB6]
   counts['conditional_exact_draw_pointer']+=1;counts['conditional_im2_wakes']+=f.wakes
 # Проверка всех селекторов действия на закрытии либо раннем возврате.
 for selector in range(256):
  f=prepare();m=f.memory;r=f.sim.registers;r[0]=selector;r[6:8]=[0x6A,0xB6];r[4:6]=[0,39];record=0xF0FD+39*16;r[8:10]=[record>>8,record&255];m[record+4]=6;m[0xCA20]=6;m[0x9E78]=0;put(m,0x6307,(50,3));m[0x9A82]=0xA7
  f.run(0x6A86)
  if selector&128:assert r[0]==selector and r[1]==(selector&0xA8)|1 and m[0xF3DE:0xF3E2]==[0xB6,0x6A,1,1]
  elif selector==1:assert r[:2]==[0,0x42] and m[0xF3DE:0xF3E2]==[0xB6,0x6A,1,1]
  else:assert m[0xF3DE:0xF3E0]==[1,1] and m[0x9A82]==0
  counts['all_action_selectors_close_or_return']+=1
 # Проверка настоящей прокрутки и независимого bitmap каждого принятого шага.
 for selector in (0,7,17,23):
  for direction in ('up','down'):
   for presses in (0,1,3):
    f=prepare();m=f.memory;s=f.sim;r=s.registers;record=0xF0FD+39*16;r[0]=0;r[6:8]=[0x6A,0xB6];r[4:6]=[0,39];r[8:10]=[record>>8,record&255];m[record+4]=6;m[0xCA20]=6;m[0x9E78]=0;m[0x9B16]=0;put(m,0x6307,(50,80));m[0x6ACC]=selector
    for a in (0x66EC,0x6585,0x66ED,0x658A):m[a]=0
    offset=selected(data,selector);limit=reference(0xA82D,data[offset:],widths,0x36C9,92,29,0)[6:8];limit=limit[0]*256+limit[1];index=1;poll=0;steps=0;frame=list(m[0x4000:0x6000]);expected_screen=None
    def observe(f,pc):
     nonlocal index,poll,steps,frame,expected_screen
     if pc==0xA20A:
      assert r[6]*256+r[7]==index;active=poll<presses;m[0x66ED]=int(active)
      if active:
       m[0x6308]=0 if direction=='up' else 191
       if direction=='up':index=max(0,index-1)
       elif index+2<limit:index+=1
      poll+=1
     if pc==0xA25C:
      cleared=bytearray(frame);rectangle(cleared,3,11,92,36);flat=bytearray(m[0:65536]);flat[0x4000:0x6000]=cleared;positions=[];reference(0xA843,data[offset:],widths,0x0800,92,29,index&255,index>>8,positions,(3,3));screen,_=paint_positions(flat,positions,92,29,(3,3));frame=list(cleared);frame[:6912]=screen;expected_screen=bytes(screen);steps+=1
     if pc==0xA268:assert bytes(m[0x4000:0x5B00])==expected_screen
    f.run(0x6A86,observe)
    assert m[0x6AA4]+256*m[0x6AA5]==index and r[6]*256+r[7]==index and r[:2]==[0,0x44] and m[0x6307:0x6309]==[50,80]
    assert bytes(m[0x4000:0x6000])==bytes(pointer_image(frame,station,50,80)) and poll==presses+1 and f.wakes==steps;counts['scroll_actions']+=1;counts['scroll_im2_wakes']+=steps
 # Проверка раннего Carry после настоящего переноса рисователя в конец списка.
 for selector in (0,1,2,127):
  f=prepare();m=f.memory;r=f.sim.registers;record=0xF0FD+39*16;r[0]=selector;r[6:8]=[0x6A,0xB6];r[4:6]=[0,39];r[8:10]=[record>>8,record&255];m[record+4]=6;m[0xCA20]=6;m[0x9E78]=0
  put(m,0x5F00,(0x21,63,0,0xC9));put(m,0xF3DE,(0xB6,0x6A,0,0x5F,1,1));f.run(0x6A86)
  assert r[0]==selector and r[1]&1 and m[0x6AA4:0x6AA6]==[1,0] and f.wakes==1;counts['repaint_then_carry_return']+=1;counts['repaint_im2_wakes']+=f.wakes
 counts.update(check_noops())
 report=dict(passed=True,cases_by_path=dict(counts),original_records_checked=list(range(34)),all_256_selectors_on_synthetic_valid_text=True,
  physical_source_pointer_and_count_word_checked=True,full_skip_word_low_byte_semantics=True,independent_print_and_scroll_bitmap=True,
  real_im2_only_at_halts=True,music_disabled=True,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/EquipmentInfoVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':
 import sys
 if '--caption-refresh-only' in sys.argv:check_caption_refresh()
 elif '--conditional-only' in sys.argv:check_conditional_entry()
 elif '--text-refresh-only' in sys.argv:check_text_refresh()
 elif '--noops-only' in sys.argv:print(dict(check_noops()))
 else:main()
