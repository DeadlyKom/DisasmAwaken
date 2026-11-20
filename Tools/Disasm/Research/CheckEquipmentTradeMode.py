"""Две кнопки режима оборудования, исходные подписи и оба пути Carry."""
import collections,json
from ProbeShipPreviewCallbacks import Fixture,ROOT,make_context,put
from skoolkit.simutils import SP,PC
from CheckPreviewFrame import FrameRefreshTrace


def main():
 station,_,base=make_context();counts=collections.Counter();roles=[]
 def prepare(page=0x10):
  f=Fixture(base,page=page);m=f.memory
  put(m,0x7B26,(37,0));put(m,0x7B41,(36,0));m[0x71EC]=0xA5
  for key,x in ((36,1),(37,12)):
   p=0xF0FD+16*key;put(m,p,(x,1,9,4,0x26,m[p+5]))
  put(m,0xAED5,(0x68,0x48,0x26));return f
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
    f=prepare(page);m=f.memory;r=f.sim.registers;r[1]&=254;r[4:6]=[0,new];m[0x71EC]=previous
    po=0xF0FD+16*old;pn=0xF0FD+16*new;m[po+4]=previous;m[pn+4]=previous^0xAA;r[15]=previous;trace=trace_selector(f,entry);f.run(entry)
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
 report=dict(passed=True,selector_own_original_full_bytes_each_R_checked=True,selector_own_M1=5,carry_guard_RET_M1=1,carry_guard_all_R_full_context_except_time=True,whole_contour_R_not_checked_here=True,partial_new_index_R_not_checked=True,button_wrapper_relative_R_M1=2,disabled_button_RET_M1=1,disabled_button_all_R_and_context_except_time=True,button_full_context_except_R_and_time_equivalence=True,cases_by_path=dict(counts),physical_button_roles=roles,all_previous_mode_bytes=True,
  independent_whole_contour_bitmap=False,irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/EquipmentTradeModeVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
