"""Наложение четырёх смещённых указателей на две записи объектов.

Документация: ../../../Docs/ActionObjectRecords.md#поля-записей-вместо-заголовка-модели
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

import CheckSt11PhaseBranches as branches
import CheckSt11QueuedMode as queue
from CheckSt11PhaseBranches import A, PC, SP, IFF, REPORTS, scene
from VerifySources import structure_symbols


# Смещения слотов записаны в шестнадцатеричной системе, как в ObjectRecords.asm.
CASES = {0x19: (0x13, 'LinkFlags', 0), 0x1B: (0x13, 'LinkFlags', 0),
         0xA7: (7, 'Unknown11', 1), 0xA9: (7, 'Unknown11', 2)}
SOURCES = (0xA5CC, 0xA2D1)


class TracedMemory(queue.QueueMemory):
    executing = False

    def see(self, address, mode, value):
        if not self.executing or not isinstance(address, int):
            return
        if address >= 0xC000 and self.o7ffd & 7 == 2:
            address -= 0x4000
        if address in SOURCES or scene.BUFFER <= address <= scene.BUFFER+2:
            self.log.append((self.pc, address, mode, value))

    def __getitem__(self, address):
        value = super().__getitem__(address)
        self.see(address, 'r', value)
        return value

    def __setitem__(self, address, value):
        self.see(address, 'w', value)
        super().__setitem__(address, value)


def setup(banks, registers):
    # В протокол попадают только обращения процессора, без чтения контрольных сумм и снимков.
    cpu, m, ports = queue.setup(banks, registers)
    m.log = []
    execute = cpu.run

    def one():
        m.pc = cpu.registers[PC]
        m.executing = True
        try:
            execute()
        finally:
            m.executing = False

    cpu.run = one
    return cpu, m, ports


def trial(snapshot, phase, step, value, baseline):
    cpu, m, _ = setup(*snapshot)
    r = cpu.registers
    _, _, pos = CASES[phase]
    address = baseline['source'] + pos
    assert not r[IFF] and m[address] == 0 and m.o7ffd == 0x10
    if value:
        m[address] = value
    record = branches.COPY(cpu, m, phase, step)
    if not value:
        assert record == baseline
    assert record['source'] == baseline['source'] and r[PC] == 0xD5D0
    exponent = value if pos == 1 else 0
    mask = value if pos == 2 else 0
    size = 8 if mask else 4
    stream = bytearray(size)
    stream[pos] = value
    assert record['bytes_written'] == size and bytes(m[scene.BUFFER:scene.BUFFER+size]) == stream
    # Проверяем каждое чтение исходного поля и возвращаемый размер блока.
    loads = [0xAAF0] if pos == 0 else [0xAAF2] if pos == 1 else [0xAAF4, 0xAAF8 if mask else 0xAB03]
    assert [e for e in m.log if e[1] in SOURCES] == [(pc, address, 'r', value) for pc in loads]
    stores = [0xAAF0, 0xAAF2, 0xAAF8 if mask else 0xAB03]
    assert [e for e in m.log if e[2] == 'w'] == [
        (pc, scene.BUFFER+i, 'w', stream[i]) for i, pc in enumerate(stores)]
    m.log.clear()
    displacement = (6-exponent) & 255
    points, patches = [], []
    for _ in range(650):
        pc = r[PC]
        if pc == 0xD7AB:
            points.append(r[SP])
        cpu.run()
        if pc in (0xD5DB, 0xD5DE, 0xD5E1):
            jr = dict(branches.PATCH)[pc]
            assert bytes(m[jr:jr+2]) == bytes((0x18, displacement))
            patches.append(pc)
        if pc == 0xD7AB:
            assert r[PC] == 0xD7B3 and mask
        if pc == 0xD5E8 and not r[A]:
            break
    assert r[PC] == 0xE4E4 and r[SP] == 0xBFF8 and m.o7ffd == 0x10
    assert patches == [pc for pc, _ in branches.PATCH]
    assert m.log == [(0xD5DA, 0x9F1D, 'r', exponent), (0xD5E5, 0x9F1E, 'r', mask)]
    assert points == [0x8E04+5*i for i in range(mask.bit_count())]
    assert m[0xD699] == 4+5*len(points)
    return size, displacement, len(points)


class SlotMemory(TracedMemory):
    def see(self, address, mode, value):
        if self.executing and isinstance(address, int):
            if 0xA2C0 <= address < 0xA300 or 0x9F1C <= address < 0x9F40:
                self.log.append((self.pc, address, mode, value))


def spawn(snapshot, reused, preferred):
    """Снимок слота до отрисовки. Входы вызываются раздельно и работают в одних банках."""
    from skoolkit.simutils import get_registers, IXh, IXl, IYh, IYl

    cpu, m, ports = setup(*snapshot)
    r = cpu.registers
    # Первые семь мест заняты. Записи 07 и 08 свободны в снимке после запуска.
    for i in range(7):
        m[0xA101+64*i] = 0
    assert bytes(m[0xA2C0:0xA2C2]) == bytes(m[0xA300:0xA302]) == b'\0\x80'
    assert bytes(m[0xA2E5:0xA300]) == bytes(27)

    def call(entry, **args):
        r[:] = get_registers(dict(PC=entry, SP=0xBFFE, **args), None, False)
        m[0xBFFE], m[0xBFFF] = 255, 63
        for _ in range(4000):
            if r[PC] == 0x3FFF:
                break
            cpu.run()
        assert (r[PC], r[SP], m.o7ffd) == (0x3FFF, 0xC000, 0x10)

    if reused:
        # Создание ракеты игрока, освобождение и первый поиск после освобождения.
        call(0x60E8, A=50, BC=0x1A00, **{'^AF':0x0100, '^BC':0x2100})
        assert r[IYh]*256+r[IYl] == 0xA2C0 and m[0xA2D1] == 1 and m[0xA2E5] == 2
        call(0xF03D, IY=0xA2C0)
        assert m[0xA2D8] == 255 and m[0xA2C1] == 128
        call(0xE9A1)
        assert m[0xA2D8] == 0 and r[IYh]*256+r[IYl] == 0xA300

    # Нулевые зерно и счётчик выбирают указатель 11, ST16k по #784F.
    for i in range(5):
        m[0x9BC1+i] = 0
    for i, value in enumerate((0, 0, 0x2800)):
        m[0x9B78+3*i], m[0x9B79+3*i] = value & 255, value >> 8
    assert m[0x9B83] == 0 and bytes(m[0x77AF:0x77B1]) == bytes.fromhex('4F78')
    call(0x7859)
    assert r[IXh]*256+r[IXl] == 0x7857 and r[IYh]*256+r[IYl] == 0xA2C0
    assert ports.writes == [(0x7FFD, 17), (0x7FFD, 16)]
    assert bytes(m[0xA2C0:0xA2CA]) == bytes.fromhex('00000000002800000000')
    assert m[0xA2CA] == 9 and m[0xA2E5] == 2*reused
    if preferred:
        # Выбор активной опоры класса 0, класса 3 в списке нет.
        call(0xF535)
        assert m[0xA2CA] == 11 and m[0xA2CD] == 0
    assert bytes(m[0xA2CF:0xA2DA]) == bytes((0,0,0,18,255,255,255,2*preferred,0,16,0))
    changes = [e for e in m.log if e[2] == 'w' and e[1] in (0xA2D1,0xA2D6,0xA2D8,0xA2E5)]
    expected = ([(0xE9BA,0xA2D8,0), (0x6124,0xA2D1,1), (0x612F,0xA2E5,2),
                 (0xF045,0xA2D8,255), (0xE9BA,0xA2D8,0)] if reused else [])
    expected += [(0xE9BA,0xA2D8,0), (0x790F,0xA2D1,0), (0x7925,0xA2D6,0), (0x792B,0xA2D8,16)]
    if preferred:
        expected.append((0xF56E,0xA2D6,2))
    assert changes == [(pc, a, 'w', v) for pc, a, v in expected], changes
    return (m.banks, snapshot[1]), changes


def check_allocated(initial, reused, preferred):
    snapshot, changes = spawn(initial, reused, preferred)
    slot = bytes(snapshot[0][2][0x22C0:0x2300])

    def verify(cpu, m, phase, step):
        # Первые десять вызовов изменили только координаты вида в записи 07.
        r = cpu.registers
        assert bytes(m[0xA2C0:0xA2DA]) == slot[:26] and bytes(m[0xA2E0:0xA300]) == slot[32:]
        assert bytes(m[0xA2DA:0xA2E0]) == bytes.fromhex('00000000b027')
        assert not [e for e in m.log if e[1] >= 0xA2E5]
        m.log.clear()
        source = 0xA2D0 if phase == 0xA7 else 0xA2CF
        # При A7 вторая фиксированная группа появляется только после #F56E.
        if phase == 0xA7:
            data = bytes.fromhex('00 00 12 FF FF FF')
            if preferred:
                data += bytes.fromhex('02 00 10 00')
            data += bytes(2)
            points = 2 + preferred
        else:
            # При A9 ноль завершает лишь фиксированные группы. Дальше идут блоки 3 и 16.
            data = slot[15:26] + bytes.fromhex('00000000b027') + bytes(5)
            data += bytes.fromhex('02 00 00 00') if reused else bytes(1)
            points = 0
        record = branches.COPY(cpu, m, phase, step)
        assert (record['source'],record['bytes_written']) == (source,len(data))
        assert bytes(m[scene.BUFFER:scene.BUFFER+len(data)]) == data
        loads = [(pc,a,v) for pc,a,op,v in m.log if a >= 0xA2C0 and op == 'r']
        assert [(a,v) for pc,a,v in loads if pc not in (0xAAF4,0xAB05)] == list(enumerate(data,source))
        assert [(a,v) for pc,a,op,v in m.log if op == 'w'] == list(enumerate(data,scene.BUFFER))
        tail = [e for e in loads if e[1] >= 0xA2E5]
        if phase == 0xA7:
            assert not tail
            assert [(pc,v) for pc,a,v in loads if a == 0xA2D8] == ([(0xAAFC,16)] if preferred else [])
        else:
            assert (0xAB0E,0xA2D8,16) in loads
            assert tail == ([(0xAB05,0xA2E5,2), (0xAB0E,0xA2E5,2), (0xAB0E,0xA2E6,0),
                             (0xAB0E,0xA2E7,0), (0xAB05,0xA2E8,0), (0xAB13,0xA2E8,0)] if reused
                            else [(0xAB05,0xA2E5,0), (0xAB13,0xA2E5,0)])
        m.log.clear()
        vertices = []
        for _ in range(1000):
            pc = r[PC]
            if pc == 0xE4E4:
                break
            if pc == 0xD7AB:
                vertices.append(r[SP])
            cpu.run()
            if pc == 0xD5ED and r[6]*256+r[7] == 0x9F24:
                assert r[3] == 16
        assert (r[PC],r[SP],m.o7ffd) == (0xE4E4,0xBFF8,16)
        assert vertices == [0x8E04+5*i for i in range(points)]
        assert ((0xD5ED,0x9F24,'r',16) in m.log) == (phase == 0xA7 and preferred)
        assert not [e for e in m.log if e[1] >= 0x9F32]
        return dict(phase=phase, source=source, size=len(data), copied=data.hex(),
                    vertices=vertices, last_record_reads=tail, reads_at_projection=m.log)

    with patch.object(scene, 'copy', verify):
        rows = [scene.frame(snapshot, phase) for phase in (0xA7,0xA9)]
    return dict(previous_missile=reused, preferred=preferred, field_writes=changes, copies=rows)


def check_live_missile(snapshot, player, preferred):
    """Два настоящих писателя A' и копия полей живой ракеты в подготовленной сцене."""
    from skoolkit.simutils import get_registers, IYh, IYl
    cpu, m, _ = setup(*snapshot)
    r = cpu.registers
    # Подготовка семи занятых мест, цели 00 и родителя 01. У записи 07 нужны нетронутые исходные байты.
    for n in range(7):
        m[0xA101+64*n] = 0
    assert m[0xA2C1] == 128 and m[0xA14B] == 0
    assert m[0x9C13] == m[0xA158] == 0
    if preferred:
        if player:
            m[0x9C13] = 1
        else:
            m[0xA158] = 8
    # Исходный A' намеренно противоположен ожидаемому результату. Ветка запуска должна его заменить.
    m[0xBFFE], m[0xBFFF] = 255, 63
    entry = 0x60AE if player else 0xF255
    r[:] = get_registers(dict(PC=entry, SP=0xBFFE, IX=0xA140, BC=0, **{'^AF':(1-player)<<8}), None, False)
    origin = []
    for _ in range(4000):
        pc = r[PC]
        if pc == 0x3FFF:
            break
        if pc in (0x60D7,0x60D9,0xF26C,0xF26D,0xF26E,0x60E8,0x6124):
            origin.append(pc)
        cpu.run()
    assert (r[PC],r[SP],m.o7ffd) == (0x3FFF,0xC000,0x10)
    assert origin == ([0x60D7,0x60D9] if player else [0xF26C,0xF26D,0xF26E])+[0x60E8,0x6124]
    reserve = 50 if preferred else 10
    assert r[IYh]*256+r[IYl] == 0xA2C0 and m[0xA2CA] == 8
    writes = [(pc,a,v) for pc,a,mode,v in m.log if mode=='w' and 0xA2D1<=a<=0xA2D3]
    assert writes == [(0x6124,0xA2D1,player),(0x6127,0xA2D2,17),(0x612B,0xA2D3,reserve)]
    state = bytes(m[0xA2CA:0xA2DA])
    assert state[3] == (26 if player else 1)
    live = m.banks, snapshot[1]

    def verify(cpu, ram, phase, step):
        # Расстановка сцены задаёт первые десять байтов каждого объекта. Состояние и параметры остаются от пуска.
        assert bytes(ram[0xA2CA:0xA2DA]) == state and not [e for e in ram.log if e[1]==0xA2D1]
        ram.log.clear()
        if phase == 0xA7:
            stream = bytes((0,player,17,reserve,0,0,0,0))
            source, readers, vertices = 0xA2D0,[0xAAF2],2
        else:
            stream = bytes((0,0,player,17,reserve,0))+bytes(2*player)
            source, readers, vertices = 0xA2CF,[0xAAF4,0xAAF8 if player else 0xAB03],player
        record = branches.COPY(cpu,ram,phase,step)
        assert record['source'] == source and record['bytes_written'] == len(stream)
        assert bytes(ram[scene.BUFFER:scene.BUFFER+len(stream)]) == stream
        assert [e for e in ram.log if e[1]==0xA2D1] == [(pc,0xA2D1,'r',player) for pc in readers]
        assert [(a,v) for pc,a,op,v in ram.log if op=='w'] == list(enumerate(stream,scene.BUFFER))
        # Каждый из трёх операндов меняется. Считаем только реально исполненные переходы.
        reg = cpu.registers
        ram.log.clear()
        jumps, stores = [], []
        before = bytes(ram[0x8E00:0x8E0A])
        delta = 6-stream[1]
        for steps in range(600):
            pc, sp = reg[PC],reg[SP]
            if pc == 0xE4E4:
                break
            cpu.run()
            for writer, jr in branches.PATCH:
                if pc == writer:
                    assert bytes(ram[jr:jr+2]) == bytes((0x18,delta))
                    stores.append(pc)
                if pc == jr:
                    jumps.append((pc,reg[PC],sp))
        assert (reg[PC],reg[SP],ram.o7ffd) == (0xE4E4,0xBFF8,0x10)
        assert stores == [pc for pc,_ in branches.PATCH]
        assert jumps == [(jr,jr+2+delta,0x8E04+5*i) for i in range(vertices) for jr in (0xD7AB,0xD7C6)]
        assert ram[0xD699] == 4+5*vertices
        assert ram.log[:2] == [(0xD5DA,0x9F1D,'r',stream[1]),(0xD5E5,0x9F1E,'r',stream[2])]
        # Контроль обеих пар координат и сохранения ClipCode в каждой физической записи.
        points = bytes(ram[0x8E00:0x8E0A])
        value = 0x1D if phase == 0xA9 and preferred else 0x1C
        expected = bytearray(before)
        for i in range(vertices):
            expected[5*i:5*i+4] = bytes((value,128,value,0))
        assert points == expected, (player,preferred,phase,points.hex(),expected.hex())
        return dict(phase=phase, source=source, copied=stream.hex(), field_readers=readers,
                    displacement=delta, patch_sites=stores, jumps=jumps, vertices=vertices,
                    before=before.hex(), after=points.hex(), instructions_to_return=steps)

    with patch.object(scene,'copy',verify):
        rows = [scene.frame(live, phase) for phase in (0xA7,0xA9)]
    return dict(entry=entry, player=player, preferred=preferred, origin=origin, field_writes=writes,
                state_from_0A_to_19=state.hex(), copies=rows, scene_replaces_coordinates_and_model=True)


