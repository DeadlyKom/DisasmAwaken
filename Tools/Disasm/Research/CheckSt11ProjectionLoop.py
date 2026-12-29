"""возврат из экрана через маски полигона и петля масштаба записи 0.

документация ../../../Docs/ControlsObjectProjection.md#петля-после-возврата-через-маску-полигона
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckSt11PhaseCopy import boot_state, DISK, REPORTS, PC, SP, setup
from CheckSt11OccupiedNodeRaster import payload, QueueMemory, PortTrace, Simulator
from skoolkit.simutils import A, F, B, IFF, IM, R, T


LOOP = (0xE592, 0xE595, 0xE597, 0xE59A, 0xE59D)
BODY = bytes.fromhex('CC AA 3E 06 94 21 C8 00 32 9E E5 18 F3')


class Watch(QueueMemory):
    tracking = False

    def __setitem__(self, address, value):
        if self.tracking:
            if address in (0xA106, 0xA112) or self.o7ffd == 16 and address == 0xE59E:
                self.changes.append((self.pc, address, value))
            if self.pc in (0x44C6, 0x44E6) and 0xBFF4 <= address <= 0xBFF7:
                self.stack_writes.append((self.pc, address, value))
        super().__setitem__(address, value)


def physical_inputs():
    manifest = json.loads((REPORTS.parent / 'Disk/Manifest.json').read_bytes())
    assert sha256(DISK).hexdigest() == manifest['sha256']
    entries = {e['slot']:e for e in manifest['entries']}
    for slot in (17, 24):
        e = entries[slot]
        assert DISK[e['offset']:e['offset']+e['length']] == payload(slot)
    action, objects = payload(17), payload(24)
    # связь байтов после переноса в банк 5 с началом двухчастного потока
    assert action[0x08F6] == 0x1D and action[0x0902] == 0x2F
    assert action[0x3E1C:0x3E20] == bytes.fromhex('A5 C0 CC C0')
    # конец четырёхугольника и начало следующей грани Kd28
    assert objects[0xCBC:0xCC5] == bytes.fromhex('24 23 00 19 0F 13 23 0F 14')
    assert action[0x2D5E:0x2D65] == bytes.fromhex('00 00 E0 1F E0 1D E0')
    # смещение исходного JR равно FE, вход E592 находится внутри CALL
    assert action[0x858E:0x859F] == bytes.fromhex('DD 7E 06 CD') + BODY[:-1] + bytes([0xFE])
    flow = (REPORTS / 'ControlFlow.json').read_bytes()
    group, = (g for g in json.loads(flow) if g['name'] == 'Action')
    code = {row['address']:row for row in group['instructions']}
    sites = {}
    for start, end in ((0xD267, 0xD268), (0xF85E, 0xF863), (0xE55C, 0xE567), (0xE58E, 0xE59F),
                       (0xAACC, 0xAAE2), (0xAB1B, 0xAB23), (0xAB0E, 0xAB10)):
        pc = start
        while pc < end:
            row = code[pc]
            assert row['slot'] == 17 and row['offset'] == pc - 0x6000
            pos = entries[17]['offset'] + row['offset']
            raw = bytes.fromhex(row['hex'])
            assert raw == DISK[pos:pos+len(raw)]
            sites[pc] = (pos, raw.hex())
            pc += len(raw)
        assert pc == end
    return dict(original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow).hexdigest(),
                opcodes=sites, model_word_disk=entries[24]['offset']+0xCC0,
                model_offset_disk=entries[17]['offset']+0x8F6, class_disk=entries[17]['offset']+0x902)


def frame(inputs):
    # срез после первого кадра, те же десять подготовленных объектов, что в St11PhaseDispatch
    banks, registers = boot_state()
    m = Watch(banks=[b.copy() for b in banks], out7ffd=16)
    cpu = Simulator(m)
    r = cpu.registers
    r[:] = registers
    cpu.set_tracer(PortTrace(cpu))
    m.events, m.writes, m.changes, m.stack_writes = [], [], [], []
    for n in range(10):
        x = 640 if n == 2 else 2 if n == 4 else 0
        words = ((400, 64, 1761, 0xEC, 192) if n == 9 else
                 (x, 0, 0x2100+256*n, 0, 0x8F if n == 2 else 0))
        for j, value in enumerate(words):
            a = 0xA100 + 64*n + 2*j
            m[a], m[a+1] = value & 255, value >> 8
    m[0xA380], m[0xA381] = 255, 128
    assert r[PC] == 0xA85E and m[0xA106] == m[0xA112] == 0
    assert bytes(m[0x9E1C:0x9E20]) == payload(17)[0x3E1C:0x3E20]
    assert bytes(m[0x8D5E:0x8D65]) == payload(17)[0x2D5E:0x2D65]
    assert bytes(m.banks[4][0xCBC:0xCC5]) == payload(24)[0xCBC:0xCC5]
    assert m[0x66B9] == DISK[inputs['model_offset_disk']] and m[0x66C5] == DISK[inputs['class_disk']]

    def word(a):
        return m[a]+256*m[a+1]

    # контрольная точка предыдущего исследования, затем все переходы до петли масштаба
    old = json.loads((REPORTS / 'St11PhaseDispatchVerification.json').read_bytes())
    assert old['passed'] and old['original_disk_sha256'] == inputs['original_disk_sha256']
    reference, = (q for q in old['cases'] if q['x2'] == 640 and q['x4'] == 2)
    assert reference['instructions'] == 251085 and reference['stop'] == 0x448D
    assert sha256(bytes(m[0:0x4000])).hexdigest() == reference['rom_sha256']
    route = (0x448D, 0x44C6, 0x44E6, 0xD267, 0x8D5E, 0x8D64, 0xF85E, 0xE55C, 0xE58E,
             0xE591, 0xAACC, 0xAAD8, 0xE594, 0xE59A, 0xE59D, 0xE592)
    checkpoints, rst, patch = [], 0, None
    m.tracking = True
    for step in range(280000):
        pc = r[PC]
        assert not (m.o7ffd == 17 and pc in (0xE4B7, 0xE606, 0xE608))
        if step >= reference['instructions']:
            assert m.o7ffd in (16, 20)
            if pc == 0x38:
                rst += 1
            if pc in route:
                assert pc == route[len(checkpoints)]
                checkpoints.append((step, pc, r[SP], m.o7ffd))
            if pc == 0x448D:
                assert step == reference['instructions'] and r[SP] == 0xBFF8
                assert m[0xA106] == 0x1D and m[0xA112] == 0x2F
            if pc in (0x44C6, 0x44E6):
                assert m[pc] == 0xD5
            if pc == 0xD267:
                assert word(r[SP]) == 0x8D5E
            if pc == 0x8D64:
                assert word(r[SP]) == 0xF85E and not r[F] & 4
            if pc == 0xF85E:
                assert word(r[SP]) == 0xA100
            if pc == 0xE591:
                assert r[A] == 0x1D
            if pc == 0xAAD8:
                assert m.o7ffd == 20 and r[6:8] == [0xCC, 0xC0] and word(0xCCC0) == 0x130F
            if pc == 0xE594:
                assert m.o7ffd == 16 and r[6:8] == [0x13, 0x0F]
            if pc == 0xE59A:
                assert m[0xE59E] == 0xFE and r[A] == 0xF3
                patch = step
            if pc == 0xE592:
                break
            if pc in inputs['opcodes']:
                _, code = inputs['opcodes'][pc]
                expected = bytes.fromhex(code)
                if pc == 0xE59D:
                    assert patch == step-1
                    expected = bytes.fromhex('18 F3')
                assert bytes(m[pc:pc+len(expected)]) == expected
        m.pc, m.step = pc, step
        cpu.run()
    assert step == 251085 + 21317 and len(checkpoints) == len(route) and rst == 133
    assert m.stack_writes == [(0x44C6, 0xBFF6, 0x5E), (0x44C6, 0xBFF7, 0xF8),
                              (0x44E6, 0xBFF4, 0x5E), (0x44E6, 0xBFF5, 0x8D)]
    assert m.changes == [(0xAB0E, 0xA106, 0x1D), (0xAB0E, 0xA112, 0x2F), (0xE59A, 0xE59E, 0xF3)]
    assert r[SP] == 0xBFF8 and r[IM] == r[IFF] == 1 and m.o7ffd == 16
    assert bytes(m[0xE592:0xE59F]) == BODY and r[:8] == [0xF3, 0xA3, 1, 0xBC, 0x8D, 0x43, 0, 0xC8]
    details = dict(instructions=step, checkpoints=checkpoints, visits_0038=rst,
                   screen_pushes=m.stack_writes, writes=m.changes, rom_sha256=reference['rom_sha256'])
    return details, ([b.copy() for b in m.banks], r.copy())


def no_irq(snapshot):
    cpu, m, _ = setup(*snapshot)
    r = cpu.registers
    # первая загрузка B меняет его старое значение, затем тот же переход повторяется
    for i in range(129):
        start = list(r)
        for pc in LOOP:
            assert r[PC] == pc
            cpu.run()
        assert r[PC] == LOOP[0] and r[B] == 0x94
        assert [j for j, v in enumerate(start) if v != r[j]] == ([B, R, T] if i == 0 else [R, T])
        assert r[T]-start[T] == 52 and r[R] == (start[R]+5) % 128
        assert m.o7ffd == 16 and m.banks == snapshot[0]
    return dict(turns=129, first_B=1, stable_B=0x94, M1_per_turn=5, T_per_turn=52,
                all_banks_preserved=True, closed_until_external_change=True)


def with_irq(snapshot, period):
    # задаём моменты запроса после входа в цикл, временные границы в T модели без задержек ULA
    cpu, m, _ = setup(*snapshot)
    r = cpu.registers
    previous = 0xE59D
    tick = (r[T]//period + 1)*period
    counts, lengths = Counter(), Counter()
    for i in range(256):
        while r[T] < tick:
            previous = r[PC]
            assert previous in LOOP
            cpu.run()
        pc = r[PC]
        assert pc in LOOP and 0 <= r[T]-tick < 13
        assert r[IFF] == r[IM] == 1 and r[SP] == 0xBFF8
        counts[pc] += 1
        before = r.copy()
        assert cpu.accept_interrupt(r, m, previous) and r[PC] == 0x38
        assert m[r[SP]] + 256*m[r[SP]+1] == pc
        for n in range(4000):
            if r[PC] == pc:
                break
            assert r[PC] < 0x4000
            cpu.run()
        else:
            raise AssertionError(('нет возврата IM1', i))
        lengths[n] += 1
        assert all(r[j] == v for j, v in enumerate(before) if j not in (R, T))
        assert r[A] == 0xF3 and r[F] == 0xA3 and m.o7ffd == 16
        assert bytes(m[0xE592:0xE59F]) == BODY and m[0xA112] == 0x2F
        tick += period
    assert set(counts) == set(LOOP) and sum(counts.values()) == 256
    differences = []
    for k, bank in enumerate(m.banks):
        for a, (old, new) in enumerate(zip(snapshot[0][k], bank, strict=True)):
            if old != new:
                assert k in (2, 5)
                addr = a + (0x8000 if k == 2 else 0x4000)
                assert 0xBFDE <= addr < 0xBFF8 or 0x5B00 <= addr < 0x5D00
                differences.append(addr)
    return dict(period_T=period, IRQs=256, returns_by_PC=dict(counts), ROM_instructions=dict(lengths),
                final_changed_addresses=sorted(differences), unchanged_except_R_T_at_return=True)


def check():
    inputs = physical_inputs()
    details, snapshot = frame(inputs)
    helpers = ('CheckSt11PhaseCopy', 'CheckSt11QueuedMode', 'CheckSt11OccupiedNodeRaster',
               'CheckSt11PhaseDispatch', 'CheckActionObjectStreamStorage', 'CheckScreenUpdate')
    return dict(passed=True, **inputs, frame=details, loop=list(LOOP), loop_bytes=BODY.hex(),
                no_irq=no_irq(snapshot), IRQ_profiles=[with_irq(snapshot, period) for period in (69888, 70908)],
                producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                helpers={n:sha256(Path(__file__).with_name(n+'.py').read_bytes()).hexdigest() for n in helpers},
                disk_calls_substituted=True, prepared_objects=True, external_IRQs_before_loop=False,
                CPU_execution=True, radar_reached=False, all_interrupt_schedules_proved=False,
                native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = check()
    (REPORTS / 'St11ProjectionLoopVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('До петли', result['frame']['instructions'], 'команд, прерываний', sum(p['IRQs'] for p in result['IRQ_profiles']))
