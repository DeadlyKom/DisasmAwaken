"""Прямые боковые входы с сохранённым MoveY, все байтовые сравнения и полный возврат.

Документация: ../../../Docs/ArchiveEngineAnimation.md#рамка-боковых-входов-и-полный-возврат
"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from CheckArchiveEngineSource import DISK_OFFSET,PHYSICAL_SIZE,compare_source
from CheckFighterRepeatFlags import Writes
from CheckMusic import ROOT,Simulator,get_registers,PC,SP
from skoolkit.simutils import A,F,R,T
from FighterAssetData import original,decode
from VerifySources import structure_symbols


def inspect():
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    raw=disk[DISK_OFFSET:DISK_OFFSET+PHYSICAL_SIZE];instructions=[]
    assert compare_source(raw,instructions_out=instructions)==(1325,653)
    code=dict(instructions)
    resume=int(next(op[3:] for pc,op in instructions if 0x43BD<=pc<0x43E4 and op.startswith('JP#')),16)
    assert code[resume]=='POPHL'
    symbols=structure_symbols()
    assert (symbols['FARCHIVEFIGHTERCLAMPFRAME'],symbols['FARCHIVEFIGHTERCLAMPFRAME.SAVEDMOVEY'],
            symbols['FARCHIVEFIGHTERCLAMPFRAME.CALLERRETURN'])==(4,0,2)
    bar,banks=original();_,groups,_,_=decode(bar,banks)
    allocation=next(row for row in manifest['entries'] if row['slot']==39)
    assert bar==disk[allocation['offset']:allocation['offset']+len(bar)]
    # Выбор физического шага с наибольшим числом ненулевых байтов MoveY и поправок.
    offset=max((record['offset'] for group in groups for record in group['records']),
               key=lambda p:sum(value!=0 for value in bar[p+3:p+9]))
    row=bar[offset:offset+14]
    move_y=int.from_bytes(row[3:5],'little');offset_x=int.from_bytes(row[5:7],'little')
    offset_y=int.from_bytes(row[7:9],'little')
    memory=Writes(65536);memory[0x4000:0x4000+len(raw)]=raw
    for base in (0xC000,0xD000):memory[base:base+len(bar)]=bar
    memory[0x7FFE:0x8000]=bytes.fromhex('ff3f')
    cpu=Simulator(memory);cpu.run(start=0x4000,stop=0x4012)
    baseline=bytes(memory);cases=0;branches=Counter();costs=set();stack_writes=set();prefix_costs=set()

    def run(left,state,base,candidate,other_x,view):
        nonlocal cases
        memory.recording=False;memory[:]=baseline
        side=0 if state==0x4842 else 1
        for field,value in ((0,side),(16,0xA5),(20,77),(21,252),(77,0xA7)):
            memory[state+field]=value
        memory[state+80:state+82]=bytes.fromhex('3412')
        memory[(state^0xD7)+20]=other_x;memory[0x4A57]=view
        memory[0x7FFC:0x7FFE]=(base+offset+3).to_bytes(2,'little')
        next_view=view;next_x=77;allow=False
        if left:allow=((candidate+23)&255)>=other_x
        else:allow=((candidate-23)&255)<other_x
        if allow:
            next_view=(view-1 if view else 0) if left else (view+1 if view<58 else view)
            next_x=(next_view+(4 if left else 27))&255
        next_y=(252+move_y)&255
        draw_x=(next_x+(offset_x if side==0 else -offset_x))&255
        draw_y=(next_y+offset_y)&255
        before_scene=92*((draw_y+11)&255)+draw_x
        destination=(before_scene+0x7700)&65535
        writes=[]
        if next_view!=view:writes.append((0x4A57,next_view))
        if allow:writes.append((state+20,next_x))
        writes += [(state+21,next_y),(state+27,draw_x),(state+28,draw_y),
            (state+23,row[9]),(state+1,row[10]),(state+2,row[11]),
            (state+17,row[12]),(state+18,row[13]),(state+3,destination&255),(state+4,destination>>8)]
        expected=bytearray(memory)
        for address,value in writes:expected[address]=value
        initial=get_registers(dict(PC=0x43BD if left else 0x43E4,SP=0x7FFC,
            HL=0xA500|candidate,DE=0x247A,BC=0x36C9,AF=(cases*73)&65535,IX=state,IY=0x5C3A,
            **{'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF}),None,False)
        initial[R]=(cases*73+19)&255;initial[14]=(cases^0x80)&255
        initial[26],initial[27]=cases&1,cases%3
        cpu.registers[:]=initial;memory.writes=[];memory.recording=True;m1=0;prefix=None
        for _ in range(512):
            pc=cpu.registers[PC]
            if pc==0x3FFF:break
            assert pc in code
            if pc==resume:
                prefix=m1
                assert cpu.registers[SP]==0x7FFC
                assert memory[0x7FFC:0x7FFE]==(base+offset+3).to_bytes(2,'little')
            m1+=2 if memory[pc] in (0xCB,0xDD,0xED,0xFD) else 1
            cpu.run()
        else:raise AssertionError('Боковой вход не вернулся через сохранённую рамку')
        memory.recording=False
        expected_prefix=16 if not allow else ((25 if view==0 else 28) if left else (26 if view>=58 else 29))
        assert prefix==expected_prefix
        prefix_costs.add((left,allow,view!=next_view,prefix))
        wanted=initial.copy();wanted[6],wanted[7]=destination>>8,destination&255
        wanted[4],wanted[5]=destination>>8,destination&255;wanted[2],wanted[3]=0,row[7]
        wanted[A]=0;wanted[F]=4|((destination>>8)&0x28)|(((before_scene^0x7700^destination)&0x1000)>>8)
        wanted[16],wanted[17]=0x48,0x0C
        wanted[SP],wanted[PC]=0x8000,0x3FFF
        wanted[R]=(initial[R]&128)|((initial[R]+m1)&127)
        assert all(value==wanted[i] for i,value in enumerate(cpu.registers) if i!=T)
        nonstack=[(address,value) for address,value in memory.writes if not 0x7FFA<=address<=0x7FFD]
        assert nonstack==writes
        assert all(state<=address<state+0x53 or address==0x4A57 or 0x7FFA<=address<=0x7FFD
                   for address,_ in memory.writes)
        stack_writes.update(address for address,_ in memory.writes if 0x7FFA<=address<=0x7FFD)
        expected[0x7FFA:0x7FFE]=memory[0x7FFA:0x7FFE]
        assert bytes(memory)==expected
        assert memory[0x7FFE:0x8000]==bytes.fromhex('ff3f')
        branches[('left_' if left else 'right_')+('fixed' if allow else 'blocked')]+=1
        costs.add(m1);cases+=1

    # Полное произведение кандидата и X противника при среднем положении окна, в обеих записях.
    for left,(state,base),candidate,other_x in product((True,False),((0x4842,0xC000),(0x4895,0xD000)),range(256),range(256)):
        run(left,state,base,candidate,other_x,29)
    # Полный байтовый ViewColumn с граничными кандидатами и координатами противника.
    edges=(0,1,3,4,22,23,24,127,128,232,233,255)
    for left,(state,base),view,candidate,other_x in product((True,False),((0x4842,0xC000),(0x4895,0xD000)),range(256),edges,edges):
        run(left,state,base,candidate,other_x,view)
    assert cases==409600 and stack_writes==set(range(0x7FFA,0x7FFE))
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_source_sha256=sha256((Path(__file__).parent/'CheckFighterRepeatFlags.py').read_bytes()).hexdigest(),
        source_sha256={name:sha256((ROOT/'Source/ArchiveEngine'/name).read_bytes()).hexdigest()
                      for name in ('ClampAtLeft.asm','ClampAtRight.asm')},
        structure_source='Includes/Structs/ArchiveEngine.inc',
        structure_source_sha256=sha256((ROOT/'Includes/Structs/ArchiveEngine.inc').read_bytes()).hexdigest(),
        source_comparison=[1325,653],cases=cases,branch_cases=dict(branches),observed_M1=sorted(costs),
        physical_step_offset=offset,physical_step_hex=row.hex(),initial_PositionX=77,initial_PositionY=252,
        full_candidate_opponent_byte_product_ViewColumn=29,all_ViewColumn_values_with_edge_words=list(edges),
        entry_SP=0x7FFC,frame_size=4,final_SP=0x8000,stack_write_addresses=sorted(stack_writes),
        common_resume_PC=resume,SavedMoveY_and_entry_SP_unchanged_before_resume=True,
        prefix_M1=[dict(left=left,position_fixed=allow,view_changed=changed,M1=cost)
                   for left,allow,changed,cost in sorted(prefix_costs)],
        external_return_preserved=True,all_registers_except_T_checked=True,
        full_RAM_except_four_stack_bytes_checked=True,exact_nonstack_write_sequence_checked=True,
        StepTicks_MoveX_FramePending_unchanged=True,original_steps_not_modified=True,
        full_candidate_opponent_ViewColumn_cartesian_domain_exhausted=False,
        branch_entry_and_stack_prepared_by_model=True,IRQ_executed=False,
        assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result=inspect()
    (ROOT/'Tools/Disasm/Reports/FighterClampFrameVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('cases','branch_cases','physical_step_offset','observed_M1')}))
