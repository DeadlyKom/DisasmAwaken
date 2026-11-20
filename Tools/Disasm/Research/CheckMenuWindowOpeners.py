"""Три исходных входа окон меню, полный физический хвост и сохранённая геометрия."""
import json
from ProbeShipPreviewCallbacks import Fixture,ROOT,make_context,put
from CheckHelpNewsOpening import move,opening_rows,run_opening
from skoolkit.simutils import SP


ENTRIES=((0xA7E3,41),(0xA7E9,42),(0xA7EF,44))


def main():
 station,_,base=make_context();cases=0
 symbols=json.loads((ROOT/'Tools/Disasm/Reports/Symbols.json').read_bytes())
 names={41:'DrawEnvironmentPanel',42:'DrawGameSettings',44:'DrawLoadSlotPanel'}
 for entry,key in ENTRIES:
  rows=opening_rows(station,entry,entry+6);assert len(rows)==2
  draw=symbols['Station.'+names[key]+'.Entry']
  for kind in range(4):
   for disabled in (False,True):
    for height in range(256):
     f=Fixture(base,page=0x18 if kind&1 else 0x10);m=f.memory;r=f.sim.registers
     record=0xF0FD+16*key
     assert m[record+12]+256*m[record+13]==draw
     put(m,draw,(0xC9 if disabled else 0x21,key,0));put(m,0x5F00,(0xC9,key,0,0xC9));put(m,0x5F08,(0x21,63,0,0xC9))
     original=bytearray(m[record:record+16]);original[:4]=bytes((0xA0,0xB0,1,1));original[8:12]=bytes(((height+key)&255,(height*3+key)&255,(height*5+key)&255,height));put(m,record,original)
     pointers=() if kind==0 else (0x5F08,draw) if kind==1 else (draw,0x5F08) if kind==2 else (0x5F00,draw,0x5F08)
     prefix=b''.join(pointer.to_bytes(2,'little') for pointer in pointers)+bytes((1,1))
     blob=prefix+bytes((index*73+height)&255 for index in range(512-len(prefix)))
     put(m,0xF3DE,blob);m[0x9A82]=0xA7
     expected,selected=move(blob,{draw:key,0x5F00:key,0x5F08:63},draw,key)
     screen=bytes(m[0x4000:0x5B00]);code=bytes(m[0xB400:0xB410]);page=m.o7ffd;f.trace.writes.clear()
     assert run_opening(f,rows,height)==2
     wanted=bytearray(original);wanted[:4]=wanted[8:12]
     assert bytes(m[record:record+16])==wanted
     assert bytes(m[0xF3DE:0xF5DE])==expected
     assert r[6:8]==[selected>>8,selected&255] and r[4:6]==[0,key] and r[2:4]==f.initial[2:4]
     assert r[:2]==[height,0xA4] and r[8:12]==f.initial[8:12] and r[16:24]==f.initial[16:24] and r[SP]==0x8000
     assert bytes(m[0x4000:0x5B00])==screen and bytes(m[0xB400:0xB410])==code
     assert m[draw]==(0xC9 if disabled else 0x21) and m[0x5F00]==0xC9 and m[0x9A82]==0
     assert m.o7ffd==m[0x6306]==page and not f.trace.writes
     cases+=1
 report=dict(passed=True,cases=cases,own_original_full_bytes_each_R_checked=True,own_M1=2,initial_R_values=256,
  restored_four_bounds_all_other_fields_preserved=True,whole_512_byte_physical_list_compared=True,
  empty_last_nonlast_duplicate_and_C9_alias_cases=True,disabled_drawers_not_enabled=True,
  screen_attributes_and_B400_code_preserved=True,no_port_writes=True,
  whole_restore_helper_R_not_checked=True,irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/MenuWindowOpenersVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
