"""Общие хвосты рисунка списков и нормализации B с настоящей картой и необязательной информационной панелью."""
from pathlib import Path
import collections,hashlib,json,sys
from CheckPreviewFrame import FrameRefreshTrace
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,PC,SP
from CheckRowHighlight import make_context
from CheckScreenUpdate import PortTrace,put,pointer_image
from CheckEquipmentTradeMode import (ProtectedDrawMemory,draw_list_protection,
 snapshot_draw_protection,prepare_original_draw_list)


def main():
 station,_,banks=make_context();initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 pointers,protected_addresses,protected=draw_list_protection(station)
 list_profiles=[]
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes());groups={}
 for start,end in ((0x7B9B,0x7BA8),(0x7C4A,0x7C5A)):
  groups[start]=[row for region in flow if region['name']=='Station' for row in region['instructions'] if start<=row['address']<end]
  for row in groups[start]:
   raw=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(raw)]==raw
 own_costs=collections.defaultdict(set)
 cases=wakeups=0;baseline=bytes((i*73+(i>>5)*19+17)&255 for i in range(6912))
 for entry in (0x7B9B,0x7C4A):
  for count in range(11):
   for info in (False,True):
    for page in (0x10,0x18):
     m=ProtectedDrawMemory(banks=[b.copy() for b in banks],out7ffd=page);m[0x6306]=page;s=Simulator(m);trace=PortTrace(s);s.set_tracer(trace)
     put(m,0x6DA9,[11,0]);put(m,0xF1AD,[1,1,12,12,0,0]);put(m,0x7690,[19,0]);put(m,0xF0FD+19*16,[16,0,16,24,0,13]);put(m,0x8500,bytes([0x80,255])*128);put(m,0x8600,bytes(768));put(m,0x6307,[0,0]);put(m,0x9A8D,[255,255]);put(m,0x9A90,[0x58,0x9A]);m[0x6548]=1;m[0x9B16]=0
     put(m,0x6300,[0,0,0,0,80,72]);put(m,0x983F,bytes([0x70])*4+bytes([0]));put(m,0x9844,bytes([0x70])*4+bytes([0]));put(m,0x988E,[0,0]);m[0x99A3]=0x80;m[0x99B4]=1
     # Полный A задаёт читаемый положительный байт при обратном поиске пустого B, новый сторож не добавляется.
     put(m,0x990A,b''.join(bytes([1+i,0,2+i,3+i,4+i]) for i in range(10))+bytes([0x80]));rows=[bytes([i+1,0,10+i,20+i,30+i]) if i<count else bytes([255,0xA7,0xB8,0xC9,0xDA]) for i in range(10)];put(m,0x993D,b''.join(rows)+bytes([0x80]));put(m,0x6309,(0x993D+45).to_bytes(2,'little'));put(m,0x9970,bytes([0xA2])+bytes([0xB7])*10)
     put(m,0x9CA6,[0xDE,0xF3]);put(m,0xF3DE,(bytes([0x8F,0x76]) if info else b'')+bytes([1,1]));put(m,0x4000,baseline);put(m,0x7FFE,[255,63]);s.registers[:]=initial;r=s.registers;r[PC]=entry;r[15]=(cases*73+19)&255;wakes=0;original_B400=bytes(m[0xB400:0xB410]);proofs={key:FrameRefreshTrace(rows,r[15]) for key,rows in groups.items()}
     # Сохранение обеих ветвей поиска панели 19 при остальных исходных обёртках в списке.
     rotation=cases%46;prepare_original_draw_list(m,pointers,rotation)
     ordered_keys=list(range(rotation,46))+list(range(rotation))
     if not info:ordered_keys.remove(19)
     put(m,0xF3DE,b''.join(pointers[key].to_bytes(2,'little') for key in ordered_keys)+b'\x01\x01')
     before_protected=snapshot_draw_protection(m,protected);m.protected=protected;m.watch=True
     for _ in range(400000):
      if r[PC]==0x3FFF:break
      halt=(r[PC]==0xC14B and m.o7ffd&7==1) or (r[PC]==0xC089 and m.o7ffd&7==0)
      if halt:assert m[r[PC]]==0x76;r[PC]+=1;wakes+=1
      else:
       own=next((proof for proof in proofs.values() if r[PC] in proof.instructions),None)
       if own:own.before(m,r[PC],r[15])
       s.run()
       if own:own.after(r[15])
     else:raise AssertionError(('instruction_limit',hex(entry),count,info,page,hex(r[PC])))
     m.watch=False
     assert not m.protected_writes and snapshot_draw_protection(m,protected)==before_protected
     list_profiles.append(dict(entry=entry,secondary_count=count,information_panel=info,
      initial_page=page,initial_rotation=rotation,original_keys=ordered_keys.copy(),
      final_key_count=len(ordered_keys),protected_write_attempts=len(m.protected_writes)))
     assert m[0x6306]==m.o7ffd==0x10 and r[SP]==0x8000 and r[10:12]==initial[10:12] and r[A]==0x10
     assert m.banks[7][:6912]==list(baseline) and m[0x6D75]==m[0x6D90]==0 and m[0x6D7B]==1 and m[0xBD26]==0
     assert bytes(m[0x993D:0x9970])==b''.join(rows)+bytes([0x80])
     if entry==0x7C4A:
      assert m[0x6309]+256*m[0x630A]==0x993D+5*max(count-1,0)
      assert m[0x9970]==0xA0|count and m[0x9971:0x9971+count]==list(range(0,5*count,5)) and m[0x9971+count:0x997B]==[0xB7]*(10-count)
     else:assert m[0x6309:0x630B]==[0x6A,0x99] and m[0x9970:0x997B]==[0xA2]+[0xB7]*10
     assert proofs[0x7B9B].m1==proofs[0x7B9B].steps==5
     assert proofs[0x7C4A].m1==proofs[0x7C4A].steps==(6 if entry==0x7C4A else 0)
     for key,proof in proofs.items():own_costs[key].add(proof.m1)
     assert bytes(m[0xB400:0xB410])==original_B400
     assert r[F]==0x44
     assert wakes==2+int(info);cases+=1;wakeups+=wakes
 assert len(list_profiles)==88
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes();manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
 source_entry=next(row for row in manifest['entries'] if row['slot']==4)
 assert station==disk[source_entry['offset']:source_entry['offset']+source_entry['length']]
 list_proof=dict(CPU_cases=88,protected_physical_bytes=len(protected),profiles=list_profiles,
  protected_absolute_addresses=sorted(protected_addresses),protected_write_attempts=0,
  original_keys_with_info_panel=46,original_keys_without_info_panel=45,
  head_wrapper_indices_handler_words_list_and_zero_tail_unchanged=True,
  exact_both_information_panel_search_outcomes_retained=True,
  all_UI_lifecycles_or_arbitrary_geometry_and_IRQ_proved=False)
 report=dict(passed=True,producer_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
  original_disk_sha256=manifest['sha256'],station_sha256=hashlib.sha256(station).hexdigest(),
  shared_protection_source_sha256=hashlib.sha256((ROOT/'Tools/Disasm/Research/CheckEquipmentTradeMode.py').read_bytes()).hexdigest(),
  control_flow_sha256=hashlib.sha256((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()).hexdigest(),
  full_draw_list_refresh_verification=list_proof,own_original_full_bytes_each_R_checked=True,own_M1_by_address={hex(key):sorted(value) for key,value in own_costs.items()},initial_R_values=88,original_B400_code_preserved=True,stock_F3DE_list_used=True,halt_opcode_wait_and_IRQ_excluded=True,whole_helper_R_not_checked=True,cases=cases,secondary_counts=list(range(11)),original_order_and_map_scene_executed=True,optional_information_panel_executed=True,initial_pages=[16,24],final_page=16,screen_snapshot_compared=True,whole_bitmap_independent_oracle=False,explicit_halt_wakeups=wakeups,calls_stubbed=False,irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/StoredPointRefreshVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
