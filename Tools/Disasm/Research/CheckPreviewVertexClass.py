"""Все координатные слова, ранние маркеры, пороги и модульный обход исходного DF46."""
from pathlib import Path
import collections,json,random,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,H,L,B,C,D,E,SP
from Analyze import payload
from CheckPreviewCoordinateMultiply import Memory
from CheckWorldSignature import logical_flags
from PreviewVertexClassOracle import classify
from ReferenceControlsPointRespawn import refresh


def main():
 raw=payload(6);m=Memory([0]*65536);m[0xC000:0xC000+len(raw)]=raw;m[0x7FFE:0x8000]=[255,63];s=Simulator(m)
 initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 cases=0;outcomes=collections.Counter();codes=set();wrap_cases=0;m1_bounds={}
 def check(buffer,next_offset,limit_first,limit_second):
  nonlocal cases,wrap_cases
  expected=classify(buffer,next_offset,limit_first,limit_second);m.recording=False;m[0xC600:0xC700]=buffer;m[0xD90D]=next_offset;m[0xDF7F]=limit_first;m[0xDF64]=limit_second
  initial[14],initial[15],initial[26],initial[27]=cases&255,(cases*73)&255,cases&1,cases%3
  s.registers[:]=initial;m.recording=True;m.writes=[];r=s.registers;r[24]=0xDF46;measured_m1=0
  for _ in range(16000):
   if r[24]==0x3FFF:break
   old_r=r[15];s.run();increment=(r[15]-old_r)&127
   assert increment in (1,2)
   measured_m1+=increment
  else:raise AssertionError('классификатор не вернулся')
  assert measured_m1==expected['m1'] and r[15]==refresh(initial[15],expected['m1']),(next_offset,limit_first,limit_second,measured_m1,expected['m1'])
  assert all(r[i]==initial[i] for i in (14,26,27))
  kind='completed' if expected['accepted'] else 'marker_80'
  lo,hi=m1_bounds.get(kind,(measured_m1,measured_m1));m1_bounds[kind]=(min(lo,measured_m1),max(hi,measured_m1))
  assert bytes(m[0xC600:0xC700])==expected['buffer'],(next_offset,limit_first,limit_second,expected)
  answer=expected['accumulator'];flags=logical_flags(answer)
  assert (r[A],r[F],r[H]*256+r[L],r[B],r[C],r[D],r[E],r[SP])==(answer,flags,0x1357,expected['length'],expected['mask'],0x24,0x7A,0x8000)
  assert r[8:12]==initial[8:12] and r[18:24]==initial[18:24]
  alt=(expected['length'],0x42|(expected['length']&0x28)) if expected['accepted'] else (expected['previous_accumulator'],logical_flags(expected['previous_accumulator']))
  assert tuple(r[16:18])==alt,(next_offset,r[16:18],expected)
  assert set(m.writes[:2])=={(0x7FFD,0x13),(0x7FFC,0x57)} and m.writes[2:]==[(0xC600+offset,value) for offset,value in expected['written']],m.writes[:8]
  cases+=1;outcomes['completed' if expected['accepted'] else 'marker_80']+=1;codes.update(value for offset,value in expected['written']);wrap_cases+=next_offset==4
 # Проверка каждого 16-битного слова на каждой оси при исходно заданных порогах, включая точное 80 в старшем байте.
 for axis in (0,2):
  for value in range(65536):
   buffer=bytearray(256);buffer[axis]=value&255;buffer[axis+1]=value>>8;check(buffer,9,123,87)
 # Проверка каждого порога на всех байтовых координатах при нулевых старших байтах.
 for limit in range(256):
  for value in range(256):
   buffer=bytearray(256);buffer[:4]=bytes((value,0,value,0));check(buffer,9,limit,limit)
 # Проверка раннего отказа в каждой допустимой позиции без переписывания оставшейся части буфера.
 for count in (1,2,11,32,50):
  for failed in range(count):
   buffer=bytearray((i*37+failed)&255 for i in range(256))
   for index in range(count):buffer[5*index:5*index+4]=bytes((0,0,0,0))
   buffer[5*failed+1]=128;check(buffer,4+5*count,100,80)
 rng=random.Random(0xDF46)
 for _ in range(2048):check(bytes(rng.randrange(256) for i in range(256)),4+5*rng.randrange(1,51),rng.randrange(256),rng.randrange(256))
 # Проверка всех нештатных счётчиков и пустого входа, чтение и запись остаются в странице C6 с оборачиванием L.
 for next_offset in range(256):check(bytes(256),next_offset,123,87)
 report=dict(passed=True,cases=cases,outcomes=dict(outcomes),codes=sorted(codes),all_coordinate_words_on_both_axes=True,all_byte_thresholds_and_coordinates=True,all_modular_counters_checked=True,empty_offset_04_cases=wrap_cases,exact_main_alternate_and_index_registers=True,exact_partial_writes_and_cpu_stack=True,independent_coordinate_and_modular_buffer_model=True,irq_executed=False,native_execution=False,assembly_executed=False,face_dispatch_not_executed=True,direct_full_M1_and_R_checked=True,I_IM_IFF_preservation_checked=True,observed_M1_bounds=m1_bounds,complete_joint_input_product_exhausted=False)
 (ROOT/'Tools/Disasm/Reports/PreviewVertexClassVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


def inspect_write_page():
 """Статическое сохранение H, ../../../Docs/PreviewVertexClass.md#область-косвенной-записи."""
 import re
 from hashlib import sha256
 reports=ROOT/'Tools/Disasm/Reports'
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 assert sha256(disk).hexdigest()==manifest['sha256']
 entries={row['slot']:row for row in manifest['entries']}
 flow=json.loads((reports/'ControlFlow.json').read_bytes())
 code={row['address']:row for region in flow if region['name']=='D3D'
       for row in region['instructions'] if 0xDF46<=row['address']<0xDFA6}
 # Сверка физических инструкций до анализа передачи старшего байта адреса.
 for row in code.values():
  start=entries[row['slot']]['offset']+row['offset'];raw=bytes.fromhex(row['hex'])
  assert disk[start:start+len(raw)]==raw
 unchanged={'PUSH HL','XOR A',"EX AF,AF'",'LD A,(#D90D)','SUB #04','LD B,A',
  'LD C,#00','LD A,(HL)','CP #80','AND A','DEC L','INC L','CP #FF',
  'LD A,C','RLCA','XOR #F0','OR C','LD (HL),A','OR (HL)','LD A,L','CP B','RET',
  'SET 0,C','SET 1,C','SET 2,C','SET 3,C'}
 pending=[(0xDF46,None)];visited=set();writes=set()
 # Обход обеих ветвей без предположений о флагах, координатах и счётчике.
 while pending:
  pc,high=pending.pop()
  if (pc,high) in visited:continue
  visited.add((pc,high));assert pc in code
  row=code[pc];op=row['operation']
  branch=re.fullmatch(r'(JR|JP) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})',op)
  if op=='LD HL,#C601':high=0xC6
  elif op=='POP HL':high=None
  else:assert branch or op in unchanged,('Неучтённая передача H',pc,op)
  if op=='LD (HL),A':
   assert high==0xC6;writes.add(pc)
  if op=='RET':continue
  if branch:
   pending.append((int(branch[3],16),high))
   if branch[2] is None:continue
  pending.append((pc+len(bytes.fromhex(row['hex'])),high))
 assert {pc for pc,_ in visited}==set(code)
 assert writes=={0xDF95}
 report=dict(passed=True,original_disk_sha256=manifest['sha256'],
  original_instructions_physically_checked=len(code),all_local_instructions_reached=True,
  conditional_branches_both_followed=True,initial_H_unknown=True,
  own_indirect_write_sites=sorted(writes),own_indirect_write_domain_inclusive=[0xC600,0xC6FF],
  arbitrary_flags_coordinates_and_counter=True,termination_or_semantic_result_proved=False,
  scope='Только исходный DF46..DFA5 при входе DF46, без изменения инструкций и вмешательства IRQ/NMI. PUSH HL пишет в CPU-стек, его область здесь не ограничивается.',
  CPU_executed=False,assembly_executed=False,native_execution=False)
 (reports/'PreviewVertexClassWritePageInspection.json').write_text(
  json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2));return report


if __name__=='__main__':main()
