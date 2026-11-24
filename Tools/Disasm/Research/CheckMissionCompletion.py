"""Полный DrawMissionConditions, выдача награды и единственная вложенная перерисовка без IRQ."""
from pathlib import Path
import hashlib,json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import get_registers,H,L,PC,SP
from CheckRowHighlight import make_context
from CheckScreenUpdate import PortTrace,put
from CheckActionParameterActivation import RecordedBanks
from ReferenceControlsPointRespawn import refresh
from CheckEquipmentTradeMode import (ProtectedDrawMemory,draw_list_protection,
 snapshot_draw_protection,prepare_original_draw_list)


def check_disabled(banks,initial):
 memory=RecordedBanks(banks=[list(b) for b in banks],out7ffd=0x10);memory[0xAA85]=0xC9;put(memory,0x7FFE,[255,63])
 sim=Simulator(memory);trace=PortTrace(sim);sim.set_tracer(trace);snapshot=[bytes(b) for b in memory.banks]
 for af in range(65536):
  sim.registers[:]=initial;r=sim.registers;r[0],r[1]=af>>8,af&255;r[14]=af>>8;r[15]=af&255;r[26]=(af>>8)&1;r[27]=af%3
  before=r.copy();memory.writes=[];memory.recording=True;sim.run(start=0xAA85,stop=0x3FFF);memory.recording=False
  assert all(r[i]==before[i] for i in (*range(12),14,*range(16,24),26,27))
  assert r[SP]==0x8000 and r[15]==refresh(before[15],1) and not memory.writes and not trace.writes
 assert [bytes(b) for b in memory.banks]==snapshot
 return dict(cases=65536,all_af_words=True,exact_refresh_m1=1,ordinary_context_and_i_im_iff_preserved=True,
  both_iff_values_without_irq=True,no_cpu_memory_writes=True,all_banks_unchanged=True,no_out=True)


