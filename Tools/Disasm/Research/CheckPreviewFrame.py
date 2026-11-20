"""E07F, точный префикс трёх параметров, EI и реальный завершающий помощник станции."""
import json
from ProbePreviewPolygon import context,ROOT
from skoolkit.simutils import PC,IFF
from PreviewEdgeRasterOracle import arithmetic
from CheckPreviewFaceFill import QUADS,TRIANGLES
from CheckWorldSignature import logical_flags
from PackedRefreshTrace import PackedRefreshTrace
from CheckPreviewEdgeRaster import PATCHES,MODES


class FrameRefreshTrace(PackedRefreshTrace):
 def before(self,memory,pc,r):
  raw=self.instructions[pc]
  if raw[:2] in (b'\xdd\xcb',b'\xfd\xcb'):
   # Индексная CB-команда содержит четыре байта, смещение и завершающий opcode не добавляют M1.
   assert len(raw)==4 and bytes(memory[pc:pc+4])==raw
   self.increment=2;self.previous_r=r;self.prefix_counts[raw.hex()]+=1
  else:super().before(memory,pc,r)


def main():
 m,s,initial=context();prefix_cases=0
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 rows=[]
 for region in flow:
  if region['name'] not in ('D3D','Station'):continue
  for row in region['instructions']:
   if region['name']=='Station' and not 0x6364<=row['address']<0x6396:continue
   code=bytes.fromhex(row['hex']);size=4 if code[:2] in (b'\xdd\xcb',b'\xfd\xcb') else 2 if code[0] in (0xCB,0xDD,0xED,0xFD) else 1
   rows.append(dict(address=row['address'],hex=code[:size].hex()))
 trace=FrameRefreshTrace(rows,0);prefix_seeds=set();frame_costs=[];queue_costs=[];indexed_CB_steps=0
 for accumulator in range(256):
  for phase in range(256):
   old=(phase,phase*37&255,phase*53&255)
   expected=(8,(old[1]+2)&255,0) if accumulator==1 else tuple((v+d)&255 for v,d in zip(old,(1,2,3)))
   m.recording=False;m[0xCDC7:0xCDCA]=old;s.registers[:]=initial;r=s.registers;r[0]=accumulator;m.recording=True;m.writes=[]
   # Проверка всех A и всех значений каждой байтовой компоненты до вызова настоящего EC28.
   seed=phase;r[15]=seed;r[14]=seed^0xA5;r[27]=seed%3;r[IFF]=seed&1;prefix_before=r.copy();prefix_seeds.add(seed);trace.initial_r=seed;trace.m1=trace.steps=0;trace.prefix_counts.clear();r[PC]=0xE07F
   # Проверка полного R префикса до CALL очереди, по одному M1 на каждую исходную команду.
   while r[PC]!=0xE0AD:
    trace.before(m,r[PC],r[15]);s.run();trace.after(r[15])
   trace.finish(r[15]);assert trace.m1==trace.steps==(10 if accumulator==1 else 11)
   value,flags=arithmetic(old[1],2) if accumulator==1 else arithmetic(old[2],3)
   assert tuple(m[0xCDC7:0xCDCA])==expected and (r[0],r[1])==(value,flags)
   assert r[2:12]==initial[2:12] and r[16:24]==initial[16:24] and r[12]==initial[12]
   assert {p for p,v in m.writes}==set(range(0xCDC7,0xCDCA)) and len(m.writes)==3;prefix_cases+=1
   prefix_wanted=prefix_before.copy();prefix_wanted[:2]=[value,flags];prefix_wanted[PC]=0xE0AD;prefix_wanted[15]=(seed&128)|((seed+trace.m1)&127)
   assert all(r[index]==prefix_wanted[index] for index in range(len(r)) if index!=25)
 frame_cases=0
 for selector,count in ((0,7),(1,4)):
  for model in range(count):
   m,s,initial=context();m.recording=False;m[0xE146]=model;m[0x7FFE:0x8000]=[255,63];s.registers[:]=initial;r=s.registers;r[0]=selector;r[6]=0x8C;r[7]=0x50;r[4]=r[5]=0
   # Подготовка настоящим внешним E13C, банк и станционная таблица берутся из исходных файлов.
   s.run(start=0xE13C,stop=0x3FFF)
   trace=FrameRefreshTrace(rows,0)
   for accumulator in (0,1,2,255):
    m.recording=False;m[0x7FFE:0x8000]=[255,63];s.registers[12]=0x7FFE;s.registers[0]=accumulator;s.registers[IFF]=0
    old=tuple(m[0xCDC7:0xCDCA]);wanted=(8,(old[1]+2)&255,0) if accumulator==1 else tuple((v+d)&255 for v,d in zip(old,(1,2,3)))
    # Проверка полного графического прохода до завершающего CALL, IRQ симулятор не подаёт.
    r=s.registers;seed=(frame_cases*73+19)&255;r[15]=seed;r[14]=seed^0xA5;r[27]=seed%3;system=(r[14],r[27]);r[PC]=0xE07F;trace.initial_r=seed;trace.m1=trace.steps=0;trace.prefix_counts.clear()
    own=0;queue_start=None;queue_m1=None;before=None
    # Проверка каждой команды полного кадра, включая настоящий обход очереди и EI, без аппаратной доставки IRQ.
    for _ in range(500000):
     pc=r[PC]
     if pc==0x3FFF:break
     if 0xE07F<=pc<0xE0B5:own+=1
     if pc==0xEC28:queue_start=trace.m1
     if pc==0xE0B0:
      assert queue_start is not None;queue_m1=trace.m1-queue_start
     if pc==0xE0B1:
      before=tuple(r[:28]);quad=m[0xF0F0]^0x60;triangle=m[0xF2B7]^0x60
      assert r[IFF]==1 and tuple(m[0xCDC7:0xCDCA])==wanted and r[12]==0x7FFE
     if pc==0xDE1C:
      # Проверка активной изменяемой пары по входным концам и режиму рисователя, не по изменённым opcode.
      first=(m[0xC24C],m[0xC24B]);second=(m[0xC24E],m[0xC24D])
      if first!=second:
       if second[0]<first[0]:first,second=second,first
       index=2*int(second[1]>first[1])+int(second[0]-first[0]>abs(second[1]-first[1]))
       mode={0xA1:'and',0xB1:'or',0xA9:'xor'}[m[0xC26F]];operator,branch,_=MODES[mode];pixel,jump=PATCHES[index]
       trace.instructions[pixel]=bytes((operator,));trace.instructions[jump]=bytes((branch,))
     trace.before(m,pc,r[15]);s.run();trace.after(r[15])
    else:raise AssertionError(('frame_instruction_limit',selector,model,accumulator))
    trace.finish(r[15]);assert before is not None and queue_m1 is not None
    indexed_CB_steps+=sum(count for code,count in trace.prefix_counts.items() if code.startswith(('ddcb','fdcb')))
    assert own==14+int(accumulator!=1) and trace.m1==queue_m1+own+18
    assert (r[14],r[27])==system
    frame_costs.append(trace.m1);queue_costs.append(queue_m1)
    assert all(m[p]==quad for p in QUADS) and all(m[p]==triangle for p in TRIANGLES)
    assert (r[0],r[1],r[12],r[IFF])==(triangle,logical_flags(triangle),0x8000,1)
    assert tuple(r[2:12])==before[2:12] and tuple(r[16:24])==before[16:24];frame_cases+=1
 report=dict(passed=True,prefix_cases=prefix_cases,full_frame_cases=frame_cases,all_256_input_a=True,all_byte_values_of_each_orientation_parameter=True,
  prefix_all_other_registers_and_exact_three_write_set=True,real_e13c_ec28_queue_render_and_6364=True,ei_changes_iff_zero_to_one=True,
  exact_final_broadcast_headers_and_af=True,real_cpu_sp_restored=True,independent_whole_frame_bitmap_oracle=False,
  irq_delivered=False,native_execution=False,assembly_executed=False)
 assert prefix_seeds==set(range(256))
 report.update(all_initial_R_values_in_prefix=True,prefix_M1_special=10,prefix_M1_general=11,
  own_frame_M1_special=14,own_frame_M1_general=15,final_toggle_M1=18,
  prefix_full_register_context_except_T_checked=True,full_frame_varied_I_IM_preserved=True,
  full_frame_each_instruction_R_checked=True,immutable_opcode_and_prefix_bytes_checked=True,
  mutable_raster_pairs_checked_from_captured_helper_inputs=True,mutable_immediate_operands_not_checked_each_step=True,
  indexed_CB_exact_four_original_bytes_and_two_M1_checked_steps=indexed_CB_steps,
  full_frame_M1=dict(min=min(frame_costs),max=max(frame_costs)),queue_M1=dict(min=min(queue_costs),max=max(queue_costs)),
  independent_whole_frame_M1_oracle=False)
 (ROOT/'Tools/Disasm/Reports/PreviewFrameVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


def check_composed_bitmap(*, screen_origin=(0,0)):
 """Числовой E07F от исходных объектов, ../../../Docs/PreviewFrame.md#независимое-изображение-кадра."""
 from hashlib import sha256
 from collections import Counter
 from PreviewQueueBitmapOracle import frame
 assert 0<=screen_origin[0]<=96 and 0<=screen_origin[1]//8<=16
 reports=ROOT/'Tools/Disasm/Reports'
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert sha256(disk).hexdigest()==manifest['sha256']
 # Проверка исходного фрагмента StartStation, инициализирующего нулевые дисковые слова матрицы.
 flow=json.loads((reports/'ControlFlow.json').read_bytes())
 boot=next(region['instructions'] for region in flow if region['name']=='StationBoot')
 initialization=[row for row in boot if 0x40E0<=row['address']<0x4107]
 assert initialization and initialization[0]['address']==0x40E0
 entries={row['slot']:row for row in manifest['entries']}
 initialization_bytes=bytearray()
 for row in initialization:
  raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
  assert disk[offset:offset+len(raw)]==raw
  assert row['address']==0x40E0+len(initialization_bytes)
  initialization_bytes+=raw
 assert len(initialization_bytes)==0x27
 decisions={(row['first'],row['second']):row for row in json.loads((reports/'PreviewClipDecisionPaths.json').read_bytes())['cases']}
 profile=(127,95,128,96);cases=[];renderers=Counter();total_nodes=events=0
 sources=(bytes(6144),bytes([255]*6144),bytes((i*37+11)&255 for i in range(6144)),bytes((85,170))*3072)
 for selector,count in ((0,7),(1,4)):
  for model in range(count):
   m,s,initial=context();m.recording=False
   m[0x40E0:0x4107]=initialization_bytes
   s.run(start=0x40E0,stop=0x4107)
   assert [m[0xC20D+2*index] for index in range(9)]==[127,0,0,0,127,0,0,0,127]
   m[0xE146]=model;m[0x7FFE:0x8000]=[255,63]
   s.registers[:]=initial;r=s.registers;r[0]=selector;r[6]=95;r[7]=127;r[4]=r[5]=0
   # Подготовка настоящим SetupPreviewModel, альтернативный DE задаёт выбранное экранное начало.
   r[20],r[21]=(screen_origin[0]-16)&255,(screen_origin[1]-8)&255
   s.run(start=0xE13C,stop=0x3FFF)
   from PreviewEdgeRasterOracle import address
   first_row=address(screen_origin[0],0)
   assert m[0xC900]==first_row>>8 and m[0xCA00]==first_row&255 and m[0xCB00]==screen_origin[1]//8
   for ordinal,accumulator in enumerate((0,1,2,255),1):
    m.recording=False;m[0x4000:0x5800]=sources[ordinal-1];m[0x7FFE:0x8000]=[255,63]
    r=s.registers;r[12]=0x7FFE;r[0]=accumulator;r[IFF]=0
    # Расчёт ожидаемой очереди, проекций и всего bitmap до первой инструкции E07F.
    wanted=frame(bytes(m),accumulator,profile,decisions,origin=screen_origin)
    r[PC]=0xE07F;m.recording=True;m.writes=[];rom_attempts=[]
    for steps in range(500000):
     if r[PC]==0x3FFF:break
     # Наблюдение подавленных LD (BC),A нужно только отчёту, ожидаемое изображение уже рассчитано.
     if m[r[PC]]==0x02 and r[2]*256+r[3]<0x4000:
      rom_attempts.append((r[PC],r[2]*256+r[3]))
     s.run()
    else:raise AssertionError(('instruction_limit',selector,model,ordinal,hex(r[PC])))
    actual=bytes(m[0x4000:0x5800])
    assert actual==wanted['bitmap'],('bitmap',selector,model,ordinal,
     [(i,a,b) for i,(a,b) in enumerate(zip(actual,wanted['bitmap'])) if a!=b][:12])
    assert bytes(m[0x4000:0x6000])==wanted['graphics_memory'],('graphics_memory',selector,model,ordinal)
    assert bytes(m[0xC700:0xC800])==wanted['queue']['pool']
    assert (m[0xCF02],m[0xCF03])==(wanted['queue']['head'],wanted['queue']['free'])
    assert tuple(m[0xCDC7:0xCDCA])==wanted['angles']
    assert bytes(m[0xC5F0:0xC700])==wanted['projected']
    assert m[0xC27B]==wanted['face_flag']
    assert all(m[address]==value for address,value in wanted['final_headers'].items())
    assert r[12]==0x8000 and r[IFF]==1
    renderers.update(row['renderer'] for row in wanted['nodes'])
    total_nodes+=len(wanted['nodes']);events+=len(wanted['events'])
    cases.append(dict(selector=selector,model=model,frame=ordinal,accumulator=accumulator,steps=steps,
     original_object_records=wanted['object_records'],accepted_objects=len(wanted['nodes']),
     queue_reasons=wanted['queue']['reasons'],numeric_renderers=[row['renderer'] for row in wanted['nodes']],
     pixel_events=len(wanted['events']),bitmap_sha256=sha256(wanted['bitmap']).hexdigest(),
     RAM_writes_between_5800_and_5FFF=sum(0x5800<=address<0x6000 for address,value in m.writes),
     ROM_store_attempts=len(rom_attempts),ROM_store_examples=rom_attempts[:4]))
 assert len(cases)==44 and total_nodes>0 and events>0
 report=dict(passed=True,original_disk_sha256=manifest['sha256'],cases=cases,total_cases=len(cases),
  nodes=total_nodes,pixel_events=events,renderer_counts=dict(renderers),all_11_original_models=True,
  four_sequential_frames_per_model=True,four_initial_bitmaps=True,original_object_coordinates_preserved=True,
  entire_6144_byte_bitmap_compared=True,entire_4000_5FFF_graphics_memory_compared=True,
  numeric_queue_build_before_CPU_execution=True,
  queue_pool_head_free_projection_face_flag_and_13_final_headers_compared=True,
  no_observed_helper_outputs_or_classifier_results_used=True,real_SetupPreviewModel_executed=True,
  original_StartStation_matrix_initialization_executed=True,matrix_initialization_instructions=len(initialization),
  fixture_clip_profile=list(profile),fixture_screen_origin=list(screen_origin),
  all_game_scenes_or_all_window_origins_proved=False,all_final_registers_proved=False,
  EI_executed_without_IRQ_delivery=True,assembly_executed=False,native_execution=False)
 name=('PreviewFrameComposedBitmapVerification' if screen_origin==(0,0) else
       f'PreviewFrameShiftedBitmapY{screen_origin[0]}X{screen_origin[1]}Verification')
 (reports/(name+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(dict(passed=True,cases=len(cases),nodes=total_nodes,pixel_events=events,renderers=dict(renderers))))
 return report


if __name__=='__main__':main()
