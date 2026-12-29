"""Условные цели #E59D при выборе старшего байта из остатка страницы 4.

Документация ../../../Docs/ActionRecordScale.md#переход-через-остаток-банка-4
"""
from CheckBootBankFileReads import check_intro_transition, ROOT, ENTRIES, DISK, PC
from hashlib import sha256
from pathlib import Path
import json
from CheckRadarStationLifetime import (load_banks,execute,create,Observed,invoke,put,Simulator,
                                       get_registers,SP,REPORTS,generated_keys)
from CheckScreenUpdate import PortTrace
from InspectZ80 import decoder

from skoolkit.simutils import R,T
from collections import Counter

def boot():
    rom=ROOT/'Tools/Disasm/Research'
    basic=(rom/'vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos=(rom/'Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    accesses=[]
    mem=[]
    tag=bytes((0x5a,0x08,0x13,0x47,0x08))
    def seed(cpu):
        m=cpu.memory
        mem.append(m)
        m.banks[4][0x3fdf:0x3fe4]=tag
        class Observed(type(m)):
            def __getitem__(self,k):
                v=super().__getitem__(k)
                if isinstance(k,int) and 0xFFDF<=k<0xFFE4 and self.o7ffd&7==4:
                    accesses.append((cpu.registers[PC],k,v))
                return v
            def __setitem__(self,k,v):
                if isinstance(k,int) and 0xFFDF<=k<0xFFE4 and self.o7ffd&7==4:
                    accesses.append((cpu.registers[PC],k,v))
                super().__setitem__(k,v)
        m.__class__=Observed
    result=check_intro_transition(basic,dos,0,mark_context=False,basic_cpu_probe=seed)
    assert len(mem)==1 and not accesses and bytes(mem[0].banks[4][0x3fdf:0x3fe4])==tag
    assert not result['flight_transition']['trdos_calls_substituted'] and result['flight_transition']['flight_frames']==64
    assert [ENTRIES[n]['sector_count'] for n in (6,24)]==[63,42]
    return dict(tag=tag.hex(),station_and_flight_frames=[7,64],CPU_accesses=accesses,
                basic_sha256=sha256(basic).hexdigest(),dos_sha256=sha256(dos).hexdigest())


def radar():
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(DISK).hexdigest()==manifest['sha256']
    entries={e['slot']:e for e in manifest['entries']}
    banks=load_banks(DISK,entries)
    key=generated_keys(DISK,entries,include_counter=True)[2]
    assert key==(0x4B39,0x4DDD)
    # 344 исходных сканирования, на этот раз без торможения
    source=json.loads((REPORTS/'RadarStationLifetimeVerification.json').read_bytes())
    old=source['control_sequences'][0]
    commands=[buttons for group,buttons in enumerate(old['handlers']) for _ in range(14 if group==10 else 33)]
    first,second=old['first'],old['second']
    snapshot=[]
    result=execute(banks,(0x688B,(3,0,7),first,second,second),2,False,sector=key,
                   watched={0x688B},commands=commands,snapshot=snapshot)
    assert result['scanner']['speed_chain']==[20]*344 and result['scanner']['reads']==9288
    assert result['writes']==[(0x7B60,0x688B,128)]*2
    assert result['positions_hex']==old['radar']['positions_hex']
    return create(snapshot[0].banks)


class Watch(Observed):
    def record(self,a,op,value):
        if self.cpu is not None and isinstance(a,int) and a in (0x9E00,0x9EFF,0xA106,0xFFE2,0xFFE3):
            self.events.append((self.cpu.registers[PC],op,a,value,self.o7ffd))


def dispatch(state,lo,e):
    m=Watch(state)
    # задаём только два байта вне секторов загруженных файлов до расчёта движения
    m.banks[4][0x3fe2:0x3fe4]=bytes([lo,e])
    assert m[0x688B]==128 and m[0xA106]==m[0x9E00]==0 and m[0x9EFF]==0xE3
    invoke(m,0x6E72)
    products=[int.from_bytes(bytes(m[a:a+2]),'little',signed=True) for a in (0xE5B3,0xE5D2,0xE5ED)]
    assert products==[1,1,19]
    invoke(m,0x688A)
    moves=[event for event in m.events if event[1]=='write']
    assert moves==[(0x6935,'write',0x9E00,255,16),(0x68E2,'write',0x9EFF,226,16),(0x68F3,'write',0xA106,255,16)],moves
    assert m[0xA10A]==8 and m[0xA112]==17
    put(m,0xBFFE,[255,63])
    cpu=Simulator(m)
    cpu.set_tracer(PortTrace(cpu))
    r=cpu.registers
    r[:]=get_registers(dict(PC=0xF729,SP=0xBFFE),None,False)
    visited=[]
    m.events.clear()
    m.cpu=cpu
    for n in range(2000):
        pc=r[PC]
        if pc in (0xF57F,0xF85E,0xE55C,0xE59D):
            visited.append(pc)
        cpu.run()
        if pc==0xE59D:
            break
    m.cpu=None
    assert visited==[0xF57F,0xF85E,0xE55C,0xE59D]
    assert m.events==[(0xE58E,'read',0xA106,255,16),(0xAACF,'read',0x9EFF,226,16),
                      (0xAAD1,'read',0x9E00,255,16),(0xAAD8,'read',0xFFE2,lo,20),
                      (0xAADA,'read',0xFFE3,e,20)],m.events
    delta=(6-e)&255
    assert m.o7ffd==16 and m[0xE59E]==r[0]==delta and r[6:8]==[0,200]
    assert r[PC]==0xE59F+((delta+128)%256)-128
    return m,cpu,moves


def follow(m,cpu):
    r=cpu.registers
    paths=[]
    visited={}
    stack=[]
    for step in range(85000):
        pc=r[PC]
        if pc==0xF863 and m.o7ffd==16:
            return dict(reason='dispatch',pc=pc,steps=step,sp=r[SP])
        if pc<0x6000:
            return dict(reason='rom' if pc<0x4000 else 'screen',pc=pc,steps=step,sp=r[SP])
        if pc==0xE59D and m.o7ffd==16:
            key=tuple(r[j] for j in range(len(r)) if j not in (R,T))
            memory=sha256(b''.join(m.banks)).digest()
            key=(key,memory)
            if key in visited:
                old=visited[key]
                return dict(reason='repeat',pc=pc,steps=step,period=step-old,sequence=paths[old:old+60])
            visited[key]=step
            stack.append((step,r[SP],m[0xe59e]))
            if len(stack)==33 and all(a[1]-b[1]==2 for a,b in zip(stack,stack[1:])):
                return dict(reason='stack',steps=step,first=stack[0],last=stack[-1],sequence=paths[stack[0][0]:stack[1][0]])
            if len(stack)==65 and all(a[1]-b[1]==2 for a,b in zip(stack,stack[2:])):
                return dict(reason='paired_stack',steps=step,first=stack[0],last=stack[-1],sequence=paths[stack[0][0]:stack[2][0]])
        paths.append(pc)
        cpu.run()
    return dict(reason='limit',pc=r[PC],steps=step,tail=stack[-4:])

def sweep(state):
    flow=(REPORTS/'ControlFlow.json').read_bytes()
    code={r['address']:r for part in json.loads(flow) if part['name']=='Action' for r in part['instructions']}
    table={}
    for e in range(256):
        m,cpu,moves=dispatch(state,0x47,e)
        pc=cpu.registers[PC]
        assert pc not in table
        raw=bytearray(65536)
        raw[0xC000:]=m.banks[0]
        instr=decoder(raw).disassemble(pc,pc+1,'h')[0]
        owner,=[a for a in range(pc-3,pc+1) if a in code and a+len(code[a]['hex'])//2>pc]
        row=dict(e=e,pc=pc,owner=owner,hex=bytes(instr.bytes).hex(),operation=instr.operation)
        table[pc]=row
        row['continuation']=follow(m,cpu)
    reasons=Counter(r['continuation']['reason'] for r in table.values())
    assert reasons==dict(dispatch=137,repeat=54,rom=39,screen=15,stack=10,paired_stack=1),reasons
    assert set(table)==set(range(0xE51F,0xE61F))
    assert sum(a!=row['owner'] for a,row in table.items())==127
    assert table[0xE521]['continuation']['sequence'][:5]==[0xE59D,0xE521,0xE589,0xE58B,0xE58E]
    assert table[0xE521]['continuation']['period']==35
    for a,op in [(0xE521,'JR #E589'),(0xE548,'CALL PO,#216C'),(0xE59E,'RST #38'),
                 (0xE5C6,'RET'),(0xE605,'CALL M,#3ABF'),(0xE612,'JP (HL)')]:
        assert table[a]['operation']==op
    assert table[0xE5C6]['continuation']==dict(reason='dispatch',pc=0xF863,steps=1,sp=0xBFFE)
    assert table[0xE612]['continuation']['pc']==200
    assert table[0xE564]['continuation']['period']==8719
    return dict(counts=reasons,targets=[table[i] for i in sorted(table)],moves=moves,
                flow_sha256=sha256(flow).hexdigest(),overlaid_starts=127,first_header_byte=0x47)


def spill(state,e,ranges):
    m,cpu,moves=dispatch(state,0x47,e)
    r=cpu.registers
    full=e in (9,10)
    # контроль оборачивания SP до первого изменения ещё исполняемой команды
    start=bytes(m[0xF866:0x10000])
    assert r[SP]==0xBFFC
    pushes=0
    for n in range(210000):
        pc=r[PC]
        if full:
            if pc==0xE59D and m[0xE59E]==0xC8:
                break
            if pc==0xE59C:
                assert r[6:8]==[0,200] and r[SP]==(0xBFFC-2*pushes)&65535
                pushes+=1
        elif pc==0xAB22 and m[pc]!=0xC9:
            break
        cpu.run()
    else:
        raise AssertionError((e,pc))
    assert r[SP]==(0xE59E if full else 0xAB24)
    result=dict(e=e,steps_to_change=n,pc=pc,sp=r[SP],bank=m.o7ffd&7)
    if full:
        assert pushes==27951 and bytes(m[0xE59D:0xE5A0])==bytes.fromhex('18c800')
        stop=bytes(m[0xF866:0x10000])
        assert stop==bytes([200,0])*973
        assert len(ranges)==41 and sum(z-a for a,z in ranges)==1777
        covered=[dict(start=a,size=z-a,changed=sum(x!=y for x,y in zip(
                 start[a-0xF866:z-0xF866],stop[a-0xF866:z-0xF866]))) for a,z in ranges]
        result.update(pushes=pushes,ranges=covered,changed=sum(c['changed'] for c in covered))
        seq=[]
        for j in range(62):
            pc=r[PC]
            seq.append(pc)
            if pc==0xE59A:
                # прежний адрес записи сменился на #949E после CALL с SP=#E59E
                assert bytes(m[pc:pc+4])==bytes.fromhex('329e94e5') and r[0]==0x22
            cpu.run()
        assert seq[:2]==[0xE59D,0xE567] and seq[17:20]==[0xE591,0xAACC,0xE594]
        assert seq[22:24]==[0xE59A,0xE59D] and seq[46:48]==[0xE5B4,0xC800]
        assert seq[-1]==0xC7DF and r[PC]==0xC8 and r[SP]==0xE59E and m[0x949E]==0x22
        result.update(after_change=seq)
    else:
        assert m.o7ffd==0x14 and bytes(m[pc:pc+6])==bytes.fromhex('01c4d8aa94e5')
        for address in (0xAB22,0xAB25,0xAB26,0xAB27):
            assert r[PC]==address
            cpu.run()
        assert r[SP]==0xAB22 and m[0xAB22:0xAB24]==[0xE2,0xFF]
        # поле из пар RET Z и NOP, флаг Z остаётся сброшенным
        for address in range(0xAB28,0xBFFC):
            assert r[PC]==address and m[address]==(0 if address&1 else 200) and not r[1]&64
            cpu.run()
        assert bytes(m[0xBFFC:0xBFFE])==bytes.fromhex('63f8')
        for address in (0xBFFC,0xBFFD):
            assert r[PC]==address
            cpu.run()
        assert r[PC]==0xFFE2 and r[SP]==0xAB24
        result.update(pairs=(0xBFFC-0xAB28)//2)
    result.update(final_pc=r[PC],final_sp=r[SP],final_bank=m.o7ffd&7)
    return result

def check():
    assert __debug__
    initial=boot()
    state=radar()
    trial=sweep(state)
    raw=(REPORTS/'UnclassifiedRangeReferences.json').read_bytes()
    ranges=[(x['offset']+0x6000,x['offset']+x['length']+0x6000)
            for x in json.loads(raw)['entries'] if x['slot']==17]
    overflows=[spill(state,r['e'],ranges) for r in trial['targets'] if 'stack' in r['continuation']['reason']]
    assert Counter((r['final_pc'],r['final_bank']) for r in overflows)=={(200,0):2,(0xFFE2,4):9}
    assert [r['changed'] for r in overflows if 'changed' in r]==[891,891]
    helpers=['CheckBootBankFileReads','CheckRadarStationLifetime','CheckSpawnEndRadarPositions']
    report=dict(passed=True,original_disk_sha256=sha256(DISK).hexdigest(),
                producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                dependencies={n:sha256(Path(__file__).with_name(n+'.py').read_bytes()).hexdigest() for n in helpers},
                original_boot=initial,conditional_chain=trial,overflows=overflows,
                ranges_sha256=sha256(raw).hexdigest(),
                prepared_boundaries_keys_and_positions=True,sweep_before_motion=True,
                continuous_gameplay_proved=False,sweep_IRQ=False,native_execution=False,assembly_executed=False)
    (REPORTS/'ScaleBank4ResidueVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
    print(trial['counts'])


if __name__=='__main__':
    check()
