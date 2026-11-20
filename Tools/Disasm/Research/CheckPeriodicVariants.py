"""Периодический callback, реальное переключение банков, заливка, кластер и указатель.

Документация: ../../../Docs/PeriodicVariants.md#сохранность-кода-в-фикстуре-списка
"""
from pathlib import Path
import collections,json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,SP,PC
from CheckRowHighlight import make_context
from CheckScreenUpdate import PortTrace,put,pointer_image
from CheckInsetFrame import bitmap_address
from CheckGlyphRenderer import compare_flags
from CheckSignedMultiply import sbc16_flags
from CheckPreviewFrame import FrameRefreshTrace
from CheckWorldSignature import logical_flags
from CheckBandMode import WORDS as BAND_WORDS,NORMAL as BAND_NORMAL
from CheckAnimatedVariants import CURSORS,RESOURCES,STARTS,reference_cluster,dec_flags


def check_panel_gate(station,banks,initial):
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 rows=[row for region in flow if region['name']=='Station' for row in region['instructions']]
 own=[row for row in rows if 0x7885<=row['address']<0x788C]
 assert len(own)==3
 for row in own:
  code=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(code)]==code
 prefixes=[dict(address=row['address'],hex=bytes.fromhex(row['hex'])[:2 if bytes.fromhex(row['hex'])[0] in (0xCB,0xDD,0xED,0xFD) else 1].hex()) for row in rows]
 draw_list=int.from_bytes(bytes(banks[2][0x1CA6:0x1CA8]),'little');assert draw_list==0xF3DE
 profiles=((),(0x7000,),(0x788B,),(0x788D,),(0x7900,),(0x788C,),
           (0x7000,0x788B,0x788C),(0x7000,0x788D,0x7900))
 found_cases=absent_cases=0;costs=set()
 for pointers in profiles:
  for flags in range(256):
   memory=SliceableMemory(banks=[bank.copy() for bank in banks],out7ffd=0x10)
   put(memory,draw_list,b''.join(pointer.to_bytes(2,'little') for pointer in pointers)+bytes((1,1)))
   put(memory,0x7FFE,(255,63));sim=Simulator(memory);sim.registers[:]=initial;r=sim.registers
   r[F]=flags;r[15]=flags;r[14]=flags^0xA5;r[26]=flags&1;r[27]=flags%3;r[PC]=0x7885
   wanted=r.copy();before=[bytearray(bank) for bank in memory.banks]
   # Расчёт полного сравнения указателей, ограничитель не участвует в сравнении.
   carry=flags&1;searched=low=0;found=False
   for pointer in (*pointers,0x0101):
    if pointer>>8==1:break
    searched+=1;carry=int(pointer>>8<0x78)
    if pointer>>8!=0x78:continue
    low+=1;carry=int((pointer&255)<0x8C)
    if pointer==0x788C:found=True;break
   total=3+8*searched+7*low+(6 if found else 9)
   refresh=FrameRefreshTrace(prefixes,flags)
   for _ in range(200):
    if r[PC] in (0x788C,0x3FFF):break
    pc=r[PC];assert not draw_list<=pc<draw_list+2*len(pointers)+2
    refresh.before(memory,pc,r[15]);sim.run();refresh.after(r[15])
   else:raise AssertionError('variant_panel_gate_limit')
   refresh.finish(r[15]);assert refresh.m1==total;costs.add(total)
   wanted[:2]=[0,0x50] if found else [1,carry];wanted[D:E+1]=[0x78,0x8C]
   wanted[SP]=0x7FFE if found else 0x8000;wanted[PC]=0x788C if found else 0x3FFF
   wanted[15]=(flags&128)|((flags+total)&127)
   assert all(r[index]==value for index,value in enumerate(wanted) if index!=25)
   before[5][0x3FFA:0x3FFE]=bytes((0x57,0x13,0x8B,0x78))
   assert [bytes(bank) for bank in memory.banks]==[bytes(bank) for bank in before]
   found_cases+=int(found);absent_cases+=int(not found)
 return dict(cases=found_cases+absent_cases,absent=absent_cases,found_at_body_boundary=found_cases,
             all_F_and_R=True,full_registers_except_time=True,exact_four_stack_bytes=True,
             opcode_prefix_and_R_each_step=True,own_M1=3,full_gate_M1=sorted(costs),
             draw_body_executed=False,original_draw_list=draw_list)


