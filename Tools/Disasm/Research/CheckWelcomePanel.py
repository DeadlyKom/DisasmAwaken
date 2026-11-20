"""Приветственное окно, все размеры ключа и реальные банковые печататели."""
import collections,json
from ProbeShipPreviewCallbacks import Fixture,ROOT,make_context,put
from CheckWorldSignature import signature,logical_flags
from CheckCompactDecimal import digits
from skoolkit.simutils import SP,PC
from CheckPreviewFrame import FrameRefreshTrace


def main():
 station,map_source,base=make_context();counts=collections.Counter();keys={};prefixes=[];cursor=0x2722
 for _ in range(16):
  end=map_source.index(10,cursor);prefixes.append(map_source[cursor:end]);cursor=end+1
 # Поиск реальных ключей каждого значения L по независимой формуле, исходный каталог не подменяется.
 for variant in range(256):
  key=(0x4B38,0x4A00,variant);size=signature(*key)['size'];keys.setdefault(size,key)
 assert set(keys)==set(range(1,17))
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'));rows=next(g['instructions'] for g in flow if g['name']=='Station')
 direct={i['address']+3 for i in rows if 0x7955<=i['address']<0x79BD and i['operation'].startswith('CALL ')}
 own_rows=[row for row in rows if 0x7955<=row['address']<0x79BD]
 for row in own_rows:
  raw=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(raw)]==raw
 by_bank={}
 for region in flow:
  if region['name'] not in ('Station','Map'):continue
  by_bank[region['name']]={row['address']:bytes.fromhex(row['hex'])[:4 if bytes.fromhex(row['hex'])[:2] in (b'\xdd\xcb',b'\xfd\xcb') else 2 if bytes.fromhex(row['hex'])[0] in (0xCB,0xDD,0xED,0xFD) else 1] for row in region['instructions']}
 own_costs=set();tail_costs=set();tail_seeds=set();serial=0
 templates=[];p=0xCD82
 for _ in range(4):
  templates.append(p)
  while base[0][p-0xC000] not in (1,10):p+=1
  p+=1
 final=p
 def prepare(page,rect):
  f=Fixture(base,page=page);m=f.memory
  # Проверка оригинального кода B400, список размещается в исходной StationState.DrawList.
  assert bytes(m[0xB400:0xB408])==bytes(base[2][0x3400:0x3408])
  put(m,0x7956,(45,0));p=0xF0FD+16*45;put(m,p,(*rect,7,m[p+5]));put(m,0x9CA6,(0xDE,0xF3));put(m,0xF3DE,(0x55,0x79,1,1))
  nonlocal serial
  r=f.sim.registers;r[15]=(serial*73+19)&255;serial+=1
  f.own_trace=FrameRefreshTrace(own_rows,r[15]);f.own_trace.instructions[0x7955]=bytes((0x21,45,0))
  f.tail_trace=FrameRefreshTrace([],0);f.tail_started=False;original_step=f.sim.run
  def step():
   pc=r[PC];own=0x7955<=pc<0x79BD
   if pc==0x795B:
    assert not f.tail_started
    f.tail_started=True;f.tail_trace.initial_r=r[15];tail_seeds.add(r[15])
   if own:f.own_trace.before(m,pc,r[15])
   if f.tail_started:
    f.tail_trace.instructions=by_bank['Map' if pc>=0xC000 and m.o7ffd&7==1 else 'Station']
    f.tail_trace.before(m,pc,r[15])
   result=original_step()
   if own:f.own_trace.after(r[15])
   if f.tail_started:f.tail_trace.after(r[15])
   return result
  f.sim.run=step
  return f
 finals=[]
 # Проверка полного и ограниченного окна, двух экранных страниц и всех шестнадцати характеристик.
 for size,key in sorted(keys.items()):
  for page in (0x10,0x18):
   for rect in ((0,0,32,24),(0,0,12,8),(0,0,2,3)):
    f=prepare(page,rect);m=f.memory;r=f.sim.registers;put(m,0x983F,(*key[0].to_bytes(2,'little'),*key[1].to_bytes(2,'little'),key[2]));seen=[];buffer_prints=0;expected_name=prefixes[key[1]&15]+b'-'+digits((key[1]&0xF0)|((key[0]>>8)&15))+b'/'+digits(((key[0]>>8)&0xF0)|((key[1]>>8)&15))+b'-'+bytes([0x80+(key[1]>>12),10])
    previous=None;recent=collections.deque(maxlen=24);continuation=None
    def observe(f,pc):
     nonlocal buffer_prints,previous,continuation
     r=f.sim.registers;m=f.memory;sp=r[SP];ret=m[sp]+256*m[sp+1]
     recent.append((hex(pc),hex(sp),m.o7ffd,r[0],hex(r[6]*256+r[7]),hex(ret)))
     assert pc!=0x67E0,('unexpected_ship_list',list(recent))
     assert m.o7ffd in (0x10,0x11,0x18,0x19),('unexpected_bank',list(recent))
     assert pc>=0x6000 or pc==0x3FFF,('unexpected_external_code',list(recent))
     if pc in (0x7966,0x7976,0x79AA):
      # Проверка исходной вершины перед созданием FWelcomeTextFrame через PUSH HL.
      assert sp==0x7FFE;continuation=r[6]*256+r[7]
     caller=previous;previous=pc
     if caller is None or caller+3 not in direct or ret!=caller+3:return
     if caller in (0x7967,0x796F,0x7980,0x7983,0x7989,0x799E,0x79A3,0x79AB,0x79B5):
      # Проверка двух физических слов FWelcomeTextFrame под возвратом вложенного CALL.
      assert sp==0x7FFA and m[sp+2]+256*m[sp+3]==continuation and m[sp+4:sp+6]==[255,63]
      counts['physical_continuation_frames']+=1
     hl=r[6]*256+r[7];de=r[4]*256+r[5]
     if pc==0xBD08:
      seen.append(('text',hl))
      if hl==0x630B:
       assert bytes(m[hl:hl+len(expected_name)])==expected_name;buffer_prints+=1
     elif pc==0xA464:seen.append(('current',))
     elif pc==0xA37A:seen.append(('lf',hl,r[0]))
     elif pc==0xE6AB:seen.append(('name',hl,de))
     elif pc==0xC8C9:seen.append(('variant',hl,de,r[0]))
     elif pc==0xBCAB:seen.append(('number',r[2]*256+r[3]))
    try:f.run(0x7955,observe)
    except AssertionError as error:raise AssertionError((size,key,page,rect,seen[-12:],f.trace.writes[-12:],m[0x6306],r[SP],bytes(m[0x7FE0:0x8000]).hex())) from error
    f.tail_trace.finish(r[15]);own_costs.add(f.own_trace.m1);tail_costs.add(f.tail_trace.m1)
    # Ожидаемая последовательность шаблонных фрагментов сохраняет продолжения через PUSH HL.
    text_calls=[v for v in seen if v[0]=='text'];assert text_calls[0]==('text',templates[0]) and buffer_prints==1
    assert [v for v in seen if v[0]!='text']==[('current',),('lf',0xCCF3,size-1),('name',key[0],key[1]),('variant',key[0],key[1],key[2]),('current',),('number',5*size)],seen
    assert len(text_calls)==5 and m[0xBD26]==1 and m.o7ffd==m[0x6306]==page and f.wakes==1,(seen,m[0xBD26],m.o7ffd,m[0x6306],f.wakes)
    result=signature(*key)
    assert r[4:6]==[result['region'],result['minor']] and r[16:18]==[page,logical_flags(page)]
    assert r[18:24]==[f.initial[2],f.initial[3],(key[1]&0xFFF0)>>8,key[1]&0xF0,(key[0]&0xF0FF)>>8,key[0]&255]
    assert r[8:12]==f.initial[8:12] and r[14]==f.initial[14] and r[26:28]==f.initial[26:28]
    if rect==(0,0,32,24):
     assert text_calls==[('text',templates[0]),('text',templates[1]),('text',0x630B),('text',templates[2]),('text',templates[3])],text_calls
     assert r[6]*256+r[7]==final and r[:2]==[10,0x4A] and r[2:4]==[0,10]
     counts['full_template_and_number']+=1
    else:counts['limited_windows_continue_after_text_refusal']+=1
    finals.append(dict(size=size,page=page,rectangle=rect,hl=r[6]*256+r[7],bc=r[2]*256+r[3],af=r[0]*256+r[1]));counts['real_caption_im2']+=f.wakes
 # Проверка отключённой обёртки для всех F, ни шаблон, ни расчёт ключа не исполняются.
 f=prepare(0x10,(0,0,32,24));m=f.memory;s=f.sim;m[0x7955]=0xC9;before=[bytes(b) for b in m.banks]
 for flags in range(256):
  s.registers[:]=f.initial;r=s.registers;r[1]=flags;r[15]=flags;r[14]=flags^0xA5;r[26]=flags&1;r[27]=flags%3;r[PC]=0x7955;wanted=r.copy()
  f.own_trace.instructions[0x7955]=bytes((0xC9,));f.own_trace.m1=f.own_trace.steps=0;s.run()
  wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(flags&128)|((flags+1)&127)
  assert f.own_trace.m1==f.own_trace.steps==1 and all(r[index]==value for index,value in enumerate(wanted) if index!=25)
  assert r[:12]==[f.initial[0],flags,*f.initial[2:12]] and r[16:24]==f.initial[16:24] and r[SP]==0x8000
  counts['disabled_all_flags']+=1
 assert [bytes(b) for b in m.banks]==before
 report=dict(passed=True,cases_by_path=dict(counts),all_key_sizes=sorted(keys),template_segments=templates,template_end=final,
  real_bank_and_text_calls=True,independent_name_and_signature_reference=True,independent_whole_bitmap=False,
  own_original_instructions=len(own_rows),own_original_and_prepared_entry_bytes_checked=True,own_active_M1=sorted(own_costs),
  tail_after_caption_M1_range=[min(tail_costs),max(tail_costs)],tail_initial_R_values=len(tail_seeds),
  tail_every_banked_opcode_prefix_and_R_checked=True,whole_caption_R_verified=False,
  disabled_all_R_and_registers_except_time_checked=True,disabled_RET_M1=1,
  original_im2_only_at_caption_halt=True,music_disabled=True,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/WelcomePanelVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
