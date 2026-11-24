"""Наблюдение SP и страницы музыкального ребёнка IRQ за полный исходный цикл MUZ1.

Документация: ../../../Docs/StationInterrupt.md#музыкальный-sp-и-страница-за-цикл-muz1
"""
from collections import Counter, defaultdict
import contextlib
from hashlib import sha256
import io
import json
from pathlib import Path

import CheckStationIrqD3DBank as parent
from skoolkit.simutils import IFF, PC, SP


ROOT=Path(__file__).resolve().parents[3]


def inspect():
    reports=ROOT/'Tools/Disasm/Reports'
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    setters={row['address'] for region in json.loads(flow_bytes) if region['name']=='Music'
        for row in region['instructions'] if row['operation'].startswith('LD SP,')}
    base_simulator,base_ports=parent.Simulator,parent.BankedPorts
    entries=returns=steps=0
    private_SP=Counter()
    upper_SP=Counter()
    setter_values=defaultdict(Counter)
    ports_written=Counter()
    flag_indices=[0x3101+16*index for index in range(46)]

    class ObservedSimulator(base_simulator):
        def __init__(self,memory,*args,**kwargs):
            super().__init__(memory,*args,**kwargs)
            self.music_active=False
            flags_before=None
            for opcode,operation in enumerate(tuple(self.opcodes)):
                def execute(operation=operation):
                    nonlocal entries,returns,steps,flags_before
                    pc=self.registers[PC]
                    if memory.recording and memory.o7ffd&7==3 and pc==0xDB05:
                        assert not self.music_active and self.registers[SP]==0x9C2B
                        self.music_active=True
                        flags_before=bytes(memory.banks[0][offset] for offset in flag_indices)
                        entries+=1
                    if self.music_active:
                        assert memory.o7ffd==0x13 and self.registers[IFF]==0
                        stack=self.registers[SP]
                        assert stack>=0x4000
                        (upper_SP if stack>=0xC000 else private_SP)[stack]+=1
                        steps+=1
                    was_active=self.music_active
                    operation()
                    if was_active:
                        assert memory.o7ffd==0x13 and self.registers[IFF]==0
                        if pc in setters:setter_values[pc][self.registers[SP]]+=1
                        if self.registers[PC]==0x9B7D:
                            assert self.registers[SP]==0x9C2D
                            assert bytes(memory.banks[0][offset] for offset in flag_indices)==flags_before
                            self.music_active=False
                            returns+=1
                self.opcodes[opcode]=execute

    class ObservedPorts(base_ports):
        def write_port(self,registers,port,value,offset=0):
            if self.memory.cpu.music_active:
                ports_written[port]+=1
                assert port!=0x7FFD
            return super().write_port(registers,port,value,offset)

    parent_path=reports/'StationMusicCycleD3DBankVerification.json'
    previous=parent_path.read_bytes() if parent_path.exists() else None
    parent.Simulator,parent.BankedPorts=ObservedSimulator,ObservedPorts
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            result=parent.check(sequence=True)
        fresh=parent_path.read_bytes()
    finally:
        parent.Simulator,parent.BankedPorts=base_simulator,base_ports
        if previous is not None:parent_path.write_bytes(previous)
    (reports/'StationMusicCycleD3DBankCurrentVerification.json').write_bytes(fresh)
    assert entries==returns==result['sequential_music_calls']==5377
    assert private_SP and upper_SP
    assert set(ports_written)<={0xFFFD,0xBFFD,0xBEFD}
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_script_sha256=sha256(Path(parent.__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_disk_sha256=sha256((ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest(),
        current_parent_report_sha256=sha256(fresh).hexdigest(),
        historical_parent_report_sha256=sha256(previous).hexdigest() if previous is not None else None,
        original_music_calls=entries,ordinary_returns=returns,music_CPU_operations=steps,
        Music_entry_SP=0x9C2B,after_Music_return_SP=0x9C2D,
        page_during_every_observed_music_operation=0x13,IFF_during_observed_music_operations=0,
        private_SP_range=[min(private_SP),max(private_SP)],
        upper_SP_range_in_physical_bank3=[min(upper_SP),max(upper_SP)],
        private_stack_opcode_observations=sum(private_SP.values()),
        upper_stack_opcode_observations=sum(upper_SP.values()),
        observed_SP_setter_results=[dict(PC=pc,observations=sum(values.values()),
            distinct_values=len(values),minimum=min(values),maximum=max(values))
            for pc,values in sorted(setter_values.items())],
        music_OUT_ports=[dict(port=port,count=count) for port,count in sorted(ports_written.items())],
        physical_bank0_Flags_bytes_preserved_after_every_Music_call=46,
        upper_SP_is_physical_bank3_not_bank0=True,
        initialization_and_ISR_input_stack_fixtures_inherited_from_parent=True,
        hardware_PC_word_supplied_by_parent_not_real_IRQ_delivery=True,
        arbitrary_modified_modules_or_all_input_registers_proved=False,
        global_Flags_invariance_or_all_game_paths_proved=False,
        CPU_execution=True,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result=inspect()
    (ROOT/'Tools/Disasm/Reports/StationMusicStackPagingVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('passed','original_music_calls','private_SP_range',
        'upper_SP_range_in_physical_bank3','music_OUT_ports')}))
