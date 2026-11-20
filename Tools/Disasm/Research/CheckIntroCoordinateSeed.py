"""Исходная половина координатной таблицы и реальный зеркальный построитель 69B6."""
import json
import math

from CheckIntro import ROOT, original_memory, Simulator
from PackedRefreshTrace import PackedRefreshTrace
from skoolkit.simutils import get_registers,A,F,R,I,IFF,IM,PC,SP,T


class WriteMemory(list):
    recording=False

    def __setitem__(self,key,value):
        if self.recording:self.writes.append((key,value))
        super().__setitem__(key,value)


def main():
    source = (ROOT / 'Tools/Disasm/Extracted/Active/03_AWAKEN.B.sectors.bin').read_bytes()[256:512]
    assert len(source) == 256 and source[128:] == bytes(128)
    # Проверка числового описания всех сохранённых отсчётов, это не утверждение об исходном инструменте автора.
    assert list(source[:128]) == [round(127.5 * (1 + math.cos(math.pi * index / 128))) for index in range(128)]
    cases = 0
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
    rows=[row for region in flow if region['name']=='Intro' for row in region['instructions']
          if 0x69B6<=row['address']<0x69FE]
    for context in range(256):
        memory = WriteMemory(original_memory())
        assert bytes(memory[0x6400:0x6500]) == source
        expected = list(memory)
        for index in range(129, 256):
            expected[0x6400 + index] = source[256 - index]
        for index in range(32):
            y = 4 * index
            address = 0x4000 | ((y & 192) << 5) | ((y & 7) << 8) | ((y & 56) << 2)
            expected[0x6002 + 4 * index] = expected[0x6102 + 4 * index] = address & 255
            expected[0x6003 + 4 * index] = address >> 8
            expected[0x6103 + 4 * index] = (address >> 8) + 2
        # Расчёт порядка записей из экранных координат, независимо от пошагового исполнения.
        writes=[(0x6481+i,source[127-i]) for i in range(127)]
        def bitmap(y):return 0x4000|((y&192)<<5)|((y&7)<<8)|((y&56)<<2)
        for index in range(16):
            for half in range(2):
                address=bitmap(8*index+4*half);target=0x6002+8*index+4*half
                writes.extend(((target,address&255),(target+1,address>>8)))
        for index in range(32):
            address=bitmap(4*index+2);target=0x6102+4*index
            writes.extend(((target,address&255),(target+1,address>>8)))
        initial=get_registers({'PC':0x69B6,'SP':0xBFFE,'AF':context*257,'BC':0xA500|context,
            'HL':0x1357,'DE':0x2468,'IX':0x369C,'IY':0x47AD,
            '^HL':0x58BE,'^DE':0x69CF,'^BC':0x7AD0,'^AF':0x8BE1},None,False)
        initial[R],initial[I],initial[IFF],initial[IM]=context,context^0xA5,context&1,context%3
        sim=Simulator(memory);sim.registers[:]=initial;r=sim.registers
        trace=PackedRefreshTrace(rows,initial[R]);memory.writes=[];memory.recording=True
        for _ in range(1403):
            if r[PC]==0x3FFF:break
            trace.before(memory,r[PC],r[R]);sim.run();trace.after(r[R])
        else:raise AssertionError(('нет возврата',context))
        memory.recording=False;trace.finish(r[R])
        wanted=initial.copy();wanted[:8]=[0x4E,0x94,0,context,0x61,0x80,0x60,0x80]
        wanted[PC],wanted[SP]=0x3FFF,0xC000
        assert memory == expected
        assert memory.writes==writes and len(writes)==255
        assert all(r[n]==wanted[n] for n in range(len(r)) if n not in (R,T)),context
        assert trace.m1==trace.steps==2+127*5+3+16*19+2*3+3+32*14+1==1402
        cases += 1
    result = dict(passed=True, total_cases=cases, physical_seed_bytes=256,
                  stored_half_samples=128, physical_second_half_initially_zero=True,
                  sample_description='round(127.5*(1+cos(pi*i/128))), i=0..127',
                  author_generation_method_proved=False, actual_mirror_builder_executed=True,
                  full_memory_after_mirroring_and_screen_tables_compared=True,
                  untouched_centre_index=128, mirrored_indices=[129,255],
                  all_initial_A_F_C_and_R_values=True,joint_register_inputs_exhausted=False,
                  all_registers_except_time_checked=True,every_instruction_and_R_step_checked=True,
                  M1_per_call=1402,exact_writes_per_call=255,exact_write_order_checked=True,
                  assembly_executed=False, irq_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/IntroCoordinateSeedVerification.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
