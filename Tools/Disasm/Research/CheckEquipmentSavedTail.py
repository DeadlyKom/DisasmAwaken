"""Проверка условного чтения хвоста сохранения при двух выборах оснащения.

Документация: ../../../Docs/EquipmentTrade.md#чтение-за-границей-оснащения
Промежуточные слова: ../../../Docs/MissionOffer.md#покупка-и-продажа-оснащения
"""
from hashlib import sha256
import json
from pathlib import Path

from ProbeShipPreviewCallbacks import Fixture, ROOT, make_context, put
from CheckTradePanelHover import make_late_mouse_interrupt
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import PC, SP, get_registers


class Watch(SliceableMemory):
    registers = None

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if self.registers is not None and isinstance(address, int) and address in self.watched:
            self.accesses.append(('read', self.registers[PC], self.o7ffd, address, value))
        return value

    def __setitem__(self, address, value):
        if self.registers is not None and isinstance(address, int) and address in self.watched:
            self.accesses.append(('write', self.registers[PC], self.o7ffd, address, value))
        super().__setitem__(address, value)


def prepare_panel(banks, station, height, top, sale, leaves, watched):
    extent = 8*(height-4)
    scroll_y = 116 if height == 19 else 52
    fixture = Fixture(banks, memory_type=Watch)
    m, cpu = fixture.memory, fixture.sim
    r = cpu.registers
    # Возврат исходного состояния станции после подготовки стандартной фикстуры, музыка отключена.
    put(m, 0x983B, station[0x383B:0x3A3B])
    m[0x99B2] = 0
    for address, key in ((0x7228, 38), (0x6AB7, 39), (0x7B26, 37), (0x7B41, 36), (0x7F36, 0), (0x6E8B, 24)):
        put(m, address, (key, 0))
    # Открытые список, описание, статус и таблица владельцев перед захватом нижней границы.
    assert m[0xF365:0xF369] == [0, 0, 25, 16]
    put(m, 0xF35D, m[0xF365:0xF369])
    put(m, 0xF36D, (0, 0, 24, 12, 1))
    put(m, 0xF0FD, (0, 0, 32, 5, 0))
    put(m, 0xF3DE, (0xB6, 0x6A, 0x27, 0x72, 1, 1))
    assert m[0x71B9:0x71BB] == [0, 0] and m[0x6ACC] == m[0x71EC] == 0
    m.watched, m.registers, m.accesses = watched, r, []
    events, messages, irq_steps, selectors, scroll_steps, rows = [], [], [], [], [], []

    def call(entry, hover=False, **inputs):
        # Внешняя рамка подпрограммы, память и обе страницы экрана сохраняются между вызовами.
        put(m, 0x7FFE, (0xFF, 0x3F))
        r[:] = get_registers(dict(PC=entry, SP=0x7FFE, IY=0x5C3A, I=0x80, IX=0xF35D, **inputs),
                             {'iff': 1, 'im': 2}, False)
        expected_page = 0x18 if entry == 0xA49F else 0x10 if entry == 0xA496 else m.o7ffd
        previous = None
        for step in range(600000):
            pc = r[PC]
            if pc == 0x3FFF:
                assert r[SP] == 0x8000 and m.o7ffd == m[0x6306] == expected_page, (hex(entry), m.o7ffd, m[0x6306], r[SP])
                return
            if hover and pc == 0xA337:
                # Изменение аппаратного счётчика Y на единицу даёт сдвиг вверх на два пикселя.
                assert r[4] == extent and m[0x6308] == 28
                interrupt = make_late_mouse_interrupt(fixture, leaves, 213)
                interrupt(previous)
                assert m[0x6308] == (26 if leaves else 28)
                irq_steps.append(interrupt.observation['steps'])
            if pc == 0x7175:
                selectors.append(r[0])
            if pc == 0xC000 and m.o7ffd == 0x16:
                events.append(m[0x983A])
            if pc == 0xA85F:
                messages.append(r[0])
            if pc == 0xA20A:
                # Удержание прокрутки до требуемой позиции и отпускание кнопки на следующем опросе.
                scroll_steps.append(256*r[6]+r[7])
                put(m, 0x6307, (50, scroll_y))
                m[0x66ED] = int(scroll_steps[-1] < top)
            if m[pc] == 0x76:
                fixture.wake(pc)
                if pc == 0xCA40:
                    # Показания при захвате нижней кромки и при отпускании после изменения высоты.
                    put(m, 0x6307, (128, 96 + 2*(height-16)))
                    m[0x66ED] = m[0x6586] = 1
                if pc == 0xCAD5:
                    m[0x66ED] = 0
            else:
                cpu.run()
            previous = pc
        raise AssertionError((hex(entry), hex(pc), top, sale, leaves))

    # Принятый выбор продажи после проверки кнопки. Покупка включена на диске.
    if sale:
        call(0x7B34, F=0)
    assert m[0x71EC] == int(sale)
    put(m, 0x8500, (38, 0))
    m[0x8600+15*32] = m[0xCA20] = 1
    put(m, 0x6307, (0, 120))
    call(0xC87C, F=0x40)
    assert m[0xF35D:0xF361] == [0, 0, 25, height]
    call(0x7227)
    assert m[0x7212] == height-4 and m[0x7217] == 255
    m[0x9A82] = 1

    def scroll(destination):
        nonlocal top
        top = destination
        first = m[0x71B9]
        previous_steps = len(scroll_steps)
        put(m, 0x6307, (50, scroll_y))
        call(0x9DBA, A=1)
        assert scroll_steps[previous_steps:] == list(range(first, top+1))
        assert m[0x71B9:0x71BB] == [top, 0]

    def choose():
        put(m, 0x6307, (50, 28))
        call(0x7172, hover=True)
        rows.append(m[0x7217])
        assert rows[-1] == (extent if leaves else 0) and m[0x7212] == height-4
        call(0x9DBA, A=2)
        assert m[0x6ACC] == top+rows[-1] and m[0x7217] == 255

    def switch_mode(selling):
        # Смена режима меняет параметры текстового окна, перед следующим вводом перерисовываем список.
        call(0x7B34 if selling else 0x7B1A, F=0)
        assert m[0x71EC] == int(selling)
        call(0xA49F)
        call(0x7227)
        call(0xA496)

    scroll(top)
    return fixture, choose, scroll, switch_mode, events, messages, irq_steps, selectors, scroll_steps, rows


