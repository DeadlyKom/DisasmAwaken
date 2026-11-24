"""Последовательные проверки стороны обоих бойцов, включая вложенные слова возврата.

Документация: ../../../Docs/ArchiveEngineAnimation.md#составной-договор-проверки-сторон
"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from CheckArchiveEngineSource import ROOT,DISK_OFFSET,PHYSICAL_SIZE,compare_source
from CheckFighterRepeatFlags import Writes,cp_flags
from CheckMusic import Simulator,get_registers,PC,SP
from skoolkit.simutils import A,F,R,T


def inspect():
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    raw=disk[DISK_OFFSET:DISK_OFFSET+PHYSICAL_SIZE]
    assert compare_source(raw)==(1325,653)
    memory=Writes(65536);memory[0x4000:0x4000+len(raw)]=raw
    memory[0x7FFE:0x8000]=bytes.fromhex('ff3f');expected=bytearray(memory)
    cpu=Simulator(memory);cases=0;paths=Counter();costs=set()
    immediate=(0,1,2,4,9,11)

    def run(positions,sides,actions):
        nonlocal cases
        memory.recording=False
        for i,state in enumerate((0x4842,0x4895)):
            for field,value in ((0,sides[i]),(5,actions[i]),(20,positions[i]),(82,(cases*73+i*19)&255)):
                memory[state+field]=value;expected[state+field]=value
        initial=get_registers(dict(PC=0x40D3,SP=0x7FFE,HL=0x1357,DE=0x247A,
            BC=0x36C9,AF=(cases*73)&65535,IX=0x5C22,IY=0x5C3A,
            **{'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF}),None,False)
        initial[R]=(cases*73+19)&255;initial[T]=cases%1000
        initial[14]=(cases*19)&255;initial[26],initial[27]=cases&1,cases%3
        writes=[];m1=3;cycles=44;ix=0x5C22;called=[]
        for ordinal,parent_return in ((1,0x40D6),(0,0x40D9)):
            # Порядок событий слова соответствует наблюдателю Simulator, а не шинным циклам Z80.
            writes.extend(((0x7FFC,parent_return&255),(0x7FFD,parent_return>>8)))
            own,other=positions[ordinal],positions[1-ordinal]
            side,action=sides[ordinal],actions[ordinal]
            call=bool(side)==(own<other);called.append(call)
            out_a,flags=own,cp_flags(own,other)
            if not call:m1+=9;cycles+=80 if side else 85;continue
            state=(0x4842,0x4895)[ordinal];ix=state
            child_return=((0x411C if side else 0x412E) if ordinal==0 else (0x40F1 if side else 0x4103))
            writes.extend(((0x7FFA,child_return&255),(0x7FFB,child_return>>8)))
            if action in (34,35):
                out_a=action;flags=0x62
                child_m1,child_cycles=(4,37) if action==34 else (6,49)
            elif action in immediate:
                out_a=34;flags=cp_flags(action,action);writes.append((state+5,34))
                n=immediate.index(action);child_m1,child_cycles=12+2*n,98+14*n
            else:
                out_a=1;flags=cp_flags(action,11);writes.append((state+82,1))
                child_m1,child_cycles=22,163
            m1+=child_m1+(12 if side else 13);cycles+=child_cycles+(106 if side else 123)
        cpu.registers[:]=initial;memory.writes=[];memory.recording=True
        for _ in range(100):
            pc=cpu.registers[PC]
            if pc==0x3FFF:break
            assert 0x40D3<=pc<0x415D
            cpu.run()
        else:raise AssertionError('Общая проверка сторон не вернулась')
        memory.recording=False
        wanted=initial.copy();wanted[A],wanted[F]=out_a,flags;wanted[2]=positions[1]
        wanted[8],wanted[9]=ix>>8,ix&255
        wanted[R]=(initial[R]&128)|((initial[R]+m1)&127)
        wanted[T]=initial[T]+cycles;wanted[SP],wanted[PC]=0x8000,0x3FFF
        assert list(cpu.registers)==list(wanted),(positions,sides,actions)
        assert memory.writes==writes,(memory.writes,writes)
        for address,value in writes:expected[address]=value
        paths[str(tuple(called))]+=1;costs.add((m1,cycles));cases+=1

    # Все байтовые стороны при трёх взаимных положениях X.
    for side1,side2,positions in product(range(256),range(256),((20,19),(20,20),(20,21))):
        run(positions,(side1,side2),((side1*73+side2*19)&255,(side2*73+side1*19)&255))
    # Полное произведение запросов при всех сочетаниях нулевой и ненулевой стороны.
    for a1,a2,s1,s2,positions in product(range(256),range(256),(0,1),(0,1),((20,19),(20,20),(20,21))):
        run(positions,(s1,s2),(a1,a2))
    # Все пары координат при всех четырёх сочетаниях сторон.
    for x1,x2,s1,s2 in product(range(256),range(256),(0,1),(0,1)):
        run((x1,x2),(s1,s2),((x1*73+x2*19)&255,(x2*73+x1*19)&255))
    assert cases==1245184 and bytes(memory)==expected
    sources=tuple('Source/ArchiveEngine/'+name+'.asm' for name in
        ('ReconcileFacing','CheckSecondFacing','CheckFirstFacing','RequestFighterTurn'))
    return dict(passed=True,cases=cases,paths=dict(paths),original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_source_sha256=sha256((ROOT/'Tools/Disasm/Research/CheckFighterRepeatFlags.py').read_bytes()).hexdigest(),
        documented_source_sha256={p:sha256((ROOT/p).read_bytes()).hexdigest() for p in sources},
        source_comparison=[1325,653],all_Side_pairs_for_three_coordinate_relations=True,
        all_Request_pairs_for_boolean_Sides_and_three_coordinate_relations=True,
        all_PositionX_pairs_for_boolean_Sides=True,all_registers_including_T_R_I_IFF_IM_checked=True,
        exact_simulator_memory_write_sequence_checked=True,hardware_bus_write_order_verified=False,
        final_full_RAM_checked=True,external_return_preserved=True,
        M1_extrema=[min(m for m,t in costs),max(m for m,t in costs)],
        base_cycle_extrema=[min(t for m,t in costs),max(t for m,t in costs)],
        full_joint_input_cartesian_domain_exhausted=False,contention_IRQ_and_NMI_excluded=True,
        assembly_executed=False,native_execution=False)


if __name__=='__main__':
    r=inspect()
    (ROOT/'Tools/Disasm/Reports/FighterFacingCompositionVerification.json').write_text(
        json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:r[k] for k in ('passed','cases','paths','M1_extrema','base_cycle_extrema')}))
