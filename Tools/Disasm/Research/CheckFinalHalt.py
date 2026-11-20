"""Остановка на HALT без аппаратного IRQ, все флаги и шесть битов защёлки 7FFD."""
from collections import Counter
import json
from CheckFinal import ROOT,original_memory
from CheckActionParameterActivation import RecordedBanks
from CheckMusic import Simulator,get_registers,PC,SP
from CheckScreenUpdate import PortTrace
from PackedRefreshTrace import PackedRefreshTrace
from Analyze import payload


def main():
    flat=original_memory();base=[bytearray([0xA0+i]*0x4000) for i in range(8)]
    base[5]=bytearray(flat[0x4000:0x8000])
    memory=RecordedBanks(banks=[bytearray(b) for b in base],out7ffd=16)
    simulator=Simulator(memory);cases=0
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    rows=[row for region in flow if region['name']=='Final' for row in region['instructions'] if 0x6148<=row['address']<0x616C]
    raw=payload(29)
    assert len(rows)==17 and sum(len(bytes.fromhex(row['hex'])) for row in rows)==36
    for row in rows:
        code=bytes.fromhex(row['hex']);offset=row['address']-0x6000
        assert raw[offset:offset+len(code)]==code
    refresh=PackedRefreshTrace(rows,0);seeds=set();extra_halt_steps=0
    for paging in range(64):
        for flags in range(256):
            memory.recording=False
            for bank in range(8):memory.banks[bank][:]=base[bank]
            memory.out7ffd(paging)
            initial=get_registers({'AF':((flags*73)&255)*256+flags,
                'HL':0x1234,'DE':0x5678,'BC':0x9ABC,'IX':0xDEF0,'IY':0x5C3A,
                '^HL':0xFEDC,'^DE':0xBA98,'^BC':0x7654,'^AF':0x3210,
                'SP':0xBFFE,'PC':0x6148},None,False)
            initial[14],initial[26],initial[27]=flags,flags&1,paging%3
            initial[15]=(flags*73+paging)&255;seeds.add(initial[15])
            expected=[bytearray(b) for b in memory.banks]
            selected=paging if paging&32 else 31
            bank=selected&7
            # Очистка 768 атрибутов фактически выбранного банка, блокировка 7FFD сохраняет старый банк.
            expected[bank][0x1800:0x1B00]=bytes(768)
            writes=[(bank,i,0) for i in range(0x1800,0x1B00)]
            wanted=list(initial)
            wanted[0:8]=[31,(flags&0xC1)|0x28,0,0,0xDB,0,0xDA,0xFF]
            wanted[14],wanted[PC],wanted[26],wanted[27],wanted[28]=0x3C,0x616B,0,0,1
            wanted[15]=(initial[15]&128)|((initial[15]+1554)&127)
            simulator.registers[:]=initial
            ports=PortTrace(simulator);simulator.set_tracer(ports)
            memory.writes=[];memory.recording=True
            refresh.initial_r=initial[15];refresh.m1=refresh.steps=0;refresh.prefix_counts.clear()
            for _ in range(800):
                pc=simulator.registers[PC]
                if pc==0x616B:break
                refresh.before(memory,pc,simulator.registers[15]);simulator.run();refresh.after(simulator.registers[15])
            else:raise AssertionError(('instruction_limit',paging,flags))
            assert refresh.m1==1553
            # Проверка остановки при IFF=0, HALT не является возвратом или продолжением в Interrupt.
            refresh.before(memory,0x616B,simulator.registers[15]);simulator.run();refresh.after(simulator.registers[15]);refresh.finish(simulator.registers[15])
            assert refresh.m1==1554 and refresh.steps==783
            compared=(*range(25),26,27,28)
            assert all(wanted[i]==simulator.registers[i] for i in compared),(paging,flags,
                [(i,wanted[i],simulator.registers[i]) for i in compared if wanted[i]!=simulator.registers[i]])
            # Проверка повторных M1 ожидания HALT, при DI ни банки, ни порты, ни остальные регистры не меняются.
            for extra in range(1,17):
                refresh.before(memory,0x616B,simulator.registers[15]);simulator.run();refresh.after(simulator.registers[15])
                assert simulator.registers[15]==(initial[15]&128)|((initial[15]+1554+extra)&127)
                assert all(wanted[i]==simulator.registers[i] for i in compared if i!=15)
                extra_halt_steps+=1
            memory.recording=False
            assert ports.writes==[(0x7FFD,23),(0x7FFD,31)] and memory.o7ffd==selected
            assert all(a==b for a,b in zip(expected,memory.banks)),(paging,flags,'RAM')
            assert Counter(writes)==Counter(memory.writes),(paging,flags,'writes')
            assert simulator.registers[SP]==initial[SP]
            cases+=1
    report=dict(passed=True,total_cases=cases,all_initial_flags_values=True,
        all_six_bit_initial_paging_values=True,locked_paging_cases=8192,
        paging_write_attempts=[23,31],unlocked_final_paging=31,
        locked_paging_preserved=True,cleared_attribute_bytes=768,final_PC=0x616B,
        halted=True,returns=False,final_I=60,final_IM=0,final_IFF=0,
        all_registers_except_R=True,all_physical_ram_bytes_proved=True,
        write_multiplicity_proved=True,cpu_stack_written=False,
        irq_during_EI_window_executed=False,nmi_executed=False,
        timing_proved=False,native_execution=False,assembly_executed=False)
    assert seeds==set(range(256))
    report.update(all_registers_except_T_at_initial_HALT=True,all_initial_R_values=True,
        every_instruction_R_and_original_bytes_checked=True,M1_before_HALT=1553,M1_through_initial_HALT=1554,
        commands_through_initial_HALT=783,LDIR_iterations=767,LDIR_M1=1534,
        repeated_HALT_steps_checked=extra_halt_steps,repeated_HALT_steps_per_case=16,
        R_after_extra_HALT_M1='(initial_R & 128) | ((initial_R + 1554 + extra_M1) & 127)',
        R_bit7_preserved=True,hardware_HALT_bus_and_contention_not_proved=True)
    (ROOT/'Tools/Disasm/Reports/FinalHaltVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
