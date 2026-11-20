"""Редактирование установок, настоящий скан матрицы и явно отдельная модель задержек клавиатуры."""
import collections,json
from ProbeShipPreviewCallbacks import Fixture,Trace,ROOT,make_context,put
from CheckEnvironmentRows import reference as printed_rows
from CheckScrollBodyClear import rectangle
from CheckScreenUpdate import pointer_image
from skoolkit.simutils import PC,SP
from CheckActionParameterActivation import RecordedBanks
from ReferenceControlsPointRespawn import refresh


class Keys(Trace):
 def __init__(self,simulator):super().__init__(simulator);self.pressed=None
 def read_port(self,registers,port,offset=0):
  if port&255==0xFE:
   return (255^self.pressed[1]) if self.pressed and port>>8==self.pressed[0] else 255
  return super().read_port(registers,port,offset)


def check_hover_proxies():
 from skoolkit.simutils import R,I,IM,IFF
 station,_,base=make_context();cases=0;paths=collections.Counter();profiles=collections.defaultdict(set)
 for game,wrapper,helper,draw,key,hover,column,offset in (
  (False,0x6AE9,0x6B8E,0x6BA5,41,0x6B95,66,0xD95),
  (True,0x7599,0x7620,0x7637,42,0x7627,110,0x1845)):
  expected_jp=bytes([0xC3,helper&255,helper>>8]);assert station[offset:offset+3]==expected_jp
  for seed in range(256):
   profile=seed%36;previous=(255,0,2)[profile%3];y=(0,11,15,35,80,191)[(profile//3)%6];last=bool(profile//18);page=(0x10,0x18)[seed&1];outcomes=[]
   for entry in (helper,wrapper):
    f=Fixture(base,page=page);m=f.memory;r=f.sim.registers;p=0xF0FD+16*key
    put(m,draw+1,(key,0));put(m,p,(0,0,20 if game else 12,5,6,m[p+5]));m[hover]=previous
    put(m,0x9CA6,(0xDE,0xF3));put(m,0xF3DE,(*draw.to_bytes(2,'little'),1,1) if last else (0,0x5F,1,1))
    put(m,0x5F00,(0x21,key,0,0xC9));m[0x9B16]=0;m[0x9A82]=0xA7;put(m,0x6307,(50,y))
    for a,v in ((0xAEB3,156 if game else 92),(0xAEAB,29),(0xAEBB,3),(0xAEBF,0),(0xAEC7,3),(0xAECB,0),(0xBD26,0),(0xBD73,column)):m[a]=v
    r[0]=1;r[1]=seed;r[6:8]=list(draw.to_bytes(2,'big'));r[4:6]=[0,key];r[8:10]=list(p.to_bytes(2,'big'))
    r[R]=seed;r[I]=seed^0xA5;r[IM]=seed%3;r[IFF]=seed&1;system=(r[I],r[IM],r[IFF]);r[PC]=entry
    # Проверка единственного JP до общего помощника без записи RAM и нового CPU-возврата.
    if entry==wrapper:
     before=r.copy();memory_before=[bytes(v) for v in m.banks];assert bytes(m[entry:entry+3])==expected_jp
     f.sim.run();wanted=before.copy();wanted[PC]=helper;wanted[R]=(seed&128)|((seed+1)&127)
     assert all(r[i]==wanted[i] for i in range(len(r)) if i!=25)
     assert [bytes(v) for v in m.banks]==memory_before and not f.trace.writes
    # Проверка полной эквивалентности реального хвоста, прерывания не доставляются.
    f.run(helper);assert f.wakes==0 and (r[I],r[IM],r[IFF])==system
    outcomes.append((r.copy(),[bytes(v) for v in m.banks],list(f.trace.writes),m.o7ffd))
   direct,wrapped=outcomes;rd,rw=direct[0],wrapped[0]
   assert all(rd[i]==rw[i] for i in range(len(rd)) if i not in (R,25))
   assert rw[R]==(rd[R]&128)|((rd[R]+1)&127) and rw[25]-rd[25]==10
   assert direct[1:]==wrapped[1:]
   kind='update' if not rd[1]&0x40 else 'no_update';paths[kind]+=1;profiles[str(game)].add(profile);cases+=1
 assert all(len(v)==36 for v in profiles.values())
 report=dict(passed=True,paired_cases=cases,executed_calls=cases*2,cases_by_path=dict(paths),
  original_JP_bytes_checked=True,JP_adds_one_M1_and_10_T=True,JP_has_no_RAM_or_port_writes=True,
  all_initial_R_and_F_per_wrapper=True,all_36_profiles_per_wrapper=True,
  full_cartesian_product_of_R_and_profiles_checked=False,all_final_registers_compared=True,
  all_eight_RAM_banks_pages_and_ports_compared=True,varied_I_IM_IFF_preserved=True,
  helper_algorithm_independently_predicted=False,interrupt_delivery_executed=False,
  assembly_executed=False,native_execution=False)
 (ROOT/'Tools/Disasm/Reports/SettingsHoverProxyVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


def main():
 station,_,base=make_context();counts=collections.Counter();flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'));rows=next(g['instructions'] for g in flow if g['name']=='Station')
 key_delay=next(i['address'] for i in rows if 0xA116<=i['address']<0xA163 and i['operation']=='HALT')
 modes={False:(0x6AEC,0x6B2C,0x6B84,0x6BA5,41,0x6B23,0x6B95,0x9728,0x99AE,13,66,12),
  True:(0x759C,0x75DC,0x7616,0x7637,42,0x75D3,0x7627,0x9736,0x99C8,43,110,26)}
 # Проверка внутреннего SelectValue при TopRow.L=FF до любых PUSH, обоих обработчиков и всех пар F/TopRow.H.
 for game in (False,True):
  start,select,redraw,draw,key,top,hover,values,records,length,column,limit=modes[game]
  f=Fixture(base,memory_type=RecordedBanks);m=f.memory;s0=f.sim;r=s0.registers;f.trace.writes.clear();m[top]=255
  for flags in range(256):
   for high in range(256):
    m[top+1]=high;m[hover]=flags^high;r[:]=f.initial;r[0]=flags^high;r[1]=flags
    r[14]=flags^high;r[15]=flags;r[26]=high&1;r[27]=high%3;before=r.copy()
    m.writes=[];m.recording=True;s0.run(start=select,stop=0x3FFF);m.recording=False
    assert r[:2]==[0,0x50|(flags&1)]
    assert all(r[i]==before[i] for i in (*range(2,12),14,*range(16,24),26,27))
    assert r[SP]==0x8000 and r[15]==refresh(before[15],3) and not m.writes and not f.trace.writes
    counts['select_ff_guard']+=1
 def prepare(game,selector=1,index=0,page=0x10):
  start,select,redraw,draw,key,top,hover,values,records,length,column,limit=modes[game]
  f=Fixture(base,page=page);f.trace=Keys(f.sim);f.sim.set_tracer(f.trace);m=f.memory;r=f.sim.registers;p=0xF0FD+16*key
  put(m,draw+1,(key,0));put(m,p,(0,0,20 if game else 12,5,6,m[p+5]));put(m,top,(max(0,index-2),0));m[hover]=index-max(0,index-2)
  put(m,0x9CA6,(0xDE,0xF3));put(m,0xF3DE,(*draw.to_bytes(2,'little'),1,1));m[0xCA20]=6;m[0x9E78]=0;m[0x99B2]=0x80;m[0x9B62]=0x80;m[0x9B16]=0;m[0x9A82]=0xA7;put(m,0x6307,(50,80))
  for a,v in ((0xAEB3,156 if game else 92),(0xAEAB,29),(0xAEBB,3),(0xAEBF,0),(0xAEC7,3),(0xAECB,0),(0xBD26,0),(0xBD73,column)):m[a]=v
  put(m,0xAED5,(0x68,0x48,0x26));r[0]=selector;r[6:8]=list(draw.to_bytes(2,'big'));r[4:6]=[0,key];r[8:10]=list(p.to_bytes(2,'big'))
  return f
 def run(f,start,keys=(),observer=None):
  m=f.memory;s=f.sim;r=s.registers;r[PC]=start;read=0;released=0
  for _ in range(1200000):
   pc=r[PC]
   if pc==0x3FFF:break
   if pc==0xA116:
    assert read<len(keys),('unexpected_key_wait',keys,read);code=keys[read];read+=1;pair=0x96AC+2*(code-0x1D);f.trace.pressed=tuple(m[pair:pair+2]);assert f.trace.pressed[0]!=0
    # Проверка FSettingsWaitFrame под возвратом ReadMatrixKey, указатель переживает каждое повторное ожидание.
    assert r[SP]==0x7FFA and m[r[SP]+4:r[SP]+6]==[255,63]
    values=modes[start==0x759C][7];assert m[r[SP]+2]+256*m[r[SP]+3]==values+r[2]*256+r[3]
    counts['wait_frame_words_checked']+=1
   if pc in (0x6B57,0x7606):
    # Проверка трёх слов FSettingsEditFrame непосредственно перед промежуточным CALL рисователя.
    assert r[SP]==0x7FFA and m[r[SP]:r[SP]+2]==[r[3],r[2]] and m[r[SP]+2:r[SP]+4]==[r[7],r[6]] and m[r[SP]+4:r[SP]+6]==[255,63]
    counts['edit_frame_words_checked']+=1
   if observer:observer(f,pc)
   if pc==key_delay:
    # Модель явно освобождает только HALT задержки ввода, IRQ и время этих десяти пробуждений не утверждаются.
    r[PC]+=1;released+=1
   elif m[pc]==0x76:f.wake(pc)
   else:s.run()
  else:raise AssertionError(('settings_action_limit',hex(start),hex(r[PC])))
  assert r[SP]==0x8000 and r[26]==1 and read==len(keys) and released==10*read
  counts['keyboard_calls_real_matrix_scan']+=read;counts['keyboard_halts_explicitly_released_without_irq']+=released
  return read
 def parsed(memory,values,records,length):
  old=bytes(memory[records:records+2*length]);result=bytearray(old);number=0
  for index in range(length):
   code=memory[values+index]
   if code==0:break
   number+=1;kind=old[2*index]
   if kind==127 or kind>=130:
    address=0x96AC+((2*((code-29)&255))&255);result[2*index:2*index+2]=bytes(memory[address:address+2])
   elif kind in (128,129) and code in (ord('N'),ord('Y')):result[2*index]=128 if code==ord('N') else 129
   else:result[2*index]=(code-48)&255
  return bytes(result),number
 # Проверка закрытия с преобразованием всей подписи в FSettingWord и ранних Carry всех селекторов.
 for game in (False,True):
  start,select,redraw,draw,key,top,hover,values,records,length,column,limit=modes[game]
  for selector in range(256):
   if selector==1:continue
   f=prepare(game,selector);m=f.memory;r=f.sim.registers;put(m,0x6307,(50,3));before_values=bytes(m[values:values+length+1]);before_records=bytes(m[records:records+2*length]);list_before=bytes(m[0xF3DE:0xF5DE]);expected,number=parsed(m,values,records,length)
   run(f,start)
   if selector&128:
    assert r[0]==selector and r[1]==(selector&0xA8)|1 and bytes(m[records:records+2*length])==before_records and bytes(m[0xF3DE:0xF5DE])==list_before;counts['high_selector_returns']+=1
   else:
    moved=bytearray(list_before);moved[:128]=list_before[2:130];moved[:4]=list_before[:4]
    wanted=bytearray(moved);wanted[:128]=moved[2:130]
    assert bytes(m[0xF3DE:0xF5DE])==bytes(wanted) and bytes(m[records:records+2*length])==expected and m[0x9A82]==0,(game,selector,bytes(m[0xF3DE:0xF3E8]),bytes(wanted[:10]),bytes(m[records:records+2*length]),expected,m[0x9A82],r[:12])
    assert tuple(r[:8])==(0,0x54,(values+number)>>8,(values+number)&255,(records+2*number)>>8,(records+2*number)&255,draw>>8,draw&255);counts['close_and_parse_settings']+=1
   assert bytes(m[values:values+length+1])==before_values and f.wakes==0
  # Проверка охраны FF только младшего байта TopRow без запуска ввода или рисования.
  for high in range(256):
   f=prepare(game);m=f.memory;r=f.sim.registers;put(m,top,(255,high));before=bytes(m[values:values+length+1]);run(f,start)
   assert r[:2]==[0,0x50] and bytes(m[values:values+length+1])==before and f.wakes==0;counts['low_top_ff_guard']+=1
 # Проверка всей старой байтовой величины на ветвях Y/N, остановка до перерисовки.
 for game in (False,True):
  start,select,redraw,draw,key,top,hover,values,records,length,column,limit=modes[game]
  for index in range(1 if game else 4):
   for old in range(256):
    f=prepare(game,index=index);m=f.memory;s=f.sim;m[values+index]=old;before=bytes(m[values:values+length+1]);s.run(start=select,stop=redraw)
    expected=bytearray(before);expected[index]=ord('N') if old==ord('Y') else ord('Y');assert bytes(m[values:values+length+1])==bytes(expected);counts['all_old_toggle_bytes_before_redraw']+=1
 # Проверка полной байтовой суммы до чтения или изменения потенциально чужого элемента.
 for game in (False,True):
  start,select,redraw,draw,key,top,hover,values,records,length,column,limit=modes[game];operation='AND A' if game else 'CP #04'
  stop=next(i['address'] for i in rows if select<i['address']<redraw and i['operation']==operation)
  f=prepare(game);m=f.memory;s=f.sim
  for first in range(255):
   for second in range(256):
    put(m,top,(first,0xA5));m[hover]=second;put(m,0x7FFE,(255,63));s.registers[:]=f.initial;s.run(start=select,stop=stop);r=s.registers;index=(first+second)&255
    assert r[0]==r[3]==index and r[2]==0 and r[6]*256+r[7]==values+index;counts['byte_index_pairs_stopped_before_edit']+=1
 # Проверка полных переключений на обеих экранных страницах.
 for game in (False,True):
  start,select,redraw,draw,key,top,hover,values,records,length,column,limit=modes[game]
  for page in (0x10,0x18):
   for index in range(1 if game else 4):
    for old in (0,ord('N'),ord('Y'),255):
     f=prepare(game,index=index,page=page);m=f.memory;m[values+index]=old;run(f,start)
     assert m[values+index]==(ord('N') if old==ord('Y') else ord('Y')) and f.wakes==1 and m.o7ffd==m[0x6306]==0x10
     counts['full_toggle_actions']+=1;counts['caption_im2_wakes']+=f.wakes
 # Проверка всех реально закодированных клавиш для первой клавишной строки и крайних числовых ограничений.
 f=prepare(False);valid=[code for code in range(0x1E,0x5B) if f.memory[0x96AC+2*(code-0x1D)]!=0]
 for game in (False,True):
  start,select,redraw,draw,key,top,hover,values,records,length,column,limit=modes[game]
  cases=[(1 if game else 4,code) for code in valid]
  cases += [(index,code) for index in (26,) if game for code in (0x1E,0x1F,0x20,0x30,0x41,0x5A)]
  if not game:cases += [(index,code) for index in (5,6,7,8,9) for code in (0x1E,0x1F,0x20,0x30,0x41,0x5A)]+[(index,code) for index in (10,11) for code in range(0x30,0x38)]+[(12,0x30),(12,0x31)]
  for page in (0x10,0x18):
   for index,code in cases:
    f=prepare(game,index=index,page=page);m=f.memory;before=bytes(m[values:values+length+1]);sequence=[0x1D]
    if not game and index in (10,11):sequence.append(0x38)
    if not game and index==12:sequence.append(0x32)
    sequence.append(code);run(f,start,sequence)
    expected=bytearray(before);expected[index]=code;assert bytes(m[values:values+length+1])==bytes(expected) and f.wakes==2
    assert m.o7ffd==m[0x6306]==0x10 and m[hover]==255 and m[0x9B16]==0;counts['accepted_key_actions']+=1;counts['caption_im2_wakes']+=f.wakes
 # Проверка полного цикла прокрутки и независимого bitmap каждого принятого шага.
 for game in (False,True):
  start,select,redraw,draw,key,top,hover,values,records,length,column,limit=modes[game];width=156 if game else 92
  for page in (0x10,0x18):
   for direction in ('up','down'):
    for presses in (0,1,3):
     f=prepare(game,selector=0,page=page);m=f.memory;r=f.sim.registers;put(m,top,(1,0));m[hover]=255
     for a in (0x66EC,0x6585,0x66ED,0x658A):m[a]=0
     index=1;poll=0;steps=0;frame=list(m[0x4000:0x6000]);attributes=bytes(frame[6144:6912]);expected_screen=None
     def observe(f,pc):
      nonlocal index,poll,steps,frame,expected_screen
      if pc==0xA1D6:assert m[0xA235]+256*m[0xA236]==limit and m[0xA265]+256*m[0xA266]==(0x7648 if game else 0x6BB6)
      if pc==0xA20A:
       assert r[6]*256+r[7]==index;active=poll<presses;m[0x66ED]=int(active)
       if active:
        m[0x6308]=0 if direction=='up' else 191
        if direction=='up':index=max(0,index-1)
        elif index+2<limit:index+=1
       poll+=1
      if pc==0xA25C:
       assert bytes(m.banks[7][:6144])==bytes(frame[:6144]);cleared=bytearray(frame);rectangle(cleared,3,11,width,36);flat=list(m[0:65536]);flat[0x4000:0x6000]=list(cleared)
       expected=printed_rows(flat,index,width,29,labels=0xDF3C if game else 0xDECB,values=values);screen=expected[-1];frame=list(cleared);frame[:6912]=screen;expected_screen=bytes(screen);steps+=1
      if pc==0xA268:assert bytes(m[0x4000:0x5B00])==expected_screen
     run(f,start,observer=observe)
     assert m[top]+256*m[top+1]==index and r[6]*256+r[7]==index and r[:2]==[0,0x44] and m[0x6307:0x6309]==[50,80]
     assert bytes(m[0x4000:0x6000])==bytes(pointer_image(frame,station,50,80)) and bytes(m.banks[7][6144:6912])==attributes and poll==presses+1
     assert f.wakes==steps and m.o7ffd==m[0x6306]==0x10;counts['scroll_actions']+=1;counts['scroll_steps_and_real_im2']+=steps
 # Проверка нижнего края с геометрией сохранённой записи установок игры.
 start,select,redraw,draw,key,top,hover,values,records,length,column,limit=modes[True]
 labels=station[0x7F3C:0x80E4].removesuffix(b'\n').split(b'\r')
 assert labels[0]==b'' and len(labels)==44 and labels[29:]==[b' ']*15
 assert labels[27].decode('cp866')=='Передний и задний вид'
 assert labels[28].decode('cp866')=='Защита от косм.излучений'
 f=prepare(True,selector=0);m=f.memory;r=f.sim.registers;item=0xF0FD+16*key
 geometry=bytes(m[item+8:item+12]);assert geometry==bytes((5,2,17,12))
 put(m,item,geometry);put(m,top,(16,0));m[hover]=255
 for a in (0x66EC,0x6585,0x66ED,0x658A):m[a]=0
 def reenter():
  put(m,0x7FFE,(255,63));r[SP]=0x7FFE
 def select_input(selector):
  r[0]=selector;r[4:6]=[0,key];r[6:8]=list(draw.to_bytes(2,'big'));r[8:10]=list(item.to_bytes(2,'big'))
 m[0x9B16]=1;run(f,draw);m[0x9B16]=0
 assert (m[0xAEAB],m[0x7621])==(85,11),(m[0xAEAB],m[0x7621])
 reenter();select_input(0);poll=[];redraw_indices=[]
 def limit_observer(f,pc):
  if pc==0xA20A:
   poll.append(r[6]*256+r[7]);m[0x66ED]=int(len(poll)<=3);m[0x6308]=99
  if pc==0x7648:redraw_indices.append(r[6]*256+r[7])
 run(f,start,observer=limit_observer)
 assert poll==[16,17,17,17] and redraw_indices==[17] and bytes(m[top:top+2])==b'\x11\0'
 for y,expected in ((107,255),(99,9)):
  reenter();select_input(1);m[0x6308]=y;run(f,0x7599);assert m[hover]==expected,(y,m[hover])
 old_caption=bytes(m[values:values+length+1]);assert old_caption[26]!=ord('Z')
 reenter();select_input(1);run(f,start,(ord('Z'),))
 assert bytes(m[values:values+length+1])==old_caption[:26]+b'Z'+old_caption[27:]
 expected_records,_=parsed(m,values,records,length)
 reenter();select_input(0);m[0x6308]=19;run(f,start)
 assert bytes(m[records:records+2*length])==expected_records
 counts['game_default_geometry_last_row']=1
 # Проверка последней физической записи, общий парсер разделяет её два счётчика LANG.
 f=prepare(True,selector=0);m=f.memory;r=f.sim.registers
 assert bytes(m[0x9A1C:0x9A1E])==b'\0\0'
 r[2:6]=[*values.to_bytes(2,'big'),*records.to_bytes(2,'big')]
 run(f,0xA163)
 assert m[values+42]==ord('0')
 put(m,0x9A1C,(2,1));reenter();select_input(0);put(m,0x6307,(50,3))
 run(f,start)
 assert bytes(m[0x9A1C:0x9A1E])==b'\0\1' and m[values+42]==ord('0')
 counts['resource_group_reapplied_record_preserved']=1
 # Назначение свободной клавиши 4 строке «Набор скорости» штатным редактором.
 f=prepare(True,index=8);m=f.memory;r=f.sim.registers
 assert bytes(m[0x99D8:0x99DA])==b'\x7F\x01'
 run(f,start,(ord('4'),))
 assert m[values+8]==ord('4') and bytes(m[0x99D8:0x99DA])==b'\x7F\x01'
 reenter();select_input(0);put(m,0x6307,(50,3));run(f,start)
 assert bytes(m[0x99D8:0x99DA])==b'\xF7\x08'
 counts['speed_up_key_4_saved_on_close']=1
 # Проверка обязательного раннего Carry после настоящей перерисовки, значение и верхний индекс не редактируются.
 for game in (False,True):
  start,select,redraw,draw,key,top,hover,values,records,length,column,limit=modes[game]
  for page in (0x10,0x18):
   for selector in (0,1,2,127):
    f=prepare(game,selector,page=page);m=f.memory;r=f.sim.registers;before=bytes(m[values:values+length+1]);old_top=bytes(m[top:top+2]);put(m,0x5F00,(0x21,63,0,0xC9));put(m,0xF3DE,(*draw.to_bytes(2,'little'),0,0x5F,1,1));run(f,start)
    assert r[0]==selector and r[1]&1 and bytes(m[values:values+length+1])==before and bytes(m[top:top+2])==old_top and f.wakes==1
    counts['repaint_then_carry_returns']+=1;counts['caption_im2_wakes']+=f.wakes
 # Проверка JP-обёрток наведения сравнением с теми же настоящими помощниками, включая изменение XOR-полосы.
 for game,wrapper,helper in ((False,0x6AE9,0x6B8E),(True,0x7599,0x7620)):
  start,select,redraw,draw,key,top,hover,values,records,length,column,limit=modes[game]
  for previous in (255,0,2):
   for y in (0,11,15,35,80,191):
    for last in (False,True):
     outcomes=[]
     for entry in (helper,wrapper):
      f=prepare(game);m=f.memory;r=f.sim.registers;m[hover]=previous;m[0x6308]=y
      if not last:put(m,0x5F00,(0x21,key,0,0xC9));put(m,0xF3DE,(0,0x5F,1,1))
      run(f,entry);outcomes.append((list(r[:12]),list(r[16:24]),[bytes(b) for b in m.banks],list(f.trace.writes)))
     assert outcomes[0]==outcomes[1];counts['hover_proxy_equivalence']+=1
 # Проверка отключённого рисователя и чужого адреса с тем же ключом, прямой первый игровой вызов отличается от условного.
 for game in (False,True):
  start,select,redraw,draw,key,top,hover,values,records,length,column,limit=modes[game]
  for variant in ('disabled','alias'):
   for editing in (False,True):
    index=(1 if game else 4) if editing else 0;f=prepare(game,index=index);m=f.memory
    if variant=='disabled':m[draw]=0xC9
    else:put(m,0x5F00,(0x21,key,0,0xC9));put(m,0xF3DE,(0,0x5F,1,1))
    old=m[values+index];run(f,start,[0x1D,0x41] if editing else [])
    assert m[values+index]==(0x41 if editing else ord('N') if old==ord('Y') else ord('Y'))
    assert f.wakes==int(game and editing and variant=='alias') and m.o7ffd==0x10;counts['disabled_or_aliased_edit']+=1;counts['caption_im2_wakes']+=f.wakes
 report=dict(passed=True,cases_by_path=dict(counts),real_keyboard_matrix_and_lookup_executed=True,keyboard_delay_irq_and_time_not_modelled=True,
  caption_irq_real_and_music_disabled=True,all_256_old_toggle_bytes=True,all_physical_non_caps_keys=True,
  ink_paper_range_0_7_and_bright_range_0_1_checked=True,caps_shift_rejected=True,independent_full_scroll_bitmap_and_parsed_records=True,
  game_template_43_labels_but_scroll_last_index_26=True,game_default_geometry_last_top_row=17,
  game_default_geometry_last_selectable_row=26,repaint_physical_tail_shift_included=True,single_pressed_key_at_a_time=True,
  independent_whole_edit_redraw_bitmap=False,keyboard_delay_irq_executed=False,iff_remains_enabled_in_interactive_paths=True,
  select_ff_all_f_and_top_high_bytes=True,select_ff_exact_refresh_m1=3,
  select_ff_no_cpu_writes_or_out=True,select_ff_i_im_iff_preserved=True,select_ff_both_iff_without_irq=True,
  both_dynamic_stack_frames_verified=True,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/SettingsPanelActionsVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':
 import sys
 if '--hover-proxies-only' in sys.argv:check_hover_proxies()
 else:main()
