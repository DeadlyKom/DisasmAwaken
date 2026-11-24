"""Две кнопки режима оборудования, исходные подписи и оба пути Carry."""
import collections,json
from hashlib import sha256
from pathlib import Path
from ProbeShipPreviewCallbacks import Fixture,ROOT,make_context,put
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import SP,PC
from CheckPreviewFrame import FrameRefreshTrace


class ProtectedDrawMemory(SliceableMemory):
 def __init__(self,*args,**kwargs):
  self.protected=set();self.protected_writes=[];self.watch=False
  super().__init__(*args,**kwargs)
 def __setitem__(self,address,value):
  if self.watch and isinstance(address,int) and 0x4000<=address<=0xFFFF:
   bank=5 if 0x4000<=address<0x8000 else 2 if 0x8000<=address<0xC000 else self.o7ffd&7
   if (bank,address&0x3FFF) in self.protected:self.protected_writes.append((bank,address,value))
  super().__setitem__(address,value)


def draw_list_protection(station):
 pointers=[int.from_bytes(station[0x90FD+16*key+12:0x90FD+16*key+14],'little') for key in range(46)]
 assert len(set(pointers))==46
 protected_addresses=set(range(0xF3DE,0x10000))|{0x9CA6,0x9CA7}
 protected_addresses.update(pointer+offset for pointer in pointers for offset in (1,2))
 protected_addresses.update(0xF0FD+16*key+offset for key in range(46) for offset in (6,7,12,13))
 physical=lambda address:(5 if address<0x8000 else 2 if address<0xC000 else 0,address&0x3FFF)
 protected={physical(address) for address in protected_addresses}
 return pointers,protected_addresses,protected


def snapshot_draw_protection(m,protected):
 return {(bank,offset):m.banks[bank][offset] for bank,offset in protected}


def prepare_original_draw_list(m,pointers,rotation):
 # Подготовка исходных индексных слов и уникального списка в существующей StationState.DrawList.
 for key,pointer in enumerate(pointers):
  assert m[pointer]==0x21
  put(m,pointer+1,(key,0))
 rotation%=46;ordered=pointers[rotation:]+pointers[:rotation]
 put(m,0xF3DE,b''.join(pointer.to_bytes(2,'little') for pointer in ordered)+b'\x01\x01')


def check_draw_observer_controls(prepare,protected):
 # Проверка наблюдателя исходной командой LD (HL),A, запись прежнего значения также должна обнаруживаться.
 f=prepare(watch=True);m=f.memory;s=f.sim
 assert m[0x9EB3]==0x77
 target=0x9CA6;value=m[target];s.registers[0]=value;s.registers[6:8]=[target>>8,target&255]
 m.protected=protected;m.watch=True;s.run(start=0x9EB3,stop=0x9EB4);m.watch=False
 assert m.protected_writes==[(2,target,value)] and m[target]==value
 # Проверка физического банка, запись в банк 3 по F3DE не относится к списку банка 0.
 f=prepare(watch=True);m=f.memory;s=f.sim;original_list_byte=m.banks[0][0x33DE]
 m.out7ffd(0x13);value=m[0xF3DE]^0xFF;s.registers[0]=value;s.registers[6:8]=[0xF3,0xDE]
 m.protected=protected;m.watch=True;s.run(start=0x9EB3,stop=0x9EB4);m.watch=False
 assert not m.protected_writes and m.banks[3][0x33DE]==value and m.banks[0][0x33DE]==original_list_byte
 return dict(original_store_PC=0x9EB3,original_store_hex='77',same_value_write_detected=True,
  different_physical_bank_write_excluded=True,CPU_cases=2)


