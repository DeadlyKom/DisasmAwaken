"""Договор проверки стороны выбранного бойца на исходных байтах ENGINE.

Документация: ../../../Docs/ArchiveEngineAnimation.md#договор-проверки-стороны-второго-бойца
Дополнительный договор: ../../../Docs/ArchiveEngineAnimation.md#договор-проверки-стороны-первого-бойца
"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
import argparse
from pathlib import Path
from CheckArchiveEngineSource import ROOT,DISK_OFFSET,PHYSICAL_SIZE,compare_source
from CheckFighterRepeatFlags import Writes,cp_flags
from CheckMusic import Simulator,get_registers,PC,SP
from skoolkit.simutils import A,F,R,T


def inspect(first=False):
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    raw=disk[DISK_OFFSET:DISK_OFFSET+PHYSICAL_SIZE]
    assert compare_source(raw)==(1325,653)
    memory=Writes(65536);memory[0x4000:0x4000+len(raw)]=raw
    memory[0x7FFE:0x8000]=bytes.fromhex('ff3f');expected=bytearray(memory)
    cpu=Simulator(memory);cases=0;paths=Counter();costs=set()
    immediate=(0,1,2,4,9,11)
    state=0x4842 if first else 0x4895
    entry=0x4105 if first else 0x40DA
    end=0x4130 if first else 0x4105
    fighter="First" if first else "Second"

    def run(first_x,second_x,side,action,pending):
        nonlocal cases
        memory.recording=False
        for address,value in ((0x4856,first_x),(0x48A9,second_x),(state,side),
                              (state+5,action),(state+82,pending)):
            memory[address]=value;expected[address]=value
        initial=get_registers(dict(PC=entry,SP=0x7FFE,HL=0x1357,DE=0x247A,
            BC=0x36C9,AF=(cases*73)&65535,IX=0x5C22,IY=0x5C3A,
            **{'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF}),None,False)
        initial[R]=(cases*73+19)&255;initial[T]=cases%1000
        initial[14]=(cases*19)&255;initial[26],initial[27]=cases&1,cases%3
        cpu.registers[:]=initial;memory.writes=[];memory.recording=True
        for _ in range(48):
            pc=cpu.registers[PC]
            if pc==0x3FFF:break
            assert entry<=pc<end or 0x4130<=pc<0x415D
            cpu.run()
        else:raise AssertionError('Проверка стороны не вернулась')
        memory.recording=False
        own_x,other_x=(first_x,second_x) if first else (second_x,first_x)
        call=bool(side)==(own_x<other_x)
        writes=[];out_a=own_x;flags=cp_flags(own_x,other_x)
        m1=9;cycles=80 if side else 85
        if call:
            return_pc=(0x411C if side else 0x412E) if first else (0x40F1 if side else 0x4103)
            # Наблюдатель Simulator записывает слово младшим байтом вперёд, это не порядок шинных циклов Z80.
            writes=[(0x7FFC,return_pc&255),(0x7FFD,return_pc>>8)]
            if action in (34,35):
                out_a=action;flags=0x62
                child_m1,child_cycles=(4,37) if action==34 else (6,49)
                path='called_already_turning'
            elif action in immediate:
                out_a=34;flags=cp_flags(action,action);writes.append((state+5,34))
                n=immediate.index(action);child_m1,child_cycles=12+2*n,98+14*n
                path='called_immediate'
            else:
                out_a=1;flags=cp_flags(action,11);writes.append((state+82,1))
                child_m1,child_cycles=22,163;path='called_deferred'
            m1=child_m1+(12 if side else 13)
            cycles=child_cycles+(106 if side else 123)
        else:path='not_called'
        wanted=initial.copy();wanted[A],wanted[F]=out_a,flags
        wanted[2]=other_x
        if call:wanted[8],wanted[9]=state>>8,state&255
        wanted[R]=(initial[R]&128)|((initial[R]+m1)&127)
        wanted[SP],wanted[PC],wanted[T]=0x8000,0x3FFF,initial[T]+cycles
        assert list(cpu.registers)==list(wanted),(first_x,second_x,side,action,[(i,int(v),int(wanted[i])) for i,v in enumerate(cpu.registers) if v!=wanted[i]])
        assert memory.writes==writes,(memory.writes,writes)
        for address,value in writes:expected[address]=value
        paths[path]+=1;costs.add((bool(side),call,action,m1,cycles));cases+=1

    # Полное произведение обеих координат для нулевой и единичной стороны.
    for first_x,second_x,side in product(range(256),range(256),(0,1)):
        run(first_x,second_x,side,(first_x*73+second_x*19)&255,(first_x+second_x)&255)
    # Все байты стороны и Request при трёх взаимных положениях бойцов.
    for side,action,(first_x,second_x) in product(range(256),range(256),((20,19),(20,20),(20,21))):
        run(first_x,second_x,side,action,(side*73+action*19)&255)
    assert cases==327680 and bytes(memory)==expected
    files=(f'Source/ArchiveEngine/Check{fighter}Facing.asm','Source/ArchiveEngine/RequestFighterTurn.asm')
    return dict(passed=True,fighter=fighter,entry=entry,state_address=state,original_disk_sha256=manifest['sha256'],cases=cases,paths=dict(paths),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_source_sha256=sha256((ROOT/'Tools/Disasm/Research/CheckFighterRepeatFlags.py').read_bytes()).hexdigest(),
        documented_source_sha256={p:sha256((ROOT/p).read_bytes()).hexdigest() for p in files},
        source_comparison=[1325,653],all_PositionX_pairs_for_Side_0_1=True,
        all_Side_Request_pairs_for_three_coordinate_relations=True,
        all_registers_including_T_R_I_IFF_IM_checked=True,exact_simulator_memory_write_sequence_checked=True,hardware_bus_write_order_verified=False,
        final_full_RAM_checked=True,external_return_preserved=True,
        full_input_cartesian_domain_exhausted=False,contention_IRQ_and_NMI_excluded=True,
        base_cost_formula_checked=True,own_stack_write_addresses=[0x7FFD,0x7FFC],
        assembly_executed=False,native_execution=False)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--first',action='store_true')
    args=parser.parse_args()
    result=inspect(first=args.first)
    fighter='First' if args.first else 'Second'
    (ROOT/f'Tools/Disasm/Reports/Fighter{fighter}FacingVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('passed','cases','paths')}))
