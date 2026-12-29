"""Переход от растровой строки St11 к чтению ссылок со смещённой базы.

Документация: ../../../Docs/ActionRenderQueueInsert.md#сдвиг-узла-после-изменения-next
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckSt11QueuedMode import DISK, REPORTS, PC, SP, H, get_registers, initial_banks, setup
from CheckSt11OccupiedNodeRaster import PAGE, GAPS, payload


def masks():
    # Вычисляем маски по пикселям от (0,93) до исключённой правой границы (255,124).
    result = Counter()
    for x in range(255):
        y = 93 + (31*x + 127)//255
        address = 0x8000 + 32*y + x//8
        if PAGE <= address < PAGE+256:
            result[address] |= 128 >> (x % 8)
    assert len(result) == 9 and set(result) & GAPS == {0x8F7F}
    assert (result[0x8F1C], result[0x8F7E], result[0x8F7F]) == (0xE0, 0x1F, 0xE0)
    return result


def frame(banks, count, end=0, high=0, y=64):
    cpu, m, ports = setup(banks, get_registers(dict(PC=0xE020, SP=0xBFFE, IY=0x5C3A), None, False))
    r = cpu.registers

    def word(a, v):
        m[a], m[a+1] = v & 255, v >> 8

    def pair(a):
        return m[a] + 256*m[a+1]

    # Все ссылки строит вставка. Задаём только объекты, конец списка и адрес возврата.
    for n in range(count):
        values = (400, y, 1761, 0xEC, 192) if n == count-1 else (0, 0, 0x2100+256*n, 0, 0)
        for j, value in enumerate(values):
            word(0xA100 + 64*n + 2*j, value)
    word(0xA100 + 64*count, 0x80FF)
    word(0xBFFE, 0x3FFF)
    last = PAGE + 14*(count-1)
    alias = {3: 0x8FE1, 10: 0x8F1E}[count]
    assert alias in GAPS and 0x8F2B in GAPS and not any(m[PAGE:PAGE+252])
    if end:
        m[alias] = end
    if high:
        m[0x8F2B] = high
    original = bytes(m[PAGE:PAGE+252])
    assert sum(bool(v) for v in original) == bool(end) + bool(high)
    bases, links, edges, depths, copies = [], [], [], [], []
    for step in range(240000):
        pc = r[PC]
        if pc == 0x3FFF:
            break
        assert pc >= 0x4000
        if m.o7ffd & 7 == 0:
            hl = 256*r[H] + r[H+1]
            if pc == 0xE4B1:
                bases.append(hl)
            elif pc == 0xE4BA:
                assert r[SP] == bases[-1]+3
                copies.append(pair(r[SP]))
            elif pc == 0xE4D5:
                assert r[SP] == bases[-1]+14
                depths.append(pair(0xD7A2))
                assert depths[-1] == pair(bases[-1]+12)
                assert copies[-1] == pair(0x9B8D)
            elif pc == 0xDDF0 and m[0x8D2B] >= 96:
                edges.append(bytes(m[0x8D2A:0x8D2E]))
            elif pc == 0xE4FE:
                assert hl == bases[-1] and r[SP] == 0xBFFE
                links.append((hl, m[hl]))
        m.step, m.pc, m.recording = step, pc, True
        cpu.run()
        m.recording = False
    assert r[PC] == 0x3FFF and r[SP] == 0xC000 and m.o7ffd == 16
    first = [PAGE+14*n for n in reversed(range(count-1))] + [last]
    shifted = y == 64
    expected = first + ([alias] + ([] if end else [PAGE, last]) if shifted else [])
    assert bases == expected and links == list(zip(expected, [a & 255 for a in expected[1:]] + [1]))
    assert len(copies) == len(depths) == len(bases)
    assert [(a, v) for _, p, a, op, v in m.events if p == 0xE4FE and op == 'r'] == links
    # Для двух выходов за буфер сравниваем все девять изменений и их порядок внутри каждого вызова.
    raster = [(p, a, op, v) for _, p, a, op, v in m.events if 0xDDF0 <= p <= 0xDEF0]
    gaps = [(p, a, op, v) for _, p, a, op, v in m.events if a in GAPS and not 0xDDF0 <= p <= 0xDEF0]
    if shifted:
        passes = 1 if end else 2
        assert edges == [bytes((255, 124, 0, 93))]*passes
        xor = masks()
        assert len(raster) == 2*len(xor)*passes
        for a, mask in xor.items():
            events = [(op, v) for _, address, op, v in raster if address == a]
            before = events[0][1]
            assert events == [('r', before), ('w', before ^ mask), ('r', before ^ mask), ('w', before)][:2*passes]
        assert [(pc, v) for pc, a, op, v in raster if a == last and op == 'w'] == [
            ({3: 0xDEBB, 10: 0xDEB3}[count], v) for v in [alias & 255, 1][:passes]]
        assert depths[count] == (0 if count == 3 else 0x1C + 256*high)
        expected_gaps = [(0xE4D0, 0x8F2B, 'r', high)] if count == 10 else []
        assert gaps == expected_gaps + [(0xE4FE, alias, 'r', end)]
    else:
        assert y == 65 and not end and not high and not gaps
        assert edges == [bytes((255, 126, 0, 94))] and not any(a == last for _, a, _, _ in raster)
    return dict(count=count, y=y, initial_link_gap=end, initial_depth_gap=high, instructions=step,
                queue_links=links, alias_depth=depths[count] if shifted else None,
                reads_outside_raster=gaps, edges=[list(edge) for edge in edges],
                final_link=m[last], final_sp=r[SP], final_page=m.o7ffd)


def inspect():
    banks = initial_banks()
    pool = payload(17)[0x2F00:0x2FFC]
    assert len(GAPS) == 36 and pool == bytes(18*14) == banks[2][0xF00:0xFFC]
    cases = []
    for count in (3, 10):
        baseline = frame(banks, count)
        marker = frame(banks, count, end=1)
        assert baseline['instructions'] - marker['instructions'] == 54516
        cases.extend([baseline, marker, frame(banks, count, y=65)])
    cases.extend(frame(banks, 10, high=v) for v in (1, 16, 128))
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                pool_offset=0x2F00, pool_sha256=sha256(pool).hexdigest(), gap_addresses=sorted(GAPS),
                raster_masks=dict(masks()), cases=cases, prepared_objects=True, prepared_log_tables=True,
                interrupts=False, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    report = inspect()
    (REPORTS / 'St11QueueLinksVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(len(report['cases']), 'frames', sum(case['instructions'] for case in report['cases']), 'instructions')
