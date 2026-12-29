"""Коды карты после одного заданного прохода движения и возврата на станцию.

Документация: ../../../Docs/AuxiliaryMapPoints.md#одиннадцатый-ключ-после-движения-и-стыковки
"""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path

import CheckMissionRewardAfterDocking as docking
from CheckAwakenBasicRun import BasicReadPorts
from CheckBootBankFileReads import watch_addresses
from CheckStationFlightCycle import DISK, ROOT, payload
from CheckStationTradeSavedTailMouse import owner_at
from skoolkit.simutils import F,H,L,B,C,D,E,IXh,IXl,PC,SP


def open_after_return(cpu, *, code_end=0x99AF):
    # обычная граница включает первое значение мыши, длинный обход захватывает маску и джойстик
    assert code_end in (0x99AF, 0x99B1)
    m=cpu.memory
    r=cpu.registers
    class Mouse(BasicReadPorts):
        def read_port(self,registers,port,offset=0):
            if registers[PC]>=0x4000:
                if port==0xFBDF:return self.x
                if port==0xFFDF:return self.y
                if port==0xFADF:
                    if self.release==0:self.buttons=255
                    if self.release>0:self.release-=1
                    return self.buttons
            return super().read_port(registers,port,offset)
    mouse=Mouse(m)
    cpu.set_tracer(mouse)
    def target(key):
        cells=[(x,y) for y in range(3,24) for x in range(32) if m[0x8600+32*y+x] and owner_at(m,8*x+4,8*y+4)==key]
        assert cells
        x,y=cells[len(cells)//2]
        return 4*x+2,(-4*y-2)&255
    def frame(pos,buttons,release=-1):
        mouse.x,mouse.y=pos
        mouse.buttons,mouse.release=buttons,release
        cpu.run(0x9A81,0x9A81,interrupts=True)
        assert (r[PC],r[SP],m.o7ffd)==(0x9A81,0x5FFF,0x10)
    # Состояние карты получено через переносы по #4075 и #4229. Указатели и кнопки в памяти не задаём.
    codes=bytes(m[0x99A3:code_end])
    scene=bytes(m[0x997B:code_end])
    records=[]
    exits=[]
    original=bytes(payload(7))
    assert bytes(m.banks[1][0x231:0x256])==original[0x231:0x256]
    assert original[0x255]==0xC0
    for opcode,action in enumerate(tuple(cpu.opcodes)):
        def execute(action=action):
            pc=r[PC]
            if pc in (0xC0F9,0xC100,0xC118,0xC231,0xC124,0xC11B) and m.o7ffd&7==1:
                ix=r[IXh]*256+r[IXl]
                hl=r[H]*256+r[L]
                if pc!=0xC231 or hl==0xCEC3:
                    records.append((pc,ix,hl,r[D]*256+r[E],r[B]*256+r[C]))
            # Прямое наблюдение взятого RET NZ с возвратом в цикл дополнительных ключей.
            if pc==0xC255 and m.o7ffd&7==1 and r[B]*256+r[C]==0xCEC3:
                assert m[pc]==0xC0 and not (r[F]&0x40)
                action()
                assert r[PC]==0xC11B
                exits.append(r[IXh]*256+r[IXl])
                return
            action()
        cpu.opcodes[opcode]=execute
    # Первое нажатие идёт на видимую ячейку кнопки карты. Следующее закрывает приветствие.
    watched=dict.fromkeys(range(0x997B,code_end),2)
    watched.update({0x7AC0:5,0x7AC4:5,0x9AEA:2})
    watched.update(dict.fromkeys(range(0xCEC3,0xCF43),1))
    with watch_addresses(cpu,watched,watched) as accesses:
        frame((16,176),255)
        frame(target(3),253)
        pos=target(45)
        frame(pos,253)
        frame(pos,252,8)
        for _ in range(4):
            frame(pos,255)
    assert not mouse.attempts
    assert not any(0xCEC3<=a<0xCF43 for _,a,_ in accesses)
    assert bytes(m.banks[1][0x231:0x256])==original[0x231:0x256]
    assert bytes(m[0x997B:code_end])==scene
    assert all(('read',pc,pc) in accesses for pc in (0x7AC0,0x7AC4,0x9AEA))
    assert not any(op=='write' and 0x997B<=a<code_end for op,a,_ in accesses)
    # Сравнение адресов команд и чтений в теле цикла #C100..#C123.
    reads=[(pc,a) for op,a,pc in accesses if op=='read' and 0xC100<=pc<0xC124]
    expect_reads=[]
    view=bytes(m[0x6300:0x6306])
    origin_x,origin_y=(view[2]<<8)|view[0],(view[3]<<8)|view[1]
    assert records[0][0]==0xC0F9
    position=1
    calls=[]
    for index,code in enumerate(codes):
        key=0x997B+4*index
        assert records[position][:3]==(0xC100,key,0x99A3+index)
        expect_reads.append((0xC100,0x99A3+index))
        position+=1
        if code&128:break
        if not code:continue
        # Две пары little endian преобразуются в мировые координаты E:C и D:B.
        a,b,c,d=scene[index*4:index*4+4]
        expect_reads.extend((0xC109+3*j,key+j) for j in range(4))
        for pc in (0xC118,0xC231):
            assert records[position]==(pc,key,0xCEC3,b*256+a,d*256+c)
            position+=1
        x,y=a*256+c,b*256+d
        dx,dy=(x-origin_x-3)&65535,(y-origin_y-3)&65535
        assert dx>255 or dy>255
        assert records[position]==(0xC11B,key,dy,dx,0xCEC3)
        position+=1
        calls.append(dict(index=index,code=code,key=key,x=x,y=y,dx=dx,dy=dy))
    assert records[position][:3]==(0xC124,key,0x99A4+index) and len(records)==position+1
    assert reads==expect_reads and exits==[row["key"] for row in calls]
    assert bytes(m.banks[1][0xF9:0x124])==bytes(payload(7)[0xF9:0x124])
    return dict(codes=codes.hex(),view=view.hex(),calls=calls,end_address=0x99A3+index,
                reads=reads,taken_C255_to_C11B_by_key=exits,diamond_reads=0,skipped_by_high_byte=len(exits),irq_entries=accesses.count(('read',0x9AEA,0x9AEA)))


def check_case(n,y,z):
    with redirect_stdout(io.StringIO()):
        cpu,clicks,*_,writers=docking.wide_return(n,y,z)
    result=open_after_return(cpu)
    result.update(count=n,steps=[1,y,z],writers=writers,clicks=clicks)
    return result


def verify():
    cases=[check_case(*args) for args in ((42,-1,1),(43,-1,1),(44,-1,1),(44,1,1),(44,-1,-1))]
    assert [r['codes'] for r in cases]==['010001010101010101010081','010000010101010101010081',
        '010000010101000101010181','00000001010100010101ff80','010002010101000101010181']
    assert [len(r['calls']) for r in cases]==[9,8,8,6,9]
    assert [r['end_address'] for r in cases]==[0x99AE,0x99AE,0x99AE,0x99AD,0x99AE]
    for i,result in enumerate(cases):
        extra=[row for row in result['calls'] if row['index']==10]
        assert len(extra)==int(i in (2,4))
        if extra:
            assert (extra[0]['key'],extra[0]['x'],extra[0]['y'])==(0x99A3,256+(i-2),1)
        assert result['irq_entries']>0 and result['clicks'][0][-1]==3
    return dict(passed=True,original_disk_sha256=sha256(DISK).hexdigest(),
        scripts={item.name:sha256(item.read_bytes()).hexdigest() for item in (Path(__file__),Path(docking.__file__))},
        cases=cases,reads_columns=['PC','address'],writers_columns=['address','PC'],
        prepared_counter_steps_and_mission=True,isolated_movement_entry=True,prepared_docking_entry=True,
        substituted_file_reads=True,station_map_opened_by_input=True,station_interrupts=True,
        large_counts_reached_by_ordinary_generation=False,marker_entity_names_proved=False,
        native_execution=False,assembly_executed=False)


if __name__=='__main__':
    report=verify()
    (ROOT/'Tools/Disasm/Reports/WideMapAfterDockingVerification.json').write_text(
        json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print('Проверены переходы карты после движения и стыковки, сценариев',len(report['cases']))
