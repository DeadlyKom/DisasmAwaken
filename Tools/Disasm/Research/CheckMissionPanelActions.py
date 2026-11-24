"""Создание предложения с настоящими рисователями и фильтр закрытия трёх панелей."""
import collections,hashlib,json
from pathlib import Path
from ProbeShipPreviewCallbacks import Fixture,ROOT,make_context,put
from skoolkit.pagingtracer import SliceableMemory
from CheckEquipmentTradeMode import (ProtectedDrawMemory,draw_list_protection,
 snapshot_draw_protection,prepare_original_draw_list)
from CheckShipModelActions import remove
from skoolkit.simutils import SP,PC
from CheckPreviewFrame import FrameRefreshTrace


def prepare(base,selector=0,page=0x10,*,watch=False):
 f=Fixture(base,page=page,memory_type=ProtectedDrawMemory if watch else SliceableMemory);m=f.memory;r=f.sim.registers
 for address,value in ((0x6FC6,31),(0xAA86,32),(0xAA50,33),(0x7F36,0)):
  put(m,address,value.to_bytes(2,'little'))
 for index,rect in ((31,(1,1,16,5)),(32,(1,7,24,12)),(33,(1,20,16,3)),(0,(0,0,32,5))):
  p=0xF0FD+16*index;put(m,p,(*rect,6 if index else 0,m[p+5]))
 put(m,0x983F,(0x38,0x4B,0xF3,0x4A,0));m[0x993D]=0x80;m[0x9E78]=0;m[0xCA20]=6;m[0x99A3]=0;m[0x99A4]=0
 put(m,0x984E,(0xE8,3));m[0x9850]=0;m[0x9851]=255;put(m,0xF3DE,(0xC5,0x6F,0x85,0xAA,0x4F,0xAA,1,1));r[0]=selector;r[4:6]=[0,33];r[6:8]=[0xAA,0x4F];p=0xF0FD+16*33;r[8:10]=[p>>8,p&255]
 return f