def check_panel_draw(station,banks,initial):
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes());by_bank={};own_rows=[]
 for region in flow:
  if region['name'] not in ('Station','Map'):continue
  entries={}
  for row in region['instructions']:
   raw=bytes.fromhex(row['hex']);size=4 if raw[:2] in (b'\xdd\xcb',b'\xfd\xcb') else 2 if raw[0] in (0xCB,0xDD,0xED,0xFD) else 1
   entries[row['address']]=raw[:size]
   if region['name']=='Station' and 0x788C<=row['address']<0x78BD:
    assert station[row['offset']:row['offset']+len(raw)]==raw;own_rows.append(row)
  by_bank[region['name']]=entries
 paths=dict(zero=0,prepared=0,enabled=0,disabled=0);own_costs=set();stepped_costs=set();cases=0;seeds=set()
 for q in range(8):
  count=max(q-1,0)
  for page in (0x10,0x18):
   for rectangle in ((1,1,10,10),(23,15,8,8),(1,1,3,6)):
    for mode in (0,1):
     memory=SliceableMemory(banks=[bank.copy() for bank in banks],out7ffd=page);sim=Simulator(memory);ports=PortTrace(sim);sim.set_tracer(ports)
     put(memory,0x788D,(20,0));record=0xF0FD+20*16;put(memory,record,(*rectangle,6,memory[record+5]))
     put(memory,0x9844,q.to_bytes(2,'little')+bytes(3));put(memory,0x983F,(0x5A,0x5A,0xA5,0xA5,0));memory[0x993D]=0x80
     memory[0x6306]=page;memory[0x99B4]=mode;put(memory,0x8500,bytes((0x80,255))*128);put(memory,0x8600,bytes(768));put(memory,0x7FFE,(255,63))
     # Подготовка различных прежних ресурсов, непосещённые операнды должны остаться прежними.
     markers=[0x1000+0x111*index for index in range(6)]
     for address,marker in zip(RESOURCES,markers):
      memory.banks[1][address-0xC000:address-0xC000+2]=list(marker.to_bytes(2,'little'))
     memory.banks[1][0x7B6]=0xA7
     sim.registers[:]=initial;r=sim.registers;r[PC]=0x788C;seed=(cases*73+19)&255;r[15]=seed;seeds.add(seed)
     own=FrameRefreshTrace(own_rows,seed);own.instructions[0x788C]=bytes((0x21,20,0));stepped=FrameRefreshTrace([],seed);wakes=0
     for _ in range(200000):
      pc=r[PC]
      if pc==0x3FFF:break
      if pc==0xC089:
       assert memory[pc]==0x76;r[PC]+=1;wakes+=1;continue
      stepped.instructions=by_bank['Map' if pc>=0xC000 and memory.o7ffd&7==1 else 'Station']
      stepped.before(memory,pc,r[15]);is_own=0x788C<=pc<0x78BD
      if is_own:own.before(memory,pc,r[15])
      sim.run();stepped.after(r[15])
      if is_own:own.after(r[15])
     else:raise AssertionError('direct_variant_panel_limit')
     stepped.finish(r[15]);own_costs.add(own.m1);stepped_costs.add(stepped.m1)
     enabled=rectangle[2]>=4;callback=0x78D6 if enabled else 0x9A58
     assert memory[0x9A89:0x9A8B]==list(callback.to_bytes(2,'little'))
     assert [memory[a]+256*memory[a+1] for a in BAND_WORDS]==list(BAND_NORMAL)
     resources=[memory.banks[1][a-0xC000]+256*memory.banks[1][a-0xC000+1] for a in RESOURCES]
     expected=[(0xCD93 if index==0 else 0xCD03) if index<count else markers[index] for index in range(6)]
     assert resources==expected and memory.banks[1][0x7B6]==(count if count else 0xA7)
     pages=[value for port,value in ports.writes if port==0x7FFD]
     assert pages==([page|1,page] if count else []) and memory.o7ffd==memory[0x6306]==page
     if count:
      assert r[A]==page and r[F]==logical_flags(page) and r[B]==int(count==6) and r[C]==initial[C]
      assert r[16:18]==[page|1,logical_flags(page|1)]
     else:
      assert r[A:F+1]==[0,0x44 if q==0 else 0x42] and r[H]*256+r[L]==q and r[D]*256+r[E]==0 and r[B:C+1]==initial[B:C+1] and r[8:10]==initial[8:10]
     assert r[SP]==0x8000 and r[10:12]==initial[10:12] and r[18:24]==initial[18:24] and r[14]==initial[14] and r[26:28]==initial[26:28] and wakes==1
     paths['prepared' if count else 'zero']+=1;paths['enabled' if enabled else 'disabled']+=1;cases+=1
 return dict(cases=cases,paths=paths,own_original_instructions=len(own_rows),own_M1=sorted(own_costs),
             stepped_code_M1_range=[min(stepped_costs),max(stepped_costs)],initial_R_values=len(seeds),
             own_full_bytes_and_bank_aware_each_R=True,HALT_and_IRQ_M1_excluded=True,
             untouched_resource_operands_preserved=True,all_six_band_operands_restored=True,
             whole_bitmap_independent_oracle=False,full_native_frame_R_verified=False)


