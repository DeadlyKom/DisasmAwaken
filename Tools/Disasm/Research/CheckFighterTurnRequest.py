"""Полный договор RequestFighterTurn, прежний TurnPending и независимые входные AF/R.

Документация: ../../../Docs/ArchiveEngineAnimation.md#договор-запроса-разворота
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
    immediate=(0,1,2,4,9,11)
    probe=Writes(65536);probe[0x3000:0x3003]=bytes.fromhex('320070')
    test=Simulator(probe);test.registers[PC]=0x3000
    probe.writes=[];probe.recording=True;test.run()
    assert probe.writes==[(0x7000,0)]

    def run(state,action,pending,*,af=None,refresh=None):
        nonlocal cases
        memory.recording=False
        for field,value in ((5,action),(82,pending)):
            memory[state+field]=value;expected_memory[state+field]=value
        initial=get_registers(dict(PC=0x4130,SP=0x7FFE,HL=0x1357,DE=0x247A,BC=0x36C9,
            AF=(cases*73)&65535 if af is None else af,IX=state,IY=0x5C3A,
            **{'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF}),None,False)
        initial[R]=(cases*73+19)&255 if refresh is None else refresh
        initial[T]=cases%1000;initial[14]=(cases*19)&255
        initial[26],initial[27]=cases&1,cases%3
        cpu.registers[:]=initial;memory.writes=[];memory.recording=True
        for _ in range(32):
            pc=cpu.registers[PC]
            if pc==0x3FFF:break
            assert 0x4130<=pc<0x415D
            cpu.run()
        else:raise AssertionError('Запрос разворота не вернулся')
        memory.recording=False
        if action in (34,35):
            out_a,flags=action,0x62;writes=[];path='already_turning'
            m1,cycles=(4,37) if action==34 else (6,49)
        elif action in immediate:
            out_a,flags=34,cp_flags(action,action);writes=[(state+5,34)]
            ordinal=immediate.index(action);m1,cycles=12+2*ordinal,98+14*ordinal
            path='immediate_'+str(action)
        else:
            out_a,flags=1,cp_flags(action,11);writes=[(state+82,1)]
            path='deferred';m1,cycles=22,163
        wanted=initial.copy();wanted[A],wanted[F]=out_a,flags
        wanted[R]=(initial[R]&128)|((initial[R]+m1)&127)
        wanted[SP],wanted[PC],wanted[T]=0x8000,0x3FFF,initial[T]+cycles
        assert list(cpu.registers)==list(wanted),(action,pending,af,refresh)
        assert memory.writes==writes
        for address,value in writes:expected_memory[address]=value
        assert memory[state+5]==expected_memory[state+5] and memory[state+82]==expected_memory[state+82]
        paths[path]+=1;costs.add((action,m1,cycles));cases+=1

    # Полное произведение Request и прежнего TurnPending для обеих записей.
    for state,action,pending in product((0x4842,0x4895),range(256),range(256)):
        run(state,action,pending)
    # Все 65536 входных AF на разных классах действий, включая неоднозначный Z ранних возвратов.
    for state,af,action in product((0x4842,0x4895),range(65536),(0,3,9,11,34,35,255)):
        run(state,action,0xA5,af=af)
    # Полное произведение исходного R и кода действия в обеих записях.
    for state,refresh,action in product((0x4842,0x4895),range(256),range(256)):
        run(state,action,1,refresh=refresh)
    assert cases==1179648 and bytes(memory)==expected_memory
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_source_sha256=sha256((Path(__file__).parent/'CheckFighterRepeatFlags.py').read_bytes()).hexdigest(),
        documented_source_sha256=sha256((ROOT/'Source/ArchiveEngine/RequestFighterTurn.asm').read_bytes()).hexdigest(),
        constant_source_sha256=sha256((ROOT/'Includes/Const/ArchiveEngine.inc').read_bytes()).hexdigest(),
        source_comparison=[1325,653],cases=cases,paths=dict(paths),
        all_Request_TurnPending_byte_pairs=True,full_AF_domain_actions=[0,3,9,11,34,35,255],
        full_R_Request_byte_pairs=True,state_addresses=[0x4842,0x4895],
        all_registers_including_T_R_I_IFF_IM_checked=True,exact_full_AF_formula=True,
        exact_CPU_write_sequence_checked=True,old_pending_preserved_except_deferred=True,
        same_value_write_observer_control=True,final_full_RAM_checked=True,
        own_stack_and_port_writes=0,
        branch_costs_by_action=[dict(action=action,M1=m1,base_cycles=cycles) for action,m1,cycles in sorted(costs)],
        full_Request_TurnPending_AF_R_hardware_cartesian_domain_exhausted=False,
        contention_IRQ_and_NMI_excluded=True,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result=inspect()
    (ROOT/'Tools/Disasm/Reports/FighterTurnRequestVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('cases','paths','own_stack_and_port_writes')}))
