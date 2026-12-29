"""Полный договор Q/A, активный нуль портов, приоритет, флаги, R и точная запись задержки.

Документация: ../../../Docs/FinalSpeedKeys.md
"""
import collections,json
from Analyze import payload
from CheckFinal import ROOT
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers
from PackedRefreshTrace import PackedRefreshTrace
from CheckWorldSignature import logical_flags
from CheckGlyphRenderer import compare_flags
from PreviewEdgeRasterOracle import column_context


class Memory(bytearray):
 recording=False
 def __setitem__(self,key,value):
  if self.recording:self.writes.append((key,value))
  super().__setitem__(key,value)


class Keyboard:
 def read_port(self,registers,port):
  self.reads.append(port)
  assert port in (0xFBFE,0xFDFE)
  return self.q if port==0xFBFE else self.a


def delay_loop(raw):
    # Время от LD A,n до следующей установки A. Прерывания и задержки памяти отключены.
    from skoolkit.simutils import A, F, PC, R, T
    assert raw[0xD3:0x10B] == bytes.fromhex('3e 01') + bytes(50) + bytes.fromhex('3d c2 d5 60')
    memory = Memory(65536)
    memory[0x6000:0x6000+len(raw)] = raw
    cpu = Simulator(memory)
    ticks = []
    for value in range(256):
        memory[0x60D4] = value
        r = cpu.registers
        r[:] = get_registers({'PC': 0x60D3, 'R': value, 'F': value}, None, False)
        initial = r.copy()
        memory.writes = []
        memory.recording = True
        cpu.run(start=0x60D3, stop=0x610B)
        memory.recording = False
        count = value or 256
        # У последнего DEC A вход 1, выход 0. Перенос остаётся входным.
        expected = initial.copy()
        expected[A], expected[F], expected[PC] = 0, 0x42 | (value & 1), 0x610B
        expected[R] = (value & 128) | ((value+1+52*count) & 127)
        expected[T] += 7 + (50*4 + 4 + 10)*count
        assert list(r) == list(expected) and not memory.writes, value
        ticks.append(r[T]-initial[T])
    return dict(cases=len(ticks), NOPs_per_step=50, M1_per_step=52, ticks_per_step=214,
                includes_initial_load=True, zero=ticks[0], one=ticks[1], maximum_key_delay=ticks[100],
                last_byte=ticks[255], no_writes=True, contention=False, irq=False)


def main():
 raw=payload(29);m=Memory(65536);m[0x6000:0x6000+len(raw)]=raw;m[0xBFFE:0xC000]=b'\xff\x3f'
 s=Simulator(m);keyboard=Keyboard();s.set_tracer(keyboard)
 initial=get_registers({'SP':0xBFFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 rows=[row for region in flow if region['name']=='Final' for row in region['instructions'] if 0x6123<=row['address']<0x6148]
 assert sum(len(bytes.fromhex(row['hex'])) for row in rows)==37
 for row in rows:
  code=bytes.fromhex(row['hex']);offset=row['address']-0x6000
  assert raw[offset:offset+len(code)]==code
 refresh=PackedRefreshTrace(rows,0);counts=collections.Counter();seeds=set();cases=0
 for delay in range(256):
  for q_pressed,a_pressed in ((False,False),(True,False),(False,True),(True,True)):
   for input_f in range(256):
    m.recording=False;m[0x60D4]=delay;s.registers[:]=initial;r=s.registers;r[1]=input_f
    seed=(delay+input_f)&255;r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;before=r.copy();seeds.add(seed)
    keyboard.q=((input_f*73)&254)|int(not q_pressed);keyboard.a=((input_f*109)&254)|int(not a_pressed);keyboard.reads=[]
    new_delay=delay;expected_writes=[]
    # Числовая модель учитывает Carry от CP 100 на ветви INC и сохранённые S/Z/PV при отсутствии клавиш.
    if q_pressed:
     if delay==0:a,f,cost,kind=0,logical_flags(0),7,'Q_zero'
     else:
      new_delay=(delay-1)&255;a=new_delay;f=column_context(new_delay,-1,0);cost=11;kind='Q_decrease'
      expected_writes=[(0x60D4,new_delay)]
    elif a_pressed:
     if delay==100:a,f,cost,kind=100,compare_flags(100,100),11,'A_hundred'
     else:
      new_delay=(delay+1)&255;a=new_delay;f=column_context(new_delay,1,int(delay<100));cost=14;kind='A_increase'
      expected_writes=[(0x60D4,new_delay)]
    else:
     a=(keyboard.a>>1)|128;f=(input_f&0xC4)|(a&0x28)|1;cost=9;kind='no_key'
    refresh.initial_r=seed;refresh.m1=refresh.steps=0;refresh.prefix_counts.clear();r[24]=0x6123;m.writes=[];m.recording=True
    # Проверка каждого исходного opcode, всего конечного контекста и единственно допустимой записи операнда.
    for _ in range(20):
     if r[24]==0x3FFF:break
     refresh.before(m,r[24],r[15]);s.run();refresh.after(r[15])
    else:raise AssertionError(('instruction_limit',delay,q_pressed,a_pressed,input_f))
    refresh.finish(r[15]);assert refresh.m1==refresh.steps==cost
    wanted=before.copy();wanted[:2]=[a,f];wanted[12]=0xC000;wanted[24]=0x3FFF;wanted[15]=(seed&128)|((seed+cost)&127)
    assert all(r[index]==wanted[index] for index in range(len(r)) if index!=25),(delay,q_pressed,a_pressed,input_f,r[:2],wanted[:2])
    assert m[0x60D4]==new_delay and m.writes==expected_writes and m[0xBFFE:0xC000]==b'\xff\x3f'
    assert keyboard.reads==([0xFBFE] if q_pressed else [0xFBFE,0xFDFE])
    counts[kind]+=1;cases+=1
 assert seeds==set(range(256))
 report=dict(passed=True,cases=cases,delay_loop=delay_loop(raw),outcomes=dict(counts),all_256_delay_bytes=True,all_256_input_flag_bytes=True,
  all_four_Q_A_combinations=True,all_other_port_bits_varied=True,Q_has_priority_and_skips_A_port=True,
  exact_AF_all_other_registers_SP_PC_and_memory_writes=True,all_initial_R_values=True,
  every_instruction_R_and_original_bytes_checked=True,R_bit7_and_varied_I_IM_IFF_preserved=True,
  M1=dict(Q_zero=7,Q_decrease=11,A_hundred=11,A_increase=14,no_key=9),command_count_equals_M1=True,
  out_of_range_original_behaviour_preserved=True,assembly_executed=False,native_execution=False,irq_executed=False)
 (ROOT/'Tools/Disasm/Reports/FinalSpeedKeysVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
