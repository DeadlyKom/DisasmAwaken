"""Фаза #8F через копировщик, вывод и диспетчер до входа в экранную память.

Документация: ../../../Docs/ActionObjectStreamStorage.md#выход-из-очереди-и-код-состояния-1d
"""
from hashlib import sha256
from pathlib import Path
import json

from CheckSt11PhaseCopy import boot_state, setup, DISK, REPORTS, PC, SP, H, ENTRY, BUFFER
from CheckSt11OccupiedNodeRaster import payload
from skoolkit.simutils import B, C, IXh, IXl


def trace(snapshot, x2, x4):
    cpu, m, ports = setup(*snapshot)
    r = cpu.registers

    def word(a):
        return m[a] + 256*m[a+1]

    for n in range(10):
        x = x2 if n == 2 else x4 if n == 4 else 0
        values = (400, 64, 1761, 0xEC, 192) if n == 9 else (x, 0, 0x2100+256*n, 0, 0x8F if n == 2 else 0)
        for j, value in enumerate(values):
            a = 0xA100 + 64*n + 2*j
            m[a], m[a+1] = value & 255, value >> 8
    m[0xA380], m[0xA381] = 0xFF, 0x80
    nodes, indices, links, control = [], [], [], []
    terminates = x2 == 640 and x4 == 2
    raw = bytes(m[0x64CF:0x675B])
    # Источник лежит в уже перенесённом и изменённом коде ACTION банка 5.
    disk_source = payload(17)[0x70C:0x70C+652]
    assert disk_source in DISK and m[0xA112] == 0
    assert [(0x64CF+i, a, b) for i, (a, b) in enumerate(zip(disk_source, raw, strict=True)) if a != b] == [
        (0x65E5, 6, 0xFD), (0x6615, 0x70, 0x4A), (0x665C, 0, 1)]
    for step in range(280000):
        pc, sp = r[PC], r[SP]
        hl, bc = 256*r[H]+r[H+1], 256*r[B]+r[C]
        if m.o7ffd == 16:
            if pc == 0xE4BA:
                if len(nodes) == 15:
                    break
                nodes.append(sp-3)
            elif pc == ENTRY:
                indices.append(r[H+1])
            elif pc == 0xD5D0 and len(nodes) == 11:
                assert bytes(m[BUFFER:BUFFER+len(raw)]) == raw
                assert (m[0xA10A], m[0xA10C], m[0xA112]) == (0x1D, 0x28, 0x2F)
            elif pc == 0xE4FE:
                assert hl == nodes[-1]
                links.append((hl, m[hl]))
            elif pc == 0xA880:
                assert sp == 0xBFFC and m[0xA10C] == 0x28
                control.append(pc)
            elif pc == 0xF759:
                assert 256*r[IXh]+r[IXl] == 0xA100 and m[0xA10C] == 0x28
                control.append(pc)
            elif pc == 0xF853:
                assert (m[0xA10A], m[0xA10C], m[0xA112]) == (0x1D, 0, 0x2F)
                assert hl == 0xEF50+2*0x1D and word(hl) == 0x1777
                control.append(pc)
            elif pc == 0xF85D:
                assert (hl, bc, sp) == (0x1777, 0x2D16, 0xBFF6)
                assert (word(sp), word(sp+2), word(sp+4)) == (0xF85E, 0xA100, 0xA8CB)
                control.append(pc)
            elif pc == 0x1777:
                assert bytes(m[pc:pc+3]) == bytes.fromhex('09c1e9') and hl+bc == 0x448D
                control.append(pc)
            elif pc == 0x1779:
                assert (hl, bc, sp) == (0x448D, 0xF85E, 0xBFF8)
                control.append(pc)
            elif pc == 0x448D:
                break
        assert not (m.o7ffd == 17 and pc in (0xE4B7, 0xE606, 0xE608))
        m.step, m.pc = step, pc
        m.recording = pc in (0xE495, 0xD9AA, 0xDB97, 0xE4FE)
        cpu.run()
        m.recording = False
    else:
        raise AssertionError((x2, x4, pc))
    assert indices[:11] == [0]*9+[0xEE, 0x8F]
    assert links[9:11] == [(0x8F7E, 0x1E), (0x8F1E, 0)]
    assert [(a, v) for _, p, a, op, v in m.events if p == 0xE4FE and op == 'r'] == links
    writes = [(p, v) for _, p, a, op, v in m.events if a == 0x8F00 and op == 'w']
    assert writes[-1] == (0xD9AA, 0x40 if x2 else 0x10)
    assert [v for _, p, a, op, v in m.events if a == 0x8F40 and p == 0xE495 and op == 'w'] == [x4//2]
    if terminates:
        assert links[11:] == [(0x8F00, 0x40), (0x8F40, 1)]
        assert pc == 0x448D and sp == 0xBFF8 and word(sp) == 0xA100
        assert control == [0xA880, 0xF759, 0xF853, 0xF85D, 0x1777, 0x1779]
    else:
        assert pc == 0xE4BA and not control
        assert nodes[11:] == ([0x8F00, 0x8F40]*2 if x2 else [0x8F00, 0x8F10, 0x8F90, 0x8F00])
    return dict(x2=x2, x4=x4, instructions=step, links=links, model_indices=indices,
                node_zero_projection_writes=writes, checkpoints=control, stop=pc, sp=sp,
                rom_sha256=sha256(bytes(m[0:0x4000])).hexdigest())


def inspect():
    snapshot = boot_state()
    trials = [trace(snapshot, x2, x4) for x2 in (0, 640) for x4 in (0, 2)]
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                cases=trials, disk_calls_substituted=True, prepared_objects=True, interrupts_during_test=False,
                radar_reached=False, screen_instruction_executed=False, infinite_loop_proved=False,
                native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    report = inspect()
    (REPORTS / 'St11PhaseDispatchVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print([(row['x2'], row['x4'], row['instructions'], hex(row['stop'])) for row in report['cases']])
