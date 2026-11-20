"""Все пары Y фильтра закрытия, настоящий общий хвост и точные записи RAM."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,SP,PC
from CheckPreviewFrame import FrameRefreshTrace
from CheckPreviewCoordinateMultiply import Memory
from CheckRowHighlight import make_context
from CheckGlyphRenderer import compare_flags


def main():
 station,_,banks=make_context();m=Memory([0]*65536)
 for address,bank in ((0x4000,5),(0x8000,2),(0xC000,0)):m[address:address+16384]=banks[bank]
 s=Simulator(m);initial=get_registers({'SP':0x7FFE,'HL':0x7583,'DE':40,'BC':0x36C9,'AF':0x5A5C,
  'IX':0xF37D,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 rows=[row for region in flow if region['name']=='Station' for row in region['instructions'] if 0xC85E<=row['address']<0xC873]
 for row in rows:
  raw=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(raw)]==raw
 proof=FrameRefreshTrace(rows,0);blob=bytes([0,0x70,1,1]+[(i*73+0xA5)&255 for i in range(508)])
 m[0x9CA6:0x9CA8]=[0,0xE0];m[0x7000:0x7003]=[0x21,40,0]
 cases=0;counts={'different_row':0,'removed':0,'missing_index':0};costs=set();seeds=set()
 def check(pointer_y,top,index):
  nonlocal cases
  m.recording=False;m[0xE000:0xE200]=blob;m[0x9A82]=0x5A;m[0x6308]=pointer_y;m[0xAEC7]=top;m[0x7FFE:0x8000]=[255,63]
  s.registers[:]=initial;r=s.registers;r[D],r[E]=index>>8,index&255;r[PC]=0xC85E
  seed=(cases*73+19)&255;r[15]=seed;r[14]=seed^0x5A;r[26]=seed&1;r[27]=seed%3;before=r.copy();seeds.add(seed)
  proof.m1=proof.steps=0;proof.prefix_counts.clear();total=0;m.writes=[];m.recording=True
  for _ in range(2000):
   pc=r[PC]
   if pc==0x3FFF:break
   # Проверка отсутствия исполнения искусственного обработчика и данных списка.
   assert not (0x7000<=pc<0x7003 or 0xE000<=pc<0xE200)
   own=pc in proof.instructions;old=r[15];opcode=m[pc]
   if own:proof.before(m,pc,old)
   assert opcode!=0x76 and not (opcode==0xED and m[pc+1] in (0x4F,0x5F))
   s.run();increment=2 if opcode in (0xCB,0xED,0xDD,0xFD) else 1
   assert r[15]==((old&128)|((old+increment)&127));total+=increment
   if own:proof.after(r[15])
  else:raise AssertionError('close_row_not_returned')
  m.recording=False;match=pointer_y//8==top//8;found=match and index==40
  expected_blob=bytearray(blob);writes=[]
  if match:
   # Проверка сохранённых BC уже после замены C номером строки указателя.
   writes=[(0x7FFC,0x76),(0x7FFD,0xC8),(0x7FFA,0x7D),(0x7FFB,0xF3),
    (0x7FF8,0x83),(0x7FF9,0x75),(0x7FF6,index&255),(0x7FF7,index>>8),
    (0x7FF4,pointer_y//8),(0x7FF5,0x36)]
   if found:
    expected_blob[0:128]=blob[2:130];writes.extend([(0x7FF2,2),(0x7FF3,0xE0)])
    writes.extend((0xE000+i,blob[i+2]) for i in range(128));writes.append((0x9A82,0))
  assert sorted(m.writes)==sorted(writes)
  assert bytes(m[0xE000:0xE200])==expected_blob and m[0x9A82]==(0 if found else 0x5A)
  af=(0,0x44) if found else (0,0x42|int(40<index)) if match else (top//8,compare_flags(top//8,pointer_y//8))
  expected=before.copy();expected[A],expected[F]=af;expected[C]=pointer_y//8;expected[SP]=0x8000;expected[PC]=0x3FFF
  wanted_m1=322 if found else 59 if match else 17
  expected[15]=(seed&128)|((seed+wanted_m1)&127)
  assert proof.m1==17 and total==wanted_m1
  assert all(r[i]==expected[i] for i in range(len(r)) if i!=25)
  assert bytes(m[0x7FFE:0x8000])==b'\xff\x3f'
  counts['removed' if found else 'missing_index' if match else 'different_row']+=1;costs.add(total);cases+=1
 # Проверка всех пиксельных пар, включая разные пиксели одного символьного ряда.
 for pointer_y in range(256):
  for top in range(256):check(pointer_y,top,40)
 # Проверка обоих знаков последнего сравнения при совпавшей строке и отсутствующем индексе.
 for pointer_y in range(256):
  for index in (0,39,41,65535):check(pointer_y,pointer_y^7,index)
 assert seeds==set(range(256))
 report=dict(passed=True,cases=cases,cases_by_path=counts,own_M1=17,full_M1=sorted(costs),initial_R_values=len(seeds),
  each_original_own_instruction_checked=True,whole_chain_each_step_R_without_IRQ=True,
  exact_all_RAM_writes_and_entire_512_byte_list_checked=True,all_registers_and_external_return_checked=True,
  matching_row_removal_and_missing_index_executed=True,synthetic_handler_and_list_never_executed=True,
  removal_scan_fixture_entries=1,callbacks_stubbed=False,irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/CloseMenuRowVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
