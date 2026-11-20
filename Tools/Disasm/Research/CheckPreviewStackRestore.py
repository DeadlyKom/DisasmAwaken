"""Все значения сохранённого CPU-SP, одно настоящее LD SP без исполнения следующей очереди."""
import json
from ProbePreviewPolygon import context,ROOT
from skoolkit.simutils import PC
from Analyze import payload


def main():
 m,s,initial=context()
 assert payload(6)[0x2EEE:0x2EF1]==bytes((0x31,0,0))
 seeds=set()
 for value in range(65536):
  m.recording=False;m[0xEEEF:0xEEF1]=[value&255,value>>8];s.registers[:]=initial;r=s.registers;r[PC]=0xEEEE;m.recording=True;m.writes=[]
  seed=value&255;r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;r[12]=(value*257+0x1357)&65535;before=r.copy();seeds.add(seed)
  # Проверка восстановления произвольного слова SP без чтения старого стека и изменения остальных регистров.
  s.run();assert r[PC]==0xEEF1 and r[12]==value and r[:12]==initial[:12] and r[16:24]==initial[16:24] and not m.writes
  assert bytes(m[0xEEEE:0xEEF1])==bytes((0x31,value&255,value>>8))
  wanted=before.copy();wanted[12]=value;wanted[PC]=0xEEF1;wanted[15]=(seed&128)|((seed+1)&127)
  assert all(r[index]==wanted[index] for index in range(len(r)) if index!=25)
 report=dict(passed=True,cases=65536,all_saved_sp_words=True,all_main_alternate_index_context_preserved=True,no_memory_writes=True,real_ld_sp_executed=True,
  next_queue_not_executed=True,irq_executed=False,native_execution=False,assembly_executed=False)
 assert seeds==set(range(256))
 report.update(all_registers_except_T_checked=True,all_initial_R_values=True,own_commands=1,own_M1=1,
  original_opcode_and_input_saved_SP_bytes_checked=True,varied_initial_SP_ignored=True,
  R_bit7_and_varied_I_IM_IFF_preserved=True,contract_boundary_is_next_queue_entry=True)
 (ROOT/'Tools/Disasm/Reports/PreviewStackRestoreVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
