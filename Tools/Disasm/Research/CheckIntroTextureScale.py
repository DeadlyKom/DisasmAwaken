"""Все допустимые сочетания активных счётчиков масштаба, включая хвостовой селектор."""
from collections import Counter
import json
from CheckIntro import ROOT, original_memory
from CheckActionParameterActivation import RecordedBanks
from CheckMusic import Simulator, get_registers, PC, SP
from skoolkit.simutils import I,R,IFF,IM
from PackedRefreshTrace import PackedRefreshTrace


def check_initial_scale_timeline():
    """Два полных цикла после исходного нарастания, без сброса операндов."""
    flat = original_memory()
    table = list(flat[0x6C62:0x6C8A])
    assert [flat[address] for address in (0x6C22, 0x6C2E, 0x6C3F)] == [161, 0, 0]
    assert [index for index, value in enumerate(table) if value == 0] == [18, 19, 20]
    assert [index for index, value in enumerate(table) if value == 15] == [0, 1, 2, 36, 37, 38, 39]
    assert not any(table[shift:] + table[:shift] == table for shift in range(1, 40))
    assert max(abs(table[index] - table[index - 1]) for index in range(40)) == 2

    flow = json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    rows = [row for region in flow if region['name'] == 'Intro' for row in region['instructions']
            if 0x6C21 <= row['address'] < 0x6C62]
    trace = PackedRefreshTrace(rows, 0)
    memory = list(flat)
    simulator = Simulator(memory)
    registers = simulator.registers
    frames = []
    stack = 0xBFFE
    memory[stack:stack + 2] = [255, 63]
    registers[R] = 0x80
    for frame in range(1, 240):
        old_countdown, old_ramp, old_index = (memory[address] for address in (0x6C22, 0x6C2E, 0x6C3F))
        registers[SP], registers[PC] = stack, 0x6C21
        trace.initial_r = registers[R]
        trace.m1 = trace.steps = 0
        trace.prefix_counts.clear()
        for pc, value in ((0x6C21, old_countdown), (0x6C2D, old_ramp), (0x6C3E, old_index)):
            trace.instructions[pc] = bytes((0x3E, value))
        for _ in range(30):
            if registers[PC] == 0x3FFF:
                break
            trace.before(memory, registers[PC], registers[R])
            simulator.run()
            trace.after(registers[R])
        else:
            raise AssertionError(('нет возврата', frame))
        trace.finish(registers[R])

        countdown = max(1, 161 - frame)
        ramp = min(63, frame)
        index = max(0, frame - 159) % 40
        selected = 39 + ramp // 2 if frame < 160 else 56 + table[index]
        m1 = 26 + int(frame >= 64) if frame < 160 else 27 + int(frame > 160) + int(index == 0)
        assert [memory[address] for address in (0x6C22, 0x6C2E, 0x6C3F)] == [countdown, ramp, index]
        assert registers[:2] == [selected, 0x20]
        assert int.from_bytes(memory[0x6BB2:0x6BB4], 'little') == 0xF000 + 16 * selected
        assert registers[SP] == stack + 2 and trace.m1 == m1
        frames.append(dict(call=frame, countdown=countdown, ramp=ramp, cycle_index=index,
                           selected_row=selected, M1=m1))

    report = dict(passed=True, calls=len(frames), ramp_calls=159, first_cycle_call=160,
        period=40, completed_cycles=2, first_saturated_row_call=62,
        maximum_run_of_base_row=3, maximum_run_of_largest_row=7,
        no_self_modified_operand_resets_between_calls=True, R_and_row_pointer_checked=True,
        game_frame_caller_executed=False, assembly_executed=False, native_execution=False, sequence=frames)
    (ROOT / 'Tools/Disasm/Reports/IntroTextureScaleTimelineVerification.json').write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report


