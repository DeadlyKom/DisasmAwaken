"""Полный обработчик подтверждения модели, настоящий LANG и завершение интерфейсного цикла."""
import collections,json
from hashlib import sha256
from pathlib import Path
from ProbeShipPreviewCallbacks import Fixture,ROOT,make_context,payload,put
from skoolkit.pagingtracer import SliceableMemory
from CheckEquipmentTradeMode import (ProtectedDrawMemory,draw_list_protection,
 snapshot_draw_protection,prepare_original_draw_list)
from skoolkit.simutils import PC,SP
from CheckPreviewFrame import FrameRefreshTrace
from CheckWeightedLoad import reference as load_reference


def prepare(base,row=0,owned_mode=0,selector=0,page=0x10,owned=255,credits=65535,*,watch=False):
 f=Fixture(base,page=page,memory_type=ProtectedDrawMemory if watch else SliceableMemory);m=f.memory;r=f.sim.registers
 for address,value in ((0x67E1,25),(0x7A16,30),(0x6878,26),(0x6946,27),(0x7A56,28),(0x7A83,29),(0x7F36,0),(0x6E8B,24)):
  put(m,address,value.to_bytes(2,'little'))
 m[0x67D7]=row;m[0x79DD]=owned_mode;m[0x6906]=selector;m[0x9849]=owned;m[0x984A]=255;m[0x9851]=255;m[0x9E78]=0xA7
 m.banks[4][0x2148]=0;put(m,0x984E,credits.to_bytes(2,'little'));put(m,0x9852,bytes(60));put(m,0x988E,bytes(52));put(m,0x98F6,bytes(14))
 record=0xF0FD;put(m,record,(0,0,32,5,0,m[record+5]));m[0x993D]=0x80
 pointers=(0x67E0,0x7A15,0x6877,0x6945,0x7A55,0x7A82,0x7F35)
 put(m,0xF3DE,b''.join(p.to_bytes(2,'little') for p in pointers)+bytes((1,1)))
 return f


def check_selected_key_after_trade_callback(station,base):
 pointers,protected_addresses,_=draw_list_protection(station)
 immutable_addresses=protected_addresses-set(range(0xF3DE,0xF4B8))
 immutable={(5 if address<0x8000 else 2 if address<0xC000 else 0,address&0x3FFF) for address in immutable_addresses}
 profiles=[]
 for row in (0,255):
  f=prepare(base,row=row,owned_mode=0,selector=0,owned=255,credits=65535,watch=True)
  m=f.memory;r=f.sim.registers;prepare_original_draw_list(m,pointers,0)
  # Подготовка согласованного активного ключа 30, его обёртка уже перенесена в конец списка.
  initial_order=[key for key in range(46) if key!=30]+[30]
  put(m,0xF3DE,b''.join(pointers[key].to_bytes(2,'little') for key in initial_order)+b'\x01\x01')
  active_record=0xF0FD+30*16
  put(m,active_record,bytes(m[active_record+8:active_record+12]));m[active_record+4]|=1
  m[0x9E78]=255;put(m,0x9E7E,(30,0));put(m,0x9E8B,(0xC7,0x79))
  # Воспроизведение HL=EventHandler+3 и выбранного DE=25, без подмены настоящего callback.
  selected_record=0xF0FD+25*16
  event=m[selected_record+6]+256*m[selected_record+7];action=event+3
  assert (event,action,pointers[25])==(0x6771,0x6774,0x67E0)
  r[:2]=[0,0x44];r[4:8]=[0,25,action>>8,action&255]
  r[8:10]=[selected_record>>8,selected_record&255];m[0xCA20]=m[selected_record+4];r[PC]=action
  before_immutable=snapshot_draw_protection(m,immutable);m.protected=immutable;m.watch=True
  def entries():
   result=[]
   for position in range(47):
    pointer=m[0xF3DE+2*position]+256*m[0xF3DF+2*position]
    if pointer>>8==1:return result
    result.append(dict(pointer=pointer,key=m[pointer+1]+256*m[pointer+2]))
   raise AssertionError('Нет ограничителя в проверяемом списке')
  before_move=None
  # Непрерывное исполнение до возврата второго MoveItemToTail, ошибочный последующий рисунок не запускается.
  for steps in range(300000):
   pc=r[PC]
   if pc==0xCBFE:
    current=entries();assert r[4:8]==[0,25,action>>8,action&255]
    before_move=dict(PC=pc,HL=r[6]*256+r[7],DE=r[4]*256+r[5],
     selected_key_present=any(item['key']==25 for item in current),entries=current)
   if pc==0xCC01:break
   if m[pc]==0x76:f.wake(pc)
   else:f.sim.run()
  else:raise AssertionError(('selected_callback_profile_limit',row,hex(r[PC])))
  m.watch=False;after=entries()
  assert before_move is not None and not m.protected_writes
  assert snapshot_draw_protection(m,immutable)==before_immutable
  assert m[0x9E78]==0 and r[SP]==0x7FF6 and not r[1]&0x40
  if row==0:
   assert len(before_move['entries'])==40 and not before_move['selected_key_present']
   assert len(after)==41 and after[-1]==dict(pointer=0x6774,key=0xCBEB)
   assert m[after[-1]['pointer']]==0xCD and r[6:8]==[0x67,0x74]
  else:
   assert len(before_move['entries'])==46 and before_move['selected_key_present']
   assert len(after)==46 and after[-1]==dict(pointer=0x67E0,key=25)
   assert m[after[-1]['pointer']]==0x21 and r[6:8]==[0x67,0xE0]
  profiles.append(dict(ShipsRow=row,initial_active_key=30,selected_key=25,
   original_EventHandler=event,dispatcher_HL=action,original_DrawHandler=pointers[25],
   before_root_MoveItemToTail=before_move,after_Move_entries=after,after_Move_AF=list(r[:2]),
   last_handler_leading_opcode=m[after[-1]['pointer']],
   last_handler_index_bytes_hex=bytes(m[after[-1]['pointer']+1:after[-1]['pointer']+3]).hex(),
   stop_PC=r[PC],stop_SP=r[SP],final_Active=m[0x9E78],model_IM2_wakeups=f.wakes,
   outer_model_iterations=steps,immutable_write_attempts=0))
 return dict(CPU_cases=2,profiles=profiles,original_callback_and_repaint_chain_executed=True,
  selected_key_can_be_removed_before_root_Move=True,spare_HL_can_be_appended_as_nonoriginal_wrapper=True,
  control_FF_keeps_selected_key_and_uses_original_wrapper=True,
  drawing_after_CC01_not_executed=True,actual_native_input_origin_of_prepared_state_proved=False,
  core_source_sha256=sha256((ROOT/'Source/Station/RepaintItemCore.asm').read_bytes()).hexdigest(),
  assumptions=['prepared coherent active key 30 and selected key 25, original bound 46-wrapper list',
   'original trade data, font and fixture geometry, controlled IM2 wakeup at ToggleItemFrame HALT'])


