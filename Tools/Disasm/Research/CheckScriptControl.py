"""Исходные переходы сценария, восстановление SP и оба варианта условия."""
from pathlib import Path
import hashlib,json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,SP,PC,R
from CheckWorldSignature import logical_flags
from CheckGlyphRenderer import compare_flags
from CheckGeometryReturnEntries import Memory


def main():
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'));e=next(e for e in manifest['entries'] if e['slot']==5)
 source=(ROOT/(e['path']+'.sectors.bin')).read_bytes()
 # Проверка физического происхождения всей секторной области LANG перед исполнением.
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
 assert source==disk[e['offset']:e['offset']+e['allocated_length']]
 assert hashlib.sha256(source).hexdigest()==e['sectors_sha256']
 memory=Memory(65536);memory[0xC000:0xC000+len(source)]=source;sim=Simulator(memory)
 initial=get_registers({'SP':0x7FF0,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5C,'IX':0xB000,'IY':0x5C3A,
  '^HL':0xB802,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 def prepare(text,flag=0):
  sim.registers[:]=initial;memory[0xB000:0xB000+len(text)]=text
  memory[0x7FFE:0x8000]=bytes([255,63]);memory[0xC01C:0xC01E]=bytes([254,127]);memory[0xC028]=flag
 def run(entry,stops):
  r=sim.registers;r[PC]=entry
  memory.writes.clear();memory.recording=True
  for _ in range(4096):
   if r[PC] in stops:
    memory.recording=False
    return r[PC]
   sim.opcodes[memory[r[PC]]]()
  raise AssertionError(('limit',hex(entry),hex(r[PC])))
 conditions=lines=commands=0
 # Проверка всех слов при обоих направлениях условия, без исполнения следующей команды.
 for entry,inverse in ((0xC057,False),(0xC080,True)):
  for word in range(65536):
   prepare(b'x\r');memory[0xB800:0xB802]=word.to_bytes(2,'little');sim.registers[R]=word&255
   accepted=(word==0) if inverse else (word!=0)
   target=run(entry,{0xC00C,0xC061});r=sim.registers;v=(word&255)|(word>>8)
   assert target==(0xC00C if accepted else 0xC061)
   assert (r[A],r[F])==(v,logical_flags(v)) and r[2:13]==initial[2:13] and r[16:24]==initial[16:24]
   # Проверка локального R и отсутствия записей RAM до получателя условия.
   m1=9+int(inverse and not accepted)
   assert r[R]==((word&128)|((word+m1)&127)) and not memory.writes
   conditions+=1
 # Проверка поиска первой закрывающей скобки, включая вложенную скобку и CR перед блоком.
 for entry,word in ((0xC057,0),(0xC080,1)):
  for text,offset in ((b'x\r',0),(b'\rx\r',0),(b'{abc}tail\r',4),(b'\r{abc}tail\r',5),(b'{a{b}c}tail\r',4)):
   prepare(text);memory[0xB800:0xB802]=word.to_bytes(2,'little')
   assert run(entry,{0xC01B})==0xC01B;r=sim.registers
   assert r[8]*256+r[9]==0xB000+offset and r[SP]==initial[SP]
   assert r[2:8]==initial[2:8] and r[10:12]==initial[10:12] and r[16:24]==initial[16:24]
   assert not memory.writes
   conditions+=1
 # Проверка флага завершения строки для всех его байтов и разных длин строки.
 for flag in range(256):
  for prefix in (b'',b'abc',b'\x00x',b' '*31):
   prepare(prefix+b'\rZ',flag);sim.registers[R]=flag;target=run(0xC01B,{0xC010,0x3FFF});r=sim.registers
   assert target==(0xC010 if flag==0 else 0x3FFF)
   assert r[8]*256+r[9]==0xB001+len(prefix) and r[SP]==(0x7FFE if flag==0 else 0x8000)
   assert (r[A],r[F])==(flag,logical_flags(flag)) and r[2:8]==initial[2:8] and r[10:12]==initial[10:12] and r[16:24]==initial[16:24]
   # Проверка M1 на полном пропуске строки, включая DD-префиксы и конечный RET.
   m1=6*(len(prefix)+1)+4+(flag!=0)
   assert r[R]==(flag&128)|((flag+m1)&127)
   assert not memory.writes
   lines+=1
 # Проверка NUL, CR, пробела, неизвестного символа и всех 15 реальных команд диспетчера.
 records=[(memory[0xC932+3*i],memory[0xC933+3*i]+256*memory[0xC934+3*i]) for i in range(1,16)]
 handlers={h for _,h in records}
 for code in range(256):
  prepare(bytes([code,13,0]));sim.registers[R]=code;target=run(0xC00C,handlers|{0xC01B,0xC027,0x3FFF});r=sim.registers
  match=next(((i,h) for i,(c,h) in enumerate(records) if c==code),None)
  if code==0:
   assert target==0x3FFF and r[SP]==0x8000 and r[8]*256+r[9]==0xB000
   # Проверка M1 короткого пути Entry с NUL, включая ED и DD.
   assert r[R]==6
  elif code==32:
   assert target==0xC01B and r[SP]==0x7FFE and r[8]*256+r[9]==0xB001
  elif code==13:
   assert target==0xC027 and r[SP]==0x7FFE and r[8]*256+r[9]==0xB001
  elif match:
   i,h=match;assert target==h and r[SP]==0x7FFE and r[8]*256+r[9]==0xB001
   assert (r[H]*256+r[L],r[D]*256+r[E],r[B],r[C],r[A],r[F])==(h,3,15-i,0xC9,h&255,compare_flags(code,code))
  else:
   assert target==0xC01B and r[SP]==0x7FFC and r[8]*256+r[9]==0xB001
  commands+=1
 # Проверка независимости простых хвостовых команд и FinishScript от мусорного входного SP.
 for entry in (0xC08D,0xC0D5,0xC0D8,0xC10B):
  prepare(b'');sim.registers[R]=0xFF
  assert run(entry,{0xC00C})==0xC00C and sim.registers[:13]==initial[:13] and sim.registers[16:24]==initial[16:24]
  assert sim.registers[R]==0x80 and not memory.writes
  commands+=1
 prepare(b'');sim.registers[R]=0xFD
 assert run(0xC0E7,{0x3FFF})==0x3FFF
 assert sim.registers[R]==0x80 and not memory.writes
 assert sim.registers[SP]==0x8000 and sim.registers[:12]==initial[:12] and sim.registers[16:24]==initial[16:24];commands+=1
 # Проверка инициализации изменяемых операндов самим входом RunMarketScript.
 prepare(b'');memory[0xCA8F]=0;memory[0x7FF0:0x7FF2]=bytes([255,63]);memory[0xC028]=255
 # Проверка шести M1 инициализации отдельно от чтения первой команды.
 sim.registers[R]=0xFD
 assert run(0xC000,{0xC00C})==0xC00C
 assert sim.registers[R]==0x83
 assert run(0xC00C,{0x3FFF})==0x3FFF;r=sim.registers
 assert memory[0xC01C:0xC01E]==bytes([240,127]) and memory[0xC028]==0
 assert r[SP]==0x7FF2 and r[8]*256+r[9]==0xCA8F and (r[A],r[F])==(0,0x44)
 commands+=1
 report=dict(passed=True,condition_cases=conditions,line_cases=lines,command_cases=commands,
  method='original_script_control_instructions_and_command_dispatch_table',all_16_bit_conditions=True,
  first_closing_brace_without_nesting=True,nul_does_not_stop_skip_line=True,calls_stubbed=False,
  physical_disk_and_sector_hashes_checked=True,refresh_line_cases=lines,
  refresh_nul_m1=6,refresh_initializer_m1=6,all_refresh_values_in_line_cases=True,
  condition_local_M1_normal=9,condition_local_M1_inverse_accepted=9,
  condition_local_M1_inverse_rejected=10,finish_M1=3,tail_command_M1=1,
  no_own_RAM_writes_in_condition_skip_line_finish_and_tail_boundaries=True,
  condition_refresh_cases=131072,condition_word_and_R_full_joint_product=False,
  full_refresh_flag_length_cartesian_product=False,
  irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/ScriptControlVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


def check_original_market_scans():
 """Границы исходных пропусков CR и первой закрывающей скобки.

 Документация: ../../../Docs/ScriptControl.md#пропуски-в-исходном-marketscript
 """
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'))
 entry=next(row for row in manifest['entries'] if row['slot']==5)
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
 source=(ROOT/(entry['path']+'.sectors.bin')).read_bytes()
 assert source==disk[entry['offset']:entry['offset']+entry['allocated_length']]
 start=0xCA8F
 terminal=0xC000+source.index(0,0xA8F)
 assert terminal==0xCF17 and source[terminal-0xC001]==13
 class ReadMemory(Memory):
  def __getitem__(self,address):
   value=super().__getitem__(address)
   if self.recording and isinstance(address,int) and start<=address<0xD000:
    self.source_reads.append(address)
   return value
 memory=ReadMemory(65536)
 memory[0xC000:0xC000+len(source)]=source
 memory.source_reads=[]
 cpu=Simulator(memory)
 def prepare(cursor,flag=1):
  memory.recording=False
  memory.source_reads=[]
  memory[0x7FFE:0x8000]=bytes([255,63])
  memory[0xC01C:0xC01E]=bytes([254,127])
  memory[0xC028]=flag
  cpu.registers[:]=get_registers({'SP':0x7FF0,'IX':cursor,'IY':0x5C3A},None,False)
 def execute(pc):
  cpu.registers[PC]=pc
  memory.recording=True
  for _ in range(10000):
   if cpu.registers[PC]==0x3FFF:break
   cpu.run()
  else:raise AssertionError(('scan_limit',hex(pc),hex(cpu.registers[PC])))
  memory.recording=False
  assert cpu.registers[SP]==0x8000
  assert all(start<=address<=terminal for address in memory.source_reads)
 line_cases=[]
 # Проверка пропуска строки с любой позиции неизменённого потока до NUL.
 for cursor in range(start,terminal):
  prepare(cursor)
  execute(0xC01B)
  expected=0xC000+source.index(13,cursor-0xC000)+1
  assert cpu.registers[8]*256+cpu.registers[9]==expected<=terminal
  assert memory.source_reads==list(range(cursor,expected))
  line_cases.append(dict(cursor=cursor,after_CR=expected,read_bytes=len(memory.source_reads)))
 condition_cases=[]
 # Проверка всех исходных двоеточий и обратных условий, включая консервативные внутренние позиции.
 for offset,byte in enumerate(source[0xA8F:terminal-0xC000]):
  if byte not in (58,64):continue
  cursor=start+offset+1
  if cursor==terminal:continue
  prepare(cursor)
  execute(0xC061)
  pointer=cursor
  if source[pointer-0xC000]==123 or (source[pointer-0xC000]==13 and source[pointer+1-0xC000]==123):
   pointer=0xC000+source.index(125,pointer-0xC000+1)
  expected=0xC000+source.index(13,pointer-0xC000)+1
  assert cpu.registers[8]*256+cpu.registers[9]==expected<=terminal
  condition_cases.append(dict(token=chr(byte),cursor=cursor,after_scan=expected,
                              minimum_read=min(memory.source_reads),maximum_read=max(memory.source_reads)))
 # Проверка NUL до INC IX и положительный контроль наблюдения чтения секторного хвоста.
 prepare(terminal,0)
 execute(0xC00C)
 assert cpu.registers[8]*256+cpu.registers[9]==terminal and memory.source_reads==[terminal]
 prepare(terminal+1)
 cpu.registers[PC]=0xC010
 memory.recording=True
 cpu.run()
 memory.recording=False
 assert memory.source_reads==[terminal+1]
 assert bytes(memory[0xCA8F:0xD000])==source[0xA8F:0x1000]
 report=dict(passed=True,original_disk_sha256=manifest['sha256'],source_start=start,
             original_terminal=terminal,sector_suffix_start=terminal+1,
             all_nonterminal_cursor_line_cases=len(line_cases),line_cases=line_cases,
             condition_token_cases=len(condition_cases),condition_cases=condition_cases,
             terminal_not_consumed=True,suffix_read_positive_control_passed=True,
             original_script_and_suffix_unchanged=True,
             scans_with_original_prefix_cursors_read_no_sector_suffix=True,
             actual_command_boundary_reachability_proven=False,
             arbitrary_command_handlers_proven=False,global_suffix_unusedness_proven=False,
             irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/OriginalMarketScriptScanBoundsVerification.json').write_text(
  json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(dict(passed=True,line_cases=len(line_cases),condition_cases=len(condition_cases))))


def inspect_original_IX_writers():
 """Все писатели IX в LANG и ограниченный поиск заголовка от конца MarketScript.

 Документация: ../../../Docs/ScriptControl.md#изменения-ix-и-поиск-заголовков-ресурсов
 """
 import re
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'))
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
 entry=next(row for row in manifest['entries'] if row['slot']==5)
 source=(ROOT/(entry['path']+'.sectors.bin')).read_bytes()
 assert source==disk[entry['offset']:entry['offset']+entry['allocated_length']]
 maps=json.loads((ROOT/'Tools/Disasm/Reports/SourceMap.json').read_text('utf-8'))
 writers=[]
 for group in json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8')):
  for row in group['instructions']:
   if row['slot']!=5:continue
   raw=bytes.fromhex(row['hex'])
   assert source[row['offset']:row['offset']+len(raw)]==raw
   if not re.match(r'(?:LD IX(?:H|L)?,|(?:INC|DEC) IX(?:H|L)?$|POP IX$|ADD IX,|EX \(SP\),IX)',row['operation']):continue
   pc=row['address']
   category=('initialize_cursor' if pc==0xC000 else 'header_cursor_load' if pc in (0xC123,0xC139,0xC14F)
             else 'saved_cursor_restore' if row['operation']=='POP IX'
             else 'decimal_rewind' if row['operation']=='DEC IX' else 'advance_cursor')
   paths=[item['path'] for item in maps if item['slot']==5 and item['offset']<=row['offset']<item['offset']+item['length']]
   assert len(paths)==1
   writers.append(dict(pc=pc,operation=row['operation'],path=paths[0],category=category))
 assert len(writers)==27
 assert sum(row['category']=='header_cursor_load' for row in writers)==3
 assert sum(row['category']=='saved_cursor_restore' for row in writers)==4
 body=source[0xA8F:source.index(0,0xA8F)+1]
 assert b'+t' not in body and b'-t' not in body
 t_positions=[offset for offset,value in enumerate(body) if value==116]
 assert len(t_positions)==2 and all(body[p-2:p]==b'K.' for p in t_positions)
 class ResourceReadMemory(Memory):
  def __getitem__(self,address):
   value=super().__getitem__(address)
   if self.recording and isinstance(address,int) and 0xCF18<=address<0xD000:
    self.reads.append(dict(pc=self.cpu.registers[PC],address=address,value=value))
   return value
 memory=ResourceReadMemory(65536)
 memory[0xC000:0xD000]=source
 memory.reads=[]
 cpu=Simulator(memory)
 memory.cpu=cpu
 cursor=0xC000+source.index(b'9',0xA8F)
 profiles=[]
 # Проверка нулевого режима и всего префикса исходного CPIR в ненулевом режиме.
 for mode in (0,1):
  memory[0x7FFE:0x8000]=bytes([255,63])
  cpu.registers[:]=get_registers({'SP':0x7FFE,'IX':cursor,'^AF':mode<<8},None,False)
  cpu.registers[PC]=0xC10E
  memory.reads=[]
  memory.recording=True
  for steps in range(4096):
   r=cpu.registers
   if r[PC]==0x3FFF:break
   if r[PC]==0xC11D and r[H]*256+r[L]==0xD000:break
   cpu.run()
  else:raise AssertionError(('resource_prefix_limit',mode,hex(cpu.registers[PC])))
  memory.recording=False
  if mode==0:
   assert not memory.reads and cpu.registers[SP]==0x8000
   assert cpu.registers[8]*256+cpu.registers[9]==cursor
  else:
   assert [row['address'] for row in memory.reads]==list(range(0xCF18,0xD000))
   assert all(row['pc']==0xC11D and row['value']!=0x5F for row in memory.reads)
   assert cpu.registers[B]*256+cpu.registers[C]==0xFF18
   assert cpu.registers[PC]==0xC11D and cpu.registers[SP]==0x7FFC
   assert cpu.registers[8]*256+cpu.registers[9]==cursor+1
  profiles.append(dict(mode=mode,source_reads=memory.reads,stop_PC=cpu.registers[PC],steps=steps))
 assert bytes(memory[0xCA8F:0xD000])==source[0xA8F:0x1000]
 report=dict(passed=True,original_disk_sha256=manifest['sha256'],IX_writers=writers,
             writer_count=27,resource_prefix_profiles=profiles,resource_search_start=0xCF18,
             actual_suffix_bytes_compared_by_CPIR=232,resource_header_in_suffix=False,
             lower_t_property_occurrences=[0xCA8F+p for p in t_positions],
             original_script_has_unary_plus_t=False,original_script_has_unary_minus_t=False,
             nonzero_resource_mode_prepared=True,resource_full_return_executed=False,
             source_text_and_suffix_unchanged=True,all_saved_cursor_call_contracts_proven=False,
             global_suffix_unusedness_proven=False,irq_executed=False,
             assembly_executed=False,native_execution=False)
 (ROOT/'Tools/Disasm/Reports/LangIXWritersAndResourceScanVerification.json').write_text(
  json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(dict(passed=True,IX_writers=27,conditional_suffix_reads=232)))


def check_original_decimal_and_brackets():
 """Числовые суффиксы и скобки фактического MarketScript, без подстановки текста.

 Документация: ../../../Docs/ScriptControl.md#числа-и-скобки-исходного-потока
 """
 import re
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'))
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
 entry=next(row for row in manifest['entries'] if row['slot']==5)
 source=(ROOT/(entry['path']+'.sectors.bin')).read_bytes()
 assert source==disk[entry['offset']:entry['offset']+entry['allocated_length']]
 body=source[0xA8F:source.index(0,0xA8F)]
 class NumberMemory(Memory):
  def __getitem__(self,address):
   value=super().__getitem__(address)
   if self.recording and isinstance(address,int) and 0xCA8F<=address<0xD000:
    self.reads.append(address)
   return value
 memory=NumberMemory(65536)
 memory[0xC000:0xD000]=source
 memory.reads=[]
 cpu=Simulator(memory)
 cases=[]
 runs=list(re.finditer(rb'[0-9]+',body))
 assert runs and max(len(match[0]) for match in runs)<=5
 # Проверка всех исходных цифровых позиций, включая консервативные входы внутрь числа.
 for match in runs:
  for position in range(match.start(),match.end()):
   cursor=0xCA8F+position
   literal=body[position:match.end()]
   expected=int(literal)
   assert expected<=65535
   memory[0x7FFE:0x8000]=bytes([255,63])
   cpu.registers[:]=get_registers({'SP':0x7FFE,'IX':cursor},None,False)
   cpu.registers[PC]=0xC6EA
   memory.reads=[]
   memory.recording=True
   for _ in range(1000):
    if cpu.registers[PC]==0x3FFF:break
    cpu.run()
   else:raise AssertionError(('number_limit',hex(cursor)))
   memory.recording=False
   after=0xCA8F+match.end()
   assert cpu.registers[H]*256+cpu.registers[L]==expected
   assert cpu.registers[8]*256+cpu.registers[9]==after and cpu.registers[SP]==0x8000
   assert all(cursor<=address<=after for address in memory.reads)
   assert max(memory.reads)<0xCF18
   cases.append(dict(cursor=cursor,literal=literal.decode('ascii'),value=expected,
                     after_number=after,minimum_read=min(memory.reads),maximum_read=max(memory.reads)))
 # Проверка скобок только в командных строках, строки CP866 с пробелом пропускаются языком.
 braces=[]
 brace_pairs=[]
 round_pairs=[]
 lower_p=[]
 offset=0
 for line in body.split(b'\r'):
  if line and line[0]!=32:
   rounds=[]
   for index,byte in enumerate(line):
    address=0xCA8F+offset+index
    if byte==123:
     assert not braces
     braces.append(address)
    elif byte==125:
     assert braces
     brace_pairs.append([braces.pop(),address])
    elif byte==40:rounds.append(address)
    elif byte==41:
     assert rounds
     round_pairs.append([rounds.pop(),address])
    elif byte==112:lower_p.append(address)
   assert not rounds
  offset+=len(line)+1
 assert not braces
 assert bytes(memory[0xCA8F:0xD000])==source[0xA8F:0x1000]
 report=dict(passed=True,original_disk_sha256=manifest['sha256'],decimal_runs=len(runs),
             maximum_decimal_digits=max(len(match[0]) for match in runs),
             decimal_cursor_cases=len(cases),cases=cases,brace_pairs=brace_pairs,
             nested_curly_blocks_in_original_commands=False,round_pairs=round_pairs,
             round_expressions_end_before_CR=True,lower_p_in_command_lines=lower_p,
             original_text_and_suffix_unchanged=True,decimal_scans_read_no_sector_suffix=True,
             full_expression_execution_proven=False,all_command_cursors_proven=False,
             global_suffix_unusedness_proven=False,irq_executed=False,
             assembly_executed=False,native_execution=False)
 (ROOT/'Tools/Disasm/Reports/OriginalMarketScriptDecimalBoundsVerification.json').write_text(
  json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(dict(passed=True,decimal_runs=len(runs),decimal_cases=len(cases),
                      brace_pairs=len(brace_pairs),round_pairs=len(round_pairs),lower_p=len(lower_p))))


if __name__=='__main__':main()
