"""Общая модель входов глифов сдвига 0..7, их префиксов и настоящего ReturnGlyph."""
from pathlib import Path
import argparse,json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,H,L,D,E,SP,PC
from CheckPreviewFrame import FrameRefreshTrace
from CheckPreviewCoordinateMultiply import Memory
from CheckInsetFrame import bitmap_address


def main(shift=0,edge=False):
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--split-only",action="store_true");args=parser.parse_args();split=args.split_only
 assert shift in (0,1,2,3,4,5,6,7) and (not edge or shift in (1,2,3,4,5,6,7))
 full,stride,limit=(0xAF0C,5,0xAF36) if shift==0 else (0xAF67,15,0xAFE0)
 prefix,prefix_limit=(0xAF36,0xAF67) if shift==0 else (0xAFE0,0xB057)
 if edge:
  full,stride,limit=0xB057,6,0xB089
  prefix,prefix_limit=0xB089,0xB0C1
 if shift==2 and not edge:
  full,stride,limit=0xB0C1,18,0xB152
  prefix,prefix_limit=0xB152,0xB1DE
 if edge and shift==2:
  full,stride,limit=0xB1DE,8,0xB220
  prefix,prefix_limit=0xB220,0xB266
 if shift==3 and not edge:
  full,stride,limit=0xB266,21,0xB30F
  prefix,prefix_limit=0xB30F,0xB3B0
 if edge and shift==3:
  full,stride,limit=0xB3B0,10,0xB402
  prefix,prefix_limit=0xB402,0xB456
 if shift==4 and not edge:
  full,stride,limit=0xB456,24,0xB514
  prefix,prefix_limit=0xB521,0xB5D7
 if edge and shift==4:
  full,stride,limit=0xB5D7,11,0xB631
  prefix,prefix_limit=0xB631,0xB68C
 if shift==5 and not edge:
  full,stride,limit=0xB68C,21,0xB735
  prefix,prefix_limit=0xB735,0xB7D6
 if edge and shift==5:
  full,stride,limit=0xB7D6,10,0xB828
  prefix,prefix_limit=0xB828,0xB87C
 if shift==6 and not edge:
  full,stride,limit=0xB87C,18,0xB90D
  prefix,prefix_limit=0xB90D,0xB999
 if edge and shift==6:
  full,stride,limit=0xB999,9,0xB9E3
  prefix,prefix_limit=0xB9E3,0xBA30
 if shift==7 and not edge:
  full,stride,limit=0xBA30,15,0xBAA9
  prefix,prefix_limit=0xBAA9,0xBB20
 if edge and shift==7:
  full,stride,limit=0xBB20,8,0xBB62
  prefix,prefix_limit=0xBB62,0xBBA8
 carry_independent=(edge and shift>=3) or (not edge and shift>=5)
 tail_correction=1 if shift==4 and not edge else 0
 row_m1={1:6,2:8,3:9,4:10,5:9,6:8,7:7}[shift] if edge else {5:21,6:18,7:15}[shift] if shift>=5 else 11+3*shift if shift else 5
 split_base_m1=8*row_m1+(27 if shift and not edge else 28)-tail_correction
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 entry=next(row for row in manifest['entries'] if row['slot']==4)
 source=(ROOT/(entry['path']+'.sectors.bin')).read_bytes()
 m=Memory([0]*65536);m[0x6000:0x6000+len(source)]=source;s=Simulator(m)
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 rows=[row for region in flow if region['name']=='Station' for row in region['instructions']
       if full<=row['address']<limit or 0xB514<=row['address']<0xB521
       or split and (prefix<=row['address']<prefix_limit or 0xAEFF<=row['address']<0xAF0C)]
 for row in rows:
  raw=bytes.fromhex(row['hex']);assert source[row['offset']:row['offset']+len(raw)]==raw
 proof=FrameRefreshTrace(rows,0);cases=0;costs={};seeds=set();own_costs={};wraps=set()
 if split:
  # Проверка неизменного opcode JP, его цель сверяется с физическим вторым словом маршрута.
  proof.instructions[0xAF09]=proof.instructions[0xAF09][:1]
 positions=(((bg,col,base) for bg,col in ((0,31 if edge else 0),(0x96,31 if edge else 30 if shift else 31)) for base in (0,56,120,176)) if split else ((0,31 if edge else 0,0),(0x96,31 if edge else 0,0),(0x69,31 if edge else 30 if shift else 31,0),(255,31 if edge else 30 if shift else 31,0)))
 fixtures=[(bg,col,base,carry_in) for bg,col,base in positions for carry_in in ((0,1) if carry_independent else (0,))]
 # Проверка каждого входа, всех байтов рисунка, фонов и допустимых крайних колонок.
 for count in range(1,8 if split else 9):
  costs[count]=set();own_costs[count]=set()
  for value in range(256):
   for background,column,base,carry_in in fixtures:
    seed=value;seeds.add(seed);y=base+8-count;address=bitmap_address(y,column)
    glyph=0x8A00+8*65;start=prefix+stride*(7-count) if split else full+stride*(8-count)
    route=(16*shift+8*int(column==31)+(y&7));route_pointer=0x9200+4*route+2
    target=int.from_bytes(source[route_pointer-0x6000:route_pointer-0x6000+2],"little")
    if split:assert target==full+stride*count
    m[0x4000:0x6000]=[background]*0x2000
    pattern=[value^((i*73)&255) for i in range(8 if split else count)];m[glyph:glyph+len(pattern)]=pattern
    words=[((value<<8)|background)^mask for mask in (0xA55A,0x1357,0x2468,0x369C,0x47AD,0x58BE,0x69CF)]
    frame=b''.join(word.to_bytes(2,'little') for word in words)+b'\xff\x3f'
    m[0x7FF0:0x8000]=frame
    initial=get_registers({'HL':address,'DE':glyph,'BC':0x36C9,'AF':(value<<8)|0x44|carry_in,
     '^AF':0x4567,'^HL':0x5678,'^DE':0x6789,'^BC':0x789A,'IX':0x89AB,'IY':0x5C3A,'SP':0x7FF0,'PC':start},None,False)
    initial[14],initial[15],initial[26],initial[27]=seed^0x5A,seed,seed&1,seed%3
    if split:initial[22],initial[23]=route_pointer>>8,route_pointer&255
    s.registers[:]=initial;r=s.registers
    expected=initial.copy();expected[A],expected[F]=0,0x45
    # Восстановление семи физических слов независимо от исполнения POP и EXX.
    for register,word in ((6,words[4]),(4,words[6]),(2,words[5]),(22,words[1]),(20,words[3]),(18,words[2]),(16,words[0])):
     expected[register],expected[register+1]=word>>8,word&255
    carry=(address&255)+32>255;wraps.add(carry)
    total=(split_base_m1+(0 if carry else 3)) if split else (row_m1*count+13 if edge else row_m1*count+12-tail_correction if shift else 5*count+13);expected[15]=(seed&128)|((seed+total)&127);expected[SP],expected[PC]=0x8000,0x3FFF
    writes=[(bitmap_address(y+i,column),background^bits) for i,bits in enumerate(pattern)]
    if shift:
     # Расчёт двух соседних вкладов по пикселям отдельно от процессорных вращений.
     writes=[]
     for i,bits in enumerate(pattern):
      row_address=bitmap_address(y+i,column)
      writes.append((row_address,background^(bits>>shift)))
      if not edge:writes.append((row_address+1,background^((bits&((1<<shift)-1))<<(8-shift))))
    if split:
     insertion=count*(2 if shift and not edge else 1)
     writes[insertion:insertion]=[(0xAF0A,target&255),(0xAF0B,target>>8)]
    proof.initial_r=seed;proof.m1=proof.steps=0;proof.prefix_counts.clear();m.writes=[];m.recording=True;own=0
    while r[PC]!=0x3FFF:
     pc=r[PC]
     if split and pc==0xAF09:assert m[0xAF0A]+256*m[0xAF0B]==target
     proof.before(m,pc,r[15]);s.run();proof.after(r[15])
     if shift==4 and not edge and pc==0xB513:assert r[PC]==0xB514
     if split and prefix<=pc<prefix_limit:own+=proof.increment
    m.recording=False;proof.finish(r[15])
    assert proof.m1==total and m.writes==writes
    assert all(r[i]==expected[i] for i in range(len(r)) if i!=25)
    assert bytes(m[0x7FF0:0x8000])==frame
    assert all(m[a]==result for a,result in writes)
    if split:assert own==row_m1*count+(6 if carry else 9)
    own_costs[count].add(own);costs[count].add(total);cases+=1
 assert seeds==set(range(256))
 report=dict(passed=True,sequential_ReturnGlyph=(shift==4 and not edge),input_Carry_values=(2 if carry_independent else 1),cases=cases,initial_R_values=len(seeds),rows_entries=list(costs),
  own_M1_formula=(f'{row_m1}*N+6 carry / {row_m1}*N+9 no carry' if split else f'{row_m1}*N' if edge else f'{row_m1}*N-{1+tail_correction}' if shift else '5*N'),full_M1_formula=(f'{split_base_m1} carry / {split_base_m1+3} no carry' if split else f'{row_m1}*N+13' if edge else f'{row_m1}*N+{12-tail_correction}' if shift else '5*N+13'),shift=shift,edge=edge,
  split_prefix=split,own_M1={str(k):sorted(v) for k,v in own_costs.items()} if split else None,full_M1={str(k):sorted(v) for k,v in costs.items()},
  every_original_instruction_and_R_checked=True,exact_XOR_write_sequence=True,
  full_restored_context_checked=True,no_stack_writes=True,frame_bytes=16,
  synthetic_row_patterns=True,arbitrary_frame_overlap_checked=False,
  irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/((f'Tools/Disasm/Reports/SplitGlyphEdge{shift}Verification.json' if edge else f'Tools/Disasm/Reports/SplitGlyphShift{shift}Verification.json' if shift else 'Tools/Disasm/Reports/SplitGlyphShift0Verification.json') if split else f'Tools/Disasm/Reports/GlyphEdge{shift}Verification.json' if edge else f'Tools/Disasm/Reports/GlyphShift{shift}Verification.json' if shift else 'Tools/Disasm/Reports/GlyphShift0Verification.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False))


if __name__=='__main__':main()