def main():
 station,_,base=make_context()
 for bank,slot in ((4,6),(6,5)):
  raw=payload(slot);base[bank][:len(raw)]=list(raw)
 counts=collections.Counter();events=collections.Counter();finals=set();calls_expected=(0xA49F,0x7F35,0xA496,0x6780)
 pointers,protected_addresses,protected=draw_list_protection(station)
 # Разрешены только прежние области сдвига списка, индексные слова и дальний хвост остаются защищёнными.
 shift_area=set(range(0xF3DE,0xF4B8))
 immutable_addresses=protected_addresses-shift_area
 immutable={(5 if address<0x8000 else 2 if address<0xC000 else 0,address&0x3FFF) for address in immutable_addresses}
 pointer_to_key={pointer:key for key,pointer in enumerate(pointers)}
 route_bytes=(ROOT/'Tools/Disasm/Reports/ActiveCallbackTargetsInspection.json').read_bytes()
 routes=json.loads(route_bytes)
 assert routes['passed'] and routes['producer_sha256']==sha256((ROOT/'Tools/Disasm/Research/InspectActiveCallbackTargets.py').read_bytes()).hexdigest()
 assert routes['control_flow_sha256']==sha256((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()).hexdigest()
 route=next(row for row in routes['callbacks'] if row['key']==30)
 assert route['callback']==0x79C7 and route['callback_owner']=='ConfirmShipModelTrade'
 list_profiles=[]
 def actual_list(m):
  keys=[]
  for position in range(47):
   pointer=m[0xF3DE+2*position]+256*m[0xF3DF+2*position]
   if pointer>>8==1:return keys
   assert pointer in pointer_to_key
   key=pointer_to_key[pointer]
   assert m[pointer+1]+256*m[pointer+2]==key
   keys.append(key)
  raise AssertionError('Нет ограничителя исходного списка из не более 46 обёрток')
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes());own_rows=[row for region in flow if region['name']=='Station' for row in region['instructions'] if 0x79C7<=row['address']<0x7A15]
 for row in own_rows:
  raw=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(raw)]==raw
 prepared_rows=[dict(row,hex=bytes.fromhex(row['hex'])[:1].hex()) if row['address']==0x79DC else row for row in own_rows]
 serial=0;seeds=set();costs=collections.defaultdict(set)
 def trace_own(f):
  nonlocal serial
  r=f.sim.registers;r[15]=(serial*73+19)&255;serial+=1;seeds.add(r[15]);trace=FrameRefreshTrace(prepared_rows,r[15]);original_step=f.sim.run
  def step():
   own=0x79C7<=r[PC]<0x7A15
   if own:trace.before(f.memory,r[PC],r[15])
   result=original_step()
   if own:trace.after(r[15])
   return result
  f.sim.run=step
  return trace
 # Проверка полного пути каждого корабля, обоих экранов, режимов и исходов недостатка денег.
 for mode in (0,1):
  for selector in (0,1):
   for row in range(7):
    for page in (0x10,0x18):
     for owned,credits in ((255,0),(255,65535),(0,65535),(1,1000)):
      f=prepare(base,row,mode,selector,page,owned,credits,watch=True);m=f.memory;r=f.sim.registers;calls=[];seen=[]
      # Подготовка фактического входного состояния callback после сброса активности в CloseActiveItem.
      m[0x9E78]=0;put(m,0x9E7E,(30,0));r[:2]=[0,0x44]
      rotation=counts['complete_action']%46;prepare_original_draw_list(m,pointers,rotation)
      expected_order=list(range(rotation,46))+list(range(rotation))
      before_immutable=snapshot_draw_protection(m,immutable);m.protected=immutable;m.watch=True
      list_operations=[]
      def observe(f,pc):
       if pc==0xC000 and m.o7ffd&7==6:
        assert own_trace.m1==21+int(mode!=0)+int(selector!=0);costs['before_lang'].add(own_trace.m1)
        seen.append(m[0x983A]);assert m.banks[4][0x2146]==row
       if pc in calls_expected:calls.append(pc)
       # Сверка каждой предыдущей операции перед следующим переносом или удалением, не только конечного множества.
       if pc in (0xBE38,0xCB1C):
        assert m.o7ffd&7==0 and actual_list(m)==expected_order
        assert m[0x9E78]==0
        key=r[4]*256+r[5]
        assert key in expected_order
        expected_order.remove(key)
        if pc==0xBE38:expected_order.append(key)
        list_operations.append(dict(PC=pc,key=key,operation='move_to_tail' if pc==0xBE38 else 'remove'))
      own_trace=trace_own(f);before=bytearray(m[0:65536]);event=1+int(mode!=0)+2*int(selector!=0)
      # Расчёт денежного и предметного результата по исходным таблицам, груз и активное оснащение фикстуры нулевые.
      weight=load_reference(before,0xC0DB)[0];price=lambda index:before[0x9803+5*index]+256*before[0x9804+5*index]
      wanted_owned=owned;wanted_credits=credits;wanted_capacity=before[0x9851]
      if event==1 and owned==255 and price(row)<=credits and before[0x9802+5*row]>=weight:
       wanted_owned=row;wanted_credits=credits-price(row);wanted_capacity=before[0x9802+5*row]
      elif event==2 and owned!=255:
       wanted_owned=255;wanted_credits=min(65535,credits+price(owned))
       if before[0x9806+5*owned]!=0:wanted_capacity=0
      f.run(0x79C7,observe)
      m.watch=False
      assert not m.protected_writes and snapshot_draw_protection(m,immutable)==before_immutable
      assert actual_list(m)==expected_order and len(expected_order)==40 and len(set(expected_order))==40
      assert [item['key'] for item in list_operations if item['operation']=='remove']==[25,30,26,27,28,29]
      list_profiles.append(dict(event=event,row=row,page=page,owned=owned,credits=credits,
       initial_rotation=rotation,operations=list_operations,final_key_order=expected_order.copy(),
       final_Active=m[0x9E78],immutable_write_attempts=len(m.protected_writes)))
      assert own_trace.m1==33+int(mode!=0)+int(selector!=0);costs['complete'].add(own_trace.m1)
      assert (m[0x9849],m[0x984E]+256*m[0x984F],m[0x9851])==(wanted_owned,wanted_credits,wanted_capacity)
      counts['independent_trade_state']+=1
      assert seen==[event] and tuple(calls)==calls_expected,(event,row,seen,calls)
      # Проверка реального списка по индексам рисователей после шести последовательных удалений.
      keys=[]
      for position in range(0,130,2):
       pointer=m[0xF3DE+position]+256*m[0xF3DF+position]
       if pointer>>8==1:break
       keys.append(m[pointer+1]+256*m[pointer+2])
      assert 0 in keys and not set(keys)&{25,26,27,28,29,30},keys
      assert m[0x9E78]==0 and m[0x9B16]==0 and m.o7ffd==m[0x6306]==0x10
      assert bytes(m[0x9A89:0x9A8B])==bytes((0x58,0x9A)) and r[0:2]==[0,0x44] and r[4:8]==[0,29,0x9A,0x58] and r[SP]==0x8000
      assert r[10:12]==f.initial[10:12] and f.wakes==0
      finals.add(tuple(r[2:4]));counts['complete_action']+=1;events[str(event)]+=1
 # Проверка всех байтов обоих переключателей до входа в настоящий LANG без вызова недопустимой записи.
 for field in ('mode','selector'):
  for value in range(256):
   mode=value if field=='mode' else 0;selector=value if field=='selector' else 0;f=prepare(base,3,mode,selector);m=f.memory;r=f.sim.registers;own_trace=trace_own(f);r[PC]=0x79C7
   for _ in range(100):
    if r[PC]==0xC000 and m.o7ffd&7==6:break
    f.sim.run()
   else:raise AssertionError(('event_entry_not_reached',field,value,hex(r[PC])))
   assert m[0x983A]==1+int(mode!=0)+2*int(selector!=0) and m.banks[4][0x2146]==3
   assert own_trace.m1==21+int(mode!=0)+int(selector!=0);costs['before_lang'].add(own_trace.m1)
   counts['all_mode_and_selector_bytes']+=1
 # Проверка раннего FF без единого банкового переключения и без изменений регистров кроме AF.
 for flags in range(256):
  f=prepare(base,row=255);m=f.memory;r=f.sim.registers;own_trace=trace_own(f);r[1]=flags;r[15]=flags;r[14]=flags^0xA5;r[26]=flags&1;r[27]=flags%3;wanted=r.copy()
  before=[bytes(b) for b in m.banks];f.trace.writes.clear();f.run(0x79C7)
  assert own_trace.steps==own_trace.m1==3;costs['ff'].add(3)
  wanted[:2]=[0,0x50|(flags&1)];wanted[15]=(flags&128)|((flags+3)&127);wanted[SP]=0x8000;wanted[PC]=0x3FFF
  assert all(r[index]==value for index,value in enumerate(wanted) if index!=25)
  assert r[0:2]==[0,0x50|(flags&1)] and r[2:12]==f.initial[2:12] and r[16:24]==f.initial[16:24]
  assert [bytes(b) for b in m.banks]==before and not f.trace.writes;counts['ff_return_all_flags']+=1
 assert len(list_profiles)==224
 selected_key_witness=check_selected_key_after_trade_callback(station,base)
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 assert sha256(disk).hexdigest()==manifest['sha256']
 list_proof=dict(CPU_cases=224,initial_original_keys=46,final_original_keys=40,
  removal_order=[25,30,26,27,28,29],profiles=list_profiles,
  immutable_physical_bytes=len(immutable),immutable_absolute_addresses=sorted(immutable_addresses),
  immutable_write_attempts=0,every_list_operation_entry_and_final_order_checked=True,
  callback_entry_Active=0,callback_entry_Index=30,callback_entry_AF=0x0044,
  Active_zero_before_every_observed_list_operation=True,
  original_activation_route=route,activation_route_report_sha256=sha256(route_bytes).hexdigest(),
  full_original_LANG_and_status_children_executed=True,
  actual_game_origin_of_full_list_proved=False,all_UI_lifecycles_proved=False)
 report=dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
  original_disk_sha256=manifest['sha256'],station_sha256=sha256(station).hexdigest(),
  shared_protection_source_sha256=sha256((ROOT/'Tools/Disasm/Research/CheckEquipmentTradeMode.py').read_bytes()).hexdigest(),
  fixture_source_sha256=sha256((ROOT/'Tools/Disasm/Research/ProbeShipPreviewCallbacks.py').read_bytes()).hexdigest(),
  control_flow_sha256=sha256((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()).hexdigest(),
  full_draw_list_close_verification=list_proof,cases_by_path=dict(counts),per_event=dict(events),final_bc_values=[list(v) for v in sorted(finals)],
  selected_key_after_trade_callback_witness=selected_key_witness,
  actual_original_lang=True,real_status_redraw_and_six_removals=True,independent_whole_status_bitmap=False,
  own_original_instructions=len(own_rows),own_M1={key:sorted(value) for key,value in costs.items()},own_full_bytes_except_mode_and_each_R_checked=True,initial_R_values=len(seeds),full_LANG_and_children_R_verified=False,ff_all_R_and_full_registers_except_time=True,all_mode_and_selector_bytes=True,ff_does_not_select_bank=True,irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/ShipTradeActionVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
