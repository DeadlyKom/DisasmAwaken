"""Условные записи основного оснащения в станционные NEWS и три ORDER.

Документация: ../../../Docs/EquipmentTrade.md
Копии контекста: ../../../Docs/StationNewsTransfer.md
"""
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

import CheckEquipmentSavedTail as equipment
from ProbeShipPreviewCallbacks import ROOT, Simulator, get_registers, PC, SP, put
from skoolkit.pagingtracer import SliceableMemory


# Фрагменты вылета и возврата, между ними в этой проверке нет игрового кадра.
COPIES = (
    ('Station', 0x7EA7, 0, 0x983B, 0x4000, 512),
    ('StationExit', 0x4237, 0, 0x4000, 0x9BBD, 512),
    ('Controls', 0xDD00, 1, 0x9BBD, 0x4000, 512),
    ('Controls', 0x4220, 1, 0x4000, 0x983B, 481),
)
NEWS = ('EndHour', 'SystemWord0.low', 'SystemWord0.high',
        'SystemWord1.low', 'SystemWord1.high', 'PlanetIndex')


def copy_code(disk, entries):
    # Проверка команд и физических смещений в исходном TRD с учётом региона исполнения.
    flow = json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    regions = {g['name']: {i['address']: i for i in g['instructions']} for g in flow}
    result = []
    for region, pc, bank, source, dest, length in COPIES:
        code = bytearray()
        for delta in (0, 3, 6, 9):
            row = regions[region][pc+delta]
            offset = entries[row['slot']]['offset'] + row['offset']
            raw = bytes.fromhex(row['hex'])
            assert disk[offset:offset+len(raw)] == raw
            code.extend(raw)
        assert code == (b'\x21'+source.to_bytes(2, 'little')+b'\x11'+dest.to_bytes(2, 'little')
                        +b'\x01'+length.to_bytes(2, 'little')+b'\xed\xb0')
        result.append(bytes(code))
    return result


def transport(context, codes):
    # Перенос результата сделки в изолированную память с тем же содержимым станционного блока.
    memory = SliceableMemory(banks=[bytearray(0x4000) for _ in range(8)], out7ffd=0x10)
    cpu = Simulator(memory, config={'fast_ldir': False})
    put(memory, 0x983B, context)
    for (_, pc, bank, source, dest, length), code in zip(COPIES, codes, strict=True):
        # Проверка исходного блока и заполнение приёмника отличающимися байтами перед каждой копией.
        memory.out7ffd(0x10 | bank)
        assert bytes(memory[source:source+length]) == context[:length]
        put(memory, dest, bytes(b ^ 255 for b in context[:length]))
        put(memory, pc, code)
        cpu.registers[:] = get_registers(dict(PC=pc, SP=0x5FFF), None, False)
        for _ in range(length+3):
            cpu.run()
        assert cpu.registers[PC] == pc+len(code) and cpu.registers[SP] == 0x5FFF
        assert bytes(memory[dest:dest+length]) == context[:length]
    assert bytes(memory[0x983B:0x983B+481]) == context[:481]


