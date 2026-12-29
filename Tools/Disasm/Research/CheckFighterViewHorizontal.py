"""Полные байтовые домены сдвига окна, AF и сохранение соседних байтов.

Документация: ../../../Docs/ArchiveEngineAnimation.md#договоры-горизонтального-сдвига-окна
Документация: ../../../Docs/ArchiveEngineAnimation.md#договоры-вертикального-сдвига-окна
"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

from CheckArchiveEngineSource import DISK_OFFSET,PHYSICAL_SIZE,compare_source
from CheckFighterRepeatFlags import Writes,cp_flags
from CheckMusic import ROOT,Simulator,get_registers,PC,SP
from skoolkit.simutils import A,F,R,T


def inspect(*,vertical=False):
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    raw=disk[DISK_OFFSET:DISK_OFFSET+PHYSICAL_SIZE]
    assert compare_source(raw)==(1325,653)
    field,maximum=(0x4A55,0x4A53) if vertical else (0x4A57,0x4A4F)
    decrease,decrease_end=(0x4902,0x490C) if vertical else (0x490C,0x4916)
    increase,increase_end=(0x48F5,0x4902) if vertical else (0x48E8,0x48F5)
    memory=Writes(65536);memory[0x4000:0x4000+len(raw)]=raw
    memory[0x7FFE:0x8000]=bytes.fromhex('ff3f');baseline=bytes(memory)
    cpu=Simulator(memory);cases=0;branches=Counter();costs=set()
    probe=Writes(65536);probe[0x3000:0x3003]=bytes.fromhex('320070')
    control=Simulator(probe);control.registers[PC]=0x3000
    probe.writes=[];probe.recording=True;control.run()
    assert probe.writes==[(0x7000,0)]

    def run(left,value,limit,high):
        nonlocal cases
        memory.recording=False
        memory[field:field+2]=bytes([value,high])
        memory[maximum:maximum+2]=bytes([limit,high])
        initial=get_registers(dict(PC=decrease if left else increase,SP=0x7FFE,
            HL=0x1357,DE=0x247A,BC=0x36C9,AF=(cases*73)&65535,IX=0x4842,IY=0x5C3A,
            **{'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF}),None,False)
        initial[R]=(cases*73+19)&255;initial[T]=cases%1000
        initial[14],initial[26],initial[27]=(cases*19)&255,cases&1,cases%3
        cpu.registers[:]=initial;memory.writes=[];memory.recording=True
        for _ in range(8):
            pc=cpu.registers[PC]
            if pc==0x3FFF:break
            assert (decrease<=pc<decrease_end) if left else (increase<=pc<increase_end)
            cpu.run()
        else:raise AssertionError('Сдвиг окна не вернулся')
        memory.recording=False
        wanted=initial.copy()
        if left:
            changed=value!=0;result=value-1 if changed else 0
            flags=(2|(result&0xA8)|(64 if result==0 else 0)
                   |(16 if value&15==0 else 0)|(4 if value==128 else 0)) if changed else 0x44
            m1,cycles=(6,49) if changed else (3,28)
        else:
            changed=value<limit;result=value+1 if changed else value
            flags=(1|(result&0xA8)|(64 if result==0 else 0)
                   |(16 if value&15==15 else 0)|(4 if value==127 else 0)) if changed else cp_flags(value,limit)
            m1,cycles=(7,62) if changed else (4,41)
            wanted[6],wanted[7]=maximum>>8,maximum&255
        wanted[A],wanted[F]=result,flags
        wanted[R]=(initial[R]&128)|((initial[R]+m1)&127)
        wanted[SP],wanted[PC],wanted[T]=0x8000,0x3FFF,initial[T]+cycles
        assert list(cpu.registers)==list(wanted),(left,value,limit,high,flags)
        assert memory.writes==([(field,result)] if changed else [])
        assert memory[field:field+2]==bytes([result,high])
        assert memory[maximum:maximum+2]==bytes([limit,high])
        direction=('decrease_' if left else 'increase_') if vertical else ('left_' if left else 'right_')
        branches[direction+('moved' if changed else 'stopped')]+=1
        costs.add((left,changed,m1,cycles));cases+=1

    for value,high in product(range(256),(0,255)):run(True,value,11 if vertical else 58,high)
    for value,limit,high in product(range(256),range(256),(0,255)):run(False,value,limit,high)
    expected=bytearray(baseline)
    expected[field:field+2]=expected[maximum:maximum+2]=bytes([255,255])
    assert bytes(memory)==expected and cases==131584
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_source_sha256=sha256((Path(__file__).parent/'CheckFighterRepeatFlags.py').read_bytes()).hexdigest(),
        source_sha256={name:sha256((ROOT/'Source/ArchiveEngine'/name).read_bytes()).hexdigest()
                       for name in (('DecreaseViewY.asm','IncreaseViewY.asm') if vertical
                                    else ('MoveViewLeft.asm','MoveViewRight.asm'))},
        source_comparison=[1325,653],cases=cases,branch_cases=dict(branches),
        axis='vertical' if vertical else 'horizontal',field_address=field,maximum_address=maximum,
        field_byte_values=list(range(256)),maximum_low_byte_values=list(range(256)),
        adjacent_byte_role='FArchiveEngineScene.VerticalGap' if vertical else 'ViewColumn.High',
        adjacent_byte_and_maximum_high_values=[0,255],increasing_full_low_byte_cartesian_domain=True,
        all_registers_including_T_R_I_IFF_IM_checked=True,exact_full_AF_formula=True,
        exact_CPU_write_sequence_checked=True,same_value_write_observer_control=True,
        final_full_RAM_checked=True,adjacent_byte_and_both_maximum_bytes_unchanged=True,
        branch_costs=[dict(decreasing=left,moved=moved,M1=m1,base_cycles=cycles)
                      for left,moved,m1,cycles in sorted(costs)],
        all_AF_R_high_byte_and_hardware_state_combinations_exhausted=False,
        contention_IRQ_and_NMI_excluded=True,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    assert sys.argv[1:] in ([],['--vertical'])
    vertical=bool(sys.argv[1:])
    result=inspect(vertical=vertical)
    filename='FighterViewVerticalVerification.json' if vertical else 'FighterViewHorizontalVerification.json'
    (ROOT/'Tools/Disasm/Reports'/filename).write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('cases','branch_cases','branch_costs')}))
