"""От OffsetPhase1 до индекса копировщика через смещённый узел очереди.

Документация: ../../../Docs/ActionObjectStreamStorage.md#фаза-поворота-вместо-индекса-модели
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckActionObjectStreamStorage import TrackedStorage, Simulator, put, trace_flight, packet
from CheckSt11OccupiedNodeRaster import DISK, REPORTS, payload
from CheckSt11QueuedMode import setup, PC, SP, H
from skoolkit.simutils import B, C


BUFFER = 0x9F1C
ENTRY = 0xAAE2
RECORDS = 0xA100
TAILS = {RECORDS + 64*n + off for n in range(26) for off in range(0x27, 0x40)}
LIMIT = ENTRY - BUFFER + 1


def boot_state():
    # Восстанавливаем все банки после первого оборота ACTION с подменой дисковых функций.
    mem = TrackedStorage(out7ffd=16)
    action = payload(17)
    assert action in DISK and len(action) == 0xA000
    put(mem, 0x6000, action)
    cpu = Simulator(mem, {'PC': 0x6000, 'SP': 0x5FFF, 'IY': 0x5C3A})
    boot = trace_flight(['--frames', '2'], boot_simulator=cpu, save_reports=False)
    assert boot['reason'] == 'requested_frame_entries' and cpu.registers[PC] == 0xA85E
    assert mem.o7ffd == 16 and mem[0x9B81] == 0 and cpu.registers[SP] == 0xBFFC
    assert bytes(mem[0x9E00:0x9F00]) == action[0x3E00:0x3F00]
    assert bytes(mem[ENTRY:0xAB23]) == action[ENTRY-0x6000:0x4B23]
    return [bytearray(b) for b in mem.banks], cpu.registers.copy()


def frame(snapshot, phase, y=64):
    cpu, m, ports = setup(*snapshot)
    r = cpu.registers

    def read_word(a):
        return m[a] + 256*m[a+1]

    def word(a, v):
        m[a], m[a+1] = v & 255, v >> 8

    # Все смещения моделей чётные. Меняется только вторая фаза третьей записи.
    for n in range(10):
        fields = (400, y, 1761, 0xEC, 192) if n == 9 else (0, 0, 0x2100+256*n, 0, phase if n == 2 else 0)
        for j, value in enumerate(fields):
            word(RECORDS+64*n+2*j, value)
    word(0xA380, 0x80FF)
    assert m[0xA188] == phase and [m[0xA106+64*n] for n in range(10)] == [0]*9+[0xEC]
    order = [0x8F00+14*n for n in range(8, -1, -1)] + [0x8F7E]
    nodes, copied, observed = [], [], []
    for step in range(190000):
        pc = r[PC]
        assert pc >= 0x4000
        if m.o7ffd & 7 == 0:
            if pc == 0xE131 and r[SP] == 0xA188:
                assert read_word(0xA188) == phase
                observed.append(pc)
            elif pc == 0xE135 and r[SP] == 0xA18A:
                assert read_word(0x9B12) == phase << 8
                observed.append(pc)
            elif pc == 0xE4BA:
                nodes.append(r[SP]-3)
                if len(nodes) == 11:
                    assert read_word(r[SP]) == phase << 8
            elif pc == 0xD5C9 and len(nodes) == 11:
                assert read_word(0x9B8D) == phase << 8
                observed.append(pc)
            elif pc == ENTRY:
                copied.append(r[H+1])
                if len(copied) == 11:
                    break
            elif pc == 0xA880:
                assert y == 65 and nodes == order and copied == [0]*9+[0xEE] and r[SP] == 0xBFFC
                return dict(phase=phase, y=y, calls=len(copied), stop=pc, instructions=step)
        m.step, m.pc = step, pc
        m.recording = 0xDE00 <= pc < 0xDF00 or 0xE400 <= pc < 0xE500
        cpu.run()
        m.recording = False
    assert y == 64 and r[PC] == ENTRY and nodes == order + [0x8F1E]
    assert copied == [0]*9 + [0xEE, phase] and observed == [0xE131, 0xE135, 0xD5C9]
    assert r[SP] == 0xBFF4 and read_word(r[SP]) == 0xD5D0
    visits = [(p, a, op, v) for _, p, a, op, v in m.events if a in (0x8F22, 0x8F7E)]
    # Временная запись F по +6 заменяется старшим байтом пары Phase0/Phase1.
    assert visits[0][:3] == (0xE499, 0x8F22, 'w')
    assert visits[1:] == [
        (0xE49E, 0x8F22, 'w', phase), (0xE46F, 0x8F7E, 'w', 1),
        (0xE4BE, 0x8F22, 'r', phase), (0xE4C3, 0x8F22, 'r', phase),
        (0xDEBD, 0x8F7E, 'r', 1), (0xDEB3, 0x8F7E, 'w', 0x1E), (0xE4FE, 0x8F7E, 'r', 0x1E),
        (0xE4BA, 0x8F22, 'r', phase)]
    m.recording = False
    return copy(cpu, m, phase, step)


def copy(cpu, m, phase, step):
    # Эталон выбирает старший байт через INC L, поэтому FF замыкается на начало таблицы.
    src = m[0x9E00+phase] + 256*m[0x9E00+((phase+1) & 255)]
    memory = bytearray(m[0:0xC000]) + m.banks[4]
    # В шести потоках сам вызов переключения банка оставляет в источнике BC и возврат #AAED.
    bc = cpu.registers[B]*256 + cpu.registers[C]
    first_stack = bc.to_bytes(2, 'little') + bytes.fromhex('edaa')
    memory[0xBFF0:0xBFF4] = first_stack
    data, fixed, variable = packet(memory, src)
    size = min(len(data), LIMIT)
    # Источник не пересекается с записываемой частью буфера.
    assert src >= BUFFER+size or src+size <= BUFFER
    before = [b.copy() for b in m.banks]
    m.writes.clear()
    m.recording = True
    r = cpu.registers
    for ticks in range(15000):
        pc = r[PC]
        if pc == 0xD5D0 or m.writes and m.writes[-1][:2] == (2, ENTRY-0x8000):
            break
        assert ENTRY <= pc <= 0xAB22
        m.step, m.pc = step+ticks, pc
        cpu.run()
    else:
        raise AssertionError((phase, pc))
    m.recording = False
    stores = [(off+0x8000, val) for bank, off, val in m.writes if bank == 2 and off < 0x3FF0]
    assert stores == list(enumerate(data[:size], BUFFER)), (phase, len(stores), size)
    before[2][BUFFER-0x8000:BUFFER-0x8000+size] = data[:size]
    stack = [(bank, off) for bank, off, _ in m.writes if off >= 0x3FF0]
    assert Counter(stack) == Counter({(2, off): 2 if size < LIMIT else 1 for off in range(0x3FF0, 0x3FF4)})
    # Последний LDIR обнуляет BC. Если его нет, считаем все LDI от исходного BC.
    end_bc = 0xFFFF if variable else (bc-4*fixed-4) & 65535
    last_stack = end_bc.to_bytes(2, 'little') + bytes.fromhex('1aab')
    before[2][0x3FF0:0x3FF4] = first_stack if size == LIMIT else last_stack
    assert sorted(m.writes[:4]) == [(2, 0x3FF0+j, v) for j, v in enumerate(first_stack)]
    assert before == m.banks
    if size == LIMIT:
        assert m.o7ffd == 20 and r[SP] == 0xBFF4 and m[ENTRY] == data[size-1]
    else:
        assert pc == 0xD5D0 and m.o7ffd == 16 and r[SP] == 0xBFF6
    tail = sorted(TAILS.intersection(range(BUFFER, BUFFER+size)))
    return dict(phase=phase, source=src, bytes_written=size, first_code_byte_written=size == LIMIT,
                end=BUFFER+size-1, instructions=step+ticks, stop=pc, tail_bytes=len(tail),
                includes_stack=src <= 0xBFF0 and src+size >= 0xBFF4,
                data_sha256=sha256(data[:size]).hexdigest(), first_class=m[0xA112] if BUFFER+size>0xA112 else None,
                first_tail=m[0xA127] if tail else None)


def inspect():
    snapshot = boot_state()
    rows = [frame(snapshot, p) for p in range(256)]
    controls = [frame(snapshot, p, 65) for p in (0, 0x17, 0x21, 0x23, 0x3D, 0x8F, 0xFE, 0xFF)]
    assert max(row['bytes_written'] for row in rows[::2]) == 238
    assert [row['phase'] for row in rows if row['first_code_byte_written']] == [0x21, 0xBB, 0xBD, 0xE7, 0xE9]
    assert [row['phase'] for row in rows if row['includes_stack']] == [0x65, 0x77, 0xBF, 0xC1, 0xF3, 0xF5]
    assert rows[0x8F]['first_class'] == 0x2F and rows[0x8F]['first_tail'] == 0xB3
    assert rows[0x3D]['tail_bytes'] == len(TAILS) == 650
    starts = (0xA01C, RECORDS, 0xA112, 0xA127, 0xA740, 0xA77F, 0xA780, 0xA85E, ENTRY)
    coverage = {f'{a:04X}': sum(row['end'] >= a for row in rows) for a in starts}
    assert coverage['A100'] == 32 and coverage['A127'] == 31
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                initial_banks_sha256=[sha256(b).hexdigest() for b in snapshot[0]],
                phases=len(rows), controls=controls, written_through=coverage,
                copy_returns=sum(row['stop'] == 0xD5D0 for row in rows),
                instructions=sum(row['instructions'] for row in rows+controls), copies=rows,
                starts_at_second_frame=True, prepared_object_list=True, disk_calls_substituted=True,
                interrupts_during_test=False, usual_game_scene_proved=False,
                native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    report = inspect()
    (REPORTS / 'St11PhaseCopyVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(report['phases'], report['copy_returns'], report['instructions'], report['written_through'])