def main():
    flat=original_memory()
    base=[bytearray([0xA0+i]*0x4000) for i in range(8)]
    base[5],base[2],base[0]=bytearray(flat[0x4000:0x8000]),bytearray(flat[0x8000:0xC000]),bytearray(flat[0xC000:])
    memory=RecordedBanks(banks=[bytearray(b) for b in base],out7ffd=16)
    simulator=Simulator(memory)
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
    rows=[row for region in flow if region['name']=='Intro' for row in region['instructions']
          if 0x6C21<=row['address']<0x6C62]
    trace=PackedRefreshTrace(rows,0);costs=Counter();seeds=set()
    fixtures=[(warm,ramp,(warm+ramp)%40) for warm in range(3,162) for ramp in range(64)]
    fixtures += [(warm,index%64,index) for warm in (1,2) for index in range(40)]
    table=list(flat[0x6C62:0x6C8A]);cases=0
    for warm,ramp,index in fixtures:
        memory.recording=False
        for bank in (0,2,5):memory.banks[bank][:]=base[bank]
        memory[0x6C22],memory[0x6C2E],memory[0x6C3F]=warm,ramp,index
        stack=(0xBFFE,0x5FFE,0x9AFE)[cases%3]
        memory[stack],memory[stack+1]=255,63
        initial=get_registers({'AF':((cases*37)&255)*256+(cases&255),
            'HL':0x1234,'DE':0x5678,'BC':0x9ABC,'IX':0xDEF0,'IY':0x5C3A,
            '^HL':0xFEDC,'^DE':0xBA98,'^BC':0x7654,'^AF':0x3210,
            'SP':stack,'PC':0x6C21},None,False)
        initial[I],initial[R],initial[IFF],initial[IM]=cases&255,cases&255,cases&1,cases%3
        seeds.add(initial[R])
        expected=[bytearray(b) for b in memory.banks];writes=[]

        def put(address,value):
            expected[5][address&0x3FFF]=value
            writes.append((5,address&0x3FFF,value))

        # Обновление только активного второго или третьего счётчика после уменьшения первого.
        updated=max(1,warm-1);put(0x6C22,updated)
        if updated>1:
            new_ramp=min(63,ramp+1);put(0x6C2E,new_ramp)
            selected=39+new_ramp//2
        else:
            new_index=(index+1)%40;put(0x6C3F,new_index)
            selected=56+table[new_index]
        pointer=0xF000+16*selected
        put(0x6BB2,pointer&255);put(0x6BB3,pointer>>8)
        wanted=list(initial)
        wanted[0:2]=[selected,0x20]
        wanted[4:8]=[0xF0,0,pointer>>8,pointer&255]
        wanted[SP],wanted[PC]=stack+2,0x3FFF
        # Расчёт M1 из исходных счётчиков, отдельно от счёта реально выполненных команд.
        cost=26+int(ramp==63) if updated>1 else 27+int(warm==1)+int(index==39)
        wanted[R]=(initial[R]&128)|((initial[R]+cost)&127)
        simulator.registers[:]=initial;memory.writes=[];memory.recording=True
        # Настройка допустимых исходных операндов по входной фикстуре, не по снимку результата CPU.
        for pc,value in ((0x6C21,warm),(0x6C2D,ramp),(0x6C3E,index)):
            trace.instructions[pc]=bytes((0x3E,value))
        trace.initial_r=initial[R];trace.m1=trace.steps=0;trace.prefix_counts.clear()
        for _ in range(30):
            if simulator.registers[PC]==0x3FFF:break
            trace.before(memory,simulator.registers[PC],simulator.registers[R])
            simulator.run();trace.after(simulator.registers[R])
        else:raise AssertionError(('нет возврата',warm,ramp,index))
        memory.recording=False;trace.finish(simulator.registers[R])
        assert trace.m1==cost and trace.steps==cost-(2 if updated>1 else 0)
        costs[cost]+=1
        # Проверка полного контракта и отсутствия записей в CPU-стек.
        compared=(*range(25),26,27)
        assert all(wanted[i]==simulator.registers[i] for i in compared),(warm,ramp,index,
            [(i,wanted[i],simulator.registers[i]) for i in compared if wanted[i]!=simulator.registers[i]])
        assert all(a==b for a,b in zip(expected,memory.banks)),(warm,ramp,index,'RAM')
        assert Counter(writes)==Counter(memory.writes),(warm,ramp,index,'writes')
        assert writes==memory.writes,(warm,ramp,index,'write_order')
        cases+=1
    assert costs=={26:10017,27:198,28:40,29:1} and len(seeds)==256
    report=dict(passed=True,total_cases=cases,ramp_cases=10176,cycle_cases=80,
        initial_countdown_domain=[1,161],ramp_domain=[0,63],cyclic_index_domain=[0,39],
        all_active_counter_combinations=True,inactive_counters_sampled=True,
        all_initial_flags_values=True,all_registers_except_T=True,exact_final_F=32,
        M1_cases=dict(costs),all_initial_R_values=True,all_initial_R_values_per_branch=False,
        every_instruction_and_R_step_checked=True,exact_write_order_checked=True,
        all_physical_ram_bytes_proved=True,write_multiplicity_proved=True,
        cpu_stack_written=False,actual_tail_selector_executed=True,
        independent_numeric_oracle=True,arbitrary_corrupt_counter_states_proved=False,
        assembly_executed=False,native_execution=False,irq_executed=False,timing_proved=False)
    (ROOT/'Tools/Disasm/Reports/IntroTextureScaleVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
