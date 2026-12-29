"""Два кадра от E020. Пересечение растровой линии St11 с занятыми узлами очереди.

Документация: ../../../Docs/ActionRenderQueueInsert.md#полилиния-st11-в-занятом-узле
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json

from CheckActionParameterActivation import RecordedBanks, flat_action
from CheckActionRenderMatrix import OUTPUT
from CheckMusic import Simulator, get_registers, PC, SP
from CheckOpenFieldFlight import DISK, REPORTS, payload
from CheckScreenUpdate import PortTrace
from ReferenceActionLogRatio import LOG, EXP
from skoolkit.simutils import C, H

PAGE = 0x8F00
GAPS = {PAGE + 14*i + j for i in range(18) for j in (1, 2)}
POINTS = (bytes.fromhex('2a7f8510a5'), bytes.fromhex('2aff4400d2'))
EDGE = bytes((255, 127, 0, 95))
RIGHT, LEFT, BOTTOM = (4229-68)*(32554-255), (4229-68)*32554, -(4229-95)*256


def line_masks():
    # Младшая строка идёт первой, последний пиксель правой границы исключён.
    result = Counter()
    for x in range(255):
        y = 95 + (x*32+127)//255
        address = 0x8000 + y*32 + x//8
        if address >= PAGE:
            result[address] |= 128 >> (x % 8)
    assert len(result) == 15 and result[0x8FFF] == 14
    assert set(result) & GAPS == {0x8F39, 0x8F3A, 0x8F9C}
    return dict(result)


def initial_banks():
    flat = flat_action()
    action = payload(17)
    assert bytes(flat[0x6000:0x7F8F]) == action[0x23D:0x21CC]
    assert bytes(flat[0x7F8F:]) == action[0x1F8F:]
    assert not any(flat[PAGE:PAGE+256]) and flat[0x9B81] == flat[0x688B] == 0
    assert bytes(flat[0x9EEC:0x9EF0]) == bytes.fromhex('52e152e1')
    banks = [bytearray(16384) for _ in range(8)]
    for bank, base in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        banks[bank][:] = flat[base:base+16384]
    for slot, bank, offset in ((20, 3, 0), (21, 3, 0x2C00), (22, 1, 0),
                               (23, 1, 0x1ADE), (24, 4, 0)):
        data = payload(slot)
        assert data in DISK and offset+len(data) <= 16384
        banks[bank][offset:offset+len(data)] = data
    assert action in DISK and banks[4][0x2179:0x217D] == bytes.fromhex('a3143c4b')
    banks[2][0x1100:0x1400] = bytes(x & 255 for x in LOG) + bytes(x >> 8 for x in LOG) + bytes(EXP)
    assert all(len(b) == 16384 for b in banks)
    return banks


class QueueMemory(RecordedBanks):
    def observe(self, address, mode, value):
        # Учитываем и второе окно физического банка 2, если оно подключено.
        if self.o7ffd & 7 == 2 and 0xCF00 <= address < 0xD000:
            address -= 0x4000
        if PAGE <= address < PAGE+256:
            self.events.append((self.step, self.pc, address, mode, value))

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if self.recording and isinstance(address, int):
            self.observe(address, 'r', value)
        return value

    def __setitem__(self, address, value):
        if self.recording:
            self.observe(address, 'w', value)
        super().__setitem__(address, value)


def exercise(banks, last, angle, fill):
    m = QueueMemory(banks=[b.copy() for b in banks], out7ffd=16)
    cpu = Simulator(m)
    r = cpu.registers
    r[:] = get_registers({'IY': 0x5C3A}, None, False)
    tracer = PortTrace(cpu)
    cpu.set_tracer(tracer)

    def put(address, v):
        m[address], m[address+1] = v & 255, v >> 8

    def read(address, width):
        return bytes(m[address:address+width])

    def xyz():
        return tuple(int.from_bytes(read(a, 2), 'little') for a in (0xD9B6, 0xD7C4, 0xD7A2))

    def product(address):
        return int.from_bytes(read(address, 4), 'little', signed=True)

    for i in range(last+1):
        record = 0xA100+64*i
        values = (400, 66, 1761, 0xEC, angle) if i == last else (0, 0, 0x2100+256*i, 0, 0)
        for j, value in enumerate(values):
            put(record+2*j, value)
    put(0xA100+64*(last+1), 0x80FF)
    for address in GAPS:
        m[address] = fill

    order = [PAGE+14*i for i in (*reversed(range(last)), last)]
    masks = line_masks() if angle == 192 else {}
    results, snapshots = [], []
    for frame in range(2):
        # Между вызовами не сбрасываем состояние очереди, таблиц, растровой страницы или регистров.
        put(0xBFFE, 0x3FFF)
        r[SP], r[PC] = 0xBFFE, 0xE020
        m.writes, m.events = [], []
        pops, ends, path = [], [], []
        edge = False
        for step in range(250000):
            pc = r[PC]
            if pc == 0x3FFF:
                break
            assert pc >= 0x4000
            if m.o7ffd & 7 == 0:
                hl = r[H]*256 + r[H+1]
                if pc == 0xE15C and m[0x9B8E] == 0xEC:
                    assert xyz() == (396, 65, 1747)
                    path.append(pc)
                elif pc == 0xE213 and m[0x9B8E] == 0xEE:
                    assert r[C] == 12 and xyz() == (396, 65, 1747)
                    path.append(pc)
                elif pc == 0xE4BA:
                    pops.append(r[SP]-3)
                elif pc == 0xE4D0:
                    assert r[SP] == pops[-1]+12
                elif pc == 0xE4FE:
                    ends.append(hl)
                    if hl == order[-1]:
                        assert m[hl] == 1
                elif pc == 0xE4E1 and m[0x9B8E] == 0xEE:
                    if angle == 192:
                        assert [[m[a] for a in row] for row in OUTPUT] == [[0, 129, 0], [0, 0, 127], [127, 0, 0]]
                    path.append(pc)
                elif pc == 0xDC76 and hl == 0x9F46 and m[0x9B8E] == 0xEE and angle == 192:
                    assert read(0x9F43, 4) == banks[4][0x2179:0x217D]
                    path.append(pc)
                    edge = True
                elif edge and pc in (0xDD03, 0xC6A9, 0xC5E7, 0xC58B, 0xDD0A, 0xDDF0):
                    path.append(pc)
                    if pc == 0xDD03:
                        for i, v in enumerate((12, 15)):
                            assert read(0x8E00+5*v, 5) == read(0xCF0B+16*i, 5) == POINTS[i]
                    elif pc == 0xC6A9:
                        assert product(0xCF33) == BOTTOM and product(0xCF2B) == RIGHT
                    elif pc == 0xDD0A:
                        assert product(0xCF2F) == LEFT and read(0x9000, 4) == EDGE
                    elif pc == 0xDDF0:
                        assert read(0x8D2A, 4) == EDGE
                        assert read(0x8D4E, 2) == bytes((0xA9, 0x38)) and m[0xDE0F] == 0x10
                        edge = False
            m.step, m.pc = step, pc
            m.recording = True
            try:
                cpu.run()
            finally:
                m.recording = False
        else:
            raise AssertionError((frame, last, angle, hex(r[PC])))
        assert r[SP] == 0xC000 and m.o7ffd == 16 and pops == ends == order
        assert path == [0xE15C, 0xE213, 0xE4E1] + (
            [0xDC76, 0xDD03, 0xC6A9, 0xC5E7, 0xC58B, 0xDD0A, 0xDDF0] if masks else [])
        assert bytes(m.banks[4]) == banks[4]
        raster = [e for e in m.events if 0xDDF0 <= e[1] < 0xDF00]
        assert len(raster) == 2*len(masks)
        assert [e for e in m.events if e[2] in GAPS] == [e for e in raster if e[2] in GAPS]
        for i, (address, mask) in enumerate(masks.items()):
            _, p, a, op, before = raster[2*i]
            _, q, b, mode, after = raster[2*i+1]
            assert (a, op, b, mode, after) == (address, 'r', address, 'w', before ^ mask)
            assert (p, q) == ((0xDEBD, 0xDEAF) if address == 0x8FFF else
                              (0xDEB5, 0xDEBB) if i % 2 else (0xDEBD, 0xDEB3))
        if masks:
            previous = max(e[0] for e in m.events if e[1] == 0xE4D0)
            following = max(e[0] for e in m.events if e[1] == 0xE4FE)
            assert previous < raster[0][0] < raster[-1][0] < following
        for a in GAPS:
            assert m[a] == fill ^ (masks.get(a, 0) if frame == 0 else 0)
        assert m[0x8FFF] == (masks.get(0x8FFF, 0) if frame == 0 else 0)
        results.append(dict(steps=step, gap_bytes=read(0x8F39, 2).hex(), gap_11=m[0x8F9C],
                            tail=m[0x8FFF], raster_writes=len(raster)//2))
        # Убираем только заданное различие 36 байтов при сравнении восьми банков и журнала записей.
        image = bytearray().join(m.banks)
        for a in GAPS:
            image[a] ^= fill
        writes = [(bank, offset, v ^ fill if bank == 2 and 0x8000+offset in GAPS else v)
                  for bank, offset, v in m.writes]
        snapshots.append((sha256(image).digest(), tuple(r), tuple(tracer.writes), writes))
    return dict(last=last, phase1=angle, fill=fill, order=order, frames=results), snapshots


def inspect():
    banks = initial_banks()
    runs = []
    for last, angle in ((0, 192), (4, 0), (4, 128), (4, 192), (11, 192), (17, 192)):
        for fill in (0, 0x55, 0xFF):
            row, snapshots = exercise(banks, last, angle, fill)
            if fill == 0:
                reference = snapshots
            else:
                assert snapshots == reference, (last, angle, fill)
            runs.append(row)
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                frames=2*len(runs), entry=0xE020, model_offset=0x2179,
                projection=[b.hex() for b in POINTS], products=dict(right=RIGHT, left=LEFT, bottom=BOTTOM),
                masks={f'{a:04X}': f'{v:02X}' for a, v in line_masks().items()},
                prepared_records=True, prepared_log_tables=True, normal_flight_reachability_proven=False,
                interrupts=False, native_execution=False, assembly_executed=False, runs=runs)


if __name__ == '__main__':
    report = inspect()
    (REPORTS/'St11OccupiedNodeRasterVerification.json').write_text(
        json.dumps(report, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
    print(report['frames'], report['masks'])