def main():
 station,_,base=make_context();counts=collections.Counter();rom_hash=None
 pointers,protected_addresses,protected=draw_list_protection(station)
 list_profiles=[]
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 refresh_rows=[row for region in flow if region['name']=='Station' for row in region['instructions'] if 0xAA3D<=row['address']<0xAA4F]
 assert len(refresh_rows)==6
 for row in refresh_rows:
  raw=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(raw)]==raw
 refresh_seeds=set();action_costs=collections.defaultdict(set);action_full_costs=set()
 action_rows=[row for region in flow if region['name']=='Station' for row in region['instructions'] if 0xAA58<=row['address']<0xAA82]
 for row in action_rows:
  raw=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(raw)]==raw
 # Проверка полного обновления и его совпадения с отдельно исполненным генератором предложения.
 for seed in range(0,256,17):
  for active in (0,1,2,255):
   for page in (0x10,0x18):
    f=prepare(base,page=page,watch=True);m=f.memory;r=f.sim.registers;m[0x99A3]=active;m[0xA8AF]=seed;put(m,0x98B4,bytes((0xA7,))*8)
    # Подготовка полного набора исходных обёрток и снимка защищённых слов до генератора и рисунка.
    rotation=counts['complete_offer_and_panels']%46;prepare_original_draw_list(m,pointers,rotation)
    before_protected=snapshot_draw_protection(m,protected)
    g=prepare(base,page=page);g.memory[0x99A3]=active;g.memory[0xA8AF]=seed;put(g.memory,0x98B4,bytes((0xA7,))*8);g.run(0xAC14)
    expected=bytes(g.memory[0x98B0:0x98C0]);calls=[]
    if active==1:assert expected[2:4]!=bytes((0xF3,0x4A))
    def observe(f,pc):
     if pc in (0xAC14,0xA49F,0x6FC5,0xAA85,0x7F35,0xA496):calls.append(pc)
    r[15]=(counts['complete_offer_and_panels']*73+19)&255;refresh_seeds.add(r[15]);proof=FrameRefreshTrace(refresh_rows,r[15]);original_step=f.sim.run
    def step():
     own=r[PC] in proof.instructions
     if own:proof.before(m,r[PC],r[15])
     result=original_step()
     if own:proof.after(r[15])
     return result
    f.sim.run=step;m.protected=protected;m.watch=True;f.run(0xAA3D,observe);m.watch=False
    assert not m.protected_writes and snapshot_draw_protection(m,protected)==before_protected
    list_profiles.append(dict(seed=seed,ActiveCode=active,initial_page=page,initial_rotation=rotation,
     IM2_wakeups=f.wakes,protected_write_attempts=len(m.protected_writes)))
    assert proof.m1==proof.steps==6
    assert calls[-5:]==[0xA49F,0x6FC5,0xAA85,0x7F35,0xA496] and calls[:-5] and set(calls[:-5])=={0xAC14},calls
    assert bytes(m[0x98B0:0x98C0])==expected and bytes(m[0xA8AF:0xA8B2])==bytes(g.memory[0xA8AF:0xA8B2])
    assert m[0x99A3]==active and m[0x99A4]==0 and bytes(m[0x984E:0x9850])==bytes((0xE8,3))
    assert m[0x6F54]==255 and m[0x9B16]==0 and m.o7ffd==m[0x6306]==0x10 and r[SP]==0x8000 and r[10:12]==f.initial[10:12]
    assert f.wakes==2;counts['complete_offer_and_panels']+=1;counts['real_caption_im2']+=f.wakes
    rom_hash=hashlib.sha256(bytes(m.roms[1])).hexdigest()
 # Проверка всех селекторов, совпадения строк закрытия, callback и физического 128-байтового сдвига.
 keys={0x6FC5:31,0xAA85:32,0xAA4F:33}
 for selector in range(256):
  for same in (False,True):
   f=prepare(base,selector);m=f.memory;r=f.sim.registers;put(m,0x6307,(50,3 if same else 80));m[0xAEC7]=3;put(m,0x9A89,(0x20,0x5F));states=[]
   def observe(f,pc):
    if pc==0xAA5B:states.append(bytes(m[0xF3DE:0xF5DE]))
   r[15]=selector;proof=FrameRefreshTrace(action_rows,selector);original_step=f.sim.run;whole=0
   def step():
    nonlocal whole
    pc=r[PC];own=pc in proof.instructions
    if own:proof.before(m,pc,r[15])
    opcode=m[pc];increment=2 if opcode in (0xCB,0xED,0xDD,0xFD) else 1
    assert not (opcode==0xED and m[pc+1] in (0x4F,0x5F))
    previous_r=r[15];result=original_step();whole+=increment
    assert r[15]==(previous_r&128)|((previous_r+increment)&127)
    if own:proof.after(r[15])
    return result
   f.sim.run=step;f.run(0xAA58,observe);assert len(states)==1
   path='carry' if selector>=128 else 'selector_one' if selector==1 else 'close' if same else 'different_row'
   assert proof.m1=={'carry':2,'selector_one':5,'different_row':7,'close':17}[path]
   assert r[15]==(selector&128)|((selector+whole)&127)
   action_costs[path].add(proof.m1);action_full_costs.add(whole)
   closed=selector<128 and selector!=1 and same
   if closed:
    wanted,flags,_=remove(states[0],keys,[33,31,32,33],0)
    assert bytes(m[0xF3DE:0xF5DE])==bytes(wanted) and bytes(m[0x9A89:0x9A8B])==bytes((0x58,0x9A))
    assert r[6:8]==[0x9A,0x58] and r[4:6]==[0,33];counts['close_group']+=1
   else:
    assert bytes(m[0xF3DE:0xF5DE])==states[0] and bytes(m[0x9A89:0x9A8B])==bytes((0x20,0x5F))
    counts['selector_or_row_no_close']+=1
   assert f.wakes==0 and m[0x99A3]==0 and r[SP]==0x8000
 # Проверка всех AF с Carry на границе после общего префикса, RET C сохраняет контекст кроме R и обычного возврата.
 f=prepare(base);m=f.memory;r=f.sim.registers;before=[bytes(bank) for bank in m.banks];guard_cases=0
 for af in range(1,65536,2):
  r[:]=f.initial;r[0:2]=[af>>8,af&255];seed=(af>>8)^(af&255);r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;r[PC]=0xAA5B;wanted=r.copy()
  assert m[r[PC]]==0xD8
  f.sim.run();wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(seed&128)|((seed+1)&127)
  assert all(r[index]==value for index,value in enumerate(wanted) if index!=25)
  guard_cases+=1
 assert [bytes(bank) for bank in m.banks]==before
 assert len(list_profiles)==128 and sum(row['IM2_wakeups'] for row in list_profiles)==256
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
 entry=next(row for row in manifest['entries'] if row['slot']==4)
 assert station==disk[entry['offset']:entry['offset']+entry['length']]
 preservation=dict(CPU_cases=128,original_wrapper_count=46,protected_physical_bytes=len(protected),
  protected_absolute_addresses=sorted(protected_addresses),profiles=list_profiles,
  protected_write_attempts=0,model_IM2_wakeups=256,
  original_wrapper_indices_handler_words_head_list_and_zero_tail_unchanged=True,
  no_mission_completion_path=True,list_and_bound_indices_prepared_by_fixture=True,
  arbitrary_IRQ_schedules_and_all_UI_lifecycles_proved=False)
 report=dict(passed=True,producer_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
  original_disk_sha256=manifest['sha256'],station_sha256=hashlib.sha256(station).hexdigest(),
  shared_protection_source_sha256=hashlib.sha256((ROOT/'Tools/Disasm/Research/CheckEquipmentTradeMode.py').read_bytes()).hexdigest(),
  fixture_source_sha256=hashlib.sha256((ROOT/'Tools/Disasm/Research/ProbeShipPreviewCallbacks.py').read_bytes()).hexdigest(),
  control_flow_sha256=hashlib.sha256((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()).hexdigest(),
  refresh_draw_list_preservation=preservation,post_prefix_carry_all_AF_full_context_except_time_and_RAM_cases=guard_cases,action_own_original_full_bytes_each_R_checked=True,action_own_M1_by_path={key:sorted(value) for key,value in action_costs.items()},action_whole_execution_each_R_checked_without_IRQ=True,action_full_M1_min=min(action_full_costs),action_full_M1_max=max(action_full_costs),action_initial_R_values=256,refresh_own_original_full_bytes_each_R_checked=True,refresh_own_M1=6,refresh_initial_R_values=len(refresh_seeds),whole_generator_draw_and_ISR_R_not_checked=True,cases_by_path=dict(counts),generator_checked_by_existing_independent_mission_offer_model=True,
  actual_generator_and_draws=True,full_offer_matches_separate_generator=True,all_selector_bytes=True,exact_close_order_and_physical_tails=True,
  native_rom_verified=False,model_rom_sha256=rom_hash,rom_only_read_as_data=True,independent_whole_redraw_bitmap=False,
  irq_only_at_caption_halt=True,music_disabled=True,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/MissionPanelActionsVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
