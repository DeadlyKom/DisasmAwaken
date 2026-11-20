"""Действие статуса, настоящий рисователь, сохранённый AF и физический синтетический возврат."""
import collections,json
from ProbeShipPreviewCallbacks import Fixture,ROOT,make_context,put
from CheckGlyphRenderer import and_flags
from skoolkit.simutils import SP,PC
from CheckPreviewFrame import FrameRefreshTrace
from CheckHelpNewsOpening import move


def main():
 station,_,base=make_context();counts=collections.Counter()
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 rows=[row for region in flow if region['name']=='Station' for row in region['instructions'] if 0x7F17<=row['address']<0x7F30]
 assert len(rows)==11
 for row in rows:
  raw=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(raw)]==raw
 own_costs=collections.defaultdict(set)
 # Проверка полного раннего Carry без геометрического вызова для каждого допустимого F и A.
 f=Fixture(base);m=f.memory;s=f.sim;before=[bytes(b) for b in m.banks]
 for flags in range(256):
  if not flags&1 or flags&64:continue
  for a in range(256):
   for start in (0x7F17,0x7F1A):
    s.registers[:]=f.initial;r=s.registers;r[:2]=[a,flags];seed=a^flags;r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;r[PC]=start;wanted=r.copy();proof=FrameRefreshTrace(rows,seed)
    while r[PC]!=0x3FFF:
     proof.before(m,r[PC],r[15]);s.run();proof.after(r[15])
    expected=3 if start==0x7F17 else 2;assert proof.m1==proof.steps==expected
    wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(seed&128)|((seed+expected)&127)
    assert all(r[index]==value for index,value in enumerate(wanted) if index!=25)
    own_costs['early_'+hex(start)].add(proof.m1)
    counts['early_both_entries_full_context']+=1
   assert r[:12]==[a,flags,*f.initial[2:12]] and r[16:24]==f.initial[16:24] and r[SP]==0x8000
   counts['early_carry_all_af_with_z_clear']+=1
 assert [bytes(b) for b in m.banks]==before and not f.trace.writes
 def execute(a,flags,last,alias=False,start=0x7F17):
  f=Fixture(base);m=f.memory;r=f.sim.registers;draw=0x5F00 if alias else 0x7F35;put(m,0x7F36,(0,0));put(m,0x5F00,(0xC9,0,0,0xC9));put(m,0x5F10,(0x21,63,0,0xC9))
  pointers=(0x5F10,draw) if last else (draw,0x5F10);put(m,0xF3DE,b''.join(p.to_bytes(2,'little') for p in pointers)+bytes((1,1)))
  put(m,0xF0FD,(0,0,32,5,0x80,0));m[0xCA20]=6;m[0x9E78]=0;m[0x984B]=0;put(m,0x984E,(0xE8,3));m[0x9850]=1;m[0x9851]=10
  r[:2]=[a,flags];r[4:6]=[0,0];r[6:8]=[draw>>8,draw&255];r[8:10]=[0xF0,0xFD];saved_flags=and_flags(a) if flags&64 else flags;saved=a*256+saved_flags;frames=[];calls=[]
  def observe(f,pc):
   if pc==0x7F1E:assert r[:2]==[a,saved_flags]
   if pc==0x7F1F:
    assert r[SP]==0x7FFC and bytes(m[0x7FFC:0x8000])==saved.to_bytes(2,'little')+bytes((255,63));frames.append('saved')
   if pc==draw:
    assert not last and r[SP]==0x7FFA and bytes(m[0x7FFA:0x8000])==bytes((0x30,0x7F))+saved.to_bytes(2,'little')+bytes((255,63));frames.append('draw')
   if pc in (0x7F30,0x7F33):calls.append(pc)
  # Проверка полного физического хвоста по независимой модели единственного MoveItemToTail без активного callback.
  assert bytes(m[0x9CA6:0x9CA8])==bytes((0xDE,0xF3))
  expected_list,_=move(bytearray(m[0xF3DE:0xF5DE]),{draw:0,0x5F10:63},draw,0);screen=bytes(m[0x4000:0x5B00])
  r[15]=a;proof=FrameRefreshTrace(rows,a);original_step=f.sim.run
  def step():
   own=r[PC] in proof.instructions
   if own:proof.before(m,r[PC],r[15])
   result=original_step()
   if own:proof.after(r[15])
   return result
  f.sim.run=step;f.run(start,observe)
  expected=(7 if last else 11)-int(start==0x7F1A);assert proof.m1==proof.steps==expected
  own_costs[('last_' if last else 'draw_')+hex(start)].add(proof.m1)
  assert bytes(m[0xF3DE:0xF5DE])==expected_list
  if last:assert bytes(m[0x4000:0x5B00])==screen
  assert r[:2]==[a,saved_flags] and frames==(['saved'] if last else ['saved','draw'])
  assert calls==([0x7F33] if last else [0x7F30,0x7F33]) and r[SP]==0x8000 and f.wakes==0
  if last:assert r[4:8]==[0,0,draw>>8,draw&255]
  else:assert m[0x9B16]==0
  counts['full_action']+=1;counts['synthetic_draw_frames']+=not last;counts['actual_status_draws']+=not last and not alias;counts['ret_alias_draws']+=not last and alias
 # Проверка всех A, исходного Z и двух маршрутов списка с настоящим рисователем.
 for a in range(256):
  for flags in (0,0x20,0x40,0x60):
   for last in (False,True):
    for start in (0x7F17,0x7F1A):execute(a,flags,last,start=start)
 # Проверка сохранения существующего адреса C9-алиаса с тем же индексом.
 for a in (0,1,2,127,128,255):
  for flags in (0,0x20,0x40,0x60):
   for last in (False,True):
    for start in (0x7F17,0x7F1A):execute(a,flags,last,True,start=start)
 report=dict(passed=True,own_original_full_bytes_each_R_checked=True,own_M1_by_path={key:sorted(value) for key,value in own_costs.items()},early_all_R_full_context_except_time=True,both_public_entries_checked=True,whole_physical_512_byte_list_compared=True,no_bitmap_change_when_last=True,whole_geometry_callback_draw_and_return_tail_R_not_checked=True,cases_by_path=dict(counts),all_input_a_bytes=True,z_selects_geometry_independently_of_a=True,
  saved_af_exact_after_geometry=True,physical_action_draw_and_return_frames=True,real_status_draw_and_pointer_helpers=True,
  existing_ret_alias_kept_by_key_lookup=True,active_callback_fixture_is_empty=True,independent_whole_status_bitmap=False,
  irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/StatusPanelActionVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
