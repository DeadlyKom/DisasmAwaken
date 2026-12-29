"""обращения планировщика к хвосту ACTION через два реальных кэша радара.

документация ../../../Docs/ActionArchivedFileEnd.md#адрес-из-координат-радара
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckSpawnEndRadarPositions import ROOT, REPORTS, execute, load_banks
from CheckVoxelBasisRotation import coefficients, reference
from CheckMusic import Simulator, PC, SP, get_registers


LOW, END = 0xF866, 0xFF80
ANGLES = ((223, 138, 195), (93, 120, 196))


def determinant(matrix):
    (a, b, c), (d, e, f), (g, h, i) = matrix
    return a*(e*i-f*h) - b*(d*i-f*g) + c*(d*h-e*g)


def coordinates(matrix, target):
    # центр каждого интервала старшего байта, младшие байты координат вычислит Z80
    values = [256*((byte ^ 128)-128)+128 for byte in target]
    det = determinant(matrix)
    xyz = []
    for k in range(3):
        columns = [list(row) for row in matrix]
        for i in range(3):
            columns[i][k] = 128 * values[i]
        xyz.append(round(determinant(columns) / det))
    assert all(abs(v >> 8) < 0x70 for v in xyz)
    return tuple(xyz)


def transforms(banks):
    # поворот исходного единичного базиса, старшие байты столбцов меняют операнды преобразователя
    initial = (32767, 0, 0, 0, 32767, 0, 0, 0, 32767)
    table = coefficients(bytes(banks[3]))
    result = []
    for angles in ANGLES:
        basis, *_ = reference(initial, angles, 0, table)
        matrix = [[max(-127, ((basis[i+3*j] >> 8) ^ 128)-128) for j in range(3)] for i in range(3)]
        first = coordinates(matrix, (0xE0,0x20,0x40))
        result.append((angles, matrix, first))
    return result


def scenario(transforms, address, opcode, store):
    # INC BC предшествует LD A,(BC), у INC B прибавка составляет 256
    bc = address - (256 if opcode == 4 else 1)
    x, y = bc & 255, bc >> 8
    assert x != 0x80
    angles, matrix, first = transforms[int(x > 128)]
    second = coordinates(matrix, (x,y,128))
    if store:
        first = coordinates(matrix, (0xE0,0x2C,0x40))
    return address, angles, first, second, second


def generated_keys(disk, entries, *, include_counter=False):
    # в копии окна KARTA вычисляем 128 пар без переноса самой таблицы в банк ACTION
    entry = entries[7]
    mem = bytearray(65536)
    start = entry['offset']
    data = disk[start:start + entry['allocated_length']]
    assert sha256(data).hexdigest() == entry['sectors_sha256']
    assert data[:entry['length']] == (ROOT / (entry['path']+'.bin')).read_bytes()
    mem[0xC000:0xC000+len(data)] = data
    cpu = Simulator(mem)
    first = 0x4B39
    cpu.registers[:] = get_registers({'SP':0x7FFE,'DE':first,'^DE':first,'HL':0xF200},None,False)
    mem[0x7FFE:0x8000] = bytes.fromhex('ff3f')
    cpu.registers[PC] = 0xC474
    for _ in range(5000):
        if cpu.registers[PC] == 0x3FFF:
            break
        cpu.run()
    assert cpu.registers[PC] == 0x3FFF and cpu.registers[SP] == 0x8000
    table = mem[0xF200:0xF300]
    assert table[:8] == bytes.fromhex('00 82 82 8c 8c 15 15 1a')
    pairs = [(first,int.from_bytes(table[i:i+2],'little')) for i in (4,2)]
    assert pairs == [(first,0x158C),(first,0x8C82)]
    result = dict(zip((3,4),pairs))
    if include_counter:
        for i,op in ((12,2),(0,0xC9)):
            second = int.from_bytes(table[2*i:2*i+2],'little')
            fold = (first ^ first>>8 ^ second ^ second>>8) & 7
            assert (fold or 0xC9)==op
            result[op]=first,second
    return result


def redirect(banks, tr, keys):
    result = []
    watched = range(LOW,END)
    for a in (LOW,0xF881,0xFF7F):
        op = 4 if a & 255 == 0x81 else 3
        opts = dict(watched=watched,sector=keys[op])
        query = scenario(tr,a,op,False)
        original = execute(banks,query,op,True,**opts)
        window = []
        writer = execute(banks,scenario(tr,a,op,True),op,True,store_from_count=True,capture=window,**opts)
        # повторный вызов с теми же параметрами чтения и перенесённой частью физического банка
        # вне исследуемого хвоста начальное состояние полностью совпадает с первым чтением
        after = [b.copy() for b in banks]
        after[0][LOW-0xC000:END-0xC000] = window[0][LOW-0xC000:END-0xC000]
        assert [i+0xC000 for i,(x,y) in enumerate(zip(after[0],banks[0])) if x!=y] == [a]
        changed = execute(after,query,op,True,**opts)
        assert writer['writes']==[(0x7B61,a,128)] and original['reads']==[(0x7B61,a,0)]
        assert changed['reads']==[(0x7B61,a,128)]
        assert original['A_at_7B66']==[255] and not changed['A_at_7B66']
        assert changed['count_writes'] == original['count_writes']+[(0x79A8,127)]
        result.append(dict(address=a,opcode=op,keys=keys[op],original=original,writer=writer,changed=changed))
    return result


def check():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {e['slot']:e for e in manifest['entries']}
    banks = load_banks(disk, entries)
    tr = transforms(banks)
    # все промежутки относятся к исходной части ACTION в банке 0, вне переноса кода по #6000
    source = (REPORTS / 'SourceMap.json').read_bytes()
    parts = [r for r in json.loads(source) if r['slot']==17 and LOW-0x6000 <= r['offset'] < END-0x6000]
    cursor, gaps, irq = LOW, set(), set()
    for part in sorted(parts, key=lambda r:r['offset']):
        start = 0x6000+part['offset']
        assert start == cursor
        cursor += part['length']
        if part['kind'] == 'unclassified':
            gaps.update(range(start,cursor))
        else:
            assert part['format'] == 'INITIAL_ACTION_NOISE_IRQ_ALIAS' and part['length']==1
            irq.add(start)
        data = (ROOT/part['path']).read_bytes()
        physical = entries[17]['offset'] + part['offset']
        assert disk[physical:physical+len(data)] == data == bytes(part['length'])
        assert data == banks[0][start-0xC000:cursor-0xC000]
    assert (cursor, len(gaps), len(irq), len(parts)) == (END,1777,41,82)
    assert gaps.isdisjoint(irq) and gaps | irq == set(range(LOW,END))

    # для каждого байта проверяем отдельно команды LD A,(BC) и LD (BC),A
    # в обеих сериях #7B61 формируется процессором из AF' после отрисовки
    samples, hashes = [], sha256()
    watched = range(LOW, END)
    count = reads = writes = 0
    op4 = []
    for a in watched:
        opcode = 4 if a & 255 == 0x81 else 3
        if opcode == 4:
            op4.append(a)
        for store in (False, True):
            case = scenario(tr, a, opcode, store)
            actual = execute(banks, case, opcode, True, watched=watched, store_from_count=store)
            prior = [(0x79A8,255),(0x79B4,8)]
            if store:
                assert actual['count_writes'] == prior + [(0x79A8,2),(0x79A8,127)]
                assert actual['writes'] == [(0x7B61,a,128)] and not actual['reads']
            else:
                assert actual['count_writes'] == prior + [(0x79A8,10)]
                assert actual['reads'] == [(0x7B61,a,0)] and not actual['writes']
                assert actual['A_at_7B66'] == [255]
            count += 1
            reads += len(actual['reads'])
            writes += len(actual['writes'])
            # сохраняем контрольную сумму каждого набора входов и всех наблюдённых чтений и записей
            row = dict(address=a, disk_offset=entries[17]['offset']+a-0x6000, opcode=opcode, store=store,
                       angles=case[1], first=case[2], second=case[3], **actual)
            hashes.update(json.dumps(row, sort_keys=True, separators=(',',':')).encode()+b'\n')
            if a in (LOW,0xF880,0xF881,0xF900,0xFA21,0xFD8C,0xFF7F):
                samples.append(row)
    assert count == 3636 and reads == writes == 1818 and op4 == list(range(0xF881,END,256))
    # исходный LD A,n и INC BC с нулевым счётчиком не обращаются к выбранному байту
    controls = 0
    for a in (LOW,0xF880,0xF881,0xF900,0xFA21,END-1):
        op = 4 if a & 255 == 0x81 else 3
        case = scenario(tr,a,op,False)
        for opcode, countdown in ((0x3E,False),(0x3E,True),(op,False)):
            if op==4 and opcode==0x3E:
                continue
            profile = execute(banks, case, opcode, countdown, watched=watched)
            assert not profile['reads'] and not profile['writes']
            controls += 1
    pairs = generated_keys(disk,entries)
    comparisons = redirect(banks,tr,pairs)
    return dict(generated_sector_keys=pairs, redirect_tests=comparisons, carried_only_tail_between_profiles=True,
                passed=True, original_disk_sha256=manifest['sha256'], source_map_sha256=sha256(source).hexdigest(),
                scripts={name:sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                         for name in (Path(__file__).name,'CheckSpawnEndRadarPositions.py',
                                      'CheckVoxelBasisRotation.py','CheckActionTextQueueCalls.py','CheckEffects.py','CheckMusic.py')},
                first=LOW, exclusive_end=END, bank=0, original_slot=17,
                original_disk_offset=entries[17]['offset']+LOW-0x6000,
                gap_bytes=len(gaps), irq_bytes=len(irq), ranges=len(parts), matrices=tr, inc_b_addresses=op4,
                positive_profiles=count, control_profiles=controls, calls_per_profile=16,
                reads=reads, writes=writes, profile_sha256=hashes.hexdigest(), samples=samples,
                source_of_address='DrawRadar.cache -> BC -> INC BC or INC B',
                gate_opcodes=[3,4], count_opcodes=[8,10,2], executed_count_address=0x7B61,
                prepared_records_angles_key_and_partial_frame=True, prepared_cache=False,
                prepared_counter_byte=False, transferred_into_bank_zero=True, full_game_reachability_proved=False,
                original_data_purpose_proved=False, IRQ=False, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = check()
    (REPORTS / 'ActionTailRadarAccessVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print({k:result[k] for k in ('passed','positive_profiles','control_profiles','reads','writes','inc_b_addresses')})
