"""Прямой договор CompareFighterPositions, все X и ветвь разных Y с сохранением входных C/IX.

Документация: ../../../Docs/ArchiveEngineAnimation.md#прямой-договор-сравнения-положений
"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from CheckArchiveEngineSource import DISK_OFFSET,PHYSICAL_SIZE,compare_source
from CheckFighterRepeatFlags import Writes,cp_flags
from CheckFighterViewReconcile import changed_flags
from CheckMusic import ROOT,Simulator,get_registers,PC,SP
from skoolkit.simutils import A,F,R,T


def inspect():
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    raw=disk[DISK_OFFSET:DISK_OFFSET+PHYSICAL_SIZE];instructions=[]
    assert compare_source(raw,instructions_out=instructions)==(1325,653)
    code=dict(instructions)
    memory=Writes(65536);memory[0x4000:0x4000+len(raw)]=raw
    memory[0x7FFE:0x8000]=bytes.fromhex('ff3f');memory[0x4A55]=0xA5
    expected_memory=bytearray(memory);cpu=Simulator(memory)
    cases=0;paths=Counter();ix_cases=Counter();costs=set();stack_addresses=set()
    turn_now={0,1,2,4,9,11}

    def run(first,second,y1,y2,*,movement=(0,0),sides=(0,1),actions=(3,3)):
        nonlocal cases
        memory.recording=False
        for state,x,y,moved,side,action in zip((0x4842,0x4895),(first,second),(y1,y2),movement,sides,actions):
            for field,value in ((0,side),(5,action),(20,x),(21,y),(80,moved),(81,0xA5),(82,0xA5)):
                memory[state+field]=value;expected_memory[state+field]=value
        initial_c=(cases*73+0xC9)&255;initial_ix=(cases*257+0xABCD)&65535
        initial_hl=(cases*257+0x1357)&65535
        initial=get_registers(dict(PC=0x4178,SP=0x7FFE,HL=initial_hl,DE=0x247A,
            BC=0x3600|initial_c,AF=(cases*73)&65535,IX=initial_ix,IY=0x5C3A,
            **{'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF}),None,False)
        initial[R]=(cases*73+19)&255;initial[14]=(cases*19)&255
        initial[26],initial[27]=cases&1,cases%3
        writes=[];ix=initial_ix;ix_kind='input'
        if y1==y2:
            out_b,out_c=second,first;distance=abs(first-second)
            if distance>=5:af=(distance,cp_flags(distance,5));path='same_Y_far';own_m1=15
            else:
                direction=1 if first>=second else -1
                if movement[0]:writes.append((0x4856,(first+direction)&255))
                if movement[1]:
                    new_second,flags=changed_flags(second,direction<0)
                    writes.append((0x48A9,new_second));af=(new_second,flags)
                else:af=(0,0x44)
                path='same_Y_close';own_m1=22+4*(bool(movement[0])+bool(movement[1]))
        else:
            out_b,out_c=second,initial_c;af=(first,cp_flags(first,second));path='different_Y';own_m1=None
            for ordinal in (1,0):
                own,other=(first,second)[ordinal],(first,second)[1-ordinal]
                if bool(sides[ordinal])!=(own<other):continue
                state=(0x4842,0x4895)[ordinal];action=actions[ordinal]
                ix=state;ix_kind='first' if ordinal==0 else 'second'
                if action==34:result=(34,cp_flags(34,34))
                elif action==35:result=(35,cp_flags(35,35))
                elif action in turn_now:
                    writes.append((state+5,34));result=(34,cp_flags(action,action))
                else:
                    writes.append((state+82,1));result=(1,cp_flags(action,11))
                if ordinal==0:af=result
        for address,value in writes:expected_memory[address]=value
        cpu.registers[:]=initial;memory.writes=[];memory.recording=True;m1=0
        for _ in range(256):
            pc=cpu.registers[PC]
            if pc==0x3FFF:break
            assert pc in code
            m1+=2 if memory[pc] in (0xCB,0xDD,0xED,0xFD) else 1
            cpu.run()
        else:raise AssertionError('Сравнение положений не вернулось')
        memory.recording=False
        if own_m1 is not None:assert m1==own_m1
        wanted=initial.copy();wanted[2],wanted[3]=out_b,out_c
        wanted[A],wanted[F]=af;wanted[8],wanted[9]=ix>>8,ix&255
        wanted[R]=(initial[R]&128)|((initial[R]+m1)&127)
        wanted[SP],wanted[PC]=0x8000,0x3FFF
        assert all(value==wanted[i] for i,value in enumerate(cpu.registers) if i!=T),(path,first,second,movement,sides,actions)
        assert [(address,value) for address,value in memory.writes if not 0x7FFA<=address<=0x7FFD]==writes
        assert all(address in (0x4856,0x48A9,0x4847,0x489A,0x4894,0x48E7)
                   or 0x7FFA<=address<=0x7FFD for address,_ in memory.writes)
        expected_memory[0x7FFA:0x7FFE]=memory[0x7FFA:0x7FFE]
        assert memory[0x4A55]==0xA5 and memory[0x7FFE:0x8000]==bytes.fromhex('ff3f')
        stack_addresses.update(address for address,_ in memory.writes if 0x7FFA<=address<=0x7FFD)
        paths[path]+=1;ix_cases[ix_kind]+=1;costs.add((path,m1));cases+=1

    # Все пары X и четыре характерных кода MoveX.Low у каждого бойца.
    for first,second,m1,m2 in product(range(256),range(256),(0,1,128,255),(0,1,128,255)):
        run(first,second,8,8,movement=(m1,m2))
    # Полные байтовые запросы при разных Y, включая оба порядка сравнения Y.
    pairs=((0,0),(0,1),(34,38),(34,39),(38,34),(39,34),(255,255))
    for (first,second),s1,s2,action,ys in product(pairs,(0,1,128,255),(0,1,128,255),range(256),((8,9),(9,8))):
        run(first,second,*ys,sides=(s1,s2),actions=(action,(action*73+19)&255))
    # Все пары Y при одинаковых X и сторонах, не требующих разворота, проверяют сохранение входного IX.
    for y1,y2 in product(range(256),repeat=2):run(20,20,y1,y2,sides=(1,1))
    assert cases==1171456 and bytes(memory)==expected_memory
    assert stack_addresses==set(range(0x7FFA,0x7FFE))
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_source_sha256={name:sha256((Path(__file__).parent/name).read_bytes()).hexdigest()
            for name in ('CheckFighterRepeatFlags.py','CheckFighterViewReconcile.py')},
        documented_source_sha256=sha256((ROOT/'Source/ArchiveEngine/CompareFighterPositions.asm').read_bytes()).hexdigest(),
        constant_source_sha256=sha256((ROOT/'Includes/Const/ArchiveEngine.inc').read_bytes()).hexdigest(),
        source_comparison=[1325,653],cases=cases,paths=dict(paths),IX_result_cases=dict(ix_cases),
        same_Y_full_X_pair_domain_movement_codes=[0,1,128,255],different_Y_both_orders=True,
        full_Y_pair_domain_fixed_X=20,full_Y_pair_domain_sides=[1,1],
        different_Y_all_Request_values_with_permuted_second=True,
        initial_HL_IX_and_C_varied_by_case=True,all_registers_except_T_checked=True,
        exact_nonstack_write_sequence_checked=True,final_full_RAM_checked=True,
        VerticalOffset_unchanged=True,external_return_preserved=True,
        stack_write_addresses=sorted(stack_addresses),observed_M1_by_path=sorted(costs),
        full_position_movement_side_request_register_cartesian_space_exhausted=False,
        IRQ_executed=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result=inspect()
    (ROOT/'Tools/Disasm/Reports/FighterPositionCompareVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('cases','paths','IX_result_cases','observed_M1_by_path')}))
