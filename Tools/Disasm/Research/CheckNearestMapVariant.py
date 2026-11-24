"""Выбор первого ближайшего из не более шести вариантов, настоящий помощник и сумма квадратов.

Домены курсоров: ../../../Docs/NearestMapVariant.md#домены-исходных-курсоров-и-граница-чтения
"""
from pathlib import Path
from hashlib import sha256
import json,random,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,SP
from CheckRowHighlight import make_context
from CheckMapDistanceMinimum import distance
from CheckSignedMultiply import sbc16_flags
from CheckWorldSignature import logical_flags


def inspect_original_cursor_domains(source):
 """Условная замкнутость шести потоков, включая хранение адреса End."""
 reports=ROOT/'Tools/Disasm/Reports'
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert sha256(disk).hexdigest()==manifest['sha256']
 entries={row['slot']:row for row in manifest['entries']}
 assert source==disk[entries[7]['offset']:entries[7]['offset']+len(source)]
 flow_bytes=(reports/'ControlFlow.json').read_bytes()
 map_rows=[row for region in json.loads(flow_bytes) if region['name']=='Map' for row in region['instructions']]
 code={row['address']:row for row in map_rows}
 functions=json.loads((reports/'Functions.json').read_bytes())
 checked=set()
 def body(name):
  owner=next(row for row in functions if row['region']=='Map' and row['name']==name)
  rows=sorted((row for row in map_rows if row['slot']==owner['slot']
       and owner['offset']<=row['offset']<owner['end_offset']),key=lambda row:row['offset'])
  cursor=owner['offset']
  for row in rows:
   raw=bytes.fromhex(row['hex']);position=entries[row['slot']]['offset']+row['offset']
   assert row['offset']==cursor and disk[position:position+len(raw)]==raw
   cursor+=len(raw);checked.add(row['address'])
  assert cursor==owner['end_offset']
  return rows
 xor_entry=body('XorVariantPhase')[0]['address']
 body('SelectNearestMapVariant');body('UpdateMapDistanceMinimum')
 assert code[0xC653]['operation']==code[0xC65C]['operation']=='LD A,(HL)'
 assert code[0xC654]['operation']=='INC HL'
 modified_bytes=(reports/'ModifiedCode.json').read_bytes();modified=json.loads(modified_bytes)
 paths=((13,0xCACF),(10,0xCA7E),(7,0xCA45),(16,0xCB38),(19,0xCBB9),(22,0xCC52))
 operands=(0xC6CA,0xC6E7,0xC704,0xC721,0xC73E,0xC75B)
 domains=[];reads=set()
 # Проверка исходного положения, сброса и единственного зарегистрированного писателя каждого курсора.
 for index,((radius,start),operand) in enumerate(zip(paths,operands)):
  rows=body('AnimateVariant'+str(index));end=start+8*radius
  values=set(range(start,end+1,2));initial=int.from_bytes(source[operand-0xC000:operand-0xC000+2],'little')
  assert initial in values and source[end-0xC000]==0x80
  assert all(source[address-0xC000]!=0x80 for address in values if address!=end)
  assert code[operand-1]['operation']==f'LD HL,#{initial:04X}'
  resets=[row for row in rows if row['address']!=operand-1 and row['operation']==f'LD HL,#{start:04X}']
  assert len(resets)==1
  writers=[row for row in modified if row.get('target_region')=='Map'
      and row['target']<operand+2 and row['target']+row['size']>operand]
  assert len(writers)==1 and writers[0]['target']==operand and writers[0]['size']==2
  writer=writers[0]['writer']
  assert code[writer]['operation']==f'LD (#{operand:04X}),HL'
  assert code[writer-3]['operation']==f'CALL #{xor_entry:04X}'
  # Расчёт следующего сохранённого курсора по договору XorVariantPhase, недостигнутая обёртка сохраняет прежний.
  successors={address:(start+2 if address==end else address+2) for address in values}
  assert set(successors.values())<=values
  for address in values:reads.update((address,address+1))
  domains.append(dict(variant=index,path_start=start,path_end=end,cursor_operand=operand,
      initial_cursor=initial,cursor_values=len(values),registered_writer=writer,
      reset_instruction=resets[0]['address'],read_interval=[start,end+1]))
 assert sum(row['cursor_values'] for row in domains)==354
 assert reads==set(range(0xCA45,0xCD04))
 from MarkerSpriteTables import RESOURCES
 assert tuple(base for _,base in RESOURCES)==(0xCDC3,0xCE43,0xCEC3,0xCF43,0xCFC3,0xD043)
 tails={base+16*phase+offset for _,base in RESOURCES for phase in range(8) for offset in (14,15)}
 assert not reads.intersection(tails)
 return dict(method='conditional_inductive_cursor_domains_from_original_wrapper_and_child_contracts',
     original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
     modified_code_sha256=sha256(modified_bytes).hexdigest(),original_instructions_checked=len(checked),
     domains=domains,cursor_values=354,coordinate_read_cells=len(reads),coordinate_read_interval=[0xCA45,0xCD03],
     marker_tail_overlaps=[],End_and_next_physical_byte_included=True,
     assumptions=['original cursor initializers and only the six registered wrapper writers',
         'original path bytes and End tests',
         'XorVariantPhase returns HL advanced by two on both draw and skip paths',
         'ordinary stacks and raster writes do not overlap paths cursor operands or code',
         'no IRQ NMI or external writes during the relevant calls'],
     arbitrary_direct_HL_or_corrupted_cursors_excluded=False,global_marker_tail_unused_proved=False)


