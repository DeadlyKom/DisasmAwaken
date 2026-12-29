"""Ограничение обратного поиска полем Slot2.Byte07 после событий оснащения.

Документация: ../../../Docs/SecondaryPointOrder.md#вторая-остановка-по-98ed
Контекст наведения: ../../../Docs/EquipmentTrade.md#условные-записи-в-news-и-order
"""
from hashlib import sha256
import json
from pathlib import Path

import CheckEquipmentNewsOrderWrites as trade
from CheckScreenUpdate import PortTrace, put
from ProbeShipPreviewCallbacks import ROOT, Simulator, get_registers
from skoolkit.simutils import A, H, L, PC, SP


BASE = ROOT / 'Tools/Disasm'
FIRST, SECOND = 0x98F2, 0x98ED
ITEM = SECOND - 0x988E
THRESHOLD = 0x95F0 + 2*ITEM

# Набор ключей с первым словом #4B38 и старшим байтом второго слова #4A.
# Пары задают младший байт второго слова и вариант для каждого уровня от 1 до 16.
KEYS = ((225, 0), (10, 0), (20, 0), (25, 1), (39, 1), (2, 0), (0, 0), (1, 0),
        (4, 1), (26, 0), (4, 0), (3, 1), (13, 1), (18, 0), (16, 0), (17, 0))


def level_domain(karta):
    """Результат выделения уровня в DescribeKey при любой инвертированной свёртке."""
    code = karta[0x9E3:0x9E9]
    assert code == bytes.fromhex('E6 3C 0F 0F 3C 6F')
    memory = bytearray(65536)
    memory[0xC000:0xC000+len(karta)] = karta
    cpu = Simulator(memory)
    counts = [0]*16
    # Проверка всех значений q от AND #3C до первой команды после LD L,A.
    for q in range(256):
        cpu.registers[A] = q
        cpu.run(start=0xC9E3, stop=0xC9E9)
        level = cpu.registers[L]
        assert level == 1 + ((q >> 2) & 15)
        counts[level-1] += 1
    assert counts == [16]*16
    return counts


def market(banks, station, level, event, threshold):
    """Запуск настоящего LANG с подготовленными номером строки, базой и ключом."""
    memory = trade.equipment.Watch(banks=[b.copy() for b in banks], out7ffd=0x16)
    cpu = Simulator(memory)
    cpu.set_tracer(PortTrace(cpu))
    r = cpu.registers
    # Восстановление сохранённого состояния STATIONF и подготовка входа по #C000.
    put(memory, 0x983B, station[0x383B:0x3A3B])
    low, variant = KEYS[level-1]
    put(memory, 0x983F, (0x38, 0x4B, low, 0x4A, variant))
    memory[0x6306] = 0x16
    memory[0x983A] = event
    memory[0x7217], memory[0x71B9] = 88, 7
    put(memory, 0x6E8B, (24, 0))
    put(memory, 0x9CA6, (0xDE, 0xF3))
    put(memory, 0xF3DE, (1, 1))
    memory[0x6E91] = 0xA7
    put(memory, 0x7FFE, (0xFF, 0x3F))
    assert memory[THRESHOLD] == 0xBF and memory[SECOND] == 0
    # Только в контроле меняется RowMask, сам ключ продолжает обрабатывать настоящий DescribeKey.
    if threshold != 0xBF:
        memory[THRESHOLD] = threshold
    r[:] = get_registers({'SP': 0x7FFE, 'PC': 0xC000, 'IY': 0x5C3A}, None, False)
    memory.watched = {THRESHOLD, FIRST, SECOND, 0x7217, 0x71B9}
    memory.registers, memory.accesses = r, []
    messages, levels, compares = [], [], []
    for _ in range(75000):
        pc = r[PC]
        if pc == 0x3FFF:
            break
        if pc == 0xA85F:
            messages.append(r[A]+1)
        if pc == 0xC9E9 and memory.o7ffd == 0x11:
            levels.append(r[L])
        if pc == 0xC2AB and memory.o7ffd == 0x16:
            compares.append((r[A], r[H]))
        cpu.run()
    else:
        raise AssertionError((level, event, threshold, r[PC]))
    assert r[SP] == 0x8000 and memory.o7ffd == memory[0x6306] == 0x16
    accesses = memory.accesses
    memory.registers = None
    assert memory[SECOND] == memory[FIRST] == 0 and memory[THRESHOLD] == threshold
    assert accesses[:2] == [('read', 0xC900, 0x16, 0x7217, 88), ('read', 0xC904, 0x16, 0x71B9, 7)]
    assert all(op == 'read' and page == 0x16 for op, _, page, _, _ in accesses)
    watched = [row for row in accesses if row[3] in (THRESHOLD, FIRST, SECOND)]
    # Сверка уровня KARTA, операндов CP H, решения скрипта и отсутствия записи даже прежнего нуля.
    if event == 5:
        assert watched == [('read', 0xC2A4, 0x16, THRESHOLD, threshold)]
        assert levels == [level] and compares == [(level, threshold)]
        assert messages == ([8] if threshold > level else [13])
    else:
        assert event == 6 and not levels and not compares and messages == [9]
        assert watched == [('read', 0xC1DC, 0x16, SECOND, 0)]
    return messages[0]


