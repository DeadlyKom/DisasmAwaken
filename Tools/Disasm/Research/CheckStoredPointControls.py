"""Исходные входы callback-обёрток списков и групп панелей, остановка до общего помощника."""
import json
from ProbeShipPreviewCallbacks import Fixture,ROOT,make_context,put
from StoredPointControlFacts import TARGETS as STORED_TARGETS
from ControlPanelGroupFacts import TARGETS as PANEL_TARGETS
TARGETS={**STORED_TARGETS,**PANEL_TARGETS}
from CheckPreviewFrame import FrameRefreshTrace
from skoolkit.simutils import PC,SP


def main():
 station,_,base=make_context()
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 rows=[row for region in flow if region['name']=='Station' for row in region['instructions']]
 cases=returns=0
 for entry,(callback,name) in TARGETS.items():
  own=[row for row in rows if entry<=row['address']<entry+10]
  assert len(own)==4
  for row in own:
   raw=bytes.fromhex(row['hex']);assert station[row['offset']:row['offset']+len(raw)]==raw
  for skip in (0,3):
   f=Fixture(base);m=f.memory;s=f.sim
   for seed in range(256):
    s.registers[:]=f.initial;r=s.registers
    r[0]=seed;r[1]=seed^0xA5;r[15]=seed;r[14]=seed^0x5A;r[26]=seed&1;r[27]=seed%3;r[PC]=entry+skip
    put(m,0x7FFC,(0xA5,0x5A));before=[bytes(b) for b in m.banks];wanted=r.copy()
    trace=FrameRefreshTrace(own,seed)
    # Проверка исходных инструкций до первого исполнения ActivateInterfaceCallback.
    while r[PC]!=0xCC21:
     trace.before(m,r[PC],r[15]);s.run();trace.after(r[15])
    expected_m1=3 if skip==0 else 2
    assert trace.m1==trace.steps==expected_m1
    wanted[6:8]=[callback>>8,callback&255];wanted[SP]=0x7FFC;wanted[PC]=0xCC21;wanted[15]=(seed&128)|((seed+expected_m1)&127)
    assert all(r[i]==value for i,value in enumerate(wanted) if i!=25)
    # Проверка единственной записи префикса, адрес продолжения после CALL лежит на исходном CPU-стеке.
    assert bytes(m[0x7FFC:0x7FFE])==(entry+9).to_bytes(2,'little')
    after=[bytes(b) for b in m.banks];expected=list(before);bank=bytearray(expected[5]);bank[0x3FFC:0x3FFE]=(entry+9).to_bytes(2,'little');expected[5]=bytes(bank)
    assert after==expected and not f.trace.writes
    cases+=1
   # Проверка собственного завершающего RET отдельно, общий помощник здесь не подменяется и не исполняется.
   for seed in range(256):
    s.registers[:]=f.initial;r=s.registers;r[15]=seed;r[PC]=entry+9;before=[bytes(b) for b in m.banks];wanted=r.copy()
    assert m[r[PC]]==0xC9
    s.run();wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(seed&128)|((seed+1)&127)
    assert all(r[i]==value for i,value in enumerate(wanted) if i!=25)
    assert [bytes(b) for b in m.banks]==before
    returns+=1
 report=dict(passed=True,adapters=len(TARGETS),prefix_cases=cases,return_cases=returns,all_initial_R=True,
  own_original_full_bytes_each_R_checked=True,prefix_M1_entry_action=[3,2],suffix_RET_M1=1,
  whole_own_M1_if_helper_returns_entry_action=[4,3],only_prefix_stack_return_word_written=True,
  actual_helper_executed=False,callback_operation_executed=False,irq_executed=False,native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/StoredPointControlsVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
