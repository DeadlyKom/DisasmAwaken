"""покупка оснащения и продажа груза в одной памяти станции.

документация: ../../../Docs/MissionOffer.md#продажа-груза-после-покупки-оснащения
вызовы панелей и моменты IM2 подготовлены, нативный запуск не моделируется.
"""

from hashlib import sha256
import json
from pathlib import Path

from CheckEquipmentSavedTail import ROOT, make_context, prepare_panel, put
from CheckTradePanelHover import make_late_mouse_interrupt, prepare_late_hover_selection
from skoolkit.simutils import A, PC, SP, get_registers

HERE = Path(__file__).resolve().parent
OFFER = 0x98B0


def digest(data):
    return sha256(data).hexdigest()


def input_banks():
    # сверяем физические секторы с каталогом, включая оригинал LANG и исходные настройки станции
    disk = (HERE.parent / 'Disk/original.trd').read_bytes()
    manifest = json.loads((HERE.parent / 'Disk/Manifest.json').read_bytes())
    assert digest(disk) == manifest['sha256'] == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    raw = {}
    for slot in (4, 5, 7):
        record = next(row for row in manifest['entries'] if row['slot'] == slot)
        entry = disk[16 * slot:16 * (slot + 1)]
        start = 256 * (entry[14] + 16 * entry[15])
        assert start == record['offset']
        data = disk[start:start + 256 * entry[13]]
        assert data == (ROOT / (record['path'] + '.sectors.bin')).read_bytes()
        assert digest(data) == record['sectors_sha256']
        raw[slot] = data[:record['length']]
    station, _, banks = make_context()
    assert station == raw[4]
    lang = raw[5]
    banks[6][:len(lang)] = list(lang)
    # проверка читателей и обоих писателей в физическом коде банка 6
    assert lang[0x1D8:0x1DD] == bytes.fromhex('118e98 19 7e')
    assert lang[0x31A:0x320] == bytes.fromhex('29 115298 19 5e')
    assert lang[0x6B0:0x6B6] == bytes.fromhex('7e e680 b3 77 c9')
    assert lang[0x6DC:0x6E4] == bytes.fromhex('cb7e 7b 2801 2f 77 c9')
    script = lang[0xA8F:lang.index(0, 0xA8F) + 1]
    assert len(script) == 1161 and b'=c+(G.c*g),=G+g,=g-g,T,^' in script
    return station, banks, script, {str(k): digest(v) for k, v in raw.items()}


