"""Двухключевая вставка EE24, физическая упаковка четырнадцатибайтовой записи и предел очереди.

Документация: ../../../Docs/PreviewQueue.md
"""
from pathlib import Path
import json,sys,random,collections,struct
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,H,L,D,E,PC,SP
from Analyze import payload
from CheckPreviewCoordinateMultiply import Memory
from ReferenceControlsPointRespawn import refresh


def add_flags(a,b):
 total=a+b;value=total&255
 return (value&0xA8)|(0x40 if value==0 else 0)|(0x10 if (a&15)+(b&15)>15 else 0)|(4 if (~(a^b)&(a^value)&128) else 0)|int(total>255)


def queue_m1(records,newflags,position):
 n=len(records)
 # Расчёт стоимости независимого поиска по уже выбранной позиции, только первая ветвь ключа имеет лишний JP.
 if not n:search=7
 elif position==0:search=22
 else:search=22+int(not ((newflags|records[0][0])&128))+2+22*(position-1)+(4 if position==n else 17)
 if n==18:return search+3
 return search+(10 if position==0 else 9 if position==n else 11)+18


def main():
 m=Memory([0]*65536);raw=payload(6);m[0xC000:0xC000+len(raw)]=raw;s=Simulator(m)
 initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 outcomes=collections.Counter();cases=wrapped=0;m1_bounds={}
 def check(records,newflags,newkey1,newkey2,params=(0x53,0x64,0x75,0x86,0x9753,0xA864)):
  nonlocal cases,wrapped
  m.recording=False;n=len(records);free=14*n;original=bytearray((j*37+19)&255 for j in range(256))
  # Создание допустимой бесцикловой цепочки с физическими индексами, нулевой индекс является обычной записью.
  for i,(flags,key1,key2) in enumerate(records):
   offset=14*i;original[offset:offset+14]=struct.pack('<6B4H',14*(i+1) if i+1<n else 1,flags,7,8,9,10,11,12,key1,key2)
  m[0xC700:0xC800]=list(original);m[0xCF02]=0 if n else 1;m[0xCF03]=free
  def word(ptr,value):m[ptr]=value&255;m[ptr+1]=value>>8
  model,angle1,angle2,angle3,result1,result2=params
  word(0xDA16,newkey1);word(0xEB8D,newkey2);word(0xDAF6,result1);word(0xDA38,result2)
  m[0xCEFA]=newflags;m[0xCEFB]=model;m[0xC21E]=angle1;m[0xC21F]=angle2;m[0xC220]=angle3
  # Поиск позиции по паре ключей и знаку шестнадцатибитной разности, равенство пропускает существующую запись.
  position=n
  for index,(flags,key1,key2) in enumerate(records):
   second=bool((newflags|flags)&128);old=key2 if second else key1;new=newkey2 if second else newkey1
   difference=(old-new)&65535
   if bool(difference&32768)!=(old-new<0):wrapped+=1
   if difference&32768:position=index;break
  expected=bytearray(original);head=0 if n else 1
  if n<18:
   next_index=position*14 if position<n else 1
   if position==0:head=free
   else:expected[(position-1)*14]=free
   expected[free:free+14]=struct.pack('<6B4H',next_index,newflags,model,angle1,angle2,angle3,result1,result2,newkey1,newkey2)
  initial[14],initial[15],initial[26],initial[27]=cases&255,(cases*73)&255,0,cases%3
  s.registers[:]=initial;r=s.registers;r[PC]=0xEE24;m.writes=[];m.recording=True;measured_m1=0
  for _ in range(1200):
   if r[PC] in (0xECAE,0xEEEE):break
   old_r=r[15];s.run();increment=(r[15]-old_r)&127
   assert increment in (1,2)
   measured_m1+=increment
  else:raise AssertionError('Не завершена вставка в очередь')
  assert bytes(m[0xC700:0xC800])==bytes(expected) and m[0xCF02]==head and r[D]*256+r[E]==newkey2 and r[2]*256+r[3]==newkey1
  assert r[16:24]==initial[16:24]
  cost=queue_m1(records,newflags,position)
  assert measured_m1==cost and r[15]==refresh(initial[15],cost),(n,position,newflags,measured_m1,cost)
  assert all(r[i]==initial[i] for i in (14,26,27))
  if n==18:
   assert r[PC]==0xEEEE and m[0xCF03]==252 and r[SP]==initial[SP] and (r[A],r[F])==(252,0x6A) and m.writes==[]
   assert r[H]*256+r[L]==difference,(records,position,'last_comparison_HL')
   outcomes['full_stop']+=1
  else:
   assert r[PC]==0xECAE and m[0xCF03]==free+14 and r[SP]==0xC700+free+1
   assert (r[A],r[F],r[H]*256+r[L])==(angle3,add_flags(free,14),model*256+newflags)
   allowed=set(range(0xC700+free,0xC700+free+14))|{0xCF03}
   if position==0:allowed.add(0xCF02)
   else:allowed.add(0xC700+(position-1)*14)
   assert all(ptr in allowed for ptr,value in m.writes)
   # PUSH AF временно пишет флаги в поле AngleSecond, последующий PUSH HL обязан их заменить.
   assert (0xC700+free+4,add_flags(free,14)) in m.writes and m[0xC700+free+4]==angle2
   # Проверка каждой записи нового узла, служебной ссылки и временного F, включая повтор поля AngleSecond.
   wanted_writes=[(0xC700+free+i,expected[free+i]) for i in range(14)]
   wanted_writes += [(0xC700+free+4,add_flags(free,14)),(0xCF03,free+14)]
   wanted_writes += [(0xCF02,free)] if position==0 else [(0xC700+(position-1)*14,free)]
   assert len(m.writes)==17 and collections.Counter(m.writes)==collections.Counter(wanted_writes)
   outcomes['head' if position==0 else 'tail' if position==n else 'middle']+=1
  if n==0:expected_ix=0x2468;expected_iy=0x5C3A
  elif position==0:expected_ix=0xC700;expected_iy=0x5C3A
  else:
   expected_ix=0xC700+14*(position-1)
   expected_iy=0xC700+(14*position if position<n else 14*(n-1) if n>1 else 0x3A)
  assert r[8]*256+r[9]==expected_ix and r[10]*256+r[11]==expected_iy,(records,position,r[8:12],hex(expected_ix),hex(expected_iy))
  kind='full_stop' if n==18 else 'head' if position==0 else 'tail' if position==n else 'middle'
  lo,hi=m1_bounds.get(kind,(cost,cost));m1_bounds[kind]=(min(lo,cost),max(hi,cost))
  cases+=1
 # Проверка всех пар флаговых байтов для несовпадающих, равных и переполненных разностей ключей.
 key_sets=((10,20,30,5),(20,10,5,30),(32768,1,32767,32768),(1,1,0,0))
 for newflags in range(256):
  for oldflags in range(256):
   for old1,new1,old2,new2 in key_sets:check([(oldflags,old1,old2)],newflags,new1,new2)
 # Проверка всех допустимых размеров цепочки, включая пустую и полную, на воспроизводимой выборке.
 rng=random.Random(0xEE24)
 for count in range(19):
  for _ in range(256):
   records=[(rng.randrange(256),rng.randrange(65536),rng.randrange(65536)) for j in range(count)]
   check(records,rng.randrange(256),rng.randrange(65536),rng.randrange(65536),tuple(rng.randrange(256) for j in range(4))+tuple(rng.randrange(65536) for j in range(2)))
 # Проверка каждой позиции каждой длины при двух селекторах ключа, включая предельный хвост полного пула.
 for count in range(19):
  for position in range(count+1):
   for flags in (0,128):
    records=[(flags,100 if index<position else 0,100 if index<position else 0) for index in range(count)]
    check(records,flags,50,50)
 report=dict(passed=True,cases=cases,outcomes=dict(outcomes),all_flag_byte_pairs=True,all_valid_queue_sizes=True,all_positions_for_each_size_and_key_selector_checked=True,targeted_position_cases=380,wrapped_sign_comparisons=wrapped,independent_list_insertion_and_binary_record_pack=True,full_queue_does_not_write=True,transient_flags_push_checked=True,sp_at_node_plus_one=True,register_and_write_boundaries_checked=True,child_rendering_not_executed=True,direct_full_M1_and_R_checked=True,I_IM_IFF_preserved_checked=True,exact_write_values_and_multiplicity_checked=True,successful_insert_byte_writes=17,full_queue_last_comparison_HL_checked=True,observed_M1_bounds=m1_bounds,complete_joint_input_product_exhausted=False,irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/PreviewQueueVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


def check_all_next_free_values():
 """Байтовое оборачивание свободного индекса, ../../../Docs/PreviewQueue.md#произвольный-nextfree-и-граница-страниц."""
 from hashlib import sha256
 reports=ROOT/'Tools/Disasm/Reports'
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 assert sha256(disk).hexdigest()==manifest['sha256']
 entries={row['slot']:row for row in manifest['entries']}
 raw=payload(6);entry=entries[6]
 assert raw==disk[entry['offset']:entry['offset']+len(raw)]
 source_map=json.loads((reports/'SourceMap.json').read_bytes())
 owner=next(row for row in source_map if row['path']=='Source/D3D/InsertPreviewQueue.asm')
 flow=json.loads((reports/'ControlFlow.json').read_bytes())
 checked=0
 # Сверка исполняемого фрагмента с оригиналом до изменения фикстуры данных.
 for region in flow:
  if region['name']!='D3D':continue
  for row in region['instructions']:
   if row['slot']==owner['slot'] and owner['offset']<=row['offset']<owner['offset']+owner['length']:
    start=entries[row['slot']]['offset']+row['offset'];code=bytes.fromhex(row['hex'])
    assert disk[start:start+len(code)]==code;checked+=1
 profiles=(('empty',()),('head',(10,)),('tail',(100,)),('middle',(100,0)))
 results=[];all_queue_addresses=set();cases=0
 for mode,keys in profiles:
  spills=[];full_stops=0;profile_addresses=set()
  for free in range(256):
   m=Memory([0]*65536);m[0xC000:0xC000+len(raw)]=raw
   m[0xC600:0xC800]=[(i*37+19)&255 for i in range(512)]
   # Создание короткой бесцикловой цепочки, поиск позиции завершается до упаковки.
   for index,key in enumerate(keys):
    offset=14*index
    m[0xC700+offset:0xC700+offset+14]=struct.pack('<6B4H',14 if index+1<len(keys) else 1,0,7,8,9,10,11,12,key,key)
   m[0xCF02]=0 if keys else 1;m[0xCF03]=free
   def word(address,value):m[address:address+2]=[value&255,value>>8]
   for address,value in ((0xDA16,50),(0xEB8D,50),(0xDAF6,0x9753),(0xDA38,0xA864)):
    word(address,value)
   m[0xCEFA]=0;m[0xCEFB]=0x53;m[0xC21E:0xC221]=[0x64,0x75,0x86]
   expected=list(m);wanted=[];new_free=(free+14)&255
   def write(address,value):
    expected[address]=value;wanted.append((address,value))
   # Независимая упаковка через шестнадцатибитный SP после байтового сложения индекса.
   expected_sp=0x7FFE
   if free!=0xFC:
    if mode in ('empty','head'):
     write(0xC700+free,0 if keys else 1);write(0xCF02,free)
    elif mode=='tail':
     write(0xC700,free);write(0xC700+free,1)
    else:
     write(0xC700,free);write(0xC700+free,14)
    write(0xCF03,new_free);expected_sp=0xC700+new_free
    def push(value):
     nonlocal expected_sp
     expected_sp=(expected_sp-2)&65535
     write(expected_sp,value&255);write((expected_sp+1)&65535,value>>8)
    for value in (50,50,0xA864,0x9753,(0x86<<8)|add_flags(free,14)):
     push(value)
    expected_sp=(expected_sp+1)&65535
    push(0x7564);push(0x5300)
   initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,
    'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A},None,False)
   simulator=Simulator(m);simulator.registers[:]=initial;r=simulator.registers
   r[PC]=0xEE24;m.recording=True;m.writes=[]
   for _ in range(1200):
    if r[PC] in (0xECAE,0xEEEE):break
    simulator.run()
   else:raise AssertionError(('Не завершена вставка',mode,free))
   assert list(m)==expected,(mode,free,'память')
   assert collections.Counter(m.writes)==collections.Counter(wanted),(mode,free,'записи')
   assert r[SP]==expected_sp and r[PC]==(0xEEEE if free==0xFC else 0xECAE)
   assert len(m.writes)==(0 if free==0xFC else 17)
   addresses={address for address,_ in m.writes if address not in (0xCF02,0xCF03)}
   profile_addresses.update(addresses);all_queue_addresses.update(addresses)
   if any(address<0xC700 for address in addresses):spills.append(free)
   full_stops+=free==0xFC;cases+=1
  assert spills==[value for value in range(0xF2,0xFF) if value!=0xFC]
  results.append(dict(profile=mode,cases=256,full_stops=full_stops,
   next_free_values_writing_C6=spills,queue_write_min=min(profile_addresses),queue_write_max=max(profile_addresses)))
 assert cases==1024 and min(all_queue_addresses)==0xC6F3 and max(all_queue_addresses)==0xC7FF
 report=dict(passed=True,cases=cases,profiles=results,original_disk_sha256=manifest['sha256'],
  original_insert_instructions_physically_checked=checked,full_memory_and_write_multiplicity_checked=True,
  queue_write_domain_inclusive=[min(all_queue_addresses),max(all_queue_addresses)],
  header_and_free_index_writes=[0xCF02,0xCF03],exact_SP_checked=True,
  scope='Все 256 NextFree при четырёх подготовленных коротких цепочках и неизменённых инструкциях. Не доказывает штатное возникновение испорченного индекса, все цепочки, аппаратный порядок байтов PUSH или последующее исполнение ECAE/EEEE.',
  corrupted_next_free_naturally_reachable_proved=False,IRQ_executed=False,native_execution=False,assembly_executed=False)
 (reports/'PreviewQueueAllNextFreeVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(dict(passed=True,cases=cases,queue_domain=['C6F3','C7FF'],spill_indices=results[0]['next_free_values_writing_C6']),indent=2));return report


def inspect_next_free_transition_invariant():
 """Исходные писатели и условная индукция индекса, ../../../Docs/PreviewQueue.md#индекс-при-штатном-построении."""
 import re
 from hashlib import sha256
 reports=ROOT/'Tools/Disasm/Reports'
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 assert sha256(disk).hexdigest()==manifest['sha256']
 entries={row['slot']:row for row in manifest['entries']}
 flow=json.loads((reports/'ControlFlow.json').read_bytes())
 code={row['address']:row for region in flow if region['name']=='D3D' for row in region['instructions']}
 expected={0xEC97:'LD HL,#0001',0xEC9A:'LD (#CF02),HL',
  0xEE93:'LD A,(#CF03)',0xEE96:'CP #FC',0xEE98:'JP Z,#EEEE',
  0xEEA9:'LD A,(#CF03)',0xEEAC:'CP #FC',0xEEAE:'JR Z,#EEEE',
  0xEEBB:'LD A,(#CF03)',0xEEBE:'CP #FC',0xEEC0:'JR Z,#EEEE',
  0xEECD:'ADD A,#0E',0xEECF:'LD (#CF03),A'}
 # Проверка точных команд и физического положения границ перед вычислением инварианта.
 for address,operation in expected.items():
  row=code[address];assert row['operation']==operation
  start=entries[row['slot']]['offset']+row['offset'];raw=bytes.fromhex(row['hex'])
  assert disk[start:start+len(raw)]==raw
 writers=[]
 # Поиск также учитывает запись слова, начинающуюся за байт до NextFree.
 for region in flow:
  for row in region['instructions']:
   raw=bytes.fromhex(row['hex']);target=None;size=2
   if raw[0] in (0x32,0x22):
    target=int.from_bytes(raw[1:3],'little');size=1 if raw[0]==0x32 else 2
   elif len(raw)==4 and ((raw[0]==0xED and raw[1] in (0x43,0x53,0x63,0x73)) or (raw[0] in (0xDD,0xFD) and raw[1]==0x22)):
    target=int.from_bytes(raw[2:4],'little')
   if target is not None and any((target+offset)&65535==0xCF03 for offset in range(size)):
    start=entries[row['slot']]['offset']+row['offset'];assert disk[start:start+len(raw)]==raw
    writers.append(dict(region=region['name'],address=row['address'],operation=row['operation']))
 assert {row['address'] for row in writers if row['region']=='D3D'}=={0xEC9A,0xEECF}
 body={address:row for address,row in code.items() if 0xEE24<=address<0xEEEE}
 pending=[(0xEE24,False)];visited=set();guarded_stores=set()
 # Проверка, что любой локальный путь к записи проходит успешную проверку заполнения.
 while pending:
  pc,guarded=pending.pop()
  if pc in (0xEEEE,0xECAE) or (pc,guarded) in visited:continue
  visited.add((pc,guarded));assert pc in body
  row=body[pc];op=row['operation'];raw=bytes.fromhex(row['hex'])
  start=entries[row['slot']]['offset']+row['offset'];assert disk[start:start+len(raw)]==raw
  if op.startswith(('LD (','PUSH ')):
   assert guarded,('Запись до проверки FC',hex(pc),op);guarded_stores.add(pc)
  branch=re.fullmatch(r'(JR|JP) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})',op)
  if branch:
   pending.append((int(branch[3],16),guarded))
   if branch[2] is None:continue
  else:assert not op.startswith(('CALL ','RET','RST ','JP ','JR '))
  pending.append((pc+len(raw),guarded or pc in (0xEE98,0xEEAE,0xEEC0)))
 assert {pc for pc,_ in visited}==set(body)
 # Расчёт замыкания исходной операции от обнуления до охраняемого полного пула.
 value=bytes.fromhex(code[0xEC97]['hex'])[2]
 step=bytes.fromhex(code[0xEECD]['hex'])[1]
 stop=bytes.fromhex(code[0xEE96]['hex'])[1]
 states=[value];insertions=[]
 while value!=stop:
  new=(value+step)&255
  assert new>value and new<=252
  insertions.append(dict(old=value,new=new,first_node_byte=0xC700+value,
                         last_node_byte=0xC700+new-1,final_SP=0xC700+value+1))
  value=new;assert value not in states;states.append(value)
 assert states==list(range(0,253,14)) and len(insertions)==18
 report=dict(passed=True,original_disk_sha256=manifest['sha256'],
  original_transition_instructions_checked=len(expected),direct_absolute_writers_all_contexts=writers,
  D3D_direct_absolute_writers=[0xEC9A,0xEECF],reachable_index_states_under_assumptions=states,
  successful_transitions=insertions,stop_index=stop,full_guard_precedes_all_three_insert_paths=True,
  insert_body_instructions_physically_checked=len(body),guarded_memory_store_sites=sorted(guarded_stores),
  assumptions=['Начало BuildPreviewQueue и выполнение его обнуления NextFree.',
   'Между обнулением и вставками нет посторонних записей индекса или изменения инструкций.',
   'Очередь и CPU-стек удовлетворяют договорам, прерывания не вмешиваются.'],
  scope='Условная индукция по двум исходным обновлениям D3D. Числовые совпадения писателей в Action/ThreeD сохранены отдельно, косвенные и внешние записи этой проверкой не исключены.',
  all_external_or_indirect_writers_exhausted=False,CPU_executed=False,assembly_executed=False,native_execution=False)
 (reports/'PreviewQueueNextFreeInvariantInspection.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(dict(passed=True,states=states,successful_insertions=len(insertions),writers=writers),indent=2));return report


def inspect_all_chain_write_domains():
 """Области записей любого локального пути, ../../../Docs/PreviewQueue.md#области-записи-при-произвольной-цепочке."""
 import re
 from hashlib import sha256
 reports=ROOT/'Tools/Disasm/Reports'
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 assert sha256(disk).hexdigest()==manifest['sha256']
 entries={row['slot']:row for row in manifest['entries']}
 flow=json.loads((reports/'ControlFlow.json').read_bytes())
 code={row['address']:row for region in flow if region['name']=='D3D'
       for row in region['instructions'] if 0xEE24<=row['address']<0xEEEE}
 assert len(code)==86
 for row in code.values():
  raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
  assert disk[offset:offset+len(raw)]==raw
 # Обход обеих ветвей без предположений о флагах, ключах, ссылках и младших байтах указателей.
 pending=[(0xEE24,None,None,None,None)]
 visited=set();stores={};exits=set()
 def record(pc,low,high,kind):
  assert 0<=low<=high<=65535
  previous=stores.get(pc)
  if previous:
   assert previous['kind']==kind
   previous['domain_inclusive']=[min(low,previous['domain_inclusive'][0]),max(high,previous['domain_inclusive'][1])]
  else:stores[pc]=dict(address=pc,operation=code[pc]['operation'],kind=kind,domain_inclusive=[low,high])
 while pending:
  pc,hl_high,ix_high,sp_low,sp_high=pending.pop()
  state=(pc,hl_high,ix_high,sp_low,sp_high)
  if state in visited:continue
  visited.add(state)
  operation=code[pc]['operation']
  # Проверка каждой исходной записи, включая временные байты PUSH AF.
  if operation.startswith('LD (HL),'):
   assert hl_high==0xC7,(hex(pc),hl_high)
   record(pc,0xC700,0xC7FF,'HL')
  elif operation.startswith('LD (IX+#00),'):
   assert ix_high==0xC7,(hex(pc),ix_high)
   record(pc,0xC700,0xC7FF,'IX')
  elif operation.startswith('LD (#'):
   direct=re.fullmatch(r'LD \(#([0-9A-F]{4})\),A',operation)
   assert direct,operation
   target=int(direct[1],16);assert target in (0xCF02,0xCF03)
   record(pc,target,target,'absolute')
  elif operation.startswith('PUSH '):
   assert sp_low is not None and sp_high is not None,(hex(pc),sp_low,sp_high)
   record(pc,sp_low-2,sp_high-1,'stack')
   sp_low-=2;sp_high-=2
  # Расчёт страниц после буквальных загрузок, прочие результаты HL считаются неизвестными.
  literal_high=re.fullmatch(r'LD H,#([0-9A-F]{2})',operation)
  literal_ix=re.fullmatch(r'LD IXH,#([0-9A-F]{2})',operation)
  if literal_high:hl_high=int(literal_high[1],16)
  elif operation.startswith(('LD HL,','LD H,','SBC HL,','ADD HL,','ADC HL,')):
   hl_high=None
  if literal_ix:ix_high=int(literal_ix[1],16)
  if operation=='LD SP,HL':
   assert hl_high==0xC7,(hex(pc),hl_high)
   sp_low=0xC700;sp_high=0xC7FF
  elif operation=='INC SP':
   assert sp_low is not None and sp_high is not None
   sp_low+=1;sp_high+=1
  # Проверка отсутствия неучтённых изменений H, IXH и SP в данном исходном теле.
  assert operation.split(' ',1)[0] in ('LD','CP','OR','AND','SBC','ADD','JR','JP','PUSH','INC'),operation
  if operation.startswith('INC '):assert operation=='INC SP',operation
  if operation.startswith('LD IX'):assert operation.startswith(('LD IXH,#','LD IXL,')),operation
  if operation.startswith('LD SP,'):assert operation=='LD SP,HL',operation
  if operation.startswith('LD ('):
   assert operation.startswith(('LD (HL),','LD (IX+#00),','LD (#')),operation
  branch=re.fullmatch(r'(JR|JP) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})',operation)
  if branch:
   target=int(branch[3],16)
   if target in code:pending.append((target,hl_high,ix_high,sp_low,sp_high))
   else:exits.add(target)
   if branch[2] is None:continue
  following=pc+len(bytes.fromhex(code[pc]['hex']))
  assert following in code
  pending.append((following,hl_high,ix_high,sp_low,sp_high))
 assert {state[0] for state in visited}==set(code)
 expected={pc for pc,row in code.items() if row['operation'].startswith(('LD (','PUSH '))}
 assert set(stores)==expected and len(stores)==14
 assert exits=={0xECAE,0xEEEE}
 stack=[row for row in stores.values() if row['kind']=='stack']
 assert len(stack)==7
 assert min(row['domain_inclusive'][0] for row in stack)==0xC6F3
 assert max(row['domain_inclusive'][1] for row in stack)==0xC7FE
 report=dict(passed=True,original_disk_sha256=manifest['sha256'],
  original_instructions_physically_checked=len(code),all_local_instructions_reached=True,
  conditional_branches_both_followed=True,abstract_states=len(visited),
  stores=sorted(stores.values(),key=lambda row:row['address']),
  indirect_pointer_store_domain_inclusive=[0xC700,0xC7FF],
  stack_store_domain_inclusive=[0xC6F3,0xC7FE],absolute_store_addresses=[0xCF02,0xCF03],
  external_continuations=sorted(exits),initial_pointer_highs_and_SP_unknown=True,
  queue_contents_keys_flags_and_index_unrestricted=True,
  termination_or_sorted_queue_proved=False,arbitrary_mid_function_entry_proved=False,
  scope='Все локальные пути исходного InsertPreviewQueue от EE24, включая циклические ссылки. Неизменённые инструкции, без IRQ и внешних записей. Продолжения ECAE/EEEE не исполняются. Доказываются только области собственных записей, не правильность очереди.',
  CPU_executed=False,assembly_executed=False,native_execution=False)
 (reports/'PreviewQueueAllChainWriteDomainsInspection.json').write_text(
  json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(dict(passed=True,instructions=len(code),store_sites=len(stores),abstract_states=len(visited))))
 return report


def inspect_flags_flow():
 """Бит одноосного расчёта проходит оба копирования Flags без маскирования."""
 from hashlib import sha256
 from PreviewQueueTable import FIELDS as node_fields
 from PreviewDrawStateTable import FIELDS as state_fields
 reports=ROOT/'Tools/Disasm/Reports'
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 assert sha256(disk).hexdigest()==manifest['sha256']
 entries={row['slot']:row for row in manifest['entries']}
 flow_bytes=(reports/'ControlFlow.json').read_bytes()
 flow=json.loads(flow_bytes)
 code={row['address']:row for group in flow if group['name']=='D3D' for row in group['instructions']}
 checked=set()
 # Проверка каждого фрагмента по физическим байтам не подменяет его
 # совпадением CPU-адреса из другого загруженного банкового модуля.
 def fragment(start,operations):
  rows=[];pc=start
  for operation in operations:
   row=code[pc];raw=bytes.fromhex(row['hex'])
   assert row['operation']==operation and row['slot']==6
   offset=entries[6]['offset']+row['offset']
   assert disk[offset:offset+len(raw)]==raw
   checked.add(pc);rows.append(row);pc+=len(raw)
  return rows
 seed=fragment(0xECFA,('LD A,(#C220)','LD B,A','LD A,(#C21E)','OR B',
  'LD A,#01','JR Z,#ED07','XOR A','LD (#CEFA),A'))
 join=fragment(0xED42,('LD A,B','AND #80','LD HL,#CEFA','OR (HL)','LD (HL),A'))
 pack=fragment(0xEEE7,('LD HL,(#CEFA)','PUSH HL','JP #ECAE'))
 unpack=fragment(0xEEF9,('PUSH HL','INC L','LD E,(HL)','INC L','LD D,(HL)',
  'INC L','LD (#CEFA),DE'))
 one_axis=fragment(0xEF5E,('LD HL,#CEFA','BIT 0,(HL)','JR Z,#EF92'))
 compose=fragment(0xD54C,('LD H,#C3','LD IY,#CEFA','BIT 0,(IY+#00)','JR Z,#D560'))
 # Проверка смежности физических байтов связывает little endian слово
 # упаковщика с Flags и ModelOffset, а не с произвольно названным заголовком.
 assert [(name,size) for name,size,_ in node_fields[:3]]==[('Next',1),('Flags',1),('ModelOffset',1)]
 assert [(name,size) for name,size,_ in state_fields[:2]]==[('Flags',1),('ModelOffset',1)]
 values=sorted({seed_value|(header&0x80) for seed_value in (0,1) for header in range(256)})
 assert values==[0,1,0x80,0x81]
 result=dict(passed=True,method='original_instruction_prefixes_and_typed_word_flow',
  source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
  original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
  structure_source='Includes/Structs/Preview.inc',
  structure_source_sha256=sha256((ROOT/'Includes/Structs/Preview.inc').read_bytes()).hexdigest(),
  node_schema_sha256=sha256((ROOT/'Tools/Disasm/Research/PreviewQueueTable.py').read_bytes()).hexdigest(),
  working_schema_sha256=sha256((ROOT/'Tools/Disasm/Research/PreviewDrawStateTable.py').read_bytes()).hexdigest(),
  original_instructions_checked=len(checked),orientation_seed=seed,header_join=join,
  queue_word_pack=pack,queue_word_unpack=unpack,one_axis_test=one_axis,compose_test=compose,
  queue_Flags_offset=1,queue_ModelOffset_offset=2,working_Flags_address=0xCEFA,
  pack_requires_SP_equal_node_plus_3_before_final_PUSH=True,
  unpack_requires_HL_at_valid_node_start_in_page_C7=True,
  working_ModelOffset_address=0xCEFB,Flags_is_low_byte_in_both_copies=True,
  bit0_selects_one_axis_model_matrix=True,
  bit0_enables_quarter_turn_composition_check=True,
  header_join_values_if_seed_is_0_or_1=values,
  header_join_equation='old_Flags OR (header_scale_flags AND 80)',
  intervening_writers_and_whole_build_path_exhausted=False,
  arbitrary_direct_InsertPreviewQueue_Flags_restricted_to_81=False,
  bits_6_to_1_global_purpose_established=False,
  CPU_execution=False,assembly_executed=False,native_execution=False)
 (reports/'PreviewFlagsFlowInspection.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print('Flags bit 0 preserved through queue pack/unpack and used by both matrix consumers')
 return result


def check_permuted_chains():
 """Переставленные ссылки, ../../../Docs/PreviewQueue.md#вставка-в-переставленные-цепочки."""
 import itertools
 from hashlib import sha256
 reports=ROOT/'Tools/Disasm/Reports'
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert sha256(disk).hexdigest()==manifest['sha256']
 entry=next(row for row in manifest['entries'] if row['slot']==6)
 raw=payload(6)
 assert raw[:entry['length']]==disk[entry['offset']:entry['offset']+entry['length']]
 flow=json.loads((reports/'ControlFlow.json').read_bytes())
 code=[row for group in flow if group['name']=='D3D' for row in group['instructions']
       if 0xEE24<=row['address']<0xEEEE]
 assert len(code)==86
 for row in code:
  value=bytes.fromhex(row['hex'])
  assert raw[row['offset']:row['offset']+len(value)]==value
 memory=Memory([0]*65536);memory[0xC000:0xC000+len(raw)]=raw
 prepared=bytes(memory);cpu=Simulator(memory)
 initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x2468,'BC':0x369C,
                       'AF':0xA55A,'IX':0x47AD,'IY':0x58BE},None,False)
 rng=random.Random(0xC701);by_size=[];total=0;order_digest=sha256();paths=collections.Counter()
 for count in range(19):
  # До пяти записей перебираются все перестановки, для больших размеров выборка воспроизводима.
  if count<=5:
   orders=list(itertools.permutations(range(count)))
  else:
   chosen={tuple(range(count)),tuple(reversed(range(count)))}
   while len(chosen)<32:
    order=list(range(count));rng.shuffle(order);chosen.add(tuple(order))
   orders=sorted(chosen)
  local=0
  for order in orders:
   offsets=[14*index for index in order]
   order_digest.update(bytes((count,*order)))
   for position in range(count+1):
    for selector in (0,128):
     memory.recording=False
     memory[:]=prepared
     pool=bytearray((index*17+13)&255 for index in range(256))
     for rank,offset in enumerate(offsets):
      slot=offset//14
      old_flags=selector|((slot*37+29)&127)
      key1=(1000 if rank<position else 100)+rank
      key2=(2000 if rank<position else 50)+rank
      node=struct.pack('<6B4H',offsets[rank+1] if rank+1<count else 1,
                       old_flags,4*(slot%11),slot,slot+20,slot+40,
                       slot+0x1234,slot+0x5678,key1,key2)
      pool[offset:offset+14]=node
     memory[0xC700:0xC800]=pool
     memory[0xCF02]=offsets[0] if count else 1
     memory[0xCF03]=14*count
     # Ключи вынуждают выбранную логическую позицию при обоих вариантах сравнения.
     flags=selector|0x7E
     for address,value in ((0xDA16,500),(0xEB8D,1000),(0xDAF6,0xABCD),
                           (0xDA38,0xBCDE),(0xC21E,0x3221),(0xCEFA,0x047E|selector)):
      memory[address:address+2]=[value&255,value>>8]
     memory[0xC220]=0x43
     expected=bytearray(memory)
     if count<18:
      free=14*count
      if position==0:expected[0xCF02]=free
      else:expected[0xC700+offsets[position-1]]=free
      following=offsets[position] if position<count else 1
      expected[0xC700+free:0xC700+free+14]=struct.pack(
       '<6B4H',following,flags,4,0x21,0x32,0x43,0xABCD,0xBCDE,500,1000)
      expected[0xCF03]=free+14
     cpu.registers[:]=initial;cpu.registers[PC]=0xEE24
     memory.recording=True;memory.writes=[]
     # Исполняется настоящая вставка до первого внешнего продолжения, без подмены её ветвей.
     for steps in range(1000):
      if cpu.registers[PC] in (0xECAE,0xEEEE):break
      assert 0xEE24<=cpu.registers[PC]<0xEEEE
      cpu.run()
     else:raise AssertionError(('instruction_limit',count,order,position,selector))
     memory.recording=False
     assert memory==list(expected),(count,order,position,selector,'RAM')
     assert len(memory.writes)==(0 if count==18 else 17)
     assert cpu.registers[PC]==(0xEEEE if count==18 else 0xECAE)
     assert cpu.registers[SP]==(0x7FFE if count==18 else 0xC701+14*count)
     # В старых узлах могут изменяться только ссылки, весь байт Flags обязан сохраниться.
     assert all(memory[0xC701+offset]==pool[offset+1] for offset in offsets)
     paths['full' if count==18 else 'head' if position==0 else 'tail' if position==count else 'middle']+=1
     total+=1;local+=1
  by_size.append(dict(nodes=count,physical_link_orders=len(orders),cases=local,
                      all_permutations=count<=5,all_insertion_positions=True))
 report=dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
  original_disk_sha256=manifest['sha256'],original_instructions_physically_checked=86,
  cases=total,by_size=by_size,outcomes=dict(paths),orders_sha256=order_digest.hexdigest(),
  all_RAM_compared=True,old_Flags_whole_bytes_preserved=True,
  full_queue_writes_nothing=True,final_SP_and_external_continuation_checked=True,
  successful_insert_byte_writes=17,
  all_permutations_for_sizes_6_to_18=False,all_flag_and_key_combinations=False,
  synthetic_valid_chains=True,IRQ_executed=False,assembly_executed=False,native_execution=False)
 (reports/'PreviewQueuePermutedChainsVerification.json').write_text(
  json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print('Переставленные цепочки очереди:',total,'случаев',dict(paths))
 return report


if __name__=='__main__':
 if '--inspect-flags' in sys.argv[1:]:inspect_flags_flow()
 elif '--permuted-chains' in sys.argv[1:]:check_permuted_chains()
 else:main()
