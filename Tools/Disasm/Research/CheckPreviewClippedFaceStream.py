"""Реальный полный DBE9, вызовы заливки и ребра, bitmap и состояние управляющего потока."""
import collections,json,math,random
from ProbePreviewPolygon import context,ROOT
from PreviewClippedFaceOracle import render,skipped_registers,undrawn_registers,direct_registers,polygon_clipped_registers,clipped_registers
from CheckClipGeometry import classify
from skoolkit.simutils import PC,SP,R,I,IFF,IM,T
from PackedRefreshTrace import PackedRefreshTrace
from CheckPreviewEdgeRaster import PATCHES,MODES
from CheckPreviewClipCaseSemantics import expected as clip_expected


def main():
 m,s,initial=context();cases=0;totals=collections.Counter();profile=(127,95,128,96)
 decisions={(c['first'],c['second']):c for c in json.loads((ROOT/'Tools/Disasm/Reports/PreviewClipDecisionPaths.json').read_text('utf-8'))['cases']}
 m[0x7FFE:0x8000]=[255,63];s.registers[:]=initial;r=s.registers;r[6]=95;r[7]=127;r[4]=r[5]=0;s.run(start=0xE011,stop=0x3FFF)
 buffers=(bytes(6144),bytes([255]*6144),bytes((i*37+11)&255 for i in range(6144)),bytes((85,170))*3072)
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
 opcode_rows=[]
 for region in flow:
  if region['name']=='D3D':
   for row in region['instructions']:
    code=bytes.fromhex(row['hex']);size=2 if code[0] in (0xCB,0xDD,0xED,0xFD) else 1
    opcode_rows.append(dict(address=row['address'],hex=code[:size].hex()))
 trace=PackedRefreshTrace(opcode_rows,0);seeds=set();costs=collections.Counter();observed_sp=set()
 skipped_context_cases=0;skipped_record_counts=set()
 undrawn_context_cases=0;undrawn_reasons=collections.Counter()
 direct_context_cases=0;direct_reasons=collections.Counter()
 polygon_context_cases=0;polygon_context_reasons=collections.Counter()
 clipped_context_cases=0;clipped_context_reasons=collections.Counter()
 unresolved_context_examples=[]
 no_intersection_AF_shadow_cases=0
 def check(records,points,initial_flag,zero_code=None):
  nonlocal cases,skipped_context_cases,undrawn_context_cases,direct_context_cases,polygon_context_cases,clipped_context_cases,no_intersection_AF_shadow_cases
  vertices=bytearray(256);point_map={}
  for i,(row,col) in enumerate(points):
   code=classify((col,row),profile);vertices[5*i:5*i+5]=(col&65535).to_bytes(2,'little')+(row&65535).to_bytes(2,'little')+bytes((0 if i==zero_code else ((~code&15)<<4)|code,));point_map[i*5]=(col,row)
  stream=bytes([v for header,indices in records for v in (header,*[5*i for i in indices])]+[0]);source=buffers[cases%4];wanted=render(source,stream,vertices,point_map,initial_flag,profile,decisions)
  m.recording=False;m[0x4000:0x5800]=source;m[0x6000:0x6000+len(stream)]=stream;m[0xC600:0xC700]=vertices
  m[0xC27B]=initial_flag;m[0xC23B]=0x5A;m[0xC22B]=0xF1;m[0xC24F]=0xA7;m[0xC250]=0x5A;m[0x7FFE:0x8000]=[255,63]
  s.registers[:]=initial;r=s.registers;r[6]=0x60;r[7]=0;r[PC]=0xDBE9;events=[];m.recording=True;m.writes=[]
  seed=cases&255;r[R]=seed;seeds.add(seed)
  skipped=skipped_registers(r,stream,initial_flag)
  undrawn=undrawn_registers(r,stream,vertices,initial_flag)
  # Проверка сохранения и перезаписи регистров при разных входных контекстах, включая настоящие отсекатели.
  for offset in (2,4,8,10,18,20,22):
   value=(cases*(37+2*offset)+0x1357+offset*0x111)&65535
   r[offset],r[offset+1]=value>>8,value&255
  r[0],r[1],r[16],r[17]=(seed*73)&255,seed,(seed*109)&255,seed^0x5A
  r[I],r[IFF],r[IM]=seed^0xA5,seed&1,seed%3
  skipped=skipped_registers(r,stream,initial_flag)
  undrawn=undrawn_registers(r,stream,vertices,initial_flag)
  entry_context=r.copy()
  direct=direct_registers(entry_context,stream,vertices,initial_flag,source)
  polygon_context=polygon_clipped_registers(entry_context,stream,vertices,initial_flag,source,profile,decisions)
  clipped_context=clipped_registers(entry_context,stream,vertices,initial_flag,source,profile,decisions)
  if clipped_context is None and len(unresolved_context_examples)<6:
   unresolved_context_examples.append(dict(records=records,points=points,initial_flag=initial_flag,zero_code=zero_code))
  helper_calls=[];clip_return=None;preserved_clip_AF_shadow=None
  trace.initial_r=seed;trace.m1=trace.steps=0;trace.prefix_counts.clear()
  for _ in range(500000):
   pc=r[PC]
   if pc==clip_return:
    if preserved_clip_AF_shadow is not None:
     assert r[16:18]==preserved_clip_AF_shadow
     no_intersection_AF_shadow_cases+=1
    clip_return=None;preserved_clip_AF_shadow=None
   if pc==0x3FFF:break
   if pc==0xDFA6:helper_calls.append(('orientation',r[6]*256+r[7]))
   elif pc==0xDDFD:helper_calls.append(('codes',r[6]*256+r[7]))
   elif pc==0xD41B:helper_calls.append(('polygon',r[6]*256+r[7]))
   elif pc==0xDE1C:helper_calls.append(('edge',r[6]*256+r[7]))
   elif pc==0xE171:helper_calls.append(('clip_polygon',r[6]*256+r[7]))
   elif pc==0xEAB6:
    helper_calls.append(('clip_line',r[6]*256+r[7]))
    # Проверка AF' через полный диспетчер, если выбранный путь не содержит пересечений.
    def signed_word(address):
     value=m[address]+256*m[address+1]
     return value-65536 if value&32768 else value
    a=(signed_word(0xC22C),signed_word(0xC22E));b=(signed_word(0xC23C),signed_word(0xC23E))
    if m[0xC230]==0xF0:a,b=b,a
    decision=decisions[classify(a,profile),classify(b,profile)]
    _,_,_,path_index=clip_expected(decision,a,b,m[0xC24F],1,profile)
    if not any(action[0]=='intersection' for action in decision['paths'][path_index]['actions']):
     preserved_clip_AF_shadow=r[16:18].copy()
    clip_return=m[r[SP]]+256*m[r[SP]+1]
   if direct is not None:assert pc not in (0xE171,0xEAB6)
   # Поиск фактических входов обоих растровых алгоритмов, их тело исполняется полностью.
   if pc==0xD41B:
    size=m[0xC22B];events.append(('polygon',m[0xC23B],tuple((m[0xC801+i],m[0xC800+i]) for i in range(0,size,2))))
   elif pc==0xDE1C:
    opcode,branch=m[0xC26F:0xC271];mode={0xA1:'and',0xB1:'or',0xA9:'xor'}[opcode]
    assert (branch,m[0xDE34])==((0x30,0xB8) if mode=='and' else (0x38,0xB0))
    events.append(('edge',mode,(m[0xC24C],m[0xC24B]),(m[0xC24E],m[0xC24D])))
    # Проверка изменяемой активной пары по ожидаемому отсечённому ребру, а не по снимку изменённого кода.
    expected_edge=wanted['events'][len(events)-1];assert events[-1]==expected_edge
    first,second=expected_edge[2:]
    if first!=second:
     if second[0]<first[0]:first,second=second,first
     dy=second[0]-first[0];dx=abs(second[1]-first[1]);index=2*int(second[1]>first[1])+int(dy>dx)
     pixel,jump=PATCHES[index];operator,branch,_=MODES[expected_edge[1]]
     trace.instructions[pixel]=bytes((operator,));trace.instructions[jump]=bytes((branch,))
   observed_sp.add(r[SP])
   if undrawn is not None:assert 0x7FF0<=r[SP]<=0x7FFE,('undrawn_stack',pc,r[SP])
   trace.before(m,pc,r[R]);s.run();trace.after(r[R])
  else:raise AssertionError(('instruction_limit',records,points))
  assert clip_return is None and preserved_clip_AF_shadow is None
  assert events==wanted['events'],(records,points,initial_flag,events,wanted['events'])
  trace.finish(r[R]);costs[trace.m1]+=1
  assert r[R]==(seed&128)|((seed+trace.m1)&127)
  assert all(r[index]==entry_context[index] for index in (I,IFF,IM))
  if not records:assert trace.m1==trace.steps==3
  if skipped is not None:
   assert all(r[index]==skipped['registers'][index] for index in range(len(r)) if index!=T)
   assert not m.writes and trace.m1==skipped['M1'] and trace.steps==skipped['commands']
   skipped_context_cases+=1;skipped_record_counts.add(skipped['records'])
  if undrawn is not None:
   assert all(r[index]==undrawn['registers'][index] for index in range(len(r)) if index not in (T,R)),(records,points,undrawn)
   assert helper_calls==undrawn['calls'] and not events and bytes(m[0x4000:0x5800])==source
   assert m[0xC27B]==undrawn['face_flag']
   assert all(address==0xC27B or 0x7FF0<=address<0x7FFE for address,_ in m.writes)
   undrawn_context_cases+=1;undrawn_reasons.update(undrawn['reasons'])
  if direct is not None:
   assert all(r[index]==direct['registers'][index] for index in range(len(r)) if index not in (T,R)),(records,points,direct,[(i,r[i],direct['registers'][i]) for i in range(len(r)) if i not in (T,R) and r[i]!=direct['registers'][i]])
   assert helper_calls==direct['calls'] and bytes(m[0x4000:0x5800])==direct['bitmap']
   assert m[0xC27B]==direct['face_flag']
   direct_context_cases+=1;direct_reasons.update(direct['reasons'])
  if polygon_context is not None:
   assert all(r[index]==polygon_context['registers'][index] for index in range(len(r)) if index not in (T,R)),(records,points,polygon_context)
   assert helper_calls==polygon_context['calls'] and bytes(m[0x4000:0x5800])==polygon_context['bitmap']
   assert m[0xC27B]==polygon_context['face_flag']
   polygon_context_cases+=1;polygon_context_reasons.update(polygon_context['reasons'])
  if clipped_context is not None:
   assert all(r[index]==clipped_context['registers'][index] for index in range(len(r)) if index not in (T,R)),(records,points,[(i,r[i],clipped_context['registers'][i]) for i in range(len(r)) if i not in (T,R) and r[i]!=clipped_context['registers'][i]])
   assert helper_calls==clipped_context['calls'] and bytes(m[0x4000:0x5800])==clipped_context['bitmap']
   assert m[0xC27B]==clipped_context['face_flag']
   clipped_context_cases+=1;clipped_context_reasons.update(clipped_context['reasons'])
  assert bytes(m[0x4000:0x5800])==wanted['bitmap'],(records,points,initial_flag)
  assert (r[0],r[1],r[6]*256+r[7],r[SP])==(0,0x54,0x6000+wanted['position'],0x8000)
  assert (m[0xC27B],m[0xC23B],m[0xC22B],m[0xC24F],m[0xC250])==(wanted['face_flag'],wanted['fill_mode'],wanted['contour_size'],wanted['seen'],wanted['block'])
  # Проверка десяти физических байтов разнесённого состояния последнего сегмента, включая его коды сторон.
  if wanted['line_state']:
   first,second,c0,c1=wanted['line_state'];words=tuple(int.from_bytes(bytes(m[a:a+2]),'little') for a in (0xC25B,0xC25D,0xC25F,0xC26B))
   assert words==tuple(v&65535 for v in (*first,*second)) and (m[0xC26D],m[0xC26E])==(c0,c1)
  assert bytes(m[0xC600:0xC700])==vertices and bytes(m[0x6000:0x6000+len(stream)])==stream
  totals.update(e[0] for e in events);totals['clipped_polygons']+=wanted['clipped_polygons'];totals['clipped_segments']+=wanted['clipped_segments'];cases+=1
 # Проверка пустого потока без изменения состояний отсекателей и рисователей.
 check([],[(0,0),(0,0),(0,0)],0)
 # Проверка каждого начального признака в пустом потоке и всех допустимых подавленных записей.
 for flag in range(1,256):check([],[(0,0),(0,0),(0,0)],flag)
 for count in range(2,16):
  points=[(20+i,30+i) for i in range(count)]
  for operator in range(4):
   for flag in range(1,256):check([(0xC0+operator*16+count,list(range(count)))],points,flag)
 # Проверка последовательного изменения HL и BC несколькими подавленными записями.
 for length in range(2,9):
  records=[(0xC0+((i&3)<<4)+2+(i%14),list(range(2+(i%14)))) for i in range(length)]
  check(records,[(20+i,30+i) for i in range(15)],length)
 # Проверка прямых полилиний четырёх направлений и обеих ветвей условного разрешения.
 for count in range(2,16):
  for steep in (False,True):
   for right in (False,True):
    points=[(20+(2 if steep else 1)*i,30+(1 if steep else 2)*(i if right else count-1-i)) for i in range(count)]
    for operator in range(4):
     for gated,flag in ((False,1),(True,0),(True,1)):
      check([(0x80+operator*16+64*gated+count,list(range(count)))],points,flag)
 # Проверка горизонтальных контуров, ранняя заливка сохраняет часть контекста вызывающего.
 for count in range(3,16):
  points=[(32,20+3*i) for i in range(count)]
  for mode in range(5):
   for reverse in (False,True):check([(mode*16+count,list(reversed(range(count))) if reverse else list(range(count)))],points,0)
 # Проверка всех счётчиков граней, режимов 0..4, обеих ориентаций и пяти положений относительно окна.
 for count in range(3,16):
  for center_col,center_row in ((64,48),(0,0),(127,95),(-80,48),(207,48)):
   points=[(center_row+round(38*math.sin(-math.pi/2+2*math.pi*i/count)),center_col+round(52*math.cos(-math.pi/2+2*math.pi*i/count))) for i in range(count)]
   for mode in range(5):
    for reverse in (False,True):check([(mode*16+count,list(reversed(range(count))) if reverse else list(range(count)))],points,0)
 # Проверка полилиний во всех режимах, три положения и обе ветви предшествующей ориентации.
 rng=random.Random(0xDBE9)
 for count in range(2,16):
  points=[(rng.randrange(-64,160),rng.randrange(-80,208)) for _ in range(count)]
  for operator in range(4):
   for gated in (False,True):
    for flag in (0,1):check([(0x80+operator*16+64*gated+count,list(range(count)))],points,flag)
 for flag in range(256):check([(0xC2,[0,1])],[(32,-1),(64,128)],flag)
 # Проверка раннего нулевого кода и смешанных потоков без подмены промежуточных обработчиков.
 square=[(16,-10),(16,90),(75,90),(75,-10)]
 # Проверка раннего нуля отдельной гранью без последующей исполняемой полилинии.
 for zero in range(4):
  for reverse in (False,True):check([(4,list(reversed(range(4))) if reverse else list(range(4)))],square,0,zero)
 # Последовательные отказы сохраняют произведения последней ориентации и новое состояние RejectCode.
 outside=[(20,-100),(20,-50),(75,-50),(75,-100)]
 for length in range(2,9):
  records=[((i%5)*16+4,list(range(4)) if i&1 else list(reversed(range(4)))) for i in range(length)]
  check(records,outside,length)
 for zero in range(4):
  for reverse in (False,True):check([(4,list(reversed(range(4))) if reverse else list(range(4))),(0x94,[0,1,2,3])],square,0,zero)
 for _ in range(32):
  points=[(20,20),(20,90),(75,90),(75,20)];records=[]
  for _ in range(8):
   records.append((rng.randrange(5)*16+4,list(rng.choice(((0,1,2,3),(3,2,1,0)))))) if rng.randrange(2) else records.append((0x84+rng.randrange(4)*16+64*rng.randrange(2),[0,1,2,3]))
  check(records,points,rng.randrange(256))
 assert len(seeds)==256
 assert all(0x7F00<=value<=0x7FFE or 0xFF00<=value<=0xFFE0 for value in observed_sp),sorted(observed_sp)
 cpu_min=min(value for value in observed_sp if value<0x8000);row_min=min(value for value in observed_sp if value>=0xFF00)
 report=dict(passed=True,cases=cases,events=dict(totals),full_original_dbe9_executed=True,real_orientation_clippers_fill_and_edge=True,independent_bitmap_composition=True,
  clipping_decisions_derived_from_original_graph=True,all_positive_counts_3_through_15=True,all_line_counts_2_through_15=True,fill_modes=[0,1,2,3,4],all_four_line_operators=True,
  all_256_initial_face_gate_values=True,zero_vertex_code_early_rejection_checked=True,exact_call_order_and_parameters=True,final_hl_af_sp_and_control_bytes_checked=True,
  exact_split_line_workspace_words_and_codes=True,all_final_registers_proved=False,profile=list(profile),nonzero_minima_checked=False,irq_executed=False,native_execution=False,assembly_executed=False)
 report.update(all_initial_R_values_across_fixtures=True,every_instruction_R_step_checked=True,
  immutable_opcode_and_prefix_bytes_checked=True,mutable_edge_opcode_pairs_checked_from_expected_events=True,
  final_control_bytes_line_workspace_and_bitmap_checked_by_existing_oracle=True,empty_stream_M1=3,
  full_M1=dict(min=min(costs),max=max(costs),distinct=len(costs)),
  observed_CPU_stack_range=[cpu_min,0x7FFE],observed_FFE0_stack_range=[row_min,0xFFE0],
  maximum_observed_CPU_stack_bytes=0x7FFE-cpu_min,maximum_observed_FFE0_stack_bytes=0xFFE0-row_min)
 report.update(empty_or_gated_only_all_registers_cases=skipped_context_cases,
  empty_or_gated_only_no_RAM_writes_proved=True,all_nonzero_gate_flags_counts_and_modes=True,
  skipped_record_counts_checked=sorted(skipped_record_counts),skipped_only_M1_formula='3 + 17 * records',
  general_mixed_stream_all_registers_proved=False)
 report.update(undrawn_stream_all_registers_except_R_checked_cases=undrawn_context_cases,
  undrawn_stream_R_separately_proved_by_instruction_trace=True,
  undrawn_stream_rejection_records=dict(undrawn_reasons),
  undrawn_helper_call_order_and_parameters_checked=True,
  undrawn_writes_limited_to_gate_and_14_CPU_stack_bytes=True)
 report.update(no_clipper_stream_all_registers_except_R_checked_cases=direct_context_cases,
  no_clipper_stream_R_separately_proved_by_instruction_trace=True,
  no_clipper_stream_records=dict(direct_reasons),
  no_clipper_helper_call_order_parameters_and_bitmap_checked=True)
 report.update(accepted_polygon_clipper_stream_register_context_cases=polygon_context_cases,
  accepted_polygon_clipper_stream_R_separately_proved_by_instruction_trace=True,
  accepted_polygon_clipper_stream_records=dict(polygon_context_reasons),
  intermediate_clipper_registers_not_claimed=True)
 report.update(clipped_line_composition_register_context_cases=clipped_context_cases,
  clipped_line_composition_R_separately_proved_by_instruction_trace=True,
  clipped_line_composition_records=dict(clipped_context_reasons),
  unresolved_clipper_AF_shadow_requires_proved_overwrite=True,
  no_intersection_AF_shadow_preservation_cases=no_intersection_AF_shadow_cases,
  varied_entry_registers_including_real_clippers=True,
  all_fixture_register_contexts_proved=clipped_context_cases==cases,
  arbitrary_case_paths_full_register_contract_not_claimed=True,
  unresolved_register_context_cases=cases-clipped_context_cases,
  unresolved_register_context_examples=unresolved_context_examples)
 (ROOT/'Tools/Disasm/Reports/PreviewClippedFaceStreamVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