def check(station, banks, script, index):
    # чётная покупка попадает в количество, нечётная в соседний байт того же слова
    field = 0x988E + index
    cargo = 49 + (index - 38) // 2
    target = 0x9852 + 2 * cargo
    assert field == target + index % 2
    height = 8 if index < 40 else 9
    top = index - 8 * (height - 4)
    # для 38 шесть исходных продаж устраняют препятствие проверки соседних позиций
    first = index == 38
    fixture, choose, scroll, switch, events, messages, irq, _, steps, rows = prepare_panel(
        banks, station, height, 4 if first else top, first, True, range(OFFER, OFFER + 16))
    m, cpu = fixture.memory, fixture.sim
    ram, r = m.banks[2], cpu.registers

    def offer():
        # наблюдение через физический банк не добавляет искусственных чтений в журнал Z80
        return bytes(ram[0x18B0:0x18C0])

    def credits():
        return ram[0x184E] + 256 * ram[0x184F]

    def saved():
        return bytes(ram[0x183B:0x1A3B])

    original = station[0x38B0:0x38C0]
    assert offer() == original and original[2:12] == bytes([6] + [0] * 9)
    assert credits() == 2000
    if first:
        choose()
        for n in range(1, 7):
            choose()
            assert offer() == original[:2] + bytes([6 - n]) + original[3:]
            assert credits() == 2000 + 400 * n
        switch(False)
        scroll(top)
    before = offer()
    initial_credit = credits()
    price_offset = 0x3592 + 2 * index
    price = int.from_bytes(station[price_offset:price_offset + 2], 'little')
    # первое нажатие выбирает описание, второе исполняет исходную покупку
    choose()
    assert offer() == before and credits() == initial_credit
    choose()
    assert events == ([6] * 6 if first else []) + [5] and not messages
    assert len(irq) == len(rows) and rows[-2:] == [8 * (height - 4)] * 2
    paid = credits()
    assert paid == initial_credit - price
    purchased = before[:field - OFFER] + b'\x01' + before[field - OFFER + 1:]
    assert offer() == purchased
    writes = [('write', 0xC6E2, 0x16, 0x98B2, v) for v in range(5, -1, -1)] if first else []
    writes.append(('write', 0xC6E2, 0x16, field, 1))
    assert [a for a in m.accesses if a[0] == 'write'] == writes
    assert m.accesses[-1] == writes[-1]
    after_buy = len(m.accesses)

    # готовим только интерфейс следующей панели, не переносим и не восстанавливаем игровые значения
    state = saved()
    stock = 0x9555 + 2 * cargo
    market = bytes(m[stock:stock + 2])
    assert market == station[stock - 0x6000:stock - 0x6000 + 2]
    # остаток рынка накладывается на старший байт цены другого вида оснащения
    other = 18 + (index - 38) // 2
    assert stock == 0x9592 + 2 * other + 1
    prices = bytes(m[stock - 1:stock + 3])
    assert prices == station[stock - 1 - 0x6000:stock + 3 - 0x6000]
    old_price = int.from_bytes(prices[:2], 'little')
    assert bytes(m.banks[6][0xA8F:0xA8F + len(script)]) == script
    put(m, 0x7072, (34, 0))
    interrupt = make_late_mouse_interrupt(fixture, True)
    hover = prepare_late_hover_selection(m, cpu, cargo, redraw_columns=True, late_irq=interrupt)
    assert hover['irq_executed'] and not hover['pointer_change_injected']
    assert m[0x7068] == 48 and m[0x7026] + m[0x7068] == cargo
    # подготавливаем кнопку продажи и список двух рисователей, владельца создаёт сам #7D77
    put(m, 0xF32D, (25, 0, 5, 3, 0x60))
    put(m, 0x7D78, (35, 0))
    put(m, 0xE000, (0x77, 0x7D, 0x71, 0x70, 1, 1))
    m[0xF321] = 1

    def call(pc):
        put(m, 0x7FFE, (255, 63))
        r[:] = get_registers(dict(SP=0x7FFE, I=0x80, IY=0x5C3A), {'iff': 1, 'im': 2}, False)
        fixture.run(pc)

    call(0x63C3)
    fixture.trace.inputs.values[0xFBDF] = 118
    call(0x65A7)
    assert m[0x6307:0x6309] == [200, 0]
    call(0x7D77)
    assert m[0x8619] == 1 and m[0x8500:0x8502] == [35, 0]
    assert m[0x9E78] == m[0x9AD0] == 0
    m[0x9A82] = 1
    assert m.banks[2] is ram and saved() == state and len(m.accesses) == after_buy
    assert bytes(m[stock:stock + 2]) == market

    # два кадра главного цикла, число события выдаёт callback на отпускании
    counts = []
    for button in (254, 255):
        if button == 255:
            call(0x63C3)
        fixture.trace.inputs.values[0xFADF] = button
        put(m, 0x7FFE, (255, 63))
        r[SP], r[PC] = 0x7FFE, 0x9A81
        path = []
        for count in range(220000):
            pc = r[PC]
            if count and pc == 0x9A81:
                break
            if pc in (0x9DBA, 0x7D5C, 0x9E77, 0x7D63, 0x7044):
                path.append(pc)
            if pc == 0x7044:
                assert r[A] == 11 and m[0x7068] == 48
            if pc == 0xC000 and m.o7ffd == 0x16:
                assert m[0x983A] == 11 and offer() == purchased and credits() == paid
                assert bytes(m[stock:stock + 2]) == market
                events.append(m[0x983A])
                path.append(pc)
            if pc == 0xA85F:
                messages.append(r[A] + 1)
            if m[pc] == 0x76:
                fixture.wake(pc)
            else:
                cpu.run()
        else:
            raise AssertionError((index, button, hex(pc)))
        assert r[SP] == 0x7FFE and m.o7ffd == m[0x6306] == 0x10
        counts.append(count)
        if button == 254:
            assert path == [0x9DBA, 0x7D5C, 0x9E77]
            assert m[0x9E78] == 255 and m[0x9AD0] == 2 and m[0x7068] == 48
            assert m[0x9E8B:0x9E8D] == [0x63, 0x7D]
            assert len(m.accesses) == after_buy and offer() == purchased
        else:
            assert path == [0x9E77, 0x7D63, 0x7044, 0xC000]
            assert m[0x9E78] == m[0x9AD0] == m[0x7068] == 0
    assert events[-2:] == [5, 11] and m.banks[2] is ram
    assert bytes(m.banks[6][0xA8F:0xA8F + len(script)]) == script
    # продажа читает только младший байт, поэтому контроль по соседнему байту даёт M09
    sold = field == target
    if sold:
        assert not messages and offer() == before
        assert credits() == paid + market[1]
        expected = [('read', 0xC31F, 0x16, target, 1)] * 6 + [
            ('read', 0xC6B0, 0x16, target, 1), ('write', 0xC6B4, 0x16, target, 0)]
    else:
        assert messages == [9] and offer() == purchased and credits() == paid
        expected = [('read', 0xC31F, 0x16, target, 0)]
    assert m.accesses[after_buy:] == expected
    assert m[stock:stock + 2] == [market[0] + int(sold), market[1]]
    changed = bytes(m[stock - 1:stock + 3])
    assert changed[0] == prices[0] and changed[2:] == prices[2:]
    new_price = int.from_bytes(changed[:2], 'little')
    assert new_price == old_price + 256 * int(sold)
    # проверка потребителей изменённого слова, без перезагрузки цен или сохранения
    unchanged=saved()
    m.out7ffd(0x16)
    put(m,0x7FFC,(other,0,255,63))
    r[:]=get_registers(dict(PC=0xC4D7,SP=0x7FFC),None,False)
    for _ in range(16):
        if r[PC]==0x3FFF:
            break
        cpu.run()
    assert r[PC]==0x3FFF and r[SP]==0x8000 and r[4]*256+r[5]==new_price
    assert r[6]*256+r[7]==stock
    m.out7ffd(0x10)
    # заново задаём видимую область и начальную строку, с экрана и таблиц ничего не стираем
    from CheckEquipmentRows import reference
    for a,v in ((0xAEB3,188),(0xAEAB,192),(0xAEBB,3),(0xAEBF,0),(0xAEC7,3),(0xAECB,0),
                (0xBD26,0),(0xBD73,116),(0xBD7E,134),(0xBD89,156),(0xBD94,174),(0x72DD,8)):
        m[a]=v
    expected_screen=reference(m,other,188,192)['screen']
    put(m,0x7FFE,(255,63))
    r[:]=get_registers(dict(PC=0x724C,SP=0x7FFE,HL=other),None,False)
    printed=[]
    for _ in range(500000):
        if r[PC]==0x3FFF:
            break
        if r[PC]==0xBC01:
            printed.append((r[2]*256+r[3],r[4]*256+r[5]))
        cpu.run()
    assert r[PC]==0x3FFF and r[SP]==0x8000 and saved()==unchanged
    assert printed[0]==(new_price,stock+1)
    assert bytes(m[0x4000:0x5B00])==bytes(expected_screen)
    return dict(equipment_index=index, cargo_index=cargo, purchase_address=field, cargo_address=target,
                lang_price=new_price, printed_price=printed[0][0], bitmap_sha256=digest(bytes(expected_screen)),
                bitmap_verified=True, price_table_reloaded=False,
                equipment_price=price, market_address=stock, market_price=market[1],
                affected_price_index=other, affected_price_before=old_price, affected_price_after=new_price,
                stock_before=market[0], stock_after=m[stock], credits=[initial_credit, paid, credits()],
                offer_before=before.hex(), offer_purchased=purchased.hex(), offer_after=offer().hex(),
                saved_state_before_cargo_sha256=digest(state), sold=sold, events=events, messages=messages,
                equipment_rows=rows, scroll_steps=steps, equipment_irq_steps=irq, cargo_hover=hover,
                cargo_irq_steps=interrupt.observation['steps'], press_release_steps=counts,
                purchase_writes=writes, cargo_accesses=expected)


