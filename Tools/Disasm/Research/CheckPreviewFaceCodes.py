"""Исходное накопление кодов одной грани DDFD с точными Carry, счётчиком и индексами."""
from pathlib import Path
import collections,json,random,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,H,L,B,C,D,E,SP,PC,R,I,IFF,IM,T
from PackedRefreshTrace import PackedRefreshTrace
from Analyze import payload
from CheckPreviewCoordinateMultiply import Memory
from CheckWorldSignature import logical_flags


def main():
 raw=payload(6);m=Memory([0]*65536);m[0xC000:0xC000+len(raw)]=raw;m[0x7FFE:0x8000]=[255,63];s=Simulator(m)
 initial=get_registers({'SP':0x7FFE,'HL':0x6000,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 cases=0;outcomes=collections.Counter()
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
 rows=[row for region in flow if region['name']=='D3D' for row in region['instructions'] if 0xDDFD<=row['address']<0xDE1C]
 trace=PackedRefreshTrace(rows,0);seeds=set();costs=collections.defaultdict(collections.Counter)
 def check(indices,codes,count):
  nonlocal cases
  total=0;visited=0;failed=False
  # Независимое накопление кодов по индексам, нуль завершает чтение до добавления в общий OR.
  for index in indices[:count or 256]:
   visited+=1;code=codes[(index+4)&255]
   if code==0:failed=True;break
   total|=code
  m.recording=False;m[0x6001:0x6101]=indices;m[0xC600:0xC700]=codes;s.registers[:]=initial;r=s.registers;r[B]=count
  seed=cases&255;r[PC],r[R]=0xDDFD,seed;seeds.add(seed);wanted=r.copy();expected=list(m)
  expected[0x7FFC],expected[0x7FFD]=0,0x60
  wanted[A],wanted[F],wanted[C]=0 if failed else total,0x45 if failed else logical_flags(total),total
  wanted[D],wanted[E]=(0x6001+visited)>>8,(0x6001+visited)&255
  wanted[9],wanted[SP],wanted[PC]=count,0x8000,0x3FFF
  m1=(9 if failed else 11)+10*visited;wanted[R]=(seed&128)|((seed+m1)&127)
  trace.initial_r=seed;trace.m1=trace.steps=0;trace.prefix_counts.clear();m.recording=True;m.writes=[]
  # Проверка фактически прочитанных индексов, включая ранний выход и 256 итераций при B=0.
  for _ in range(2600):
   if r[PC]==0x3FFF:break
   trace.before(m,r[PC],r[R]);s.run();trace.after(r[R])
  else:raise AssertionError(('Не завершён сбор кодов',count,visited))
  m.recording=False;trace.finish(r[R])
  assert trace.m1==m1 and trace.steps==m1-2
  assert all(r[index]==wanted[index] for index in range(len(r)) if index!=T)
  assert list(m)==expected
  costs['zero_code' if failed else 'completed'][m1]+=1
  answer=0 if failed else total;flags=0x45 if failed else logical_flags(total)
  assert (r[H]*256+r[L],r[D]*256+r[E],r[B],r[C],r[A],r[F],r[8]*256+r[9],r[SP])==(0x6000,0x6001+visited,count,total,answer,flags,0x2400+count,0x8000)
  assert r[10:12]==initial[10:12] and r[16:24]==initial[16:24]
  assert set(m.writes)=={(0x7FFC,0),(0x7FFD,0x60)} and len(m.writes)==2
  cases+=1;outcomes['zero_code' if failed else 'completed']+=1
 # Проверка всех индексных и кодовых байтов, включая оборачивание +4 в той же странице C6.
 for index in range(256):
  for code in range(256):
   codes=bytearray([0xF0]*256);codes[(index+4)&255]=code;check(bytes([index]*256),codes,1)
 # Проверка каждого счётчика и раннего нуля в каждой возможной позиции, B=0 означает 256.
 indices=bytes(range(256))
 for count in range(256):
  check(indices,bytes([0xF0]*256),count)
  for failed in range(count or 256):
   codes=bytearray([0xF0]*256);codes[(failed+4)&255]=0;check(indices,codes,count)
 rng=random.Random(0xDDFD)
 for _ in range(1024):check(bytes(rng.randrange(256) for i in range(256)),bytes(rng.randrange(256) for i in range(256)),rng.randrange(256))
 assert len(seeds)==256
 report=dict(passed=True,cases=cases,outcomes=dict(outcomes),all_index_and_code_bytes=True,all_counts_and_first_zero_positions=True,zero_count_reads_256=True,exact_registers_flags_and_two_stack_bytes=True,no_projection_buffer_writes=True,irq_executed=False,native_execution=False,assembly_executed=False,full_face_pass_not_executed=True)
 report.update(all_initial_R_values_across_fixtures=True,every_original_instruction_and_R_step_checked=True,
  all_registers_except_time_checked=True,full_logical_RAM_compared=True,
  M1_if_completed='11 + 10 * visited_indices',M1_if_zero_code='9 + 10 * visited_indices',
  commands_per_call='M1 - 2',M1_by_outcome={name:dict(min=min(values),max=max(values),distinct=len(values)) for name,values in costs.items()})
 (ROOT/'Tools/Disasm/Reports/PreviewFaceCodesVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