def check_refresh_active(station,banks,initial):
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 rows=[row for region in flow if region['name']=='Station' for row in region['instructions'] if 0x78BD<=row['address']<0x78D6]
 for row in rows:
  raw=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(raw)]==raw
 for flags in range(256):
  memory=SliceableMemory(banks=[bank.copy() for bank in banks],out7ffd=0x10);active=flags%255+1
  memory[0x9E78]=active;memory[0x78D7]=0xA7;put(memory,0x7FFE,(255,63));sim=Simulator(memory);sim.registers[:]=initial;r=sim.registers
  r[F]=flags;r[15]=flags;r[14]=flags^0xA5;r[26]=flags&1;r[27]=flags%3;r[PC]=0x78BD
  wanted=r.copy();before=[bytes(bank) for bank in memory.banks];refresh=FrameRefreshTrace(rows,flags)
  for _ in range(3):refresh.before(memory,r[PC],r[15]);sim.run();refresh.after(r[15])
  refresh.finish(r[15]);assert refresh.m1==3
  wanted[:2]=[active,logical_flags(active)];wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(flags&128)|((flags+3)&127)
  assert all(r[i]==value for i,value in enumerate(wanted) if i!=25)
  assert [bytes(bank) for bank in memory.banks]==before
 return dict(cases=256,active_codes=255,all_initial_F_and_R=True,full_registers_except_time=True,
             no_RAM_writes=True,pending_preserved=True,M1=3,pairs_not_cartesian=True)


