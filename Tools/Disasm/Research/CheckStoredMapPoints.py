"""Два исходных поиска пятибайтовых записей карты с FF-пустотами и отрицательным концом."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,PC,SP,R,I,IFF,IM
from CheckRowHighlight import make_context
from CheckMapViewCenter import reference as center_reference
from PackedRefreshTrace import PackedRefreshTrace


class BeforePointsWatch(bytearray):
 """Обращения перед первым списком, наблюдение включается только внутри исследуемого поиска."""
 watch_enabled=False
 reads=0
 writes=0

 def watched(self,index):
  if isinstance(index,int):return 0x9904<=index<0x990A
  return any(0x9904<=address<0x990A for address in range(*index.indices(len(self))))

 def __getitem__(self,index):
  if self.watch_enabled and self.watched(index):self.reads+=1
  return super().__getitem__(index)

 def __setitem__(self,index,value):
  if self.watch_enabled and self.watched(index):self.writes+=1
  super().__setitem__(index,value)


def main():
 # Положительный контроль чтения байта, слова и записи через настоящий CPU.
 probe=BeforePointsWatch(65536);probe[0x7000:0x7009]=bytes.fromhex('3A04993205992A0499')
 cpu=Simulator(probe);cpu.registers[PC]=0x7000;probe.watch_enabled=True
 for _ in range(3):cpu.run()
 assert probe.reads==3 and probe.writes==1
 _,map_source,banks=make_context();memory=BeforePointsWatch(65536)
 memory[0x4000:0x8000]=bytes(banks[5]);memory[0x8000:0xC000]=bytes(banks[2]);memory[0xC000:0xC000+len(map_source)]=map_source
 sim=Simulator(memory);initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5C,
  'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 rows=[row for region in flow if region['name']=='Map' for row in region['instructions'] if 0xC325<=row['address']<0xC368 or 0xC40F<=row['address']<0xC44A]
 presence_rows=[row for region in flow if region['name']=='Map' for row in region['instructions'] if 0xC88F<=row['address']<0xC8C2]
 assert all(bytes.fromhex(row['hex'])[0] not in (0xCB,0xDD,0xFD) for row in presence_rows)
 presence_prefixes={row['address']:1+(bytes.fromhex(row['hex'])[0]==0xED) for row in presence_rows}
 for row in rows+presence_rows:
  code=bytes.fromhex(row['hex']);offset=row['address']-0xC000
  assert bytes(map_source[offset:offset+len(code)])==code
 refresh=PackedRefreshTrace(rows,0);selection_cases=0;seeds=set();full_costs=set();lookup_costs=set()
 cases=0;hits=ends=0;before_points_cases=0
 presence_cases=0;presence_seeds=set();presence_costs={}
 # Проверка всех первых байтов записи, позиций, значений и несовпадения второго слова.
 for marker in range(256):
  for position in range(9):
   for value in (0,1,127,255):
    for different_second in (False,True):
     table=bytearray([255]*50+[128]);offset=position*5
     table[offset:offset+5]=bytes([marker,0x4B,0xF2 if different_second else 0xF3,0x4A,value])
     table[45:50]=bytes([0x38,0x4B,0xF3,0x4A,0x6B])
     # Независимый поиск по физическому формату, отрицательный не-FF байт завершает таблицу.
     chosen=None;end_marker=None;presence_fetches=0;variant_fetches=5
     for index in range(11):
      record=table[index*5:index*5+5]
      if record[0]==255:
       presence_fetches+=9
       variant_fetches+=8
       continue
      if record[0]&128:
       presence_fetches+=5
       variant_fetches+=11
       end_marker=record[0]
       break
      first_equal=record[:2]==bytes([0x38,0x4B])
      second_equal=record[2:4]==bytes([0xF3,0x4A])
      if not first_equal or not second_equal:
       presence_fetches+=30 if first_equal else 20
       variant_fetches+=25 if second_equal else 14
       continue
      presence_fetches+=29
      variant_fetches+=28
      chosen=index
      break
     for entry in (0xC40F,0xC894,0xC325,0xC88F):
      memory[0x990A:0x993D]=table;memory[0x993D:0x9970]=table;memory[0x9844:0x9848]=bytes([0x38,0x4B,0xF3,0x4A]);memory[0x9848]=0xA5
      memory[0x7FFE:0x8000]=bytes([255,63]);memory[0x6304:0x6306]=bytes([32,24]);sim.registers[:]=initial;r=sim.registers;r[PC]=entry
      if entry in (0xC894,0xC88F):
       seed=(presence_cases//2)&255
       r[R]=seed;r[I]=seed^0xA5;r[IFF]=seed&1;r[IM]=seed%3
       presence_seeds.add(seed)
       observed_fetches=0
      if entry==0xC325:
       r[D],r[E],r[H],r[L]=0x4B,0x38,0x4A,0xF3
      if entry in (0xC40F,0xC325):
       seed=selection_cases&255;r[R]=seed;r[I]=seed^0xA5;r[IFF]=seed&1;r[IM]=seed%3
       before=r.copy();seeds.add(seed)
       refresh.initial_r=seed;refresh.m1=refresh.steps=0;refresh.prefix_counts.clear();own=lookup=center=0
      # Проверка обращений перед списком только для трёх входов поиска, без центрирования карты.
      memory.watch_enabled=entry in (0xC40F,0xC894,0xC88F)
      for _ in range(1000):
       if r[PC]==0x3FFF:break
       if entry in (0xC40F,0xC325):
        pc=r[PC];refresh.before(memory,pc,r[15])
        if pc<0xC333:own+=refresh.increment
        elif pc<0xC368:center+=refresh.increment
        else:lookup+=refresh.increment
       if entry in (0xC894,0xC88F):
        observed_fetches+=presence_prefixes[r[PC]]
       sim.opcodes[memory[r[PC]]]()
       if entry in (0xC40F,0xC325):refresh.after(r[15])
      else:raise AssertionError(('instruction_limit',entry,marker,position))
      if memory.watch_enabled:
       assert memory.reads==memory.writes==0,(entry,marker,position)
       before_points_cases+=1
      memory.watch_enabled=False
      assert r[SP]==0x8000 and r[10:12]==initial[10:12] and r[16:24]==initial[16:24]
      if entry==0xC40F:
       expected=0 if chosen is None else table[chosen*5+4]
       assert memory[0x9848]==expected and r[A]==expected and r[B]*256+r[C]==5
       assert r[8]*256+r[9]==0x990A+(position if chosen is None else chosen)*5
       assert r[F]==(0x44 if chosen is None else 0x42)
       assert r[D]*256+r[E]==(0x4AF3 if chosen is None else 0x4B38)
       if chosen is not None:assert r[H]*256+r[L]==0
       refresh.finish(r[R])
       assert lookup==variant_fetches and refresh.m1==variant_fetches
       assert (r[I],r[IFF],r[IM])==(seed^0xA5,seed&1,seed%3)
      elif entry==0xC325:
       expected=0 if chosen is None else table[chosen*5+4];cx,cy,flags=center_reference(0x38F3,0x4B4A,32,24)
       assert memory[0x9848]==expected and bytes(memory[0x9844:0x9848])==bytes([0x38,0x4B,0xF3,0x4A])
       assert (r[H]*256+r[L],r[D]*256+r[E],r[B]*256+r[C],r[A],r[F])==((cy&0xFF00)|(cx>>8),((cy&255)<<8)|(cx&255),0xFFF4,cy&255,flags)
       assert bytes(memory[0x6300:0x6304])==bytes([cx&255,cy&255,cx>>8,cy>>8])
       assert r[8]*256+r[9]==0x990A+(position if chosen is None else chosen)*5
       # Проверка полного состава регистров и R, поиск и последовательный хвост исполняются без подмены.
       refresh.finish(r[15]);assert own==8 and center==33 and lookup==variant_fetches and refresh.m1==41+variant_fetches
       wanted=before.copy();wanted[:8]=[cy&255,flags,255,244,cy&255,cx&255,cy>>8,cx>>8]
       ix=0x990A+(position if chosen is None else chosen)*5;wanted[8:10]=[ix>>8,ix&255]
       wanted[12]=0x8000;wanted[24]=0x3FFF;wanted[15]=(seed&128)|((seed+refresh.m1)&127)
       assert all(r[index]==wanted[index] for index in range(len(r)) if index!=25)
       selection_cases+=1;full_costs.add(refresh.m1);lookup_costs.add(lookup)
      else:
       assert memory[0x9848]==0xA5 and r[8:10]==initial[8:10]
       if chosen is None:assert r[A]==end_marker and r[F]&0xC2==0x82 and r[D]*256+r[E]==(0x993D if entry==0xC88F else 0x990A)+position*5
       else:assert (r[A],r[F],r[H]*256+r[L],r[D]*256+r[E],r[B]*256+r[C])==(0,0x44,0,(0x993D if entry==0xC88F else 0x990A)+chosen*5+3,0x4AF3)
       expected_fetches=presence_fetches+(1 if entry==0xC894 else 2)
       assert observed_fetches==expected_fetches
       assert r[R]==((seed&128)|((seed+expected_fetches)&127))
       assert (r[I],r[IFF],r[IM])==(seed^0xA5,seed&1,seed%3)
       presence_cases+=1
       presence_costs.setdefault(entry,set()).add(expected_fetches)
      cases+=1;hits+=chosen is not None;ends+=chosen is None
 report=dict(passed=True,cases=cases,found=hits,terminated=ends,
  method='original_two_stored_point_searches_and_complete_selection_centering_all_markers_positions_values',
  record_size=5,empty_byte='FF',terminator_range='80..FE',all_alternate_registers_preserved=True,
  before_first_list=dict(start=0x9904,end_exclusive=0x990A,cases=before_points_cases,
   entries=[0xC40F,0xC894,0xC88F],reads=memory.reads,writes=memory.writes,
   positive_byte_word_read_and_write_control_passed=True,
   centering_path_included=False,other_consumers_or_global_unusedness_proved=False),
  calls_stubbed=False,irq_executed=False,native_execution=False,assembly_executed=False)
 assert seeds==set(range(256))
 assert presence_seeds==set(range(256))
 report['presence_refresh']=dict(cases=presence_cases,all_initial_R_values=True,
  M1_by_record=dict(empty=9,terminator=5,first_word_miss=20,second_word_miss=30,hit=29),
  entry_M1=dict(primary=1,secondary=2),cost_ranges={f'{entry:04X}':[min(costs),max(costs)] for entry,costs in presence_costs.items()},
  original_instruction_sites_checked=len(presence_rows),R_bit7_and_varied_I_IM_IFF_preserved=True)
 report['selection_refresh']=dict(cases=selection_cases,all_initial_R_values=True,every_instruction_R_and_original_bytes_checked=True,
  all_registers_except_T_checked=True,own_M1=8,center_M1_for_test_coordinates=33,
  full_M1_range=[min(full_costs),max(full_costs)],lookup_M1_range=[min(lookup_costs),max(lookup_costs)],
  R_bit7_and_varied_I_IM_IFF_preserved=True,independent_whole_lookup_M1_formula=True,
  direct_lookup_cases=selection_cases,lookup_entry_M1=5,
  lookup_M1_by_record=dict(empty=8,terminator=11,second_word_miss=14,first_word_miss_including_reload=25,hit=28),
  interrupt_delivery_executed=False)
 (ROOT/'Tools/Disasm/Reports/StoredMapPointsVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


def check_original_save5_search():
 """Три поиска после переноса исходного SAVE5, без подстановки конечных маркеров."""
 from hashlib import sha256
 from itertools import product
 from skoolkit.simutils import IXh,IXl
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert sha256(disk).hexdigest()==manifest['sha256']
 entries={row['slot']:row for row in manifest['entries']}
 saved=next(row for row in entries.values() if row['name']=='SAVE5')
 assert saved['slot']==15 and saved['length']==512
 image=bytearray(65536)
 for slot,address in ((4,0x6000),(7,0xC000)):
  entry=entries[slot]
  image[address:address+entry['length']]=disk[entry['offset']:entry['offset']+entry['length']]
 saved_bytes=disk[saved['offset']:saved['offset']+512]
 image[0x983B:0x9A3B]=saved_bytes
 assert image[0x993C]==image[0x996F]==0
 # Перебор физических записей до первого отрицательного не-FF байта, указатель не оборачивается.
 records=[]
 for address in range(0x990A,0xBFFC,5):
  marker=image[address]
  if 0x80<=marker<0xFF:
   end=address
   break
  records.append((address,bytes(image[address:address+5])))
 else:raise AssertionError('Ограничитель в проверяемой фиксированной памяти не найден')
 assert end==0x9A4A and image[end]==0xFE and len(records)==64
 active=[(address,row) for address,row in records if row[0]!=255]
 firsts={int.from_bytes(row[:2],'little') for _,row in active}
 seconds={int.from_bytes(row[2:4],'little') for _,row in active}
 # Один представитель вне каждого множества дополняет все классы равенства двух ключевых слов.
 other_first=next(value for value in range(65536) if value not in firsts)
 other_second=next(value for value in range(65536) if value not in seconds)
 queries=sorted(product(firsts|{other_first},seconds|{other_second}))
 flow_bytes=(ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
 code={row['address']:row for region in json.loads(flow_bytes) if region['name']=='Map'
       for row in region['instructions'] if 0xC40F<=row['address']<0xC44A}
 for pc,row in code.items():
  raw=bytes.fromhex(row['hex'])
  offset=entries[row['slot']]['offset']+row['offset']
  assert image[pc:pc+len(raw)]==disk[offset:offset+len(raw)]==raw

 class Watch(bytearray):
  enabled=False
  def __getitem__(self,address):
   value=super().__getitem__(address)
   if self.enabled and isinstance(address,int) and 0x9904<=address<0xC000:
    self.reads.append((self.cpu.registers[PC],address,value))
   return value

 memory=Watch(image);cpu=Simulator(memory);memory.cpu=cpu
 # Положительный контроль исходной LD A,(IX+0) для каждого из шести исключаемых байтов.
 for address in range(0x9904,0x990A):
  cpu.registers[:]=get_registers({'PC':0xC41C,'IX':address},None,False)
  memory.reads=[];memory.enabled=True
  try:cpu.run()
  finally:memory.enabled=False
  assert memory.reads==[(0xC41C,address,image[address])]
  before=len(memory.reads);memory[address]
  assert len(memory.reads)==before
 profiles=[];all_reads=set();visited=set()
 for first,second in queries:
  memory[:]=image
  memory[0x9844:0x9848]=first.to_bytes(2,'little')+second.to_bytes(2,'little')
  memory[0x7FFE:0x8000]=bytes((255,63))
  cpu.registers[:]=get_registers({'PC':0xC40F,'SP':0x7FFE,'HL':0x1357},None,False)
  found=next(((address,row) for address,row in active
      if int.from_bytes(row[:2],'little')==first and int.from_bytes(row[2:4],'little')==second),None)
  memory.reads=[]
  # Исходный CPU выполняет весь поиск, доступы вне исполнения наблюдателю не передаются.
  memory.enabled=True
  try:
   for steps in range(10000):
    pc=cpu.registers[PC]
    if pc==0x3FFF:break
    assert pc in code
    row=code[pc];raw=bytes.fromhex(row['hex'])
    assert bytes(memory[pc:pc+len(raw)])==raw
    visited.add(pc);cpu.run()
   else:raise AssertionError('Поиск не вернулся')
  finally:memory.enabled=False
  expected_pointer=found[0] if found else end
  expected_value=found[1][4] if found else 0
  assert (cpu.registers[A],memory[0x9848],cpu.registers[F],cpu.registers[SP])==(
      expected_value,expected_value,0x42 if found else 0x44,0x8000)
  # IX проверяется через именованные индексы, основные H/L не подменяют индексную пару.
  pointer=cpu.registers[IXh]*256+cpu.registers[IXl]
  assert pointer==expected_pointer
  addresses={address for _,address,_ in memory.reads}
  assert not addresses.intersection(range(0x9904,0x990A))
  assert addresses<=set(range(0x990A,end+1))
  assert bytes(memory[0x9904:0x9A3B])==bytes(image[0x9904:0x9A3B])
  all_reads.update(addresses)
  profiles.append(dict(first=first,second=second,found=found is not None,IX=pointer,
      A=expected_value,F=cpu.registers[F],instruction_steps=steps,
      reads=[dict(PC=pc,address=address,value=value) for pc,address,value in memory.reads]))
 assert any(not row['found'] for row in profiles) and end in all_reads
 assert any(address>=0x9A3B for address in all_reads)
 # Проверка двух входов общего поиска наличия на том же исходном состоянии SAVE5.
 find_code={row['address']:row for region in json.loads(flow_bytes) if region['name']=='Map'
       for row in region['instructions'] if 0xC88F<=row['address']<0xC8C2}
 for pc,row in find_code.items():
  raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
  assert image[pc:pc+len(raw)]==disk[offset:offset+len(raw)]==raw
 assert find_code[0xC897]['operation']=='LD A,(DE)'
 # Отдельный положительный контроль второго способа чтения наблюдаемых адресов.
 for address in range(0x9904,0x990A):
  cpu.registers[:]=get_registers({'PC':0xC897,'DE':address},None,False)
  memory.reads=[];memory.enabled=True
  try:cpu.run()
  finally:memory.enabled=False
  assert memory.reads==[(0xC897,address,image[address])]
 membership=[]
 for entry,base,expected_end in ((0xC894,0x990A,0x9A4A),(0xC88F,0x993D,0x9A5F)):
  rows=[]
  for address in range(base,0xBFFC,5):
   marker=image[address]
   if 0x80<=marker<0xFF:
    terminal=address
    break
   if marker!=255:rows.append((address,bytes(image[address:address+5])))
  else:raise AssertionError('Поиск наличия не имеет конечного отрицательного байта')
  assert terminal==expected_end
  word0={int.from_bytes(row[:2],'little') for _,row in rows}
  word1={int.from_bytes(row[2:4],'little') for _,row in rows}
  unmatched0=next(value for value in range(65536) if value not in word0)
  unmatched1=next(value for value in range(65536) if value not in word1)
  cases=[];used=set();executed=set()
  for first,second in sorted(product(word0|{unmatched0},word1|{unmatched1})):
   memory[:]=image
   memory[0x9844:0x9848]=first.to_bytes(2,'little')+second.to_bytes(2,'little')
   memory[0x7FFE:0x8000]=bytes((255,63))
   cpu.registers[:]=get_registers({'PC':entry,'SP':0x7FFE,'IX':0x2468},None,False)
   found=next(((address,row) for address,row in rows
       if int.from_bytes(row[:2],'little')==first and int.from_bytes(row[2:4],'little')==second),None)
   old_variant=memory[0x9848];memory.reads=[];memory.enabled=True
   try:
    for steps in range(10000):
     pc=cpu.registers[PC]
     if pc==0x3FFF:break
     assert pc in find_code
     raw=bytes.fromhex(find_code[pc]['hex'])
     assert bytes(memory[pc:pc+len(raw)])==raw
     executed.add(pc);cpu.run()
    else:raise AssertionError('Поиск наличия не вернулся')
   finally:memory.enabled=False
   pointer=cpu.registers[D]*256+cpu.registers[E]
   assert pointer==(found[0]+3 if found else terminal)
   assert cpu.registers[A]==(0 if found else image[terminal])
   assert (cpu.registers[F]&0xC0)==(0x40 if found else 0x80)
   assert cpu.registers[SP]==0x8000 and memory[0x9848]==old_variant
   assert cpu.registers[IXh]*256+cpu.registers[IXl]==0x2468
   addresses={address for _,address,_ in memory.reads}
   assert addresses<=set(range(base,terminal+1))
   assert not addresses.intersection(range(0x9904,0x990A))
   assert bytes(memory[0x9904:0x9A3B])==bytes(image[0x9904:0x9A3B])
   used.update(addresses)
   cases.append(dict(first=first,second=second,found=found is not None,DE=pointer,
       A=cpu.registers[A],F=cpu.registers[F],instruction_steps=steps,
       reads=[dict(PC=pc,address=address,value=value) for pc,address,value in memory.reads]))
  assert terminal in used and any(not row['found'] for row in cases)
  membership.append(dict(entry=entry,base=base,terminal=terminal,terminal_byte=image[terminal],
      positive_row_key_first_words=sorted(word0),positive_row_key_second_words=sorted(word1),
      unmatched_representatives=[unmatched0,unmatched1],profiles=cases,
      read_addresses=sorted(used),executed_instruction_positions=sorted(executed),
      cartesian_equality_partition_complete_for_fixed_table=True,
      predecessor_bytes_9904_9909_read=False))
 # Смещения ключей и кодов совпадают с таблицами маркеров, но поиск идёт с шагом пять.
 marker_slots={slot:set(range(0x997B+4*slot,0x997B+4*(slot+1)))|{0x99A3+slot}
               for slot in range(2,10)}
 marker_bytes=set().union(*marker_slots.values())
 assert len(marker_bytes)==40 and all(image[address]==0 for address in marker_bytes)
 marker_aliases=[]
 search_entries=[(0xC40F,0x990A,end,profiles,'IX',0)]
 search_entries.extend((row['entry'],row['base'],row['terminal'],row['profiles'],'DE',3)
                       for row in membership)
 for search,base,terminal,cases,pair,delta in search_entries:
  overlapped=[address for address in range(base,terminal,5)
              if marker_bytes.intersection(range(address,address+5))]
  assert len(overlapped)==9
  assert all(image[address:address+5]==bytes(5) for address in overlapped)
  hits=sorted({case[pair]-delta for case in cases if case['found']})
  assert not set(hits).intersection(overlapped)
  assert next(case[pair]-delta for case in cases if case['first']==case['second']==0)==base
  observed={read['address'] for case in cases for read in case['reads']}
  assert len(observed&marker_bytes)==(32 if search==0xC88F else 33)
  per_slot=[]
  for slot,watched in marker_slots.items():
   reads=sorted(watched&observed)
   assert reads
   per_slot.append(dict(slot=slot,read_addresses=reads))
  marker_aliases.append(dict(entry=search,overlapping_five_byte_record_starts=overlapped,
      selected_record_starts=hits,zero_key_selected_record_start=base,
      observed_marker_addresses=sorted(observed&marker_bytes),reads_by_marker_slot=per_slot))
 station_code=next(region['instructions'] for region in json.loads(flow_bytes) if region['name']=='Station')
 terminal_owner=next(row for row in station_code
     if row['address']<=0x9A5F<row['address']+len(bytes.fromhex(row['hex'])))
 assert terminal_owner['address']==0x9A5D and terminal_owner['operation']=='LD (#9A99),A'
 assert bytes.fromhex(terminal_owner['hex'])==image[0x9A5D:0x9A60]
 result=dict(passed=True,source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
  original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
  SAVE5_sha256=sha256(saved_bytes).hexdigest(),SAVE5_slot=saved['slot'],
  context_start=0x983B,context_end_exclusive=0x9A3B,entry=0xC40F,
  first_record=0x990A,record_stride=5,records_before_negative_marker=64,
  actual_terminal_address=end,actual_terminal_byte=image[end],
  first_word_classes=sorted(firsts),second_word_classes=sorted(seconds),
  unmatched_representatives=[other_first,other_second],
  cartesian_equality_partition_complete_for_fixed_table=True,
  all_search_instructions_physically_checked=len(code),executed_instruction_positions=sorted(visited),
  profiles=profiles,read_addresses=sorted(all_reads),
  reads_beyond_saved_context=sorted(address for address in all_reads if address>=0x9A3B),
  predecessor_bytes_9904_9909_read=False,
  original_LD_positive_controls_for_each_predecessor_byte=6,
  original_LD_DE_positive_controls_for_each_predecessor_byte=6,
  membership_searches=membership,original_membership_code_positions_checked=len(find_code),
  auxiliary_slots_02_to_09_search_aliases=marker_aliases,
  no_overlapping_marker_record_selected_for_any_key_in_fixed_save5=True,
  second_list_terminal_is_operand_of_station_instruction=terminal_owner,
  reads_outside_CPU_step_excluded_by_control=True,
  original_zero_list_markers_not_replaced=True,outer_call_stack_prepared=True,
  saved_context_loaded_by_fixture_not_DOS=True,IRQ_executed=False,
  current_fixed_data_and_no_intervening_writer_required=True,
  full_game_load_and_global_pair_role_proved=False,assembly_executed=False,native_execution=False)
 (ROOT/'Tools/Disasm/Reports/StoredMapOriginalSave5SearchVerification.json').write_text(
  json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(dict(passed=True,profiles=len(profiles),terminal=end,
     outside_context_reads=result['reads_beyond_saved_context']),ensure_ascii=False))
 return result


if __name__=='__main__':
 if sys.argv[1:]==['--original-save5-search']:check_original_save5_search()
 else:main()