def scan(station, karta):
    """Проверка от загрузки курсора до прямого подсчёта, без подмены поиска."""
    prefix = bytes.fromhex('2A0963 01FBFF 7E 3C 2803 F20CCA 09 C301CA 113D99 B7 ED52 3003 EB 1801 19 220963')
    assert karta[0x9FB:0xA1B] == prefix
    memory = trade.equipment.Watch(banks=[[0]*16384 for _ in range(8)], out7ffd=0x11)
    put(memory, 0x6000, station)
    put(memory, 0xC000, karta)
    cpu = Simulator(memory)
    r = cpu.registers
    # Контроль всех обращений к контексту и двух байтов курсора. Стек не используется.
    memory.watched = {*range(0x983B, 0x9A3B), 0x6309, 0x630A}
    assert all(memory[a] == (0x64 if a == 0x9906 else 255) for a in range(0x996A, FIRST, -5))
    assert memory[FIRST] == memory[SECOND] == memory[SECOND-5] == 0

    def trial(start, first, second, counter):
        # При #7F в счётчике исходные FF не останавливают ход к #98F2.
        memory[FIRST], memory[SECOND], memory[0x9906] = first, second, counter
        put(memory, 0x6309, start.to_bytes(2, 'little'))
        stop = (0x9906 if counter < 127 else FIRST if first < 127 else
                SECOND if second < 127 else SECOND-5)
        before = bytes(memory.banks[2])
        expected = [(a, memory[a]) for a in range(start, stop-1, -5)]
        r[:] = get_registers({'PC': 0xC9FB, 'SP': 0x7000}, None, False)
        memory.registers, memory.accesses = r, []
        for _ in range(240):
            if r[PC] == 0xCA1B:
                break
            cpu.run()
        else:
            raise AssertionError((start, first, second, counter))
        memory.registers = None
        reads = [('read', 0xCA01, 0x11, addr, value) for addr, value in expected]
        cursor = [('read', 0xC9FB, 0x11, 0x6309+i, v) for i, v in enumerate(start.to_bytes(2, 'little'))]
        writes = [('write', 0xCA18, 0x11, 0x6309+i, v) for i, v in enumerate((0x3D, 0x99))]
        assert memory.accesses == cursor + reads + writes
        assert r[SP] == 0x7000 and r[H]*256 + r[L] == 0x993D
        assert bytes(memory.banks[2]) == before and memory.o7ffd == 0x11
        return stop

    # Обычный счётчик и замена только его и проверяемого байта для всех десяти позиций.
    initial, stops, controls = [], [], []
    for start in range(0x993D, 0x996B, 5):
        initial.append(trial(start, 0, 0, 0x64))
        stops.extend(trial(start, value, 0, 0x7F) for value in range(256))
    # Условие нулевого #98ED существенно. При его замене возможен следующий шаг к #98E8.
    controls.extend(trial(0x993D, 0x7F, value, 0x7F) for value in range(256))
    assert initial == [0x9906]*10
    assert stops == ([FIRST]*127 + [SECOND]*129)*10
    assert controls == [SECOND]*127 + [SECOND-5]*129
    return dict(karta_bank=1, reader_PC=0xCA01, stop_before_PC=0xCA1B,
                cursor_starts=10, initial_counter_64_stops_at_9906=len(initial),
                prepared_counter_7F_stops_at_98F2=stops.count(FIRST),
                prepared_counter_7F_stops_at_98ED=stops.count(SECOND),
                changed_second_byte_controls_at_98ED=controls.count(SECOND),
                changed_second_byte_controls_at_98E8=controls.count(SECOND-5),
                cursor_after_clamp=0x993D, full_scan_or_render_executed=False)


