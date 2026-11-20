"""EEF1 как обход неизменяемых узлов, реальные матрицы, проекция, классификация и рисование."""
import collections,json,random,struct
from ProbePreviewPolygon import context,ROOT
from skoolkit.simutils import PC
from CheckGlyphRenderer import compare_flags
from CheckPreviewFrame import FrameRefreshTrace
from CheckPreviewEdgeRaster import PATCHES,MODES


def main():
 m,s,initial=context();rng=random.Random(0xEEF1);counts=collections.Counter();cases=nodes=0
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes());opcode_rows=[]
 for region in flow:
  if region['name']!='D3D':continue
  for row in region['instructions']:
   code=bytes.fromhex(row['hex']);size=4 if code[:2] in (b'\xdd\xcb',b'\xfd\xcb') else 2 if code[0] in (0xCB,0xDD,0xED,0xFD) else 1
   opcode_rows.append(dict(address=row['address'],hex=code[:size].hex()))
 trace=FrameRefreshTrace(opcode_rows,0);costs=[];own_costs=[];empty_context_cases=0;seed_values=set()
 # Настройка настоящих пределов, станционная таблица строк подготовлена context.
 m.recording=False;m[0x7FFE:0x8000]=[255,63];s.registers[:]=initial;r=s.registers;r[6]=95;r[7]=127;r[4]=r[5]=0;s.run(start=0xE011,stop=0x3FFF)
 for length in (0,1,2,4,9,18):
  for variant in range(24):
   indices=list(range(18));rng.shuffle(indices);offsets=[i*14 for i in indices[:length]];pool=bytearray((i*37+variant)&255 for i in range(256));items={}
   for number,offset in enumerate(offsets):
    values=(offsets[number+1] if number+1<length else 1,(0,1,128,129)[variant%4],4*((variant+number)%11),0 if variant&1 else number*13&255,variant*7&255,0 if variant&1 else number*29&255,
     ((5000 if 6<=variant<12 else -5000 if 12<=variant<18 else -200+variant*17)&65535),(-120+number*19)&65535,0 if variant>=20 else 800+number*43,(-70+variant*11)&65535)
    encoded=struct.pack('<6B4H',*values);pool[offset:offset+14]=encoded;items[0xC700+offset]=values
   m.recording=False;m[0xC700:0xC800]=pool;m[0xCF02]=offsets[0] if offsets else 1;m[0x4000:0x5800]=[0]*6144;m[0x7FFE:0x8000]=[255,63]
   s.registers[:]=initial;r=s.registers;r[PC]=0xEEF1;m.recording=True;m.writes=[];order=[];calls=[];current=None;renderer=None;seen_renderer=False
   seed=(cases*73+19)&255;r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3
   if not length:
    for offset in (2,4,6,8,10,16,18,20,22):
     value=(variant*(37+offset)+0x1357+offset*0x111)&65535;r[offset:offset+2]=[value>>8,value&255]
   before=r.copy();seed_values.add(seed);local_reasons=collections.Counter();own=0
   trace.initial_r=seed;trace.m1=trace.steps=0;trace.prefix_counts.clear()
   for _ in range(2000000):
    pc=r[PC]
    if pc==0x3FFF:break
    if 0xEEF1<=pc<0xEF5E:own+=2 if trace.instructions[pc][0] in (0xCB,0xDD,0xED,0xFD) else 1
    # Проверка чтения каждого следующего узла именно по его Next, без замены узла линейным номером.
    if pc==0xEEF9:
     current=r[6]*256+r[7];assert current==0xC700+offsets[len(order)];order.append(current);calls=[];renderer=None;seen_renderer=False
    elif pc==0xEF5E:
     value=items[current];calls.append('model');assert r[6]*256+r[7]==0xCEFA
     assert tuple(m[0xCEFA:0xCEFC])==value[1:3] and tuple(m[0xC21E:0xC221])==value[3:6]
     actual=tuple(int.from_bytes(bytes(m[a:a+2]),'little') for a in (0xDAF6,0xDA38,0xDA16,0xEB8D));assert actual==value[6:10]
    elif pc in (0xD54C,0xD896,0xDF46):calls.append({0xD54C:'compose',0xD896:'project',0xDF46:'classify'}[pc])
    elif pc==0xEF3F:
     # Расчёт выбора рисователя из фактического результата отдельно проверенного классификатора.
     mask=r[0];renderer=None if r[1]&64 or (mask^255)&0xF0 else (0xDBE9 if mask&15 else 0xDD4F)
     counts['zero_classifier_result']+=bool(r[1]&64);counts['common_outside_classifier_result']+=not bool(r[1]&64) and bool((mask^255)&0xF0)
     local_reasons['zero' if r[1]&64 else 'common' if (mask^255)&0xF0 else 'clipped' if mask&15 else 'inside']+=1
    elif pc in (0xEF4C,0xEF52):
     assert not seen_renderer and renderer==({0xEF4C:0xDD4F,0xEF52:0xDBE9}[pc]);seen_renderer=True;counts['inside_renderer' if pc==0xEF4C else 'clipped_renderer']+=1
    elif pc==0xEF55:
     assert calls==['model','compose','project','classify'] and seen_renderer==(renderer is not None),(variant,length,calls,renderer,seen_renderer)
     assert r[12]==0x7FFC;counts['rejected_without_renderer']+=renderer is None
    if pc==0xDE1C:
     # Ожидаемые изменяемые opcode задаются координатами и режимом на входе настоящего рисователя.
     first=(m[0xC24C],m[0xC24B]);second=(m[0xC24E],m[0xC24D])
     if first!=second:
      if second[0]<first[0]:first,second=second,first
      index=2*int(second[1]>first[1])+int(second[0]-first[0]>abs(second[1]-first[1]))
      mode={0xA1:'and',0xB1:'or',0xA9:'xor'}[m[0xC26F]];operator,branch,_=MODES[mode];pixel,jump=PATCHES[index]
      trace.instructions[pixel]=bytes((operator,));trace.instructions[jump]=bytes((branch,))
    trace.before(m,pc,r[15]);s.run();trace.after(r[15])
   else:raise AssertionError(('instruction_limit',length,variant,r[PC]))
   assert order==[0xC700+o for o in offsets] and bytes(m[0xC700:0xC800])==pool and m[0xCF02]==(offsets[0] if offsets else 1)
   trace.finish(r[15]);expected_own=5+53*local_reasons['zero']+57*local_reasons['common']+62*local_reasons['inside']+61*local_reasons['clipped']
   assert sum(local_reasons.values())==length and own==expected_own
   assert (r[14],r[26],r[27])==(before[14],before[26],before[27]);costs.append(trace.m1);own_costs.append(own)
   expected_hl=0xC700+offsets[-1] if offsets else 0xC700+before[7]
   assert (r[0],r[1],r[6]*256+r[7],r[12])==(1,compare_flags(1,1),expected_hl,0x8000)
   assert m[0x7FFE:0x8000]==[255,63];cases+=1;nodes+=length
   if not length:
    wanted=before.copy();wanted[:2]=[1,compare_flags(1,1)];wanted[6]=0xC7;wanted[12]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(seed&128)|((seed+5)&127)
    assert trace.m1==5 and not m.writes and all(r[index]==wanted[index] for index in range(len(r)) if index!=25)
    empty_context_cases+=1
 report=dict(passed=True,cases=cases,nodes_checked=nodes,cases_by_renderer=dict(counts),queue_lengths=[0,1,2,4,9,18],all_11_model_offsets=True,
  noncontiguous_shuffled_queue_order=True,exact_all_ten_loaded_fields=True,real_matrix_projection_classifier_and_renderers=True,
  synthetic_queue_fields_for_rejection_paths=True,classifier_result_used_as_composition_boundary=True,independent_full_frame_bitmap_oracle=False,queue_and_head_preserved=True,
  final_hl_af_sp_and_cpu_return_checked=True,all_final_registers_proved=False,irq_executed=False,native_execution=False,assembly_executed=False)
 report.update(every_instruction_R_checked=True,immutable_opcodes_and_prefixes_checked=True,indexed_CB_four_bytes_checked=True,
  mutable_raster_pairs_checked_from_captured_inputs=True,other_mutable_immediates_not_checked_each_step=True,
  empty_queue_M1=5,empty_queue_all_registers_except_T_and_no_writes_cases=empty_context_cases,
  initial_R_values_tested=len(seed_values),own_M1_formula='5+53*zero+57*common+62*inside+61*clipped',
  own_M1_observed=dict(min=min(own_costs),max=max(own_costs)),full_M1_observed=dict(min=min(costs),max=max(costs)),
  I_IM_IFF_preserved_in_all_cases=True,independent_full_queue_M1_oracle=False)
 (ROOT/'Tools/Disasm/Reports/PreviewQueueRenderVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


def check_composed_bitmap():
 """Независимый bitmap от узлов, ../../../Docs/PreviewQueueRender.md#числовое-изображение-от-входных-узлов."""
 from hashlib import sha256
 from PreviewQueueBitmapOracle import render
 reports=ROOT/'Tools/Disasm/Reports'
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert sha256(disk).hexdigest()==manifest['sha256']
 entry=next(row for row in manifest['entries'] if row['slot']==6)
 raw=disk[entry['offset']:entry['offset']+entry['length']]
 decisions={(row['first'],row['second']):row for row in json.loads((reports/'PreviewClipDecisionPaths.json').read_bytes())['cases']}
 profile=(127,95,128,96)
 m,s,initial=context()
 # Проверка исходного банка вне трёх страниц, уже записанных реальным BuildSpriteLineTable.
 assert bytes(m[0xC000:0xC900])==raw[:0x900]
 assert bytes(m[0xCC00:0xC000+len(raw)])==raw[0xC00:]
 # Настройка исходных пределов, таблицы экранного начала (0,0) уже подготовлены context.
 m.recording=False;m[0x7FFE:0x8000]=[255,63]
 s.registers[:]=initial;r=s.registers;r[6]=95;r[7]=127;r[4]=r[5]=0
 s.run(start=0xE011,stop=0x3FFF)
 rng=random.Random(0xEEF1);counts=collections.Counter();cases=[];nodes=events=0
 sources=(bytes(6144),bytes([255]*6144),bytes((i*37+11)&255 for i in range(6144)),bytes((85,170))*3072)
 for length in (0,1,2,4,9,18):
  for variant in range(24):
   indices=list(range(18));rng.shuffle(indices);offsets=[index*14 for index in indices[:length]]
   pool=bytearray((i*37+variant)&255 for i in range(256))
   for number,offset in enumerate(offsets):
    values=(offsets[number+1] if number+1<length else 1,(0,1,128,129)[variant%4],4*((variant+number)%11),
     0 if variant&1 else number*13&255,variant*7&255,0 if variant&1 else number*29&255,
     ((5000 if 6<=variant<12 else -5000 if 12<=variant<18 else -200+variant*17)&65535),
     (-120+number*19)&65535,0 if variant>=20 else 800+number*43,(-70+variant*11)&65535)
    pool[offset:offset+14]=struct.pack('<6B4H',*values)
   m.recording=False;m[0xC700:0xC800]=pool;m[0xCF02]=offsets[0] if offsets else 1
   m[0x4000:0x5800]=sources[variant%len(sources)];m[0x7FFE:0x8000]=[255,63]
   # Расчёт полного изображения завершается до первой инструкции проверяемого обхода.
   wanted=render(bytes(m),profile,decisions)
   assert [row['offset'] for row in wanted['nodes']]==offsets
   s.registers[:]=initial;r=s.registers;r[PC]=0xEEF1
   m.recording=True;m.writes=[]
   for steps in range(2000000):
    if r[PC]==0x3FFF:break
    s.run()
   else:raise AssertionError(('instruction_limit',length,variant,hex(r[PC])))
   actual=bytes(m[0x4000:0x5800])
   assert actual==wanted['bitmap'],('bitmap',length,variant,
    [(i,a,b) for i,(a,b) in enumerate(zip(actual,wanted['bitmap'])) if a!=b][:12])
   assert bytes(m[0xC5F0:0xC700])==wanted['projected'],('projected',length,variant)
   assert m[0xC27B]==wanted['face_flag']
   assert bytes(m[0xC700:0xC800])==pool and r[12]==0x8000
   counts.update(row['renderer'] for row in wanted['nodes'])
   nodes+=length;events+=len(wanted['events'])
   cases.append(dict(length=length,variant=variant,steps=steps,
    expected_bitmap_sha256=sha256(wanted['bitmap']).hexdigest(),
    numeric_renderers=[row['renderer'] for row in wanted['nodes']],events=len(wanted['events'])))
 assert len(cases)==144 and nodes==816
 report=dict(passed=True,original_disk_sha256=manifest['sha256'],cases=cases,total_cases=len(cases),nodes=nodes,
  pixel_events=events,renderer_counts=dict(counts),all_11_model_offsets=True,
  queue_lengths=[0,1,2,4,9,18],four_initial_bitmaps=True,noncontiguous_queue_links=True,
  entire_6144_byte_bitmap_compared=True,projected_page_and_previous_sixteen_bytes_compared=True,
  expectation_computed_before_CPU_execution=True,no_observed_classifier_or_helper_outputs_used=True,
  numeric_model_matrix_composition_projection_classification_and_face_rendering=True,
  initial_queue_and_setup_are_fixtures=True,full_RenderPreviewFrame_or_station_composition_proved=False,
  onscreen_origin=[0,0],clip_profile=list(profile),IRQ_executed=False,assembly_executed=False,native_execution=False)
 (reports/'PreviewQueueComposedBitmapVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(dict(passed=True,cases=len(cases),nodes=nodes,pixel_events=events,renderers=dict(counts))))
 return report


if __name__=='__main__':main()
