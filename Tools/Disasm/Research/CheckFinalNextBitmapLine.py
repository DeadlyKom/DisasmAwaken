"""Все адреса bitmap и входные F, независимая ULA-строка, точные AF, R и отсутствие записей.

Документация: ../../../Docs/FinalNextBitmapLine.md
"""
import collections,json
from Analyze import payload
from CheckFinal import ROOT,screen_offset
from CheckPreviewCoordinateMultiply import Memory
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers
from PackedRefreshTrace import PackedRefreshTrace
from CheckWorldSignature import logical_flags
from PreviewEdgeRasterOracle import arithmetic


def main():
 raw=payload(29);m=Memory([0]*65536);m[0x6000:0x6000+len(raw)]=raw;m[0xBFFE:0xC000]=[255,63]
 s=Simulator(m);initial=get_registers({'SP':0xBFFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 rows=[row for region in flow if region['name']=='Final' for row in region['instructions'] if 0x6296<=row['address']<0x62A5]
 assert len(rows)==12 and sum(len(bytes.fromhex(row['hex'])) for row in rows)==15
 for row in rows:
  code=bytes.fromhex(row['hex']);offset=row['address']-0x6000
  assert raw[offset:offset+len(code)]==code
 refresh=PackedRefreshTrace(rows,0);counts=collections.Counter();seeds=set();cases=0
 for y in range(192):
  for column in range(32):
   source=0x4000+screen_offset(y)+column
   target=0x4000+screen_offset(y+1)+column if y<191 else 0x5800+column
   # Адрес берётся из независимой ULA-формулы, флаги различают три реальные ветви.
   if y%8!=7:a=(y+1)&7;f=logical_flags(a)|16;cost=4;kind='inside_character'
   elif y%64==63:a,f=arithmetic(source&255,32);cost=8;kind='next_screen_third'
   else:a,f=arithmetic(((source>>8)+1)&255,8,True);cost=12;kind='next_character_row'
   for input_f in range(256):
    s.registers[:]=initial;r=s.registers;r[:2]=[input_f^0xA5,input_f];r[6:8]=[source>>8,source&255]
    seed=(input_f*73+y+column)&255;r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;before=r.copy();seeds.add(seed)
    refresh.initial_r=seed;refresh.m1=refresh.steps=0;refresh.prefix_counts.clear();r[24]=0x6296;m.recording=True;m.writes=[]
    # Проверка исходных команд и полного контекста для каждого адреса и всех входных флагов.
    for _ in range(16):
     if r[24]==0x3FFF:break
     refresh.before(m,r[24],r[15]);s.run();refresh.after(r[15])
    else:raise AssertionError(('instruction_limit',y,column,input_f))
    refresh.finish(r[15]);assert refresh.m1==refresh.steps==cost
    wanted=before.copy();wanted[:2]=[a,f];wanted[6:8]=[target>>8,target&255];wanted[12]=0xC000;wanted[24]=0x3FFF;wanted[15]=(seed&128)|((seed+cost)&127)
    assert all(r[index]==wanted[index] for index in range(len(r)) if index!=25),(y,column,input_f,r[:8],wanted[:8])
    assert not m.writes and m[0xBFFE:0xC000]==[255,63]
    counts[kind]+=1;cases+=1
 assert seeds==set(range(256))
 report=dict(passed=True,cases=cases,paths=dict(counts),all_192_rows_and_32_columns=True,all_256_input_flags_per_address=True,
  independent_ULA_next_row_addresses=True,last_row_enters_5800_attributes=True,exact_AF_all_registers_except_T=True,
  no_memory_writes_and_return_bytes_preserved=True,all_initial_R_values=True,every_instruction_R_and_original_bytes_checked=True,
  R_bit7_and_varied_I_IM_IFF_preserved=True,M1=dict(inside_character=4,next_screen_third=8,next_character_row=12),
  command_count_equals_M1=True,addresses_outside_bitmap_not_claimed=True,assembly_executed=False,native_execution=False,irq_executed=False)
 (ROOT/'Tools/Disasm/Reports/FinalNextBitmapLineVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
