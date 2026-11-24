"""Физические изменения двух пятибайтовых списков, исходные поиски и точные направления LDIR/LDDR."""
from pathlib import Path
import collections,hashlib,json,sys
from CheckPreviewFrame import FrameRefreshTrace
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,PC,SP
from CheckRowHighlight import make_context
from CheckScreenUpdate import PortTrace
from CheckMapViewCenter import reference as center
from CheckEquipmentTradeMode import (ProtectedDrawMemory,draw_list_protection,
 snapshot_draw_protection,prepare_original_draw_list)


def main():
 station,_,banks=make_context();initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 m=ProtectedDrawMemory(banks=[b.copy() for b in banks],out7ffd=0x10);s=Simulator(m);trace=PortTrace(s);s.set_tracer(trace);counts=dict(toggle_a=0,insert_b=0,delete_b=0,clear_b=0,seek_b=0,cycle_a=0,center_key=0);shifted=0
 pointers,protected_addresses,protected=draw_list_protection(station)
 prepare_original_draw_list(m,pointers,0);m.protected=protected
 before_protected=snapshot_draw_protection(m,protected);protected_prefix_calls=0
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 ranges=((0x7B61,0x7B9B),(0x7BAE,0x7BB6),(0x7BC0,0x7C1E),(0x7C24,0x7C4A),(0x7C64,0x7C7E),(0x7C8E,0x7CB6),(0x7D08,0x7D14),(0x7D14,0x7D24),(0x7D34,0x7D53))
 groups={start:[row for region in flow if region['name']=='Station' for row in region['instructions'] if start<=row['address']<end] for start,end in ranges}
 for rows in groups.values():
  for row in rows:
   raw=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(raw)]==raw
 # Проверка изменяемого Cursor по opcode LD HL,nn, его слово устанавливается сценарием.
 groups[0x7C8E]=[dict(row,hex=row['hex'][:2]) if row['address']==0x7C98 else row for row in groups[0x7C8E]]
 costs=collections.defaultdict(set);own_steps=collections.Counter();serial=0
 def put(address,data):
  for i,b in enumerate(data):m[address+i]=b
 def fixture(a,b,selected,cursor):
  m.out7ffd(0x10);m[0x6306]=0x10;m[0x78D7]=0xA7;put(0x990A,b''.join(a)+bytes([0x80]));put(0x993D,b''.join(b)+bytes([0x80]));put(0x9844,selected);put(0x6309,cursor.to_bytes(2,'little'));put(0x7FFE,[255,63]);s.registers[:]=initial
 def run(entry,allow_center=False):
  nonlocal serial,protected_prefix_calls
  r=s.registers;r[PC]=entry;r[15]=serial&255;serial+=1
  # Наблюдение только исходного выполнения префикса, подготовка следующего профиля выполняется вне него.
  m.protected_writes=[];m.watch=True
  own={start:FrameRefreshTrace(rows,r[15]) for start,rows in groups.items()}
  def finish():
   nonlocal protected_prefix_calls
   m.watch=False
   assert not m.protected_writes
   protected_prefix_calls+=1
   if entry==0x7C64:assert own[entry].m1==9+6*((r[H]*256+r[L]-0x993D)//5)
   for start,proof in own.items():
    if proof.steps:costs[start].add(proof.m1);own_steps[start]+=proof.steps
   return r[PC]
  for _ in range(10000):
   if r[PC] in ((0x7B9B,0x7C4A,0x3FFF) if allow_center else (0x7B9B,0x7C4A,0x7D14,0x3FFF)):return finish()
   proof=next((proof for proof in own.values() if r[PC] in proof.instructions),None)
   if proof:proof.before(m,r[PC],r[15])
   s.run()
   if proof:proof.after(r[15])
  raise AssertionError(('instruction_limit',hex(entry),hex(r[PC])))
 def assert_common(expected_a,expected_b,pending=1):
  assert bytes(m[0x990A:0x993D])==b''.join(expected_a)+bytes([0x80]) and bytes(m[0x993D:0x9970])==b''.join(expected_b)+bytes([0x80])
  assert m[0x78D7]==pending and m[0x6306]==0x10 and s.registers[8:12]==initial[8:12] and s.registers[18:24]==initial[18:24]
 empty=[bytes([255,17+i,33+i,49+i,65+i]) for i in range(10)];filled=[bytes([i+1,18+i,34+i,50+i,66+i]) for i in range(10)];selected=bytes([0x34,0x12,0x78,0x56,0x9A])
 # Проверка добавления A в первую пустоту и удаления совпадения, пятый байт при поиске намеренно различается.
 for position in range(11):
  for variant in range(256):
   rows=filled.copy();expected=rows.copy();key=selected[:4]+bytes([variant])
   if position<10:rows[position]=empty[position];expected=rows.copy();expected[position]=key
   fixture(rows,empty,key,0x993D);stop=run(0x7B61);assert stop==(0x7B9B if position<10 else 0x3FFF);assert_common(expected,empty);counts['toggle_a']+=1
   if position<10:
    rows=filled.copy();rows[position]=key;expected=rows.copy();expected[position]=bytes([255])+key[1:]
    fixture(rows,empty,key[:4]+bytes([variant^255]),0x993D);assert run(0x7B61)==0x7B9B;assert_common(expected,empty);counts['toggle_a']+=1
 # Проверка всех схем пустот B и каждого курсора, разнесённая пустота сдвигает начиная с текущей записи.
 for mask in range(1024):
  rows=[empty[i] if mask&(1<<i) else filled[i] for i in range(10)]
  for cursor in range(10):
   expected=rows.copy();target=None;was_shifted=False
   if rows[cursor][0]==255:target=cursor
   elif cursor+1<10:
    if rows[cursor+1][0]==255:target=cursor+1
    else:
     hole=next((i for i in range(cursor+2,10) if rows[i][0]==255),None)
     if hole is not None:expected[cursor+1:hole+1]=rows[cursor:hole];target=cursor;was_shifted=True
   if target is not None:expected[target]=selected
   fixture(filled,rows,selected,0x993D+5*cursor);stop=run(0x7BC0);assert stop==(0x7C4A if target is not None else 0x3FFF),(mask,cursor,stop)
   assert_common(filled,expected)
   assert m[0x6309]+256*m[0x630A]==0x993D+5*(cursor if target is None else target),(mask,cursor,target,m[0x6309:0x630B])
   assert s.registers[SP]==0x7FFE if target is not None else s.registers[SP]==0x8000
   shifted+=was_shifted;counts['insert_b']+=1
 # Проверка удаления B с сохранением физических пустот и байтов уже освобождённой последней записи.
 for position in range(10):
  for mask in range(1024):
   rows=[empty[i] if mask&(1<<i) else filled[i] for i in range(10)];rows[position]=selected;expected=rows.copy()
   expected[position:9]=rows[position+1:];expected[9]=bytes([255])+rows[9][1:]
   fixture(filled,rows,selected,0x993D+5*position);assert run(0x7BC0)==0x7C4A;assert_common(filled,expected);counts['delete_b']+=1
 # Проверка точного маркера 80 для всех длин от нуля до десяти, прочие отрицательные коды очищаются.
 clear_lengths=0
 for quantity in range(11):
  for marker in (0x7F,0x81,0xFE,0xFF):
   rows=[bytes([marker])+row[1:] for row in filled]
   fixture(filled,rows,selected,0x993D+45);m[0x993D+5*quantity]=0x80
   expected=bytearray(m[0x993D:0x9970])
   for index in range(quantity):expected[5*index]=255
   assert run(0x7C64)==0x7C4A and bytes(m[0x993D:0x9970])==expected
   assert m[0x6309:0x630B]==[0x3D,0x99] and m[0x78D7]==1
   assert s.registers[H]*256+s.registers[L]==0x993D+5*quantity and s.registers[B:C+1]==[0,5]
   assert s.registers[A:F+1]==[0x80,0x42] and s.registers[SP]==0x7FFE
   clear_lengths+=1
 # Проверка очистки только первого байта каждой записи, остальных четырёх байтов и курсора.
 for mask in range(1024):
  rows=[empty[i] if mask&(1<<i) else filled[i] for i in range(10)];expected=[bytes([255])+p[1:] for p in rows]
  fixture(filled,rows,selected,0x993D+45);assert run(0x7C64)==0x7C4A;assert_common(filled,expected);assert m[0x6309:0x630B]==[0x3D,0x99];counts['clear_b']+=1
 # Проверка установки курсора на первую совпавшую запись B без изменения списков, Variant не является ключом поиска.
 for position in range(11):
  for variant in range(256):
   rows=filled.copy();key=selected[:4]+bytes([variant])
   if position<10:rows[position]=key
   fixture(filled,rows,key[:4]+bytes([variant^255]),0x993D+45);stop=run(0x7D34);assert stop==(0x7B9B if position<10 else 0x3FFF);assert_common(filled,rows)
   assert m[0x6309]+256*m[0x630A]==0x993D+5*(position if position<10 else 9);counts['seek_b']+=1
 # Проверка полного контекста раннего выхода цикла для всех входных F, первой FF достаточно для отказа.
 cycle_early=0
 for flags in range(256):
  fixture(empty,filled,selected,0x993D);r=s.registers;r[F]=flags;seed=serial&255;r[14]=flags^0xA5;r[26]=flags&1;r[27]=flags%3;wanted=r.copy();before=[bytes(bank) for bank in m.banks]
  assert run(0x7C8E)==0x3FFF
  wanted[A]=0;wanted[F]=0x50|(flags&1);wanted[15]=(seed&128)|((seed+5)&127);wanted[PC]=0x3FFF;wanted[SP]=0x8000
  assert all(r[index]==value for index,value in enumerate(wanted) if index!=25)
  expected=list(before);bank=bytearray(expected[5]);bank[0x38D7]=1;expected[5]=bytes(bank)
  assert [bytes(bank) for bank in m.banks]==expected
  cycle_early+=1
 # Проверка циклического выбора A, пустота в первой записи запрещает действие даже при последующих занятых.
 for mask in range(1024):
  rows=[empty[i] if mask&(1<<i) else filled[i] for i in range(10)]
  for cursor in range(10):
   fixture(rows,empty,selected,0x993D);put(0x7C99,(0x990A+5*cursor).to_bytes(2,'little'));stop=run(0x7C8E)
   if rows[0][0]==255:assert stop==0x3FFF and m[0x7C99]+256*m[0x7C9A]==0x990A+5*cursor
   else:
    target=next((i for i in range(cursor+1,10) if rows[i][0]!=255),0);key=rows[target]
    assert stop==0x7D14 and s.registers[D]*256+s.registers[E]==int.from_bytes(key[:2],'little') and s.registers[H]*256+s.registers[L]==int.from_bytes(key[2:4],'little')
    assert m[0x7C99]+256*m[0x7C9A]==0x990A+5*target
   assert_common(rows,empty);counts['cycle_a']+=1
 # Проверка общего центрирования до общего рисунка, текущий Variant намеренно отличается от сохранённого в A.
 for first in (0,0x7F7F,0x0038,0x4B38):
  for size in range(256):
   for matched in (False,True):
    second=(size*257)^0xA75D;key=first.to_bytes(2,'little')+second.to_bytes(2,'little')+bytes([size]);rows=filled.copy()
    if matched:rows[0]=key
    fixture(rows,empty,selected,0x993D);put(0x6304,[size,255-size]);put(0x983F,key[:4]+bytes([size^255]));r=s.registers;r[D],r[E]=first>>8,first&255;r[H],r[L]=second>>8,second&255
    entry=0x7D08 if size&1 else 0x7D14;r[PC]=entry
    # Проверка продолжения через 7D14 только в центрировании, циклический выбор останавливается перед ним.
    assert run(entry,allow_center=True)==0x7B9B
    x=((first&255)<<8)|(second&255);y=(first&0xFF00)|(second>>8);cx,cy,flags=center(x,y,size,255-size)
    assert bytes(m[0x6300:0x6304])==bytes([cx&255,cy&255,cx>>8,cy>>8]) and bytes(m[0x9844:0x9849])==key[:4]+bytes([size if matched else 0])
    assert (r[H]*256+r[L],r[D]*256+r[E],r[B]*256+r[C],r[A],r[F],r[SP])==(((cy>>8)<<8)|(cx>>8),((cy&255)<<8)|(cx&255),0xFF00|(-((255-size)>>1)&255),0x10,flags,0x7FFE)
    assert m[0x78D7]==(1 if entry==0x7D08 else 0xA7) and m[0x6306]==0x10 and r[10:12]==initial[10:12];counts['center_key']+=1
 assert protected_prefix_calls==serial==sum(counts.values())+clear_lengths+cycle_early==42284
 assert snapshot_draw_protection(m,protected)==before_protected
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes();manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
 source_entry=next(row for row in manifest['entries'] if row['slot']==4)
 assert station==disk[source_entry['offset']:source_entry['offset']+source_entry['length']]
 preservation=dict(CPU_prefix_calls=protected_prefix_calls,main_profiles=sum(counts.values()),
  clear_length_profiles=clear_lengths,early_cycle_profiles=cycle_early,
  protected_physical_bytes=len(protected),protected_absolute_addresses=sorted(protected_addresses),
  protected_write_attempts=0,whole_series_final_protected_snapshot_unchanged=True,
  original_wrapper_count=46,watch_covers_only_CPU_execution_not_fixture_writes=True,
  redraw_secondary_order_and_all_UI_lifecycles_proved=False)
 report=dict(passed=True,producer_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
  original_disk_sha256=manifest['sha256'],station_sha256=hashlib.sha256(station).hexdigest(),
  shared_protection_source_sha256=hashlib.sha256((ROOT/'Tools/Disasm/Research/CheckEquipmentTradeMode.py').read_bytes()).hexdigest(),
  control_flow_sha256=hashlib.sha256((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()).hexdigest(),
  draw_list_prefix_preservation=preservation,cycle_early_all_F_full_context_except_time=cycle_early,selection_own_each_R_checked=True,cycle_mutable_cursor_opcode_only=True,selection_original_full_bytes_except_cursor_immediate=True,selection_own_M1_by_address={hex(key):sorted(value) for key,value in costs.items() if key>=0x7C8E},mutation_own_original_full_bytes_each_R_checked=True,mutation_initial_R_values=256,clear_lengths_0_to_10_and_nonterminating_negative_bytes=clear_lengths,mutation_own_M1_by_address={hex(key):sorted(value) for key,value in costs.items() if key<0x7C8E},mutation_own_steps_by_address={hex(key):value for key,value in own_steps.items() if key<0x7C8E},banked_search_and_redraw_R_not_checked=True,cases=counts,shifted_insert_cases=shifted,variant_ignored_by_lookup=True,all_ten_slot_hole_masks=True,insertion_immediate_hole_and_shifted_hole_have_different_target=True,first_byte_only_tombstones=True,scope='original_mutations_and_banked_lookup_until_refresh_or_secondary_order_entry',redraw_executed=False,secondary_order_executed=False,irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/StoredPointEditsVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