def main():
 station,_,base=make_context();counts=collections.Counter();roles=[]
 pointers,protected_addresses,protected=draw_list_protection(station)
 def prepare(page=0x10,*,watch=False):
  f=Fixture(base,page=page,memory_type=ProtectedDrawMemory if watch else SliceableMemory);m=f.memory
  put(m,0x7B26,(37,0));put(m,0x7B41,(36,0));m[0x71EC]=0xA5
  for key,x in ((36,1),(37,12)):
   p=0xF0FD+16*key;put(m,p,(x,1,9,4,0x26,m[p+5]))
  put(m,0xAED5,(0x68,0x48,0x26));return f
 watch_controls=check_draw_observer_controls(prepare,protected)
 f=prepare();m=f.memory
 # Проверка подписей через исходное правило SkipLfRecords, сначала пропускается LF перед первой записью.
 for key,word,expected in ((36,0x7B41,'Продажа'),(37,0x7B26,'Покупка')):
  record=0xF0FD+16*key;p=0xE4AA
  for _ in range(m[record+5]+1):
   while m[p]!=10:p+=1
   p+=1
  end=p
  while m[end]!=13:end+=1
  caption=bytes(m[p:end]).decode('cp866');assert caption==expected
  assert m[word-1]==0x21 and m[record+12]+256*m[record+13]==word-1
  roles.append(dict(index=key,caption=caption,wrapper=word-1))
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes());groups={}
 for entry,end in ((0x7B1A,0x7B25),(0x7B34,0x7B40)):
  groups[entry]=[row for region in flow if region['name']=='Station' for row in region['instructions'] if entry<=row['address']<end]
  assert len(groups[entry])==5
  for row in groups[entry]:
   raw=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(raw)]==raw
 def trace_selector(f,entry):
  r=f.sim.registers;trace=FrameRefreshTrace(groups[entry],r[15]);original_step=f.sim.run
  def step():
   own=r[PC] in trace.instructions
   if own:trace.before(f.memory,r[PC],r[15])
   result=original_step()
   if own:trace.after(r[15])
   return result
  f.sim.run=step
  return trace
 # Проверка всех AF с Carry, кроме R и обычного возврата контекст сохраняется.
 for entry in (0x7B1A,0x7B34):
  f=prepare();m=f.memory;s=f.sim;before=[bytes(b) for b in m.banks]
  for af in range(1,65536,2):
   s.registers[:]=f.initial;r=s.registers;r[:2]=[af>>8,af&255];seed=(af>>8)^(af&255);r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;wanted=r.copy()
   assert m[entry]==0xD8
   s.run(start=entry,stop=0x3FFF)
   wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(seed&128)|((seed+1)&127)
   assert all(r[index]==value for index,value in enumerate(wanted) if index!=25)
   assert r[:12]==[af>>8,af&255,*f.initial[2:12]] and r[16:24]==f.initial[16:24] and r[SP]==0x8000
   counts['carry_guard_af']+=1
  assert [bytes(b) for b in m.banks]==before and not f.trace.writes
 # Проверка всех слов нового индекса до доступа к записям, неверные адреса в рисователь не передаются.
 for entry,mode,old in ((0x7B1A,0,36),(0x7B34,1,37)):
  f=prepare();m=f.memory;s=f.sim
  for new in range(65536):
   put(m,0x7FFE,(255,63));m[0x71EC]=0xA5;s.registers[:]=f.initial;r=s.registers;r[1]&=254;r[4:6]=[new>>8,new&255]
   s.run(start=entry,stop=0xA806)
   assert r[4:8]==[new>>8,new&255,0,old] and m[0x71EC]==mode and r[0]==mode and r[1]==(0x44 if mode==0 else f.initial[1]&254)
   assert r[SP]==0x7FFE;counts['new_index_words_before_contour']+=1
 # Проверка реальных контуров и указателя, обе экранные страницы и все предыдущие значения режима.
 for entry,mode,new,old in ((0x7B1A,0,37,36),(0x7B34,1,36,37)):
  for page in (0x10,0x18):
   for previous in range(256):
    f=prepare(page,watch=True);m=f.memory;r=f.sim.registers;r[1]&=254;r[4:6]=[0,new];m[0x71EC]=previous
    # Подготовка всех исходных индексных слов и уникального списка из 46 обёрток в прежнем размещении.
    prepare_original_draw_list(m,pointers,previous)
    before_protected=snapshot_draw_protection(m,protected)
    po=0xF0FD+16*old;pn=0xF0FD+16*new;m[po+4]=previous;m[pn+4]=previous^0xAA;r[15]=previous;trace=trace_selector(f,entry)
    # Наблюдение включает дочерние рисователи, даже запись прежнего значения в защищённый байт считается обращением.
    m.protected=protected;m.watch=True
    f.run(entry)
    m.watch=False
    assert not m.protected_writes and snapshot_draw_protection(m,protected)==before_protected
    counts['full_original_draw_list_preserved']+=1
    assert trace.m1==trace.steps==5
    assert m[0x71EC]==mode and m[po+4]==previous&254 and m[pn+4]==(previous^0xAA)|1
    assert r[4:8]==[0,new,0,new] and r[0]==0xC3 and r[2:4]==f.initial[2:4] and r[8:12]==f.initial[8:12] and r[18:23]==f.initial[18:23]
    assert m.o7ffd==m[0x6306]==page and not f.trace.writes and f.wakes==0;counts['real_contour_calls']+=1
 # Проверка обёрток сравнением с тем же исходным рисователем, без независимого oracle bitmap.
 for wrapper,key in ((0x7B25,37),(0x7B40,36)):
  for flags in (0,1,0xFE,0xFF):
   states=[];button_R=[]
   for entry in (wrapper,0xC2DF):
    f=prepare();m=f.memory;r=f.sim.registers;m[0xF0FD+16*key+4]=flags
    if entry==0xC2DF:r[6:8]=[0,key]
    r[15]=flags;f.run(entry);button_R.append(r[15]);states.append(([value for index,value in enumerate(r) if index not in (15,25)],[bytes(b) for b in m.banks]))
   assert button_R[0]==(button_R[1]&128)|((button_R[1]+2)&127)
   assert states[0]==states[1];counts['wrapper_equivalence']+=1
  f=prepare();m=f.memory;s=f.sim;m[wrapper]=0xC9;before=[bytes(b) for b in m.banks]
  for flags in range(256):
   s.registers[:]=f.initial;r=s.registers;r[1]=flags;r[15]=flags;r[14]=flags^0xA5;r[26]=flags&1;r[27]=flags%3;r[PC]=wrapper;wanted=r.copy()
   assert m[wrapper]==0xC9
   s.run();wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(flags&128)|((flags+1)&127)
   assert all(r[index]==value for index,value in enumerate(wanted) if index!=25)
   assert r[:12]==[f.initial[0],flags,*f.initial[2:12]] and r[16:24]==f.initial[16:24] and r[SP]==0x8000
   counts['disabled_wrapper_flags']+=1
  assert [bytes(b) for b in m.banks]==before
 assert counts['full_original_draw_list_preserved']==1024
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 assert sha256((ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest()==manifest['sha256']
 original_entry=next(row for row in manifest['entries'] if row['slot']==4)
 original=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert station==original[original_entry['offset']:original_entry['offset']+original_entry['length']]
 preservation=dict(CPU_cases=1024,original_wrapper_count=46,list_rotation_count=46,
  protected_physical_bytes=len(protected),protected_absolute_addresses=sorted(protected_addresses),
  protected_write_attempts=0,draw_list_and_original_zero_tail_unchanged=True,
  original_wrapper_index_words_and_record_handler_words_unchanged=True,head_operand_unchanged=True,
  every_previous_mode_byte_and_both_screen_pages=True,complete_render_children_executed=True,
  observer_controls=watch_controls,
  list_and_bound_indices_prepared_by_fixture=True,all_game_list_lifecycles_proved=False)
 report=dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
  original_disk_sha256=manifest['sha256'],station_sha256=sha256(station).hexdigest(),
  fixture_source_sha256=sha256((ROOT/'Tools/Disasm/Research/ProbeShipPreviewCallbacks.py').read_bytes()).hexdigest(),
  control_flow_sha256=sha256((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()).hexdigest(),
  draw_list_preservation=preservation,selector_own_original_full_bytes_each_R_checked=True,selector_own_M1=5,carry_guard_RET_M1=1,carry_guard_all_R_full_context_except_time=True,whole_contour_R_not_checked_here=True,partial_new_index_R_not_checked=True,button_wrapper_relative_R_M1=2,disabled_button_RET_M1=1,disabled_button_all_R_and_context_except_time=True,button_full_context_except_R_and_time_equivalence=True,cases_by_path=dict(counts),physical_button_roles=roles,all_previous_mode_bytes=True,
  independent_whole_contour_bitmap=False,irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/EquipmentTradeModeVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
