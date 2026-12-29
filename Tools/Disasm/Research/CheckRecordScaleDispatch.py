"""Исходное чтение заголовка и все 256 смещений перехода масштаба в одном снимке ACTION.

Документация ../../../Docs/ActionRecordScale.md#переходы-при-нечётных-смещениях
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json

from CheckActionRecordScale import sub_flags
from CheckSt11PhaseCopy import boot_state, setup, DISK, REPORTS, payload
from InspectZ80 import decoder
from skoolkit.simutils import A, F, H, L, IXh, IXl, PC, SP, R, T


# Переходы внутри префикса, для которых проверяется и повторное исполнение.
LOOPS = {0xE58C:0x19,0xE592:0x13,0xE596:0x0F,0xE598:0x0D,0xE59D:8}


def execute(snapshot, code, index, kind):
    cpu,m,ports=setup(*snapshot)
    r=cpu.registers
    # на одном и том же снимке задаём только точку вызова, IX и два входа записи
    r[PC],r[IXh],r[IXl]=0xE55C,0xA1,0
    m[0xA106],m[0xA112]=index,kind
    sp=r[SP]
    low=0x9E00+index
    high=0x9E00+((index+1)&255)
    addr=m[low]+256*m[high]
    reads=[]
    for _ in range(80):
        pc=r[PC]
        op=bytes.fromhex(code[pc]['hex'])
        assert bytes(m[pc:pc+len(op)])==op or pc==0xE59D
        if pc in (0xAACF,0xAAD1,0xAAD8,0xAADA):
            pos=r[H]*256+r[L]
            reads.append((pos,m.o7ffd,m[pos]))
        if pc==0xE594:
            header=r[L]+256*r[H]
            exponent=r[H]
        cpu.run()
        if pc==0xE59D:
            break
    else:
        raise AssertionError((index,kind,r[PC]))
    assert [a for a,_,_ in reads]==[low,high,addr,addr+1]
    assert [page for _,page,_ in reads]==[16,16,20,20]
    assert reads[2][2]+256*reads[3][2]==header
    assert ports.writes==[(0x7FFD,20),(0x7FFD,16)] and m.o7ffd==16 and r[SP]==sp
    shift=(6-exponent)&255
    first=0xE59F+((shift+128)%256)-128
    assert (r[A],r[F],r[H],r[L],r[PC])==(shift,sub_flags(6,exponent),0,200,first)
    assert m[0xE59E]==shift and m[0xE59D]==0x18
    # декодируем только до первого совпадения с прежней границей инструкции
    overlap=[]
    for _ in range(10):
        pc=r[PC]
        if pc in code:
            break
        owner,= [a for a in range(pc-3,pc) if a in code and a+len(code[a]['hex'])//2>pc]
        ins=decoder(bytes(m[0:65536])).disassemble(pc,pc+1,'h')[0]
        raw=bytes(ins.bytes)
        cpu.run()
        assert r[PC]==pc+len(raw)
        overlap.append(dict(pc=pc,owner=owner,offset=pc-owner,hex=raw.hex(),operation=ins.operation))
    assert r[PC] in code
    row=dict(index=index,word_at=addr,header=header,e=exponent,shift=shift,target=first,
             continuation=r[PC],overlap=overlap)
    if first in LOOPS:
        assert LOOPS[first]==exponent
        # сравниваем на границе JR после стабилизации B и F, не только очередное значение PC
        def turn():
            path=[]
            for _ in range(60):
                path.append(r[PC])
                cpu.run()
                if r[PC]==0xE59D:
                    return path
            raise AssertionError((index,kind,path))
        if r[PC]!=0xE59D:
            turn()
        turn()
        registers=lambda:tuple(v for j,v in enumerate(r) if j not in (R,T))
        old=registers()
        saved=tuple(bytes(b) for b in m.banks)
        path=turn()
        assert path[0]==0xE59D and (path+[0xE59D])[1]==first
        assert registers()==old and all(bytes(b)==b0 for b,b0 in zip(m.banks,saved,strict=True))
        assert m.o7ffd==16 and r[SP]==sp
        row['period_pc']=path
    if index==0x99:
        # повторное чтение с A=F2, минующее загрузку смещения из записи
        assert r[PC]==0xE591 and r[A]==0xF2
        for _ in range(60):
            if r[PC]==0xE594:
                assert (r[H],r[L])==(5,0x6D)
            if r[PC]==0xE5A4:
                break
            cpu.run()
        assert r[PC]==0xE5A4 and (r[H],r[L])==(12,128) and m[0xE59E]==1
        assert m[0xA106]==0x99 and r[SP]==sp and ports.writes==[(0x7FFD,20),(0x7FFD,16)]*2
        row['second_model_index']=0xF2
    return row


def check():
    disk_hash=sha256(DISK).hexdigest()
    assert disk_hash==json.loads((REPORTS.parent/'Disk/Manifest.json').read_bytes())['sha256']
    raw=(REPORTS/'ControlFlow.json').read_bytes()
    code={r['address']:r for region in json.loads(raw) if region['name']=='Action' for r in region['instructions']}
    action=payload(17)
    snapshot=boot_state()
    banks,_=snapshot
    objects=payload(24)
    changed=[i for i,v in enumerate(objects) if v!=banks[4][i]]
    assert Counter((objects[i],banks[4][i]) for i in changed)=={
        (0x24,0x44):37,(0x23,0x43):26,(0x34,0x44):5,(0x33,0x43):5,(0x48,0x28):1}
    # сверяем действия по дисковым смещениям, включая байты, читаемые двумя способами
    for pc,r in code.items():
        if 0xE51F<=pc<0xE620 or 0xAACC<=pc<0xAAE2 or 0xAB1B<=pc<0xAB26:
            instr=bytes.fromhex(r['hex'])
            assert action[r['offset']:r['offset']+len(instr)]==instr
    assert bytes(banks[5][0x3ACB:0x3ACD])==action[0x1D08:0x1D0A]==bytes([0x7A,8])
    by_class={}
    for kind in (0,0x14):
        by_class[kind]=[execute(snapshot,code,i,kind) for i in range(256)]
    assert by_class[0]==by_class[0x14]
    rows=by_class[0]
    even=Counter(row['e'] for row in rows[::2])
    assert even=={1:22,2:48,3:16,4:12,5:30}
    assert rows[0xFF]['word_at']==0x00E3 and rows[0xFF]['target']==0xE55E
    assert rows[0x29]['word_at']==0x7ACB and rows[0x29]['header']==0x087A
    odd=rows[1::2]
    targets=Counter(row['target'] for row in odd)
    loops=[row['index'] for row in odd if 'period_pc' in row]
    starts={op['pc'] for row in odd for op in row['overlap']}
    assert len(targets)==57 and len(starts)==37
    assert loops==[0x1D,0x29,0x2B,0x2D,0x5F,0xB3,0xB5,0xD9,0xDB,0xDD,0xF5]
    assert sum(1 for pc in targets if pc not in code)==27
    for row in rows:
        off=row['word_at']-0xC000
        if 0<=off<len(objects)-1:
            if off in changed or off+1 in changed:
                row['original_disk_word']=int.from_bytes(objects[off:off+2],'little')
            else:
                assert objects[off:off+2]==row['header'].to_bytes(2,'little')
    return dict(passed=True,bank4_changes=len(changed),original_disk_sha256=disk_hash,control_flow_sha256=sha256(raw).hexdigest(),
                producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),cases=512,
                odd_targets=len(targets),odd_alternate_entries=len({r['target'] for r in odd if r['overlap']}),
                distinct_overlapping_instructions=len(starts),repeated_indices=loops,rows=rows,
                disk_calls_substituted=True,interrupts=False,game_reachability_proved=False,
                native_execution=False,assembly_executed=False)


if __name__=='__main__':
    report=check()
    (REPORTS/'RecordScaleDispatchVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
    print({k:v for k,v in report.items() if k in ('odd_targets','repeated_indices','odd_alternate_entries','distinct_overlapping_instructions')})
