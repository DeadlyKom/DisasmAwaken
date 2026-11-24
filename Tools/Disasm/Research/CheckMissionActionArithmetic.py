"""Локальные арифметические участки миссии, без подмены полного игрового запуска."""
from pathlib import Path
import hashlib,json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,D,E,H,L,PC,SP
from CheckRowHighlight import make_context


def main():
 _,_,banks=make_context();memory=bytearray(65536)
 memory[0x4000:0x8000]=bytes(banks[5]);memory[0x8000:0xC000]=bytes(banks[2])
 sim=Simulator(memory);initial=get_registers({'SP':0x5FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,
  'AF':0x5A5C,'IX':0x2468,'IY':0x5C3A,'^AF':0x69CF,'^BC':0x58BE,'^DE':0x47AD,'^HL':0x369C},None,False)
 def execute(start,stops):
  r=sim.registers;r[PC]=start
  for _ in range(100):
   if r[PC] in stops:return r[PC]
   sim.opcodes[memory[r[PC]]]()
  raise AssertionError(('instruction_limit',hex(r[PC])))
 accepted=rejected=wrapped=cancel=penalty=0;examples=[]
 # Проверка всех пар используемого и требуемого тоннажа на границах вместимости.
 for used in range(256):
  for required in range(256):
   total=(used+required)&255
   for capacity in sorted({0,255,total,max(0,total-1),min(255,total+1)}):
    sim.registers[:]=initial;memory[0x99A3]=0xA5;memory[0x99A4]=0x5A
    memory[0x9850:0x9854]=bytes([used,capacity,255-used,0xC7]);memory[0x98BE:0x98C0]=bytes([required,0xB3])
    stop=execute(0x6ED6,{0x6F14,0x6F34,0x6F5D});ok=capacity>=total
    assert stop==(0x6F14 if ok else 0x6F34)
    assert memory[0x9850]==(total if ok else used)
    assert memory[0x9852]==((255-used+required)&255 if ok else 255-used)
    assert (memory[0x99A3],memory[0x99A4],memory[0x9853])==((1,0,10) if ok else (0xA5,0x5A,0xC7))
    assert sim.registers[SP]==initial[SP] and sim.registers[8:12]==initial[8:12] and sim.registers[16:24]==initial[16:24]
    accepted+=ok;rejected+=not ok;wrapped+=ok and used+required>255
 # Проверка всех сочетаний сохранённых H и D на четырёх границах младших байтов.
 for high_left in range(256):
  for high_right in range(256):
   for quantity,required in ((0,1),(1,1),(255,1),(0,255)):
    sim.registers[:]=initial;r=sim.registers;r[H]=high_left;r[D]=high_right
    memory[0x9852]=quantity;memory[0x98BE]=required;memory[0x99A3]=1
    execute(0x6F5D,{0x6F73});borrow=(high_left*256+quantity)<(high_right*256+required)
    expected=0 if borrow else (quantity-required)&255
    assert memory[0x9852]==expected and memory[0x99A3]==0
    assert r[SP]==initial[SP] and r[8:12]==initial[8:12] and r[16:24]==initial[16:24]
    if len(examples)<4 and expected!=max(0,quantity-required):
     examples.append(dict(H=high_left,D=high_right,quantity=quantity,required=required,result=expected))
    cancel+=1
 # Проверка всех денежных слов до вывода сообщения, без исполнения LANG и рисователей.
 for credits in range(65536):
  sim.registers[:]=initial;memory[0x984E:0x9850]=credits.to_bytes(2,'little')
  execute(0x6F85,{0x6F94})
  assert int.from_bytes(memory[0x984E:0x9850],'little')==max(0,credits-1000)
  penalty+=1
 report=dict(passed=True,accept_cases=accepted+rejected,accepted=accepted,rejected=rejected,
  accepted_wrapped_sums=wrapped,cancel_cases=cancel,penalty_cases=penalty,
  cancellation_differs_from_byte_saturation_examples=examples,
  method='original_instruction_slices_with_independent_wrapped_byte_and_full_word_oracles',
  script_executed=False,drawers_executed=False,irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/MissionActionArithmeticVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


def cargo_byte_pairs():
 # Сверка исходного TRD, извлечённого STATIONF и перенесённых команд модели.
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'))
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
 entry=next(row for row in manifest['entries'] if row['slot']==4)
 station,_,banks=make_context()
 assert station==disk[entry['offset']:entry['offset']+entry['allocated_length']]
 memory=bytearray(65536)
 memory[0x4000:0x8000]=bytes(banks[5]);memory[0x8000:0xC000]=bytes(banks[2])
 slices=[]
 for start,end in ((0x6ED6,0x6F14),(0x6F5D,0x6F73)):
  offset=start-0x6322+0x5CE;data=bytes(memory[start:end])
  assert data==station[offset:offset+end-start]
  slices.append(dict(start=start,end_exclusive=end,slot=4,file_offset=offset,hex=data.hex()))
 sim=Simulator(memory)
 initial=get_registers({'SP':0x5FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5C},None,False)
 def execute(start,stop):
  sim.registers[PC]=start
  for _ in range(100):
   if sim.registers[PC]==stop:return
   sim.opcodes[memory[sim.registers[PC]]]()
  raise AssertionError(('instruction_limit',hex(sim.registers[PC])))
 profiles=[]
 for mode in ('accept','cancel_equal_high','cancel_greater_high','cancel_lower_high'):
  counts=[0,0,0,0]
  # Проверка всех независимых пар сырого количества и байтового требования.
  for quantity in range(256):
   for required in range(256):
    sim.registers[:]=initial
    # Восстановление ActiveCode исключает перенос результата принятия в следующий случай.
    memory[0x99A3:0x99A5]=bytes([0xA5,0x5A])
    memory[0x9850:0x9854]=bytes([0,255,quantity,0xC7])
    memory[0x98BE:0x98C0]=bytes([required,0xB3])
    if mode=='accept':
     execute(0x6ED6,0x6F14);expected=(quantity+required)&255
     assert memory[0x99A3:0x99A5]==bytes([1,0])
     assert memory[0x9850:0x9852]==bytes([required,255]) and memory[0x9853]==10
    else:
     high_left=int(mode=='cancel_greater_high');high_right=int(mode=='cancel_lower_high')
     sim.registers[H]=high_left;sim.registers[D]=high_right
     execute(0x6F5D,0x6F73)
     # Расчёт независимого результата полного словного вычитания с насыщением при займе.
     expected=0 if 256*high_left+quantity<256*high_right+required else (quantity-required)&255
     assert memory[0x99A3:0x99A5]==bytes([0,0x5A])
     assert memory[0x9850:0x9852]==bytes([0,255]) and memory[0x9853]==0xC7
    actual=memory[0x9852]
    assert actual==expected,(mode,quantity,required,actual,expected)
    assert sim.registers[SP]==initial[SP]
    counts[2*(quantity>>7)+(actual>>7)]+=1
  profiles.append(dict(mode=mode,cases=65536,bit7_transitions=dict(zip(('0_to_0','0_to_1','1_to_0','1_to_1'),counts))))
 report=dict(passed=True,method='original_z80_mission_slices_all_independent_cargo_requirement_byte_pairs',
  cases=sum(row['cases'] for row in profiles),profiles=profiles,original_disk_sha256=manifest['sha256'],
  physical_slices=slices,active_code_reset_each_case=True,accept_used=0,accept_capacity=255,
  cancellation_high_profiles=[[0,0],[1,0],[0,1]],quantity_values=256,required_values=256,
  checked_outputs=['QuantityAndMark','ActiveCode','CompletionCode','UsedTonnage','Capacity','Price','SP'],
  full_register_context_checked=False,all_memory_writes_checked=False,
  script_executed=False,drawers_executed=False,irq_executed=False,native_execution=False,
  assembly_executed=False,all_full_game_entry_states_reachable_proved=False,cargo_bit7_gameplay_purpose_proved=False)
 (ROOT/'Tools/Disasm/Reports/MissionCargoBytePairsVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps({key:value for key,value in report.items() if key!='physical_slices'},ensure_ascii=False,indent=2))


def cargo_completion_byte_pairs():
 """Полный грузовой байт в допуске и списании при выполнении миссии.

 Документация: ../../../Docs/MissionAction.md#старший-разряд-при-выполнении-миссии
 """
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
 entries={row['slot']:row for row in manifest['entries']}
 _,_,banks=make_context()
 class Memory(list):
  recording=False
  def __getitem__(self,index):
   if self.recording and isinstance(index,int) and index in (0x9852,0x9853):self.reads.append(index)
   return super().__getitem__(index)
  def __setitem__(self,index,value):
   if self.recording:
    assert isinstance(index,int)
    self.writes.append((index,value))
   super().__setitem__(index,value)
 memory=Memory([0]*65536)
 memory[0x4000:0x8000]=banks[5];memory[0x8000:0xC000]=banks[2]
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 rows=[row for region in flow if region['name']=='Station' for row in region['instructions']
       if 0xAAFD<=row['address']<0xAB20]
 assert len(rows)==13
 for row in rows:
  raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
  assert raw==disk[offset:offset+len(raw)]==bytes(memory[row['address']:row['address']+len(raw)])
 sim=Simulator(memory)
 initial=get_registers({'SP':0x5FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,
  'AF':0x5A5C,'IX':0x2468,'IY':0x5C3A},None,False)
 transitions=[0,0,0,0];accepted=rejected=0;examples=[]
 # Проверка всех независимых байтов количества и требования, предшествующий допуск ключа задан условием.
 for quantity in range(256):
  for required in range(256):
   sim.registers[:]=initial;sim.registers[PC]=0xAAFD
   memory[0x9852:0x9854]=[quantity,0xC7]
   memory[0x98BC:0x98C0]=[0,0,required,0xB3]
   memory[0x984E:0x9850]=[0,0]
   memory.reads=[];memory.writes=[];memory.recording=True
   for _ in range(20):
    if sim.registers[PC] in (0xAB20,0xAB60):break
    sim.opcodes[memory[sim.registers[PC]]]()
   else:raise AssertionError('Локальный участок не достиг границы')
   memory.recording=False
   success=quantity>=required
   assert sim.registers[PC]==(0xAB20 if success else 0xAB60)
   expected=quantity-required if success else quantity
   assert memory[0x9852]==expected and memory[0x9853]==0xC7
   assert memory.writes==([(0x984E,0),(0x984F,0),(0x9852,expected)] if success else [])
   assert memory.reads==([0x9852,0x9852] if success else [0x9852])
   assert sim.registers[SP]==initial[SP]
   if success:
    accepted+=1;transitions[2*(quantity>>7)+(expected>>7)]+=1
    if (quantity,required) in ((128,1),(128,128),(255,127),(255,128)):
     examples.append(dict(quantity=quantity,required=required,result=expected))
   else:rejected+=1
 # Контроль наблюдателя, чтение соседнего Price и запись вне списка должны обнаруживаться.
 memory.recording=True;memory[0x9853];memory[0x9853]=0xC7;memory.recording=False
 assert memory.reads[-1]==0x9853 and memory.writes[-1]==(0x9853,0xC7)
 report=dict(passed=True,method='original_completion_compare_reward_and_subtraction_all_byte_pairs',
  original_disk_sha256=manifest['sha256'],original_instructions_checked=len(rows),
  cases=accepted+rejected,accepted=accepted,rejected=rejected,
  accepted_bit7_transitions=dict(zip(('0_to_0','0_to_1','1_to_0','1_to_1'),transitions)),
  examples=examples,all_CPU_writes_checked=True,cargo_quantity_reads_checked=True,
  price_not_read_or_written=True,observer_positive_control_passed=True,
  entry=0xAAFD,success_boundary=0xAB20,rejection_boundary=0xAB60,
  zero_money_and_reward=True,neighbor_MessageIndex=0xB3,neighbor_Price=0xC7,
  prior_active_mission_and_matching_key_assumed=True,full_register_context_checked=False,
  full_mission_entry_executed=False,script_executed=False,drawers_executed=False,
  irq_executed=False,native_execution=False,assembly_executed=False,
  cargo_bit7_global_gameplay_purpose_proved=False)
 (ROOT/'Tools/Disasm/Reports/MissionCompletionCargoBytePairsVerification.json').write_text(
  json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


def cancel_caller_keys():
 """От сравнения ключей до записи груза, без подстановки H и D на входе отмены."""
 reports=ROOT/'Tools/Disasm/Reports'
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
 entry=next(e for e in manifest['entries'] if e['slot']==4)
 payload=disk[entry['offset']:entry['offset']+entry['length']]
 _,_,banks=make_context()
 memory=bytearray(65536)
 memory[0x4000:0x8000]=bytes(banks[5]);memory[0x8000:0xC000]=bytes(banks[2])
 flow=json.loads((reports/'ControlFlow.json').read_bytes())
 code={r['address']:r for g in flow if g['name']=='Station' for r in g['instructions']}
 sim=Simulator(memory)
 original_current=payload[0x383F:0x3843]
 original_offer=payload[0x38B0:0x38B4]
 assert original_current.hex()=='384bf34a' and original_offer.hex()=='394b0600'
 assert payload[0x38BE]==15
 profiles=(('original_first_word_mismatch',original_current,original_offer),
  ('second_word_mismatch',original_offer[:2]+original_current[2:],original_offer),
  ('matching_words',original_offer,original_offer))
 results=[];original_example=None
 # Проверка всех количеств в пределах вместимости 100 и всех штатных требований генератора 1..31.
 for name,current,offer in profiles:
  counts=dict(cases=0,cancelled=0,bit7_created=0,quantity_cleared=0)
  for quantity in range(101):
   for required in range(1,32):
    memory[0x983F:0x9843]=current;memory[0x98B0:0x98B4]=offer
    memory[0x9850:0x9854]=bytes([quantity,100,quantity,0x0A])
    memory[0x98BE]=required;memory[0x99A3]=1
    sim.registers[:]=get_registers({'SP':0x7FFE,'HL':0x1234,'DE':0xABCD,'AF':0x5A01},None,False)
    sim.registers[PC]=0x6EB9;cancel_context=None
    for _ in range(40):
     pc=sim.registers[PC]
     if pc in (0x6F14,0x6F73):break
     instruction=code[pc];raw=bytes.fromhex(instruction['hex'])
     assert payload[instruction['offset']:instruction['offset']+len(raw)]==raw
     assert bytes(memory[pc:pc+len(raw)])==raw
     if pc==0x6F5D:cancel_context=[sim.registers[H],sim.registers[D]]
     sim.run()
    else:raise AssertionError(('instruction_limit',name))
    # Расчёт ожидаемого H из последнего несовпавшего слова, D из соответствующего слова предложения.
    if current==offer:
     expected=quantity
     assert pc==0x6F14 and cancel_context is None and memory[0x99A3]==1
    else:
     word=0 if current[:2]!=offer[:2] else 2
     left=int.from_bytes(current[word:word+2],'little');right=int.from_bytes(offer[word:word+2],'little')
     high_left=((left-right)&65535)>>8;high_right=right>>8
     assert cancel_context==[high_left,high_right]
     expected=0 if high_left*256+quantity<high_right*256+required else (quantity-required)&255
     assert pc==0x6F73 and memory[0x99A3]==0
     counts['cancelled']+=1
    assert memory[0x9852]==expected and memory[0x9851]==100
    assert sim.registers[SP]==0x7FFE
    counts['cases']+=1;counts['bit7_created']+=bool(expected&128)
    counts['quantity_cleared']+=expected==0
    if name=='original_first_word_mismatch' and quantity==0 and required==15:
     original_example=dict(quantity=quantity,required=required,capacity=100,
      caller_H=cancel_context[0],caller_D=cancel_context[1],result=expected)
  results.append(dict(profile=name,current_key=current.hex(),offer_key=offer.hex(),**counts))
 assert original_example==dict(quantity=0,required=15,capacity=100,caller_H=255,caller_D=75,result=241)
 assert results[0]['bit7_created']>0 and results[1]['bit7_created']>0 and results[2]['bit7_created']==0
 report=dict(passed=True,original_disk_sha256=manifest['sha256'],
  source_script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
  entry=0x6EB9,stop_before_LANG=0x6F73,profiles=results,cases=sum(r['cases'] for r in results),
  original_disk_key_and_required_tonnage_example=original_example,
  H_and_D_generated_by_original_caller=True,capacity_100_not_200=True,
  active_mission_assumed=True,menu_prefix_full_lifecycle_and_LANG_executed=False,
  irq_executed=False,native_execution=False,assembly_executed=False,
  cargo_bit7_global_gameplay_purpose_proved=False)
 (reports/'MissionCancelCallerKeysVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(dict(passed=True,cases=report['cases'],profiles=results,example=original_example),ensure_ascii=False))


if __name__=='__main__':
 if sys.argv[1:]==['--cargo-byte-pairs']:cargo_byte_pairs()
 elif sys.argv[1:]==['--cargo-completion-byte-pairs']:cargo_completion_byte_pairs()
 elif sys.argv[1:]==['--cancel-caller-keys']:cancel_caller_keys()
 elif not sys.argv[1:]:main()
 else:raise SystemExit('Usage: CheckMissionActionArithmetic.py [--cargo-byte-pairs | --cargo-completion-byte-pairs | --cancel-caller-keys]')
