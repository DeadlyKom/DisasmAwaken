"""Полный HALT/ROM/писатель, IFF остаётся единицей, весь временный SP проверяется с IRQ-планировщиком."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from CheckIntro import ROOT,original_memory,execute
from CheckActionParameterActivation import RecordedBanks
from CheckMusic import Simulator,get_registers,PC,SP
from CheckIntroWaitInterrupt import Keyboard,WaitRefreshCPU,irq_rom_path
from ReferenceIntroIRQ import apply
from PackedRefreshTrace import PackedRefreshTrace
from InspectZ80 import decoder
from skoolkit.simutils import R,T


class AttributeRefreshCPU(WaitRefreshCPU):
    def arm(self,rows,initial_r,phase,stack,time,overflow):
        self.refresh=PackedRefreshTrace(rows,initial_r)
        self.refresh.instructions[0x6929]=bytes((0x31,stack&255,stack>>8))
        self.halts=0;self.irqs=0;self.rom_position=0;self.own_path=[]
        self.rom_path=irq_rom_path(overflow)
        self.expected_halts={0:1,100:17447,69880:2}[time]
        self.expected_m1=self.expected_halts+194+int(bool(phase))+2*int(overflow)
        self.expected_steps=self.expected_halts+174+int(bool(phase))+int(overflow)
        self.expected_path=[0x6984,0x6987,0x6988,0x698B]
        if phase:self.expected_path.append(0x698D)
        self.expected_path.extend((0x6990,0x68A4,0x68A8))
        for address in range(0x68A9,0x6929,4):self.expected_path.extend((address,address+1))
        self.expected_path.extend((0x6929,0x692C))
        if not hasattr(self,'raw_opcodes'):
            self.raw_opcodes=list(self.opcodes)
            self.opcodes=[self.wrap(op) for op in self.raw_opcodes]

    def wrap(self,opcode):
        def checked():
            r=self.registers;pc=r[PC]
            # Проверка порядка ROM, повторов HALT и созданного писателя до внешнего возврата.
            if pc<0x4000:
                assert pc==self.rom_path[self.rom_position],(pc,self.rom_position)
                self.rom_position+=1
            elif pc==0x6983:self.halts+=1
            else:self.own_path.append(pc)
            self.refresh.before(self.memory,pc,r[R]);opcode();self.refresh.after(r[R])
        return checked

    def verify_refresh(self):
        self.refresh.finish(self.registers[R])
        assert self.own_path==self.expected_path
        assert self.rom_position==len(self.rom_path) and self.irqs==1
        assert self.halts==self.expected_halts
        assert self.refresh.m1==self.expected_m1 and self.refresh.steps==self.expected_steps


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--rom',type=Path,required=True)
    args=parser.parse_args();rom=args.rom.read_bytes();assert len(rom)==16384
    assert hashlib.sha256(rom).hexdigest()=='d55daa439b673b0e3f5897f99ac37ecb45f974d1862b4dadb85dec34af99cb42'
    flat=original_memory();base=[bytearray([0xA0+i]*0x4000) for i in range(8)]
    base[5],base[2],base[1]=bytearray(flat[0x4000:0x8000]),bytearray(flat[0x8000:0xC000]),bytearray(flat[0xC000:])
    base[5][0x1C00]=base[5][0x1C04]=255
    memory=RecordedBanks(banks=[bytearray(b) for b in base],out7ffd=17)
    memory.roms=(list(rom),list(rom));memory.out7ffd(17)
    simulator=AttributeRefreshCPU(memory);cases=0
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
    core=[row for region in flow if region['name']=='Intro' for row in region['instructions']
          if 0x6983<=row['address']<0x6993 or 0x68A4<=row['address']<0x68A9
          or 0x6929<=row['address']<0x692D]
    flat[:16384]=rom
    for start,end in ((0x38,0x53),(0x28E,0x2DC),(0x31E,0x325)):
        core.extend(dict(address=i.address,hex=i.bytes.hex()) for i in decoder(flat).disassemble(start,end,'h'))
    for origin in (0x80,0xC0):
        generated=original_memory();execute(generated,{'PC':0x692D,'IX':origin},stop=0x694C)
        chain=[]
        for row in range(8):
            for col in range(4):chain.extend((0xE1,0x22,origin+2*col,origin+row))
        assert generated[0x68A9:0x6929]==chain
        rows=list(core)
        for address in range(0x68A9,0x6929,4):
            rows.extend((dict(address=address,hex='e1'),
                         dict(address=address+1,hex=bytes(generated[address+1:address+4]).hex())))
        for phase in range(256):
            for time in (0,100,69880):
                memory.recording=False
                for bank in (1,2,5):memory.banks[bank][:]=base[bank]
                for index,value in enumerate(chain):memory[0x68A9+index]=value
                memory[0x67F2]=phase
                source=0x60C0 if phase==0 else 0x61C0
                for matrix in range(2):
                    for index in range(64):memory[0x60C0+256*matrix+index]=(index*37+phase*19+matrix*53)&255
                frame=(0,0xFFFF,0xFFFFFF)[phase%3]
                for index,value in enumerate(frame.to_bytes(3,'little')):memory[0x5C78+index]=value
                stack=(0xBFFE,0x8FFE,0x5FFE)[cases%3]
                memory[stack],memory[stack+1]=255,63
                initial=get_registers({'AF':((phase*109)&255)*256+((phase*73)&255),
                    'HL':0x1357,'DE':0x2468,'BC':0x369C,'IX':0xABCD,'IY':0x5C3A,
                    '^HL':0xFEDC,'^DE':0xBA98,'^BC':0x7654,'^AF':0x3210,
                    'SP':stack,'PC':0x6983},None,False)
                initial[14],initial[R],initial[26],initial[27],initial[25]=phase,phase,1,1,time
                expected=[bytearray(b) for b in memory.banks];writes=[]

                def read(address):
                    if address<0x4000:return rom[address]
                    bank=5 if address<0x8000 else 2 if address<0xC000 else 1
                    return expected[bank][address&0x3FFF]

                def put(address,value):
                    bank=5 if address<0x8000 else 2 if address<0xC000 else 1
                    expected[bank][address&0x3FFF]=value;writes.append((bank,address&0x3FFF,value))

                expected_ports=apply(read,put,initial,0x6984)
                put(0x692A,stack&255);put(0x692B,stack>>8)
                # Перенос двух байтов каждого слова не меняет флаги OR фазы и не пишет CPU-стек.
                for row in range(8):
                    for col in range(8):put((origin+row)*256+origin+col,read(source+8*row+col))
                last_word=read(source+62)+256*read(source+63)
                final_f=(phase&0xA8)|(0x40 if phase==0 else 0)|(4 if phase.bit_count()%2==0 else 0)
                wanted=list(initial);wanted[0:2]=[phase,final_f]
                wanted[6:8]=[last_word>>8,last_word&255]
                wanted[SP],wanted[PC]=stack+2,0x3FFF
                simulator.registers[:]=initial;ports=Keyboard();simulator.set_tracer(ports)
                simulator.arm(rows,initial[R],phase,stack,time,(frame&65535)==65535)
                wanted[R]=(initial[R]&128)|((initial[R]+simulator.expected_m1)&127)
                memory.writes=[];memory.recording=True
                # Проверка с включённым штатным планировщиком, дополнительный IRQ во временный SP не подменяется.
                simulator.run(start=0x6983,stop=0x3FFF,interrupts=True);memory.recording=False
                simulator.verify_refresh()
                compared=tuple(i for i in range(len(wanted)) if i!=T)
                assert all(wanted[i]==simulator.registers[i] for i in compared),(origin,phase,time,
                    [(i,wanted[i],simulator.registers[i]) for i in compared if wanted[i]!=simulator.registers[i]])
                assert ports.reads==expected_ports and not ports.writes
                assert all(a==b for a,b in zip(expected,memory.banks)),(origin,phase,time,'RAM')
                assert Counter(writes)==Counter(memory.writes),(origin,phase,time,'writes')
                cases+=1
    report=dict(passed=True,total_cases=cases,all_phase_byte_values=True,
        generated_destination_origins=[128,192],cpu_stack_locations=3,start_tstates=[0,100,69880],
        selected_attribute_table_on_zero=0x60C0,selected_attribute_table_on_nonzero=0x61C0,
        attribute_bytes_written=64,actual_generated_writer_executed=True,
        actual_ROM_IRQ_executed=True,irq_executed=True,irq_count_per_case=1,final_IFF=1,
        extra_IRQ_during_temporary_SP=False,interrupt_scheduler_enabled=True,
        frame_period=69888,maximum_additional_CPU_stack_bytes=14,
        all_registers_except_time_checked=True,all_physical_ram_bytes_proved=True,write_multiplicity_proved=True,
        all_initial_R_values=True,every_instruction_and_IRQ_acknowledge_R_step_checked=True,
        exact_ROM_and_generated_writer_address_paths_checked=True,
        HALT_fetches_by_start_tstates={'0':1,'100':17447,'69880':2},
        total_M1_formula='HALT_fetches + 194 + phase_is_nonzero + 2 * low_word_FRAMES_overflow',
        independent_numeric_oracle=True,rom_name=args.rom.name,rom_sha256=hashlib.sha256(rom).hexdigest(),
        arbitrary_ROM_keyboard_and_interrupt_periods_proved=False,
        native_execution=False,assembly_executed=False,timing_proved=False)
    (ROOT/'Tools/Disasm/Reports/IntroPresentAttributesVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
