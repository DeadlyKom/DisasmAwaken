"""Все физические шаги BAR, границы X и полный договор ApplyFighterStep.

Документация: ../../../Docs/ArchiveEngineAnimation.md#договор-применения-шага-и-проверка-границ
"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from CheckArchiveEngineSource import DISK_OFFSET, PHYSICAL_SIZE, compare_source
from CheckFighterRepeatFlags import Writes
from CheckMusic import ROOT, Simulator, get_registers, PC, SP
from skoolkit.simutils import A, F, R, T
from FighterAssetData import original, decode


def inspect():
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    raw = disk[DISK_OFFSET:DISK_OFFSET+PHYSICAL_SIZE]
    instructions = []
    assert compare_source(raw,instructions_out=instructions) == (1325,653)
    code = dict(instructions)
    bar,banks = original(); _,groups,_,_ = decode(bar,banks)
    allocation = next(row for row in manifest['entries'] if row['slot']==39)
    assert bar == disk[allocation['offset']:allocation['offset']+len(bar)]
    frames = [(group['offset'],i,record['offset']) for group in groups
              for i,record in enumerate(group['records'])]
    assert len(frames)==204
    memory=Writes(65536)
    memory[0x4000:0x4000+len(raw)]=raw
    for base in (0xC000,0xD000):memory[base:base+len(bar)]=bar
    memory[0x7FFE:0x8000]=bytes.fromhex('ff3f')
    cpu=Simulator(memory);cpu.run(start=0x4000,stop=0x4012)
    baseline=bytes(memory)
    cases=0; branches=Counter(); costs=set(); touched=set()
    # Проверка всех исходных кадров и обеих записей с четырьмя кодами стороны, крайними и внутренними положениями.
    for (group,index,offset),(state,bar_base),side,view,relative,other_x,y in product(
            frames,((0x4842,0xC000),(0x4895,0xD000)),(0,1,128,255),
            (0,29,58),(3,15,28),(0,128,255),(0,12,255)):
        memory.recording=False;memory[:]=baseline
        old_x=(view+relative)&255
        opponent=state^0xD7
        for field,value in ((0,side),(15,index),(20,old_x),(21,y),(77,0xA7)):
            memory[state+field]=value
        memory[state+25:state+27]=(bar_base+group+4).to_bytes(2,'little')
        memory[opponent+20]=other_x
        memory[0x4A57]=view
        row=bar[offset:offset+14]
        move_x=int.from_bytes(row[1:3],'little'); move_y=int.from_bytes(row[3:5],'little')
        offset_x=int.from_bytes(row[5:7],'little'); offset_y=int.from_bytes(row[7:9],'little')
        direction=1 if side==0 else -1
        candidate=(old_x+direction*move_x)&255
        next_x=old_x;next_view=view;position_write=False;view_write=False
        edge=False
        if candidate <= view+3:
            edge=True
            if ((candidate+23)&255) < other_x:branch='left_blocked'
            else:
                branch='left_fixed';next_view=max(0,view-1);view_write=view!=0
                next_x=next_view+4;position_write=True
        elif candidate > view+27:
            edge=True
            if ((candidate-23)&255) >= other_x:branch='right_blocked'
            else:
                branch='right_fixed';next_view=min(58,view+1);view_write=view<58
                next_x=next_view+27;position_write=True
        else:
            branch='inside';next_x=candidate;position_write=True
        next_y=(y+move_y)&255
        draw_x=(next_x+direction*offset_x)&255;draw_y=(next_y+offset_y)&255
        row_product=92*((draw_y+11)&255)
        before_scene=(row_product+draw_x)&65535
        destination=(before_scene+0x7700)&65535
        writes=[(state+16,row[0]),(state+80,row[1]),(state+81,row[2])]
        if view_write:writes.append((0x4A57,next_view))
        if position_write:writes.append((state+20,next_x))
        writes += [(state+21,next_y),(state+27,draw_x),(state+28,draw_y),
                   (state+23,row[9]),(state+1,row[10]),(state+2,row[11]),
                   (state+17,row[12]),(state+18,row[13]),
                   (state+3,destination&255),(state+4,destination>>8)]
        expected=bytearray(memory)
        for address,value in writes:expected[address]=value
        initial=get_registers(dict(PC=0x4309,SP=0x7FFE,HL=0x1357,DE=0x247A,BC=0x36C9,
            AF=0xA55A,IX=state,IY=0x5C3A,**{'^HL':0x369C,'^DE':0x47AD,
            '^BC':0x58BE,'^AF':0x69CF}),None,False)
        initial[R]=(cases*73+19)&255
        initial[14],initial[26],initial[27]=(cases^0x80)&255,cases&1,cases%3
        cpu.registers[:]=initial;memory.writes=[];memory.recording=True
        m1=0
        for _ in range(512):
            pc=cpu.registers[PC]
            if pc==0x3FFF:break
            assert pc in code
            m1+=2 if memory[pc] in (0xCB,0xDD,0xED,0xFD) else 1
            cpu.run()
        else:raise AssertionError('Применение шага не вернулось')
        memory.recording=False
        # Проверка полного выхода, флаги ADD HL сохраняют S/Z/PV последнего RL D умножителя.
        wanted=initial.copy()
        wanted[6],wanted[7]=destination>>8,destination&255
        wanted[4],wanted[5]=destination>>8,destination&255
        wanted[2],wanted[3]=0,row[7]
        wanted[A]=0
        wanted[F]=4|((destination>>8)&0x28)|(((before_scene^0x7700^destination)&0x1000)>>8)
        if before_scene+0x7700>65535:wanted[F]|=1
        if edge:wanted[16],wanted[17]=0x48,0x0C
        wanted[R]=(initial[R]&128)|((initial[R]+m1)&127)
        wanted[SP],wanted[PC]=0x8000,0x3FFF
        assert all(value==wanted[i] for i,value in enumerate(cpu.registers) if i!=T), (branch,offset,side,view)
        assert [(address,value) for address,value in memory.writes if not 0x7FFA<=address<=0x7FFD]==writes
        # Проверка оставшейся RAM, временные стековые слова учитываются отдельной допустимой областью.
        assert all(state<=address<state+0x53 or address==0x4A57 or 0x7FFA<=address<=0x7FFD
                   for address,_ in memory.writes)
        expected[0x7FFA:0x7FFE]=memory[0x7FFA:0x7FFE]
        assert bytes(memory)==expected
        touched.update(address for address,_ in memory.writes)
        costs.add(m1);branches[branch]+=1;cases+=1
    assert cases==132192 and set(branches)=={'inside','left_blocked','left_fixed','right_blocked','right_fixed'}
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_source_sha256=sha256((Path(__file__).parent/'CheckFighterRepeatFlags.py').read_bytes()).hexdigest(),
        documented_source_sha256=sha256((ROOT/'Source/ArchiveEngine/ApplyFighterStep.asm').read_bytes()).hexdigest(),
        source_comparison=[1325,653],cases=cases,physical_groups=len(groups),physical_steps=len(frames),
        state_addresses=[0x4842,0x4895],side_codes=[0,1,128,255],ViewColumn_values=[0,29,58],
        relative_PositionX=[3,15,28],opponent_PositionX=[0,128,255],PositionY=[0,12,255],
        branch_cases=dict(branches),observed_M1=sorted(costs),CPU_write_address_union=sorted(touched),
        all_registers_except_T_checked=True,independent_coordinate_and_full_AF_formula=True,
        full_RAM_except_four_stack_bytes_checked=True,exact_nonstack_write_sequence_checked=True,
        saved_external_return_preserved=True,original_opponent_mask_initializer_executed=True,
        original_steps_not_modified=True,all_inputs_or_native_paths_exhausted=False,
        BAR_mapped_as_fixture=True,IRQ_executed=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result=inspect()
    (ROOT/'Tools/Disasm/Reports/FighterStepContractVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('cases','physical_steps','branch_cases','observed_M1')}))
