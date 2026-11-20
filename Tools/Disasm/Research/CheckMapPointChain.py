"""Полный D1AC, реальные классификация, отсечение и три режима линий, независимый экранный результат."""
from pathlib import Path
import collections,json,random,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,SP,PC
from CheckPreviewFrame import FrameRefreshTrace
from CheckRowHighlight import make_context
from CheckInsetFrame import bitmap_address
from CheckMapLine import points
from CheckClipSegment import outcode,encoded
from CheckWorldSignature import logical_flags
from PreviewEdgeRasterOracle import registers as raster_registers
from CheckSignedDivision import expected as divide_expected


def intersection(first,second,boundary):
 x1,y1=first;x2,y2=second;number=(y1-y2)*(x1-boundary);den=x2-x1
 assert den
 magnitude=-number-1 if number<0 else number;quotient=magnitude//abs(den)
 if (number<0)!=(den<0):quotient=quotient^65535
 coordinate=(quotient+y1)&65535;value=0 if coordinate&32768 else coordinate&255 if coordinate&255<192 else 255
 return boundary,value


def clipped(first,second):
 c1,c2=outcode(*first),outcode(*second)
 if c1&c2:return None
 if c1==c2==0:return first,second
 # Здесь проверяется подмножество с боковыми пересечениями, другие четыре внешние зоны нужны отдельно.
 assert (c1|c2)&~3==0
 if c1==0:first,second=second,first;c1,c2=c2,c1
 start=intersection(first,second,0 if c1==2 else 255)
 return start,second if not c2 else intersection(first,second,0 if c2==2 else 255)


def side_clip_alt(first,second):
 # Расчёт AF' последнего полного бокового пересечения, положительная точка переносится во вторую запись.
 if outcode(*first)==0:first,second=second,first
 x1,y1=first;x2,y2=second;last_code=outcode(*second) or outcode(*first)
 assert last_code in (1,2)
 boundary=0 if last_code==2 else 255;number=(y1-y2)*(x1-boundary);divisor=x2-x1
 assert divisor and abs(number)<0x80000000 and abs(divisor)<32768
 # Расчёт деления с дополнением отрицательного числителя и Carry от знакового умножения.
 quotient,_,alt_flags,_,_,_=divide_expected(number,divisor,int((x2&65535)<(x1&65535)),int(number<0),0)
 return quotient&255,alt_flags


