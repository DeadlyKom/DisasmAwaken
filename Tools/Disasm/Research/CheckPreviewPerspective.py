"""Исходная перспектива, независимое деление и физические записи через рабочий SP."""
from pathlib import Path
import collections,hashlib,json,random,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,H,L,B,C,D,E,PC,SP,R,I,IFF,IM
from PackedRefreshTrace import PackedRefreshTrace
from Analyze import payload
from CheckPreviewCoordinateMultiply import Memory
from PreviewPerspectiveOracle import project,registers


def main():
 raw=payload(6);m=Memory([0]*65536);m[0xC000:0xC000+len(raw)]=raw;s=Simulator(m)
 initial=get_registers({'SP':0xC604,'HL':0x3FFF,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 cases=0;reasons=collections.Counter();exponents=collections.Counter()
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
 opcode_rows=[]
 for region in flow:
  if region['name']=='D3D':
   for row in region['instructions']:
    if 0xDA14<=row['address']<0xDBD9:
     code=bytes.fromhex(row['hex']);size=2 if code[0] in (0xCB,0xDD,0xED,0xFD) else 1
     opcode_rows.append(dict(address=row['address'],hex=code[:size].hex()))
 trace=PackedRefreshTrace(opcode_rows,0);refresh_costs=collections.defaultdict(collections.Counter);seeds=set()
 def word(pointer,value):m[pointer]=value&255;m[pointer+1]=value>>8
 def check(vertex,base,exponent,centres=(0,0)):
  nonlocal cases
  expected=project(vertex,base,exponent,centres);stack=0xC604+5*(cases%11);old=bytes((j*37+cases*11)&255 for j in range(8))
  m.recording=False;m[stack-6:stack+2]=old
  # Подготовка только исходных операндов реального проектора, сам делитель не подменяется.
  for pointer,value in zip((0xDA16,0xDA38,0xDAF6,0xDAE7,0xDBA5),(*base,*centres)):word(pointer,value)
  for pointer in (0xDA20,0xDA3B,0xDAF9):m[pointer]=6-exponent
  s.registers[:]=initial;r=s.registers;r[A]=vertex[0];r[E]=vertex[1];r[D]=vertex[2];r[SP]=stack;m.recording=True;m.writes=[]
  seed=cases&255;r[R]=seed;r[PC]=0xDA14;seeds.add(seed)
  trace.initial_r=seed;trace.m1=trace.steps=0;trace.prefix_counts.clear()
  # Проверка каждой команды ветвей проекции, изменяемые операнды отдельно сопоставляет числовая модель.
  for _ in range(10000):
   pc=r[PC]
   if pc==0x3FFF:break
   trace.before(m,pc,r[R]);s.run();trace.after(r[R])
  else:raise AssertionError(('Не завершена проекция',vertex,base,exponent))
  trace.finish(r[R]);refresh_costs[expected['reason']][trace.m1]+=1
  assert r[R]==(seed&128)|((seed+trace.m1)&127)
  assert all(r[index]==initial[index] for index in (I,IFF,IM))
  actual=(m[stack-2]+256*m[stack-1],m[stack-4]+256*m[stack-3])
  assert actual==(expected['first'],expected['second']),(vertex,base,exponent,centres,expected,actual)
  assert r[SP]==stack+5 and r[H]*256+r[L]==0x3FFF
  assert (r[B],r[C],r[D],r[E])==(0x36,0xC9,vertex[2],vertex[1]) and r[8:12]==initial[8:12]
  assert bytes(m[stack-6:stack-4])==old[:2] and bytes(m[stack:stack+2])==old[6:8]
  targets=set(range(stack-4,stack))
  if expected['valid']:
   targets.update(range(stack-6,stack-4));targets.update((0xDBB6,0xDBB7,0xDBC0,0xDBC1))
   assert m[0xDBB6]+256*m[0xDBB7]==expected['second'] and m[0xDBC0]+256*m[0xDBC1]==stack-6 and len(m.writes)==10
  else:assert len(m.writes)==4
  assert {pointer for pointer,value in m.writes}==targets
  # После заключительного EXX рабочий HL' содержит следующий адрес выходного стека.
  assert r[22]*256+r[23]==stack+5
  context=registers(vertex,base,exponent,centres,stack,old[0]+256*old[1])
  assert (r[A],r[F])==context['af'],(vertex,base,exponent,centres,expected,tuple(r[:8]),context)
  assert tuple(r[16:18])==context['alt_af'],(vertex,base,exponent,centres,expected,tuple(r[16:24]),context)
  assert (r[18]*256+r[19],r[20]*256+r[21])==(context['alt_bc'],context['alt_de']),(vertex,base,exponent,centres,expected,tuple(r[16:24]),context)
  cases+=1;reasons[expected['reason']]+=1;exponents[exponent]+=1
 # Проверка всех слов глубины при нулевых локальных координатах.
 for depth in range(65536):check((0,0,0),(depth,0,0),1)
 # Проверка всех слов первой координаты на трёх знаменателях и второй координаты на знаменателе 3.
 for depth in (1,256,32767):
  for coordinate in range(65536):check((0,0,0),(depth,coordinate,0),1)
 for coordinate in range(65536):check((0,0,0),(3,0,coordinate),1)
 # Проверка знакового расширения каждого локального байта при всех шести масштабах.
 for exponent in range(1,7):
  for value in range(256):
   for vertex in ((value,0,0),(0,value,0),(0,0,value)):
    for base in ((1500,0,0),(0,0,0),(32767,32767,32768),(65535,65535,65535)):check(vertex,base,exponent,(0x8C00,0x5000))
 rng=random.Random(0xDA14)
 for _ in range(4096):check(tuple(rng.randrange(256) for j in range(3)),tuple(rng.randrange(65536) for j in range(3)),rng.randrange(1,7),tuple(rng.randrange(65536) for j in range(2)))
 assert len(seeds)==256
 report=dict(passed=True,cases=cases,reasons=dict(reasons),exponents=dict(exponents),all_depth_words=True,all_first_axis_words_at_depths=[1,256,32767],all_second_axis_words_at_depth=3,all_local_bytes_at_six_scales=True,independent_signed_division_and_rejection_formula=True,exact_output_words_and_write_boundaries=True,real_working_sp_and_indirect_continuation=True,main_bc_de_hl_and_index_context_checked=True,exact_af_and_alternate_registers_checked=True,whole_vertex_group_not_executed=True,irq_executed=False,native_execution=False,assembly_executed=False,original_projection_sha256=hashlib.sha256(raw[0x1A14:0x1BD9]).hexdigest())
 report.update(all_initial_R_values_across_fixtures=True,every_instruction_R_step_checked=True,
  immutable_opcode_and_prefix_bytes_checked=True,final_mutable_operands_checked_by_existing_oracles=True,
  full_M1_by_outcome={reason:dict(min=min(costs),max=max(costs),distinct=len(costs)) for reason,costs in refresh_costs.items()},
  data_dependent_M1_not_a_fixed_cost=True)
 (ROOT/'Tools/Disasm/Reports/PreviewPerspectiveVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


def inspect_work_stack_write_domains(*, read_domains=False, write=True):
 """Аффинные смещения рабочего SP, ../../../Docs/PreviewPerspective.md#области-записи-рабочего-стека."""
 import re
 from PreviewModelGroups import records
 reports=ROOT/'Tools/Disasm/Reports'
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
 entries={row['slot']:row for row in manifest['entries']}
 flow=next(region['instructions'] for region in json.loads((reports/'ControlFlow.json').read_bytes()) if region['name']=='D3D')
 code={row['address']:row for row in flow if 0xDA14<=row['address']<0xDBD9}
 for row in code.values():
  raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
  assert disk[offset:offset+len(raw)]==raw
 literals={0xDBAB:0xFFFD,0xDBB9:9,0xDBC8:9,0xDBD2:9}
 mutations=json.loads((reports/'ModifiedCode.json').read_bytes())
 changed={address for row in mutations if row['target_region']=='D3D'
          for address in range(row['target'],row['target']+row['size'])}
 # Проверка неизменяемых констант, прочие непосредственные HL считаются неизвестными данными.
 for pc,value in literals.items():
  assert code[pc]['operation']==f'LD HL,#{value:04X}'
  assert not {pc+1,pc+2}&changed
 def signed(value):return ((value+32768)&65535)-32768
 # HL представлен парой (коэффициент при входном p, смещение), None означает неизвестное слово.
 pending=[(0xDA14,0,None,None)];visited=set();stores={};reads={};exit_offsets=set()
 def record(pc,low,high):stores.setdefault(pc,set()).add((low,high))
 while pending:
  pc,delta,hl,target=pending.pop();state=(pc,delta,hl,target)
  if state in visited:continue
  visited.add(state);operation=code[pc]['operation']
  if operation in ('LD B,(HL)','LD C,(HL)'):
   assert delta==-2 and hl is not None and hl[0]==1
   reads.setdefault(pc,set()).add(hl[1])
  if operation.startswith('PUSH '):
   record(pc,delta-2,delta-1);delta-=2
  if pc in literals:hl=(0,signed(literals[pc]))
  elif operation=='ADD HL,SP':
   assert hl is not None and hl[0]==0,(hex(pc),hl)
   hl=(1,signed(hl[1]+delta))
  elif operation=='LD SP,HL':
   assert hl is not None and hl[0]==1,(hex(pc),hl)
   delta=hl[1]
  elif operation in ('DEC HL','INC HL'):
   if hl is not None:hl=(hl[0],signed(hl[1]+(1 if operation=='INC HL' else -1)))
  elif (operation.startswith(('LD HL,','LD H,','LD L,','ADD HL,','ADC HL,','SBC HL,'))
        or operation in ('EXX','EX DE,HL')):
   hl=None
  elif re.fullmatch(r'(?:INC|DEC|RL|RR|RLC|RRC|SLA|SRA|SRL|SLL) [HL]',operation):
   hl=None
  elif re.fullmatch(r'(?:SET|RES) \d,[HL]',operation):hl=None
  if pc==0xDBB2:
   assert operation=='LD (#DBC0),HL' and hl==(1,-6)
   target=-6
  if pc==0xDBBE:
   assert operation=='LD (#0000),BC' and target==-6
   record(pc,target,target+1)
  if operation=='JP (HL)':
   exit_offsets.add(delta);assert delta==5
   continue
  if pc in (0xDA1F,0xDA3A,0xDAF8):
   # Развёртывание предусмотренного изменяемого JR для показателей масштаба 1..6.
   assert operation==f'JR #{pc:04X}'
   for address in range(pc+2,pc+7):assert code[address]['operation']=='ADD HL,HL'
   for skip in range(6):pending.append((pc+2+skip,delta,hl,target))
   continue
  # Проверка отсутствия иных операций стека и вызовов в исходном теле.
  assert not operation.startswith(('CALL ','RST ','RET','POP ')),operation
  if 'SP' in operation:assert operation in ('ADD HL,SP','LD SP,HL'),operation
  branch=re.fullmatch(r'(JR|JP) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})',operation)
  if branch:
   destination=int(branch[3],16);assert destination in code
   pending.append((destination,delta,hl,target))
   if branch[2] is None:continue
  elif operation.startswith('DJNZ '):
   destination=int(operation[6:],16);assert destination in code
   pending.append((destination,delta,hl,target))
  following=pc+len(bytes.fromhex(code[pc]['hex']));assert following in code
  pending.append((following,delta,hl,target))
 expected={0xDAEA:{(-2,-1)},0xDBB8:{(-4,-3)},0xDBC4:{(-2,-1)},
           0xDBC7:{(-4,-3)},0xDBD1:{(-4,-3)},0xDBBE:{(-6,-5)}}
 assert stores==expected and exit_offsets=={5},(stores,exit_offsets)
 assert reads=={0xDBAF:{-5},0xDBB1:{-6}}
 assert {state[0] for state in visited}==set(code)
 entry=entries[6];raw=disk[entry['offset']:entry['offset']+entry['length']]
 model_bounds=[]
 for model_offset in range(0,44,2):
  model=records(raw,model_offset);count=model['vertices'];assert count>0
  last_p=0xC604+5*(count-1);assert last_p<=0xC6FF
  model_bounds.append(dict(model_offset=model_offset,pointer=model['pointer'],vertices=count,
   first_p=0xC604,last_p=last_p,own_write_bounds_inclusive=[0xC5FE,last_p-1]))
 report=dict(passed=True,original_disk_sha256=manifest['sha256'],original_instructions_physically_checked=len(code),
  all_local_instructions_reached=True,conditional_branches_both_followed=True,
  data_HL_unknown_except_four_stable_stack_constants=True,
  stores=[dict(address=pc,operation=code[pc]['operation'],relative_to_entry_SP=sorted(spans)) for pc,spans in sorted(stores.items())],
  own_write_domain_relative_to_entry_SP=[-6,-1],all_exit_SP_offsets=[5],
  configured_scale_JR_sites=[0xDA1F,0xDA3A,0xDAF8],allowed_scale_exponents=[1,2,3,4,5,6],
  mutable_preserve_target_writer=0xDBB2,mutable_preserve_target_operand=0xDBC0,
  single_vertex_domain_for_arbitrary_C6_cursor_inclusive=[0xC5FA,0xC6FE],
  original_22_model_cursor_profiles=model_bounds,
  assumptions=['Вход с DA14, неизменённые инструкции кроме предусмотренных изменяемых операндов.',
   'IRQ/NMI не вмешиваются, p-6..p-1 доступны, они не перекрывают исполняемые инструкции.',
   'Четыре константы FFFD/0009 сохраняются, все другие загружаемые данные HL считаются неизвестными.',
   'Три JR масштабирования настроены для показателей 1..6, дисковые самопереходы не выдаются за рабочие значения.'],
  whole_group_stack_restore_or_all_external_writers_proved=False,CPU_executed=False,
  assembly_executed=False,native_execution=False)
 if read_domains:
  report.update(reads=[dict(address=pc,operation=code[pc]['operation'],relative_to_entry_SP=sorted(offsets))
                      for pc,offsets in sorted(reads.items())],
                own_data_reads_relative_to_entry_SP=[-6,-5])
 if write:
  (reports/'PreviewPerspectiveWorkStackDomainsInspection.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
  print(json.dumps(dict(passed=True,instructions=len(code),store_sites=len(stores),relative_write_domain=[-6,-1])))
 return report


if __name__=='__main__':main()