def main():
    if not __debug__:
        raise RuntimeError('для сверки нужны активные assert')
    station, banks, script, slots = input_banks()
    profiles = [check(station, banks, script, i) for i in range(38, 46)]
    assert sum(p['sold'] for p in profiles) == 4
    result = dict(
        passed=True, producer_sha256=digest(Path(__file__).read_bytes()),
        original_disk_sha256=digest((HERE.parent / 'Disk/original.trd').read_bytes()),
        original_slots_sha256=slots, original_script_sha256=digest(script),
        profiles=profiles, cases=8, low_byte_sales=4, high_byte_refusals=4,
        same_memory_per_profile=True, saved_bytes_verified_at_panel_switch=512,
        offer_reseeded_between_deals=False, cargo_event_from_press_release=True,
        prepared_panel_transition=True, prepared_scroll_and_irq_timing=True,
        continuous_native_input=False, historical_purpose_proved=False,
        redraw_window_prepared=True, LANG_reader=0xC4D7, station_drawer=0x724C,
        reference_sha256=digest((HERE / 'CheckEquipmentRows.py').read_bytes()),
        CPU_execution=True, assembly_executed=False, native_execution=False)
    target = HERE.parent / 'Reports/MissionOfferTradeOverlapVerification.json'
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('8 профилей, 4 продажи, 4 отказа M09, одна память на пару операций')


if __name__ == '__main__':
    main()
