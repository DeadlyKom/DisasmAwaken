"""Перенесённый выход станции до TR-DOS и продолжение после отдельно заданной загрузки."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,SP,PC,IFF
from CheckRowHighlight import make_context
from CheckScreenUpdate import PortTrace,put
from CheckPreviewFrame import FrameRefreshTrace


def check_map_code_initializers():
 from hashlib import sha256
 from SavedStateLayout import SLOTS
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes();assert sha256(disk).hexdigest()==manifest['sha256']
 entries={row['slot']:row for row in manifest['entries']}
 def original(slot):
  row=entries[slot];return disk[row['offset']:row['offset']+row['length']]
 class WatchedMemory(SliceableMemory):
  watching=False
  targets=frozenset(range(0x9D25,0x9D30))
  def __getitem__(self,address):
   value=super().__getitem__(address)
   if self.watching and isinstance(address,int) and address in self.targets and address not in self.written:
    self.early_reads.append(address)
   return value
  def __setitem__(self,address,value):
   if self.watching:
    assert isinstance(address,int)
    self.writes.append((5 if address<0x8000 else 2 if address<0xC000 else self.o7ffd&7,address&0x3FFF,value))
    if address in self.targets:self.written.add(address)
   super().__setitem__(address,value)
 _,_,banks=make_context();template=WatchedMemory(banks=[bytearray(bank) for bank in banks],out7ffd=0x18)
 put(template,0x6000,original(17));put(template,0x4200,original(4)[0x216C:0x21B4])
 baseline=[bytearray(bank) for bank in template.banks]
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 rows=[row for region in flow if region['name']=='StationExit' for row in region['instructions'] if 0x4236<=row['address']<0x4248]
 assert [row['operation'] for row in rows]==['DI','LD HL,#4000','LD DE,#9BBD','LD BC,#0200','LDIR','LD SP,#6000','JP #6000']
 for row in rows:
  raw=bytes.fromhex(row['hex']);assert original(4)[row['offset']:row['offset']+len(raw)]==raw
 profiles=[]
 for slot,name in SLOTS:
  source=original(slot);assert len(source)==512
  for old_value in range(256):
   memory=WatchedMemory(banks=[bytearray(bank) for bank in baseline],out7ffd=0x18)
   put(memory,0x4000,source)
   put(memory,0x9D25,bytes((old_value+index*17)&255 for index in range(11)))
   expected=[bytearray(bank) for bank in memory.banks];expected[2][0x1BBD:0x1DBD]=source
   cpu=Simulator(memory,{'PC':0x4236,'SP':0x7FFE},config={'fast_ldir':False})
   memory.writes=[];memory.written=set();memory.early_reads=[];memory.watching=True
   for step in range(530):
    if cpu.registers[PC]==0x6000:break
    cpu.run()
   else:raise AssertionError('Не достигнут вход ACTION')
   memory.watching=False
   assert memory.banks==expected and not memory.early_reads and memory.written==memory.targets
   expected_writes=[(2,0x1BBD+index,value) for index,value in enumerate(source)]
   assert memory.writes==expected_writes
   assert cpu.registers[SP]==0x6000 and not cpu.registers[IFF] and memory.o7ffd==0x18
  profiles.append(dict(slot=slot,name=name,initial_destination_variants=256,
      copied_codes=source[0x168:0x173].hex(),early_target_reads=0,each_target_byte_written_once=True))
 # Контроль наблюдателя отдельно от исполнения загрузчика.
 memory.written=set();memory.early_reads=[];memory.writes=[];memory.watching=True
 probe=memory[0x9D25];assert memory.early_reads==[0x9D25]
 memory[0x9D25]=probe;memory.early_reads=[];assert memory[0x9D25]==probe and not memory.early_reads
 memory.watching=False
 report=dict(passed=True,original_disk_sha256=manifest['sha256'],cases=1536,profiles=profiles,
     start=0x4236,stop=0x6000,source_start=0x4000,destination_start=0x9BBD,bytes_copied=512,
     watched_destination_start=0x9D25,watched_destination_bytes=11,
     original_post_load_instructions_checked=len(rows),full_eight_bank_RAM_and_write_order_checked=True,
     before_first_read_observer_positive_control_passed=True,old_initializers_overwritten_before_ACTION_entry=True,
     disk_load_success_and_staged_context_are_explicit_fixtures=True,DOS_executed=False,
     ACTION_entry_executed=False,all_joint_initial_byte_values_not_exhausted=True,
     later_field_roles_not_proved=True,IRQ_executed=False,assembly_executed=False,native_execution=False)
 (ROOT/'Tools/Disasm/Reports/ActionMapCodeInitializersVerification.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
 print('Коды карты: 1536 переносов, все 11 прежних байтов перезаписаны до чтения и входа ACTION.')


def main():
 _,_,banks=make_context();banks=[bytearray(b) for b in banks]
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'))
 def load(slot):
  e=next(e for e in manifest['entries'] if e['slot']==slot);return (ROOT/(e['path']+'.sectors.bin')).read_bytes()
 music=load(10);banks[3][0x1B00:0x1B00+len(music)]=music
 action=load(17);memory=SliceableMemory(banks=[b.copy() for b in banks],out7ffd=0x1F);sim=Simulator(memory)
 initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5C,'IX':0x2468,'IY':0x5C3A,
  '^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 rows=[row for region in json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()) if region['name']=='StationExit' for row in region['instructions'] if 0x4200<=row['address']<0x4248]
 station=load(4)
 for row in rows:
  raw=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(raw)]==raw
 proof=FrameRefreshTrace(rows,0);pre_costs=set();pre_own=set();post_costs=set()
 def step():
  r=sim.registers;pc=r[PC];old=r[15];opcode=memory[pc];own=pc in proof.instructions
  if own:proof.before(memory,pc,old)
  assert opcode!=0x76 and not (opcode==0xED and memory[pc+1] in (0x4F,0x5F))
  sim.run();increment=2 if opcode in (0xCB,0xED,0xDD,0xFD) else 1
  assert r[15]==((old&128)|((old+increment)&127))
  if own:proof.after(r[15])
  return increment
 cases=0
 for case in range(256):
  memory.banks=[b.copy() for b in banks];memory.memory=[None,memory.banks[5],memory.banks[2],None];memory.out7ffd(0x1F)
  memory[0x6306]=0x16;put(memory,0x4200,memory[0x7EC0:0x7FC0]);put(memory,0x5000,bytes([0xA5])*768)
  state=bytes((case+73*i)&255 for i in range(512));put(memory,0x4000,state)
  sim.registers[:]=initial;r=sim.registers;trace=PortTrace(sim);sim.set_tracer(trace)
  r[15]=case;r[14]=case^0x5A;r[27]=case%3;r[IFF]=case&1;r[PC]=0x4200
  proof.m1=proof.steps=0;proof.prefix_counts.clear();total=0
  for _ in range(20000):
   if r[PC]==0x3D13:break
   total+=step()
  else:raise AssertionError('disk_boundary_not_reached')
  assert proof.m1==40 and r[14]==case^0x5A and r[27]==case%3
  pre_costs.add(total);pre_own.add(proof.m1)
  assert (r[A],r[B],r[C],r[H]*256+r[L],r[D]*256+r[E],r[SP],r[10]*256+r[11])==(0,0,14,0x4251,0x5CE6,0x7FFC,0x5C3A)
  assert bytes(memory[0x5CDD:0x5CE6])==b'ACTION  C' and memory[0x5CF9]==0 and r[IFF]==0
  assert memory[0x5000]==0 and bytes(memory[0x5001:0x5300])==bytes([0xA5])*767
  expected=[(0x7FFD,0x13)]+[p for reg in range(13,-1,-1) for p in ((0xFFFD,reg),(0xBFFD,0))]+[(0x7FFD,0x10),(0x7FFD,0x18)]
  assert trace.writes==expected and memory.o7ffd==0x18 and memory[0x6306]==0x10
  assert bytes(memory[0x7FFC:0x7FFE])==bytes([0x36,0x42]) and r[8:10]==initial[8:10] and r[16:24]==initial[16:24]
  # Моделирование только постусловия успешной загрузки, реальный TR-DOS здесь не исполняется.
  put(memory,0x6000,action);r[A]=case;r[F]=case;r[B]=case;r[C]=case;r[D]=case;r[E]=case;r[H]=case;r[L]=case
  r[SP]=0x7FFE;r[PC]=0x4236
  r[15]=case^0xA5;r[IFF]=case&1
  for i in (*range(8,12),*range(16,24)):r[i]=(case*73+i*19)&255
  post_before=r.copy();proof.initial_r=r[15];proof.m1=proof.steps=0;proof.prefix_counts.clear();total=0
  while r[PC]!=0x6000:total+=step()
  proof.finish(r[15]);assert proof.m1==total==1030;post_costs.add(total)
  assert all(r[i]==post_before[i] for i in range(len(r)) if i not in (F,B,C,D,E,H,L,SP,15,PC,25,IFF))
  last_sum=(case+state[-1])&255
  assert r[F]==((case&0xC1)|(last_sum&8)|((last_sum&2)<<4))
  assert bytes(memory[0x9BBD:0x9DBD])==state and bytes(memory[0x4000:0x4200])==state
  assert (r[H]*256+r[L],r[D]*256+r[E],r[B],r[C],r[SP])==(0x4200,0x9DBD,0,0,0x6000)
  assert r[A]==case and r[IFF]==0 and memory.o7ffd==0x18
  cases+=1
 report=dict(passed=True,own_pre_DOS_M1=sorted(pre_own),full_pre_DOS_M1=sorted(pre_costs),post_DOS_M1=sorted(post_costs),
  pre_and_post_initial_R_values=256,each_original_own_instruction_checked=True,each_step_R_checked_outside_DOS=True,
  post_DOS_full_flags_and_preserved_context_checked=True,DOS_R_excluded=True,cases=cases,method='original_relocated_station_exit_real_music_and_explicit_disk_postcondition',
  real_music_initializer_executed=True,real_bank_switches=True,only_one_5000_byte_cleared=True,
  disk_load_substituted=True,trdos_executed=False,action_entry_executed=False,
  irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/StationExitVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':
 import argparse
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--map-codes-only',action='store_true')
 args=parser.parse_args()
 if args.map_codes_only:check_map_code_initializers()
 else:main()
