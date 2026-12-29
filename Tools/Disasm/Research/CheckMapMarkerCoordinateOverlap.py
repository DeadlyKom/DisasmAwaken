"""координатные чтения всех восьми дополнительных кодов при длинном обходе.

документация ../../../Docs/AuxiliaryMapPoints.md#координаты-из-кодов-при-длинном-обходе
"""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
from struct import pack, unpack

from CheckActionParameterActivation import RecordedBanks
from CheckAwakenBasicRun import BasicLoadMemory
from CheckStationFlightCycle import payload, put, run_to, substitute_file_read, trace
from CheckWideMapAfterDocking import open_after_return
from CheckScreenUpdate import PortTrace
from CheckVoxelBasisRotation import coefficients, reference as rotate

from CheckMapScene import ROOT, marker
from CheckMapSectorTables import reference
from CheckRowHighlight import make_context
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers, B, C, D, E, F, H, L, IXh, IXl, IYh, IYl, PC, SP


class Observation(bytearray):
    cpu = None

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if self.cpu and isinstance(address, int):
            if 0x997B <= address <= 0x99B0:
                self.reads.append((self.cpu.registers[PC], address, value))
            elif 0xCEC3 <= address < 0xCF43:
                self.resource.append(address)
        return value


def rotate_and_accelerate(station, action, voxal0, voxal):
    # перенос ядра ACTION, две части страницы 3 и копия состояния без дисковых вызовов
    banks = [bytearray(0x4000) for _ in range(8)]
    banks[5][0x2000:] = action[:0x2000]
    banks[5][0x2000:0x3F8F] = action[0x23D:0x21CC]
    banks[2][:] = action[0x2000:0x6000]
    banks[2][0x1BBD:0x1DBD] = station[0x983B:0x9A3B]
    banks[0][:] = action[0x6000:]
    assert len(voxal0) == 0x2C00 and len(voxal) == 0xEC8
    banks[3][:len(voxal0)+len(voxal)] = voxal0 + voxal
    m = RecordedBanks(banks=banks, out7ffd=16)
    seed = 0xA600
    cpu = Simulator(m, dict(SP=0xBFFE, IY=seed))
    r = cpu.registers
    ports = PortTrace(cpu)
    cpu.set_tracer(ports)

    def invoke(entry, stop=0x3FFF):
        m[0xBFFE], m[0xBFFF] = 255, 63
        r[SP] = 0xBFFE
        cpu.run(entry, stop)
        assert r[SP] == (0xC000 if stop == 0x3FFF else 0xBFFE) and m.o7ffd == 16

    # в начальном базисе только три диагональных слова #7FFF
    words = unpack('<9H', bytes(m[0x9B00:0x9B12]))
    assert words == (32767, 0, 0, 0, 32767, 0, 0, 0, 32767)
    assert bytes(m[0x9B95:0x9B98]) == bytes(3)
    table = coefficients(voxal0)
    # пять пропусков, затем 21 запрос поворота и десять проходов затухания
    # между вызовами сохраняем IY, на каждом шаге сверяем все девять слов по формуле VOXAL
    control = []
    for i in range(36):
        if 5 <= i < 26:
            invoke(0x7776)
        invoke(0x6F55)
        angle = m[0x9B95]
        control.append(angle)
        assert m[0x9B96] == m[0x9B97] == 0
        words, seed, *_ = rotate(words, (angle, 0, 0), seed, table)
        invoke(0xE047, 0xE0C0)
        assert bytes(m[0x9B00:0x9B12]) == pack('<9H', *words)
        assert 256*r[IYh] + r[IYl] == seed
        assert bytes(m[0x9B12:0x9B15]) == bytes((angle, 0, 0))
    assert control == [0]*5 + [1]*4 + [2]*3 + [3]*16 + [2]*2 + [1]*3 + [0]*3
    assert ports.writes == [(0x7FFD, 19), (0x7FFD, 16)] * 36
    direction = [int.from_bytes(bytes([m[pc]]), 'little', signed=True)
                 for pc in (0xCBD8, 0xCBEE, 0xCC09)]
    assert direction == [-1, -125, -4]
    # вход увеличения скорости сам проверяет разрешение и верхнюю границу
    speeds = [int.from_bytes(m[0xA78F:0xA791], 'little')]
    for _ in range(14):
        invoke(0x7680)
        speeds.append(int.from_bytes(m[0xA78F:0xA791], 'little'))
    assert speeds == list(range(20, 133, 8))
    invoke(0x6E72)
    values = [int.from_bytes(m[a:a+2], 'little', signed=True) for a in (0xE5B3, 0xE5D2, 0xE5ED)]
    assert values == [-1, -128, -4] and [n // 4 for n in values] == [-1, -32, -1]
    return bytearray(m[0:65536]), dict(initial_IY=0xA600, final_IY=seed, controls=control,
        basis_words=words, page_switches=len(ports.writes), coefficients=direction,
        speed_values=speeds, motion_components=values, input_sequence_prepared=True,
        assigned_speed_or_coefficients=False, complete_game_frames=False)


def move_context(m):
    # после возврата в банк 0 все последующие команды обхода работают в неизменном окне
    assert bytes(m[0x9D25:0x9D33]) == bytes.fromhex('0000 01010101 01010101 00810080')
    assert m[0x688A] == 0x3E and m[0x6E72] == 0x3A
    cpu = Simulator(m)
    initial = get_registers(dict(SP=0xBFFE, IX=0x1234, IY=0x5C3A), None, False)
    m[0xBFFE:0xC000] = bytes.fromhex('ff3f')
    # задана длина 44 при диапазоне 0..6 у обычного генератора
    # на каждом проходе проверяются все четыре слова, перекрывающие коды и оба байта мыши
    m[0x688B] = 44
    snapshots = {}
    for count in range(1, 1027):
        cpu.registers[:] = initial
        cpu.run(0x688A, 0x3FFF)
        assert cpu.registers[SP] == 0xC000 and m[0x688B] == 44
        expected = [32*count, 0x01010101+count, 0x01010101+count, 0x80008100+32*count]
        assert m[0x9D23:0x9D33] == b''.join(word.to_bytes(4, 'little') for word in expected)
        if count >= 1025:
            snapshots[count] = bytes(m[0x9CFD:0x9D33])
    assert snapshots[1025][40:].hex() == '0000020501010205010120010180'
    assert snapshots[1026][40:].hex() == '0000030501010305010140010180'
    return snapshots


def prepare_view(memory, sector):
    cpu = Simulator(memory)
    r = cpu.registers
    memory[0x7FFE:0x8000] = bytes.fromhex('ff3f')
    initial = get_registers(dict(SP=0x7FFE, IX=0x1234, IY=0x5C3A), None, False)
    # настройка экранных таблиц на 152 столбца и 96 строк
    r[:] = initial
    r[D], r[E] = 0, 0
    cpu.run(0xC49B, 0x3FFF)
    r[:] = initial
    r[H], r[L] = 95, 151
    cpu.run(0xD0C3, 0x3FFF)
    if sector is None:
        # фиксированное контрольное окно из WideMapAfterDockingVerification, без действий мыши
        memory[0x6300:0x6306] = bytes.fromhex('bad0384b9860')
    else:
        # для двух секторов используется ключ с номером 3 из исходной генерации 128 точек
        high = sector * 257
        r[:] = get_registers({'SP': 0x7FFE, 'DE': high, '^DE': high, 'HL': 0xF200}, None, False)
        cpu.run(0xC474, 0x3FFF)
        assert memory[0xF200:0xF300] == reference(sector, sector)[0]
        assert memory[0xF206:0xF208] == bytes((20, 24))
        # вычисление начала окна исходным центрированием с отсечением отрицательных координат
        memory[0x6304:0x6306] = bytes((152, 96))
        r[:] = initial
        r[D], r[E] = sector, sector
        r[L], r[H] = memory[0xF206:0xF208]
        cpu.run(0xC333, 0x3FFF)
        assert memory[0x6300:0x6304] == (bytes.fromhex('c8e80000') if sector else bytes(4))
    return bytes(memory)


def trace_keys(view, source, state, change=None):
    # копируется только наблюдаемый участок из ACTION, остальные данные берутся из станции
    m = Observation(view)
    m[0x997B:0x99B1] = state
    if change is not None:
        # положительный код остаётся положительным, меняется только проверяемый байт
        m[0x99A3+change] += 1
    before = bytes(m[0x997B:0x99B1])
    codes = before[40:]
    assert all(c < 128 for c in codes[:-1]) and codes[-1] == 128
    assert all(c > 0 for c in codes[2:13])
    ox, oy = m[0x6300]+256*m[0x6302], m[0x6301]+256*m[0x6303]
    expected = bytearray(m[0x4000:0x5B00])
    reads = []
    calls = []
    for index, code in enumerate(codes):
        reads.append((0xC100, 0x99A3+index, code))
        if not code or code >= 128:
            continue
        # проверка второго применения, для индексов 10..12 IX указывает на пройденные ранее коды
        key = 0x997B+4*index
        a, b, c, d = before[4*index:4*index+4]
        reads.extend((0xC109+3*j, key+j, value) for j, value in enumerate((a, b, c, d)))
        calls.append((key, a*256+c, b*256+d))

    cpu = Simulator(m, dict(PC=0xC0F9, SP=0x7FFE, IY=0x5C3A))
    r = cpu.registers
    m.reads, m.resource, m.cpu = [], [], cpu
    results = []
    # наблюдение настоящего вызова, взятого раннего RET NZ и фактических адресов чтения растра
    for _ in range(10000):
        pc = r[PC]
        if pc == 0xC124:
            break
        if pc == 0xC231:
            key, x, y = calls[len(results)]
            assert (r[IXh]*256+r[IXl], r[E]*256+r[C], r[D]*256+r[B]) == (key, x, y)
            assert r[H]*256+r[L] == 0xCEC3
            dx, dy = (x-ox-3) & 65535, (y-oy-3) & 65535
            old = bytes(expected)
            accepted = marker(expected, source, 0xCEC3, x, y, ox, oy, 152, 96)
            m.resource.clear()
            high_exit = False
        if pc == 0xC255 and not r[F] & 0x40:
            high_exit = True
            cpu.run()
            assert r[PC] == 0xC11B
            continue
        if pc == 0xC11B:
            assert m[0x4000:0x5B00] == expected
            assert high_exit == (dx > 255 or dy > 255)
            start = 0xCEC3 + 16*(dx & 7)
            assert m.resource == (list(range(start, start+14)) if accepted else [])
            changed = sum(a != b for a, b in zip(old, expected))
            assert bool(changed) == accepted
            results.append(dict(key=key, x=x, y=y, dx=dx, dy=dy, taken_C255=high_exit,
                                resource_reads=len(m.resource), bitmap_bytes_changed=changed))
        cpu.run()
    else:
        raise AssertionError('обход не завершился на первом отрицательном коде')
    m.cpu = None
    assert len(results) == len(calls) == 11 and reads == m.reads
    assert (r[H]*256+r[L], r[IXh]*256+r[IXl], r[SP]) == (0x99B1, 0x99AF, 0x7FFE)
    assert bytes(m[0x997B:0x99B1]) == before
    return dict(codes=codes.hex(), view=view[0x6300:0x6306].hex(), marker_calls=len(calls),
                code_and_key_reads=len(reads), last_three=results[-3:], bitmap=sha256(expected).hexdigest())

def dock_after_turn():
    # запуск станции и перенос исходных настроек при вылете, запросы файлов обслуживаются из TRD
    m = BasicLoadMemory()
    put(m, 0x6000, payload(4))
    cpu = Simulator(m, dict(PC=0x6300, SP=0x5FFF, IY=0x5C3A))
    r = cpu.registers
    trace(['--region', 'station', '--frames', '8'], boot_simulator=cpu, save_reports=False)
    assert r[PC] == 0x9A81
    cpu.set_tracer(PortTrace(cpu))
    before = bytes(m[0x99A3:0x99B1])
    assert before == payload(4)[0x39A3:0x39B1] == bytes.fromhex('0000 01010101 01010101 00810080')
    r[PC] = 0x7E5A
    run_to(cpu, 0x3D13)
    assert bytes(m[0x4168:0x4176]) == before
    departure = substitute_file_read(cpu, 17, b'ACTION  C', 0x4236)
    run_to(cpu, 0x6000)
    trace(['--frames', '2'], boot_simulator=cpu, save_reports=False)
    assert (r[PC], r[SP], m.o7ffd) == (0xA85E, 0xBFFC, 16)
    assert bytes(m[0x9D25:0x9D33]) == before and m[0x688B] == 1
    ports = PortTrace(cpu)
    cpu.set_tracer(ports)

    def invoke(entry, stop=0x3FFF):
        put(m, 0xBFFE, (255, 63))
        r[SP] = 0xBFFE
        cpu.run(entry, stop)
        assert m.o7ffd == 16 and r[SP] == (0xC000 if stop == 0x3FFF else 0xBFFE)

    # при этом входе IY и фаза накопителя приходят из полётного цикла
    seed = 256*r[IYh] + r[IYl]
    assert (seed, m[0x777C], m[0x6FC2]) == (0xFFFF, 0xC8, 0x49)
    words = unpack('<9H', bytes(m[0x9B00:0x9B12]))
    table = coefficients(payload(20))
    inputs = [0] + [1]*12 + [0]*5 + [1]*7 + [0]*11
    angles = []
    for down in inputs:
        if down:
            invoke(0x7776)
        invoke(0x6F55)
        angles.append(m[0x9B95])
        words, seed, *_ = rotate(words, (angles[-1], 0, 0), seed, table)
        invoke(0xE047, 0xE0C0)
        assert bytes(m[0x9B00:0x9B12]) == pack('<9H', *words) and seed == 256*r[IYh] + r[IYl]
    assert ports.writes == [(0x7FFD, 19), (0x7FFD, 16)] * len(inputs)
    assert [m[pc] for pc in (0xCBD8, 0xCBEE, 0xCC09)] == [254, 130, 252]
    # длительность каждого участка подбирается по сумме сдвигов, число элементов задано явно
    m[0x688B] = 44
    stages = []
    total = 0
    for presses, speed, components in [(13, 124, [-1, -122, -3]), (1, 132, [-2, -129, -4])]:
        for _ in range(presses):
            invoke(0x7680)
        invoke(0x6E72)
        assert int.from_bytes(m[0xA78F:0xA791], 'little') == speed
        assert [int.from_bytes(m[a:a+2], 'little', signed=True) for a in (0xE5B3,0xE5D2,0xE5ED)] == components
        origin = bytes(m[0x9B27:0x9D37])
        steps = [n // 4 for n in components]
        for _ in range(513):
            invoke(0x688A)
        # независимая проверка всей области движения, каждый заём ограничен своим 32-разрядным словом
        expected = bytearray()
        for i, word in enumerate(unpack('<132I', origin)):
            expected.extend(pack('<I', (word - 513 * steps[i % 3]) & 0xFFFFFFFF))
        assert bytes(m[0x9B27:0x9D37]) == expected and m[0x688B] == 44
        total -= 513 * steps[1]
        stages.append(dict(presses=presses, speed=speed, components=components, steps=steps,
                           passes=513, codes=bytes(m[0x9D25:0x9D33]).hex()))
    assert total == 32 * 1026
    # перенос в обратном направлении по тому же самому блоку, без записи состояния карты из стенда
    moved = bytes(m[0x997B+0x382:0x99B1+0x382])
    r[PC], r[SP] = 0x6CE4, 0xBFFC
    run_to(cpu, 0x3D13)
    assert bytes(m[0x4140:0x4176]) == moved
    arrival = substitute_file_read(cpu, 4, b'STATIONFC', 0x421F)
    run_to(cpu, 0x6300)
    assert bytes(m[0x997B:0x99B1]) == moved
    trace(['--region', 'station', '--frames', '2'], boot_simulator=cpu, save_reports=False)
    assert (r[PC], r[SP]) == (0x9A81, 0x5FFF) and bytes(m[0x997B:0x99B1]) == moved
    observed = open_after_return(cpu, code_end=0x99B1)
    assert observed['end_address'] == 0x99B0 and observed['skipped_by_high_byte'] == 11
    assert len(observed['reads']) == 58 and observed['irq_entries'] > 0
    assert observed['codes'] == moved[40:].hex() and observed['view'] == 'a91e384b9860'
    return dict(departure=departure, arrival=arrival, original_count=1, prepared_count=44,
                assigned_count_in_game_proved=False, initial_IY=65535, final_IY=seed,
                inputs=inputs, angles=angles, stages=stages, observed=observed,
                handler_order_and_docking_entry_prepared=True, file_reads_substituted=True,
                map_opened_by_mouse=True, station_interrupts=True, native_execution=False)


def verify():
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    station, source, banks = make_context()
    # проверка двух загруженных копий и физического адреса каждого наблюдаемого кода перед вылетом
    for slot, data in ((4, station), (7, source)):
        start = entries[slot]['offset']
        assert bytes(data) == disk[start:start+entries[slot]['length']]
    start = entries[17]['offset']
    action = disk[start:start+entries[17]['length']]
    assert len(action) == 0xA000
    memory = bytearray(65536)
    memory[0x4000:0x8000] = bytes(banks[5])
    memory[0x8000:0xC000] = bytes(banks[2])
    memory[0xC000:0xC000+len(source)] = source
    assert memory[0x997B:0x99B1] == station[0x397B:0x39B1]
    def file_bytes(slot):
        record = entries[slot]
        return disk[record['offset']:record['offset']+record['length']]

    flight, orientation = rotate_and_accelerate(memory, action, file_bytes(20), file_bytes(21))
    snapshots = move_context(flight)
    views = {s: prepare_view(memory.copy(), s) for s in (None, 0, 1)}
    # отличаем окно, действительно полученное через меню, от двух подготовленных видимых областей
    with redirect_stdout(io.StringIO()):
        docked = dock_after_turn()
    assert docked['observed']['codes'] == snapshots[1026][40:].hex()
    profiles = {}
    for count, state in snapshots.items():
        for sector in views:
            row = trace_keys(views[sector], source, state)
            profiles[count, sector] = row
            if sector is None:
                assert all(call['taken_C255'] for call in row['last_three'])
    assert [c['bitmap_bytes_changed'] for c in profiles[1025, 1]['last_three']] == [0, 8, 12]
    assert [c['bitmap_bytes_changed'] for c in profiles[1026, 0]['last_three']][0] > 0

    last = docked['observed']['calls'][-3:]
    assert [(r['key'],r['x'],r['y']) for r in last] == [
        (r['key'],r['x'],r['y']) for r in profiles[1026, 1]['last_three']]

    # сравнение пар с изменённым ровно на единицу кодом, включая смещения старших координат
    fields = []
    for index in range(2, 10):
        sector = 0 if index < 4 else 1
        original = profiles[1026, sector]
        modified = trace_keys(views[sector], source, snapshots[1026], index)
        target = index // 4
        diffs = []
        for j, (old, new) in enumerate(zip(original['last_three'], modified['last_three'], strict=True)):
            if j != target:
                assert old == new
            diffs.append((new['x']-old['x'], new['y']-old['y']))
        change = ((256, 0), (0, 256), (1, 0), (0, 1))[index % 4]
        assert diffs[target] == change and original['bitmap'] != modified['bitmap']
        before = original['last_three'][target]
        after = modified['last_three'][target]
        assert before['resource_reads'] == 14 and after['taken_C255'] == (index % 4 < 2)
        fields.append(dict(index=index, disk_offset=entries[4]['offset']+0x39A3+index,
                           action_address=0x9D25+index, station_address=0x99A3+index,
                           marker_index=target+10, read_pc=0xC109+3*(index % 4),
                           coordinate_difference=change, before=before, after=after))
    return dict(passed=True, original_disk_sha256=manifest['sha256'],
                script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                helpers={name: sha256((Path(__file__).parent/name).read_bytes()).hexdigest()
                         for name in ('CheckMapScene.py', 'CheckMapSectorTables.py', 'CheckRowHighlight.py',
                                      'CheckVoxelBasisRotation.py', 'CheckEffects.py',
                                      'CheckScreenUpdate.py', 'CheckActionParameterActivation.py',
                                      'CheckWideMapAfterDocking.py', 'CheckAwakenBasicRun.py',
                                      'CheckStationFlightCycle.py', 'TraceFlight.py')},
                snapshots=[dict(passes=n, sector=s, **row) for (n,s), row in profiles.items()],
                positive_code_controls=fields, prepared_count=44, orientation=orientation, steps=[-1,-32,-1],
                docking_profile=docked, isolated_overlay_profiles=dict(simulated_context_copies=True,
                    isolated_entries=True, station_input_emulated=False, interrupts=False),
                orientation_from_handlers=True, orientation_from_keyboard_in_full_game_proved=False, ordinary_count_reachability_proved=False,
                marker_entity_names_proved=False, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = verify()
    (ROOT/'Tools/Disasm/Reports/MapMarkerCoordinateOverlapVerification.json').write_text(
        json.dumps(result, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
    print('контрольных изменений', len(result['positive_code_controls']), 'исходных профилей', len(result['snapshots']))