def check_panel(banks, station, top, sale, leaves):
    fixture, choose, _, _, events, messages, irq_steps, selectors, scroll_steps, rows = prepare_panel(
        banks, station, 19, top, sale, leaves, range(0x9904, 0x990A))
    m = fixture.memory
    index = top + (120 if leaves else 0)
    for click in range(2):
        assert not events and not messages and not m.accesses
        choose()
        assert len(events) == len(messages) == click
    assert len(irq_steps) == 2 and selectors == [0, 1, 1] and events == [6 if sale else 5]
    expected = []
    if sale and leaves:
        expected = [('read', 0xC1DC, 0x16, 0x988E+index, 0)]
    if not sale and index == 123:
        expected = [('read', 0xC534, 0x16, addr, value)
                    for addr, value in ((0x9908, 0), (0x9907, 0), (0x9906, 100))]
    assert m.accesses == expected
    assert messages == [8 if sale else {1: 6, 3: 6, 121: 7, 123: 12}[index]]
    m.registers = None
    assert bytes(m[0x9904:0x990A]) == station[0x3904:0x390A]
    return dict(scroll_steps=scroll_steps, pointer_leaves=leaves, rows=rows, index=index,
                event=events[0], message=messages[0]+1, IRQ_steps=irq_steps,
                HALT_wakeups=fixture.wakes, accesses=m.accesses)


