"""Полный C38C с настоящим фильтром, SumSquares8 и чтением варианта, пробуждение HALT явно задано.

Пустой список с ROM: ../../../Docs/NearestVisiblePoint.md#пустой-список-с-исходным-нулевым-выбором-и-rom
"""
from pathlib import Path
from hashlib import sha256
import json,random,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,SP,PC
from CheckRowHighlight import make_context
from CheckVisibleMapPoints import reference
from CheckMapDistanceMinimum import distance
from CheckGlyphRenderer import compare_flags
from CheckStationSpans import subtract_flags


def main():
 _,source,_=make_context();memory=bytearray(65536);memory[0xC000:0xC000+len(source)]=source;sim=Simulator(memory)
 initial=get_registers({'SP':0x7FFE,'HL':0x1010,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,
  '^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 memory[0x7FFE:0x8000]=bytes([255,63]);rng=random.Random(0xC38C);cases=early=stale=hits=0
 def check(ox,oy,width,height,pixel_origin,pointer_xy,tables,matched,old_choice=0xF60A):
  nonlocal cases,early,stale,hits
  raw=bytes([0xA7])*512;output,cursor,count,_=reference(tables,ox,oy,width,height,raw)
  px,py=pointer_xy&255,pointer_xy>>8;origin_x,origin_y=pixel_origin&255,pixel_origin>>8
  bx=(px-origin_x)&255;by=(py-origin_y)&255
  outside=py<origin_y or by>((height-1)&255) or px<origin_x or bx>((width-1)&255)
  best=65535;choice=old_choice
  if not outside:
   # Независимый поиск только до нулевого старшего байта параллельной ссылки, включая пустой список.
   for offset in range(0,256,2):
    if output[257+offset]==0:break
    q,_,_=distance((output[offset]-bx)&255,(output[offset+1]-by)&255)
    if q<best:best=q;choice=0xF600+offset
  def get(address):return output[address-0xF600] if 0xF600<=address<0xF800 else memory[address]
  memory[0x6300:0x6306]=bytes([ox,oy,4,3,width,height]);memory[0x6307:0x6309]=pointer_xy.to_bytes(2,'little')
  memory[0xF200:0xF600]=tables;memory[0xF600:0xF800]=raw;memory[0xC3E8:0xC3EA]=old_choice.to_bytes(2,'little')
  memory[0x9844:0x9849]=bytes([0x5A,0x5B,0x5C,0x5D,0xA7])
  if not outside:
   # Чтение выбранной ссылки точно по страницам, даже если она осталась от прежнего вызова.
   link=(choice+256)&65535;source_pointer=get(link)|(get((link&0xFF00)|((link+1)&255))<<8)
   second=get(source_pointer)|(get((source_pointer&0xFF00)|((source_pointer+1)&255))<<8)
   high=source_pointer>>8;first=(3+int(high not in (0xF2,0xF3)))*256+((4+int(high not in (0xF2,0xF4)))&255)
   memory[0x990A:0x9910]=first.to_bytes(2,'little')+second.to_bytes(2,'little')+bytes([0x5B,0x80]) if matched else bytes([0x80])*6
  # Выполнение оригинального вызова фильтра до HALT и явное пробуждение без ISR.
  sim.registers[:]=initial;r=sim.registers;r[H],r[L]=pixel_origin>>8,pixel_origin&255
  sim.run(start=0xC38C,stop=0xC4E5);r[PC]=0xC4E6;sim.run(stop=0x3FFF)
  assert memory[0xF600:0xF800]==output and memory[0xF200:0xF600]==tables
  assert memory[0xC3D0:0xC3D2]==best.to_bytes(2,'little') and memory[0xC3E8:0xC3EA]==choice.to_bytes(2,'little')
  assert r[SP]==0x8000 and r[10:12]==initial[10:12] and r[14]==initial[14]
  if outside:
   if py<origin_y:expected=(by,subtract_flags(py,origin_y),by,px)
   elif by>((height-1)&255):expected=((height-1)&255,compare_flags((height-1)&255,by),by,px)
   elif px<origin_x:expected=(bx,subtract_flags(px,origin_x),by,bx)
   else:expected=((width-1)&255,compare_flags((width-1)&255,bx),by,bx)
   assert (r[A],r[F],r[B],r[C])==expected and r[H]*256+r[L]==pixel_origin
   assert memory[0x9844:0x9849]==bytes([0x5A,0x5B,0x5C,0x5D,0xA7]);early+=1
  else:
   assert memory[0x9844:0x9848]==first.to_bytes(2,'little')+second.to_bytes(2,'little')
   variant=0x5B if matched else 0;expected_hl=0 if matched else (source_pointer&0xFF00)|((source_pointer+1)&255)
   assert (r[H]*256+r[L],r[D]*256+r[E],r[B]*256+r[C],r[A],r[F],r[8]*256+r[9])==(expected_hl,first if matched else second,5,variant,0x42 if matched else 0x44,0x990A)
   assert memory[0x9848]==variant;stale+=best==65535;hits+=matched
  cases+=1
 accepted_points=((201,201),(1,201),(201,1),(1,1))
 # Проверка каждого принятого количества, в том числе кратных 128, с найденным и отсутствующим сохранённым вариантом.
 for n in range(513):
  tables=bytes(v for i in range(512) for v in (accepted_points[i//128] if i<n else (100,100)))
  for matched in (False,True):check(200,200,208,112,0x1010,0x2020,tables,matched)
 # Проверка каждой позиции лучшего кандидата в непереполненном списке из 127 записей.
 for best_index in range(127):
  points=[(216,216) if i==best_index else (201,201) if i<127 else (100,100) for i in range(512)]
  check(200,200,208,112,0x1010,0x2020,bytes(v for point in points for v in point),bool(best_index&1))
 # Проверка всех размеров и четырёх ветвей раннего отказа, а также обычной внутренней позиции.
 for size in range(256):
  for pointer in (0x0F20,0xFF20,0x200F,0x20FF,0x2020):
   check(200,200,size,(size*37)&255,0x1010,pointer,bytes(rng.randrange(256) for _ in range(1024)),False)
 report=dict(passed=True,cases=cases,early_outside_cases=early,stale_selection_cases=stale,stored_variant_hits=hits,
  method='original_C38C_visible_filter_SumSquares8_and_ReadStoredMapVariant_independent_list_search_and_key_reconstruction',
  accepted_counts_zero_through_512=True,all_dimension_bytes=True,empty_list_uses_old_choice=True,
  halt_wakeup_fixture=True,tables_and_stored_record_fixture=True,ROM_fixture_is_zero_filled=True,
  all_alternate_AF_values_proved=False,calls_stubbed=False,irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/NearestVisiblePointVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


def inspect_selection_history_domain(map_code,disk,entries,rom_cases):
 """Замкнутость ссылок выбранного слота при повторении исходных фильтра и селектора."""
 reports=ROOT/'Tools/Disasm/Reports'
 functions=json.loads((reports/'Functions.json').read_bytes())
 checked=0
 for name in ('SelectNearestVisiblePoint','BuildVisibleMapPoints'):
  owner=next(row for row in functions if row['region']=='Map' and row['name']==name)
  rows=sorted((row for row in map_code.values() if row['slot']==owner['slot']
      and owner['offset']<=row['offset']<owner['end_offset']),key=lambda row:row['offset'])
  cursor=owner['offset']
  for row in rows:
   raw=bytes.fromhex(row['hex']);position=entries[row['slot']]['offset']+row['offset']
   assert row['offset']==cursor and disk[position:position+len(raw)]==raw
   cursor+=len(raw);checked+=1
  assert cursor==owner['end_offset']
 # Сверка исходного нулевого выбора и единственного зарегистрированного прямого писателя.
 initial=entries[7]['offset']+0x3E8
 assert disk[initial:initial+2]==bytes(2)
 modified_bytes=(reports/'ModifiedCode.json').read_bytes()
 writers=[row for row in json.loads(modified_bytes) if row.get('target_region')=='Map'
     and row['target']<0xC3EA and row['target']+row['size']>0xC3E8]
 assert len(writers)==1 and (writers[0]['writer'],writers[0]['target'],writers[0]['size'])==(0xC3DD,0xC3E8,2)
 assert [map_code[pc]['operation'] for pc in (0xC3DC,0xC3DD,0xC3E0)]==[
     'DEC L','LD (#C3E8),HL','INC L']
 # Расчёт замкнутого домена, фильтр сохраняет ссылку, заменяет её секторной либо обнуляет только старший байт.
 sector=set(range(0xF200,0xF600,2));low_ROM=set(range(0,256,2));domain=sector|low_ROM
 assert len(sector)==512 and len(low_ROM)==128 and len(domain)==640
 assert {pointer&255 for pointer in domain}==low_ROM
 assert sector<=domain
 # Проверка всех размеров результата фильтра, ограничитель остаётся на чётном слоте страницы F7.
 for accepted in range(513):
  visible=accepted%128
  assert (2*accepted)&255==2*visible
  for chosen in range(visible):
   assert chosen<128 and 0xF600+2*chosen<=0xF6FC
 # Расчёт адресов собственных семи косвенных чтений селектора при данном инварианте.
 data_reads={address for pointer in domain for address in (pointer,(pointer&0xFF00)|((pointer+1)&255))}
 virgin_reads={read['address'] for case in rom_cases for read in case['original_data_reads']}
 all_reads=data_reads|virgin_reads|set(range(0xF600,0xF800))
 from MarkerSpriteTables import RESOURCES
 assert tuple(base for _,base in RESOURCES)==(0xCDC3,0xCE43,0xCEC3,0xCF43,0xCFC3,0xD043)
 tails={base+16*phase+offset for _,base in RESOURCES for phase in range(8) for offset in (14,15)}
 assert not all_reads.intersection(tails)
 return dict(method='conditional_inductive_pointer_domain_from_original_filter_contract',
     original_instructions_checked=checked,modified_code_sha256=sha256(modified_bytes).hexdigest(),
     registered_SelectedPoint_writer=writers[0],initial_SelectedPoint=0,
     source_pointer_values=512,zero_high_pointer_values=128,closed_pointer_values=640,
     accepted_counts_checked=513,visible_count_is_accepted_modulo_128=True,
     source_word_read_intervals=[[0,255],[0xF200,0xF5FF]],
     first_empty_call_ROM_reads=sorted(virgin_reads),marker_tail_overlaps=[],
     assumptions=['original BuildVisibleMapPoints contract and source-sector SP progression',
         'SelectedPoint is initially zero and changes only through the original selector',
         'after first selection its F7 slot changes only through original filter writes',
         'original selector arithmetic and SumSquares8 contract',
         'for virgin empty selection only the three explicitly checked ROMs',
         'no external writes, IRQ, NMI or corruption of active code and CPU stacks'],
     complete_native_game_or_other_memory_readers_proved=False,CPU_execution=False)


def check_empty_list_roms():
 """Нулевой SelectedPoint на трёх ROM, фиксированные таблицы дают пустой список."""
 _,source,banks=make_context()
 reports=ROOT/'Tools/Disasm/Reports'
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert sha256(disk).hexdigest()==manifest['sha256']
 entries={row['slot']:row for row in manifest['entries']}
 assert source==disk[entries[7]['offset']:entries[7]['offset']+len(source)]
 flow_bytes=(reports/'ControlFlow.json').read_bytes()
 map_code={row['address']:row for region in json.loads(flow_bytes) if region['name']=='Map'
           for row in region['instructions']}
 cases=[]
 # Проверка исходного ошибочного пути отдельно для каждой явно выбранной ROM.
 for name in ('48.rom','128-0.rom','128-1.rom'):
  memory=bytearray(65536)
  for bank,address in ((5,0x4000),(2,0x8000),(1,0xC000)):
   memory[address:address+0x4000]=bytes(banks[bank])
  rom_path=ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources'/name
  rom=rom_path.read_bytes();assert len(rom)==0x4000;memory[:0x4000]=rom
  # Создание пустого результата фильтра без замены его исполняемых инструкций.
  memory[0x6300:0x6306]=bytes((200,200,4,3,208,112))
  memory[0x6307:0x6309]=bytes((0x20,0x20))
  memory[0xF200:0xF600]=bytes((100,100))*512
  memory[0xF600:0xF800]=bytes((0xA7,))*512
  memory[0xC3E8:0xC3EA]=bytes(2)
  memory[0x990A]=0x80
  memory[0x7FFE:0x8000]=bytes((0xFF,0x3F))
  pointer=int.from_bytes(rom[0x100:0x102],'little')
  second_address=(pointer&0xFF00)|((pointer+1)&255)
  expected=bytes((memory[pointer],memory[second_address]))
  slot=7 if name!='128-0.rom' else 4
  file_offset=pointer-(0xC000 if slot==7 else 0x6000)
  physical=entries[slot]['offset']+file_offset
  assert disk[physical:physical+2]==expected
  cpu=Simulator(memory,{'PC':0xC38C,'SP':0x7FFE,'HL':0x1010,'IY':0x5C3A})
  steps=0;reads=[];wakeups=0
  # Исполнение полного вызова, HALT пробуждается явно без подстановки дисковых либо математических вызовов.
  while cpu.registers[PC]!=0x3FFF:
   if cpu.registers[PC]==0xC4E5:
    cpu.registers[PC]=0xC4E6;wakeups+=1
   pc=cpu.registers[PC]
   if 0xC3E7<=pc<0xC400 and map_code[pc]['operation'] in (
       'LD A,(HL)','LD H,(HL)','LD E,(HL)','LD D,(HL)'):
    address=cpu.registers[H]*256+cpu.registers[L]
    reads.append(dict(pc=pc,address=address,value=memory[address]))
   cpu.run();steps+=1
   assert steps<100000
  assert wakeups==1 and memory[0xF701]==0
  assert memory[0xC3D0:0xC3D2]==bytes((0xFF,0xFF))
  assert memory[0xC3E8:0xC3EA]==bytes(2)
  assert [row['address'] for row in reads]==[0x100,0x101,pointer,second_address]
  assert memory[0x9844:0x9849]==bytes((5,4))+expected+bytes((0,))
  assert cpu.registers[SP]==0x8000
  cases.append(dict(ROM=rom_path.relative_to(ROOT).as_posix(),ROM_sha256=sha256(rom).hexdigest(),
      ROM_pointer=pointer,source_slot=slot,source_file_offset=file_offset,
      source_word=int.from_bytes(expected,'little'),selection_bytes=memory[0x9844:0x9849].hex(),
      original_data_reads=reads,CPU_steps=steps))
 history=inspect_selection_history_domain(map_code,disk,entries,cases)
 report=dict(passed=True,source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
     original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
     cases=cases,CPU_runs=len(cases),selection_history_domain=history,
     original_filter_and_stored_variant_reader_executed=True,
     calls_stubbed=False,initial_selected_pointer=0,sector_tables_are_prepared_empty_result_fixture=True,
     station_bank_layout_is_prepared=True,ROM_is_explicit_fixture_not_native_configuration_detection=True,
     HALT_wakeup_is_explicit_without_ISR=True,all_game_reachability_or_marker_tail_unused_proved=False,
     IRQ_executed=False,native_execution=False,assembly_executed=False)
 (reports/'NearestVisiblePointEmptyRomVerification.json').write_text(
     json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(dict(passed=True,CPU_runs=len(cases),ROM_source_words=[c['source_word'] for c in cases])))


if __name__=='__main__':
 if '--empty-list-roms-only' in sys.argv:check_empty_list_roms()
 else:main()
