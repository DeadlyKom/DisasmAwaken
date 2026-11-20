"""Активация кнопок и немедленное физическое продолжение в выборе режима."""
import collections,json
from ProbeShipPreviewCallbacks import Fixture,ROOT,make_context,payload,put
from skoolkit.simutils import SP,PC
from CheckPreviewFrame import FrameRefreshTrace

ENTRIES=((0x7A1B,28,0x7A55,0x7A24,'ship_sale'),(0x7A5B,29,0x7A82,0x7A64,'ship_buy'),
 (0x7B11,37,0x7B25,0x7B1A,'equipment_buy'),(0x7B2B,36,0x7B40,0x7B34,'equipment_sale'))


def main():
 station,_,base=make_context();raw=payload(6);base[4][:len(raw)]=list(raw);counts=collections.Counter()
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 rows=[row for region in flow if region['name']=='Station' for row in region['instructions']]
 own_rows={entry:[row for row in rows if entry<=row['address']<target] for entry,_,_,target,_ in ENTRIES}
 for group in own_rows.values():
  assert len(group)==3
  for row in group:
   code=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(code)]==code
 own_costs=collections.defaultdict(set);stack_max=0
 def execute(entry,selector,event,owned=0):
  nonlocal stack_max
  wrapper,key,draw,target,kind=entry;outputs=[];refresh_results=[];stack_lows=[]
  for path in ('wrapper','bind','direct'):
   f=Fixture(base);m=f.memory;r=f.sim.registers
   for address,index in ((0x7A56,28),(0x7A83,29),(0x7B26,37),(0x7B41,36)):put(m,address,index.to_bytes(2,'little'))
   for index,x in ((28,1),(29,12),(37,1),(36,12)):
    p=0xF0FD+16*index;put(m,p,(x,1,9,4,1 if index==key else 0x26,m[p+5]))
   put(m,0xAED5,(0x68,0x48,0x26));put(m,0xF3DE,draw.to_bytes(2,'little')+bytes((1,1)))
   m[0xCA20]=6;m[0x9E78]=0;m[0x9839]=event;put(m,0x9E8B,(0x58,0x9A));m[0x79DD]=m[0x71EC]=0x5A;m[0x68EB]=0xA5;m.banks[4][0x2146]=0xA7;m[0x6906]=0;m[0x9849]=owned
   r[0]=selector;r[4:6]=[0,key];p=0xF0FD+16*key;r[8:10]=[p>>8,p&255]
   r[15]=selector;own_trace=FrameRefreshTrace(own_rows[wrapper],selector);original_step=f.sim.run
   def step():
    own=wrapper<=r[PC]<target
    if own:own_trace.before(m,r[PC],r[15])
    result=original_step()
    if own:own_trace.after(r[15])
    return result
   f.sim.run=step;lowest=0x7FFE
   def observe(_,pc):
    nonlocal lowest
    # Проверка фактически достигнутого CPU-стека над концом перенесённого кода, адрес стека не меняется.
    assert 0x7F8C<=r[SP]<=0x8000
    lowest=min(lowest,r[SP])
   if path=='direct':
    r[6:8]=[target>>8,target&255];f.run(0xCC21,observe);r[SP]=0x7FFE;put(m,0x7FFE,(255,63));f.run(target,observe)
   else:
    f.run(wrapper+(3 if path=='bind' else 0),observe)
    expected_own=2 if path=='bind' else 3;assert own_trace.steps==own_trace.m1==expected_own;own_costs[path].add(expected_own)
   allowed=selector!=0 and event<128
   wanted=(int(owned!=255) if kind=='ship_sale' else int(kind=='equipment_sale')) if allowed else 0x5A
   assert m[0x79DD if kind.startswith('ship') else 0x71EC]==wanted,(kind,selector,event,owned,wanted)
   assert m[0xCCA4]+256*m[0xCCA5]==target and m[0x9E8B]+256*m[0x9E8C]==(target if selector else 0x9A58)
   if kind.startswith('ship'):
    assert m.banks[4][0x2146]==(0 if allowed else 0xA7) and m[0x68EB]==(1 if allowed else 0xA5)
   assert f.wakes==0
   banks=[bytes(b) for b in m.banks];context=[value for index,value in enumerate(r) if index not in (15,25)]
   outputs.append((context,banks,list(f.trace.writes)));refresh_results.append(r[15]);stack_lows.append(lowest)
  # Сравнение включает исходный код 7F00..7F8B, исключаются только реально занятые стеком байты.
  lowest=min(stack_lows);stack_max=max(stack_max,0x8000-lowest)
  for context,banks,ports in outputs:banks[5]=banks[5][:lowest-0x4000]
  assert outputs[0]==outputs[1]==outputs[2],(kind,selector,event,owned)
  for value,extra in zip(refresh_results,(3,2,0)):
   assert value==(refresh_results[2]&128)|((refresh_results[2]+extra)&127)
  counts[kind]+=1
 # Проверка каждого байта селектора, обеих ветвей Carry события и независимого результата режима.
 for entry in ENTRIES:
  for selector in range(256):
   for event in (0,128):execute(entry,selector,event)
 # Проверка возврата продажи к покупке при отсутствии собственного корабля.
 for selector in (1,2,127,128,255):
  for event in (0,128):execute(ENTRIES[0],selector,event,255)
 report=dict(passed=True,per_button=dict(counts),all_selector_bytes=True,event_bit7_guards_mode=True,
  actual_activation_and_mode_helpers=True,immediate_physical_continuations=True,independent_mode_and_callback_oracle=True,
  full_register_except_R_and_time_and_nonstack_memory_equivalence=True,own_original_bytes_and_each_R_checked=True,own_M1={key:sorted(value) for key,value in own_costs.items()},relative_R_to_direct_composition=[3,2,0],initial_R_values=256,fixture_stack_bytes_excluded_max=stack_max,exact_observed_stack_only_excluded=True,original_code_7F00_7F8B_compared=True,independent_bitmap=False,
  irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/TradeButtonActionsVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
