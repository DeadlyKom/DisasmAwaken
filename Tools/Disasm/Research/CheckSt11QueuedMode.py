"""Изменение ещё не прочитанного заголовка узла линией St11 в RenderSceneFrame.

Документация: ../../../Docs/ActionRenderHeaderPhysicalData.md#линия-st11-меняет-следующий-заголовок
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckSt11OccupiedNodeRaster import (DISK, REPORTS, OUTPUT, PC, SP, Simulator, PortTrace,
                                        get_registers, initial_banks, QueueMemory)
from skoolkit.simutils import H


NODE = 0x8F9A
MODE = NODE + 3
LIVE = 0x9B8D
POINTERS = {2: 0xC040, 0xF2: 0xE1CB}


def header(m, address):
    return m[address], m[address+1]


def matrix(m):
    return tuple(tuple(m[p] for p in row) for row in OUTPUT)


def setup(banks, registers):
    m = QueueMemory(banks=[bank.copy() for bank in banks], out7ffd=16)
    cpu = Simulator(m)
    cpu.registers[:] = registers
    ports = PortTrace(cpu)
    cpu.set_tracer(ports)
    m.events, m.writes = [], []
    return cpu, m, ports


def replay(snapshot, original, model, full):
    # Сохраняем исходный индекс модели и меняем только младший байт слова непосредственно перед POP.
    banks, registers = snapshot
    cpu, m, ports = setup(banks, registers)
    assert registers[SP] == MODE and registers[PC] == 0xE4BA
    assert header(m, MODE) == (original, model)
    groups = {}
    for value in range(256):
        for page, state in zip(m.banks, banks, strict=True):
            page[:] = state
        m.out7ffd(16)
        ports.writes.clear()
        cpu.registers[:] = registers
        m[MODE] = value
        cpu.run(stop=0xE4E1)
        assert header(m, LIVE) == (value, model) and m.o7ffd == 16
        coeff = matrix(m)
        # Вычитаются только две копии разницы в снимке для сравнения.
        bank2 = m.banks[2].copy()
        bank2[MODE-0x8000] = bank2[LIVE-0x8000] = value & 1
        state = (coeff, tuple(cpu.registers), tuple(ports.writes),
                 tuple(sha256(bank2 if i == 2 else b).digest() for i, b in enumerate(m.banks)))
        assert groups.setdefault(value & 1, state) == state
        if value in (original, original & 1):
            cpu.run(stop=0x3FFF)
            assert cpu.registers[SP] == 0xC000 and m.o7ffd == 16
            assert header(m, LIVE) == (value, model)
            assert header(m, MODE) == (value, model)
            m[MODE] = m[LIVE] = original
            assert full == (list(cpu.registers), m.banks, ports.writes)
    assert groups[0][0] != groups[1][0]
    return dict(general=groups[0][0], single_axis=groups[1][0], trials=256,
                same_parity_identical_except_two_mode_bytes=True, original_and_bit0_only_to_return=True)


def frame(banks, y, phase, depth):
    cpu, m, ports = setup(banks, get_registers(dict(PC=0xE020, SP=0xBFFE, IY=0x5C3A), None, False))
    r = cpu.registers
    def word(a, v):
        m[a], m[a+1] = v & 255, v >> 8

    # В первых десяти записях глубина больше, чем у двух проверяемых объектов.
    for i in range(12):
        values = ((400, y, 1761, 0xEC, 192) if i == 10 else
                  (0, 0, depth, phase << 8, 0) if i == 11 else
                  (0, 0, 0x2100 + i*256, 0, 0))
        for j, v in enumerate(values):
            word(0xA100 + 64*i + 2*j, v)
    word(0xA400, 0x80FF)
    word(0xBFFE, 0x3FFF)
    assert m[0x9B81] == 0
    initial = int(not phase)
    mask = (15, 240) if y == 65 else (240, 0)
    changed = (initial ^ mask[0], 2 ^ mask[1])
    expected = changed if depth == 1300 else (initial, 2)
    queue, segments, live, copied = [], [], [], []
    snapshot = None
    for i in range(250000):
        pc = r[PC]
        if pc == 0x3FFF:
            break
        assert pc >= 0x4000
        if m.o7ffd & 7 == 0:
            if pc == 0xE4BA:
                queue.append(r[SP]-3)
                if r[SP] == MODE:
                    assert header(m, MODE) == expected
                    snapshot = ([b.copy() for b in m.banks], list(r))
                    begin = len(ports.writes)
            if queue and queue[-1] == NODE:
                if pc == 0xE4BB:
                    assert r[H]*256 + r[H+1] == expected[0] + expected[1]*256
                if pc in (0xE4BE, 0xE4DB, 0xE4E1, 0xE4FE):
                    assert header(m, LIVE) == expected
                    live.append(pc)
                if pc == 0xE4E1:
                    actual = matrix(m)
                if pc == 0xD5D0:
                    start = POINTERS[expected[1]]
                    assert header(m, 0x9E00 + expected[1]) == (start & 255, start >> 8)
                    assert bytes(m[0x9F1C:0x9F24]) == bytes(banks[4][start-0xC000:start-0xC000+8])
                    copied.append(start)
            if pc == 0xDDF0 and m[0x8D2B] >= 96:
                assert queue[-1] == NODE-14
                segments.append(list(m[0x8D2A:0x8D2E]))
        m.step, m.pc, m.recording = i, pc, True
        cpu.run()
        m.recording = False
    else:
        raise AssertionError((y, phase, depth, r[PC]))
    assert segments == [[255, y+61, 0, y+29]]
    assert copied == [POINTERS[expected[1]]] and live == [0xE4BE, 0xE4DB, 0xE4E1, 0xE4FE]
    assert queue[:10] == [0x8F00+14*j for j in reversed(range(10))]
    assert queue[10:] == ([NODE-14, NODE] if depth == 1300 else [NODE, NODE-14])
    assert r[SP] == 0xC000 and m.o7ffd == 16 and header(m, MODE) == changed
    events = [(pc, a, op, v) for _, pc, a, op, v in m.events if MODE <= a <= MODE+1]
    for addr, before, after in zip((MODE, MODE+1), (initial, 2), changed, strict=True):
        writes = [(pc, v) for pc, a, op, v in events if a == addr and op == 'w']
        writer = 0xDEB3 if addr == MODE and y == 65 else 0xDEBB
        assert writes == [(0xE4A2, before)] + ([(writer, after)] if before != after else [])
        assert [(a, v) for pc, a, op, v in events if pc == 0xE4BA and a == addr and op == 'r'] == [(addr, expected[addr-MODE])]
    assert snapshot and bytes(banks[4][0x2179:0x217D]) == bytes.fromhex('a3143c4b')
    comparison = None
    if depth == 1300:
        comparison = replay(snapshot, *expected, (list(r), m.banks, ports.writes[begin:]))
        assert actual == comparison['single_axis' if expected[0] & 1 else 'general']
    return dict(station_Y=y, phase0=phase, last_input_depth=depth, instructions=i,
                segment=segments[0], last_two_nodes=queue[-2:], header_stored=[initial, 2],
                header_after_line=changed, header_popped=expected, pointer=copied[0], matrix=actual,
                accesses=events, diagnostic=comparison)


def inspect():
    banks = initial_banks()
    cases = [frame(banks, y, p, z) for y in (65, 66) for p in (0, 23) for z in (1300, 1900)]
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
        source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        base_source_sha256=sha256(Path(__file__).with_name('CheckSt11OccupiedNodeRaster.py').read_bytes()).hexdigest(),
        frames=len(cases), entry=0xE020, queue_mode=MODE, live_mode=LIVE,
        diagnostic_trials=sum(c['diagnostic']['trials'] for c in cases if c['diagnostic']),
        prepared_records_and_log_tables=True, ordinary_flight_reachability_proved=False,
        IRQ_execution=False, assembly_executed=False, native_execution=False, cases=cases)


if __name__ == '__main__':
    result = inspect()
    (REPORTS / 'St11QueuedModeVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(result['frames'], result['diagnostic_trials'])
