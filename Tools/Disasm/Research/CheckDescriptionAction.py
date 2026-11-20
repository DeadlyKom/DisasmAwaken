"""Развилки действия описания с реальным списком и подсчётом, выход к договору прокрутки.

Документация: ../../../Docs/DescriptionAction.md#фикстура-списка-и-сохранность-глифа
"""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import get_registers,A,F,H,L,D,E,PC,SP,R
from Analyze import payload
from CheckRowHighlight import make_context
from CheckScreenUpdate import put,PortTrace
from CheckTextPagination import reference
from CheckPreviewDescriptions import selected
from PackedRefreshTrace import PackedRefreshTrace


class OwnActionTrace:
 """Выборки только входа 6916, реальные помощники выполняются отдельно."""
 rows=None

 def __init__(self,row_count,top_row,initial_r):
  if self.rows is None:
   flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text(encoding='utf-8'))
   OwnActionTrace.rows=[row for region in flow if region['name']=='Station' for row in region['instructions'] if 0x6916<=row['address']<0x693D]
  self.trace=PackedRefreshTrace(self.rows,initial_r)
  # Настройка двух исходных изменяемых операндов по независимому расчёту и входному индексу.
  self.trace.instructions[0x692A]=bytes([0x21])+row_count.to_bytes(2,'little')
  self.trace.instructions[0x6932]=bytes([0x21])+top_row.to_bytes(2,'little')
  self.repaint=None;self.close_flags=None

 def before(self,m,pc,r):
  if pc==0x6919:self.repaint=(r[A],r[F])
  if pc==0x6920:self.close_flags=r[F]
  tracked=pc in self.trace.instructions
  if tracked:self.trace.before(m,pc,r[R])
  return tracked

 def after(self,r):
  self.trace.after(r[R])

 def verify(self,full_return):
  a,f=self.repaint
  expected=2 if f&1 else 5 if a==1 else 6 if self.close_flags&0x40 else 16 if full_return else 14
  # Проверка полной суммы собственных команд, без приписывания ей выборок помощников или IRQ.
  assert self.trace.m1==self.trace.steps==expected,(self.trace.m1,expected)
  return expected


def main():
 _,_,banks=make_context();raw=payload(6);banks[4][:len(raw)]=list(raw);initial=get_registers({'SP':0x7FFE,'HL':0x6945,'DE':27,'BC':0x36C9,'AF':0x5A5D,'IX':0xF2AD,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 cases=early=single=closed=scroll=0;own_costs={}
 # Проверка всех селекторов и обеих строк при настоящих списке, закрытии и счётчике D3D.
 for selector in range(256):
  for same_row in (False,True):
   m=SliceableMemory(banks=[b.copy() for b in banks],out7ffd=0x10);s=Simulator(m);trace=PortTrace(s);s.set_tracer(trace);s.registers[:]=initial;r=s.registers;r[A]=selector;r[PC]=0x6916
   put(m,0x6946,[27,0]);put(m,0x5F00,[0x21,63,0,0xC9]);put(m,0x9CA6,[0xDE,0xF3]);put(m,0xF3DE,[0,0x5F,0x45,0x69,1,1]+[0]*128);put(m,0xF2AD,[0,0,24,12,6,5]);put(m,0x8500,bytes([0x80,255])*128);put(m,0x8600,bytes(768));put(m,0x6307,[50,3 if same_row else 80]);m[0xAEC7]=3;m[0xAECB]=0;m[0xAEBB]=3;m[0x6306]=0x10
   m[0x9E78]=0;m[0xCA20]=6;m[0x9A82]=0xA7;m[0x6548]=1;m[0x9B16]=0;put(m,0x9A90,[0x58,0x9A]);put(m,0x9A8D,[255,255]);put(m,0x6933,[5,0xA5]);put(m,0x692B,[0x7E,0x5A]);put(m,0xA235,[0x91,0x82]);put(m,0xA265,[0x73,0x64]);m[0x6906]=0;m[0xAEAB]=80;m[0xAEB3]=168;m.banks[4][0x2146]=0;m.banks[4][0x2148]=0;put(m,0x7FFE,[255,63])
   # Проверка исходного кода глифа, искусственный список занимает штатную область F3DE банка 0.
   assert bytes(m[0xB400:0xB408])==bytes(banks[2][0x3400:0x3408])
   snapshot=bytearray(m[0:65536]);snapshot[0xC000:]=bytes(m.banks[4]);start=selected(snapshot,0,0);oracle=reference(0xA82D,list(snapshot[start:]),list(snapshot[0x8900:0x8A00]),0x3600,168,80,0,origin=(3,3));count=oracle[6]*256+oracle[7]
   r[R]=selector;own=OwnActionTrace(count,0xA505,r[R])
   for _ in range(150000):
    if r[PC] in (0xA1D6,0x3FFF):break
    tracked=own.before(m,r[PC],r)
    s.run()
    if tracked:own.after(r)
   else:raise AssertionError(('instruction_limit',selector,same_row,hex(r[PC])))
   if selector&128:
    assert r[PC]==0x3FFF and (r[A],r[F])==(selector,(selector&0xA8)|1) and m[0x9A82]==0xA7;early+=1
   elif selector==1:
    assert r[PC]==0x3FFF and r[A]==0 and r[F]==0x42;single+=1
   elif same_row:
    assert r[PC]==0x3FFF and m[0xF3DE:0xF3E2]==[0,0x5F,1,1] and m[0x9A82]==0 and r[D]*256+r[E]==27;closed+=1
   else:
    assert r[PC]==0xA1D6 and (r[A],r[H]*256+r[L],r[SP])==(8,0xA505,0x7FFC)
    assert m[0x692B:0x692D]==list(count.to_bytes(2,'little')) and m[0xA235:0xA237]==list(count.to_bytes(2,'little')) and m[0xA265:0xA267]==[0x52,0x69]
    assert trace.writes==[(0x7FFD,0x14),(0x7FFD,0x10)];scroll+=1
   assert m[0x6933:0x6935]==[5,0xA5]
   if r[PC]==0x3FFF:assert r[SP]==0x8000 and m[0x692B:0x692D]==[0x7E,0x5A] and m[0xA235:0xA237]==[0x91,0x82] and m[0xA265:0xA267]==[0x73,0x64]
   cost=own.verify(False);own_costs[cost]=own_costs.get(cost,0)+1;cases+=1
 assert own_costs=={2:256,5:2,6:127,14:127}
 report=dict(passed=True,dispatch_cases=cases,all_selector_bytes=True,early_bit7_cases=early,selector_one_returns=single,row_close_cases=closed,scroll_dispatch_cases=scroll,real_repaint_list_close_and_d3d_count=True,scroll_stopped_at_entry=True,child_scroll_report='ScrollWindowVerification.json',count_independently_calculated=True,fixture_list_uses_F3DE=True,glyph_code_B400_preserved_before_execution=True,irq_executed=False,native_execution=False,assembly_executed=False)
 report.update(own_M1_cases=own_costs,every_own_instruction_and_R_step_checked=True,all_initial_R_values=True,full_callee_M1_proved=False)
 (ROOT/'Tools/Disasm/Reports/DescriptionActionVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
