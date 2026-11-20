"""Контракты ветвей корабельного просмотра, исходные помощники и настоящее IM2-пробуждение HALT."""
import collections,json
from ProbeShipPreviewCallbacks import Fixture,ROOT,make_context,payload,put
from CheckWorldSignature import logical_flags
from CheckSignedMultiply import sbc16_flags
from PreviewEdgeRasterOracle import arithmetic
from CheckInsetFrame import bitmap_address
from skoolkit.simutils import PC,SP,I,IFF,IM
from ReferenceControlsPointRespawn import refresh


def main():
 _,_,base=make_context();raw=payload(6);base[4][:len(raw)]=list(raw);counts=collections.Counter();cases=[]
 # Проверка всех комбинаций двух ненулевых байтов отложенного запроса и занятого элемента, рисование не начинается.
 f=Fixture(base);m=f.memory;s=f.sim;r=s.registers;initial=f.initial;before=[bytes(b) for b in m.banks]
 for pending in range(1,256):
  for active in range(1,256):
   m[0x68EB]=pending;m[0x9E78]=active;r[:]=initial;r[14]=pending;r[15]=pending^active;r[27]=active%3;context=r.copy();s.run(start=0x68EA,stop=0x3FFF)
   assert r[15]==refresh(context[15],6) and all(r[i]==context[i] for i in (I,IFF,IM))
   assert (r[0],r[1],r[SP])==(active,logical_flags(active),0x8000)
   assert r[2:12]==initial[2:12] and r[16:24]==initial[16:24] and m[0x68EB]==pending and not f.trace.writes
   counts['busy_deferred_returns']+=1
 # Проверка полного допустимого диапазона слов последнего обработчика, старший байт 1 принадлежит ограничителю списка.
 m[0x68EB]=m[0x9E78]=0
 for last in range(65536):
  if last>>8==1 or last==0x6877:continue
  put(m,0xF3DE,last.to_bytes(2,'little')+bytes((1,1)));r[:]=initial;r[14]=last>>8;r[15]=last&255;r[27]=last%3;context=r.copy();s.run(start=0x68EA,stop=0x3FFF)
  assert r[15]==refresh(context[15],28) and all(r[i]==context[i] for i in (I,IFF,IM))
  value=(last-0x6877)&65535;flags=sbc16_flags(last,0x6877,0)
  assert tuple(r[:8])==(last>>8,flags,initial[2],initial[3],0x68,0x77,value>>8,value&255)
  assert r[8:12]==initial[8:12] and r[16:24]==initial[16:24] and r[SP]==0x8000 and not f.trace.writes
  counts['last_handler_mismatch_returns']+=1
 # Проверка условного рисования при отсутствии точного указателя, равный индекс чужого обработчика не подходит.
 for last in range(65536):
  if last>>8==1 or last==0x6877:continue
  put(m,0xF3DE,last.to_bytes(2,'little')+bytes((1,1)));r[:]=initial;s.run(start=0x6870,stop=0x3FFF)
  assert tuple(r[:8])==(1,int(last<0x6877),initial[2],initial[3],0x68,0x77,initial[6],initial[7])
  assert r[8:12]==initial[8:12] and r[16:24]==initial[16:24] and r[SP]==0x8000 and not f.trace.writes
  counts['missing_exact_preview_pointer_returns']+=1
 for flags in range(256):
  put(m,0xF3DE,(1,1));r[:]=initial;r[1]=flags;s.run(start=0x6870,stop=0x3FFF)
  assert (r[0],r[1])==(1,flags&1) and r[6:8]==initial[6:8] and r[SP]==0x8000
  counts['empty_list_pointer_returns']+=1
 # Проверка отсутствия побочных записей вне явно меняемых фикстурой слов и подставленного CALL GetLastDraw.
 allowed={0x68EB,0x9E78,*range(0xF3DE,0xF3E6),*range(0x7FFA,0x7FFE)}
 for bank,(old,new) in enumerate(zip(before,m.banks)):
  for index,(a,b) in enumerate(zip(old,new)):
   if a!=b:assert bank==5 and 0x4000+index in allowed or bank==2 and 0x8000+index in allowed or bank==0 and 0xC000+index in allowed,(bank,index,a,b)
 # Проверка временного RET выключенной панели без чтения индекса, все регистры и память сохраняются.
 f=Fixture(base);m=f.memory;m[0x6877]=0xC9;before_disabled=[bytes(b) for b in m.banks]
 for flags in range(256):
  f.sim.registers[:]=f.initial;r=f.sim.registers;r[1]=flags;r[14]=flags;r[15]=flags;r[27]=flags%3;context=r.copy();f.sim.run(start=0x6877,stop=0x3FFF)
  assert r[15]==refresh(context[15],1) and all(r[i]==context[i] for i in (I,IFF,IM))
  assert r[:12]==[f.initial[0],flags,*f.initial[2:12]] and r[16:24]==f.initial[16:24] and r[SP]==0x8000
  assert [bytes(b) for b in m.banks]==before_disabled;counts['disabled_preview_returns']+=1
 entries=json.loads((ROOT/'Tools/Disasm/Reports/Functions.json').read_text('utf-8'))
 addresses={x['name']:x['address'] for x in entries if x['region']=='Station'};begin=addresses['BeginScreenUpdate'];end=addresses['EndScreenUpdate'];fill=addresses['FillWindowBody']
 def draw(selector,model,rect,page,flags,fill_mode):
  f=Fixture(base,selector,model,rect,page,flags);m=f.memory;m[0x99B4]=fill_mode;observed=[];valid=rect[2]>=4 and rect[3]>=4
  def observe(f,pc):
   m=f.memory;r=f.sim.registers
   if pc==0xE13C and m.o7ffd&7==4:
    # Расчёт физических пределов по действительным Width=AEB3 и Height=AEAB, прямоугольники не квадратные.
    expected=(((8*rect[3]-11-14)&255)<<8)|((8*rect[2]-4-13)&255)
    assert r[6]*256+r[7]==expected and r[4]*256+r[5]==0 and r[0]==selector
    assert r[20]*256+r[21]==(((rect[1]<<8)|rect[0])*8)&65535
    assert m[0x9A89]+256*m[0x9A8A]==(0x68EA if valid else 0x9A58);observed.append('setup')
   if pc==0xE07F and m.o7ffd&7==4:assert r[0]==selector;observed.append('frame')
  result=f.run(0x6877,observe);r=f.sim.registers;expected_page=(page&0xF8)|0x10
  assert observed==(['setup','frame'] if valid else ['setup']) and result['wakes']==(2 if valid else 1)
  assert (r[0],r[1],m.o7ffd,m[0x6306],r[I],r[IFF],r[IM])==(expected_page,logical_flags(expected_page),expected_page,expected_page,0x80,1,2)
  if not valid:
   # Расчёт C из фактического последнего SUB Height-14, основная геометрия перед E13C подтверждена выше.
   _,input_flags=arithmetic((8*rect[3]-11)&255,14,True)
   assert (r[6]*256+r[7],r[4]*256+r[5],r[2],r[3])==(0,0x9A58,(selector-1)&255,input_flags)
  counts['preview_draws']+=1;counts['irq_wakeups']+=result['wakes'];counts['initial_frames']+=valid;cases.append(dict(kind='draw',selector=selector,model=model,rectangle=rect,page=page,flags=flags,fill_mode=fill_mode))
  return f
 # Проверка двух списков всех исходных моделей, остальных селекторов, двух геометрий, полос и экранов.
 for selector,count in ((0,7),(1,4),(2,7),(255,7)):
  for model in range(count):
   for rect in ((1,1,16,12),(1,1,2,3)):
    for flags in (0,1):
     for page in (0x10,0x18):draw(selector,model,rect,page,flags,model&1)
 # Проверка реального периодического кадра после подготовки его окна тем же исходным рисователем.
 for selector,count in ((0,7),(1,4)):
  for model in range(count):
   f=draw(selector,model,(3,2,24,18),0x10,1,model&1);m=f.memory;r=f.sim.registers;r[:]=f.initial;put(m,0x7FFE,(255,63));f.wakes=0;events=[];state={}
   def observe(f,pc):
    m=f.memory;r=f.sim.registers
    if pc==begin:state['screen']=bytes(m.banks[5][:6912]);events.append('begin')
    elif pc==fill:
     state['filled']=bytearray(m.banks[5][:6912]);value=0 if m[0x99B4]&1 else 255
     for row in range(8*(18-3)):
      address=bitmap_address(8*(2+2)+row,3+1)-0x4000;state['filled'][address:address+22]=bytes([value])*22
     events.append('fill')
    elif pc==0x68FF:assert bytes(m.banks[5][:6912])==bytes(state['filled'])
    elif pc==0xE07F and m.o7ffd&7==4:assert r[0]==selector;state['triangle']=m[0xF2B7];events.append('frame')
    elif pc==0x690A:
     triangle=state['triangle']^0x60;assert (r[0],r[1])==(triangle,logical_flags(triangle));state['frame_regs']=tuple(r[:28])
    elif pc==end:
     assert bytes(m.banks[7][:6912])==state['screen'] and m.o7ffd==0x18;events.append('end')
   result=f.run(0x68EA,observe)
   assert events==['begin','fill','frame','end'] and result['wakes']==1 and (r[0],r[1],m.o7ffd,m[0x6306],m[0x9B16])==(0x10,logical_flags(0x18),0x10,0x10,0)
   assert tuple(r[2:12])==state['frame_regs'][2:12] and tuple(r[18:24])==state['frame_regs'][18:24]
   counts['periodic_frames']+=1;counts['irq_wakeups']+=result['wakes']
 # Проверка отложенного обновления с отсутствующей либо присутствующей панелью описания и изменением порядка списка.
 for selector in (0,1):
  for description in (False,True):
   for preview in ('active','disabled','alias'):
    f=Fixture(base,selector);m=f.memory;r=f.sim.registers;pointer=0x5F00 if preview=='alias' else 0x6877
    if preview=='disabled':m[0x6877]=0xC9
    if preview=='alias':put(m,0x5F00,(0x21,26,0))
    list_items=[pointer,0x67E0]+([0x6945] if description else [])
    put(m,0xF3DE,b''.join(v.to_bytes(2,'little') for v in list_items)+bytes((1,1)));m[0x68EB]=255;m[0x9E78]=0;events=[]
    def observe(f,pc):
     if pc in (begin,0x67E0,0x6945,0x6877,end):events.append(pc)
    result=f.run(0x68EA,observe)
    assert events==[begin,0x67E0]+([0x6945] if description else [])+([0x6877] if preview!='alias' else [])+[end]
    wanted=[0x67E0]+([0x6945] if description else [])+[pointer]
    assert bytes(m[0xF3DE:0xF3DE+2*len(wanted)+2])==b''.join(v.to_bytes(2,'little') for v in wanted)+bytes((1,1))
    expected_flags=logical_flags(0x18) if preview=='active' else 0x50 if preview=='disabled' else 1
    assert m[0x68EB]==0 and m[0x9A89]+256*m[0x9A8A]==(0x68EA if preview=='active' else 0x9A58) and m.o7ffd==m[0x6306]==0x10 and (r[0],r[1])==(0x10,expected_flags)
    assert result['wakes']==1+int(description)+2*(preview=='active') and m[0x9B16]==0
    counts['deferred_refreshes']+=1;counts['deferred_'+preview]+=1;counts['irq_wakeups']+=result['wakes']
 report=dict(passed=True,cases_by_path=dict(counts),all_11_original_models=True,selectors=[0,1,2,255],both_screen_pages=True,both_caption_flags=True,both_fill_modes=True,
  all_allowed_last_handler_words_except_real_preview=True,all_nonzero_pending_and_active_byte_pairs=True,
  disabled_ret_preserves_ordinary_context_and_changes_r_once=True,
  busy_deferred_full_m1=6,last_handler_mismatch_one_entry_full_m1=28,
  fast_paths_i_im_iff_preserved=True,fast_paths_iff_fixture=1,same_item_key_alias_not_accepted_as_exact_preview_pointer=True,
  real_banks_and_all_graphics_helpers=True,real_boot_im2_vector_and_original_isr=True,irq_registers_stack_bank_and_screen_restored=True,
  irq_only_at_halt_boundaries=True,pointer_update_blocked_during_irq=True,music_disabled=True,independent_whole_preview_bitmap_oracle=False,independent_window_fill_bitmap_checked=True,
  exact_preview_hl_limits_from_textwindow_height_and_width=True,final_main_context_checked_by_composition=True,
  all_final_numeric_registers_from_independent_oracle=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/ShipPreviewCallbacksVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


def check_clip_limit_ff_gate():
 """Полный поосевой допуск CheckItemRect и значение FF в вычисляемых пределах просмотра."""
 from hashlib import sha256
 from skoolkit.simulator import Simulator
 from skoolkit.simutils import get_registers,H,L,B,C,D,E,F
 from CheckTextWindow import original_scale
 reports=ROOT/'Tools/Disasm/Reports'
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 assert sha256(disk).hexdigest()==manifest['sha256']
 entries={row['slot']:row for row in manifest['entries']}
 flow_raw=(reports/'ControlFlow.json').read_bytes()
 flow=next(region['instructions'] for region in json.loads(flow_raw) if region['name']=='Station')
 rows=[row for row in flow if (0xA6C4<=row['address']<0xA6EA or 0x9EED<=row['address']<0x9EFF
       or 0xC233<=row['address']<0xC287 or 0x689F<=row['address']<0x68B1)]
 _,_,banks=make_context()
 memory=[0]*65536
 memory[0x4000:0x8000]=banks[5];memory[0x8000:0xC000]=banks[2];memory[0xC000:]=banks[0]
 for row in rows:
  raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
  assert disk[offset:offset+len(raw)]==raw
  assert bytes(memory[row['address']:row['address']+len(raw)])==raw
 prefix=[row['operation'] for row in rows if 0x689F<=row['address']<0x68B1]
 assert prefix==['LD DE,#0000','LD A,(#AEB3)','SUB #0D','LD L,A','LD A,(#AEAB)','SUB #0E','LD H,A','LD A,(#6906)']
 cpu=Simulator(memory)
 initial=get_registers({'SP':0xBFFE,'HL':0,'BC':0x0101,'DE':0x0404,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A},None,False)
 axis_reports=[]
 for axis,screen_limit in (('width',32),('height',24)):
  limits={}
  # Проверка всех размеров реальными SetupInsetTextWindow и префиксом подготовки D3D.
  for size in range(256):
   cpu.registers[:]=initial
   cpu.registers[E if axis=='width' else D]=size
   put(memory,0xBFFE,b'\xff\x3f')
   cpu.run(start=0xC233,stop=0x3FFF)
   assert memory[0xAEB3]==(original_scale(size if axis=='width' else 4)-4)&255
   assert memory[0xAEAB]==(original_scale(size if axis=='height' else 4)-11)&255
   cpu.run(start=0x689F,stop=0x68B1)
   limit=cpu.registers[L if axis=='width' else H]
   assert limit==(original_scale(size)-(17 if axis=='width' else 25))&255
   assert cpu.registers[D]==cpu.registers[E]==0
   limits[size]=limit
  accepted=wrapped=0;accepted_sizes=set();accepted_limits=set();ff_accepted=[]
  # Поосевые предикаты независимы, другая ось в каждом вызове имеет допустимые координату 1 и размер 4.
  for coordinate in range(256):
   for size in range(256):
    geometry=(coordinate,1,size,4) if axis=='width' else (1,coordinate,4,size)
    memory[0xF0FD:0xF101]=geometry
    put(memory,0xBFFE,b'\xff\x3f')
    cpu.registers[:]=initial
    cpu.run(start=0xA6C4,stop=0x3FFF)
    actual=bool(cpu.registers[F]&1)
    expected=coordinate<128 and size>=4 and ((coordinate+size)&255)<=screen_limit
    assert actual==expected,(axis,coordinate,size,actual,expected)
    if actual:
     accepted+=1;wrapped+=coordinate+size>=256
     accepted_sizes.add(size);accepted_limits.add(limits[size])
     if limits[size]==255:ff_accepted.append((coordinate,size))
  assert not ff_accepted
  ff_sizes=[size for size in range(256) if limits[size]==255]
  assert ff_sizes==([2,34] if axis=='width' else [3,35])
  axis_reports.append(dict(axis=axis,CPU_geometry_cases=65536,CPU_inset_and_limit_prefix_cases=256,
   accepted_pairs=accepted,accepted_wrapped_pairs=wrapped,accepted_sizes=sorted(accepted_sizes),
   accepted_upper_limits=sorted(accepted_limits),sizes_producing_FF_before_geometry_check=ff_sizes,
   accepted_pairs_producing_FF=ff_accepted))
 result=dict(passed=True,original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_raw).hexdigest(),
  original_instructions_physically_checked=len(rows),axes=axis_reports,
  CPU_geometry_cases=131072,CPU_inset_and_limit_prefix_cases=512,
  bit_scale_formula='T(v)=8*(v AND 31)+4*(v SHR 7)+3*((v SHR 6) AND 1)',
  width_limit_formula='(T(width)-17) AND 255',height_limit_formula='(T(height)-25) AND 255',
  required_window_precondition='TextWindow dimensions retain SetupInsetTextWindow result for the same geometry',
  both_axis_predicates_factor_joint_CheckItemRect_acceptance=True,
  accepted_joint_rectangles_product=axis_reports[0]['accepted_pairs']*axis_reports[1]['accepted_pairs'],
  all_joint_rectangles_CPU_executed=False,whole_DrawCaptionItem_and_DrawShipPreview_not_executed=True,
  no_FF_upper_parameter_under_precondition=True,
  no_FF_output_contour_coordinate_proved=False,IRQ_executed=False,assembly_executed=False,native_execution=False)
 (reports/'ShipPreviewClipLimitFFGateVerification.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
 return result


def check_origin_quantization():
 """Полный байтовый X/Y, ../../../Docs/ShipPreviewCallbacks.md#квантование-начала-по-исходным-координатам."""
 from hashlib import sha256
 from skoolkit.simulator import Simulator
 from skoolkit.simutils import get_registers
 reports=ROOT/'Tools/Disasm/Reports'
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 assert sha256(disk).hexdigest()==manifest['sha256']
 entries={row['slot']:row for row in manifest['entries']}
 flow=next(region['instructions'] for region in json.loads((reports/'ControlFlow.json').read_bytes()) if region['name']=='Station')
 code=[row for row in flow if 0x6894<=row['address']<0x689A]
 assert [row['operation'] for row in code]==['EX DE,HL','ADD HL,HL','ADD HL,HL','ADD HL,HL','EX DE,HL','EXX']
 memory=[0]*65536
 for row in code:
  raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
  assert disk[offset:offset+len(raw)]==raw
  memory[row['address']:row['address']+len(raw)]=raw
 before=memory.copy();sim=Simulator(memory)
 initial=get_registers({'HL':0x1357,'DE':0,'BC':0x2468,'AF':0x5A5D,
  '^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF,'IX':0xABCD,'IY':0x5C3A,'SP':0xBFFE},None,False)
 phases=collections.Counter();cases=0;small_x_cases=0
 # Расчёт ожидаемого переноса из X в Y и проверка всех 65536 исходных слов.
 for y in range(256):
  for x in range(256):
   word=y*256+x;scaled=(word*8)&65535;seed=x^y
   sim.registers[:]=initial;r=sim.registers;r[4]=y;r[5]=x;r[14]=(x+y)&255;r[15]=seed;r[26]=y&1;r[27]=x%3
   sim.run(start=0x6894,stop=0x689A)
   assert r[20]*256+r[21]==scaled
   assert r[2:8]==[0x58,0xBE,0x47,0xAD,0x36,0x9C]
   assert r[18:20]==[0x24,0x68] and r[22:24]==[0x13,0x57] and r[16:18]==[0x69,0xCF]
   previous=(word*4)&65535
   flags=(0x5D&0xC4)|((scaled>>8)&0x28)|(16 if (previous&4095)*2>4095 else 0)|(previous>>15)
   assert r[:2]==[0x5A,flags] and r[8:13]==initial[8:13]
   assert r[14]==(x+y)&255 and r[15]==refresh(seed,6) and (r[26],r[27])==(y&1,x%3)
   wanted=initial.copy();wanted[:2]=[0x5A,flags];wanted[2:8]=[0x58,0xBE,0x47,0xAD,0x36,0x9C]
   wanted[18:24]=[0x24,0x68,scaled>>8,scaled&255,0x13,0x57]
   wanted[PC]=0x689A;wanted[14]=(x+y)&255;wanted[15]=refresh(seed,6);wanted[26]=y&1;wanted[27]=x%3
   assert all(r[index]==wanted[index] for index in range(len(r)) if index!=25)
   row_origin=((scaled>>8)+16)&255;column_origin=((scaled&255)+8)&255
   assert row_origin==((8*y+(x>>5)+16)&255)
   assert column_origin==((8*(x+1))&255) and column_origin&7==0
   assert row_origin&7==x>>5
   if x<32:
    assert row_origin&7==0;small_x_cases+=1
   phases[row_origin&7]+=1;cases+=1
 assert memory==before and cases==65536 and small_x_cases==8192
 assert dict(phases)=={phase:8192 for phase in range(8)}
 # Чтение сохранённых координат всех исходных элементов, до возможных изменений во время игры.
 entry=entries[4];station=disk[entry['offset']:entry['offset']+entry['length']]
 items=[]
 for index in range(46):
  offset=0x90FD+16*index;saved=station[offset+8:offset+12]
  assert len(saved)==4 and saved[0]<32
  x,y,width,height=saved;row=(8*y+(x>>5)+16)&255;column=(8*(x+1))&255
  items.append(dict(index=index,record_address=0xF0FD+16*index,
   saved_rectangle=list(saved),row_origin=row,column_origin=column))
 # Проверка контрпримера, Carry геометрии не гарантирует X<32 при байтовом переполнении размера.
 _,_,banks=make_context();check_memory=[0]*65536
 check_memory[0x4000:0x8000]=banks[5];check_memory[0x8000:0xC000]=banks[2];check_memory[0xC000:]=banks[0]
 check_memory[0xF0FD:0xF101]=[32,0,224,4];check_memory[0x7FFE:0x8000]=[255,63]
 checker=Simulator(check_memory);checker.registers[:]=get_registers({'HL':0,'SP':0x7FFE},None,False)
 functions=json.loads((reports/'Functions.json').read_bytes());counterexample_code=0
 for name in ('CheckItemRect','GetItemField'):
  owner=next(row for row in functions if row['region']=='Station' and row['name']==name)
  for row in flow:
   if row['slot']!=owner['slot'] or not owner['offset']<=row['offset']<owner['end_offset']:continue
   raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
   assert disk[offset:offset+len(raw)]==raw
   assert bytes(check_memory[row['address']:row['address']+len(raw)])==raw
   counterexample_code+=1
 rect=next(row for row in functions if row['region']=='Station' and row['name']=='CheckItemRect')
 checker.run(start=rect['address'],stop=0x3FFF)
 assert checker.registers[1]&1 and checker.registers[4:6]==[0,32]
 wrapped_example=dict(rectangle=[32,0,224,4],carry=True,byte_X_plus_Width=0,
  row_origin=17,column_origin=8,row_phase=1,original_helper_instructions_checked=counterexample_code,
  whole_DrawShipPreview_executed=False)
 report=dict(passed=True,original_disk_sha256=manifest['sha256'],CPU_cases=cases,
  original_fragment_start=0x6894,original_fragment_stop=0x689A,original_instructions=6,
  full_register_context_of_fragment_compared=True,full_AF_and_R_checked=True,no_memory_changes=True,
  all_byte_X_Y_pairs=True,row_origin_formula='(8*Y+(X>>5)+16)&255',
  column_origin_formula='(8*(X+1))&255',row_phase_formula='X>>5',
  column_always_multiple_of_eight=True,row_aligned_for_X_below_32=True,
  all_eight_row_phase_counts=dict(sorted(phases.items())),X_below_32_profiles=small_x_cases,
  original_saved_interface_rectangles=items,all_46_original_saved_X_below_32=True,
  CheckItemRect_byte_wrap_counterexample=wrapped_example,whole_DrawShipPreview_executed=False,
  all_runtime_geometry_writers_or_reachability_proved=False,IRQ_executed=False,
  assembly_executed=False,native_execution=False)
 (reports/'ShipPreviewOriginQuantizationVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(dict(passed=True,CPU_cases=cases,original_items=len(items),row_phases=dict(sorted(phases.items())))))
 return report


def check_initialized_callback_frames():
 """Инициализированная матрица и bitmap каждого callback, ../../../Docs/ShipPreviewCallbacks.md#инициализированные-кадры-станционной-цепочки."""
 from hashlib import sha256
 from skoolkit.simulator import Simulator
 from PreviewQueueBitmapOracle import frame
 reports=ROOT/'Tools/Disasm/Reports'
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 assert sha256(disk).hexdigest()==manifest['sha256']
 entries={row['slot']:row for row in manifest['entries']}
 raw=payload(6);assert raw==disk[entries[6]['offset']:entries[6]['offset']+len(raw)]
 # Подготовка входного образа банка 4 исходным кодом StartStation, без ручного заполнения матрицы.
 initialized=[0]*65536;initialized[0xC000:0xC000+len(raw)]=raw
 boot=next(region['instructions'] for region in json.loads((reports/'ControlFlow.json').read_bytes()) if region['name']=='StationBoot')
 initialization=[row for row in boot if 0x40E0<=row['address']<0x4107]
 next_address=0x40E0
 for row in initialization:
  code=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
  assert disk[offset:offset+len(code)]==code
  assert row['address']==next_address;next_address+=len(code)
  initialized[row['address']:row['address']+len(code)]=code
 assert next_address==0x4107
 Simulator(initialized).run(start=0x40E0,stop=0x4107)
 assert [initialized[0xC20D+2*index] for index in range(9)]==[127,0,0,0,127,0,0,0,127]
 _,_,base=make_context();base[4]=initialized[0xC000:0x10000]
 decisions={(row['first'],row['second']):row for row in json.loads((reports/'PreviewClipDecisionPaths.json').read_bytes())['cases']}
 rect=(1,1,16,12);origin=(24,16);profile=(111,71,112,72)
 cases=[];frame_count=events=irq_wakes=0
 for selector,count in ((0,7),(1,4)):
  for model in range(count):
   for page in (0x10,0x18):
    fixture=Fixture(base,selector,model,rect,page,model&1)
    m=fixture.memory;r=fixture.sim.registers;m[0x99B4]=model&1
    pending=None;observations=[]
    def observe(current,pc):
     nonlocal pending,frame_count,events
     memory=current.memory;registers=current.sim.registers
     if pc==0xE07F:
      assert pending is None and memory.o7ffd&7==4
      assert registers[0]==selector
      # Расчёт всего кадра из входной памяти до исполнения его первой команды.
      expected=frame(bytes(memory),registers[0],profile,decisions,origin=origin)
      assert expected['nodes'] and expected['events']
      ret=memory[registers[SP]]+256*memory[registers[SP]+1]
      pending=(ret,expected,registers[SP])
     elif pending is not None and pc==pending[0]:
      _,expected,entry_sp=pending
      assert memory.o7ffd&7==4 and registers[SP]==entry_sp+2
      assert bytes(memory[0x4000:0x6000])==expected['graphics_memory']
      assert bytes(memory[0xC700:0xC800])==expected['queue']['pool']
      assert (memory[0xCF02],memory[0xCF03])==(expected['queue']['head'],expected['queue']['free'])
      assert bytes(memory[0xC5F0:0xC700])==expected['projected']
      assert tuple(memory[0xCDC7:0xCDCA])==expected['angles'] and memory[0xC27B]==expected['face_flag']
      assert all(memory[address]==value for address,value in expected['final_headers'].items())
      observations.append(dict(return_pc=pc,entry_SP=entry_sp,
       bitmap_sha256=sha256(expected['bitmap']).hexdigest(),events=len(expected['events']),
       renderers=[row['renderer'] for row in expected['nodes']]))
      frame_count+=1;events+=len(expected['events']);pending=None
    for ordinal,start in enumerate((0x6877,0x68EA,0x68EA),1):
     if ordinal>1:
      r[:]=fixture.initial;put(m,0x7FFE,(255,63));fixture.wakes=0
     before=len(observations);entry_page=m.o7ffd;result=fixture.run(start,observe)
     assert pending is None and len(observations)==before+1
     assert result['wakes']==(2 if ordinal==1 else 1)
     expected_page=page if ordinal==1 else 0x10
     assert m.o7ffd==expected_page and m[0x6306]==expected_page and r[SP]==0x8000
     assert r[I]==0x80 and r[IM]==2 and r[IFF]==1
     assert m[0x9A89]+256*m[0x9A8A]==0x68EA
     irq_wakes+=result['wakes']
     cases.append(dict(selector=selector,model=model,initial_page=page,entry_page=entry_page,
      returned_page=m.o7ffd,frame=ordinal,
      callback_start=start,IRQ_wakes=result['wakes'],**observations[-1]))
 assert len(cases)==frame_count==66 and irq_wakes==88
 report=dict(passed=True,original_disk_sha256=manifest['sha256'],cases=cases,
  total_frames=frame_count,initial_draws=22,periodic_frames=44,IM2_wakes=irq_wakes,pixel_events=events,
  original_matrix_initialization_executed=True,bootstrap_instruction_count=len(initialization),
  initialized_bank_contents_supplied_as_fixture=True,whole_disk_boot_executed=False,
  independent_E07F_expectation_computed_at_entry=True,entire_4000_5FFF_frame_memory_compared=True,
  queue_projection_angles_face_flag_and_headers_compared=True,
  real_station_draw_periodic_callbacks_bank_switches_and_IM2=True,music_disabled=True,
  IRQ_only_at_explicit_HALTs=True,fixture_rectangle=list(rect),fixture_clip_profile=list(profile),
  fixture_screen_origin=list(origin),all_11_original_models=True,initial_screen_pages_checked=[0x10,0x18],
  whole_station_frame_bitmap_independently_proved=False,all_gameplay_or_asynchronous_IRQ_timing_proved=False,
  native_execution=False,assembly_executed=False)
 (reports/'ShipPreviewInitializedCallbackFramesVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(dict(passed=True,frames=frame_count,IM2_wakes=irq_wakes,pixel_events=events)))
 return report


if __name__=='__main__':main()
