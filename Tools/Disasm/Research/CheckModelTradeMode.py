"""Выбор продажи/покупки, байт модели банка 4 и реальное переключение двух рамок."""
import collections,json
from hashlib import sha256
from pathlib import Path
from ProbeShipPreviewCallbacks import Fixture,ROOT,make_context,payload,put
from skoolkit.pagingtracer import SliceableMemory
from CheckEquipmentTradeMode import (ProtectedDrawMemory,draw_list_protection,
 snapshot_draw_protection,prepare_original_draw_list,check_draw_observer_controls)
from CheckEnvironmentRows import inc_flags
from skoolkit.simutils import SP,PC
from CheckPreviewFrame import FrameRefreshTrace


def main():
 station,_,base=make_context();d3d=payload(6);base[4][:len(d3d)]=list(d3d);counts=collections.Counter();centered=json.loads((ROOT/'Tools/Disasm/Reports/Symbols.json').read_text('utf-8'))['Station.DrawCenteredItem.Entry']
 pointers,protected_addresses,protected=draw_list_protection(station)
 def prepare(page=0x10,*,watch=False):
  f=Fixture(base,page=page,memory_type=ProtectedDrawMemory if watch else SliceableMemory);m=f.memory;put(m,0x7A56,(28,0));put(m,0x7A83,(29,0));m.banks[4][0x2146]=0xA7;m[0x68EB]=0xA5;m[0x79DD]=0x5A
  for key,rect in ((28,(1,1,9,4)),(29,(12,1,9,4))):
   p=0xF0FD+16*key;put(m,p,(*rect,0x26,m[p+5]))
  put(m,0xAED5,(0x68,0x48,0x26));return f
 watch_controls=check_draw_observer_controls(prepare,protected)
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes());groups={}
 for name,start,end in (('sale',0x7A24,0x7A55),('purchase',0x7A64,0x7A82)):
  groups[name]=[row for region in flow if region['name']=='Station' for row in region['instructions'] if start<=row['address']<end]
  for row in groups[name]:
   raw=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(raw)]==raw
 costs=collections.defaultdict(set);serial=0
 def protect_list(f):
  # Подготовка и наблюдение списка включают дочернее рисование и оба аппаратных переключения банков.
  m=f.memory;prepare_original_draw_list(m,pointers,serial)
  before=snapshot_draw_protection(m,protected);m.protected=protected;m.watch=True
  return before
 def check_list(f,before):
  m=f.memory;m.watch=False
  assert not m.protected_writes and snapshot_draw_protection(m,protected)==before
  counts['original_draw_list_preserved']+=1
 def trace_modes(f):
  nonlocal serial
  r=f.sim.registers;r[15]=(serial*73+19)&255;serial+=1
  traces={key:FrameRefreshTrace(rows,r[15]) for key,rows in groups.items()};original_step=f.sim.run
  def step():
   pc=r[PC];kind='sale' if 0x7A24<=pc<0x7A55 else 'purchase' if 0x7A64<=pc<0x7A82 else None
   if kind:traces[kind].before(f.memory,pc,r[15])
   result=original_step()
   if kind:traces[kind].after(r[15])
   return result
  f.sim.run=step
  return traces
 # Проверка полного раннего RET C, все A и все F с установленным Carry сохраняются.
 for entry in (0x7A24,0x7A64):
  f=prepare();m=f.memory;s=f.sim;before=[bytes(b) for b in m.banks]
  for af in range(1,65536,2):
   s.registers[:]=f.initial;r=s.registers;r[:2]=[af>>8,af&255];seed=(af>>8)^(af&255);r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;wanted=r.copy()
   assert m[entry]==0xD8
   s.run(start=entry,stop=0x3FFF)
   wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(seed&128)|((seed+1)&127)
   assert all(r[index]==value for index,value in enumerate(wanted) if index!=25)
   assert r[:2]==[af>>8,af&255] and r[2:12]==f.initial[2:12] and r[16:24]==f.initial[16:24] and r[SP]==0x8000;counts['carry_guard_returns']+=1
  assert [bytes(b) for b in m.banks]==before and not f.trace.writes
 # Проверка всех селекторов и всех байтов собственного типа, остановка перед рисованием контуров.
 f=prepare();m=f.memory;s=f.sim
 for selector in range(256):
  for owned in range(256):
   m.out7ffd(0x10);m[0x6306]=0x10;m[0x6906]=selector;m[0x9849]=owned if selector==0 else owned^255;m[0x984A]=owned if selector!=0 else owned^255;m.banks[4][0x2146]=0xA7;m[0x68EB]=0xA5;m[0x79DD]=0x5A;put(m,0x7FFE,(255,63));s.registers[:]=f.initial;r=s.registers;r[1]&=254;r[4:6]=[0,28];f.trace.writes.clear();s.run(start=0x7A24,stop=0xA806)
   assert tuple(r[4:8])==((0,28,0,29) if owned!=255 else (0,29,0,28))
   assert tuple(r[:2])==((1,inc_flags(owned)) if owned!=255 else (0,0x44)) and m[0x79DD]==int(owned!=255)
   assert m[0x68EB]==1 and m.banks[4][0x2146]==0 and m.o7ffd==0x10 and r[SP]==0x7FFE and f.trace.writes==[(0x7FFD,0x14),(0x7FFD,0x10)];counts['all_selector_owned_pairs_before_contour']+=1
 # Проверка полного слова нового индекса покупки до обращения к FInterfaceItem, неверные индексы дальше не запускаются.
 for new_index in range(65536):
  m.out7ffd(0x10);m[0x6306]=0x10;m.banks[4][0x2146]=0xA7;m[0x68EB]=0xA5;m[0x79DD]=0x5A;put(m,0x7FFE,(255,63));s.registers[:]=f.initial;r=s.registers;r[1]&=254;r[4:6]=[new_index>>8,new_index&255];f.trace.writes.clear();s.run(start=0x7A64,stop=0xA806)
  assert tuple(r[4:8])==(new_index>>8,new_index&255,0,28) and r[:2]==[0,0x44] and m[0x79DD]==0 and m[0x68EB]==1 and m.banks[4][0x2146]==0;counts['all_new_purchase_words_before_contour']+=1
 # Проверка полного переключения рамок, обоих экранных битов, нулевого и ненулевого селектора и FF.
 for entry in (0x7A24,0x7A64):
  for page in (0x10,0x18):
   for selector in (0,1,2,255):
    for owned in (0,3,255):
     for flags in (0,1,0xFE,0xFF):
      f=prepare(page,watch=True);m=f.memory;r=f.sim.registers;r[1]&=254;r[4:6]=[0,28 if entry==0x7A24 else 29];m[0x6906]=selector;m[0x9849]=owned if selector==0 else owned^255;m[0x984A]=owned if selector!=0 else owned^255
      p28=0xF0FD+16*28;p29=0xF0FD+16*29;m[p28+4]=flags;m[p29+4]=flags^0xAA;before4=bytearray(m.banks[4]);before4[0x2146]=0;f.trace.writes.clear();before_list=protect_list(f);traces=trace_modes(f);f.run(entry);check_list(f,before_list)
      pair=(traces['sale'].m1,traces['purchase'].m1)
      wanted_pair=(18+int(selector!=0),4) if entry==0x7A24 and owned==255 else (22+int(selector!=0),0) if entry==0x7A24 else (0,13)
      assert pair==wanted_pair;costs['full'].add(pair)
      sale=entry==0x7A24 and owned!=255;new=28 if sale else 29;old=29 if sale else 28
      assert r[4:8]==[0,new,0,new] and r[0]==0xC3 and r[2:4]==f.initial[2:4] and r[8:12]==f.initial[8:12] and r[18:23]==f.initial[18:23]
      assert m[0x79DD]==int(sale) and m[0x68EB]==1 and bytes(m.banks[4])==bytes(before4) and m[0x9B16]==0
      oldflags=(flags^0xAA) if old==29 else flags;newflags=flags if new==28 else flags^0xAA
      assert m[0xF0FD+16*old+4]==oldflags&254 and m[0xF0FD+16*new+4]==newflags|1
      assert m.o7ffd==m[0x6306]==page and f.wakes==0 and f.trace.writes==[(0x7FFD,(page&0xF8)|0x14),(0x7FFD,page)];counts['full_two_contour_calls']+=1
 # Проверка общего входа покупки, он обходит Carry и не сбрасывает строку либо запрос перерисовки.
 for page in (0x10,0x18):
  for flags in (0,1,0x40,0xFF):
   f=prepare(page,watch=True);m=f.memory;r=f.sim.registers;r[1]=flags;r[4:6]=[0,29];before_list=protect_list(f);traces=trace_modes(f);f.run(0x7A78);check_list(f,before_list);assert traces['sale'].m1==0 and traces['purchase'].m1==4;costs['apply'].add((0,4))
   assert m[0x79DD]==0 and m[0x68EB]==0xA5 and m.banks[4][0x2146]==0xA7 and r[4:8]==[0,29,0,29] and not f.trace.writes;counts['shared_purchase_entry_without_reset']+=1
 # Проверка двух исходных кнопочных JP-обёрток сравнением с тем же реальным DrawCenteredItem.
 for entry,index in ((0x7A55,28),(0x7A82,29)):
  for flags in (0,1,0xFE,0xFF):
   outcomes=[];button_R=[]
   for start in (entry,centered):
    f=prepare();m=f.memory;r=f.sim.registers;m[0xF0FD+16*index+4]=flags
    if start==centered:r[6:8]=[0,index]
    r[15]=flags;f.run(start);button_R.append(r[15]);outcomes.append(([value for index,value in enumerate(r) if index not in (15,25)],[bytes(b) for b in m.banks]))
   assert button_R[0]==(button_R[1]&128)|((button_R[1]+2)&127)
   assert outcomes[0]==outcomes[1];counts['mode_button_wrapper_equivalence']+=1
  f=prepare();m=f.memory;s=f.sim;m[entry]=0xC9;before=[bytes(b) for b in m.banks]
  for flags in range(256):
   s.registers[:]=f.initial;r=s.registers;r[1]=flags;r[15]=flags;r[14]=flags^0xA5;r[26]=flags&1;r[27]=flags%3;r[PC]=entry;wanted=r.copy()
   assert m[entry]==0xC9
   s.run();wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(flags&128)|((flags+1)&127)
   assert all(r[index]==value for index,value in enumerate(wanted) if index!=25)
   assert r[:12]==[f.initial[0],flags,*f.initial[2:12]] and r[16:24]==f.initial[16:24] and r[SP]==0x8000 and [bytes(b) for b in m.banks]==before;counts['disabled_mode_button_returns']+=1
 assert counts['original_draw_list_preserved']==200
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 assert sha256(disk).hexdigest()==manifest['sha256']
 for slot,source in ((4,station),(6,d3d)):
  entry=next(row for row in manifest['entries'] if row['slot']==slot)
  assert len(source)==entry['allocated_length']
  assert source==disk[entry['offset']:entry['offset']+entry['allocated_length']]
 preservation=dict(CPU_cases=200,full_entry_cases=192,shared_tail_cases=8,original_wrapper_count=46,
  protected_physical_bytes=len(protected),protected_absolute_addresses=sorted(protected_addresses),
  protected_write_attempts=0,observer_controls=watch_controls,
  original_wrapper_indices_handler_words_head_list_and_zero_tail_unchanged=True,
  complete_render_children_and_bank4_reset_executed=True,
  list_and_bound_indices_prepared_by_fixture=True,all_game_list_lifecycles_proved=False)
 report=dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
  original_disk_sha256=manifest['sha256'],station_sha256=sha256(station).hexdigest(),d3d_allocated_payload_sha256=sha256(d3d).hexdigest(),
  shared_protection_source_sha256=sha256((ROOT/'Tools/Disasm/Research/CheckEquipmentTradeMode.py').read_bytes()).hexdigest(),
  fixture_source_sha256=sha256((ROOT/'Tools/Disasm/Research/ProbeShipPreviewCallbacks.py').read_bytes()).hexdigest(),
  control_flow_sha256=sha256((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()).hexdigest(),
  draw_list_preservation=preservation,button_wrapper_relative_R_M1=2,disabled_button_RET_M1=1,disabled_button_all_R_and_context_except_time=True,button_full_context_except_R_and_time_equivalence=True,cases_by_path=dict(counts),all_selector_and_owned_bytes=True,all_carry_guard_af=True,all_new_purchase_indices_stopped_before_contour=True,
  original_bank_4_row_operand_only_reset=True,both_screen_bits_preserved=True,real_centered_frames_and_pointer=True,
  own_original_full_bytes_and_each_R_checked=True,own_M1_pairs_sale_purchase={key:[list(pair) for pair in sorted(value)] for key,value in costs.items()},carry_guard_all_R_and_full_registers_except_time=True,carry_guard_RET_M1=1,whole_centered_renderer_R_not_checked_here=True,partial_65536_pair_R_not_checked=True,shared_tail_does_not_reset_row_or_pending=True,independent_whole_contour_bitmap=False,irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/ModelTradeModeVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
