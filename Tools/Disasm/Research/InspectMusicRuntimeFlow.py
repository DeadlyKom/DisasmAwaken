"""Наблюдение исполняемого кода MUZ1 и его самомодификации без сборки.

Документация: ../../../Docs/MusicAyOutput.md#порты-исходной-композиции-до-первой-петли
"""
from pathlib import Path
import collections, hashlib, json, sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm'),str(ROOT/'Tools/Disasm/Research')]
from CheckMusic import Simulator, AyPorts, get_registers, PC, SP, word
from InspectZ80 import decoder


class Memory(list):
 def __setitem__(self,key,value):
  # Поиск писателей только в исходном блоке проигрывателя, стек не включается в реестр.
  if isinstance(key,int) and 0xDB00<=key<0xE700 and getattr(self,'recording',False):
   self.writes[key,self.registers[PC]].add(value)
  super().__setitem__(key,value)


class ObservedPorts(AyPorts):
 def __init__(self,source):
  super().__init__(source)
  self.port_counts=collections.Counter()
  self.port_sites=collections.defaultdict(set)

 def write_port(self,registers,port,value,offset):
  # Проверка каждого фактического OUT, в том числе после изменения кода проигрывателем.
  assert port in (0xFFFD,0xBFFD,0xBEFD),('unexpected_music_port',registers[PC],port)
  assert port & 0x8002 != 0,('paging_port',registers[PC],port)
  self.port_counts[port]+=1
  self.port_sites[registers[PC]].add(port)
  super().write_port(registers,port,value,offset)


def main():
 # Проверка отказа наблюдателя, порт переключения страниц не должен пройти как AY.
 control=ObservedPorts(b'')
 try:
  control.write_port([0]*32,0x7FFD,0,0)
 except AssertionError:
  pass
 else:
  raise AssertionError('Не отклонён контрольный порт #7FFD')
 source=(ROOT/'Tools/Disasm/Extracted/Active/10_MUZ1.C.bin').read_bytes()
 # Проверка происхождения извлечённого файла по физической записи исходного TRD.
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'))
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
 entry=next(row for row in manifest['entries'] if row['slot']==10)
 assert disk[entry['offset']:entry['offset']+len(source)]==source
 m=Memory([0]*65536);m[0xDB00:0xDB00+len(source)]=source
 s=Simulator(m);s.registers[:]=get_registers({'IY':0x5C3A},None,False)
 ports=ObservedPorts(source);s.set_tracer(ports);m.registers=s.registers;m.writes=collections.defaultdict(set);m.recording=True
 dis=decoder(list(m));cache={};variants=collections.defaultdict(dict);visits=collections.Counter();edges=collections.Counter()
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'));registered={i['address'] for g in flow if g['name']=='Music' for i in g['instructions']}
 frames=[];previous=None;looped=False
 # Исполнение исходной инициализации и кадров до первого возврата списка позиций на петлю.
 for tick in range(-1,12000):
  m[0xBFFE:0xC000]=[255,63];s.registers[SP]=0xBFFE;s.registers[PC]=0xDB00 if tick<0 else 0xDB05;ports.events=[];seen=set()
  for step in range(100000):
   pc=s.registers[PC]
   if pc==0x3FFF:break
   assert 0xDB00<=pc<0xE700,('execution_outside_player',tick,hex(pc))
   key=(pc,bytes(m[pc:pc+4]));instruction=cache.get(key)
   if instruction is None:
    dis.snapshot[pc:pc+4]=list(key[1]);instruction=dis.disassemble(pc,pc+1,'h')[0];cache[key]=instruction
    assert not instruction.operation.startswith('DEFB'),(hex(pc),instruction.operation)
   variants[pc][instruction.bytes.hex()]=instruction.operation;visits[pc]+=1;seen.add(pc)
   s.run()
   if instruction.operation.startswith(('JR ','JP ','CALL ','RET','DJNZ ')):edges[pc,s.registers[PC],instruction.operation]+=1
  else:raise AssertionError(('instruction_limit',tick))
  assert s.registers[SP]==0xC000 and s.registers[10]*256+s.registers[11]==0x5C3A
  if tick<0:previous=word(m,0xDF98);continue
  position=word(m,0xDF98)
  if tick%512==0:print('Music tick',tick,'observed PCs',len(visits),flush=True)
  frames.append({'tick':tick,'instructions':step,'unique_pcs':len(seen),'ay_writes':len(ports.events)})
  if position<previous:
   assert position==word(m,0xDF9F)+1;looped=True;break
  previous=position
 assert looped
 assert set(ports.port_counts)=={0xFFFD,0xBFFD,0xBEFD}
 # Разделение наблюдавшихся новых начал инструкций и вариантов самомодификации.
 missing=sorted(set(visits)-registered)
 report={'passed':True,'method':'original_initialized_music_until_first_position_loop','ticks':tick+1,
  'producer_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
  'original_disk_sha256':manifest['sha256'],
  'dependencies_sha256':{path:hashlib.sha256((ROOT/path).read_bytes()).hexdigest() for path in
   ('Tools/Disasm/Research/CheckMusic.py','Tools/Disasm/InspectZ80.py','Tools/Disasm/Reports/ControlFlow.json')},
  'source_sha256':hashlib.sha256(source).hexdigest(),'position_loop_reached':True,'unique_executed_pcs':len(visits),
  'unregistered_executed_pcs':[f'{p:04X}' for p in missing],
  'instructions':[{'address':p,'visits':visits[p],'variants':variants[p],'registered':p in registered} for p in sorted(visits)],
  'writes':[{'address':a,'writer':p,'values':sorted(v)} for (a,p),v in sorted(m.writes.items())],
  'edges':[{'source':a,'target':b,'operation':op,'count':count} for (a,b,op),count in sorted(edges.items())],
  'frames':frames,'independent_audio_oracle':False,'native_execution':False,'irq_executed':False,
  'all_actual_port_events_checked':True,'port_counts':dict(sorted(ports.port_counts.items())),
  'port_sites':[{'PC':pc,'ports':sorted(values)} for pc,values in sorted(ports.port_sites.items())],
  'no_actual_port_matches_7FFD_decode_in_observed_prefix':True,
  'paging_port_negative_control_rejected':True,
  'flat_memory_model':True,'all_future_ticks_proved':False,
  'all_possible_module_commands_proved':False,'assembly_executed':False}
 (ROOT/'Tools/Disasm/Reports/MusicRuntimeFlow.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps({k:v for k,v in report.items() if k not in ('instructions','writes','edges','frames','port_sites','dependencies_sha256')},indent=2),flush=True)


if __name__=='__main__':main()