def check_offer(banks, station, index, blocked=False):
    """Сделка за границей списка, без подстановки номера строки, цены или денег."""
    height = 8 if index < 40 else 9
    top = index - (height-4)*8
    sell_first = index == 38 and not blocked
    fixture, choose, scroll, switch, events, messages, interrupts, selectors, steps, rows = prepare_panel(
        banks, station, height, 4 if sell_first else top, sell_first, True, range(0x98B0, 0x98C0))
    memory = fixture.memory
    ram = memory.banks[2]
    field = 0x988E + index
    balances = []

    def credit(expected):
        actual = ram[0x184E]+256*ram[0x184F]
        assert actual == expected
        balances.append(actual)

    def offer():
        return bytes(ram[0x18B0:0x18C0])

    original = station[0x38B0:0x38C0]
    assert offer() == original and original[2:12] == bytes([6]+[0]*9)
    credit(2000)
    if sell_first:
        # Для 38 поиск влево идёт до #98B2. Шесть продаж по 400 обнуляют этот байт и покрывают цену 2300.
        choose()
        assert not events and not memory.accesses
        for n in range(1, 7):
            choose()
            assert offer() == original[:2] + bytes([6-n]) + original[3:]
            credit(2000+400*n)
        assert events == [6]*6 and not messages
        switch(False)
        scroll(top)
    start = balances[-1]
    before = offer()
    price = (2300, 500, 1700, 600, 1500, 300, 600, 600)[index-38]
    source = 0x3592+2*index
    assert int.from_bytes(station[source:source+2], 'little') == price
    prefix = list(memory.accesses)
    choose()
    assert prefix == memory.accesses
    choose()
    assert events == ([6]*6 if sell_first else []) + [5]
    reads = memory.accesses[len(prefix):]
    if blocked:
        assert messages == [12] and before == offer()
        assert reads == [('read', 0xC534, 0x16, 0x98B3, 0), ('read', 0xC534, 0x16, 0x98B2, 6)]
        credit(start)
    else:
        credit(start-price)
        assert not messages
        offset = field - 0x98B0
        assert offer() == before[:offset] + b'\x01' + before[offset+1:]
        assert reads[-5:] == [
            ('read', pc, 0x16, field, 0) for pc in (0xC1DC, 0xC580, 0xC1DC, 0xC6DC)
        ] + [('write', 0xC6E2, 0x16, field, 1)]
        # Прежний индекс описания остаётся выбранным, следующего нажатия достаточно для обратной продажи.
        switch(True)
        choose()
        assert events[-2:] == [5, 6] and not messages and offer() == before
        credit(start)
    expected_writes = [(0x98B2, n) for n in range(5, -1, -1)] if sell_first else []
    if not blocked:
        expected_writes += [(field, 1), (field, 0)]
    assert [access for access in memory.accesses if access[0] == 'write'] == [
        ('write', 0xC6E2, 0x16, address, value) for address, value in expected_writes]
    assert len(interrupts) == len(rows) == selectors.count(1)
    assert len(rows) == len(events) + 1 + int(sell_first)
    return dict(index=index, field=field, blocked=blocked, height=height, scroll_steps=steps, rows=rows,
                price=price, credits=balances, events=events, messages=[x+1 for x in messages],
                accesses=memory.accesses, IRQ_steps=interrupts, HALT_wakeups=fixture.wakes)


def inspect():
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {e['slot']: e for e in manifest['entries']}
    station, _, banks = make_context()
    start = entries[4]['offset']
    assert station == disk[start:start+len(station)]
    lang = entries[5]
    banks[6][:lang['length']] = disk[lang['offset']:lang['offset']+lang['length']]
    assert banks[6][0x1DB:0x1DE] == [0x19, 0x7E, 0xB7]
    copies = []
    for slot in (4, *range(11, 17)):
        for index in (121, 123):
            address = 0x988E+index
            offset = address - (0x6000 if slot == 4 else 0x983B)
            pos = entries[slot]['offset']+offset
            assert disk[pos] == 0
            copies.append(dict(slot=slot, offset=offset, disk_offset=pos, station_address=address, index=index))
    profiles = [check_panel(banks, station, top, sale, leaves)
                for top in (1, 3) for sale in (False, True) for leaves in (False, True)]
    deals = [check_offer(banks, station, index) for index in range(38, 46)]
    refusal = check_offer(banks, station, 38, blocked=True)
    return dict(passed=True, original_disk_sha256=manifest['sha256'], copies=copies, profiles=profiles,
                mission_offer_deals=deals, mission_offer_refusal=refusal,
                producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                prepared_panels_and_external_calls=True, prepared_resize_and_scroll_input=True,
                IRQ_position_prepared=True, ISR_executed=True, music_disabled=True,
                full_frame_timing_proved=False, independent_field_purpose_proved=False,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/EquipmentSavedTailVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(dict(passed=True, profiles=len(result['profiles']), copies=len(result['copies']),
               mission_deals=len(result['mission_offer_deals']), refusal=result['mission_offer_refusal']['messages']))
