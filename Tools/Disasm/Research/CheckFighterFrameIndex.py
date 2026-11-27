"""Отражение индекса шага и две направляющие обёртки, без применения нового кадра.

Документация: ../../../Docs/ArchiveEngineAnimation.md#договор-отражения-индекса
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


def inspect():
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    raw=disk[DISK_OFFSET:DISK_OFFSET+PHYSICAL_SIZE];assert compare_source(raw)==(1325,653)
    memory=Writes(65536);memory[0x4000:0x4000+len(raw)]=raw
    memory[0x7FFE:0x8000]=bytes.fromhex('ff3f');expected_memory=bytearray(memory)
    sim=Simulator(memory);cases=0;paths=Counter()

    def run(kind,state,index,loaded,*,new_a=None,bc=None):
        nonlocal cases
        memory.recording=False
        for field,value in ((6,loaded),(15,index)):
            memory[state+field]=value;expected_memory[state+field]=value
        entry={'mirror':0x4262,'back':0x424E,'forward':0x4258}[kind]
        input_a=(cases*73)&255 if new_a is None else new_a
        input_bc=(cases*109)&65535 if bc is None else bc
        initial=get_registers(dict(PC=entry,SP=0x7FFE,HL=0x1357,DE=0x247A,
            BC=input_bc,AF=(input_a<<8)|(cases*19&255),IX=state,IY=0x5C3A,
            **{'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF}),None,False)
        initial[R]=(cases*73+19)&255;initial[T]=cases%1000
        initial[14]=(cases*19)&255;initial[26],initial[27]=cases&1,cases%3
        sim.registers[:]=initial;memory.writes=[];memory.recording=True
        for _ in range(20):
            pc=sim.registers[PC]
            if pc==0x3FFF:break
            assert 0x424E<=pc<0x4270
            sim.run()
        else:raise AssertionError('Отражение индекса не вернулось')
        memory.recording=False
        wanted=initial.copy()
        reflected=kind=='mirror' or loaded==({'back':1,'forward':2}.get(kind))
        if kind!='mirror':wanted[3]=input_a
        if reflected:
            value=(9-index)&255;short=value<9
            wanted[2]=value if short else 8
            wanted[A]=wanted[3];wanted[F]=cp_flags(value,9)
            m1=8 if short else 9;cycles=63 if short else 65
            if kind!='mirror':m1+=5;cycles+=42
            path=kind+('_computed' if short else '_clamped')
        else:
            wanted[A]=input_a;wanted[F]=cp_flags(loaded,1 if kind=='back' else 2)
            m1,cycles=7,51;path=kind+'_unchanged_B'
        wanted[R]=(initial[R]&128)|((initial[R]+m1)&127)
        wanted[T]=initial[T]+cycles;wanted[SP],wanted[PC]=0x8000,0x3FFF
        assert list(sim.registers)==list(wanted),(kind,index,loaded,input_a,input_bc)
        assert memory.writes==[]
        paths[path]+=1;cases+=1

    # Прямой вход, все пары индекса и передаваемого C для обеих записей.
    for state,index,c in product((0x4842,0x4895),range(256),range(256)):
        run('mirror',state,index,0,bc=0xA500|c)
    # Все загруженные действия и индексы на обоих направляющих входах.
    for kind,state,loaded,index in product(('back','forward'),(0x4842,0x4895),range(256),range(256)):
        run(kind,state,index,loaded)
    # Все пары входного A и B, с вызовом отражения и без него.
    for kind,state,new_a,b,reflect in product(('back','forward'),(0x4842,0x4895),range(256),range(256),(False,True)):
        expected=1 if kind=='back' else 2
        run(kind,state,(new_a*73+b*19)&255,expected if reflect else 255,new_a=new_a,bc=(b<<8)|0xC9)
    assert cases==917504 and bytes(memory)==expected_memory
    sources=tuple('Source/ArchiveEngine/'+name+'.asm' for name in ('MirrorFrameIndex','ResumeWalkBack','ResumeWalkFwd'))
    return dict(passed=True,cases=cases,paths=dict(paths),original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_source_sha256=sha256((ROOT/'Tools/Disasm/Research/CheckFighterRepeatFlags.py').read_bytes()).hexdigest(),
        documented_source_sha256={p:sha256((ROOT/p).read_bytes()).hexdigest() for p in sources},
        source_comparison=[1325,653],all_direct_StepIndex_C_pairs=True,
        all_wrapper_LoadedAction_StepIndex_pairs=True,all_wrapper_input_A_B_pairs_on_both_paths=True,
        all_registers_including_T_R_I_IFF_IM_checked=True,no_CPU_memory_writes=True,final_full_RAM_checked=True,
        full_joint_input_cartesian_domain_exhausted=False,contention_IRQ_and_NMI_excluded=True,
        new_group_application_and_BAR_access_executed=False,assembly_executed=False,native_execution=False)


def inspect_flip():
    """Отдельный договор XOR стороны, сохранение AF и замена AF'.

    Документация: ../../../Docs/ArchiveEngineAnimation.md#договор-переключения-стороны
    """
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    raw=disk[DISK_OFFSET:DISK_OFFSET+PHYSICAL_SIZE];assert compare_source(raw)==(1325,653)
    memory=Writes(65536);memory[0x4000:0x4000+len(raw)]=raw
    memory[0x7FFE:0x8000]=bytes.fromhex('ff3f');expected=bytearray(memory)
    cpu=Simulator(memory);cases=0
    def run(state,side,*,af=0xA55A,alt_af=0x69CF,refresh=None):
        nonlocal cases
        memory.recording=False;memory[state]=side;expected[state]=side
        initial=get_registers(dict(PC=0x4270,SP=0x7FFE,HL=0x1357,DE=0x247A,BC=0x36C9,
            AF=af,IX=state,IY=0x5C3A,
            **{'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':alt_af}),None,False)
        initial[R]=(cases*73+19)&255 if refresh is None else refresh
        initial[T]=cases%1000;initial[14]=(cases*19)&255
        initial[26],initial[27]=cases&1,cases%3
        cpu.registers[:]=initial;memory.writes=[];memory.recording=True
        for _ in range(7):
            pc=cpu.registers[PC]
            if pc==0x3FFF:break
            assert 0x4270<=pc<0x427B
            cpu.run()
        else:raise AssertionError('Переключение стороны не вернулось')
        memory.recording=False;value=side^1
        flags=(value&0xA8)|(64 if value==0 else 0)|(4 if value.bit_count()%2==0 else 0)
        wanted=initial.copy();wanted[16],wanted[17]=value,flags
        wanted[R]=(initial[R]&128)|((initial[R]+8)&127)
        wanted[T]=initial[T]+63;wanted[SP],wanted[PC]=0x8000,0x3FFF
        assert list(cpu.registers)==list(wanted),(state,side,af,alt_af)
        assert memory.writes==[(state,value)]
        expected[state]=value;cases+=1
    # Все основные AF на четырёх разных результатах XOR, в обеих записях.
    for state,side,af in product((0x4842,0x4895),(0,1,2,255),range(65536)):run(state,side,af=af)
    # Все альтернативные AF проверяются независимо от основных.
    for state,side,alt in product((0x4842,0x4895),(0,1,2,255),range(65536)):run(state,side,alt_af=alt)
    # Полное произведение всех Side и R для обеих записей.
    for state,side,refresh in product((0x4842,0x4895),range(256),range(256)):run(state,side,refresh=refresh)
    assert cases==1179648 and bytes(memory)==expected
    return dict(passed=True,cases=cases,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_source_sha256=sha256((ROOT/'Tools/Disasm/Research/CheckFighterRepeatFlags.py').read_bytes()).hexdigest(),
        documented_source_sha256=sha256((ROOT/'Source/ArchiveEngine/FlipFighterSide.asm').read_bytes()).hexdigest(),
        source_comparison=[1325,653],all_main_AF_on_four_Side_profiles=True,
        all_alternate_AF_on_four_Side_profiles=True,all_Side_R_pairs=True,
        all_registers_including_T_R_I_IFF_IM_checked=True,main_AF_preserved=True,
        alternate_AF_replaced_from_XOR_result=True,exact_single_byte_write_checked=True,
        final_full_RAM_checked=True,own_stack_and_port_writes=0,
        M1=8,base_cycles=63,full_joint_input_cartesian_domain_exhausted=False,
        contention_IRQ_and_NMI_excluded=True,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--flip',action='store_true')
    args=parser.parse_args()
    r=inspect_flip() if args.flip else inspect()
    name='FighterSideFlipVerification.json' if args.flip else 'FighterFrameIndexVerification.json'
    (ROOT/'Tools/Disasm/Reports'/name).write_text(
        json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:r[k] for k in (('passed','cases','M1','base_cycles') if args.flip else ('passed','cases','paths'))}))
