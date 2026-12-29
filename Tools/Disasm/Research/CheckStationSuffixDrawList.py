"""Список станции уходит за #FA57 после открытия дополнительных панелей мышью.

Документация: ../../../Docs/UnclassifiedRanges.md#список-из-853-указателей
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import CheckMapCallbackMouseOrigin as opening
from CheckBootBankFileReads import watch_addresses
from CheckStationFlightCycle import DISK, ENTRIES
from skoolkit.simutils import A, D, E, H, L, PC, SP


ROOT = Path(__file__).resolve().parents[3]
HEAD, PREVIOUS, FIRST, END = 0xF3DE, 0xF4DE, 0xFA58, 0xFA8A
REBUILD, POPUP = 0xF4BA, 0xF4DC
LAST = 853
# каждая строка задаёт X, Y мыши в портах, затем байты кнопок по проходам MainLoop
# для перетаскивания вместо байтов кнопок указано число опросов до сдвига и новый Y
IDLE, LEFT, RIGHT = 0xFF, 0xFD, 0xFE
CLICK = (IDLE, IDLE, LEFT, IDLE, IDLE, IDLE)
MENU = (IDLE, IDLE, RIGHT, IDLE, IDLE, IDLE)
CHOOSE = (IDLE, IDLE, IDLE, LEFT, IDLE, IDLE)
INPUT = (
    (0x7A, 0xDA, MENU), (0x62, 0xC9, CHOOSE),      # настройки среды, пункт 4
    (0x72, 0xD6, MENU), (0x62, 0xC1, CHOOSE),      # настройки игры, пункт 5
    (0x02, 0xAE, CLICK), (0x1A, 0xAE, CLICK),      # справка и рынок
    (0x16, 0xA6, CLICK[:-1]), (0x3A, 0xC2, (1, 0xC7)),   # контракты, сдвиг панели 32
    (0x4A, 0x9B, CLICK[:-1]), (0x42, 0xAF, (11, 0xB4)),  # оборудование, сдвиг панели 39
    (0x0A, 0x90, CLICK[:-1]), (0x16, 0xE0, (12, 0xE4)),  # карта, сдвиг панели 19
    (0x2A, 0x8C, CLICK), (0x02, 0xB8, CLICK),      # корабли и режим продажи
    (0x12, 0xD8, CLICK), (0x16, 0xD8, (IDLE,)),   # выбор строки
    (0x02, 0xA8, (IDLE, IDLE, LEFT)),              # нажатие подтверждения
    (0x12, 0xD8, (LEFT, LEFT, LEFT)),              # возврат к списку с удержанием
)


class ScreenReturn(Exception):
    """После возврата по слову из ПЗУ выполнение экранной памяти не требуется."""


def expected_scan():
    """Ход поиска от первого достижения #F4BA до последнего ограничителя, без копий полного журнала."""
    for length in range((REBUILD - HEAD)//2, LAST + 1):
        end = HEAD + 2 * length
        for addr in range(REBUILD, end, 2):
            low, high = (1, 1) if addr == end - 2 else (0x74, 0x67)
            yield 'read', addr, 0xBE3E, low, low
            yield 'read', addr+1, 0xBE40, high, high
        if end > REBUILD:
            yield 'write', end-1, 0xBE80, 1, 0x67
            yield 'write', end-2, 0xBE82, 1, 0x74
        yield 'write', end, 0xBE85, 0, 1
        yield 'write', end+1, 0xBE88, 0, 1


def verify():
    disk_hash = sha256(DISK).hexdigest()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert disk_hash == manifest['sha256']
    entry = ENTRIES[4]
    offset = entry['offset']
    station = DISK[offset:offset + entry['allocated_length']]
    assert sha256(station).hexdigest() == entry['sectors_sha256']
    assert len(station) == 0xA000 and station[PREVIOUS - 0x6000:] == bytes(65536 - PREVIOUS)
    assert station[0x5E3E:0x5E41] == bytes.fromhex('4e2346')
    assert station[0x5E7F:0x5E91] == bytes.fromhex('c1702b71232336012336016069c1d1af3cc9')
    assert HEAD + 2 * (LAST + 1) == END
    result = {}
    log, boundaries = [], []
    schedule = expected_scan()
    counters = Counter()
    assert station[REBUILD - 0x6000:END - 0x6000] == bytes(END - REBUILD)

    def observe(cpu, mouse, rom, follow):
        # тот же процессор после BASIC, вступления, загрузки станции и открытия новостей
        follow()
        m, r = cpu.memory, cpu.registers
        assert (r[PC], r[SP], m.o7ffd) == (0x9A81, 0x5FFF, 0x10)
        assert bytes(m.banks[0][PREVIOUS - 0xC000:]) == bytes(65536 - PREVIOUS)
        assert bytes(m.banks[2][0x3E3E:0x3E41]) == station[0x5E3E:0x5E41]
        assert bytes(m.banks[2][0x3E7F:0x3E91]) == station[0x5E7F:0x5E91]
        original_read = mouse.read_port
        drag = None
        samples = frames = 0

        def read_port(registers, port, offset=0):
            nonlocal samples
            if port == 0xFADF and registers[PC] >= 0x4000:
                samples += 1
                if drag and samples > drag[0]:
                    mouse.y = drag[1]
                    if samples > drag[0] + 1:
                        mouse.buttons = IDLE
            return original_read(registers, port, offset)

        mouse.read_port = read_port
        cpu.set_tracer(mouse)

        def frame(x, y, buttons, motion=None):
            nonlocal samples, frames, drag
            mouse.x, mouse.y, mouse.buttons = x, y, buttons
            mouse.button_samples, mouse.release_after_samples = [], None
            samples, drag = 0, motion
            cpu.run(0x9A81, 0x9A81, interrupts=True)
            assert (r[PC], r[SP], m.o7ffd) == (0x9A81, 0x5FFF, 0x10)
            if motion:
                assert samples == motion[0] + 2
            frames += 1

        def items():
            keys = []
            for n in range(47):
                a = HEAD + 2 * n
                handler = m[a] + 256 * m[a + 1]
                if handler >> 8 == 1:
                    return keys
                keys.append(m[handler + 1] + 256 * m[handler + 2])
            raise AssertionError('Список не завершился в пределах 46 исходных записей')

        with watch_addresses(cpu, range(REBUILD, 65536), 0) as accesses:
            for x, y, sequence in INPUT:
                if len(sequence) == 2:
                    frame(x, y, IDLE)
                    frame(x, y, IDLE)
                    frame(x, y, LEFT, sequence)
                    frame(x, sequence[1], IDLE)
                else:
                    for buttons in sequence:
                        frame(x, y, buttons)
            keys = items()
            assert len(keys) == 41 and set(keys) == set(range(46)) - {1, 10, 40, 43, 44}, keys
            assert [m[0xF0FE + key * 16] for key in (32, 39, 19)] == [10, 11, 252]
            assert m[0x9E78] == 255 and bytes(m[0x9E7E:0x9E80]) == b'\x1e\x00'
            assert bytes(m[0x9E8B:0x9E8D]) == b'\xc7\x79' and m[0x67D7] == 0
            assert not accesses
            result.update(initial_keys=keys, frames_after_news=frames)
            steps = irqs = 0
            previous = None
            # Проверка источника ложного ключа, это операнд CALL по адресу обработчика.
            assert bytes(m[0x6774:0x6777]) == bytes.fromhex('cdebcb')
            assert bytes(m[0xCC04:0xCC0C]) == bytes.fromhex('110ccc d5 e5 c39fa4')
            cycles = Counter()

            def track_repaint(pc, sp):
                # Первый вход диспетчера несёт индекс 25, следующие начинаются через RET снимка экрана.
                de, hl = r[D]*256 + r[E], r[H]*256 + r[L]
                index = cycles[pc]
                first = index == 0
                wanted = 25 if first else 0xCC0C
                address = 0x5FF1 - 10 * index
                if pc == 0x6774:
                    assert (sp, r[A], de, hl) == (address+12, 2 if first else 0x18, wanted, 0x6774)
                    assert bytes(m[sp:sp+2]) == (b'\xe7\x9a' if first else b'\x0c\xcc')
                elif pc == 0xCBFE:
                    assert (sp, de, hl) == (address+4, wanted, 0x6774)
                    if first:
                        # Состав списка после закрытия группы и отработки сценария сделки.
                        remaining = items()
                        assert len(remaining) == 36 and set(remaining) == (set(keys) - set(range(25, 31))) | {10}, remaining
                        result['keys_after_callback'] = remaining
                elif pc == 0xBE7F:
                    if bytes(m[sp:sp+2]) != b'\x74\x67':
                        assert cycles[0xCBFE] == 0
                        return
                    assert (sp, de, hl) == (address-4, wanted, HEAD + 2*(36+index) + 1)
                    assert m.banks[0][hl-0xC000] == 1
                elif pc == 0xA49F:
                    if hl != 0x6774:
                        assert cycles[0xCBFE] == 0
                        return
                    # FRepaintChain, FRepaintFrame и адрес возврата в HandleShipModelAction.
                    assert (sp, de, m.o7ffd) == (address, 0xCC0C, 0x10 if first else 0x18), (index, sp, de, m.o7ffd)
                    frame = bytes(m[sp:sp+12])
                    assert frame == bytes.fromhex('7467 0ccc 0002 1900 8df2 7767' if first else
                                                  '7467 0ccc 0c18 0ccc 8ecc 7767'), (index, frame.hex())
                    # Чтение снимка не добавляет в журнал обращений команд симулятора.
                    end = HEAD - 0xC000 + 2*(37+index)
                    assert bytes(m.banks[0][end-2:end+2]) == b'\x74\x67\x01\x01'
                cycles[pc] += 1

            def instrument(operation):
                def trace():
                    nonlocal steps, irqs, previous
                    pc, sp = r[PC], r[SP]
                    steps += 1
                    assert steps < 13000000
                    irqs += int(pc == 0x9AEA)
                    if pc in (0x6774, 0xCBFE, 0xBE7F, 0xA49F) and m.o7ffd & 7 == 0:
                        track_repaint(pc, sp)
                    if pc == 0x4299 and sp == 0x3FFF:
                        assert cycles == Counter({site:817 for site in (0x6774, 0xCBFE, 0xBE7F, 0xA49F)})
                        assert LAST == len(result['keys_after_callback']) + cycles[0xA49F]
                        result['repaint'] = dict(entries_by_PC={f'{site:04X}': count for site, count in cycles.items()},
                            first_key=25, repeated_key=0xCC0C, key_at_handler=0xCBEB,
                            first_SP=0x5FF1, last_SP=0x4011, bytes_per_recursion=10, all_frames_verified=True)
                        assert previous == 0x654A and m.o7ffd == 0x17
                        assert bytes(m[0x3FFD:0x3FFF]) == b'\x99\x42'
                        result.update(final_PC=pc, final_SP=sp, final_page=m.o7ffd,
                                      chord_steps_before_screen=steps - 1, chord_interrupts=irqs)
                        raise ScreenReturn()
                    if pc == 0xA49F and m.o7ffd == 0x18 and log:
                        # проверка каждой законченной пары и всех ещё не затронутых нулей
                        count = 829 + len(boundaries)
                        marker = HEAD + count * 2
                        assert marker == FIRST + 2 * len(boundaries) and sp == 0x4011 + 10 * (LAST - count)
                        assert bytes(m.banks[0][FIRST - 0xC000:]) == (
                            b'\x74\x67' * (count - 829) + b'\x01\x01' + bytes(65536 - marker - 2))
                        boundaries.append((count, marker, sp, len(log)))
                    previous = pc
                    if pc in (0xBE3E, 0xBE40, 0xBE80, 0xBE82, 0xBE85, 0xBE88) and m.o7ffd & 7 == 0:
                        addr = r[H] * 256 + r[L]
                        if addr >= REBUILD:
                            # чтение физического снимка не попадает в журнал команд Z80
                            pos = addr - 0xC000
                            before = m.banks[0][pos]
                            operation()
                            # Лишнее обращение из другого участка игры оставит незабранное событие.
                            assert len(accesses) == 1
                            mode, location, site = accesses.pop()
                            assert (location, site) == (addr, pc)
                            event = (mode, addr, pc, before, m.banks[0][pos])
                            assert next(schedule, None) == event, event
                            counters[mode, addr] += 1
                            if addr >= FIRST:
                                log.append(event)
                            return
                    operation()
                return trace

            original = tuple(cpu.opcodes)
            try:
                for i, operation in enumerate(original):
                    cpu.opcodes[i] = instrument(operation)
                frame(0x12, 0xD8, 0xFC)
            except ScreenReturn:
                assert not accesses and next(schedule, None) is None
                assert bytes(m.banks[0][REBUILD-0xC000:FIRST-0xC000]) == b'\x74\x67' * ((FIRST-REBUILD)//2)
                assert len(boundaries) == LAST - 828
                assert bytes(m.banks[0][FIRST - 0xC000:]) == b'\x74\x67' * 24 + b'\x01\x01' + bytes(65536 - END)
                raise
            finally:
                cpu.opcodes[:] = original
            raise AssertionError('Не достигнут возврат через ПЗУ')

    try:
        opening.check(first_press_chord=True, activation_key=2, mouse_observer=observe)
    except ScreenReturn:
        assert result['final_PC'] == 0x4299
    else:
        raise AssertionError('Ожидалась граница выполнения экранного кода')

    # Для каждого байта первый доступ есть запись ограничителя поверх исходного нуля.
    spans = []
    for start, stop in ((REBUILD, POPUP), (POPUP, PREVIOUS), (PREVIOUS, END)):
        for address in range(start, stop):
            ordinal = (address - HEAD)//2
            assert counters['read', address] == LAST - ordinal
            assert counters['write', address] == (1 if ordinal == LAST else 2)
        data = station[start-0x6000:stop-0x6000]
        spans.append(dict(start=start, end_exclusive=stop, file_offset=start-0x6000,
                          original_disk_offset=offset+start-0x6000, original_sha256=sha256(data).hexdigest(),
                          bytes=len(data), first_marker_at_length=(start-HEAD)//2,
                          reads=sum(counters['read', a] for a in range(start,stop)),
                          writes=sum(counters['write', a] for a in range(start,stop)),
                          original_zeros_read=False, first_write_pair=[0xBE85, 0xBE88]))
    result['draw_list_spans'] = spans
    # ожидаемый порядок первого ограничителя, повторных поисков и замены пары указателем
    expected = []
    for n, marker, sp, total in boundaries:
        for addr in range(FIRST, marker, 2):
            lo, hi = (1, 1) if addr == marker - 2 else (0x74, 0x67)
            expected.extend([('read', addr, 0xBE3E, lo, lo), ('read', addr + 1, 0xBE40, hi, hi)])
        if marker > FIRST:
            expected.extend([('write', marker - 1, 0xBE80, 1, 0x67), ('write', marker - 2, 0xBE82, 1, 0x74)])
        expected.extend([('write', marker, 0xBE85, 0, 1), ('write', marker + 1, 0xBE88, 0, 1)])
        assert total == len(expected)
    assert log == expected and len(log) == 698
    counts = Counter((kind, a) for kind, a, *_ in log)
    by_address = []
    for a in range(FIRST, END):
        i = (a - FIRST) // 2
        reads, writes = counts['read', a], counts['write', a]
        assert (reads, writes) == (24 - i, 2 if i < 24 else 1)
        by_address.append(dict(address=a, disk_offset=offset + a - 0x6000, reads=reads, writes=writes,
                               final_value=(0x74, 0x67)[a & 1] if i < 24 else 1))
    result.update(passed=True, script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  original_disk_sha256=disk_hash, original_slot=4, physical_bank=0,
                  original_bytes_sha256=sha256(station[FIRST - 0x6000:END - 0x6000]).hexdigest(),
                  first_remaining_file_offset=END - 0x6000, final_list_count=LAST, marker=END - 2,
                  read_extent=[FIRST, END - 2], written_extent=[FIRST, END],
                  combined_written_extent=[PREVIOUS, END], combined_bytes=END - PREVIOUS,
                  combined_bytes_sha256=sha256(station[PREVIOUS - 0x6000:END - 0x6000]).hexdigest(),
                  new_bytes=END - FIRST, written_bytes=END - FIRST, observed_until=65536,
                  accesses_by_address=by_address, checkpoints=boundaries,
                  reads=600, writes=98, trace_sha256=sha256(json.dumps(log).encode()).hexdigest(),
                  opening_sha256=sha256(Path(opening.__file__).read_bytes()).hexdigest(),
                  assembly_executed=False, native_execution=False, maximum_list_length_proved=False)
    return result


if __name__ == '__main__':
    report = verify()
    (ROOT / 'Tools/Disasm/Reports/StationSuffixDrawListVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(report['final_list_count'], report['written_extent'], report['reads'], report['writes'])