def main():
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'));station,_,banks=make_context();banks=[bytearray(b) for b in banks]
 entry=next(e for e in manifest['entries'] if e['slot']==5);lang=(ROOT/(entry['path']+'.sectors.bin')).read_bytes();banks[6][:len(lang)]=lang
 memory=ProtectedDrawMemory(banks=[b.copy() for b in banks],out7ffd=0x10);sim=Simulator(memory)
 pointers,protected_addresses,_=draw_list_protection(station)
 immutable_addresses=protected_addresses
 immutable={(5 if address<0x8000 else 2 if address<0xC000 else 0,address&0x3FFF) for address in immutable_addresses}
 pointer_to_key={pointer:key for key,pointer in enumerate(pointers)}
 list_profiles=[]
 def actual_list():
  keys=[]
  for index in range(47):
   pointer=memory[0xF3DE+2*index]+256*memory[0xF3DF+2*index]
   if pointer>>8==1:return keys
   assert pointer in pointer_to_key
   key=pointer_to_key[pointer]
   assert memory[pointer+1]+256*memory[pointer+2]==key
   keys.append(key)
  raise AssertionError('Не найден ограничитель списка исходных обёрток')
 initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5C,
  'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 cases=completed=wakeups=0;max_steps=0;branches={};results=[]
 # Проверка каждого отказа допуска и границ денежного переполнения в полном рисователе.
 fixtures=[('inactive',0,0,True,15,15,1000,500),('other_state',255,0,True,15,15,1000,500),
  ('wrong_first',1,0,False,15,15,1000,500),('already_completed',1,1,True,15,15,1000,500),
  ('too_little',1,0,True,14,15,1000,500)]
 for credits,reward in ((0,0),(0,65535),(65000,535),(65000,536),(65535,0),(65535,1),(1000,2000)):
  for quantity in (15,255):fixtures.append(('complete',1,0,True,quantity,15,credits,reward))
 fixtures=[(*fixture,width) for fixture in fixtures for width in (31,32)]
 for name,active,guard,same,quantity,required,credits,reward,width in fixtures:
  memory.banks=[b.copy() for b in banks];memory.memory=[None,memory.banks[5],memory.banks[2],None];memory.out7ffd(0x10)
  memory[0x6306]=0x10;memory[0x6548]=1;memory[0x9B16]=0x5A;put(memory,0x6307,[50,100])
  put(memory,0x8500,bytes([0x80,255])*128);put(memory,0x8600,bytes([0x33])*768)
  put(memory,0xF0FD,[0,0,width,5,0,0]);put(memory,0xF2ED,[6,10,11,4,0,4]);put(memory,0xF2FD,[3,5,26,18,0,4])
  put(memory,0x7F36,[0,0]);put(memory,0x6FC6,[31,0]);put(memory,0xAA86,[32,0])
  put(memory,0x983F,bytes([0x38,0x4B,0xF3,0x4A]));put(memory,0x98B0,bytes([0x38 if same else 0x39,0x4B,0xF3,0x4A]))
  memory[0x99A3]=active;memory[0x99A4]=guard;memory[0x9852]=quantity;memory[0x98BE]=required
  put(memory,0x984E,credits.to_bytes(2,'little'));put(memory,0x98BC,reward.to_bytes(2,'little'));put(memory,0x7FFE,[255,63])
  # Подготовка согласованного полного списка, все индексные слова связываются с исходными обёртками.
  rotation=cases%46;prepare_original_draw_list(memory,pointers,rotation)
  expected_order=list(range(rotation,46))+list(range(rotation));list_operations=[]
  before_immutable=snapshot_draw_protection(memory,immutable)
  memory.protected=immutable;memory.protected_writes=[];memory.watch=True
  sim.registers[:]=initial;r=sim.registers;r[PC]=0xAA85;trace=PortTrace(sim);sim.set_tracer(trace)
  entries=offers=scripts=halts=0;completion_states=[];script_return_ix=None;finish_script_ix=None
  for steps in range(700000):
   pc=r[PC]
   if pc==0x3FFF:break
   # Проверка предыдущего переноса перед следующей операцией, перемещение сообщения учитывается в порядке списка.
   if pc in (0xBE38,0xCB1C):
    assert memory.o7ffd&7==0 and actual_list()==expected_order
    key=r[4]*256+r[5]
    assert key in expected_order
    expected_order.remove(key)
    if pc==0xBE38:expected_order.append(key)
    list_operations.append(dict(PC=pc,key=key,operation='move_to_tail' if pc==0xBE38 else 'remove'))
   if pc==0xC089:
    assert memory[pc]==0x76;r[PC]+=1;halts+=1;continue
   if pc==0xAA85:entries+=1;completion_states.append((memory[0x99A3],memory[0x99A4]))
   if memory[pc]==0xCD and memory[(pc+1)&65535]==0x14 and memory[(pc+2)&65535]==0xAC:offers+=1
   if pc==0xC000 and memory.o7ffd&7==6:scripts+=1
   if pc==0xC0E7 and memory.o7ffd&7==6:finish_script_ix=r[8]*256+r[9]
   if pc==0xAB2D:script_return_ix=r[8]*256+r[9]
   sim.opcodes[memory[pc]]()
  else:raise AssertionError(('instruction_limit',name,hex(r[PC]),r[SP],memory.o7ffd,entries))
  memory.watch=False
  assert not memory.protected_writes and snapshot_draw_protection(memory,immutable)==before_immutable
  assert actual_list()==expected_order and len(expected_order)==len(set(expected_order))==46
  assert not list_operations
  list_profiles.append(dict(branch=name,status_width=width,credits=credits,reward=reward,
   initial_rotation=rotation,operations=list_operations,final_key_order=expected_order.copy(),
   immutable_write_attempts=len(memory.protected_writes)))
  success=name=='complete';expected_credits=65000 if credits+reward>65535 else credits+reward
  assert int.from_bytes(bytes(memory[0x984E:0x9850]),'little')==(expected_credits if success else credits),(name,credits,reward)
  assert memory[0x9852]==(quantity-required if success else quantity)
  assert (memory[0x99A3],memory[0x99A4])==((0,1) if success else (active,guard))
  assert (entries,offers,scripts)==((2,1,1) if success else (1,0,0)),(name,entries,offers,scripts,completion_states)
  assert r[10:12]==initial[10:12] and (success or r[8:10]==initial[8:10]) and r[SP]==0x8000 and memory.o7ffd==0x10 and memory[0x6306]==0x10
  if success:
   assert completion_states==[(1,0),(0,1)]
   assert script_return_ix is not None and finish_script_ix==script_return_ix==r[8]*256+r[9],(script_return_ix,finish_script_ix,r[8:10])
  branches[name]=branches.get(name,0)+1;completed+=success;cases+=1;wakeups+=halts;max_steps=max(max_steps,steps)
  results.append(dict(branch=name,status_width=width,credits=credits,reward=reward,final_credits=int.from_bytes(bytes(memory[0x984E:0x9850]),'little'),quantity=quantity,halt_wakeups=halts))
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
 for slot,data in ((4,station),(5,lang)):
  source_entry=next(row for row in manifest['entries'] if row['slot']==slot)
  assert data==disk[source_entry['offset']:source_entry['offset']+source_entry['allocated_length']]
 list_proof=dict(CPU_cases=len(list_profiles),completed_cases=completed,initial_original_keys=46,
  final_original_keys=46,immutable_physical_bytes=len(immutable),profiles=list_profiles,
  immutable_absolute_addresses=sorted(immutable_addresses),immutable_write_attempts=0,
  every_list_operation_entry_and_final_order_checked=True,
  full_LANG_reward_generator_and_recursive_draw_executed=True,
  all_UI_lifecycles_or_arbitrary_interrupt_schedules_proved=False)
 report=dict(passed=True,producer_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
  original_disk_sha256=manifest['sha256'],station_sha256=hashlib.sha256(station).hexdigest(),
  language_allocated_payload_sha256=hashlib.sha256(lang).hexdigest(),
  shared_protection_source_sha256=hashlib.sha256((ROOT/'Tools/Disasm/Research/CheckEquipmentTradeMode.py').read_bytes()).hexdigest(),
  control_flow_sha256=hashlib.sha256((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()).hexdigest(),
  full_draw_list_completion_verification=list_proof,disabled_entry=check_disabled(banks,initial),final_ix_matches_real_finish_script=True,cases=cases,completed=completed,branches=branches,max_instructions=max_steps,
  halt_fixture_wakeups=wakeups,recursive_draw_count_on_completion=2,results=results,
  method='complete_original_DrawMissionConditions_caption_printing_system_name_script_reward_offer_and_recursive_redraw',
  model_rom_sha256=hashlib.sha256(bytes(memory.roms[1])).hexdigest(),emulator_rom_match_verified=False,
  calls_stubbed=False,irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/MissionCompletionVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps({k:v for k,v in report.items() if k!='results'},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
