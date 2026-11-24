"""Отдельный договор AccumulateVerticalOffset с произвольным входным B и полным AF.

Документация: ../../../Docs/ArchiveEngineAnimation.md#договор-накопления-вертикального-кандидата
"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from CheckArchiveEngineSource import DISK_OFFSET,PHYSICAL_SIZE,compare_source
from CheckFighterRepeatFlags import Writes,cp_flags
from CheckMusic import ROOT,Simulator,get_registers,PC,SP
from skoolkit.simutils import A,F,R,T


def inspect():
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    raw=disk[DISK_OFFSET:DISK_OFFSET+PHYSICAL_SIZE]
    assert compare_source(raw)==(1325,653)
    memory=Writes(65536);memory[0x4000:0x4000+len(raw)]=raw
    memory[0x7FFE:0x8000]=bytes.fromhex('ff3f');expected_memory=bytearray(memory)
    cpu=Simulator(memory);cases=0;paths=Counter();costs=set()
    probe=Writes(65536);probe[0x3000:0x3003]=bytes.fromhex('320070')
    control=Simulator(probe);control.registers[PC]=0x3000
    probe.writes=[];probe.recording=True;control.run()
    assert probe.writes==[(0x7000,0)]

    def run(state,draw_y,height,previous,limit):
        nonlocal cases
        memory.recording=False
        old_offset=(cases*73+0xA5)&255
        for address,value in ((state+28,draw_y),(state+18,height),(0x4A53,limit),
                              (0x4A54,0xD5),(0x4A55,old_offset)):
            memory[address]=value;expected_memory[address]=value
        initial=get_registers(dict(PC=0x41CE,SP=0x7FFE,HL=0x1357,DE=0x247A,
            BC=(previous<<8)|0x9C,AF=(cases*73)&65535,IX=state,IY=0x5C3A,
            **{'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF}),None,False)
        initial[R]=(cases*73+19)&255;initial[T]=cases%1000
        initial[14],initial[26],initial[27]=(cases*19)&255,cases&1,cases%3
        cpu.registers[:]=initial;memory.writes=[];memory.recording=True
        for _ in range(32):
            pc=cpu.registers[PC]
            if pc==0x3FFF:break
            assert 0x41CE<=pc<0x41E9
            cpu.run()
        else:raise AssertionError('Накопитель не вернулся')
        memory.recording=False
        bottom=(draw_y+height)&255;wanted=initial.copy();wanted[3]=draw_y
        writes=[]
        if bottom<166:
            result=bottom;flags=cp_flags(bottom,166);m1,cycles=8,64;path='below_threshold'
        else:
            raw_candidate=bottom-166;from_limit=raw_candidate>=limit
            result=min(raw_candidate,limit);flags=cp_flags(result,previous)
            wanted[6],wanted[7]=0x4A,0x53
            if result>=previous:
                wanted[2]=result;writes=[(0x4A55,result)];expected_memory[0x4A55]=result
                m1,cycles=(18,132) if from_limit else (17,130)
                path='limit_written' if from_limit else 'raw_written'
            else:
                m1,cycles=(15,111) if from_limit else (14,109)
                path='limit_retained' if from_limit else 'raw_retained'
        wanted[A],wanted[F]=result,flags
        wanted[R]=(initial[R]&128)|((initial[R]+m1)&127)
        wanted[SP],wanted[PC],wanted[T]=0x8000,0x3FFF,initial[T]+cycles
        assert list(cpu.registers)==list(wanted),(draw_y,height,previous,limit,path)
        assert memory.writes==writes
        assert memory[0x4A55]==expected_memory[0x4A55]
        assert bool(cpu.registers[F]&1)==(not writes)
        paths[path]+=1;costs.add((path,m1,cycles));cases+=1

    # Все пары DrawY и FrameHeight при четырёх прежних максимумах и исходном пределе 11.
    for state,dy,height,previous in product((0x4842,0x4895),range(256),range(256),(0,11,89,255)):
        run(state,dy,height,previous,11)
    # Все байтовые нижние строки и прежние максимумы при четырёх разных пределах.
    for bottom,previous,limit in product(range(256),range(256),(0,11,89,255)):
        run(0x4842,bottom,0,previous,limit)
    # Полное произведение 90 возможных сырых кандидатов и всех байтов предела в обеих записях.
    for state,candidate,limit,previous in product((0x4842,0x4895),range(90),range(256),(0,11,89,255)):
        run(state,candidate+166,0,previous,limit)
    assert cases==970752 and len(paths)==5 and bytes(memory)==expected_memory
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_source_sha256=sha256((Path(__file__).parent/'CheckFighterRepeatFlags.py').read_bytes()).hexdigest(),
        documented_source_sha256=sha256((ROOT/'Source/ArchiveEngine/AccumulateVerticalOffset.asm').read_bytes()).hexdigest(),
        constant_source_sha256=sha256((ROOT/'Includes/Const/ArchiveEngine.inc').read_bytes()).hexdigest(),
        source_comparison=[1325,653],cases=cases,paths=dict(paths),
        full_DrawY_FrameHeight_domain_previous_values=[0,11,89,255],full_DrawY_FrameHeight_domain_limit=11,
        full_bottom_previous_domain_limits=[0,11,89,255],full_raw_candidate_limit_domain_previous_values=[0,11,89,255],
        state_addresses=[0x4842,0x4895],MaxVertical_high_prepared=0xD5,old_VerticalOffset_varies_by_case=True,
        all_registers_including_T_R_I_IFF_IM_checked=True,independent_full_AF_formula=True,
        exact_CPU_write_sequence_checked=True,Carry_set_iff_no_VerticalOffset_write=True,
        same_value_write_observer_control=True,final_full_RAM_checked=True,
        own_stack_and_port_writes=0,
        branch_costs=[dict(path=path,M1=m1,base_cycles=cycles) for path,m1,cycles in sorted(costs)],
        full_DrawY_FrameHeight_previous_limit_AF_R_cartesian_domain_exhausted=False,
        contention_IRQ_and_NMI_excluded=True,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result=inspect()
    (ROOT/'Tools/Disasm/Reports/FighterVerticalAccumulatorVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('cases','paths','branch_costs')}))
