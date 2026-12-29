"""Связь проекции, радара, счётчика и диспетчера живой станции класса #12.

Документация ../../../Docs/ActionObjectStateDispatch.md#от-поворота-до-освобождения-станции
"""
from hashlib import sha256
from pathlib import Path
import json

from CheckClass12StateClosure import Observed, invoke, put
from CheckActionTailRadarAccess import ROOT, REPORTS, execute, generated_keys, load_banks, reference, coefficients, coordinates
from CheckMusic import Simulator, get_registers, PC, SP


FIRST = (46,20,255)
PULSE = (193,0,0)
LAST = (230,220,0)
COUNT = 380
MATRIX = [[43,74,-112],[51,-101,-30],[-111,-7,-59]]
XYZ = ((-14439,-15821,-6781),(25957,-28322,25337))


def setup(banks, key, opcode):
    # независимый расчёт всех поворотов с переносом очередного значения IY между вызовами
    basis, seed = (32767,0,0,0,32767,0,0,0,32767),0
    table = coefficients(bytes(banks[3]))
    prefix = [FIRST] + [PULSE]*COUNT
    for angles in prefix+[LAST]:
        basis,seed,*_ = reference(basis,angles,seed,table)
    matrix = [[max(-127, ((basis[i+3*j]>>8)^128)-128) for j in range(3)] for i in range(3)]
    assert matrix==MATRIX
    assert (coordinates(matrix,(224,32,64)), coordinates(matrix,(139,104,128)))==XYZ
    # реальные вызовы #ADB7 с исходным базисом и передача через два кэша с #E020
    snapshot=[]
    case=execute(banks,(0x688B,LAST,*XYZ,XYZ[1]),opcode,False,sector=key,watched={0x688B},
                 rotations=prefix,snapshot=snapshot)
    m,=snapshot
    assert bytes(m[0x9B00:0x9B12])==b''.join(v.to_bytes(2,'little') for v in basis)
    patch=((0xCB3E,0xCB54,0xCB6F),(0xCB8B,0xCBA1,0xCBBC),(0xCBD8,0xCBEE,0xCC09))
    assert [[((m[a]+128)&255)-128 for a in row] for row in patch]==matrix
    assert case.pop('prefix_angles')==prefix and case['positions_hex']=='82e07f207f40838b80688280'
    assert not case['reads'] and case['writes']==([(0x7B60,0x688B,128)]*2 if opcode==2 else [])
    assert m[0x688B]==(128 if opcode==2 else 0)
    return m.banks, case


def create(banks):
    # два объекта нужны только для радара. Освобождаем оба настоящим #F394.
    # первый безрезультатный поиск снимает с обоих признак однократного пропуска
    m=Observed(banks)
    for address in (0xA100,0xA140):
        put(m,0xBFFE,[255,63])
        cpu=Simulator(m)
        cpu.registers[:]=get_registers(dict(PC=0xF394,IX=address,SP=0xBFFE),None,False)
        for _ in range(30):
            if cpu.registers[PC]==0x3FFF:
                break
            cpu.run()
        assert cpu.registers[PC]==0x3FFF and cpu.registers[SP]==0xC000
        assert m[address+0x18]==255 and m[address+1]==128
    _,r=invoke(m,0xE9A1)
    assert r[1]&64 and r[10]*256+r[11]==0xA180 and m[0xA118]==m[0xA158]==0
    # условие выбора шаблона задано на входе, поля записи владельца заполняет код #7859
    put(m,0x9B78,[0]*9)
    put(m,0x9BC1,[0]*5)
    m[0x9B82]=m[0x9B83]=m[0x9BCD]=0
    invoke(m,0x7859)
    assert [(pc,a,v) for pc,op,a,v in m.events if op=='write']==[
        (0x78FC,0xA10A,9),(0x790F,0xA111,0),(0x7915,0xA112,18)]
    assert m[0xA101]!=128 and m[0xA141]==128 and m[0xA10C]==0
    return m.banks


