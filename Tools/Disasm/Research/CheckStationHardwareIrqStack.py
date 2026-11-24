"""Аппаратная модель PUSH PC и IM2 в достигнутом открытии корабельных панелей.

Документация: ../../../Docs/StationInterrupt.md#аппаратный-push-pc-в-достигнутых-панелях
"""
from collections import Counter
import contextlib
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path

import CheckAwakenBasicRun as boot
import CheckStationPreviewStackOrigin as scenario
from CheckBootBankFileReads import check_intro_transition
from skoolkit.simutils import I, IFF, IM, PC, SP


ROOT=Path(__file__).resolve().parents[3]


def inspect():
    base=boot.Simulator
    events=[]
    mouse=None
    text_count_releases=0

    def physical(address,page):
        assert 0x4000<=address<=0xFFFF
        return (5 if address<0x8000 else 2 if address<0xC000 else page&7,address&0x3FFF)

    class ObservedSimulator(base):
        def __init__(self,memory,*args,**kwargs):
            super().__init__(memory,*args,**kwargs)
            self.station_irq=None
            for opcode,operation in enumerate(tuple(self.opcodes)):
                def execute(operation=operation):
                    nonlocal text_count_releases
                    self.observe_resume()
                    if mouse is not None and self.registers[PC]==0xE124 and memory.o7ffd&7==4:
                        mouse.buttons=255
                        text_count_releases+=1
                    operation()
                    self.observe_resume()
                self.opcodes[opcode]=execute

        def peek(self,address):
            # Прямое наблюдение банков не добавляет чтений в ресурсные трассы родительского сценария.
            if address<0x4000:return self.memory.memory[0][address]
            bank,offset=physical(address,self.memory.o7ffd)
            return self.memory.banks[bank][offset]

        def flags(self):
            return bytes(self.memory.banks[0][0x3101+16*index] for index in range(46))

        def observe_resume(self):
            current=self.station_irq
            if current is None:return
            if self.registers[PC]==current['return_PC'] and self.registers[SP]==current['SP_before']:
                assert self.memory.o7ffd==current['page_before']
                assert self.registers[IFF]==1
                assert self.flags().hex()==current['Flags_bank0_before_hex']
                current.update(resumed_PC=self.registers[PC],resumed_SP=self.registers[SP],
                    resumed_page=self.memory.o7ffd,Flags_bank0_preserved=True)
                self.station_irq=None

        def accept_interrupt(self,registers,memory,prev_pc):
            self.observe_resume()
            before_PC,before_SP=registers[PC],registers[SP]
            page=memory.o7ffd
            mode,high,enabled=registers[IM],registers[I],registers[IFF]
            accepted=super().accept_interrupt(registers,memory,prev_pc)
            if accepted and mode==2 and registers[PC]==0x8181:
                assert enabled==1 and high==0x80
                assert [self.peek(address) for address in (0x80FF,0x8100)]==[0x81,0x81]
                assert [self.peek(address) for address in (0x8181,0x8182,0x8183)]==[0xC3,0xEA,0x9A]
                assert self.station_irq is None
                first=(before_SP-2)&0xFFFF
                second=(before_SP-1)&0xFFFF
                assert registers[SP]==first
                assert self.peek(first)+256*self.peek(second)==before_PC
                assert registers[IFF]==0
                locations=[physical(address,page) for address in (first,second)]
                assert not any(bank==0 and offset in {0x3101+16*index for index in range(46)}
                    for bank,offset in locations)
                row=dict(previous_instruction_PC=prev_pc,return_PC=before_PC,
                    SP_before=before_SP,SP_after_hardware_PUSH=registers[SP],page_before=page,
                    IM=mode,I=high,vector_word_addresses=[0x80FF,0x8100],IM2_target=0x8181,
                    vector_JP_target=0x9AEA,
                    hardware_word=[dict(CPU_address=address,physical_bank=bank,bank_offset=offset)
                        for address,(bank,offset) in zip((first,second),locations)],
                    borrowed_FillWindowBody_chain=0xA104<=before_SP<=0xA114,
                    Flags_bank0_before_hex=self.flags().hex())
                events.append(row)
                self.station_irq=row
            return accepted

    reports=ROOT/'Tools/Disasm/Reports'
    parent_path=reports/'StationPreviewDescriptionStackVerification.json'
    previous=parent_path.read_bytes()
    profile=json.loads(previous)
    assert profile['passed'] and profile['script_sha256']==sha256(Path(scenario.__file__).read_bytes()).hexdigest()
    first=profile['input_mouse_ports']
    second=profile['description_input_ports']
    assert second['release_on_count_entry']
    frame_results=[]

    def natural_input(cpu,ports,basic,dos,set_rom,*,mark_context):
        nonlocal mouse
        assert not mark_context

        class MousePorts(boot.BasicReadPorts):
            buttons=255
            x,y=first['X'],first['Y']

            def read_port(self,registers,port,offset=0):
                if registers[PC]>=0x4000:
                    if port==0xFADF:return self.buttons
                    if port==0xFBDF:return self.x
                    if port==0xFFDF:return self.y
                return super().read_port(registers,port,offset)

        mouse=MousePorts(cpu.memory)
        for key,value in vars(ports).items():
            if key!='memory':setattr(mouse,key,deepcopy(value))
        cpu.set_tracer(mouse)
        for stage in (first,second):
            mouse.x,mouse.y=stage['X'],stage['Y']
            for button in stage['buttons']:
                mouse.buttons=button
                cpu.run(0x9A81,0x9A81,interrupts=True)
                assert (cpu.registers[SP],cpu.memory.o7ffd)==(0x5FFF,0x10)
                frame_results.append(dict(button=button,SP=cpu.registers[SP],page=cpu.memory.o7ffd))
        return dict(PC=cpu.registers[PC],SP=cpu.registers[SP],page=cpu.memory.o7ffd)

    basic=(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos=(ROOT/'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    boot.Simulator=ObservedSimulator
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            underlying=check_intro_transition(basic,dos,0,mark_context=False,flight_check=natural_input)
    finally:
        boot.Simulator=base
    assert parent_path.read_bytes()==previous
    assert text_count_releases==2 and len(frame_results)==15
    assert events and all('resumed_SP' in row for row in events)
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        scenario_sha256=sha256(Path(scenario.__file__).read_bytes()).hexdigest(),
        BASIC_loader_sha256=sha256(Path(boot.__file__).read_bytes()).hexdigest(),
        CPU_model_sha256=sha256((ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/simulator.py').read_bytes()).hexdigest(),
        original_disk_sha256=sha256((ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest(),
        reference_input_profile_report_sha256=sha256(previous).hexdigest(),
        historical_profile_used_only_for_mouse_port_sequence=True,
        old_local_price_stack_proofs_not_modified_or_used_as_current_proofs=True,
        BASIC_ROM_sha256=sha256(basic).hexdigest(),TRDOS_ROM_sha256=sha256(dos).hexdigest(),
        underlying_ROM_result_sha256=sha256(json.dumps(underlying,sort_keys=True).encode()).hexdigest(),
        completed_station_frames=underlying['completed_station_frames']+len(frame_results),
        mouse_frames=frame_results,text_count_port_releases=text_count_releases,
        accepted_station_IM2_interrupts=len(events),events=events,
        pre_IRQ_SP_counts=[dict(SP=sp,count=count) for sp,count in sorted(Counter(row['SP_before'] for row in events).items())],
        physical_hardware_write_counts=[dict(bank=bank,count=count) for bank,count in sorted(Counter(
            word['physical_bank'] for row in events for word in row['hardware_word']).items())],
        borrowed_fill_chain_interrupts=sum(row['borrowed_FillWindowBody_chain'] for row in events),
        all_observed_hardware_words_outside_physical_Flags=True,
        all_observed_IRQs_restore_SP_PC_page_and_Flags=True,
        CPU_accept_interrupt_not_replaced_by_manual_PC_or_stack_fixture=True,
        emulator_bus_vector_byte_is_FF=True,
        all_possible_interrupt_phases_or_NMI_proved=False,
        real_hardware_timing_or_native_execution_proved=False,
        CPU_execution=True,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result=inspect()
    (ROOT/'Tools/Disasm/Reports/StationHardwareIrqStackVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('passed','accepted_station_IM2_interrupts',
        'borrowed_fill_chain_interrupts','pre_IRQ_SP_counts','physical_hardware_write_counts')}))