def main():
    basis = json.loads((REPORTS / 'St11PhaseCopyVerification.json').read_bytes())
    assert basis['original_disk_sha256'] == sha256(scene.DISK).hexdigest()
    layout = structure_symbols()
    assert (layout['FACTIONRECORD'], layout['FRENDERPROJECTEDPOINT']) == (64, 5)
    assert (layout['FACTIONMODELHEADER.BOUNDMANTISSA'], layout['FACTIONMODELHEADER.SCALEEXPONENT'],
            layout['FACTIONMODELHEADER']+layout['FACTIONMODELGROUP.MASK']) == (0, 1, 2)
    # Среди всех 256 смещений выделяем только источники, чьи первые три байта попали в записи.
    hits = {row['phase'] for row in basis['copies']
            if scene.RECORDS-2 <= row['source'] < scene.RECORDS+26*64}
    assert hits == CASES.keys()
    # Сверка приведений полей физической записи 07 к двум разным началам заголовка.
    symbols = json.loads((REPORTS/'Symbols.json').read_bytes())
    assert symbols['ActionObjectRecords.Record07.OffsetScaleLow'] + layout['FACTIONMODELHEADER.SCALEEXPONENT'] == 0xA2D1
    for name,phase,key in [('OffsetScaleLow',0xA7,'ClassCode'),('Phase2OrTarget',0xA9,'Unknown11')]:
        src = symbols['ActionObjectRecords.Record07.'+name]
        assert src == basis['copies'][phase]['source']
        for group,field in [('MASK',key),('COMPONENT0','EffectReserve' if phase==0xA7 else 'ClassCode')]:
            value = src + layout['FACTIONMODELHEADER'] + layout['FACTIONMODELGROUP.'+group]
            assert value == symbols['ActionObjectRecords.Record07.'+field]
    assert symbols['ActionObjectRecords.Record07.EffectReserve'] == 0xA2D3
    initial = scene.boot_state()
    action = scene.payload(17)

    def replay(cpu, m, phase, step):
        assert not [e for e in m.log if e[1] in SOURCES]
        slot, name, pos = CASES[phase]
        address = scene.RECORDS + 64*slot + layout['FACTIONRECORD.'+name.upper()]
        assert address in SOURCES and action[address-0x6000] == m[address] == 0
        baseline = basis['copies'][phase]
        assert baseline['source'] == address-pos
        # Первые десять вызовов не обращаются к этим двум байтам. Ветвим снимок на одиннадцатом.
        snapshot = m.banks, cpu.registers.copy()
        results = [trial(snapshot, phase, step, v, baseline) for v in range(256)]
        lengths, offsets, vertices = zip(*results)
        return dict(phase=phase, source=address-pos, instance=f'Record{slot:02X}.{name}', address=address,
                    position=pos, original_byte=0, copied_lengths=dict(Counter(lengths)),
                    distinct_displacements=len(set(offsets)), vertices=dict(sorted(Counter(vertices).items())),
                    total_points=sum(vertices), all_return_to=0xE4E4)

    with patch.object(queue, 'QueueMemory', TracedMemory), patch.object(scene, 'setup', setup), \
            patch.object(scene, 'copy', replay):
        rows = [scene.frame(initial, phase) for phase in sorted(hits)]
    assert sum(row['total_points'] for row in rows) == 1024
    with patch.object(queue, 'QueueMemory', SlotMemory), patch.object(scene, 'setup', setup):
        allocated = [check_allocated(initial,a,b) for a in (False,True) for b in (False,True)]
        launched = [check_live_missile(initial,a,b) for a in (0,1) for b in (False,True)]
    assert sum(c['vertices'] for launch in launched for c in launch['copies']) == 10
    result = dict(passed=True, launched=launched, allocated=allocated, separate_procedure_entries=True, original_disk_sha256=basis['original_disk_sha256'],
                  source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), rows=rows,
                  original_cases=len(rows), ram_controls=len(rows)*255, prepared_object_list=True,
                  disk_calls_substituted=True, interrupts_during_test=False, usual_game_scene_proved=False,
                  native_execution=False, assembly_executed=False)
    (REPORTS / 'St11RecordHeadersVerification.json').write_text(
        json.dumps(result, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
    print('PASS: 4 original cases, 1020 RAM controls, 1024 projected points, 8 frames after slot allocation, 8 with missile state')


if __name__ == '__main__':
    main()
