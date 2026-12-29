"""переход из координаты в фазу 3 трёх маркеров после изменения порядка точек.

документация ../../../Docs/ArcWorkspace.md#переход-из-созданной-точки-карты
"""
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
import sys

from CheckGrownTradeHover import Fixture, Trace, grow_panel, make_late_mouse_interrupt
from CheckMapSectorTables import reference
from InspectMapArcTableAliases import (MARKERS, PC, REPORTS, ROOT, SP, Simulator, Watch,
                                       get_registers, make_context, put)


sys.path.insert(0, str(ROOT/'Tools/Disasm'))
from InspectZ80 import decoder


# старшие X и Y сектора, индекс пары в выдаче исходного #C474, нумерация с нуля
FIRST = (0x37, 0x49, 0)
CASES = (
    (0xAB, 0xCE00, (0x39, 0x06, 0), (0x39, 0x5B, 52)),
    (0xAB, 0xCF00, (0x38, 0x00, 6), (0x38, 0x55, 24)),
    (0xAB, 0xD000, (0x39, 0x00, 0), (0x39, 0x55, 3)),
    (0xAC, 0xCE00, (0x3B, 0x01, 5), (0x3B, 0x55, 115)),
    (0xAC, 0xCF00, (0x39, 0x01, 5), (0x39, 0x55, 5)),
    (0xAC, 0xD000, (0x38, 0x01, 0), (0x38, 0x55, 10)),
)


class Journal(Watch):
    tracing = False

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if self.tracing and isinstance(address, int):
            pc = self.registers[PC]
            if pc == address:
                self.fetches.append((pc, value))
            elif address in MARKERS and (address-0xCDC3) % 16 >= 14:
                self.operands.append((pc, address, value))
            elif address not in MARKERS:
                self.reads.append((pc, address, value))
        return value

    def __setitem__(self, address, value):
        if self.tracing:
            assert self.o7ffd == 0x11
            self.writes.append((self.registers[PC], address, super().__getitem__(address), value))
        super().__setitem__(address, value)


def marker_path(m, cpu, index, target):
    # наблюдаем только обращения процессора, включая фактический выбор NOP из двух последних полей
    assert cpu.registers[SP] == 0x7FEE
    assert bytes(m[0x7FEE:0x7FF4]) == bytes.fromhex('DD D4') * 3
    m.fetches, m.reads, m.writes, m.operands = [], [], [], []
    path, rom_writes, branches = [], [], []
    for _ in range(256):
        pc = cpu.registers[PC]
        if pc not in MARKERS:
            break
        path.append(pc)
        assert m.o7ffd == 0x11
        # у симулятора запись в ПЗУ не вызывает __setitem__, отдельно фиксируем попытку
        r = cpu.registers
        if m[pc] in (0x02,0x22):
            if m[pc]==2:
                dest, value, size = r[2]*256+r[3], r[0], 1
            else:
                dest, value, size = m[pc+1]+256*m[pc+2], r[6]*256+r[7], 2
            if dest < 0x4000:
                rom_writes.append([pc,dest,value,size])
        flags, counter = r[1], r[2]
        m.tracing = True
        cpu.run()
        m.tracing = False
        if m[pc] in (0x20,0x28,0x30,0x38,0x10,0x18,0xE0):
            branches.append([pc,flags,counter,r[PC]])
        if pc == 0xD063:
            assert cpu.registers[SP] == 0x2080
        if pc == 0xCF40:
            # при Z=1 смещение JR NZ входит в команду, симулятор пропускает обращение к операнду
            assert m[0xCF40:0xCF42] == [0x20, 0]
            assert cpu.registers[1] & 0x40 and cpu.registers[PC] == 0xCF42
    else:
        raise AssertionError('нет возврата из области ресурса')
    assert [pc for pc, value in m.fetches] == path
    assert all(value == 0 for pc, value in m.fetches if (pc-0xCDC3) % 16 >= 14)
    assert all(address in (pc+1, pc+2) and value == 0 for pc, address, value in m.operands)
    first = 0x40 if target == 0xD000 else 0
    assert m.fetches[:3] == [(target, first), (target+1, 0), (target+2, 0)]
    assert m.fetches[-1] == (0xCEA8 if target == 0xCE00 else 0xCFA6, 0xE0)
    # при подмене SP возврат зависит от ПЗУ модели, его цель дальше не исполняется
    if target == 0xD000:
        assert len(path) == (136 if index == 0xAB else 139) and 0xD063 in path
        expected = ([(0xD01D, 0xFC54, 0, 0xAB)] if index == 0xAB else
                    [(0xD01D, 0xFF55, 0, 0xAC), (0xD023, 0xFE55, 0, 0xAC)])
        assert m.writes == expected
        assert m.reads == [(0xCFA6, 0x2080, m[0x2080]), (0xCFA6, 0x2081, m[0x2081])]
        assert cpu.registers[SP] == 0x2082
        assert cpu.registers[PC] == m[0x2080] + 256*m[0x2081]
    else:
        assert cpu.registers[PC] == 0xD4DD and cpu.registers[SP] == 0x7FF0
        assert m.reads[-2:] == [(path[-1], 0x7FEE, 0xDD), (path[-1], 0x7FEF, 0xD4)]
        if target == 0xCE00:
            assert len(path) == 148 and m.reads[:-2] == [(0xCE69, 0, m[0])]
            assert m.writes == [(0xCE89, 0xFF01, 0, 0xCE)]
        else:
            assert len(path) == 129 and 0xCF40 in path and not m.writes and len(m.reads) == 2
    return dict(first_three=m.fetches[:3], instructions=len(path), last=m.fetches[-1],
                pc_sequence=path, branch_states=branches, suppressed_ROM_stores=rom_writes,
                all_tail_fetches=[a for a in path if (a-0xCDC3) % 16 >= 14], tail_operands=m.operands,
                external_reads=m.reads, writes_before_after=m.writes, after_RET=cpu.registers[PC],
                after_SP=cpu.registers[SP], SP_in_model_ROM=target == 0xD000,
                path_sha256=sha256(json.dumps(m.fetches).encode()).hexdigest())


