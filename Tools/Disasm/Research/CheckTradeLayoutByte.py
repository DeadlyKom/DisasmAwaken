"""Количество груза по адресу заголовка маршрута при позднем уходе мыши.

Документация: ../../../Docs/SecondaryPointOrder.md#продажа-по-адресу-layout
"""
from CheckStationFlightCycle import DISK
from hashlib import sha256
import json
from pathlib import Path

from CheckGrownTradeHover import (ROOT, Fixture, Memory, grow_panel, make_context, payload,
                                 put, get_registers, PC, SP, make_late_mouse_interrupt)
from CheckMusic import Simulator
from CheckScreenUpdate import PortTrace


LAYOUT = 0x9970
MARKET = 0x9555 + 2*143


def follow(height, cargo_base, leaves, high=None):
    growth, snapshot = grow_panel(trade_panel_growth_only=True, return_growth_memory=True, trade_height=height)
    assert growth['original_disk_sha256'] == sha256(DISK).hexdigest()
    _, _, banks = make_context()
    assert bytes(banks[1][:len(payload(7))]) == payload(7)
    lang = payload(5)
    banks[6][:len(lang)] = lang
    for bank, origin in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        banks[bank][:] = snapshot[origin:origin+0x4000]
    fixture = Fixture(banks, memory_type=Memory)
    m, cpu = fixture.memory, fixture.sim
    m.registers = cpu.registers
    assert bytes(m[0xF31D:0xF321]) == bytes((0, 0, 25, height))
    initial = bytes(m[LAYOUT:LAYOUT+11])
    assert initial == payload(4)[0x3970:0x397B] == bytes([34]+[0]*10)
    put(m, 0x9CA6, [0, 0xE0])
    put(m, 0xE000, [0x71, 0x70, 1, 1])
    put(m, 0x7026, [cargo_base, 0])
    m[0x7068] = 0xFF

    def run(stop=0x3FFF):
        previous = None
        for _ in range(500000):
            pc = cpu.registers[PC]
            if pc == stop:
                return previous
            previous = pc
            if m[pc] == 0x76:
                fixture.wake(pc)
            else:
                cpu.run()
        raise AssertionError((height, cargo_base, leaves, hex(stop), hex(cpu.registers[PC])))

    def start(address, **pairs):
        put(m, 0x7FFE, [255, 63])
        cpu.registers[:] = get_registers(dict(PC=address, SP=0x7FFE, IY=0x5C3A, I=0x80, **pairs),
                                        {'iff':1, 'im':2}, False)

    if high is not None:
        m.out7ffd(0x11)
        # При high=0 заголовок не меняется. В остальных опытах различаются только биты 7..6.
        if high:
            m[LAYOUT] |= high
        put(m, 0x993D, [0x40,0x40,8,8,0, 0x40,0x40,20,20,0])
        put(m, 0x6309, [0x3D, 0x99])
        start(0xC9FB)
        run()
        initial = bytes(m[LAYOUT:LAYOUT+11])
        assert initial == bytes([0x22 | high,0,5]+[0]*8)
        m.out7ffd(0x10)
    # Настройка колонок исходным кодом, затем повторная проверка попадания после прерывания.
    start(0xC233, BC=0, DE=height*256+25)
    run()
    start(0x7154)
    run()
    start(0x708E, HL=cargo_base)
    run()
    rows = m[0x7063]
    put(m, 0x6307, [50, 35])
    start(0x6FEE, IX=0xF31D)
    previous = run(0xA337)
    extent = cpu.registers[4]
    irq = make_late_mouse_interrupt(fixture, leaves, moving_counter=220)
    irq(previous)
    run()
    row = m[0x7068]
    assert m[0x6308] == (19 if leaves else 35)
    assert m[0x7026:0x7028] == [cargo_base, 0] and row == (extent if leaves else 0)
    assert bytes(m[LAYOUT:LAYOUT+11]) == initial
    index = row + cargo_base
    m[0x984A], m[0x9851] = 255, 200
    for address, size in ((0x9852, 60), (0x988E, 52), (0x98F6, 14), (0x984E, 2)):
        put(m, address, bytes(size))
    # Цена и запас заданы стендом. Заголовок маршрута и индекс продажи здесь сохраняются.
    put(m, 0x9555+2*index, [1, 1])
    put(m, 0x6E8B, [10, 0])
    put(m, 0x7072, [34, 0])
    put(m, 0x9CA6, [0, 0xE0])
    put(m, 0xE000, [0x71, 0x70, 1, 1])
    m[0x9A82] = m[0x6E91] = 0xA7
    put(m, 0x8500, [34, 0])
    x, y = m[0x6307:0x6309]
    m[0x8600 + (y // 8)*32 + x // 8] = 1
    m[0x9E78] = 0
    put(m, 0xF0FD, m[0xF105:0xF109])
    # Карта владельца и координаты для щелчка подготовлены, сам переход на событие 10 выполняет диспетчер.
    m.order_writes, m.recording = [], True
    start(0x9DBA, AF=0x0200)
    run(0x7044)
    assert cpu.registers[0] == 10 and m[0x7068] == row
    run(0xC000)
    assert m.o7ffd == 0x16 and m[0x983A] == 10
    saved = ([b.copy() for b in m.banks], list(cpu.registers))
    run()
    m.recording = False
    assert cpu.registers[SP] == 0x8000 and m.o7ffd == m[0x6306] == 0x10
    assert m[0x7068] == 255
    point = None
    if high is not None:
        for k in range(1,7):
            put(m, 0x6307, [50, 35])
            start(0x6FEE, IX=0xF31D)
            previous = run(0xA337)
            irq = make_late_mouse_interrupt(fixture, leaves, moving_counter=220)
            irq(previous)
            run()
            assert m[0x6308] == 19 and m[0x7068] == 136 and m[0x7026] == 7
            m.recording = True
            start(0x9DBA, AF=0x0200)
            run(0x7044)
            run()
            m.recording = False
            assert cpu.registers[SP] == 0x8000 and m[0x7068] == 255 and m.o7ffd == 0x10
            assert m[LAYOUT] == initial[0]-1-k and m[0x984E] == k+1 and m[MARKET] == k+2
        assert m.order_writes == [dict(PC=0xC6B4, address=LAYOUT, value=initial[0]-n) for n in range(1,8)]
        assert bytes(m[LAYOUT+1:LAYOUT+11]) == initial[1:]
        assert m[LAYOUT+11] == payload(4)[0x397B] == 0x39
        assert m[0x996F] == 0x80
        # После перерисовки выбираем страницу карты. Количество, курсор и смещения заново не записываем.
        m.out7ffd(0x11)
        put(m, 0x6300, [0,0,64,64])
        start(0xC49B,DE=0)
        run()
        # Входим сразу после POP BC, вывод цепочки прекращаем перед HALT.
        start(0xC140)
        run(0xD1ED)
        assert cpu.registers[SP] == 0x7FFC
        xx, yy = 0x4000, (0x1B05 + (high << 8) - 0x4000) & 65535
        assert bytes(m[0xF832:0xF836]) == xx.to_bytes(2,'little') + yy.to_bytes(2,'little')
        run(0xC14B)
        assert cpu.registers[SP] == 0x7FFE and m[LAYOUT] == 0x1B + high
        assert cpu.registers[8:10] == [0xF8, 0x39] and bytes(m[0xF839:0xF83E]) == bytes(5)
        assert m[0xF836] == (0x69 if yy & 0x8000 else 0xA5)
        point = dict(last_index_address=0xF839, X=xx, Y=yy, clip=m[0xF836], stop_PC=cpu.registers[PC],
                     bitmap_sha256=sha256(bytes(m[0x4000:0x5800])).hexdigest())
    end = lang.index(0, 0xA8F) + 1
    assert bytes(m.banks[6][0xA8F:end]) == lang[0xA8F:end]
    return saved, dict(height=height, base=cargo_base, rows=rows, extent=extent, leaves=leaves,
        irq_steps=irq.observation['steps'], row=row, index=index, layout=m[LAYOUT],
        writes=m.order_writes, point=point, high=high, credits=m[0x984E]+256*m[0x984F], wakes=fixture.wakes)



def sale(saved, old, event):
    banks, regs = saved
    m = Memory(banks=[bank.copy() for bank in banks], out7ffd=0x16)
    cpu = Simulator(m)
    cpu.registers[:] = regs
    m.registers = cpu.registers
    cpu.set_tracer(PortTrace(cpu))
    assert m[0x7026]+m[0x7068] == 143 and 0x9852+2*143 == LAYOUT
    assert m[LAYOUT] == 0x22 and m[0x983A] == 10 and m[MARKET:MARKET+2] == [1,1]
    assert cpu.registers[PC] == 0xC000
    m[LAYOUT], m[0x983A] = old, event
    m.order_writes, m.recording = [], True
    for i in range(220000):
        if cpu.registers[PC] == 0x704F:
            break
        cpu.run()
    else:
        raise AssertionError((old, event, hex(cpu.registers[PC])))
    return (m[LAYOUT], m[0x984E]+256*m[0x984F], m[MARKET], m.order_writes)



def check():
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(DISK).hexdigest() == manifest['sha256'] and len(DISK) == manifest['size']
    saved, first = follow(22, 7, True)
    assert (first['rows'], first['row'], first['index'], first['layout'], first['credits']) == (17, 136, 143, 33, 1)
    assert first['writes'] == [dict(PC=0xC6B4, address=LAYOUT, value=33)]
    controls = []
    for height, base, leaves, index in ((22, 6, True, 142), (22, 8, True, 144),
                                        (22, 7, False, 7), (19, 7, True, 119)):
        _, control = follow(height, base, leaves)
        assert control['index'] == index and control['layout'] == 34 and not control['writes']
        controls.append(control)
    routes = [follow(22, 7, True, high)[1] for high in range(0, 256, 64)]
    assert len({row['point']['bitmap_sha256'] for row in routes}) == 1
    digest, examples = sha256(), []
    for event in (10, 11):
        for old in range(256):
            amount = 0 if not old else 1 if event == 10 else old
            new = (old & 128) | ((old - amount) & 127)
            stock = 127 if 1 + amount > 255 else (1 + amount) & 127
            writes = [dict(PC=0xC6B4, address=LAYOUT, value=new)] if old else []
            result = sale(saved, old, event)
            assert result == (new, amount, stock, writes), (event, old, result)
            digest.update(bytes([event, old, *result[:3], len(result[3])]))
            if old in (0, 1, 34, 64, 127, 128, 162, 255):
                examples.append(dict(event=event, old=old, new=new, credits=amount, market=stock, writes=writes))
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
                  payload_sha256={str(slot):sha256(payload(slot)).hexdigest() for slot in (4, 5, 7)},
                  producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  helper_sha256={name:sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                                 for name in ('CheckGrownTradeHover.py', 'CheckTrackGeometry.py',
                                              'CheckTradePanelHover.py', 'ProbeShipPreviewCallbacks.py',
                                              'CheckTradeMapOrderAlias.py', 'CheckStationFlightCycle.py')},
                  first_sale=first, controls=controls, repeated_sales=routes,
                  lang_replays=512, replay_sha256=digest.hexdigest(), examples=examples,
                  prepared_trade_state=True, prepared_late_irq_timing=True, prepared_map_entry=True,
                  consecutive_clicks_from_user_input_proven=False, native_execution=False, assembly_executed=False)
    (ROOT / 'Tools/Disasm/Reports/TradeLayoutByteVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Layout', first['index'], 'controls', len(controls), 'routes', len(routes), 'LANG', report['lang_replays'])


if __name__ == '__main__':
    check()
