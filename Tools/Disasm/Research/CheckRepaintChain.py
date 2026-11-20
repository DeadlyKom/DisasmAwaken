"""Исходная цепочка возвратов, вызовы подменены явно указанными договорами без графики и IRQ."""
from pathlib import Path
from itertools import product
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT/'Tools/Disasm'), str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1')]
from InspectZ80 import decoder
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers, A, F, H, L, D, E, B, C, PC, SP
from CheckGlyphRenderer import and_flags
from CheckPreviewFrame import FrameRefreshTrace
from CheckPreviewCoordinateMultiply import Memory


def main():
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'))
    entry = next(e for e in manifest['entries'] if e['slot']==4)
    source = (ROOT/(entry['path']+'.sectors.bin')).read_bytes()
    memory = Memory([0]*65536)
    memory[0x6000:] = source
    dis = decoder(memory[:])
    simulator = Simulator(memory)
    initial = get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,
                             'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,
                             '^BC':0x58BE,'^AF':0x69CF},None,False)
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    rows=[row for region in flow if region['name']=='Station' for row in region['instructions'] if 0xCBE0<=row['address']<0xCC21]
    for row in rows:
        raw=bytes.fromhex(row['hex']);assert source[row['offset']:row['offset']+len(raw)]==raw
    partial=FrameRefreshTrace(rows,0);own=FrameRefreshTrace([row for row in rows if row['address']<0xCBF2],0)
    core=FrameRefreshTrace([row for row in rows if row["address"]>=0xCBF2],0);core_costs=set()
    own_costs={0xCBE0:set(),0xCBE2:set(),0xCBEB:set()};partial_costs=set();seeds=set()
    observed = {}
    counts = {'early':0,'last':0,'draw':0,'tracker':0,'committed':0}
    cases = 0

    def ret():
        r = simulator.registers
        sp = r[SP]
        r[PC] = memory[sp]+256*memory[sp+1]
        r[SP] = (sp+2)&65535

    # Проверка трёх входов, включая сохранение бита 7 при выборе AND A по CBE2.
    for (start,patch),selector,flags,last,tracked in product(((0xCBE0,0xA7),(0xCBE2,0xA7),(0xCBEB,0x37),(0xCBF2,0xA7),(0xCBF2,0x37)),range(256),(0,1,0x40,0xFF),(False,True),(False,True)):
        memory[0xCC17] = patch if start==0xCBF2 else source[0x6C17]
        memory[0x7FFE:0x8000] = [0xFF,0x3F]
        simulator.registers[:] = initial
        r = simulator.registers
        r[A],r[F],r[PC] = selector,flags,start
        seed=(cases*73+19)&255;r[15]=seed;seeds.add(seed)
        partial.initial_r=seed;partial.m1=partial.steps=0;partial.prefix_counts.clear()
        partial.instructions[0xCC17]=bytes((patch,))
        own.m1=own.steps=0;own.prefix_counts.clear()
        core.m1=core.steps=0;core.prefix_counts.clear();core.instructions[0xCC17]=bytes((patch,))
        effective = selector & 127 if start==0xCBE0 else selector
        early = bool(effective & 128)
        calls = []
        for step in range(150):
            pc = r[PC]
            if pc==0x3FFF:break
            if pc==0x9E77:
                calls.append('close')
                # Выход callback намеренно меняет разрешённый договором BC и IY.
                r[B],r[C] = 0xAB,0xCD
                r[8],r[9],r[10],r[11] = 0xAC,0xBD,0xCE,0xDF
                r[A],r[F] = 0xA5,0x81
                ret()
            elif pc==0xBE38:
                calls.append('move')
                r[H],r[L] = 0x70,0
                r[A],r[F] = (0,0x42) if last else (1,2)
                ret()
            elif pc==0xA49F:
                calls.append('begin')
                assert memory[r[SP]:r[SP]+4]==[0,0x70,0x0C,0xCC]
                r[A],r[F] = 0x18,0x28
                ret()
            elif pc==0x7000:
                calls.append('draw')
                # Проверка отдельного результата HL рисователя, внешний кадр его не сохраняет.
                r[H],r[L] = 0xCA,0xFE
                # Рисователь может менять AF, DE и IX, сохранённые внешним кадром.
                r[A],r[F],r[D],r[E] = 0xDE,0xAD,0xBE,0xEF
                r[8],r[9] = 0x12,0x34
                ret()
            elif pc==0xA496:
                calls.append('end')
                r[A] = 0x10
                ret()
            elif pc==0xC87C:
                calls.append('track')
                assert r[A]==effective and r[D]*256+r[E]==0x247A
                assert r[F]==(and_flags(effective)&~0x10)
                r[F] = ((and_flags(effective)&0xC4)|(effective&0x28)|1) if tracked else and_flags(effective)
                ret()
            else:
                assert 0xCBE0<=pc<0xCC21,hex(pc)
                instruction = dis.disassemble(pc,pc+1,'h')[0]
                raw = bytes(memory[pc:pc+len(instruction.bytes)])
                original = source[pc-0x6000:pc-0x6000+len(raw)]
                if raw==original:observed[f'{pc:04X}']=raw.hex()
                else:assert pc==0xCC17 and raw==b'\xA7'
                partial.before(memory,pc,r[15]);is_own=pc in own.instructions
                if is_own:own.before(memory,pc,r[15])
                else:core.before(memory,pc,r[15])
                simulator.run();partial.after(r[15])
                if is_own:own.after(r[15])
                else:core.after(r[15])
        else:raise AssertionError('Цепочка возвратов не завершилась')
        partial.finish(r[15]);partial_costs.add(partial.m1)
        if start!=0xCBF2:
            assert own.m1=={0xCBE0:7,0xCBE2:5,0xCBEB:4}[start];own_costs[start].add(own.m1)
        else:assert own.m1==0
        expected_core=4 if early else (17 if effective else 18) if last else 23 if effective and tracked else 25
        assert core.m1==expected_core and partial.m1==own.m1+core.m1;core_costs.add(core.m1)
        assert r[SP]==0x8000
        assert r[D]*256+r[E]==0x247A
        assert r[8:10]==initial[8:10]
        assert memory[0xCC17]==patch
        if early:
            assert not calls and r[A]==effective and r[F]&1 and not r[F]&0x40
            assert r[10:12]==initial[10:12]
            counts['early']+=1
        else:
            expected = ['close','move']+([] if last else ['begin','draw','end'])+(['track'] if effective else [])
            assert calls==expected,(calls,expected)
            assert r[A]==effective and r[H]*256+r[L]==(0x7000 if last else 0xCAFE)
            assert r[B]*256+r[C]==0xABCD
            assert r[10:12]==[0xCE,0xDF]
            result = and_flags(effective)&~0x10
            if effective:
                result = ((and_flags(effective)&0xC4)|(effective&0x28)|1) if tracked else and_flags(effective)
            if not last and not result&1:
                result = (result&0xC4)|(effective&0x28)|1 if patch==0x37 else and_flags(effective)
            assert r[F]==result,(start,selector,last,tracked,r[F],result)
            counts['last' if last else 'draw']+=1
            counts['tracker']+=bool(effective)
            counts['committed']+=bool(effective and tracked)
        cases+=1
    # Проверка полных ранних путей AND/SCF для всех AF со старшим битом A.
    early_counts={0xCBE2:0,0xCBEB:0,0xCBF2:0}
    for early_start,patch,early_m1 in ((0xCBE2,0xA7,9),(0xCBEB,0x37,8),(0xCBF2,0xA7,4),(0xCBF2,0x37,4)):
        for value in range(128,256):
            for flags in range(256):
                memory.recording=False;memory[0x7FFE:0x8000]=[255,63];memory[0xCC17]=patch if early_start==0xCBF2 else 0x37 if patch==0xA7 else 0xA7
                simulator.registers[:]=initial;r=simulator.registers;r[A],r[F],r[PC]=value,flags,early_start
                seed=(value+flags)&255;r[15]=seed;r[14]=seed^0x5A;r[26]=flags&1;r[27]=flags%3;before=r.copy()
                partial.initial_r=seed;partial.m1=partial.steps=0;partial.prefix_counts.clear();partial.instructions[0xCC17]=bytes((patch,))
                memory.writes=[];memory.recording=True
                while r[PC]!=0x3FFF:
                    partial.before(memory,r[PC],r[15]);simulator.run();partial.after(r[15])
                memory.recording=False;partial.finish(r[15]);assert partial.m1==early_m1 and memory.writes==([] if early_start==0xCBF2 else [(0xCC17,patch)])
                expected=before.copy();expected[F]=(value&0xA8)|1
                if early_start!=0xCBF2:expected[16]=patch
                expected[15]=(seed&128)|((seed+early_m1)&127);expected[SP]=0x8000;expected[PC]=0x3FFF
                assert all(r[i]==expected[i] for i in range(len(r)) if i!=25)
                early_counts[early_start]+=1
    assert seeds==set(range(256))
    # Проверка непрерывного покрытия всех 65 исходных байтов независимо от изменённого AND A.
    assert sum(len(bytes.fromhex(v)) for v in observed.values())==65
    report = dict(own_core_M1=sorted(core_costs),core_early_AF_and_exit_mode_cases=early_counts[0xCBF2],core_early_M1=4,core_early_no_RAM_writes=True,own_track_M1={f'{k:04X}':sorted(v) for k,v in own_costs.items() if k!=0xCBEB},own_flag_M1=sorted(own_costs[0xCBEB]),
                  partial_real_code_M1_range=[min(partial_costs),max(partial_costs)],initial_R_values=len(seeds),
                  each_real_instruction_and_R_checked=True,mutable_exit_opcode_checked_separately=True,callee_R_excluded=True,
                  keep_selector_early_AF_cases=early_counts[0xCBE2],flag_early_AF_cases=early_counts[0xCBEB],flag_early_full_M1=8,keep_selector_early_full_M1=9,wrapper_early_exact_only_exit_byte_write=True,
                  early_all_registers_checked=True,method='original_repaint_chain_with_explicit_callee_contract_stubs',passed=True,cases=cases,
                  entries_checked=[0xCBE0,0xCBE2,0xCBEB,0xCBF2],core_exit_modes=[0xA7,0x37],preserved_selector_AND_entry_checked=True,draw_hl_result_not_restored=True,
                  source_sha256=hashlib.sha256(source).hexdigest(),counts=counts,original_visited=observed,
                  stubs=['CloseActiveItem','MoveItemToTail','BeginScreenUpdate','SelectedDrawHandler','EndScreenUpdate','TrackItemGeometry'],
                  graphics_executed=False,irq_executed=False,native_run=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/RepaintChainVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='original_visited'},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