def main():
 _,source,banks=make_context();memory=bytearray(65536);memory[0x4000:0x8000]=bytes(banks[5]);memory[0x8000:0xC000]=bytes(banks[2]);memory[0xC000:0xC000+len(source)]=source
 sim=Simulator(memory);initial=get_registers({'SP':0x7FFE,'HL':0x993D,'DE':0x9970,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,
  '^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 memory[0x7FFE:0x8000]=bytes([255,63]);sim.registers[:]=initial;sim.registers[D]=240;sim.registers[E]=248;sim.run(start=0xC49B,stop=0x3FFF)
 baseline=bytes((i*73+(i>>5)*19+17)&255 for i in range(6912));rng=random.Random(0xD1AC);counts=collections.Counter();edges=rendered=pixels=0
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes());rows=[]
 for region in flow:
  if region['name']!='Map':continue
  for row in region['instructions']:
   code=bytes.fromhex(row['hex']);size=4 if code[:2] in (b'\xdd\xcb',b'\xfd\xcb') else 2 if code[0] in (0xCB,0xDD,0xED,0xFD) else 1
   rows.append(dict(address=row['address'],hex=code[:size].hex()))
 refresh=FrameRefreshTrace(rows,0);original_opcodes=refresh.instructions.copy();refresh_seeds=set();refresh_costs=set();early_contexts=0;executions=0;line_calls=0;normal_main_contexts=0;normal_full_contexts=0;normal_pending=collections.Counter();clip_alt_checks=0
 # Проверка реальных размеров списка 0..10, всех битов заголовка и перемешанных либо повторённых пятибайтовых индексов.
 for count in range(11):
  for style in range(4):
   for high in range(4):
    for seed in range(24):
     header=(high<<6)|(style<<4)|count
     if seed==0:coordinates=[(rng.randrange(-96,0),rng.randrange(176)) for _ in range(count)]
     elif seed==1:coordinates=[(rng.randrange(255,352),rng.randrange(176)) for _ in range(count)]
     elif seed==2:coordinates=[(rng.randrange(255),rng.randrange(-96,0)) for _ in range(count)]
     elif seed==3:coordinates=[(rng.randrange(255),rng.randrange(255,352)) for _ in range(count)]
     else:coordinates=[(rng.randrange(-96,352) if seed&1 else rng.randrange(255),rng.randrange(176)) for _ in range(count)]
     order=list(range(count));rng.shuffle(order)
     if count and seed%3==0:order=[rng.randrange(count) for _ in range(count)]
     source_points=bytearray()
     for x,y in coordinates:
      wx,wy=0x4000+x,0x4000+y;source_points.extend([wx>>8,wy>>8,wx&255,wy&255,rng.randrange(256)])
     record_bytes=bytes(source_points)+bytes([0xA7])*(50-len(source_points));order_bytes=bytes([header])+bytes(i*5 for i in order)+bytes([0xA7])*(10-count)
     memory[0x993D:0x996F]=record_bytes;memory[0x9970:0x997B]=order_bytes;memory[0x6300:0x6304]=bytes([0,0,0x40,0x40])
     memory[0xF800:0xF84C]=bytes([0xA7])*76;memory[0x4000:0x5B00]=baseline;memory[0xDE3C:0xDE3E]=bytes([0xA7,0x55]);memory[0xD306]=0x77
     expected=bytearray(baseline);aggregate=0;common=15
     for p in coordinates:aggregate|=encoded(*p);common&=outcode(*p)
     mode='clear' if style==0 else 'set' if style==1 else 'xor';mode_bytes=bytes([0xA1,0x30]) if style==0 else bytes([0xB1,0x38]) if style==1 else bytes([0xA9,0x38])
     last_af=last_de=None;last_alt=(5*count,0x42|((5*count)&0x28));last_kind=None;expected_clip_alts=[]
     if count>=2 and not common:
      for i in range(count-1):
       pair=clipped(coordinates[order[i]],coordinates[order[i+1]]);edges+=1
       if pair is None:
        shared=outcode(*coordinates[order[i]])&outcode(*coordinates[order[i+1]])
        last_af=(shared<<4,logical_flags(shared<<4)|0x10);last_de=coordinates[order[i+1]][1]&65535;last_kind='common_reject'
        continue
       if outcode(*coordinates[order[i]])|outcode(*coordinates[order[i+1]]):
        last_alt=side_clip_alt(coordinates[order[i]],coordinates[order[i+1]]);expected_clip_alts.append(last_alt)
       last_kind='equal' if pair[0]==pair[1] else 'raster'
       last_de=(pair[1][1]<<8)|pair[1][0] if last_kind=='equal' else (max(abs(pair[1][0]-pair[0][0]),abs(pair[1][1]-pair[0][1]))<<8)|min(abs(pair[1][0]-pair[0][0]),abs(pair[1][1]-pair[0][1]))
       if last_kind=='equal':last_af=(pair[1][1],0x42)
       rendered+=1
       for x,y in points(*pair):
        assert 0<=x<256 and 0<=y<192,(coordinates,order,pair)
        address=bitmap_address(y,x//8)-0x4000;mask=128>>(x&7)
        if mode=='clear':expected[address]&=255^mask
        elif mode=='set':expected[address]|=mask
        else:expected[address]^=mask
        pixels+=1
       if last_kind=='raster':
        context=raster_registers((pair[0][1],pair[0][0]),(pair[1][1],pair[1][0]),{'clear':'and','set':'or','xor':'xor'}[mode],expected)
        last_af=context['af'];last_alt=context['alt_af']
     # Восстановление исходных изменяемых точек рисователя перед независимой сценой.
     memory[0xD2EE:0xD418]=source[0x12EE:0x1418];memory[0xD306]=0x77
     sim.registers[:]=initial;r=sim.registers;initial_r=executions&255;r[15]=initial_r;r[14]=initial_r^0xA5;r[26]=initial_r&1;r[27]=initial_r%3;r[PC]=0xD1AC;before=r.copy();refresh_seeds.add(initial_r)
     refresh.initial_r=initial_r;refresh.m1=refresh.steps=0;refresh.prefix_counts.clear();refresh.instructions=original_opcodes.copy();clip_index=0
     # Проверка полного R, активные opcode рисователя определяются входными концами и режимом сцены.
     for _ in range(200000):
      pc=r[PC]
      if pc==0x3FFF:break
      if pc==0xD2D1:
       assert tuple(r[16:18])==expected_clip_alts[clip_index],(count,style,high,seed,clip_index,r[16:18],expected_clip_alts)
       clip_index+=1;clip_alt_checks+=1
      if pc==0xD2EE:
       x,y,end_x,end_y=memory[0xDE2B:0xDE2F];line_calls+=1
       if (x,y)!=(end_x,end_y):
        if end_y<y:x,y,end_x,end_y=end_x,end_y,x,y
        right=end_x>x;x_major=abs(end_x-x)>=end_y-y
        site=(0xD3B4 if right else 0xD338) if x_major else (0xD3F3 if right else 0xD377)
        branch=site+(3 if x_major else 0x1A)
        refresh.instructions[site]=bytes((mode_bytes[0],));refresh.instructions[branch]=bytes((mode_bytes[1],))
      refresh.before(memory,pc,r[15]);sim.run();refresh.after(r[15])
     else:raise AssertionError('Не завершена индексированная цепочка')
     refresh.finish(r[15]);assert clip_index==len(expected_clip_alts);refresh_costs.add(refresh.m1);executions+=1
     assert r[14]==before[14] and r[26:28]==before[26:28]
     if count<2 or common:
      wanted=before.copy();wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(initial_r&128)|((initial_r+refresh.m1)&127)
      if count<2:
       wanted[A]=0;wanted[F]=0x54 if count==0 else 0x42;assert refresh.m1==(3 if count==0 else 5)
      else:
       out_hl=0xF801+5*count;out_de=0xF800+5*count
       wanted[:8]=[common<<4,logical_flags(common<<4)|0x10,aggregate,outcode(*coordinates[-1]),0x47,0xAD,out_hl>>8,out_hl&255]
       wanted[16:24]=[5*count,0x42|((5*count)&0x28),0x36,0x40,out_de>>8,out_de&255,0x99,0x70]
      assert all(r[i]==wanted[i] for i in range(len(r)) if i!=25);early_contexts+=1
     assert memory[0x4000:0x5B00]==expected,(count,style,high,seed,coordinates,order)
     assert memory[0x993D:0x996F]==record_bytes and memory[0x9970:0x997B]==order_bytes
     assert r[SP]==0x8000 and r[10:12]==initial[10:12]
     if count<2:
      assert (r[H]*256+r[L],r[D]*256+r[E],r[B]*256+r[C],r[A],r[F])==(0x993D,0x9970,0x36C9,0,0x54 if count==0 else 0x42)
      assert r[8:12]==initial[8:12] and r[16:24]==initial[16:24] and memory[0xF800:0xF84C]==bytes([0xA7])*76
      assert memory[0xDE3C:0xDE3E]==bytes([0xA7,0x55]) and memory[0xD306]==0x77;counts['count_'+str(count)+'_early']+=1
     else:
      work=b''.join((x&65535).to_bytes(2,'little')+(y&65535).to_bytes(2,'little')+bytes([encoded(x,y)]) for x,y in coordinates)
      assert memory[0xF800:0xF800+5*count]==work and memory[0xF800+5*count:0xF84C]==bytes([0xA7])*(76-5*count)
      if common:
       assert (r[H]*256+r[L],r[D]*256+r[E],r[B]*256+r[C],r[A],r[F])==(0xF801+5*count,0x47AD,aggregate*256+outcode(*coordinates[-1]),common<<4,logical_flags(common<<4)|0x10)
       assert r[18:24]==[0x36,0x40,(0xF800+5*count)>>8,(0xF800+5*count)&255,0x99,0x70] and r[16:18]==[5*count,0x42|((5*count)&0x28)],(count,style,high,seed,list(r))
       assert memory[0xDE3C:0xDE3E]==bytes([0xA7,0x55]) and memory[0xD306]==0x77;counts['common_outside_swapped_sets']+=1
      else:
       assert (r[H]*256+r[L],r[B]*256+r[C],r[8]*256+r[9])==(0x9971+count,0x40,0xF800+order[-1]*5)
       assert r[18:24]==[aggregate,outcode(*coordinates[-1]),0x47,0xAD,0xF8,1+5*count]
       assert memory[0xDE3C:0xDE3E]==mode_bytes and memory[0xD306]==(0x28 if style==0 else 0x20);counts[mode+'_chain']+=1
       # Проверка обычного AF и DE по последней паре, пропущенные пары сохраняют альтернативный AF.
       assert tuple(r[:2])==last_af and r[D]*256+r[E]==last_de,(count,style,high,seed,last_kind,last_af,last_de,r[:8])
       normal_main_contexts+=1
       if last_alt is None:normal_pending[last_kind]+=1
       else:
        wanted=before.copy();out_hl=0x9971+count;out_ix=0xF800+order[-1]*5
        wanted[:8]=[*last_af,0,0x40,last_de>>8,last_de&255,out_hl>>8,out_hl&255]
        wanted[8:10]=[out_ix>>8,out_ix&255];wanted[16:24]=[*last_alt,aggregate,outcode(*coordinates[-1]),0x47,0xAD,0xF8,1+5*count]
        wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(initial_r&128)|((initial_r+refresh.m1)&127)
        assert all(r[i]==wanted[i] for i in range(len(r)) if i!=25),(count,style,high,seed,last_kind,r,wanted)
        normal_full_contexts+=1
 report=dict(passed=True,cases=sum(counts.values()),outcomes=dict(counts),edge_pairs=edges,accepted_pairs=rendered,pixel_operations=pixels,
  method='original_D1AC_full_stored_point_conversion_outcodes_real_side_clipping_and_line_raster_against_independent_screen_model',
  point_count_domain=[0,10],header_variants_checked=176,all_header_bit_positions_varied=True,all_256_header_values_tested=False,repeated_and_permuted_indices=True,top_bottom_common_reject_checked=True,
  individual_top_bottom_clipped_edges_tested=False,common_reject_returns_exchanged_general_sets=True,
  coordinate_origin=[0x4000,0x4000],table_builder_input_DE=0xF0F8,synthetic_alignment_fixture=True,
  calls_stubbed=False,irq_executed=False,native_execution=False,assembly_executed=False)
 assert refresh_seeds==set(range(256))
 report.update(every_instruction_R_and_original_opcode_checked=True,all_initial_R_values=True,
  mutable_immediate_operands_checked_each_step=False,raster_opcode_pairs_expected_from_captured_input_points_and_scene_mode=True,
  full_chain_R_traced_cases=executions,raster_calls_with_expected_patch_sites=line_calls,
  early_all_registers_except_T_checked_cases=early_contexts,all_final_registers_proved=False,
  normal_AF_DE_independently_checked_cases=normal_main_contexts,normal_all_registers_except_T_checked_cases=normal_full_contexts,
  normal_pending_AF_prime_cases=dict(normal_pending),
  all_fixture_register_contexts_proved=not normal_pending and normal_full_contexts+early_contexts==executions,
  side_clip_AF_prime_checked_at_original_return_cases=clip_alt_checks,
  zero_count_M1=3,one_count_M1=5,observed_full_M1_range=[min(refresh_costs),max(refresh_costs)],
  independent_whole_chain_M1_formula=False,R_bit7_and_varied_I_IM_IFF_preserved=True,interrupt_delivery_executed=False)
 (ROOT/'Tools/Disasm/Reports/MapPointChainVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
