"""Исходная команда T, включая фактический HL после поиска команды."""
from pathlib import Path
import json,random,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,SP,PC
from CheckWeightedLoad import reference,own_writes
from CheckMatrixKey import add_flags
from CheckGeometryReturnEntries import Memory
from CheckPreviewFrame import FrameRefreshTrace


def main():
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'))
 sources={e['slot']:(ROOT/(e['path']+'.sectors.bin')).read_bytes() for e in manifest['entries'] if e['slot'] in (4,5)}
 original=bytearray(65536);original[0x6000:]=sources[4];original[0xC000:0xC000+len(sources[5])]=sources[5]
 memory=Memory(65536);memory[:]=original;sim=Simulator(memory);rng=random.Random(0xC0DB)
 initial=get_registers({'SP':0x7FF0,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5C,'IX':0xB000,'IY':0x5C3A,
  '^HL':0xB800,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 rows=[row for region in json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()) if region['name']=='Text' for row in region['instructions'] if 0xC0DB<=row['address']<0xC0E7]
 for row in rows:
  raw=bytes.fromhex(row['hex']);assert sources[5][row['offset']:row['offset']+len(raw)]==raw
 proof=FrameRefreshTrace(rows,0);costs=set();seeds=set()
 direct=dispatched=0
 for dispatch in (False,True):
  for case in range(256):
   memory.recording=False;memory[:]=original
   for address in list(range(0x94FA,0x9518))+list(range(0x9829,0x9904)):memory[address]=rng.randrange(256)
   for base,count in ((0x95F1,30),(0x9633,14)):
    for i in range(count):memory[base+2*i]=rng.randrange(4)
   memory[0x984A]=case;memory[0xB000:0xB002]=b'T\0';memory[0xC01C:0xC01E]=bytes([240,127])
   sim.registers[:]=initial;r=sim.registers;index=0xC0DB if dispatch else case%33
   if dispatch:
    sim.run(start=0xC00C,stop=0xC0DB)
    assert r[H]*256+r[L]==0xC0DB and r[8]*256+r[9]==0xB001
   else:r[H],r[L]=index>>8,index&255
   expected=reference(memory,index)
   raw_weight=memory[0x9903];weight=raw_weight if raw_weight<128 else raw_weight^255
   last_product=(weight*memory[0x964D])&255;alt_flags=add_flags(last_product,(expected[2]-last_product)&255)
   expected_writes=[(0x7FEE,0xE1),(0x7FEF,0xC0)]+own_writes(memory,index,0x7FEC)+[(0x9850,expected[0])]
   seed=(case*73+int(dispatch)*19)&255;r[15]=seed;r[14]=seed^0x5A;r[26]=seed&1;r[27]=seed%3;before=r.copy();seeds.add(seed)
   r[PC]=0xC0DB;proof.m1=proof.steps=0;proof.prefix_counts.clear();total=0;memory.writes=[];memory.recording=True
   for _ in range(50000):
    pc=r[PC]
    if pc==0xC00C:break
    own=pc in proof.instructions;old=r[15];opcode=memory[pc]
    if own:proof.before(memory,pc,old)
    assert opcode!=0x76 and not (opcode==0xED and memory[pc+1] in (0x4F,0x5F))
    sim.run();increment=2 if opcode in (0xCB,0xED,0xDD,0xFD) else 1
    assert r[15]==((old&128)|((old+increment)&127));total+=increment
    if own:proof.after(r[15])
   else:raise AssertionError('tonnage_command_not_returned_to_dispatch')
   memory.recording=False;assert proof.m1==4 and memory.writes==expected_writes and len(memory.writes)==109
   assert r[16:18]==[expected[2],alt_flags]
   assert all(r[i]==before[i] for i in range(len(r)) if i not in (A,F,B,C,D,E,H,L,15,16,17,PC,25))
   costs.add(total)
   value,flags,total,hl,de=expected
   assert memory[0x9850]==value and (r[A],r[F],r[C],r[B],r[H]*256+r[L],r[D]*256+r[E])==(value,flags,total,0,hl,de)
   assert r[SP]==0x7FF0 and r[10:12]==initial[10:12] and r[18:24]==initial[18:24]
   assert memory[0xC884]+256*memory[0xC885]==(0x9852+2*index)&65535
   if dispatch:dispatched+=1
   else:direct+=1
 assert seeds==set(range(256))
 report=dict(passed=True,own_M1=4,full_M1_range=[min(costs),max(costs)],initial_R_values=len(seeds),
  every_original_own_instruction_checked=True,whole_command_each_step_R_checked=True,
  dispatch_R_excluded=True,exact_109_RAM_writes_checked=True,full_alternate_AF_checked=True,
  all_preserved_registers_checked_at_command_entry=True,direct_cases=direct,command_dispatch_cases=dispatched,
  method='original_command_T_dispatch_and_complete_weighted_load',normal_HL_is_handler_address=True,
  command_DE_67AE_is_overwritten=True,calls_stubbed=False,irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/TonnageCommandVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
