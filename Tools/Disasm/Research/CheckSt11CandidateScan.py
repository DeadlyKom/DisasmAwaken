"""От отрисовки St11 до чтения записей и кода как продолжения списка кандидатов.

Документация: ../../../Docs/ActionCandidateList.md#поиск-после-потери-маркера
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json

from CheckActionNearestCandidate import NearestMachine
from CheckSt11PhaseCopy import boot_state, DISK, ENTRY, REPORTS, TAILS, payload
from CheckSt11OccupiedNodeRaster import QueueMemory, Simulator, PortTrace
from skoolkit.simutils import A, H, L, IXh, PC, SP, R, T, D

FIRST, ORIGINAL_END, CODE_END = 0xA01C, 0xA026, 0xA88B
PANEL = (0xA78D, 0xA78E, 0xA791, 0xA793)


class Watch(QueueMemory):
    def observe(self, address, mode, value):
        if self.pc in (0xE9CB, 0xE9F8) and FIRST <= address <= CODE_END:
            self.visits.append((self.pc, address, mode, value))
        if address == ORIGINAL_END and mode == 'w':
            self.marker.append((self.pc, value))
        if address in (0x8F7E, 0x8F00, 0x8F41, 0x8F1E) and self.pc in (
                0xE4FE, 0xDEB3, 0xE495, 0xD9AA):
            self.events.append((self.pc, address, mode, value))


def pair(r, high):
    return 256*r[high] + r[high+1]


def trace(snapshot, first, y, class8=False):
    # Исходные объекты и состояние первого готовятся только до входа в кадр.
    banks, registers = snapshot
    m = Watch(banks=[bank.copy() for bank in banks], out7ffd=16)
    cpu = Simulator(m)
    r = cpu.registers
    r[:] = registers
    ports = PortTrace(cpu)
    cpu.set_tracer(ports)
    m.writes, m.events, m.visits, m.marker = [], [], [], []
    base = 0xA100 + first*64
    action = payload(17)
    assert bytes(m[FIRST:ORIGINAL_END+1]) == b'\xff'*10 + b'\xfe'
    assert bytes(m[0xA88B:0xA88D]) == action[0x488B:0x488D] == bytes.fromhex('fe2e')
    assert bytes(m[0xA85C:0xA85E]) == action[0x485C:0x485E] == bytes.fromhex('18fb')
    assert bytes(m[0xE9C2:0xEA00]) == action[0x89C2:0x8A00]
    assert bytes(m[0xE55C:0xE59F]) == action[0x855C:0x859F]
    for n in range(10):
        x = 320 if n == 2 else 512 if n == 4 else 0
        words = (400, y, 1761, 0xEC, 192) if n == 9 else (
            x, 0, 0x2100+256*n, 0, 0x17 if n == 2 else 0)
        for j, word in enumerate(words):
            addr = base + 64*n + 2*j
            m[addr], m[addr+1] = word & 255, word >> 8
    assert bytes(m[base+640:base+642]) == b'\x00\x80'
    if class8:
        # Исходное слово свободного слота не меняется, State12 допускается ConfigureClass8Link.
        m[base + 0x12] = 8
    else:
        m[base + 640], m[base + 641] = 255, 128
    m[base + 10] = 0x12
    assert m[base + 0x12] == (8 if class8 else 0) and m[0xA101] == (0 if not first else 0x80)
    assert all(m[addr] == 0 for addr in TAILS)
    assert r[PC] == 0xA85E and r[SP] == 0xBFFC
    nodes, models, checkpoints, jumps, loop, periods = [], [], [], [], [], []
    search = None
    search_summary = None
    cycles = 0
    m.recording = False
    loop_branch = []
    continuation, pattern, rom = [], [], []
    restart = False
    assert bytes(m[0xA86A:0xA86D]) == action[0x486A:0x486D] == bytes.fromhex('cd0ad1')
    assert action[0x71FE:0x7200] == bytes.fromhex('ee00')
    assert action[0x756A:0x756D] == bytes.fromhex('32ffd1')
    for tick in range(400000):
        pc = r[PC]
        if pc == 0xA85C:
            assert (first, y) == (0, 64) and not restart
            restart = True
        if pc < 0x4000:
            assert restart and m.o7ffd == 16
            if pc == 0x38:
                expected = (0xA85D, 0xA85F)[len(rom)]
                assert r[SP] == 0xBFFC and bytes(m[r[SP]:r[SP]+2]) == expected.to_bytes(2, 'little')
                rom.append((tick, expected))
        elif restart:
            continuation.append((pc, m[pc], r[A], r[SP]))
            if pc == 0xA86A:
                assert bytes(m[pc:pc+3]) == bytes.fromhex('cdffd1')
                assert bytes(m[0x5C78:0x5C7B]) == bytes.fromhex('020000')
            if pc == 0xD1FF:
                assert pattern[-1] == m[pc] == 0xAA
                assert bytes(m[r[SP]:r[SP]+2]) == bytes.fromhex('6da8')
                xor_result = r[A] ^ r[D]
            if pc == 0xD200:
                assert r[A] == xor_result and m.o7ffd == 16
                break
        if pc == 0xD56A and m.o7ffd == 16:
            pattern.append(r[A])
        if len(jumps) == 1 and pc != 0xE59D:
            loop.append(pc)
        if m.o7ffd == 16:
            if pc == 0xE4BA:
                nodes.append(r[SP]-3)
            elif pc == ENTRY:
                models.append(r[L])
            elif pc in (0xA880, 0xF729, 0xF85D, 0xF6BD, 0xEA15, 0xF6C0, 0xF6C2, 0xE9C2,
                        0xE9FD, 0xF6C5, 0xF6CD, 0xA8CB, 0xA85C):
                checkpoints.append((pc, pair(r, H), pair(r, IXh), r[A], r[SP]))
                if pc == 0xF6CD:
                    if y == 65:
                        assert pair(r, H) == ORIGINAL_END and r[A] == 0xFE
                        assert not m.visits and not m.marker
                        break
                    assert search_summary and m[base + 0x0B] == first
                if pc == 0xA85C:
                    assert m[pc] == 0xFF and r[SP] == 0xBFFE
            if pc == 0xE9C2:
                assert y == 64 and not search_summary and pair(r, IXh) == base
                initial = bytes(m[FIRST:CODE_END+1])
                assert initial.index(254)+FIRST == CODE_END
                assert initial[0] == 0x6E and m[ORIGINAL_END] == 7
                assert not any(m[addr] for addr in TAILS | set(PANEL))
                # Модель обрабатывает изменения просмотренных ячеек до чтения следующих индексов.
                search = NearestMachine(m.banks, r)
                search.nearest(limit=CODE_END-FIRST+1)
                m.writes.clear()
                cycles = 0
                search_start = tick
            if pc == 0xF6C5:
                assert search and r[A] == first and pair(r, H) == CODE_END
                assert all(r[i] == search.r[i] for i in (*range(25), 26, 27))
                assert search.m1_count == cycles
                assert m.banks == search.banks and Counter(search.writes) == Counter(m.writes)
                visits = [(a, value) for op, a, mode, value in m.visits if op == 0xE9CB and mode == 'r']
                stores = [a for op, a, mode, value in m.visits if op == 0xE9F8 and mode == 'w' and value == 255]
                assert visits == list(enumerate(initial, FIRST))
                assert len(stores) == len(set(stores)) == (1936 if first else 25)
                assert {0xA85C, 0xA85E} <= set(stores) and (0xA86B in stores) == (first == 0)
                assert len(m.visits) == len(visits) + len(stores)
                assert TAILS.intersection(stores) == (TAILS if first else set())
                assert all(m[a] == (255 if first else 0) for a in TAILS | set(PANEL))
                assert m[0xA85C] == 255 and m[CODE_END] == 254
                assert len(stores) == Counter(search.path)['invalidate']
                assert m[0xE9E7] == 0 and m[0xE9FE] == first
                assert m[base+6] == (255 if first else 0)
                changed_code = [(a, initial[a-FIRST]) for a in stores if a >= 0xA82D]
                search_summary = dict(steps=tick-search_start, m1=cycles, cursor_reads=len(visits),
                    end=CODE_END, old_list_sha256=sha256(initial).hexdigest(),
                    drop_stale=len(stores), tail_reads=len(TAILS), tail_writes=len(TAILS.intersection(stores)),
                    changes_in_code_before_F6C5=changed_code, panel_result=[m[a] for a in PANEL],
                    chosen_index=r[A], minimum=m[0xE9E7], paths=Counter(search.path),
                    registers_and_eight_banks_and_write_counts_agree=True)
                search = None
            if first and y == 64 and pc == 0xE59D:
                assert m[0xE59E] == 0xBF and pair(r, IXh) == base
                assert pair(r, D) == 0xF9 and pair(r, H) == 0xC8
                assert m[0x9EFF] == 0xE3 and m[0x9E00] == 0
                assert bytes(m[0xE3:0xE5]) == bytes.fromhex('5347')
                assert bytes(m[0xE55E:0xE563]) == bytes.fromhex('05e6dd7e12')
                assert (m[0xC8], m[0xF9]) == (0xCE, 0xA4)
                jumps.append(tick)
                if len(jumps) == 2:
                    previous = ([v for i, v in enumerate(r) if i != T], [bank.copy() for bank in m.banks])
                    port_start = len(ports.writes)
                if len(jumps) == 258:
                    assert previous == ([v for i, v in enumerate(r) if i != T], m.banks)
                    assert all(b-a == 38 for a, b in zip(jumps, jumps[1:]))
                    periods = ports.writes[port_start:]
                    assert periods == [(0x7FFD, 20), (0x7FFD, 16)]*256
                    assert len(loop_branch) == 257 and m[0xF9] == 0xA4
                    break
            if jumps and pc == 0xE562:
                assert r[A] == 0xCE and pair(r, D) == 0xF9 and m[0xF9] == 0xA4
                loop_branch.append(tick)
        track = search is not None or pc in (0xE4FE, 0xDEB3, 0xE495, 0xD9AA) or ENTRY <= pc <= 0xAB22
        m.recording, m.pc, m.step = track, pc, tick
        old_r = r[R]
        cpu.run()
        m.recording = False
        if search:
            cycles += (r[R] - old_r) & 127
    else:
        raise AssertionError((first, y, hex(pc)))
    prefix = [0xA880, 0xF729, 0xF85D, 0xF6BD, 0xEA15, 0xF6C0]
    assert [c[0] for c in checkpoints[:6]] == prefix
    assert checkpoints[2][1:3] == (0xF6BD, base)
    assert nodes[:10] == [0x8F00+14*n for n in range(8, -1, -1)] + [0x8F7E]
    assert models[:10] == [0]*9 + [0xEE]
    if y == 64:
        assert nodes[10:] == [0x8F1E, 0x8F00, 0x8F41] and models[10:] == [0x17, 0, 0x24]
        assert m.marker == [(0xAB0E, 7)]
        assert [c[0] for c in checkpoints[6:11]] == [0xF6C2, 0xE9C2, 0xE9FD, 0xF6C5, 0xF6CD]
        assert m.events[-6:] == [(0xDEB3, 0x8F7E, 'w', 30), (0xE4FE, 0x8F7E, 'r', 30),
            (0xD9AA, 0x8F00, 'w', 65), (0xE4FE, 0x8F1E, 'r', 0),
            (0xE4FE, 0x8F00, 'r', 65), (0xE4FE, 0x8F41, 'r', 1)]
        if first == 0:
            assert [c[0] for c in checkpoints[-2:]] == [0xA8CB, 0xA85C] and pc == 0xD200
            assert len(rom) == 2 and [c[0] for c in continuation] == [
                0xA85C, 0xA85D, 0xA85E, 0xA85F, 0xA860, 0xA861, 0xA864, 0xA867,
                0x7B58, 0x7B5A, 0x7B5B, 0x7B5E, 0xA86A, 0xD1FF, 0xD200]
        else:
            assert len(loop) == 37 and loop[:6] == [0xE55E, 0xE55F, 0xE561, 0xE562, 0xE563, 0xE565]
            assert pc == 0xE59D and len(jumps) == 258
    else:
        assert len(nodes) == len(models) == 10 and len(checkpoints) == 7
        assert pc == 0xF6CD and bytes(m[FIRST:ORIGINAL_END+1]) == b'\xff'*10 + b'\xfe'
    return dict(first=first, y=y, initial_class=8 if class8 else 0,
        following_word=0x8000 if class8 else 0x80FF, steps=tick, stop=pc, nodes=nodes, indices=models,
        restart_tick_return=rom, after_frame_PC_byte_A_SP=continuation, last_D56A=pattern[-1] if pattern else None,
        marker_writes_during_copy=m.marker, queue_events=m.events,
        checkpoints_PC_HL_IX_A_SP=checkpoints, search=search_summary,
        scale_cycle=None if not loop else dict(positions=[0xE59D] + loop,
            measured_iterations=256, repeated_registers_except_T=True, repeated_RAM=True,
            pages_per_iteration=[20, 16], ignored_ROM_write=[0xF9, 0xCE]),
        ROM_sha256=sha256(bytes(m[0:0x4000])).hexdigest())


def conditional_code(rows):
    """Поиск физического владельца каждого действительно изменённого байта."""
    action = payload(17)
    flow, = [g for g in json.loads((REPORTS / 'ControlFlow.json').read_bytes()) if g['name'] == 'Action']
    code, changed = {}, {}
    for instruction in flow['instructions']:
        pc = instruction['address']
        if not (0xA82D <= pc <= CODE_END or pc == 0xE9F8):
            continue
        raw = bytes.fromhex(instruction['hex'])
        assert instruction['slot'] == 17 and instruction['offset'] == pc - 0x6000
        assert action[pc-0x6000:pc-0x6000+len(raw)] == raw
        for offset in range(len(raw)):
            assert pc + offset not in code
            code[pc+offset] = instruction
    assert code[0xE9F8]['hex'] == '36ff'
    for case, row in enumerate(rows):
        if not row['search']:
            continue
        for target, old in row['search']['changes_in_code_before_F6C5']:
            origin = code[target]
            assert old == action[target-0x6000] and old != 255
            entry = changed.setdefault(target, dict(writer=0xE9F8, target=target, slot=17,
                target_offset=target-0x6000, bank=2, starts_at=origin['address'],
                operation=origin['operation'], old=old, new=255, cases=[]))
            entry['cases'].append(case)
    assert len(changed) == 22 and len({e['starts_at'] for e in changed.values()}) == 16
    return [changed[k] for k in sorted(changed)]


def main():
    snapshot = boot_state()
    rows = [trace(snapshot, first, y, c) for c in (False, True) for first in (0, 1) for y in (65, 64)]
    report = dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
        source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        model_sha256=sha256(Path(__file__).with_name('CheckActionNearestCandidate.py').read_bytes()).hexdigest(),
        start=0xA85E, cases=rows, conditional_code_writes=conditional_code(rows), prepared_objects=True, boot_disk_calls_substituted=True,
        during_frame_IRQ=False, natural_occurrence_established=False, native_execution=False)
    report_path = REPORTS / 'St11CandidateScanVerification.json'
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print([(v['first'], v['y'], v['steps'], hex(v['stop'])) for v in rows])


if __name__ == '__main__':
    main()
