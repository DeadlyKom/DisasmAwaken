"""Составной договор ReconcileCombatView, байтовый максимум и побочные ветви положения.

Документация: ../../../Docs/ArchiveEngineAnimation.md#составной-договор-согласования-окна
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


def logical(value):
    return (value&0xA8)|(64 if value==0 else 0)|(4 if value.bit_count()%2==0 else 0)


def changed_flags(value,increase):
    result=(value+(1 if increase else -1))&255
    flags=(result&0xA8)|(64 if result==0 else 0)
    if increase:flags|=(16 if value&15==15 else 0)|(4 if value==127 else 0)
    else:flags|=2|(16 if value&15==0 else 0)|(4 if value==128 else 0)
    return result,flags


def inspect():
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    raw=disk[DISK_OFFSET:DISK_OFFSET+PHYSICAL_SIZE];instructions=[]
    assert compare_source(raw,instructions_out=instructions)==(1325,653)
    code=dict(instructions)
    memory=Writes(65536);memory[0x4000:0x4000+len(raw)]=raw
    memory[0x7FFE:0x8000]=bytes.fromhex('ff3f');baseline=bytes(memory)
    cpu=Simulator(memory);cases=0;paths=Counter();costs=set();stack_addresses=set()
    turn_now={0,1,2,4,9,11}

    def run(bottom1,bottom2,limit,*,positions=(20,20),same_y=True,movement=(0,0),
            sides=(0,1),actions=(3,3),heights=(0,0)):
        nonlocal cases
        memory.recording=False;memory[:]=baseline
        draw_y=tuple((bottom-height)&255 for bottom,height in zip((bottom1,bottom2),heights))
        for state,x,y,moved,side,action,dy,height in zip((0x4842,0x4895),positions,
                (8,8 if same_y else 9),movement,sides,actions,draw_y,heights):
            for field,value in ((0,side),(5,action),(20,x),(21,y),(28,dy),(18,height),
                                (80,moved),(81,0xA5),(82,0xA5)):
                memory[state+field]=value
        memory[0x4A53:0x4A57]=bytes([limit,0xD5,0xA5,0xA7])
        maximum=0;writes=[];hl=0x1357
        for bottom in (bottom1,bottom2):
            if bottom>=166:
                hl=0x4A53;candidate=min(bottom-166,limit)
                if candidate>=maximum:
                    maximum=candidate;writes.append((0x4A55,candidate))
        ix=0x4895
        if maximum:
            out_b,out_c=maximum,draw_y[1];af=(maximum,logical(maximum));path='vertical_nonzero'
        else:
            writes.append((0x4A55,0))
            first,second=positions
            if same_y:
                out_b,out_c=second,first
                distance=abs(first-second)
                if distance>=5:af=(distance,cp_flags(distance,5));path='same_Y_far'
                else:
                    direction=1 if first>=second else -1
                    if movement[0]:writes.append((0x4856,(first+direction)&255))
                    if movement[1]:
                        new_second,flags=changed_flags(second,direction<0)
                        writes.append((0x48A9,new_second));af=(new_second,flags)
                    else:af=(0,0x44)
                    path='same_Y_close'
            else:
                out_b,out_c=second,draw_y[1];path='different_Y_facing'
                af=(first,cp_flags(first,second))
                # Проверка стороны выполняется сначала для второго бойца, затем для первого.
                for ordinal in (1,0):
                    own,other=positions[ordinal],positions[1-ordinal]
                    if bool(sides[ordinal])!=(own<other):continue
                    state=(0x4842,0x4895)[ordinal];action=actions[ordinal]
                    if action==34:result=(34,cp_flags(34,34))
                    elif action==35:result=(35,cp_flags(35,35))
                    elif action in turn_now:
                        writes.append((state+5,34));result=(34,cp_flags(action,action))
                    else:
                        writes.append((state+82,1));result=(1,cp_flags(action,11))
                    if ordinal==0:ix=0x4842;af=result
        expected=bytearray(memory)
        for address,value in writes:expected[address]=value
        initial=get_registers(dict(PC=0x415D,SP=0x7FFE,HL=0x1357,DE=0x247A,BC=0x36C9,
            AF=(cases*73)&65535,IX=0xABCD,IY=0x5C3A,**{'^HL':0x369C,'^DE':0x47AD,
            '^BC':0x58BE,'^AF':0x69CF}),None,False)
        initial[R]=(cases*73+19)&255;initial[14]=(cases*19)&255
        initial[26],initial[27]=cases&1,cases%3
        cpu.registers[:]=initial;memory.writes=[];memory.recording=True;m1=0;comparison_calls=0
        for _ in range(512):
            pc=cpu.registers[PC]
            if pc==0x3FFF:break
            assert pc in code
            comparison_calls+=pc==0x4178
            m1+=2 if memory[pc] in (0xCB,0xDD,0xED,0xFD) else 1
            cpu.run()
        else:raise AssertionError('Согласование окна не вернулось')
        memory.recording=False
        wanted=initial.copy();wanted[6],wanted[7]=hl>>8,hl&255
        wanted[2],wanted[3]=out_b,out_c;wanted[A],wanted[F]=af
        wanted[8],wanted[9]=ix>>8,ix&255;wanted[SP],wanted[PC]=0x8000,0x3FFF
        wanted[R]=(initial[R]&128)|((initial[R]+m1)&127)
        assert all(value==wanted[i] for i,value in enumerate(cpu.registers) if i!=T),(path,bottom1,bottom2,positions,sides,actions)
        assert comparison_calls==int(maximum==0)
        assert [(address,value) for address,value in memory.writes if not 0x7FF8<=address<=0x7FFD]==writes
        assert all(address==0x4A55 or address in (0x4856,0x48A9,0x4847,0x489A,0x4894,0x48E7)
                   or 0x7FF8<=address<=0x7FFD for address,_ in memory.writes)
        expected[0x7FF8:0x7FFE]=memory[0x7FF8:0x7FFE]
        assert bytes(memory)==expected
        stack_addresses.update(address for address,_ in memory.writes if 0x7FF8<=address<=0x7FFD)
        costs.add(m1);paths[path]+=1;cases+=1

    # Полное произведение двух байтов нижней строки для четырёх разных ограничителей.
    for first,second,limit in product(range(256),range(256),(0,11,89,255)):run(first,second,limit)
    # Полное произведение X обоих бойцов и всех признаков наличия движения при одинаковых Y.
    for first,second,m1,m2 in product(range(256),range(256),(0,1),(0,1)):
        run(0,0,11,positions=(first,second),movement=(m1,m2))
    # Все байтовые коды запросов при разных Y и обоих порядках X, включая ненулевые старшие биты стороны.
    pairs=((0,0),(0,1),(34,38),(34,39),(38,34),(39,34),(255,255))
    for positions,s1,s2,action in product(pairs,(0,1,128,255),(0,1,128,255),range(256)):
        run(0,0,11,positions=positions,same_y=False,sides=(s1,s2),actions=(action,(action*73+19)&255))
    # Проверка оборачивания DrawY+FrameHeight, прежние домены нижних строк не заменяются обычной суммой.
    for first,second,limit in product((0,166,167,177,255),repeat=3):
        if limit not in (0,255):continue
        run(first,second,limit,heights=(20,128))
    assert cases==553010 and stack_addresses==set(range(0x7FF8,0x7FFE))
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_source_sha256=sha256((Path(__file__).parent/'CheckFighterRepeatFlags.py').read_bytes()).hexdigest(),
        documented_source_sha256=sha256((ROOT/'Source/ArchiveEngine/ReconcileCombatView.asm').read_bytes()).hexdigest(),
        source_comparison=[1325,653],cases=cases,paths=dict(paths),observed_M1=sorted(costs),
        vertical_bottom_pair_full_byte_domain_limits=[0,11,89,255],
        same_Y_full_X_pair_and_low_movement_presence_domain=True,
        different_Y_all_Request_values=True,different_Y_side_codes=[0,1,128,255],
        separate_wrapped_height_cases=50,nonzero_initial_VerticalOffset=0xA5,
        upper_MaxVertical_and_Unknown0B_prepared=[0xD5,0xA7],
        all_registers_except_T_checked=True,independent_full_AF_and_data_write_formula=True,
        exact_nonstack_write_sequence_checked=True,full_RAM_except_six_stack_bytes_checked=True,
        external_return_preserved=True,stack_write_addresses=sorted(stack_addresses),
        full_scene_and_fighter_cartesian_input_space_exhausted=False,
        IRQ_executed=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result=inspect()
    (ROOT/'Tools/Disasm/Reports/FighterViewReconcileVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('cases','paths','observed_M1')}))