def main():
 station,map_source,banks=make_context();baseline=bytes((i*73+(i>>5)*19+17)&255 for i in range(6912))
 initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,
  '^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 paths=[]
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes());refresh_rows=[];update_rows=[];by_bank={}
 for region in flow:
  if region['name'] not in ('Station','Map'):continue
  prefixes={}
  for row in region['instructions']:
   raw=bytes.fromhex(row['hex']);size=4 if raw[:2] in (b'\xdd\xcb',b'\xfd\xcb') else 2 if raw[0] in (0xCB,0xDD,0xED,0xFD) else 1
   prefixes[row['address']]=raw[:size]
   if region['name']=='Station' and 0x78BD<=row['address']<0x78D6:
    assert station[row['offset']:row['offset']+len(raw)]==raw;refresh_rows.append(row)
   if region['name']=='Station' and 0x78D6<=row['address']<0x7948:
    assert station[row['offset']:row['offset']+len(raw)]==raw
    prepared=dict(row)
    if row['address'] in (0x78D6,0x78DB,0x7941):prepared['hex']=raw[:1].hex()
    update_rows.append(prepared)
  by_bank[region['name']]=prefixes
 update_own_costs=collections.defaultdict(set);update_full_costs=collections.defaultdict(set);update_serial=0;update_seeds=set()
 def start_update(memory,sim,stop):
  nonlocal update_serial
  r=sim.registers;r[PC]=0x78D6;seed=(update_serial*73+19)&255;update_serial+=1;r[15]=seed;update_seeds.add(seed)
  own=FrameRefreshTrace(update_rows,seed);full=FrameRefreshTrace([],seed)
  def step():
   pc=r[PC];full.instructions=by_bank['Map' if pc>=0xC000 and memory.o7ffd&7==1 else 'Station']
   full.before(memory,pc,r[15]);is_own=0x78D6<=pc<0x7948
   if is_own:own.before(memory,pc,r[15])
   sim.run();full.after(r[15])
   if is_own:own.after(r[15])
  for _ in range(500000):
   if r[PC]==stop:break
   step()
  else:raise AssertionError('variant_update_step_limit')
  return step,own,full
 def finish_update(stage,sim,own,full):
  full.finish(sim.registers[15]);update_own_costs[stage].add(own.m1);update_full_costs[stage].add(full.m1)
 refresh_own_costs=set();refresh_stepped_costs=set()
 refresh_active=check_refresh_active(station,banks,initial)
 for start in STARTS:
  end=start
  while map_source[end-0xC000]!=0x80:end+=2
  paths.append((start,end))
 def fixture(q=3,rectangle=(4,4,16,12),pointer=(0,0),last=0x788C):
  memory=SliceableMemory(banks=[bank.copy() for bank in banks],out7ffd=0x10);sim=Simulator(memory);trace=PortTrace(sim);sim.set_tracer(trace)
  memory[0x6306]=0x10;memory[0x78D7]=0;memory[0x78DC]=1;memory[0x6548]=1;memory[0x9B16]=0
  put(memory,0x6307,pointer);put(memory,0x9A8D,[255,255]);put(memory,0x9A90,[0x58,0x9A]);put(memory,0x8600,bytes(768))
  # Сохранение кода глифа до установки списка, фикстура использует штатную F3DE банка 0.
  glyph_before=bytes(memory[0xB400:0xB408])
  put(memory,0x9CA6,[0xDE,0xF3]);put(memory,0xF3DE,last.to_bytes(2,'little')+bytes([1,1]));put(memory,0x788D,[20,0]);put(memory,0xF0FD+20*16,bytes(rectangle))
  # Проверка отсутствия пересечения списка с исполняемыми байтами B400.
  assert bytes(memory[0xB400:0xB408])==glyph_before
  put(memory,0x9844,q.to_bytes(2,'little')+bytes(2));put(memory,0x983F,[0x5A,0x5A,0xA5,0xA5,0]);memory[0x9848]=0;memory[0x993D]=0x80
  put(memory,0x4000,baseline);put(memory,0x7FFE,[255,63]);sim.registers[:]=initial
  return memory,sim,trace
 cadence=rectangle_cases=normal=deferred=0;port_writes=0
 # Проверка всех масок такта и двух результатов сравнения последнего обработчика без подмены GetLastDraw.
 for pattern in range(256):
  for last in (0x788C,0x7000):
   memory,sim,trace=fixture(last=last);memory[0x78DC]=pattern;r=sim.registers;rot=((pattern>>1)|(pattern<<7))&255
   if not pattern&1:
    _,own,full=start_update(memory,sim,0x3FFF);assert own.m1==7;finish_update('mask_reject',sim,own,full)
    assert (r[A],r[F],r[SP])==(rot,0x44|(rot&0x28),0x8000) and r[2:12]==initial[2:12] and r[16:24]==initial[16:24]
   elif last!=0x788C:
    _,own,full=start_update(memory,sim,0x3FFF);assert own.m1==13;finish_update('last_draw_reject',sim,own,full)
    assert (r[H]*256+r[L],r[D]*256+r[E],r[A],r[F],r[SP])==((last-0x788C)&65535,0x788C,last>>8,sbc16_flags(last,0x788C,0),0x8000)
   else:
    _,own,full=start_update(memory,sim,0x792E);finish_update('pointer_prefix_only',sim,own,full);assert r[SP]==0x7FFC
   assert memory[0x78DC]==rot and not trace.writes and memory[0x4000:0x5B00]==list(baseline);cadence+=1
 # Проверка отложенного обновления при активном элементе, маска такта не должна продвигаться.
 for active in range(1,256):
  memory,sim,trace=fixture();memory[0x78D7]=active;memory[0x9E78]=active;before=bytes(memory[0x4000:0x5B00]);_,own,full=start_update(memory,sim,0x3FFF);assert own.m1==3 and full.m1==6;finish_update('deferred_active',sim,own,full)
  assert memory[0x78D7]==active and memory[0x78DC]==1 and not trace.writes and bytes(memory[0x4000:0x5B00])==before and sim.registers[SP]==0x8000;deferred+=1
 memory,sim,trace=fixture();x,y,width,height=4,4,16,12
 # Проверка всех экранных пикселей указателя, в том числе дополнительной ячейки слева и сверху.
 for py in range(192):
  for px in range(256):
   put(memory,0x6307,[px,py]);memory[0x78D7]=0;memory[0x78DC]=1;memory[0x6548]=1;memory[0x9B16]=0;put(memory,0x7FFE,[255,63]);sim.registers[:]=initial
   sim.run(start=0x78D6,stop=0x792E);r=sim.registers;tx,ty=px//8,py//8;inside=x-1<=tx<x+width and y-1<=ty<y+height
   assert memory[0x7942]==int(inside) and memory[0x9B16]==int(inside)
   flags=(0x42 if ty==y-1 else compare_flags(ty-y,height)) if inside else 0x44
   assert (r[H]*256+r[L],r[D]*256+r[E],r[B],r[C],r[A],r[F],r[SP])==((ty<<8)|tx,(y<<8)|x,height,width,int(inside),flags,0x7FFC)
   assert memory[0x7FFC:0x7FFE]==[dec_flags(3,0),2] and r[8:12]==initial[8:12] and r[16:24]==initial[16:24];rectangle_cases+=1
 # Проверка полного нормального callback с настоящей заливкой, банковым C677 и независимой композицией bitmap.
 for q in range(8):
  count=max(q-1,0)
  for x,y,width,height in ((1,1,10,10),(4,4,16,12),(10,7,20,16),(23,15,8,8)):
   for pointer in ((0,0),(8*x,8*y),(8*(x-1),8*(y-1)),(255,191)):
    for mode in (0,1):
     memory,sim,trace=fixture(q,(x,y,width,height),pointer);r=sim.registers
     # Настройка окна исходным SetupInsetTextWindow, геометрия не подставляется в его операнды вручную.
     r[B],r[C],r[D],r[E]=y,x,height,width;sim.run(start=0xC233,stop=0x3FFF);memory[0x99B4]=mode
     if count:
      # Подготовка ресурсов тем же банковым входом, который вызывает DrawItem20.
      memory.out7ffd(0x11);memory[0x6306]=0x11;put(memory,0x7FFE,[255,63]);sim.registers[:]=initial;r[A]=count;sim.run(start=0xC781,stop=0x3FFF)
      memory.out7ffd(0x10);memory[0x6306]=0x10
     bank1=memory.banks[1];assigned=[bank1[a-0xC000]|(bank1[a-0xC000+1]<<8) for a in RESOURCES];cursors=[bank1[a-0xC000]|(bank1[a-0xC000+1]<<8) for a in CURSORS]
     expected=bytearray(baseline)
     for row in range(8*(height-3)):
      address=bitmap_address(8*(y+2)+row,x+1)-0x4000;expected[address:address+width-2]=bytes([0 if mode else 255])*(width-2)
     expected,new_cursors,mask,last_resource,last_pointer,last_x,last_y,previous,remaining,_=reference_cluster(map_source,expected,count,x,y,assigned,cursors,bank1[0x777],paths)
     put(memory,0x7FFE,[255,63]);sim.registers[:]=initial;trace.writes.clear();update_step,own,full=start_update(memory,sim,0x7941)
     tx,ty=pointer[0]//8,pointer[1]//8;inside=x-1<=tx<x+width and y-1<=ty<y+height
     assert memory[0x4000:0x5B00]==list(expected),(q,x,y,pointer,mode)
     assert memory[0x7942]==int(inside) and memory[0x6306]==0x10 and memory.o7ffd==0x10
     assert [value for port,value in trace.writes if port==0x7FFD]==[0x11,0x10]
     assert [bank1[a-0xC000]|(bank1[a-0xC000+1]<<8) for a in CURSORS]==new_cursors and bank1[0x777]==mask and bank1[0x7B6]==count
     for _ in range(100000):
      if r[PC]==0x3FFF:break
      update_step()
     else:raise AssertionError('variant_update_return_limit')
     finish_update('normal_complete',sim,own,full)
     final=pointer_image(list(expected),station,*pointer) if inside else list(expected)
     assert memory[0x4000:0x5B00]==final and r[SP]==0x8000 and (r[A],r[F])==(int(inside),0 if inside else 0x44) and r[8:12]==initial[8:12] and r[18:24]==initial[18:24]
     desired_x=(last_x+8*(x+4)+3)&255
     desired_de=(0xCD00|desired_x) if remaining&128 else last_resource+6*(desired_x&7)+5
     assert (r[H]*256+r[L],r[D]*256+r[E],r[B],r[C])==(last_pointer+2,desired_de,8*(y+4)+6,8*(x+4)+3)
     assert memory[0x9B16]==0 and memory[0x6548]==(0 if inside else 1)
     normal+=1;port_writes+=len(trace.writes)
 # Проверка отказов и совпадений до границы рисователя, со всеми F и R.
 panel_gate=check_panel_gate(station,banks,initial);missing_panel_cases=panel_gate['absent']
 panel_draw=check_panel_draw(station,banks,initial)
 delayed_rebuilds=halt_wakeups=0
 # Проверка отложенного перестроения через реальные BeginScreenUpdate, DrawItem20 и EndScreenUpdate.
 for q in range(8):
  count=max(q-1,0)
  for rectangle in ((1,1,10,10),(23,15,8,8),(1,1,3,6)):
   for flags in (0,0xE1):
    for mode in (0,1):
     memory,sim,trace=fixture(q,rectangle,(255,191));r=sim.registers;memory[0x78D7]=1;memory[0x9E78]=0;memory[0x99B4]=mode
     put(memory,0xF0FD+20*16+4,[flags,0]);put(memory,0x8500,bytes([0x80,0xFF])*128)
     put(memory,0xE399,b'\nA\n'+bytes([10])*1021)
     r[PC]=0x78D6;wakeups=0;seed=(delayed_rebuilds*73+19)&255;r[15]=seed
     refresh_own=FrameRefreshTrace(refresh_rows,seed);refresh_stepped=FrameRefreshTrace([],seed)
     def refresh_step():
      pc=r[PC];own=0x78BD<=pc<0x78D6
      refresh_stepped.instructions=by_bank['Map' if pc>=0xC000 and memory.o7ffd&7==1 else 'Station']
      refresh_stepped.before(memory,pc,r[15])
      if own:refresh_own.before(memory,pc,r[15])
      sim.run();refresh_stepped.after(r[15])
      if own:refresh_own.after(r[15])
     for step in range(300000):
      if r[PC]==0xA496:break
      if r[PC]==0xC089 and memory.o7ffd&7==0:
       # Только явное пробуждение настоящего HALT, ISR и аппаратные прерывания не исполняются.
       assert memory[r[PC]]==0x76;r[PC]+=1;wakeups+=1
      else:refresh_step()
     else:raise AssertionError('Отложенное перестроение не достигло EndScreenUpdate')
     before_end=list(memory[0x4000:0x5B00]);before_regs=list(r)
     assert wakeups==1 and memory[0x78D7]==0 and memory[0x78DC]==1 and memory[0x6306]==0x18 and memory.o7ffd==0x18
     assert memory.banks[7][:6912]==list(baseline) and memory[0xF3DE:0xF3E2]==[0x8C,0x78,1,1]
     assert memory[0x9A89:0x9A8B]==([0xD6,0x78] if rectangle[2]>=4 else [0x58,0x9A]) and memory[0xF0FD+20*16+4]==flags
     bank1=memory.banks[1]
     for index,operand in enumerate(RESOURCES):
      resource=bank1[operand-0xC000]|(bank1[operand-0xC000+1]<<8)
      assert resource==(0 if index>=count else 0xCD93 if index==0 else 0xCD03),(q,index,resource)
     for _ in range(100000):
      if r[PC]==0x3FFF:break
      refresh_step()
     else:raise AssertionError('variant_refresh_end_limit')
     refresh_stepped.finish(r[15]);assert refresh_own.steps==10 and refresh_own.m1==11
     refresh_own_costs.add(refresh_own.m1);refresh_stepped_costs.add(refresh_stepped.m1)
     assert memory[0x4000:0x5B00]==pointer_image(before_end,station,255,191)
     assert memory.banks[7][:6912]==list(baseline) and memory[0x6306]==0x10 and memory.o7ffd==0x10 and memory[0x9B16]==0
     assert r[2:8]==before_regs[2:8] and r[A]==0x10 and r[F]==before_regs[F] and r[8:12]==before_regs[8:12] and r[10:12]==initial[10:12] and r[SP]==0x8000, (q,rectangle,flags,mode,list(r),before_regs)
     pages=[value for port,value in trace.writes if port==0x7FFD]
     assert pages==([0x17,0x18,0x19,0x18,0x10] if count else [0x17,0x18,0x10]),pages
     delayed_rebuilds+=1;halt_wakeups+=wakeups
 report=dict(passed=True,update_own_M1={key:sorted(value) for key,value in update_own_costs.items()},update_real_instruction_M1_ranges={key:[min(value),max(value)] for key,value in update_full_costs.items()},update_initial_R_values=len(update_seeds),update_every_executed_opcode_prefix_and_R_checked=True,update_mutable_immediates_checked_per_step=False,update_full_49152_pointer_R_checked=False,refresh_active=refresh_active,refresh_own_M1=sorted(refresh_own_costs),refresh_stepped_M1_range=[min(refresh_stepped_costs),max(refresh_stepped_costs)],refresh_bank_aware_R_excluding_HALT_and_IRQ=True,refresh_full_native_R_verified=False,cadence_and_last_draw_cases=cadence,deferred_active_item_cases=deferred,pointer_pixel_cases=rectangle_cases,
  whole_normal_callback_cases=normal,panel_absence_cases=missing_panel_cases,panel_gate=panel_gate,panel_draw=panel_draw,port_writes=port_writes,real_bank_1_cluster_calls=True,all_variant_count_codes=True,
  method='original_periodic_callback_real_callees_paging_and_independent_fill_cluster_pointer_bitmap_composition',
  delayed_rebuild_branch_executed=True,delayed_rebuild_cases=delayed_rebuilds,explicit_halt_wakeups=halt_wakeups,delayed_rebuild_pixel_check="callee_integration_and_independent_final_pointer_and_shadow_snapshot",fixture_list_uses_F3DE=True,glyph_code_preserved_when_list_installed=True,pointer_owner_code=0,irq_executed=False,native_execution=False,assembly_executed=False,full_game_loop_proved=False)
 (ROOT/'Tools/Disasm/Reports/PeriodicVariantsVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