def main():
 _,source,_=make_context();memory=bytearray(65536);memory[0xC000:0xC000+len(source)]=source;sim=Simulator(memory)
 initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,
  '^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 memory[0x7FFE:0x8000]=bytes([255,63]);rng=random.Random(0xC5E8);cases=ties=0;physical_cases=marker_reads=marker_winners=0
 pointer_operands=(0xC6CA,0xC6E7,0xC704,0xC721,0xC73E,0xC75B)
 pointers=tuple(0xB200+4*i for i in range(6))
 for operand,pointer in zip(pointer_operands,pointers):memory[operand:operand+2]=pointer.to_bytes(2,'little')

 def check(count,origin,pointer_xy,points,actual=False):
  nonlocal cases,ties,physical_cases,marker_reads,marker_winners
  target=(pointer_xy-(8*((origin+0x0404)&65535)+0x0603))&65535;tx,ty=target&255,target>>8
  n=count if 1<=count<=5 else 6;best=65535;chosen=None
  for i,(x,y) in enumerate(points[:n]):
   old_min=best;q,xsquare,ysquare=distance((x-tx)&255,(y-ty)&255);won=q<best
   flags=sbc16_flags(q,best,0)
   if won:best=q;chosen=i;flags=(flags&0xC4)|((xsquare>>8)&0x28)|1
   elif q==best:ties+=1
  if n<6:flags=0x42|int(won)
  expected_b=0 if n<6 else (count-5)&255
  # Подготовка исходных точек, текущего указателя и нарочно постороннего старого минимума.
  if actual:
   assert points==[(memory[p],memory[p+1]) for p in pointers]
   physical_cases+=1;marker_reads+=sum(pointers[i]==ends[i] for i in range(n))
   marker_winners+=pointers[chosen]==ends[chosen]
  else:
   for address,(x,y) in zip(pointers,points):memory[address-1:address+3]=bytes([0xA7,x,y,0x5A])
  snapshot_start,snapshot_end=min(pointers)-1,max(pointers)+3
  snapshot=bytes(memory[snapshot_start:snapshot_end]);memory[0x6307:0x6309]=pointer_xy.to_bytes(2,'little');memory[0xC668:0xC66A]=bytes([0x34,0x12]);memory[0x9848]=0xA7
  sim.registers[:]=initial;r=sim.registers;r[H],r[L]=origin>>8,origin&255;r[A]=count
  sim.run(start=0xC5E8,stop=0x3FFF)
  assert (r[H]*256+r[L],r[D]*256+r[E],r[B],r[C],r[A],r[F],r[SP])==(pointers[n-1]+1,target,expected_b,chosen,chosen,flags,0x8000),(count,origin,pointer_xy,points,list(r),flags)
  assert memory[0x9848]==chosen and memory[0xC668:0xC66A]==best.to_bytes(2,'little') and memory[snapshot_start:snapshot_end]==snapshot
  alt_hl=q if won else (q-old_min)&65535
  assert r[16:24]==[ysquare>>8,logical_flags(ysquare&255),0,0xBE,old_min>>8,old_min&255,alt_hl>>8,alt_hl&255]
  assert r[8:12]==initial[8:12] and r[14]==initial[14]
  for operand,pointer in zip(pointer_operands,pointers):assert memory[operand:operand+2]==pointer.to_bytes(2,'little')
  cases+=1

 # Проверка всех кодов количества, случайных точек, равенства и первого/последнего лучшего варианта.
 for count in range(256):
  for i in range(128):
   origin=rng.randrange(65536);pointer_xy=rng.randrange(65536)
   points=[(rng.randrange(256),rng.randrange(256)) for _ in range(6)]
   if i==0:points=[(0,0)]*6
   if 1<=i<=6:
    target=(pointer_xy-(8*((origin+0x0404)&65535)+0x0603))&65535;points=[((target+1)&255,target>>8)]*6;points[i-1]=(target&255,target>>8)
   check(count,origin,pointer_xy,points)
 # Проверка каждого слова входного origin, включая связь координат через полный перенос 16 бит.
 for origin in range(65536):check(6,origin,(origin*257+0xA7)&65535,[(0,0),(255,255),(128,128),(127,127),(0,255),(255,0)])
 # Проверка физических курсоров каждого потока, включая однобайтовый End и следующий физический байт.
 starts=(0xCACF,0xCA7E,0xCA45,0xCB38,0xCBB9,0xCC52);ends=[];profiles=[]
 for start in starts:
  end=start
  while source[end-0xC000]!=0x80:end+=2
  ends.append(end)
 for index,(start,end) in enumerate(zip(starts,ends)):
  for current in range(start,end+1,2):
   row=list(starts);row[index]=current;profiles.append((tuple(row),source[end-0xC000+1]))
 # Проверка всех сочетаний курсоров на ограничителе, остальные стоят на Point00.
 for bits in range(64):profiles.append((tuple(ends[i] if bits>>i&1 else starts[i] for i in range(6)),16))
 for pointers,marker_y in profiles:
  for operand,pointer in zip(pointer_operands,pointers):memory[operand:operand+2]=pointer.to_bytes(2,'little')
  points=[(memory[p],memory[p+1]) for p in pointers]
  for count in (0,1,2,3,4,5,6,255):
   for tx,ty in ((0,0),(128,128),(255,255),(128,marker_y)):
    pointer_xy=(((ty<<8)|tx)+0x2623)&65535
    check(count,0,pointer_xy,points,actual=True)
 assert physical_cases==13376 and marker_reads>0 and marker_winners>0
 domains=inspect_original_cursor_domains(source)
 report=dict(passed=True,cases=cases,tied_candidate_comparisons=ties,all_count_bytes=True,all_origin_words=True,
  source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),original_cursor_domains=domains,
  method='original_C5E8_C653_SumSquares8_exact_minimum_variant_registers_flags_and_source_points',
  count_zero_or_above_six_processes_six=True,word_carries_in_target_preserved=True,first_equal_candidate_kept=True,
  synthetic_input_cases=98304,physical_cursor_cases=physical_cases,physical_cursor_profiles=len(profiles),
  each_original_cursor_position_including_End_checked=True,all_64_End_combinations_checked=True,
  marker_candidate_reads=marker_reads,marker_selected_cases=marker_winners,
  physical_End_pairs=[[128,source[p-0xC000+1]] for p in ends],
  physical_path_bytes_not_modified=True,UI_reachability_of_all_marker_profiles_proved=False,
  input_pointer_tables_synthetic_for_initial_cases=True,calls_stubbed=False,irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/NearestMapVariantVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
