"""Локальная проверка абсолютных ROM-чтений CenterContractMap до общего центрирующего хвоста."""
from pathlib import Path
import collections,json,sys
from CheckPreviewFrame import FrameRefreshTrace
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,SP,PC
from CheckRowHighlight import make_context


def main():
 station,_,banks=make_context();base=bytearray(65536);base[0x4000:0x8000]=bytes(banks[5]);base[0x8000:0xC000]=bytes(banks[2]);base[0xC000:]=bytes(banks[0]);initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 assert base[0x7CCF:0x7CD2]==base[0x7CDE:0x7CE1]==bytes([0x3A,1,0]);selected=early=zero_iterations=0
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 rows=[row for region in flow if region['name']=='Station' for row in region['instructions'] if 0x7CC6<=row['address']<0x7CF8]
 for row in rows:
  raw=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(raw)]==raw
 # Проверка исходного opcode изменяемого LD HL, его непосредственное слово задаётся курсором сценария.
 rows=[dict(row,hex=row['hex'][:2]) if row['address']==0x7CCB else row for row in rows]
 costs=collections.defaultdict(set);seeds=set()
 for cursor in range(11):
  for first in range(256):
   for second_zero in ((False,True) if first else (False,)):
    m=bytearray(base);m[1]=first;m[0x98BF]=0xA7;m[0x7CCC:0x7CCE]=(0x99A3+cursor).to_bytes(2,'little');m[0x7FFE:0x8000]=bytes([255,63]);s=Simulator(m);r=s.registers;r[:]=initial;r[PC]=0x7CC6;cycles=0;seed=(first+cursor*73)&255;r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;before=r.copy();memory_before=bytes(m);proof=FrameRefreshTrace(rows,seed);seeds.add(seed)
    for step in range(1000):
     if r[PC] in (0x7D14,0x3FFF):break
     if r[PC]==0x7CDE and second_zero:m[1]=0
     if r[PC]==0x7CCE:
      if cycles:
       assert first==0 and r[H]*256+r[L]==(0x99A3+cursor+cycles)&65535 and m[0x7CCC:0x7CCE]==(0x99A3+cursor).to_bytes(2,'little')
       zero_iterations+=1
      cycles+=1
      if cycles==65:break
     proof.before(m,r[PC],r[15]);s.run();proof.after(r[15])
    else:raise AssertionError(('instruction_limit',cursor,first,second_zero,hex(r[PC])))
    proof.finish(r[15]);costs['zero_loop_prefix' if first==0 else 'early' if second_zero else 'selected'].add(proof.m1)
    assert r[14]==seed^0xA5 and r[26]==seed&1 and r[27]==seed%3
    assert m[0x98BF]==1 and r[8:12]==initial[8:12] and r[16:24]==initial[16:24] and r[B]*256+r[C]==0x36C9
    if first==0:
     assert cycles==65 and r[SP]==0x7FFE and proof.m1==3+64*5
     wanted=before.copy();wanted[A:F+1]=[0,0x54];end_cursor=(0x99A3+cursor+64)&65535;wanted[H:L+1]=[end_cursor>>8,end_cursor&255];wanted[PC]=0x7CCE;wanted[15]=(seed&128)|((seed+proof.m1)&127)
     assert all(r[index]==value for index,value in enumerate(wanted) if index!=25)
     expected=bytearray(memory_before);expected[0x98BF]=1;assert m==expected
    else:
     expected_cursor=0x99A3 if first&128 else 0x99A3+cursor+1
     assert proof.m1==(12 if second_zero else 28)+int(bool(first&128))
     assert m[0x7CCC:0x7CCE]==expected_cursor.to_bytes(2,'little')
     if second_zero:
      assert r[PC]==0x3FFF and (r[A],r[F],r[SP])==(0,0x54,0x8000)
      wanted=before.copy();wanted[A:F+1]=[0,0x54];wanted[H:L+1]=[expected_cursor>>8,expected_cursor&255];wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(seed&128)|((seed+proof.m1)&127)
      assert all(r[index]==value for index,value in enumerate(wanted) if index!=25)
      expected=bytearray(memory_before);expected[1]=0;expected[0x98BF]=1;expected[0x7CCC:0x7CCE]=expected_cursor.to_bytes(2,'little');assert m==expected
      early+=1
     else:
      address=(0x98B0+4*(expected_cursor-0x99A3))&65535
      assert r[PC]==0x7D14 and r[D]*256+r[E]==int.from_bytes(m[address:address+2],'little') and r[H]*256+r[L]==int.from_bytes(m[address+2:address+4],'little') and r[SP]==0x7FFE;selected+=1
 report=dict(passed=True,own_each_original_instruction_and_R_checked=True,cursor_immediate_opcode_only=True,initial_R_values=len(seeds),own_M1_by_path={key:sorted(value) for key,value in costs.items()},early_full_context_except_time_and_memory_checked=True,zero_loop_prefix_full_context_except_time_and_memory_checked=True,whole_center_and_redraw_R_not_checked=True,known_semantic_role=True,absolute_rom_reads=['#7CCF -> #0001','#7CDE -> #0001'],all_first_rom_byte_values=True,selected_key_cases=selected,second_read_zero_return_cases=early,zero_first_read_loop_iterations=zero_iterations,initial_cursor_offsets=list(range(11)),constant_zero_read_has_no_local_exit=True,center_and_redraw_executed=False,real_emulator_rom_verified=False,message_index_98BF=1,field_is_numeric_message_selector=True,method='original_fixed_and_changed_ROM_byte_fixture_until_shared_center_or_early_return',irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/AuxiliaryCycleReadsVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