def finish_map(m, cpu, moved):
    # после общего продолжения проверяем вторую сторону маршрута, HALT, IM2 и исходный RET
    jumps, waits = [], 0
    r = cpu.registers
    for _ in range(40000):
        pc = r[PC]
        if pc == 0x3FFF:
            break
        if pc == 0xD4DC:
            jumps.append(256*r[6] + r[7])
        if m[pc] == 0x76:
            assert pc == 0xC14B and r[SP] == 0x7FFE
            for _ in range(18000):
                cpu.run()
                if r[PC] == pc + 1:
                    break
            else:
                raise AssertionError('не завершён HALT карты')
            assert cpu.accept_interrupt(r, m, pc) and r[PC] == 0x8181
            waits += 1
        else:
            cpu.run()
    assert waits == 1 and r[PC] == 0x3FFF and r[SP] == 0x8000
    assert jumps == ([0xD677] if moved else []) and m.o7ffd == 0x11
    return dict(following_jumps=jumps, map_IM2=waits, final_SP=r[SP], byte_FF01=m[0xFF01])


def trial(banks, boot, case, moved):
    index, destination, second, third = case
    m = Journal(banks=[bank.copy() for bank in banks], out7ffd=0x11)
    cpu = Simulator(m)
    m.registers = cpu.registers
    trace = Trace(cpu)
    cpu.set_tracer(trace)

    def bank(page):
        m[0x6306] = page
        m.out7ffd(page)

    def until(stop):
        previous = None
        for _ in range(240000):
            pc = cpu.registers[PC]
            if pc == stop:
                return previous
            previous = pc
            cpu.run()
        raise AssertionError((hex(pc), hex(stop)))

    def begin(pc, im2=False, **regs):
        put(m, 0x7FFE, [255, 63])
        state = {'iff':1, 'im':2} if im2 else None
        cpu.registers[:] = get_registers(dict(PC=pc, SP=0x7FFE, I=0x80 if im2 else 0, **regs), state, False)

    def call(pc, stop=0x3FFF, **regs):
        begin(pc, **regs)
        until(stop)
        assert cpu.registers[SP] == (0x8000 if stop == 0x3FFF else 0x7FFE)

    # создание точек выполняется в банке 1, станция кладёт их в физический маршрут
    assert bytes(m[0x993D:0x9970]) == bytes([255])*50 + bytes([128])
    put(m, 0x6309, [0x3D, 0x99])
    points = []
    for n, (sx, sy, k) in enumerate([FIRST, second, third]):
        bank(0x11)
        hi = sx + 256*sy
        call(0xC474, DE=hi, HL=0xF200, **{'^DE':hi})
        assert bytes(m[0xF200:0xF300]) == reference(sx, sy)[0]
        a, b = m[0xF200+2*k:0xF202+2*k]
        x, y = sx*256 + a, sy*256 + b
        points.append((x, y))
        bank(0x10)
        put(m, 0x9844, [sx, sy, a, b, 0])
        call(0x7BC0, stop=0x7B9B)
        assert m[0x9970:0x9972+n] == [0x21+n] + [j*5 for j in range(n+1)]
        assert m[0x993D+5*n:0x9942+5*n] == [sx, sy, a, b, 0]

    # центрирование по последней точке, проверка фактических байтов начала окна
    bank(0x11)
    put(m, 0x6304, [128, 96])
    call(0xC333, DE=hi, HL=b*256+a)
    origin = bytes(m[0x6300:0x6304])
    assert int.from_bytes(origin[::2], 'little') == x-64 and int.from_bytes(origin[1::2], 'little') == y-48
    assert bytes(m[0x983F:0x9843]) == bytes.fromhex('38 4B F3 4A')
    original = bytes(m[0x993D:0x997B])
    bank(0x10)

    # векторы IM2 строятся кодом загрузчика, первый выбор окна и список владельцев подготовлены
    put(m, 0x4196, boot)
    cpu.run(start=0x4196, stop=0x41B1)
    assert m[0x8181:0x8184] == [0xC3, 0xEA, 0x9A]
    m[0x9B62] = m[0x99B2] = m[0x9A99] = 0
    put(m, 0x9A8D, [255, 255])
    put(m, 0x9A90, [0x58, 0x9A])
    put(m, 0x9A89, [0x58, 0x9A])
    put(m, 0x9CA6, [0, 0xE0])
    put(m, 0xE000, [0, 0x5F, 0x71, 0x70, 1, 1])
    put(m, 0x8500, bytes([128, 255])*128)
    put(m, 0x8600, bytes(768))
    m[0x6548] = 1
    put(m, 0x7026, [8, 0])
    assert m[0xF31D:0xF321] == [0, 0, 25, 22]
    call(0xC233, BC=0, DE=(22 << 8) | 25)
    call(0x7154)
    call(0x708E, HL=8)
    assert m[0x7063] == 17

    # настоящее прерывание между двумя проверками попадания даёт Y=19 либо оставляет Y=35
    put(m, 0x6307, [50, 35])
    m[0x7068] = 255
    begin(0x6FEE, im2=True, IX=0xF31D, IY=0x5C3A)
    previous = until(0xA337)
    assert cpu.registers[4] == 136
    wake = SimpleNamespace(memory=m, sim=cpu, trace=trace, wakes=0)
    interrupt = make_late_mouse_interrupt(wake, moved, moving_counter=220)
    interrupt(previous)
    assert m[0x6308] == (19 if moved else 35)
    until(0x3FFF)
    assert m[0x7068] == (136 if moved else 0) and m[0x7026] == 8
    cargo = m[0x7026] + m[0x7068]

    # обе цены одинаковы, проверяем тот же клик и перерисовку в контрольном профиле
    m[0x983A], m[0x984A], m[0x9851] = 0xA7, 255, 200
    for where, size in ((0x9852, 60), (0x988E, 52), (0x98F6, 14), (0x984E, 2)):
        put(m, where, bytes(size))
    for row in (8, 144):
        put(m, 0x9555+2*row, [1, 1])
    put(m, 0x6E8B, [10, 0])
    m[0x9A82] = m[0x6E91] = 0xA7
    put(m, 0x7072, [34, 0])
    put(m, 0x9CA6, [0, 0xE0])
    put(m, 0xE000, [0x71, 0x70, 1, 1])
    put(m, 0x8500, [34, 0])
    px, py = m[0x6307:0x6309]
    for ypos in (19, 35):
        m[0x8600+(ypos//8)*32+px//8] = 1
    m[0x9E78] = 0
    put(m, 0xF0FD, m[0xF105:0xF109])
    assert bytes(m[0x993D:0x997B]) == original
    m.order_writes, m.recording = [], True
    begin(0x9DBA, im2=True, AF=0x0200)
    until(0x7044)
    assert cpu.registers[0] == 10
    until(0x704F)
    assert cpu.registers[SP] == 0x7FFE
    for _ in range(500000):
        pc = cpu.registers[PC]
        if pc == 0x3FFF:
            break
        if m[pc] == 0x76:
            Fixture.wake(wake, pc)
        else:
            cpu.run()
    else:
        raise AssertionError('нет возврата после перерисовки торговли')
    m.recording = False
    assert wake.wakes == 1 and cpu.registers[SP] == 0x8000 and m.o7ffd == 0x10
    assert m.order_writes == ([dict(PC=0xC6B4, address=0x9972, value=4)] if moved else [])
    expected = bytearray(original)
    expected[0x9972-0x993D] -= int(moved)
    assert bytes(m[0x993D:0x997B]) == expected

    # восстановление всех четырёх таблиц секторов и исполнение карты до первого косвенного перехода
    bank(0x11)
    call(0xC44A)
    call(0xC49B, DE=0)
    call(0xD0C3, HL=0x5F7F)
    assert (m[0xE109], m[0xE006], m[0xD44D], m[0xD468]) == (64, 48, 128, 96)
    assert bytes(m[0xDFAB:0xDFB0]) == bytes.fromhex('00 00 0F 28 00')
    assert bytes(m[0x6300:0x6304]) == origin
    m.arc_writes, m.table_reads, m.watching = [], [], True
    begin(0xC000, im2=True, A=0)
    until(0xD4DC)
    assert bytes(m[0xCDC3:0xD0C3]) == bytes(banks[1][0xDC3:0x10C3])
    cpu.run()
    m.watching = False
    target = cpu.registers[PC]
    assert target == (destination if moved else 0xD779)
    assert m[0xF804] == 0x5A and m[0xF808] == index and m[0xF809] == 0x78
    assert (m[0xDE33], m[0xDE38]) == ((0x5A, index) if moved else (0x78, 0xF0))
    dx, dy = abs(x-0x38F3), abs(y-0x4B4A)
    writes = [(0xC041, 0xDFAC, dx & 255)]
    if dx < 64:
        writes.append((0xC07A, 0xDFAB, dy & 255))
    assert writes == m.arc_writes and m[0xDFAD] == 15
    j = index if moved else 0x80
    assert m.table_reads == [(0xD4D2, 0xDE00+j, target & 255), (0xD4D4, 0xDF00+j, target >> 8)]
    marker = marker_path(m, cpu, index, target) if moved else None
    finish = finish_map(m, cpu, moved) if target != 0xD000 else None
    assert m[0xFF01] == (0xCE if target == 0xCE00 else 0)
    assert bytes(m[0x993D:0x997B]) == expected
    return dict(points=points, origin=[x-64, y-48], Y_after_IRQ=py, cargo_index=cargo,
                order_before=original[0x9970-0x993D:0x9974-0x993D].hex(),
                order_after=bytes(m[0x9970:0x9974]).hex(), order_writes=m.order_writes,
                second_point_Y_high=index, arc_writes=m.arc_writes, table_reads=m.table_reads,
                target=target, marker=marker, finish=finish)


def disassemble_paths(pairs, disk, slot):
    # разбор только достигнутых начал инструкций, без линейного прохода через невыбранные пиксели
    offset = slot['offset'] - 0xC000
    mem = bytearray(65536)
    mem[0xCDC3:0xD0C3] = disk[offset+0xCDC3:offset+0xD0C3]
    decode = decoder(mem)
    resources = ('Selected','Secondary','ActiveAux','Cursor','Primary','Stored')
    syms = json.loads((REPORTS/'Symbols.json').read_bytes())
    instructions = {}
    for n,pair in enumerate(pairs):
        case = pair['moved']['marker']
        pcs = case['pc_sequence']
        raw = [(a, mem[a]) for a in pcs]
        assert sha256(json.dumps(raw).encode()).hexdigest()==case['path_sha256']
        for a in pcs:
            if a not in instructions:
                op, = decode.disassemble(a,a+1,'h')
                assert op.bytes==disk[offset+a:offset+a+len(op.bytes)]
                idx, field = divmod(a-0xCDC3,16)
                phase = f'MapMarkerSprites.{resources[idx//8]}.Phase{idx%8}'
                member = 'StrideGap'+str(field-14) if field>=14 else 'Row'+str(field//2)+('Right' if field%2 else 'Left')
                assert syms[phase+'.'+member]==a
                instructions[a]=dict(disk=offset+a,code=op.bytes.hex(),operation=op.operation,
                                     field=phase+'.'+member,scenes=[])
            instructions[a]['scenes'].append(n)
        for a,next_pc in zip(pcs,pcs[1:]):
            ins = instructions[a]
            seq = a+len(bytes.fromhex(ins['code']))
            if next_pc!=seq:
                assert ins['operation'].startswith(('JR ','DJNZ ')) and ins['operation'].endswith(f'#{next_pc:04X}')
        assert instructions[pcs[-1]]['operation']=='RET PO'
    return {f'{a:04X}':instructions[a] for a in sorted(instructions)}


def check():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    flow = (REPORTS / 'ControlFlow.json').read_bytes()
    slots = {e['slot']:e for e in manifest['entries']}
    # проверка перенесённых инструкций загрузчика и границ файлов KARTA и LANG
    group, = (g for g in json.loads(flow) if g['name'] == 'StationBoot')
    boot = bytearray()
    for row in group['instructions']:
        if 0x4196 <= row['address'] < 0x41B1:
            assert row['address'] == 0x4196 + len(boot)
            raw = bytes.fromhex(row['hex'])
            offset = slots[4]['offset'] + row['offset']
            assert raw == disk[offset:offset+len(raw)]
            boot.extend(raw)
    assert len(boot) == 0x41B1 - 0x4196
    growth, snapshot = grow_panel(trade_panel_growth_only=True, return_growth_memory=True, trade_height=22)
    assert growth['original_disk_sha256'] == manifest['sha256']
    _, _, banks = make_context()
    for bank, start in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        banks[bank][:] = snapshot[start:start+0x4000]
    for slot, bank in ((5, 6), (7, 1)):
        e = slots[slot]
        offset, size = e['offset'], e['allocated_length']
        if slot == 5:
            banks[bank][:size] = disk[offset:offset+size]
        assert bytes(banks[bank][:size]) == disk[offset:offset+size]
    pairs = []
    for case in CASES:
        control = trial(banks, boot, case, False)
        moved = trial(banks, boot, case, True)
        for key in ('points', 'origin', 'order_before', 'second_point_Y_high', 'arc_writes'):
            assert control[key] == moved[key]
        pairs.append(dict(sectors=[FIRST, case[2], case[3]], moved=moved, control=control))
    tails = sorted({a for p in pairs for a in p['moved']['marker']['all_tail_fetches']})
    operands = sorted({a for p in pairs for pc, a, value in p['moved']['marker']['tail_operands']})
    assert len(tails) == 52
    assert operands == [0xCE41, 0xCF11, 0xD011, 0xD021, 0xD041]
    assert set(tails).isdisjoint(operands) and 0xCF41 not in tails
    helpers = ('CheckGrownTradeHover', 'CheckTrackGeometry', 'InspectMapArcTableAliases',
               'CheckMapSectorTables', 'CheckTradePanelHover', 'CheckTradeMapOrderAlias', 'CheckRowHighlight',
               'CheckScreenUpdate', 'ProbeShipPreviewCallbacks', 'CheckExpressionControl')
    disassembly = disassemble_paths(pairs,disk,slots[7])
    return dict(disassembly=disassembly,decoder_sha256=sha256((ROOT/'Tools/Disasm/InspectZ80.py').read_bytes()).hexdigest(),
                passed=True, original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow).hexdigest(),
                producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                helpers={n:sha256(Path(__file__).with_name(n+'.py').read_bytes()).hexdigest() for n in helpers},
                tails_as_NOP=tails, tails_as_operands=operands, skipped_JR_NZ_displacement=0xCF41,
                pairs=pairs, marker_paths=len(pairs), map_returns=sum(bool(p[q]['finish']) for p in pairs
                    for q in ('moved', 'control')), bank=1, CPU_execution=True, IRQ_execution=True,
                first_hit_panel_base_click_owner_prices_sectors_and_call_frames_prepared=True,
                radius_and_order_not_injected=True, cargo_row_not_injected=True,
                whole_UI_path_proved=False, original_marker_tail_purpose_proved=False,
                native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    report = check()
    (REPORTS / 'MapPhase3GeneratedJumpVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('Пар сцен', len(report['pairs']), 'возвратов карты', report['map_returns'])