def inspect():
    disk = (BASE/'Disk/original.trd').read_bytes()
    manifest = json.loads((BASE/'Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {e['slot']: e for e in manifest['entries']}

    def payload(slot):
        row = entries[slot]
        data = disk[row['offset']:row['offset']+row['length']]
        assert sha256(data).hexdigest() == row['payload_sha256']
        return data

    station, _, banks = trade.equipment.make_context()
    lang, karta = payload(5), payload(7)
    assert station == payload(4) and bytes(banks[1][:len(karta)]) == karta
    banks[6][:len(lang)] = lang
    assert (ITEM, THRESHOLD, SECOND-0x983B) == (95, 0x96AE, 0xB2)
    assert station[0x36AE:0x36B0] == bytes.fromhex('BF 01')
    assert b'?X=5:{\r?O=n:M08' in lang and b'?X=6:{\r?o=n:M09' in lang
    assert lang[0x29F:0x2AC] == bytes.fromhex('11F09529197EF5CD80A47DE1BC')
    assert lang[0x1D8:0x1DD] == bytes.fromhex('118E98197E')
    # Сверка второго и первого пределов в станции и во всех шести физических сохранениях.
    offsets = {}
    for slot in (4, 11, 12, 13, 14, 15, 16):
        offset = entries[slot]['offset'] + (0x383B if slot == 4 else 0) + 0xB2
        assert disk[offset] == disk[offset+5] == 0
        offsets[entries[slot]['name']] = offset
    assert set(offsets) == {'STATIONF', *(f'SAVE{i}' for i in range(6))}
    # Проверка реальных обработчиков после двух наведений с заданным моментом IM2.
    codes = trade.copy_code(disk, entries)
    panels = [trade.check_case(banks, station, codes, i, sale=sale)
              for i, sale in ((95, False), (95, True), (100, False))]
    assert [(p['index'], p['message'], p['after']) for p in panels] == [(95, 8, 0), (95, 9, 0), (100, None, 1)]
    assert [p['station'] for p in panels] == [SECOND, SECOND, FIRST]
    levels = level_domain(karta)
    # Контрольное равенство уровня и порога должно пропустить M08 и открыть следующую проверку.
    events = [market(banks, station, level, event, 0xBF) for level in range(1, 17) for event in (5, 6)]
    controls = [market(banks, station, level, 5, level) for level in range(1, 17)]
    assert events == [8, 9]*16 and controls == [13]*16
    return dict(passed=True, original_disk_sha256=manifest['sha256'],
                producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                panel_model_sha256=sha256(Path(trade.__file__).read_bytes()).hexdigest(),
                panel_helper_sha256=sha256(Path(trade.equipment.__file__).read_bytes()).hexdigest(),
                field='Slot2.Byte07', station_address=SECOND, action_copy_address=0x9BBD+0xB2,
                original_offsets=offsets, keyboard_row_mask_address=THRESHOLD, original_mask=0xBF,
                panels=panels, equipment_index=ITEM, low_and_variant_by_level=KEYS,
                level_domain_counts=levels, threshold_reader_PC=0xC2A4, sale_reader_PC=0xC1DC,
                purchase_M08=events.count(8), sale_M09=events.count(9), equal_threshold_M13=controls.count(13),
                scan=scan(station, karta), original_LANG=True, prepared_panels_and_IRQ_timing=True,
                consecutive_gameplay_proved=False, all_writers_excluded=False, order_delivery_role_proved=False,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (BASE/'Reports/OrderSecondStopVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(result['scan'])