def motion(banks, speed):
    # исходные #6E72, #D12C и #688A сами меняют операнды. Скорость задаём на границе вызова.
    m=Observed(banks)
    put(m,0xA78F,[speed&255,(speed>>8)&255])
    invoke(m,0x6E72)
    products=[int.from_bytes(bytes(m[a:a+2]),'little',signed=True) for a in (0xE5B3,0xE5D2,0xE5ED)]
    assert products==[(1 if k*speed>=0 else -1)*(abs(k*speed)//128) for k in MATRIX[2]]
    count=m[0x688B]
    assert count in (0,128)
    before=bytes(m[0xA0FF:0xA127])
    expected=bytearray(before)
    steps=[v//4 or 1 for v in products]
    if count:
        # на #A0FF расположена компонента 2 вектора 124
        assert 0x9B27+12*124+8==0xA0FF and 0x9B27+12*count==0xA127
        for i in range(0,len(expected),4):
            word=int.from_bytes(before[i:i+4],'little')
            expected[i:i+4]=((word-steps[(2+i//4)%3])&0xFFFFFFFF).to_bytes(4,'little')
    invoke(m,0x688A)
    after=bytes(m[0xA0FF:0xA127])
    assert after==expected and m[0x688B]==count
    moves=m.events.copy()
    assert [(pc,a) for pc,op,a,v in moves if op=='write']==(
        [(0x691B,0xA10A),(0x68F0,0xA111),(0x68F3,0xA112)] if count else [])
    # проверка обработчика, семантического чтения байта +#11 и фактического освобождения
    selected,_=invoke(m,0xF729)
    station_lost=bool(count and speed in (4,12))
    missile=bool(count and speed<20)
    assert selected==[0xF57F if missile else 0xF51E]
    reads=[(pc,v) for pc,op,a,v in m.events if a==0xA111 and op=='read']
    assert reads==([(0xF59F,0)] if station_lost else [])
    assert (m[0xA101]==128)==station_lost
    if station_lost:
        assert after[0x0B]==8 and after[0x13]==18 and after[0x0D]==0 and after[0x10] in (1,3)
        assert m[0xA100]==0 and m[0xA118]==255
        invoke(m,0xE9A1)
        assert m[0xA118]==0
    return dict(speed=speed,products=products,steps=steps,motion_events=moves,
                record_before=before[1:].hex(),record_after_motion=after[1:].hex(),entry=selected[0],
                byte11_handler_reads=reads, released=station_lost, next_search_checked=station_lost)


def driven(banks, keys, gate):
    # имена направлений нужны для выбора клавиш, настоящий порядок вызовов определяет сканер
    groups=((0x76EA,0x7730,0x7776),(0x7730,),(0x76C7,0x7753),(0x7730,0x7753),(0x7730,),
            (0x770D,0x7753),(0x76C7,0x770D,0x7753),(0x76C7,0x7776),(0x76C7,0x7730,0x7776),
            (0x76EA,0x770D),(0x76EA,0x7776))
    commands=[buttons for group,buttons in enumerate(groups) for _ in range(14 if group==10 else 33)]
    # замыкаем Symbol Shift вместе с L в конце второй группы, по одной клавише на строку
    for i in range(62,66):
        commands[i]+=(0x76A3,)
    first,second=(-9197,-5788,17894),(-27363,-28410,-28290)
    snapshot=[]
    actual=execute(banks,(0x688B,(3,0,7),first,second,second),gate,False,sector=keys[gate],
                   watched={0x688B},commands=commands,snapshot=snapshot)
    m,=snapshot
    assert actual['positions_hex']=='83e081208140828b7e688480'
    assert actual['writes']==([(0x7B60,0x688B,128)]*2 if gate==2 else [])
    assert len(actual['prefix_angles'])==343 and list(m[0x9B95:0x9B98])==[3,0,7]
    # сверка базиса и старших байтов с расчётом по реальной таблице и исходному IY
    basis,seed=(32767,0,0,0,32767,0,0,0,32767),0
    table=coefficients(bytes(banks[3]))
    turns=actual.pop('prefix_angles')+[(3,0,7)]
    for turn in turns:
        basis,seed,*_=reference(basis,turn,seed,table)
    assert bytes(m[0x9B00:0x9B12])==b''.join(v.to_bytes(2,'little') for v in basis)
    matrix=[[max(-127,((basis[i+3*j]>>8)^128)-128) for j in range(3)] for i in range(3)]
    assert matrix==[[18,125,-8],[-121,-1,-3],[11,10,127]]
    assert (coordinates(matrix,(224,32,64)),coordinates(matrix,(139,104,128)))==(first,second)
    # контролируем каждый промежуточный выход сканера, включая последнее условие FD,02
    scanner=actual['scanner']
    assert scanner['reads']==344*27 and scanner['targets']=={
        '0x7753':132,'0xc0c9':132,'0x7776':113,'0x7730':165,
        '0x76ea':80,'0x76c7':132,'0x770d':99,'0x76a3':4}
    assert scanner['speed_chain']==[20]*62+[12,4,-4]+[-12]*279
    speeds=scanner.pop('speed_chain')[61:66]
    owner=Observed(create(m.banks))
    assert bytes(owner[0xA78F:0xA791])==bytes.fromhex('f4ff')
    invoke(owner,0x6E72)
    products=[int.from_bytes(bytes(owner[a:a+2]),'little',signed=True) for a in (0xE5B3,0xE5D2,0xE5ED)]
    assert products==[-1,0,-11]
    invoke(owner,0x688A)
    moves=owner.events.copy()
    before=bytes(owner[0xA100:0xA127])
    assert before[18]==18 and before[12]==before[17]==0
    assert [before[10],before[11],before[15]]==([8,3,1] if gate==2 else [9,0,0])
    handlers,_=invoke(owner,0xF729)
    assert handlers==([0xF57F] if gate==2 else [0xF51E])
    reads=[pc for pc,op,a,v in owner.events if a==0xA111 and op=='read']
    assert reads==([0xF59F] if gate==2 else [])
    assert (owner[0xA101]==128 and owner[0xA118]==255)==(gate==2)
    return dict(gate=gate,handlers=groups,repeat_each=33,repeat_last=14,iterations=len(commands),
                first=first,second=second,angle_hash=sha256(bytes(v for turn in turns for v in turn)).hexdigest(),
                matrix=matrix,radar=actual,speeds=speeds,products=products,motion_events=moves,
                before_dispatch=before.hex(),selected=handlers,byte11_reads=reads,freed=owner[0xA101]==128,
                angles_speed_matrix_and_count_injected=False,handler_inputs_prepared=True,
                keyboard_scanner_executed=True,braking_scans=[63,64,65,66],game_frame_sequence=False)


def check():
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={e['slot']:e for e in manifest['entries']}
    banks=load_banks(disk,entries)
    keys=generated_keys(disk,entries,include_counter=True)
    assert keys[2]==(0x4B39,0x4DDD) and keys[201]==(0x4B39,0x8200)
    profiles=[]
    for gate in (2,201):
        state,radar=setup(banks,keys[gate],gate)
        owner=create(state)
        runs=[motion(owner,v) for v in range(-20,133,8)]
        assert [item['speed'] for item in runs if item['released']]==([4,12] if gate==2 else [])
        profiles.append(dict(opcode=gate,keys=keys[gate],radar=radar,runs=runs))
    for tested,control in zip(*(group['runs'] for group in profiles)):
        assert tested['record_before']==control['record_before'] and tested['steps']==control['steps']
    names=['CheckRadarStationLifetime','CheckClass12StateClosure','CheckActionTailRadarAccess',
           'CheckSpawnEndRadarPositions','CheckFlightKeyPairs','CheckVoxelBasisRotation','CheckActionTextQueueCalls','CheckMusic']
    controls=[driven(banks,keys,gate) for gate in (2,201)]
    assert controls[0]['angle_hash']==controls[1]['angle_hash']
    return dict(passed=True,original_disk_sha256=manifest['sha256'],control_sequences=controls,
                scripts={n:sha256(Path(__file__).with_name(n+'.py').read_bytes()).hexdigest() for n in names},
                first_angles=FIRST,pulse=PULSE,repetitions=COUNT,final_angles=LAST,matrix=MATRIX,objects=XYZ,
                profiles=profiles,handler_calls=40,unmodified_count_operand_by_harness=True,
                prepared_input_angles_positions_seed_speed_and_boundaries=True,
                uninterrupted_gameplay_proved=False,IRQ=False,native_execution=False,assembly_executed=False)


if __name__=='__main__':
    result=check()
    (REPORTS/'RadarStationLifetimeVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Обходов',result['handler_calls'],'освобождений',
          sum(r['released'] for profile in result['profiles'] for r in profile['runs']))