def check_case(banks, station, codes, index, sale=False, leaves=True):
    # Разложение индекса на высоту видимых строк в пикселях и смещение списка.
    rows, top = divmod(index, 8)
    height = rows + 4
    scroll_y = 8*height - 20
    target = 0x988E + index
    price_address = 0x9592 + 2*index
    watched = {*range(0x98C0, 0x98F6), 0x984E, 0x984F, price_address, price_address+1}

    def scrolling_input(memory, address, values):
        # Подготовка указателя в нижней зоне прокрутки для промежуточных высот 10..16.
        # Меняется только ввод стенда при прокрутке. Координаты при наведении задаёт прежний сценарий.
        if address == 0x6307 and values == (50, 52):
            values = (50, scroll_y)
        put(memory, address, values)

    # Исходный стенд открытых панелей, изменение высоты, прокрутка и IM2 в заданной точке.
    with patch.object(equipment, 'put', scrolling_input):
        fixture, choose, _, _, events, messages, irq, selectors, steps, selected = equipment.prepare_panel(
            banks, station, height, top, sale, leaves, watched)
    m = fixture.memory
    initial = bytearray(station[0x383B:0x3A3B])
    initial[0x99B2-0x983B] = 0  # музыка отключена в стенде
    assert initial[0x13:0x15] == (2000).to_bytes(2, 'little')
    assert steps == list(range(top+1))

    # Первый выбор открывает описание. Запись количества допустима только при повторном выборе.
    choose()
    assert not events and not messages and bytes(m.banks[2][0x183B:0x1A3B]) == initial
    assert not any(0x98C0 <= a < 0x98F6 for _, _, _, a, _ in m.accesses)
    m.accesses.clear()
    choose()
    assert selectors == [0, 1, 1] and events == [6 if sale else 5]
    assert selected == [rows*8 if leaves else 0]*2 and irq == [315 if leaves else 307]*2
    assert m[0x6ACC] == (index if leaves else top)

    # Проверка всех обращений ко всему диапазону NEWS и ORDER в окне станции.
    accesses = [(op, pc, page, a, v) for op, pc, page, a, v in m.accesses if 0x98C0 <= a < 0x98F6]
    assert all(page == 0x16 for _, _, page, _, _ in accesses)
    assert all(op == 'read' and pc in (0xC534, 0xC549) and value == initial[a-0x983B]
               for op, pc, _, a, value in accesses if a != target)
    direct = [(op, pc, v) for op, pc, _, a, v in accesses if a == target]
    old = initial[target-0x983B]
    expected = initial.copy()
    price = None
    if not messages:
        # Декодирование физического количества, проверка читателей и записи общего оператора LANG.
        assert leaves
        mask = 255 if old & 128 else 0
        new = ((old ^ mask) + (-1 if sale else 1)) ^ mask
        readers = (0xC1DC, 0xC1DC, 0xC6DC) if sale else (0xC1DC, 0xC580, 0xC1DC, 0xC6DC)
        assert direct == [('read', pc, old) for pc in readers] + [('write', 0xC6E2, new)]
        expected[target-0x983B] = new

        # Цена берётся из соседних данных теми же командами, даже при нулевой цене.
        offset = price_address-0x6000
        pair = station[offset:offset+2]
        price = int.from_bytes(pair, 'little')
        prices = [(op, pc, page, a, v) for op, pc, page, a, v in m.accesses if pc in (0xC4DF, 0xC4E1)]
        assert prices == [('read', 0xC4DF, 0x16, price_address, pair[0]),
                          ('read', 0xC4E1, 0x16, price_address+1, pair[1])]*2
        expected[0x13:0x15] = (2000 + (price if sale else -price)).to_bytes(2, 'little')
        assert [(pc, page, a, v) for op, pc, page, a, v in m.accesses if op == 'write'] == [
            (0xC6E2, 0x16, target, new), (0xC652, 0x16, 0x984E, expected[0x13]),
            (0xC652, 0x16, 0x984F, expected[0x14])]
    else:
        # При отказе даже запись старого значения исключается наблюдением за шиной.
        assert len(messages) == 1 and all(op != 'write' for op, *_ in m.accesses)
        assert direct == ([('read', 0xC1DC, old)] if sale and leaves else [])
        if not leaves:
            assert not accesses

    # Сверка всего состояния после сделки и четырёх фрагментов переноса в обе стороны.
    context = bytes(m.banks[2][0x183B:0x1A3B])
    assert context == expected
    if price is not None:
        transport(context, codes)
    slot, byte = divmod(target-0x98C6, 16)
    field = NEWS[target-0x98C0] if slot < 0 else f'Slot{slot}.' + ('Marker' if byte == 0 else f'Byte{byte:02}')
    return dict(index=index if leaves else top, height=height, base=top, event=events[0],
                field=field if leaves else None, station=target if leaves else None,
                action=target-0x983B+0x9BBD if price is not None else None,
                before=old, after=context[target-0x983B], message=messages[0]+1 if messages else None,
                price=price, credits=int.from_bytes(context[0x13:0x15], 'little'),
                neighbor_reads=sum(pc in (0xC534, 0xC549) for _, pc, *_ in accesses))


def inspect():
    # Проверка образа и загрузка исходных STATIONF и LANG с диска.
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {e['slot']: e for e in manifest['entries']}
    station, _, banks = equipment.make_context()
    start = entries[4]['offset']
    assert station == disk[start:start+len(station)]
    lang = entries[5]
    banks[6][:lang['length']] = disk[lang['offset']:lang['offset']+lang['length']]
    codes = copy_code(disk, entries)

    # Независимые покупки для всех 54 положений, продажи шести байтов NEWS и контрольные наведения.
    buys = [check_case(banks, station, codes, i) for i in range(50, 104)]
    sales = [check_case(banks, station, codes, i, sale=True) for i in range(50, 56)]
    # При неподвижном указателе проверяем три базы, отличные от уже выбранного индекса 0.
    controls = [check_case(banks, station, codes, i, leaves=False) for i in (51, 57, 91)]
    assert all(c['message'] == 7 and c['credits'] == 2000 for c in controls)
    writes = [c for c in buys+sales if c['price'] is not None]
    assert [c['index'] for c in writes] == [
        51, 52, 57, 59, 62, 64, 67, 68, 69, 70, 71, 73, 74, 75, 76, 77, 78,
        79, 80, 81, 83, 86, 88, 91, 98, 99, 100, 101, 103, 55]
    assert {c['field'].split('.')[-1] for c in writes if c['field'].startswith('Slot')} == {
        'Marker', *(f'Byte{i:02}' for i in range(1, 16))}
    return dict(passed=True, original_disk_sha256=manifest['sha256'],
                producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                panel_helper_sha256=sha256(Path(equipment.__file__).read_bytes()).hexdigest(),
                purchases=buys, sales=sales, pointer_stays_controls=controls,
                writer_PC=0xC6E2, writer_bank=6, quantity_writes=len(writes),
                credit_writer_PC=0xC652, price_reader_PCs=[0xC4DF, 0xC4E1],
                copy_stages=COPIES, copy_fragments_executed=len(writes)*len(COPIES),
                original_LANG=True, prepared_panels_calls_and_mouse_input=True, music_disabled=True,
                IRQ_position_prepared=True, ISR_executed=True, full_frame_timing_proved=False,
                each_stage_full_destination_compared=True, isolated_copy_fragments=True,
                actual_save_file_written=False, full_flight_executed=False,
                independent_field_purpose_proved=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/EquipmentNewsOrderWritesVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, separators=(',', ':'))+'\n', encoding='utf-8')
    print(dict(passed=True, writes=result['quantity_writes'], copies=result['copy_fragments_executed']))
