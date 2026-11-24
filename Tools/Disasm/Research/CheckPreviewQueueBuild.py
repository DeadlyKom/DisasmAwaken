"""Полный исходный обход EC28 до восстановления SP, независимая очередь и все помощники."""
from pathlib import Path
import json,sys,random,struct,collections
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,H,L,D,E,PC,SP
from Analyze import payload
from CheckPreviewCoordinateMultiply import Memory
from CheckPreviewTransform import COEFFICIENTS
from CheckWorldSignature import logical_flags
from PreviewQueueOracle import build
from CheckPreviewFrame import FrameRefreshTrace


def main():
 raw=payload(6);initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 cases=synthetic=accepted=0;reasons=collections.Counter();lengths=collections.Counter()
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes());opcode_rows=[]
 for region in flow:
  if region['name']!='D3D':continue
  for row in region['instructions']:
   code=bytes.fromhex(row['hex']);size=4 if code[:2] in (b'\xdd\xcb',b'\xfd\xcb') else 2 if code[0] in (0xCB,0xDD,0xED,0xFD) else 1
   opcode_rows.append(dict(address=row['address'],hex=code[:size].hex()))
 trace=FrameRefreshTrace(opcode_rows,0);seeds=set();costs=[];own_costs=[];empty_coefficient_counts=set()
 def check(records,matrix,header_overrides=None):
  nonlocal cases,synthetic,accepted
  overrides=header_overrides or {};pool=bytes((j*37+cases*11)&255 for j in range(256));expected=build(raw,records,matrix,pool,header_overrides=overrides)
  m=Memory([0]*65536);m[0xC000:0xC000+len(raw)]=raw;m[0xC700:0xC800]=list(pool)
  # Подготовка существующего исходного списка по фиксированному шагу 64, дополнительные записи только фикстура RAM.
  for index,(coords,model,angles) in enumerate(records):
   address=0xCDC0+64*index;m[address:address+64]=[(j*13+index)&255 for j in range(64)];m[address:address+10]=list(struct.pack('<3H4B',*coords,model,*angles))
  low=(128,129,254,255)[cases%4];end=0xCDC0+64*len(records);m[end]=low;m[end+1]=128
  for row in range(3):
   for column in range(3):m[0xC20D+2*(3*column+row)]=matrix[row][column]
  m[0xC200:0xC203]=[3,5,7];m[0xCF02]=0xA5;m[0xCF03]=0x5A;m[0xCEFA]=0xA7;m[0xCEFB]=0x5B;m[0x7FFE:0x8000]=[255,63]
  for address,value in overrides.items():m[address]=value
  s=Simulator(m);s.registers[:]=initial;s.registers[PC]=0xEC28;m.recording=True;m.writes=[];visited=[]
  r=s.registers;seed=cases&255;r[15]=seed;r[14]=seed^0xA5;r[27]=seed%3;before=r.copy();seeds.add(seed)
  trace.initial_r=seed;trace.m1=trace.steps=0;trace.prefix_counts.clear();own=0
  for _ in range(30000):
   pc=s.registers[PC]
   if pc==0xEEEE:break
   if 0xEC28<=pc<0xEDB0:own+=2 if trace.instructions[pc][0] in (0xCB,0xDD,0xED,0xFD) else 1
   if pc==0xECB0:visited.append(s.registers[H]*256+s.registers[L])
   trace.before(m,pc,s.registers[15]);s.run();trace.after(s.registers[15])
  else:raise AssertionError(('instruction_limit',records,matrix,hex(s.registers[PC])))
  terminal=0xCDC0+64*expected['terminal'];marker=m[terminal]+256*m[terminal+1];r=s.registers
  trace.finish(r[15]);costs.append(trace.m1);own_costs.append(own)
  if not records:
   special_count=sum(value==128 for row in matrix for value in row)
   assert trace.m1==own==56+special_count;empty_coefficient_counts.add(special_count)
  assert (r[14],r[26],r[27])==(before[14],before[26],before[27])
  assert visited==[0xCDC0+64*i for i in range(expected['terminal']+1)]
  assert (r[A],r[F],r[H]*256+r[L],r[D]*256+r[E],r[2]*256+r[3],r[SP])==(marker&255,logical_flags(marker&255)|16,marker,expected['de'],expected['bc'],terminal+2),(records,matrix,expected['reasons'],tuple(r[:8]),expected['de'],expected['bc'])
  assert bytes(m[0xC700:0xC800])==expected['pool'] and m[0xCF02]==expected['head'] and m[0xCF03]==expected['free']
  assert m[0xC21E:0xC221]==list(expected['params']) and (m[0xCEFA],m[0xCEFB])==(expected['flags'],expected['model_offset'])
  assert [m[p]+256*m[p+1] for p in (0xDAF6,0xDA38,0xDA16)]==expected['results']
  assert r[8]*256+r[9]==expected['ix'] and r[10]*256+r[11]==expected['iy']
  assert r[16:24]==[*expected['alt_af'],0,64,expected['alt_de']>>8,expected['alt_de']&255,terminal>>8,terminal&255]
  for row in range(3):
   for column in range(3):assert m[COEFFICIENTS[row][column]]==(129 if matrix[row][column]==128 else matrix[row][column])
  allowed=set(range(0xC700,0xC800))|set(range(0xCEFA,0xCF04))|set(range(0xC21E,0xC221))|set(range(0x7FFA,0x7FFE))|{0xEEEF,0xEEF0,0xEB7C,0xEB7D,0xED5C,0xEDC4,0xEDFD}
  for pointers in COEFFICIENTS:allowed.update(pointers)
  for pointer in (0xEB7F,0xEB8D,0xEBA0,0xDAF6,0xDA38,0xDA16):allowed.update((pointer,pointer+1))
  assert all(pointer in allowed for pointer,value in m.writes)
  assert m[0xEEEF:0xEEF1]==[254,127] and m[0x7FFE:0x8000]==[255,63]
  wanted=before.copy();wanted[:8]=[marker&255,logical_flags(marker&255)|16,expected['bc']>>8,expected['bc']&255,expected['de']>>8,expected['de']&255,marker>>8,marker&255]
  wanted[8:12]=[expected['ix']>>8,expected['ix']&255,expected['iy']>>8,expected['iy']&255];wanted[SP]=terminal+2
  wanted[15]=(seed&128)|((seed+trace.m1)&127);wanted[16:24]=[*expected['alt_af'],0,64,expected['alt_de']>>8,expected['alt_de']&255,terminal>>8,terminal&255];wanted[PC]=0xEEEE
  assert all(r[index]==wanted[index] for index in range(len(r)) if index!=25)
  # Исполнение настоящего восстановления CPU-стека, рисующий проход после EEF1 не начинается.
  # Проверка отдельной одной M1 восстановления, последующее рисование не включено в договор построителя.
  before_restore=r[15];assert bytes(m[0xEEEE:0xEEF1])==bytes((0x31,0xFE,0x7F))
  s.run();assert r[PC]==0xEEF1 and r[SP]==0x7FFE and r[15]==(before_restore&128)|((before_restore+1)&127)
  reasons.update(expected['reasons']);lengths[len(records)]+=1;accepted+=len(expected['accepted']);cases+=1;synthetic+=bool(overrides)
 identity=((127,0,0),(0,127,0),(0,0,127));matrices=(identity,((0,0,0),)*3,((129,0,0),(0,129,0),(0,0,129)),((127,127,127),)*3,((0,127,0),(129,0,0),(0,0,127)))
 vectors=((0,0,1500),(0,0,0),(0,0,8191),(0,0,8192),(28672,0,1),(0,28672,1),(0,0,28672),(32768,0,1),(32896,0,1),(65535,65535,1500))
 # Проверка всех 11 исходных моделей и различных матриц без изменения оригинальных заголовков.
 for model in range(11):
  for matrix in matrices:
   for index,coords in enumerate(vectors):check([(coords,4*model,(0,index&255,0) if index&1 else (1,2,3))],matrix)
 rng=random.Random(0xEC28)
 for _ in range(1024):
  records=[(tuple(rng.randrange(65536) for j in range(3)),4*rng.randrange(11),tuple(rng.randrange(256) for j in range(3))) for i in range(rng.randrange(5))]
  check(records,tuple(tuple(rng.randrange(256) for j in range(3)) for i in range(3)))
 # Проверка принятой цепочки из четырёх объектов и подготовленных масштабов 1..6, бит 7 заголовка только синтетическая фикстура.
 records=[((0,second,depth),0,(0,i,0)) for i,(second,depth) in enumerate(((10,1500),(30,1700),(20,1200),(0,1600)))]
 pointer=int.from_bytes(raw[0x1000:0x1002],'little')
 for exponent in range(1,7):
  for flag in (0,128):check(records,identity,{pointer+1:exponent|flag})
 # Проверка каждого числа замен коэффициента 80 на 81 при немедленном конечном маркере.
 for special_count in range(10):
  coefficients=[128]*special_count+[0]*(9-special_count)
  check([],tuple(tuple(coefficients[row*3:row*3+3]) for row in range(3)))
 report=dict(passed=True,cases=cases,synthetic_header_cases=synthetic,accepted_objects=accepted,record_count_fixtures=dict(lengths),reasons=dict(reasons),all_11_original_model_headers=True,real_transform_bounds_queue_and_sp_restore=True,independent_functional_queue_and_register_oracle=True,dirty_unused_nodes_preserved=True,exact_write_boundaries_checked=True,real_cpu_return_bytes_preserved=True,rendering_pass_not_executed=True,irq_executed=False,native_execution=False,assembly_executed=False)
 assert seeds==set(range(256)) and empty_coefficient_counts==set(range(10))
 report.update(all_initial_R_values=True,every_instruction_R_checked_to_restore_boundary=True,
  immutable_opcode_and_prefix_bytes_checked=True,mutable_immediate_operands_not_checked_each_step=True,
  all_registers_except_T_checked_to_restore_boundary=True,R_bit7_and_I_IM_preserved=True,IFF_stays_disabled=True,
  restore_is_separate_one_M1_step=True,render_queue_not_in_M1_count=True,
  empty_record_list_M1_formula='56+number_of_original_coefficient_80_bytes',all_coefficient_80_counts_0_through_9=True,
  full_M1_to_EEEE_observed=dict(min=min(costs),max=max(costs)),own_M1_to_EEEE_observed=dict(min=min(own_costs),max=max(own_costs)),
  independent_whole_build_M1_oracle=False)
 (ROOT/'Tools/Disasm/Reports/PreviewQueueBuildVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


def inspect_saved_stack_write_domains():
 """Символьный SP временного кадра, ../../../Docs/PreviewQueueBuild.md#область-временного-кадра-cpu."""
 import re
 from hashlib import sha256
 reports=ROOT/'Tools/Disasm/Reports'
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 assert sha256(disk).hexdigest()==manifest['sha256']
 entries={row['slot']:row for row in manifest['entries']}
 source_map=json.loads((reports/'SourceMap.json').read_bytes())
 flow=next(region['instructions'] for region in json.loads((reports/'ControlFlow.json').read_bytes()) if region['name']=='D3D')
 def original_code(name):
  owner,=[row for row in source_map if row['path']=='Source/D3D/'+name+'.asm' and row['kind']=='code']
  code={row['address']:row for row in flow if row['slot']==owner['slot'] and owner['offset']<=row['offset']<owner['offset']+owner['length']}
  for row in code.values():
   raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
   assert disk[offset:offset+len(raw)]==raw
  return code
 code=original_code('BuildPreviewQueue')
 helpers={name:original_code(name) for name in ('TransformPreviewCoords','MultiplyPreviewCoordinate','CheckPreviewBounds')}
 # Проверка помощников, их числовой SP не создаёт кадр CPU и не меняет сохранённый операнд.
 for name,body in helpers.items():
  for row in body.values():
   operation=row['operation']
   assert not operation.startswith(('PUSH ','POP ','CALL ','RST ','RET')),(name,operation)
   assert operation not in ('EX (SP),HL','EX (SP),IX','EX (SP),IY')
   if operation.startswith('LD ('):
    target=re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)',operation)
    assert target,(name,operation)
    address=int(target[1],16);size=1 if target[2]=='A' else 2
    assert not set(range(address,address+size))&{0xEEEF,0xEEF0}
   if name=='CheckPreviewBounds':assert 'SP' not in operation
 assert code[0xECA3]['operation']=='LD (#EEEF),SP'
 assert code[0xED0A]['operation']=='LD IY,#ED11'
 assert code[0xED0E]['operation']==f"JP #{min(helpers['TransformPreviewCoords']):04X}"
 assert code[0xED62]['operation']=='LD SP,(#EEEF)'
 # Обход графа с точным смещением относительно входного SP либо неизвестным значением.
 pending=[(min(code),0,False)];visited=set();pushes={};continuations={}
 while pending:
  pc,delta,saved=pending.pop()
  state=(pc,delta,saved)
  if state in visited:continue
  visited.add(state)
  operation=code[pc]['operation']
  if pc==0xECA3:
   assert delta==0 and not saved
   saved=True
  elif operation=='LD SP,(#EEEF)':
   assert saved
   delta=0
  elif operation=='LD SP,HL':delta=None
  elif operation.startswith('PUSH '):
   assert delta in (0,-2),(hex(pc),delta)
   pushes.setdefault(pc,set()).add((delta-2,delta-1));delta-=2
  elif operation.startswith('POP '):
   if delta is not None:delta+=2
  elif 'SP' in operation:
   raise AssertionError(('Неучтённая команда SP',hex(pc),operation))
  if pc==0xED0E:
   # Числовой SP трансформатора не переносится в известное смещение CPU-кадра.
   pending.append((0xED11,None,saved));continue
  if pc==0xED5B:
   # Изменяемый JR пропускает 0..5 однобайтовых ADD HL,HL для допустимых b=6..1.
   assert operation=='JR #ED5B'
   for target in range(0xED5D,0xED63):pending.append((target,delta,saved))
   continue
  branch=re.fullmatch(r'(JR|JP) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})',operation)
  if branch:
   target=int(branch[3],16)
   if target in code:pending.append((target,delta,saved))
   else:
    assert target==0xEEEE,(hex(pc),hex(target))
    continuations.setdefault(target,set()).add(delta)
   if branch[2] is None:continue
  next_pc=pc+len(bytes.fromhex(code[pc]['hex']))
  if next_pc in code:pending.append((next_pc,delta,saved))
  else:
   assert next_pc==min(helpers['CheckPreviewBounds']) and delta==0
   continuations.setdefault(next_pc,set()).add(delta)
 assert {state[0] for state in visited}==set(code)
 expected={pc for pc,row in code.items() if row['operation'].startswith('PUSH ')}
 assert set(pushes)==expected=={0xED66,0xED67,0xED7F,0xED93}
 assert pushes=={0xED66:{(-2,-1)},0xED67:{(-4,-3)},0xED7F:{(-4,-3)},0xED93:{(-4,-3)}}
 # Проверка единственной собственной записи через HL, входы прямо в середину пары загрузка-запись отсутствуют.
 assert {pc for pc,row in code.items() if row['operation'].startswith('LD (HL),')}=={0xED49}
 assert [code[pc]['operation'] for pc in (0xED45,0xED48,0xED49)]==['LD HL,#CEFA','OR (HL)','LD (HL),A']
 for row in code.values():
  branch=re.fullmatch(r'(?:JR|JP) (?:(?:NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})',row['operation'])
  if branch:assert int(branch[1],16) not in (0xED48,0xED49)
 # Проверка показателей всех 22 исходных указателей, без подмены заголовков RAM-фикстурами.
 entry=entries[6];payload_bytes=disk[entry['offset']:entry['offset']+entry['length']]
 original_headers=[]
 for index in range(22):
  pointer=int.from_bytes(payload_bytes[0x1000+2*index:0x1002+2*index],'little')
  assert 0xC000<=pointer<0xC000+len(payload_bytes)-1
  header=payload_bytes[pointer-0xC000:pointer-0xC000+2]
  exponent=header[1]&127;assert exponent in range(1,7)
  original_headers.append(dict(pointer_address=0xD000+2*index,target=pointer,
   original_header_hex=header.hex(),scale_exponent=exponent))
 report=dict(passed=True,original_disk_sha256=manifest['sha256'],
  build_instructions_physically_checked=len(code),helper_instructions_physically_checked={name:len(body) for name,body in helpers.items()},
  all_local_build_instructions_reached=True,conditional_branches_both_followed=True,
  push_sites=[dict(address=pc,operation=code[pc]['operation'],relative_to_entry_SP=sorted(spans)) for pc,spans in sorted(pushes.items())],
  own_stack_write_domain_relative_to_entry_SP=[-4,-1],saved_SP_captured_before_work_SP=True,
  own_nonstack_indirect_store=dict(address=0xED49,target=0xCEFA,operation='LD (HL),A'),
  helper_CPU_stack_accesses_absent=True,temporary_frame_released_before_bounds=True,
  allowed_model_scale_exponents=[1,2,3,4,5,6],original_model_pointer_headers=original_headers,
  assumptions=['Неизменённые инструкции и сохранённый операнд EEEF..EEF0, IRQ/NMI не вмешиваются.',
   'Входной CPU-стек допустим, его четыре временных байта не повреждают исполняемый код или данные алгоритма.',
   'TransformPreviewCoords возвращается по заданному IY согласно своему договору, его SP после возврата неизвестен.',
   'Показатель b выбранного заголовка в диапазоне 1..6, входы в середину не рассматриваются.'],
  scope='Собственные четыре PUSH начальной фазы BuildPreviewQueue до перехода к CheckPreviewBounds. Упаковка InsertPreviewQueue проверяется отдельно, весь игровой кадр и внешние писатели не включены.',
  CPU_executed=False,assembly_executed=False,native_execution=False)
 (reports/'PreviewQueueBuildSavedStackDomainsInspection.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(dict(passed=True,build_instructions=len(code),push_sites=len(pushes),relative_stack_domain=[-4,-1])))
 return report


def inspect_scale_jump_domains():
 """Три изменяемых JR, все байтовые заголовки и исходные указатели моделей."""
 from hashlib import sha256
 from skoolkit.simutils import B
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 assert sha256(disk).hexdigest()==manifest['sha256']
 entry=next(row for row in manifest['entries'] if row['slot']==6)
 raw=disk[entry['offset']:entry['offset']+entry['length']]
 assert raw==(ROOT/'Tools/Disasm/Extracted/Active/06_D3D.C.bin').read_bytes()
 flow_bytes=(ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
 code={row['address']:row for group in json.loads(flow_bytes) if group['name']=='D3D'
       for row in group['instructions']}
 jumps=(0xED5B,0xEDC3,0xEDFC)
 prefix={pc:row for pc,row in code.items() if 0xED4A<=pc<0xED5B}
 for pc,row in list(prefix.items())+[(pc,code[pc]) for pc in jumps]:
  opcode=bytes.fromhex(row['hex'])
  assert row['slot']==6 and raw[row['offset']:row['offset']+len(opcode)]==opcode
 for jump in jumps:
  assert raw[jump-0xC000:jump-0xC000+7]==bytes.fromhex('18 FE 29 29 29 29 29')
 class Writes(bytearray):
  recording=False
  def __setitem__(self,address,value):
   if self.recording:self.writes.append((address,value))
   super().__setitem__(address,value)
 profiles=[]
 for header in range(256):
  memory=Writes(65536);memory[0xC000:0xC000+len(raw)]=raw
  expected=bytearray(memory)
  exponent=header&127;displacement=(6-exponent)&255
  for jump in jumps:expected[jump+1]=displacement
  cpu=Simulator(memory,{'PC':0xED4A,'SP':0x5FF7,'BC':header*256+42,'HL':0x1357})
  memory.writes=[];memory.recording=True
  for _ in range(12):
   pc=cpu.registers[PC]
   if pc==0xED5B:break
   row=prefix[pc];opcode=bytes.fromhex(row['hex'])
   assert memory[pc:pc+len(opcode)]==opcode
   cpu.run()
  else:raise AssertionError('Не достигнут первый JR после записи операндов')
  assert cpu.registers[B]==exponent and cpu.registers[SP]==0x5FF7
  assert cpu.registers[H]*256+cpu.registers[L]==42
  assert memory==expected and memory.writes==[(jump+1,displacement) for jump in jumps]
  targets=[]
  for jump in jumps:
   cpu.registers[PC]=jump;memory.writes=[]
   cpu.run()
   target=(jump+2+(displacement if displacement<128 else displacement-256))&65535
   assert cpu.registers[PC]==target and not memory.writes and memory==expected
   assert (jump+2<=target<=jump+7)==(1<=exponent<=6)
   targets.append(target)
  profiles.append(dict(header=header,exponent=exponent,displacement=displacement,targets=targets))
 original_headers=[]
 for index in range(22):
  pointer=int.from_bytes(raw[0x1000+2*index:0x1002+2*index],'little')
  assert 0xC000<=pointer<0xC000+len(raw)-1
  size,header=raw[pointer-0xC000:pointer-0xC000+2]
  assert header&127 in (2,3)
  original_headers.append(dict(pointer_address=0xD000+2*index,target=pointer,
   size=size,header=header,displacement=profiles[header]['displacement'],
   jump_targets=profiles[header]['targets']))
 assert profiles[8]['targets']==list(jumps) and profiles[136]['targets']==list(jumps)
 report=dict(passed=True,original_disk_sha256=manifest['sha256'],
  source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
  control_flow_sha256=sha256(flow_bytes).hexdigest(),prefix_instructions=len(prefix),
  prefix_executions=256,jump_executions=768,original_model_pointer_headers=original_headers,
  safe_exponent_interval=[1,6],original_exponents=sorted({r['header']&127 for r in original_headers}),
  counterexamples=[profiles[i] for i in (0,7,8,136)],profiles=profiles,
  all_RAM_and_prefix_write_order_checked=True,target_instructions_executed=False,
  original_header_preservation_proved=False,queue_termination_proved=False,
  CPU_execution=True,assembly_executed=False,native_execution=False)
 (ROOT/'Tools/Disasm/Reports/PreviewScaleJumpDomainsVerification.json').write_text(
  json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(dict(passed=True,prefix_executions=256,jump_executions=768,
  original_model_pointers=22,original_exponents=report['original_exponents'])))
 return report


if __name__=='__main__':
 if sys.argv[1:]==['--inspect-scale-jumps']:inspect_scale_jump_domains()
 else:main()
