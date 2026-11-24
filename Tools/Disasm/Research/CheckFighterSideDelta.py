"""Полный договор ApplySideDelta, 16-битная арифметика и несвязанные с результатом флаги ADD.

Документация: ../../../Docs/ArchiveEngineAnimation.md#договор-горизонтальной-поправки
"""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from CheckArchiveEngineSource import DISK_OFFSET, PHYSICAL_SIZE, compare_source
from CheckFighterRepeatFlags import Writes
from CheckMusic import ROOT, Simulator, get_registers, PC, SP
from skoolkit.simutils import A, F, R, T


def inspect():
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    raw=disk[DISK_OFFSET:DISK_OFFSET+PHYSICAL_SIZE]
    assert compare_source(raw)==(1325,653)
    memory=Writes(65536);memory[0x4000:0x4000+len(raw)]=raw
    memory[0x7FFE:0x8000]=bytes.fromhex('ff3f')
    baseline=bytes(memory);cpu=Simulator(memory)
    cases=0;costs=set()
    # Контроль записи прежнего нуля подтверждает наблюдение даже без изменения RAM.
    probe=Writes(65536);probe[0x3000:0x3003]=bytes.fromhex('320070')
    test=Simulator(probe);test.registers[PC]=0x3000
    probe.writes=[];probe.recording=True;test.run()
    assert probe.writes==[(0x7000,0)]

    def run(state,side,left,right):
        nonlocal cases
        memory.recording=False;memory[state]=side
        initial=get_registers(dict(PC=0x440B,SP=0x7FFE,HL=left,DE=0x247A,BC=right,
            AF=(cases*73)&65535,IX=state,IY=0x5C3A,**{'^HL':0x369C,'^DE':0x47AD,
            '^BC':0x58BE,'^AF':0x69CF}),None,False)
        initial[R]=(cases*73+19)&255;initial[T]=cases%1000
        initial[14],initial[26],initial[27]=(cases^0x80)&255,cases&1,cases%3
        cpu.registers[:]=initial;memory.writes=[];memory.recording=True
        for _ in range(8):
            if cpu.registers[PC]==0x3FFF:break
            assert 0x440B<=cpu.registers[PC]<0x4416
            cpu.run()
        else:raise AssertionError('Горизонтальная поправка не вернулась')
        memory.recording=False
        result=(left+right if side==0 else left-right)&65535
        flags=((result>>8)&0x28)|(((left^right^result)&0x1000)>>8)
        if side==0:
            flags|=0x44|int(left+right>65535);m1,cycles=6,56
        else:
            flags|=((result>>8)&128)|2|(64 if result==0 else 0)|int(left<right)
            if (left^right)&(left^result)&0x8000:flags|=4
            m1,cycles=7,55
        wanted=initial.copy();wanted[6],wanted[7]=result>>8,result&255
        wanted[A],wanted[F]=side,flags
        wanted[R]=(initial[R]&128)|((initial[R]+m1)&127)
        wanted[SP],wanted[PC],wanted[T]=0x8000,0x3FFF,initial[T]+cycles
        assert list(cpu.registers)==list(wanted),(side,left,right,result,flags)
        assert memory.writes==[]
        costs.add((side==0,m1,cycles));cases+=1

    # Проверка каждого слова HL при фиксированном BC и каждого BC при фиксированном HL для обеих ветвей.
    for word in range(65536):
        for side in (0,1):
            run(0x4842,side,word,0x81A5)
            run(0x4842,side,0x7F5A,word)
    # Проверка всех кодов стороны и граничных сочетаний слов в обеих физических записях.
    edges=(0,1,15,16,255,256,4095,4096,32767,32768,65534,65535)
    for state,side,left,right in product((0x4842,0x4895),range(256),edges,edges):
        run(state,side,left,right)
    expected=bytearray(baseline);expected[0x4842]=expected[0x4895]=255
    assert bytes(memory)==expected and cases==335872
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_source_sha256=sha256((Path(__file__).parent/'CheckFighterRepeatFlags.py').read_bytes()).hexdigest(),
        documented_source_sha256=sha256((ROOT/'Source/ArchiveEngine/ApplySideDelta.asm').read_bytes()).hexdigest(),
        source_comparison=[1325,653],cases=cases,
        all_HL_fixed_BC=0x81A5,all_BC_fixed_HL=0x7F5A,word_domain_side_codes=[0,1],
        all_side_codes=list(range(256)),edge_words=list(edges),edge_state_addresses=[0x4842,0x4895],
        all_registers_including_T_R_I_IFF_IM_checked=True,exact_full_AF_formula=True,
        same_value_write_observer_control=True,CPU_writes=0,final_full_RAM_checked=True,
        branch_costs=[dict(add=add,M1=m1,base_cycles=cycles) for add,m1,cycles in sorted(costs)],
        full_HL_BC_Side_AF_R_cartesian_domain_exhausted=False,
        contention_IRQ_and_NMI_excluded=True,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result=inspect()
    (ROOT/'Tools/Disasm/Reports/FighterSideDeltaVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('cases','CPU_writes','branch_costs')}))
