"""Настоящие EI/HALT/IM 1 и ROM-обработчик, независимо вычисленные FRAMES и весь стек."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from CheckIntro import ROOT,original_memory
from CheckActionUnpack import RecordedFlat
from CheckMusic import Simulator,get_registers,PC,SP
from ReferenceIntroIRQ import apply
from PackedRefreshTrace import PackedRefreshTrace
from InspectZ80 import decoder
from skoolkit.simutils import R,T


def irq_rom_path(overflow):
    # Независимый путь ROM для восьми пустых строк клавиатуры и двух неактивных KSTATE.
    path=[0x38,0x39,0x3A,0x3D,0x3E,0x41,0x42,0x43]
    if overflow:path.append(0x45)
    path.extend((0x48,0x49,0x4A,0x2BF,0x28E,0x290,0x293))
    path.extend((0x296,0x298,0x299,0x29B,0x2AB,0x2AC,0x2AE)*8)
    path.extend((0x2B0,0x2B1,0x2B2,0x2C2,0x2C3))
    path.extend((0x2C6,0x2C8,0x2D1,0x2D2,0x2D5,0x2D6)*2)
    path.extend((0x2D8,0x31E,0x31F,0x321,0x322,0x324,0x2DB,
                 0x4D,0x4E,0x4F,0x50,0x51,0x52))
    return path


class WaitRefreshCPU(Simulator):
    def arm(self,rows,initial_r,phase,overflow):
        self.refresh=PackedRefreshTrace(rows,initial_r)
        self.halts=0;self.irqs=0;self.rom_position=0;self.own_path=[]
        self.rom_path=irq_rom_path(overflow)
        # Расчёт числа четырёхтактных выборок HALT по трём исходным моментам модели без contention.
        self.expected_halts={0:1,100:17446,69880:1}[phase]
        self.expected_m1=self.expected_halts+123+2*int(overflow)
        self.expected_steps=self.expected_halts+104+int(overflow)
        self.opcodes=[self.wrap(op) for op in self.opcodes]

    def wrap(self,opcode):
        def checked():
            r=self.registers;pc=r[PC]
            # Проверка адресного пути, в том числе всех повторов сканирования ROM.
            if pc<0x4000:
                assert pc==self.rom_path[self.rom_position],(pc,self.rom_position)
                self.rom_position+=1
            elif pc==0x6A14:self.halts+=1
            else:self.own_path.append(pc)
            self.refresh.before(self.memory,pc,r[R]);opcode();self.refresh.after(r[R])
        return checked

    def accept_interrupt(self,registers,memory,prev_pc):
        before=registers[R]
        accepted=super().accept_interrupt(registers,memory,prev_pc)
        # Проверка дополнительной выборки M1 подтверждения IRQ, отдельно от команд ROM.
        if accepted:
            assert registers[R]==(before&128)|((before+1)&127)
            self.refresh.m1+=1;self.irqs+=1
        else:assert registers[R]==before
        return accepted

    def verify_refresh(self):
        self.refresh.finish(self.registers[R])
        assert self.own_path==[0x6A13,0x6A15,0x6A16]
        assert self.rom_position==len(self.rom_path) and self.irqs==1
        assert self.halts==self.expected_halts
        assert self.refresh.m1==self.expected_m1 and self.refresh.steps==self.expected_steps


class Keyboard:
    def __init__(self):self.reads=[];self.writes=[]
    def read_port(self,registers,port):self.reads.append(port);return 255
    def write_port(self,registers,port,value,offset):self.writes.append((port,value))


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--rom',type=Path,required=True)
    args=parser.parse_args();rom=args.rom.read_bytes();assert len(rom)==16384
    assert hashlib.sha256(rom).hexdigest()=='d55daa439b673b0e3f5897f99ac37ecb45f974d1862b4dadb85dec34af99cb42'
    assert rom[0x38:0x3A]==bytes((0xF5,0xE5)) and rom[0x51:0x53]==bytes((0xFB,0xC9))
    baseline=original_memory();baseline[:16384]=rom;baseline[0x5C00]=baseline[0x5C04]=255
    rows=[]
    for start,end in ((0x38,0x53),(0x28E,0x2DC),(0x31E,0x325),(0x6A13,0x6A17)):
        rows.extend(dict(address=i.address,hex=i.bytes.hex()) for i in decoder(baseline).disassemble(start,end,'h'))
    cases=0
    for flags in range(256):
        for frame in (0,0xFFFF,0xFFFFFE,0xFFFFFF):
            for phase in (0,100,69880):
                stack=(0xBFFE,0x9AFE,0x5FFE)[cases%3]
                m=RecordedFlat(baseline);m[stack:stack+2]=[255,63]
                m[0x5C78:0x5C7B]=list(frame.to_bytes(3,'little'))
                initial=get_registers({'AF':((flags*73)&255)*256+flags,
                    'HL':(cases*109)&65535,'DE':(cases*37+19)&65535,'BC':(cases*53+11)&65535,
                    'IX':0xABCD,'IY':0x5C3A,'^HL':0xFEDC,'^DE':0xBA98,'^BC':0x7654,
                    '^AF':0x3210,'SP':stack,'PC':0x6A13},None,False)
                initial[14],initial[R],initial[26],initial[27],initial[25]=flags,flags,flags&1,1,phase
                expected=list(m);writes=[]

                def put(address,value):expected[address]=value;writes.append((address,value))

                expected_ports=apply(lambda a:expected[a],put,initial,0x6A15)
                wanted=list(initial);wanted[SP],wanted[PC],wanted[26]=stack+2,0x3FFF,0
                simulator=WaitRefreshCPU(m);simulator.registers[:]=initial;ports=Keyboard();simulator.set_tracer(ports)
                simulator.arm(rows,initial[R],phase,(frame&65535)==65535)
                wanted[R]=(initial[R]&128)|((initial[R]+simulator.expected_m1)&127)
                m.writes=[];m.recording=True
                # Проверка принятия аппаратного IM 1 штатным планировщиком модели на границе HALT.
                simulator.run(start=0x6A13,stop=0x3FFF,interrupts=True);m.recording=False
                simulator.verify_refresh()
                compared=tuple(i for i in range(len(wanted)) if i!=T)
                assert all(wanted[i]==simulator.registers[i] for i in compared),(flags,frame,phase,
                    [(i,wanted[i],simulator.registers[i]) for i in compared if wanted[i]!=simulator.registers[i]])
                assert ports.reads==expected_ports and not ports.writes,(flags,frame,phase,ports.reads)
                assert list(m)==expected,(flags,frame,phase,'RAM',[(hex(i),a,b) for i,(a,b) in enumerate(zip(m,expected)) if a!=b][:8])
                assert Counter(writes)==Counter(m.writes),(flags,frame,phase,'writes',
                    (Counter(writes)-Counter(m.writes)).most_common(5),(Counter(m.writes)-Counter(writes)).most_common(5))
                cases+=1
        if flags%64==63:print('IRQ, F до '+format(flags,'02X')+' проверены',flush=True)
    report=dict(passed=True,total_cases=cases,all_initial_flags_values=True,
        frame_values=[0,65535,16777214,16777215],start_tstates=[0,100,69880],frame_period=69888,
        actual_ROM_instructions_executed=True,actual_EI_HALT_DI_executed=True,
        interrupt_scheduler_enabled=True,IM=1,irq_executed=True,irq_count_per_case=1,
        keyboard_pressed=False,KSTATE_first_bytes=[255,255],IY_required=0x5C3A,
        exact_registers_except_time_checked=True,all_initial_R_values=True,
        every_instruction_and_R_step_checked=True,exact_ROM_address_path_checked=True,
        IRQ_acknowledge_M1_checked=True,ROM_M1_without_low_word_overflow=119,
        ROM_M1_with_low_word_overflow=121,HALT_fetches_by_start_tstates={'0':1,'100':17446,'69880':1},
        total_M1_formula='HALT_fetches + 123 + 2 * low_word_FRAMES_overflow',
        full_logical_RAM_including_stack=True,write_multiplicity_proved=True,
        maximum_additional_stack_bytes=14,independent_numeric_oracle=True,
        rom_name=args.rom.name,rom_sha256=hashlib.sha256(rom).hexdigest(),
        arbitrary_keyboard_and_ROM_profiles_proved=False,physical_banks_separately_proved=False,
        native_execution=False,assembly_executed=False,timing_proved=False)
    (ROOT/'Tools/Disasm/Reports/IntroWaitInterruptVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
