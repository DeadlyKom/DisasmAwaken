"""Исходные подготовка строки окна, банковая обёртка и команды M/m без рисования и заглушек."""
from pathlib import Path
import collections,json,sys
from CheckPreviewFrame import FrameRefreshTrace
from CheckHelpNewsOpening import move
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,SP,PC
from CheckRowHighlight import make_context
from CheckScreenUpdate import PortTrace,put
from CheckWorldSignature import logical_flags


def main():
 station,_,banks=make_context();banks=[bytearray(b) for b in banks]
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'));e=next(e for e in manifest['entries'] if e['slot']==5)
 lang=(ROOT/(e['path']+'.sectors.bin')).read_bytes();banks[6][:len(lang)]=lang
 memory=SliceableMemory(banks=[b.copy() for b in banks],out7ffd=0x10);sim=Simulator(memory)
 initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5C,'IX':0x2468,'IY':0x5C3A,
  '^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 cases={'fixed':0,'banked':0,'commands':0}
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes());groups={}
 for start,end in ((0xA85F,0xA86B),(0xA86B,0xA87E)):
  groups[start]=[row for region in flow if region['name']=='Station' for row in region['instructions'] if start<=row['address']<end]
  for row in groups[start]:
   raw=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(raw)]==raw
 text_groups={}
 for start,end in ((0xC0EC,0xC100),(0xC100,0xC103)):
  text_groups[start]=[row for region in flow if region['name']=='Text' for row in region['instructions'] if start<=row['address']<end]
  for row in text_groups[start]:
   raw=bytes.fromhex(row['hex']);assert lang[row['offset']:row['offset']+len(raw)]==raw
 command_costs=collections.defaultdict(set);command_own=collections.defaultdict(set);command_depths=collections.defaultdict(set);command_seeds=set();command_counts=collections.Counter();stop_values={0xC0EC:set(),0xC100:set()}
 def run_command(entry,seed):
  r=sim.registers;r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;r[PC]=entry;before=r.copy()
  proofs={key:FrameRefreshTrace(rows,seed) for key,rows in text_groups.items()};whole=0;min_sp=r[SP];command_seeds.add(seed)
  for _ in range(10000):
   pc=r[PC]
   if pc==0xC00C:break
   own=next((proof for proof in proofs.values() if pc in proof.instructions),None)
   if own:
    assert memory.o7ffd&7==6
    own.before(memory,pc,r[15])
   opcode=memory[pc];increment=2 if opcode in (0xCB,0xED,0xDD,0xFD) else 1
   assert opcode!=0x76 and not (opcode==0xED and memory[pc+1] in (0x4F,0x5F))
   old=r[15];sim.run();whole+=increment;min_sp=min(min_sp,r[SP])
   assert r[15]==((old&128)|((old+increment)&127))
   if own:own.after(r[15])
  else:raise AssertionError('queued_text_command_not_finished')
  assert proofs[0xC0EC].m1==(11 if entry==0xC0EC else 9) and proofs[0xC100].m1==(0 if entry==0xC0EC else 1)
  assert all(r[i]==before[i] for i in range(len(r)) if i not in (A,F,B,C,D,E,H,L,8,9,15,PC,25))
  command_counts[entry]+=1
  command_own[entry].add(sum(proof.m1 for proof in proofs.values()));command_costs[entry].add(whole);command_depths[entry].add(before[SP]-min_sp)
 own_costs=collections.defaultdict(set);full_costs=collections.defaultdict(set);physical_expected=record_expected=None
 def run_queue(entry,seed):
  r=sim.registers;r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;r[PC]=entry;proofs={key:FrameRefreshTrace(rows,seed) for key,rows in groups.items()};whole=0
  while r[PC]!=0x3FFF:
   pc=r[PC];own=next((proof for proof in proofs.values() if pc in proof.instructions),None)
   if own:own.before(memory,pc,r[15])
   opcode=memory[pc];increment=2 if opcode in (0xCB,0xED,0xDD,0xFD) else 1
   assert not (opcode==0xED and memory[pc+1] in (0x4F,0x5F))
   previous_r=r[15];sim.run();whole+=increment
   assert r[15]==(previous_r&128)|((previous_r+increment)&127)
   if own:own.after(r[15])
  assert proofs[0xA85F].m1==proofs[0xA85F].steps==6
  assert proofs[0xA86B].m1==proofs[0xA86B].steps==(8 if entry==0xA86B else 0)
  assert r[15]==(seed&128)|((seed+whole)&127)
  assert r[14]==seed^0xA5 and r[26]==seed&1 and r[27]==seed%3
  own_costs[entry].add(sum(proof.m1 for proof in proofs.values()));full_costs[entry].add(whole)
 def prepare(page,kind):
  nonlocal physical_expected,record_expected
  memory.banks=[b.copy() for b in banks];memory.memory=[None,memory.banks[5],memory.banks[2],None];memory.out7ffd(page);memory[0x6306]=page
  put(memory,0x6E8B,[10,0]);put(memory,0x9CA6,[0xDE,0xF3]);memory[0x9A82]=0xA5
  record=[0xA0,0xB0,1,1,0xAB,0xCD,0x12,0x34,3,4,9,7,0x8A,0x6E,0x56,0x78]
  # Создание исходного физического экземпляра и списка в настоящем банке 0.
  memory.banks[0][0x30FD+160:0x30FD+176]=bytes(record)
  for pointer,key in ((0x5000,30),(0x5008,31),(0x5010,10)):put(memory,pointer,[0x21,key,0,0xC9])
  pointers=[] if kind==0 else [0x5000,0x6E8A if kind==1 else 0x5010,0x5008]
  data=b''.join(p.to_bytes(2,'little') for p in pointers)+bytes([1,1]);blob=data+bytes((i*73+kind*19)&255 for i in range(512-len(data)));memory.banks[0][0x33DE:0x35DE]=blob
  physical_expected,_=move(blob,{0x5000:30,0x5008:31,0x5010:10,0x6E8A:10},0x6E8A,10);record_expected=bytearray(record);record_expected[:4]=bytes(record[8:12])
  chosen=0x5010 if kind==2 else 0x6E8A;expected=[0x5000,0x5008,chosen] if kind else [chosen]
  put(memory,0x7FFE,[255,63]);sim.registers[:]=initial;r=sim.registers;trace=PortTrace(sim);sim.set_tracer(trace)
  return r,trace,chosen,expected
 def check_common(r,chosen,pointers):
  assert bytes(memory.banks[0][0x33DE:0x35DE])==physical_expected and bytes(memory.banks[0][0x319D:0x31AD])==record_expected
  assert r[H]*256+r[L]==chosen and r[D]*256+r[E]==10
  assert memory.banks[0][0x30FD+160:0x30FD+164]==bytes([3,4,9,7]) and memory[0x9A82]==0
  data=b''.join(p.to_bytes(2,'little') for p in pointers)+bytes([1,1]);assert memory.banks[0][0x33DE:0x33DE+len(data)]==data
  assert r[10:12]==initial[10:12] and r[16:24]==initial[16:24]
 for page in (0x10,0x18):
  for kind in range(3):
   for row in range(256):
    r,trace,chosen,pointers=prepare(page,kind);r[A]=row;r[F]=(row*73)&255;run_queue(0xA85F,row)
    assert (r[A],r[F],r[B],r[C],r[SP])==(row,(row*73)&255,0x36,0xC9,0x8000)
    assert memory[0x6E91]==row and not trace.writes and memory.o7ffd==page and r[8:10]==initial[8:10]
    check_common(r,chosen,pointers);cases['fixed']+=1
 for page in (0x16,0x1E):
  for kind in range(3):
   for row in range(256):
    r,trace,chosen,pointers=prepare(page,kind);r[A]=row;run_queue(0xA86B,row)
    assert (r[A],r[F],r[B],r[C],r[SP])==(page,logical_flags(page),0x36,0xC9,0x8000)
    assert memory[0x6E91]==row and trace.writes==[(0x7FFD,page&0xF8|0x10),(0x7FFD,page)] and memory.o7ffd==page
    check_common(r,chosen,pointers);cases['banked']+=1
   for entry in (0xC0EC,0xC100):
    for number in list(range(256))+[256,65535,65536]:
     r,trace,chosen,pointers=prepare(page,kind);r[8],r[9]=0xB0,0;r[SP]=0x7FF0;put(memory,0x7FF0,[255,63]);text=str(number).encode()+b'\x00';put(memory,0xB000,list(text));stop_before=number&255;memory[0xC028]=stop_before;stop_values[entry].add(stop_before)
     run_command(entry,(cases["commands"]*73+19)&255)
     digits=str(number);expected_c=0xC9 if len(digits)==1 else 2*int(digits[0]) if len(digits)==2 else int(digits[0])
     assert r[B]==0 and r[C]==expected_c
     assert memory[0x6E91]==((number-1)&255) and memory[0xC028]==(1 if entry==0xC0EC else stop_before)
     assert (r[A],r[F],r[SP])==(page,logical_flags(page),0x7FF0) and r[8]*256+r[9]==0xB000+len(text)-1
     assert trace.writes==[(0x7FFD,page&0xF8|0x10),(0x7FFD,page)]
     check_common(r,chosen,pointers);cases['commands']+=1
 assert command_seeds==set(range(256)) and all(values==set(range(256)) for values in stop_values.values())
 report=dict(passed=True,command_cases_by_entry={hex(k):v for k,v in command_counts.items()},
  StopAtLine_input_values_by_entry={hex(k):len(v) for k,v in stop_values.items()},
  all_StopAtLine_bytes_preserved_by_m_and_set_to_one_by_M=True,command_own_M1={hex(k):sorted(v) for k,v in command_own.items()},
  command_full_M1_range={hex(k):[min(v),max(v)] for k,v in command_costs.items()},
  command_stack_depth_below_entry={hex(k):sorted(v) for k,v in command_depths.items()},command_initial_R_values=len(command_seeds),
  command_each_original_own_instruction_and_whole_chain_R_checked=True,command_all_preserved_registers_and_parser_BC_checked=True,queue_own_original_full_bytes_each_R_checked=True,queue_whole_execution_each_R_checked_without_IRQ=True,own_fixed_M1=6,own_banked_wrapper_M1=8,combined_queue_and_wrapper_M1_by_entry={hex(key):sorted(value) for key,value in own_costs.items()},queue_full_M1_by_entry={hex(key):sorted(value) for key,value in full_costs.items()},queue_initial_R_values=256,whole_512_byte_list_and_complete_record_compared=True,command_body_R_not_checked=False,method='original_text_row_queue_restore_bounds_and_M_m_commands',cases=cases,
  actual_restore_item_bounds=True,existing_alias_by_index_tested=True,drawing_executed=False,
  irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/QueuedTextRowVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
