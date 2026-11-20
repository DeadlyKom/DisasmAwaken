"""Целый чередующийся кадр, ROM IRQ, обе выборки и самогенерируемые атрибуты."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from CheckIntro import ROOT,original_memory,execute
from CheckActionParameterActivation import RecordedBanks
from CheckMusic import Simulator,get_registers,PC,SP
from CheckIntroWaitInterrupt import Keyboard,irq_rom_path
from ReferenceIntroFrame import Frame
from PackedRefreshTrace import PackedRefreshTrace
from skoolkit.simutils import R,T
from InspectZ80 import decoder


class TracedFrame(Simulator):
    def arm(self,rows,phase,stack,frame):
        self.own=PackedRefreshTrace([row for row in rows if 0x67F1<=row['address']<0x6827],self.registers[R])
        self.own.instructions[0x67F1]=bytes((0x3E,phase))
        self.suffix=PackedRefreshTrace(rows,0)
        self.suffix.instructions[0x683A]=bytes((0x14 if phase else 0,))
        self.suffix.instructions[0x6929]=bytes((0x31,(stack-2)&255,(stack-2)>>8))
        self.whole=PackedRefreshTrace(rows,self.registers[R])
        self.whole.instructions.update(self.suffix.instructions)
        self.whole.instructions[0x67F1]=bytes((0x3E,phase))
        self.halts=0;self.irqs=0;self.overflows=0;self.initial_frame=frame
        self.rom_path=[];self.rom_position=0
        self.phase,self.stack,self.halves,self.records=phase,stack,0,0
        self.own_path=[];self.suffix_started=False
        if not hasattr(self,'raw_opcodes'):
            self.raw_opcodes=list(self.opcodes)
            self.opcodes=[self.wrap(op) for op in self.raw_opcodes]

    def wrap(self,opcode):
        def checked():
            r=self.registers;pc=r[PC];own=pc in self.own.instructions
            # Проверка всего пути ROM, включая возможное раннее прерывание до ожидания.
            if pc<0x4000:
                assert pc==self.rom_path[self.rom_position],(pc,self.rom_position)
                self.rom_position+=1
            if pc==0x6A14:self.halts+=1
            # Начало непрерывного участка без IRQ, после возврата из ожидания.
            if pc==0x6805:
                assert r[26]==0
                self.suffix_started=True;self.suffix.initial_r=r[R]
            if own:
                self.own.before(self.memory,pc,r[R]);self.own_path.append(pc)
            if self.suffix_started:
                # Проверка операндов по независимому порядку двух половин, а не по снимку RAM.
                if pc==0x6827:
                    first=0x6100 if self.phase else 0x6000
                    self.table=first if self.halves==0 else first^0x100
                    saved=self.stack-2 if self.halves==0 else self.stack
                    self.suffix.instructions[0x68A0]=bytes((0x31,saved&255,saved>>8))
                    self.halves+=1;self.records=0
                if pc==0x6830:
                    cursor=self.table+4*self.records;self.records+=1
                    self.suffix.instructions[pc]=bytes((0x31,cursor&255,cursor>>8))
                self.whole.instructions.update(self.suffix.instructions)
                self.suffix.before(self.memory,pc,r[R])
            self.whole.before(self.memory,pc,r[R])
            opcode()
            self.whole.after(r[R])
            if own:self.own.after(r[R])
            if self.suffix_started:self.suffix.after(r[R])
        return checked

    def accept_interrupt(self,registers,memory,prev_pc):
        before=registers[R]
        accepted=super().accept_interrupt(registers,memory,prev_pc)
        # Проверка M1 подтверждения IRQ и выбор пути ROM по независимому счётчику FRAMES.
        if accepted:
            assert registers[R]==(before&128)|((before+1)&127)
            assert self.rom_position==len(self.rom_path)
            overflow=((self.initial_frame+self.irqs)&65535)==65535
            self.rom_path=irq_rom_path(overflow);self.rom_position=0
            self.irqs+=1;self.overflows+=int(overflow);self.whole.m1+=1
        else:assert registers[R]==before
        return accepted


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--rom',type=Path,required=True)
    args=parser.parse_args();rom=args.rom.read_bytes();assert len(rom)==16384
    assert hashlib.sha256(rom).hexdigest()=='d55daa439b673b0e3f5897f99ac37ecb45f974d1862b4dadb85dec34af99cb42'
    flat=original_memory();base=[bytearray([0xA0+i]*0x4000) for i in range(8)]
    base[5],base[2],base[1]=bytearray(flat[0x4000:0x8000]),bytearray(flat[0x8000:0xC000]),bytearray(flat[0xC000:])
    base[5][0x1C00]=base[5][0x1C04]=255
    memory=RecordedBanks(banks=[bytearray(b) for b in base],out7ffd=17)
    memory.roms=(list(rom),list(rom));memory.out7ffd(17)
    simulator=TracedFrame(memory);cases=0
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
    core=[row for region in flow if region['name']=='Intro' for row in region['instructions']
          if 0x67F1<=row['address']<0x68A9 or 0x6929<=row['address']<0x692D]
    flat[:16384]=rom
    for start,end in ((0x38,0x53),(0x28E,0x2DC),(0x31E,0x325),(0x6A13,0x6A17)):
        core.extend(dict(address=i.address,hex=i.bytes.hex()) for i in decoder(flat).disassemble(start,end,'h'))
    for origin in (0x80,0xC0):
        generated=original_memory();execute(generated,{'PC':0x692D,'IX':origin},stop=0x694C)
        chain=generated[0x68A9:0x6929]
        rows=list(core)
        for address in range(0x68A9,0x6929,4):
            rows.extend((dict(address=address,hex='e1'),
                         dict(address=address+1,hex=bytes(generated[address+1:address+4]).hex())))
        for phase in (0,128):
            for variant in range(256):
                for time in (0,100,69880):
                    memory.recording=False
                    for bank in (1,2,5):memory.banks[bank][:]=base[bank]
                    for index,value in enumerate(chain):memory[0x68A9+index]=value
                    memory[0x67F2]=phase
                    # Создание двух таблиц записей и двух наборов указателей на пиксели.
                    for half in range(2):
                        for row in range(38):
                            pointers=(0x7200 if half==0 else 0xAD00)+64*row
                            destination=(0x4000 if half==0 else 0x5000)+32*row
                            record=0x6000+256*half+4*row
                            for address,value in ((record,pointers),(record+2,destination)):
                                memory[address],memory[address+1]=value&255,value>>8
                            for col in range(32):
                                source=0x8000+0x500*half+32*row+31-col
                                memory[pointers+2*col],memory[pointers+2*col+1]=source&255,source>>8
                                memory[source]=(row*17+col*7+variant*37+half*53)&255
                        for index in range(64):memory[0x60C0+256*half+index]=(index*73+variant*19+half*53)&255
                    frame=0xFFFFFF if variant&1 else 0xFFFF
                    for index,value in enumerate(frame.to_bytes(3,'little')):memory[0x5C78+index]=value
                    stack=(0xBFFE,0x8FFE,0x5FFE)[cases%3]
                    memory[stack],memory[stack+1]=255,63
                    initial=get_registers({'AF':((variant*109)&255)*256+variant,
                        'HL':0x1357,'DE':0x2468,'BC':(0x369C+variant*257)&65535,'IX':0xABCD,'IY':0x5C3A,
                        '^HL':0xFEDC,'^DE':0xBA98,'^BC':0x7654,'^AF':0x3210,
                        'SP':stack,'PC':0x67F1},None,False)
                    initial[14],initial[R],initial[26],initial[27],initial[25]=variant,variant,variant&1,1,time
                    expected=[bytearray(b) for b in memory.banks];writes=[]

                    def read(address):
                        if address<0x4000:return rom[address]
                        bank=5 if address<0x8000 else 2 if address<0xC000 else 1
                        return expected[bank][address&0x3FFF]

                    def put(address,value):
                        bank=5 if address<0x8000 else 2 if address<0xC000 else 1
                        expected[bank][address&0x3FFF]=value;writes.append((bank,address&0x3FFF,value))

                    oracle=Frame(read,put,initial);expected_ports=oracle.present(phase,origin)
                    simulator.registers[:]=initial;ports=Keyboard();simulator.set_tracer(ports)
                    simulator.arm(rows,phase,stack,frame)
                    memory.writes=[];memory.recording=True
                    # Проверка исходного полного пути с настоящим IRQ, ни один дочерний рисователь не подменяется.
                    simulator.run(start=0x67F1,stop=0x3FFF,interrupts=True);memory.recording=False
                    # Проверка собственного пути и полного остатка после запрещающего IRQ ожидания.
                    own=[0x67F1,0x67F3,0x67F5,0x67F8,0x67FB]
                    if phase:own.append(0x67FD)
                    own.extend((0x67FF,0x6802,0x6805))
                    own.extend((0x6807,0x680A,0x680D,0x6810,0x6813,0x6816) if phase
                               else (0x6818,0x681B,0x681E,0x6821,0x6824))
                    assert simulator.own_path==own and simulator.own.m1==len(own)
                    simulator.suffix.finish(simulator.registers[R])
                    assert simulator.halves==2 and simulator.records==38
                    assert simulator.suffix.m1==8143+int(bool(phase))
                    assert simulator.suffix.steps==5632+int(bool(phase))
                    # Проверка R полного вызова с учётом всех HALT, принятых IRQ и переносов FRAMES.
                    expected_irqs=1+int(bool(initial[26]) and time in (0,69880))
                    assert simulator.irqs==expected_irqs and simulator.overflows==1
                    assert simulator.rom_position==len(simulator.rom_path)
                    total=8153+2*int(bool(phase))+simulator.halts+120*expected_irqs+2
                    simulator.whole.finish(simulator.registers[R])
                    assert simulator.whole.m1==total
                    oracle.r[R]=(initial[R]&128)|((initial[R]+total)&127)
                    compared=tuple(i for i in range(len(oracle.r)) if i!=T)
                    assert all(oracle.r[i]==simulator.registers[i] for i in compared),(origin,phase,variant,time,
                        [(i,oracle.r[i],simulator.registers[i]) for i in compared if oracle.r[i]!=simulator.registers[i]])
                    assert ports.reads==expected_ports and not ports.writes,(origin,phase,variant,time,ports.reads,ports.writes)
                    assert all(a==b for a,b in zip(expected,memory.banks)),(origin,phase,variant,time,'RAM')
                    assert Counter(writes)==Counter(memory.writes),(origin,phase,variant,time,'writes',
                        (Counter(writes)-Counter(memory.writes)).most_common(4),(Counter(memory.writes)-Counter(writes)).most_common(4))
                    cases+=1
    report=dict(passed=True,total_cases=cases,phase_states=[0,128],generated_origins=[128,192],
        source_patterns=256,copy_halves=2,copied_pixel_bytes=2432,attribute_bytes_written=64,
        actual_IRQ_ROM_and_all_children_executed=True,irq_executed=True,irq_counts_per_case=[1,2],
        enabled_IFF_at_frame_boundary_can_add_early_IRQ=True,all_initial_IFF_values=True,
        final_IFF=0,source_destination_alias_profile_included=True,
        correct_destination_patch_0014_verified=True,cpu_stack_locations=3,
        maximum_additional_CPU_stack_bytes=16,start_tstates=[0,100,69880],frame_period=69888,
        all_registers_except_time_checked=True,all_physical_ram_bytes_proved=True,write_multiplicity_proved=True,
        all_initial_R_values=True,own_instruction_path_and_R_steps_checked=True,
        own_M1_by_initial_phase={'00':13,'80':15},
        uninterrupted_suffix_from_6805_R_checked=True,
        suffix_M1_by_initial_phase={'00':8143,'80':8144},
        suffix_commands_by_initial_phase={'00':5632,'80':5633},
        whole_call_R_including_IRQ_and_HALT_proved=True,
        every_instruction_and_IRQ_acknowledge_R_step_checked=True,
        exact_ROM_address_path_checked=True,
        total_M1_formula='8153 + 2 * initial_phase_is_80 + HALT_fetches + 120 * accepted_IRQs + 2 * low_word_FRAMES_overflows',
        HALT_fetch_count_for_arbitrary_input_time_proved=False,
        independent_numeric_oracle=True,rom_name=args.rom.name,rom_sha256=hashlib.sha256(rom).hexdigest(),
        arbitrary_keyboard_ROM_and_phase_states_proved=False,
        native_execution=False,assembly_executed=False,timing_proved=False)
    (ROOT/'Tools/Disasm/Reports/IntroInterlacedFrameVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
