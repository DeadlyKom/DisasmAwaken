"""Косвенные чтения и записи всех EndNN.Unknown00 после расчёта двух позиций Z80.

Документация: ../../../Docs/ActionSpawnPhysicalRows.md#оба-кэша-радара-из-координат-объектов
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckActionTextQueueCalls import Memory, Ports
from CheckMusic import ROOT, Simulator, get_registers, PC, SP


# адрес младшего байта, углы, XYZ первой записи и по одному XYZ второй для чтения и записи
# первая запись задаёт AF′, вторая оставляет BC перед отказом по глубине
CASES = (
    (0x77C1, (254, 85, 200), (11621, -16533, -1522), (27719, 25845, 28221), (27684, 25969, 27999)),
    (0x77CB, (254, 85, 200), (11621, -16533, -1522), (27373, 27087, 25996), (27339, 27211, 25774)),
    (0x77D5, (254, 85, 200), (11621, -16533, -1522), (27028, 28328, 23771), (26994, 28452, 23548)),
    (0x77DF, (173, 189, 118), (18502, 7565, -3582), (-28136, 26848, -24604), (-28172, 26625, -24716)),
    (0x77E9, (101, 42, 16), (15482, -11077, -7097), (-22643, -27665, 28248), (-22572, -27490, 28423)),
    (0x77F3, (127, 152, 134), (1303, 8356, 18448), (-25570, 27612, -24613), (-25358, 27647, -24755)),
    (0x77FD, (145, 169, 245), (-12907, -10807, 11156), (21941, -27894, -27654), (21832, -27772, -27852)),
    (0x7807, (160, 73, 205), (3149, -17912, -8809), (-27236, 25569, -25782), (-27420, 25568, -25605)),
    (0x7811, (141, 174, 61), (11597, -12486, 10977), (25918, 25812, -26769), (25837, 25712, -26987)),
    (0x781B, (8, 102, 255), (16681, 9423, -6788), (-24320, 26875, 27589), (-24526, 26909, 27440)),
    (0x7825, (8, 102, 255), (16681, 9423, -6788), (-26379, 27211, 26096), (-26585, 27245, 25947)),
    (0x782F, (227, 219, 208), (1312, 20186, -2652), (27965, -24449, -28188), (28150, -24546, -28035)),
    (0x7839, (83, 211, 239), (-18528, 3911, 7487), (27932, -26061, 28405), (27957, -26293, 28301)),
    (0x7843, (123, 55, 191), (-9829, -13953, -10365), (-27434, 28663, 27143), (-27405, 28603, 27390)),
    (0x784D, (184, 76, 208), (8035, -16361, -8684), (-27434, 28628, -28264), (-27683, 28607, -28215)),
    (0x7857, (75, 220, 153), (-974, -19659, 5089), (27672, 28088, 28059), (27900, 28158, 27960)),
)
ENDS = {a + delta for a, *_ in CASES for delta in (0, 1)}
REPORTS = ROOT / 'Tools/Disasm/Reports'


class Trace(Memory):
    pc = None
    watched = ENDS

    def selected(self, address):
        # ниже #C000 адрес фиксирован, в верхнем окне наблюдаем только ACTION
        return address in self.watched and (address < 0xC000 or self.o7ffd & 7 == 0)

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if self.pc is not None and isinstance(address, int) and self.selected(address):
            self.reads.append((self.pc, address, value))
        return value

    def __setitem__(self, address, value):
        if self.pc is not None:
            if self.selected(address):
                self.writes_to_ends.append((self.pc, address, value))
            if address == 0x7B61:
                self.counts.append((self.pc, value))
            if 0xA11A <= address <= 0xA11F or 0xA15A <= address <= 0xA15F:
                self.cache.append((self.pc, address))
        super().__setitem__(address, value)


def load_banks(disk, entries):
    # загрузка только исходных дисковых байтов с учётом переноса ActionBoot
    banks = [bytearray(0x4000) for _ in range(8)]
    banks[1][:] = banks[5][:] = b'\xa5' * 0x4000
    for slot, bank, offset in ((17, 5, 0x2000), (20, 3, 0), (21, 3, 0x2C00),
                               (22, 1, 0), (23, 1, 0x1ADE), (24, 4, 0)):
        entry = entries[slot]
        start = entry['offset']
        sectors = disk[start:start + entry['allocated_length']]
        assert sha256(sectors).hexdigest() == entry['sectors_sha256']
        raw = sectors[:entry['length']]
        assert raw == (ROOT / (entry['path'] + '.bin')).read_bytes()
        if slot == 17:
            banks[5][0x2000:] = raw[:0x2000]
            banks[2][:] = raw[0x2000:0x6000]
            banks[0][:] = raw[0x6000:]
            banks[5][0x2000:0x3F8F] = raw[0x23D:0x21CC]
        else:
            banks[bank][offset:offset + len(raw)] = raw
    assert all(len(bank) == 0x4000 for bank in banks)
    return banks


def execute(banks, case, opcode, countdown, *, watched=ENDS, store_from_count=False, sector=None, capture=None, rotations=None, snapshot=None, commands=None):
    address, angles, first, read_xyz, write_xyz = case
    second = write_xyz if opcode == 2 else read_xyz
    if store_from_count:
        assert countdown and opcode in (3, 4)
    # INC B заменяет INC BC на тех адресах, где X=#80 был бы отсечён до загрузки C
    bc = address - (256 if opcode == 4 else int(opcode not in (2, 0xC9)))
    first_y, next_af = (44, 0x0314) if store_from_count else (32, 0x0B09)
    m = Trace(banks=[b.copy() for b in banks], out7ffd=0x11)
    m.watched = watched
    assert address in watched
    # проверка первоначального значения по физическому банку до переключения окна
    bank = 5 if address < 0x8000 else 2 if address < 0xC000 else 0
    initial = banks[bank][address & 0x3FFF]
    m.reads, m.counts, m.cache, m.writes_to_ends = [], [], [], []
    cpu = Simulator(m)
    ports = Ports(m)
    cpu.set_tracer(ports)
    r = cpu.registers
    gates, calls, after_read = [], [], []
    scanned, speeds, dispatch = [], [], []
    if commands:
        from CheckFlightKeyPairs import PairPorts
        pairs=[tuple(m[a:a+2]) for a in range(0x9D4C,0x9D82,2)]
        targets=[m[a]+256*m[a+1] for a in range(0x7017,0x704D,2)]
        assert len(pairs)==len(targets)==27 and pairs[0]==pairs[-1]==(0xFD,2)
        assert targets[-1]==0xC0C9 and targets[:6]==[0x7753,0x7776,0x770D,0x7730,0x76C7,0x76EA]
        assert pairs[8]==(0x7F,2) and targets[8]==0x76A3

    def word(a, value):
        m[a], m[a + 1] = value & 255, (value >> 8) & 255

    def run(start, stop):
        r[PC] = start
        for steps in range(30000):
            pc = r[PC]
            if pc == stop:
                m.pc = None
                return steps
            # наблюдение входов и фактически исполняемого байта сразу после INC BC
            if pc in (0x7B60, 0x7B61):
                assert m.o7ffd == 0x10
            if pc == 0x7B58:
                assert r[2] * 256 + r[3] == bc and r[16] * 256 + r[17] == next_af
                assert r[SP] == 0xBFFC and bytes(m[0xBFFC:0xBFFE]) == b'\x6a\xa8'
                calls.append(m[0x7B61])
            if pc == 0x7B61:
                assert r[2] * 256 + r[3] == address and r[0] == 0x80
                gates.append(m[pc])
            if pc == 0x7B66:
                after_read.append(r[0])
            if commands and pc==0x6F4D:
                dispatch.append(256*r[6]+r[7])
            m.pc = pc
            cpu.run()
        raise AssertionError((hex(address), hex(start), hex(r[PC])))

    # подготовка двух активных записей класса 0 и конечного маркера
    assert bytes(m[0x7B60:0x7B63]) == b'\x3e\x00\x3d'
    if sector is not None:
        # окно CONTROL, свёртка читает обе пары из общей части, индекс не участвует в XOR
        assert opcode in (2, 3, 4, 0xC9)
        word(0x9BC6, sector[0])
        word(0x9BC8, sector[1])
        r[:] = get_registers({'SP': 0xBFFE}, None, False)
        run(0xDDE8, 0xDE0A)
    elif opcode != 0x3E:
        r[:] = get_registers({'HL': opcode, 'DE': 0}, None, False)
        run(0xDDFB, 0xDE0A)
    assert m[0x7B60] == opcode
    m.out7ffd(0x10)
    for base, xyz in ((0xA100, first), (0xA140, second)):
        for i in range(64):
            m[base + i] = 0
        for i, value in enumerate(xyz):
            assert abs(value >> 8) < 0x70
            word(base + 2 * i, value)
    word(0xA180, 0x8080)
    if commands:
        assert m[0xA78F]==20 and m[0xA790]==0
    else:
        word(0xA78F, 0)
    m[0x9C2B] = 0
    assert bytes(m[0x9B00:0x9B12]) == bytes.fromhex('ff7f000000000000ff7f000000000000ff7f')
    r[:] = get_registers({'IY': 0, 'SP': 0xBFFE}, None, False)
    word(0xBFFE, 0x3FFF)
    # для End11 перед кадром выполняются четыре поворота с сохранением базиса и IY
    prefix = ((215, 254, 230), (3, 202, 148), (241, 213, 251), (73, 27, 81)) if address == 0x7857 else ()
    if rotations is not None:
        prefix = rotations
    for rotation in prefix:
        for i, angle in enumerate(rotation):
            m[0x9B12 + i] = angle
        run(0xADB7, 0x3FFF)
        assert m.o7ffd == 0x10 and r[SP] == 0xC000
        r[SP] = 0xBFFE
    if commands:
        # углы следующего оборота дают сами обработчики клавиш и шаг затухания
        assert not prefix and rotations is None
        prefix=[]
        for n,entries in enumerate(commands,1):
            # каждый скан использует все 27 условий, включая второе назначение S
            keys=tuple(pairs[targets.index(entry)] for entry in entries)
            assert len({row for row,_ in keys})==len(keys)
            expected=[t for p,t in zip(pairs,targets) if p in keys]
            keyboard=PairPorts(m,keys)
            cpu.set_tracer(keyboard)
            start=len(dispatch)
            r[SP]=0xBFFE
            run(0x6E6C,0x3FFF)
            assert m.o7ffd==0x10 and r[SP]==0xC000 and not keyboard.events
            assert dispatch[start:]==expected
            assert keyboard.reads==[((row<<8)|254,255^dict(keys).get(row,0)) for row,_ in pairs]
            assert [tuple(m[a:a+2]) for a in range(0x9D4C,0x9D82,2)]==pairs
            scanned.extend(keyboard.reads)
            speeds.append(int.from_bytes(bytes(m[0xA78F:0xA791]),'little',signed=True))
            cpu.set_tracer(ports)
            current=tuple(m[0x9B95:0x9B98])
            r[SP]=0xBFFE
            if n < len(commands):
                prefix.append(current)
                run(0xE047,0xE0C0)
                assert r[SP]==0xBFFE and m.o7ffd==0x10
            else:
                assert current==angles
    else:
        for i, angle in enumerate(angles):
            m[0x9B95 + i] = angle
    rendered = run(0xE020, 0x3FFF)
    assert m.o7ffd == 0x10 and r[SP] == 0xC000
    assert ports.events.count((0x7FFD, 0x13)) == 1 + len(prefix)
    assert (0x7FFD, 0x14) in ports.events
    # адреса каждой пары байтов определяют именно PUSH, записавшие готовые координаты
    generated = {(pc, base + i) for base in (0xA11A, 0xA15A)
                 for i, pc in enumerate((0xE169, 0xE169, 0xE164, 0xE164, 0xE160, 0xE160))}
    assert generated <= set(m.cache)
    positions = bytes(m[0xA11A:0xA120]) + bytes(m[0xA15A:0xA160])
    assert positions[1::2] == bytes([224, first_y, 64, bc & 255, bc >> 8, 128])
    if address==0x688B:
        # проекция до проходов радара действительно читает прежний нулевой счётчик
        assert m.reads==[(0x6B21,0x688B,0)] and not m.writes_to_ends
        m.reads.clear()
    assert not m.reads and not m.counts
    m.cache.clear()
    if countdown:
        # исходный SetCountdown получает #FF и сам подставляет #08 в команду планировщика
        r[:] = get_registers({'AF': 0xFF44, 'DE': 3, 'SP': 0xBFFE}, None, False)
        run(0x79A8, 0x3FFF)
        assert m.counts == [(0x79A8, 255), (0x79B4, 8)]
    assert m[0x7B59] == 128 and m[0x7B61] == (8 if countdown else 0)
    # рамка UpdateFrame подготовлена один раз, CALL DrawRadar сам записывает возврат
    m.out7ffd(0x11)
    m[0xE2B0] = m[0xE2BC] = 0
    word(0xBFFE, 0xA85C)
    r[SP] = 0xBFFE
    for n in range(1, 17):
        m.out7ffd(0x11)
        run(0xAABB, 0xA86A)
        assert r[SP] == 0xBFFE and m.o7ffd == 0x10 and len(calls) == n
        assert not m.cache
        read = n == 16 and opcode in (3, 4) and countdown and not store_from_count
        assert m.reads == ([(0x7B61, address, initial)] if read else [])
        writes = [(0x7B60, address, 128)] * (n // 8 if opcode == 2 else 0)
        if store_from_count and n == 16:
            writes.append((0x7B61, address, 128))
        assert m.writes_to_ends == writes
    expected = {
        (0xC9, False): ([], [], []),
        (0x3E, False): ([], [], [255, 255]),
        (0x3E, True): ([], [7, 6], []),
        (2, False): ([0, 127], [127, 127], []),
        (3, False): ([0, 127], [127, 127], []),
        (3, True): ([8, 10], [10], [(initial-1) & 255]),
    }
    if store_from_count:
        ops, saved, branch = [8, 2], [2, 127], []
    elif countdown and opcode in (3, 4) and initial == 0x80:
        ops, saved, branch = [8, 10], [10, 127], []
    else:
        ops, saved, branch = expected[3 if opcode == 4 else opcode, countdown]
    assert gates == ops and after_read == branch
    assert m.counts[2 * int(countdown):] == [(0x79A8, v) for v in saved]
    if snapshot is not None:
        snapshot.append(m)
    if capture is not None:
        # передаём окно реальной памяти после последнего вызова, без прямой записи целевого байта
        assert m.o7ffd == 0x10
        capture.append(bytes(m[0xC000:0x10000]))
    scan={}
    if commands:
        scan['scanner']=dict(reads=len(scanned),targets={hex(t):dispatch.count(t) for t in sorted(set(dispatch))},
                              speed_chain=speeds,source_rows=pairs[:9],
                              input_hash=sha256(bytes(v for _,v in scanned)).hexdigest())
    return dict(**scan,prefix_angles=prefix, rendered_steps=rendered, positions_hex=positions.hex(),
                count_opcodes=gates, count_writes=m.counts, reads=m.reads, writes=m.writes_to_ends, A_at_7B66=after_read)


def check():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {e['slot']: e for e in manifest['entries']}
    banks = load_banks(disk, entries)
    symbols = json.loads((REPORTS / 'Symbols.json').read_bytes())
    names = {symbols[f'ActionSpawnTemplates.End{i:02}']: f'End{i:02}' for i in range(16)}
    assert set(names) == {a for a, *_ in CASES} == set(range(0x77C1, 0x7858, 10))
    cases = []
    for case in CASES:
        a, angles, first, second, writer = case
        offset = entries[17]['offset'] + 0x23D + a - 0x6000
        assert disk[offset:offset + 2] == banks[5][a - 0x4000:a - 0x4000 + 2] == b'\xff\x80'
        profiles = [execute(banks, case, opcode, countdown)
                    for opcode in (0x3E, 3) for countdown in (False, True)]
        assert all(p['positions_hex'] == profiles[0]['positions_hex'] for p in profiles)
        written = execute(banks, case, 2, False)
        cases.append(dict(name=names[a], address=a, disk_offset=offset, first_xyz=first, second_xyz=second,
                          angles=angles, read=profiles[-1], writer_xyz=writer, write=written))
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
                  producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  profiles_per_end=5, radar_calls_per_profile=16,
                  controls_without_reads=['3E/00', '3E/08', '03/00'], conditional_reader='03/08',
                  conditional_writer='02/00',
                  prepared_records_angles_key_and_partial_frame=True, prepared_cache=False,
                  full_game_reachability_proved=False, IRQ=False, assembly=False, native_run=False, cases=cases)
    (REPORTS / 'SpawnEndRadarPositionsVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Ограничителей {len(cases)}, профилей {5 * len(cases)}, вызовов радара {80 * len(cases)}')


if __name__ == '__main__':
    check()
