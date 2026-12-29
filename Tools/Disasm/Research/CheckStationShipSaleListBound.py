"""граница списка для достигнутого пути подтверждения продажи корабля.

документация: ../../../Docs/UnclassifiedRanges.md#граница-списка-при-подтверждении-продажи
статическая сверка оригинала и повторное исполнение трёх ветвей на модели Z80.
"""

import json
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPORTS = HERE.parent / 'Reports'
DISK = HERE.parent / 'Disk'
HEAD = 0xF3DE
BASE = 0x6000
START = 0xF4BA
FIRST = 0xFA58


def digest(data):
    return sha256(data).hexdigest()


def report(name):
    return json.loads((REPORTS / (name + '.json')).read_bytes())


def original():
    # смещение и размер берём из самой записи TR-DOS, включая число выделенных секторов
    disk = (DISK / 'original.trd').read_bytes()
    manifest = json.loads((DISK / 'Manifest.json').read_bytes())
    assert len(disk) == manifest['size'] == 655360
    assert digest(disk) == manifest['sha256'] == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    entry = disk[4 * 16:5 * 16]
    assert entry[:9] == b'STATIONFC' and entry[9:14] == bytes.fromhex('0060 00a0 a0')
    offset = (entry[15] * 16 + entry[14]) * 256
    slot = next(s for s in manifest['entries'] if s['slot'] == 4)
    assert slot['offset'] == offset == 0x14E00
    payload = disk[offset:offset + entry[13] * 256]
    assert len(payload) == slot['length'] == 0xA000
    assert digest(payload) == slot['sectors_sha256'] == slot['payload_sha256']
    assert payload == (HERE.parents[2] / (slot['path'] + '.bin')).read_bytes()
    assert payload == (HERE.parents[2] / (slot['path'] + '.sectors.bin')).read_bytes()
    assert entry == (HERE.parents[2] / (slot['path'] + '.header.bin')).read_bytes()
    return digest(disk), offset, payload


def instructions(payload):
    # для перенесённого кода смещение в STATIONF не равно PC минус #6000
    regions = {r['name']: r for r in report('ControlFlow') if r['name'] in ('Station', 'StationBoot')}
    indexed = {}
    for name, region in regions.items():
        indexed[name] = {i['address']: i for i in region['instructions']}
        for inst in indexed[name].values():
            offset = inst['offset']
            raw = bytes.fromhex(inst['hex'])
            assert inst['slot'] == 4 and payload[offset:offset + len(raw)] == raw

    def code(pc, expected, region='Station'):
        # обе границы фрагмента обязаны совпасть с границами инструкций
        wanted = bytes.fromhex(expected)
        start = indexed[region][pc]['offset']
        actual = bytearray()
        while len(actual) < len(wanted):
            ins = indexed[region][pc + len(actual)]
            assert ins['offset'] == start + len(actual)
            actual.extend(bytes.fromhex(ins['hex']))
        assert actual == wanted, (hex(pc), actual.hex())
        return start

    return indexed['Station'], code


def possible_keys(payload, flow, code):
    # загрузчик патчит два байта LD HL,nn индексом записи до маркера #80
    assert code(0x4257, 'dd21fdf0 0e00 111000 dd7e00 fe80 2811 dd6e0c dd660d 23 71 23 3600 0c dd19 c36042',
                'StationBoot') == 0x570
    mem = bytes(BASE) + payload
    records = {}
    for addr in range(0xF0FD, HEAD, 16):
        if mem[addr] == 0x80:
            break
        records[len(records)] = mem[addr:addr + 16]
    assert len(records) == 46 and addr == HEAD - 1 and mem[addr] == 0x80
    wrappers = [int.from_bytes(r[12:14], 'little') for r in records.values()]
    assert len(set(wrappers)) == len(records)
    for wrapper in wrappers:
        code(wrapper, '210000')
        assert wrapper >> 8 != 1
    assert mem[0x9CA6:0x9CA8] == HEAD.to_bytes(2, 'little')
    initial = [wrappers.index(int.from_bytes(mem[p:p + 2], 'little')) for p in range(HEAD, HEAD + 20, 2)]
    assert initial == [0, 2, 3, 4, 5, 6, 7, 8, 9, 45]
    assert mem[HEAD + 20:HEAD + 22] == b'\x01\x01' and not any(mem[HEAD + 22:])

    # исходные слова в списке и прямые добавления через RestoreItemBounds
    code(0xCBA9, 'af 32829a 23 5e 23 56 2b 2b cd38be')
    sources = []
    calls = []
    for addr, inst in sorted(flow.items()):
        if re.fullmatch(r'(?:CALL|JP|JR) (?:[A-Z]+,)?#A6EE', inst['operation']):
            calls.append(addr)
        if re.fullmatch(r'(?:CALL|JP|JR) (?:[A-Z]+,)?#CBA9', inst['operation']):
            word = bytes.fromhex(flow[addr - 3]['hex'])[1:]
            code(addr - 3, '21' + word.hex() + ('cd' if inst['operation'].startswith('CALL') else 'c3') + 'a9cb')
            wrapper = int.from_bytes(word, 'little')
            sources.append(dict(call_site=addr, wrapper=wrapper, bound_index=wrappers.index(wrapper)))
    assert sources == report('StationCombinedDrawTailVerification')['literal_bounds_restore_sources']
    assert wrappers[1] == 0xA6EE and calls == [0x9AC5]
    code(0x9AC5, 'cdeea6')
    universe = set(initial) | {src['bound_index'] for src in sources}
    assert len(sources) == 35 and universe == set(range(46)) - {1}

    # исключение выбранной записи и закрытие всей группы до обработки события
    code(0x9DDC, '22319e e5 d5 cd1f9e d1 e1 3a829a b7 281e')
    code(0x9E1F, '2aa69c 23 46 05 c8 04 2b 4e 03 0a 03 5f 0a 57 e5 21f0ff af ed52 2808 '
                 '6b 62 cdeb9e 7e e6e0 fe20 e1 23 23 c2229e cd73c8 c31f9e')
    code(0x9EEB, '3e04 c5 29 29 29 29 0efd 81 4f 3ef0 ce00 47 09 b7 c1 c9')
    code(0xC873, 'cd1ccb c8 af 32829a c9')
    code(0xCB1C, 'dde5 e5 d5 c5 dd2aa69c dd6e00 dd7e01 3d 281e 3c 67 23 7e 23 66 6f dd23 dd23 '
                 'b7 ed52 20e7 dde5 d1 62 6b 1b 1b 018000 edb0 af 3c c1 d1 e1 dde1 c9')
    group = {n for n, r in records.items() if r[4] & 0xE0 == 0x20}
    assert group == {10, 40, 43, 44}
    # удаление хотя бы одного элемента сбрасывает #9A82, JR Z исключает передачу в #6774
    assert 25 not in group
    code(0x9DEC, 'af cded9e e5 dde1 23 23 23 23 7e 3220ca 23 23 7e 23 66 6f 23 23 23 f1 3d 323998 e9')
    assert int.from_bytes(records[25][6:8], 'little') + 3 == 0x6774
    assert int.from_bytes(records[30][6:8], 'little') + 3 == 0x79C0
    return wrappers, universe, group


def after_sale(code, observed, wrappers, universe, group):
    # запись 30 передаёт #79C7 через операнд #CCA4 в вызов #9E8A при активации
    code(0x79C0, '21c779 cd21cc c9')
    code(0xCC21, '22a4cc cb7f 2059 b7 cc7cc8 d8 a7 2051')
    code(0xCC81, 'cd38be cd979e 2016 21589a 228b9e cd779e 3eff 32789e ed537e9e 76 cda59e '
                 '3a3998 17 210000 228b9e c9')
    # при первом поиске присутствует ключ 30, повторные вызовы при нуле в #9E78 ничего не меняют
    code(0x9E77, '3e00 a7 c8 d5 e5 110000 cd38be cda59e af 32789e cd589a 21589a 228b9e e1 d1 37 c9')
    code(0x9EA5, 'e5 c5 d5 eb cdeb9e 7e cb67 200f ee01 77 cdc363 e1 e5 76 cddfc2 cdd863 d1 c1 e1 c9')
    # для выбранной строки #67D7=0 выход по #FF не выполняется
    code(0x79C7, '3ad767 3c c8 3e14 cd9663 3ad767 3246e1 3e10 cd9663 3e00 b7 0e01 2801 0c '
                 '3a0669 b7 79 2802 c602 323a98')
    # путь #79F5 через LANG, в сохранённом опыте к остатку списка добавлено только уведомление 10
    assert code(0x79F0, '3e16 cd9663 cd00c0 3e10 cd9663 cd9fa4 cd357f cd96a4') == 0x1C9C
    assert code(0x7A06, 'ed5be167 cd73c8 cd8067 af 32789e c9') == 0x1CB2
    assert code(0x6780, '21589a 22899a ed5b167a cd73c8 ed5b7868 cd73c8 ed5b4669 cd73c8 '
                 'ed5b567a cd73c8 ed5b837a c373c8') == 0xA2C
    # адреса слов индексов указаны внутри обёрток, каждое удаление затрагивает один экземпляр
    removed = [wrappers.index(addr - 1) for addr in (0x67E1, 0x7A16, 0x6878, 0x6946, 0x7A56, 0x7A83)]
    assert removed == [25, 30, 26, 27, 28, 29]
    allowed = universe - group
    initial = observed['initial_keys']
    assert len(initial) == len(set(initial)) == len(allowed) == 41 and set(initial) == allowed
    assert allowed.isdisjoint(group) and 30 in initial and initial[-1] == 30
    # даже отсутствие одного из закрываемых окон не увеличивает мощность множества после удаления
    remaining = (allowed - set(removed)) | {10}
    order = [k for k in initial if k not in removed] + [10]
    assert order == observed['keys_after_callback'] and len(order) == len(remaining) == 36
    assert set(order) == remaining and 25 not in remaining
    return removed, remaining


def repaint_stack(code, observed):
    # найденный ключ переносится через LDIR, отсутствующий добавляет указатель без сдвига
    code(0xBE38, 'd5 c5 e5 2aa69c 4e 23 46 05 283b 04 23 03 0a bb c23ebe 03 0a ba c23ebe '
                 '0b 0b e5 d5 c5 54 5d 1b 1b 018000 edb0 c1 d1 e1 2b 2b af 23 5e 23 3c 1d '
                 'c266be 3d 3601 23 3601 2b 2b 70 2b 71 60 69 c1 c1 d1 c9 '
                 'c1 70 2b 71 23 23 3601 23 3601 60 69 c1 d1 af 3c c9')
    code(0x9AE4, 'cdba9d c3819a')
    assert code(0x6774, 'cdebcb d8') == 0xA20
    code(0xCBEB, '08 3e37 3217cc 08 cb7f 37 c0 b7 dde5 d5 f5 cd779e cd38be ca19cc 110ccc d5 e5 c39fa4')
    # каждая рамка содержит IX, DE, AF, адрес #CC0C и повторно переданный HL
    code(0xA49F, 'e5 d5 c5 3e01 32169b 3e17 cd9f63 210040 1100c0 01001b' + 'eda0' * 256)
    code(0xA6B5, 'eab5a4 cdc363 c1 d1 e1 3e18 cd9f63 c9')
    code(0x63C3, 'dde5 f5 e5 d5 c5 3e01 32169b cd4765')
    code(0x6547, '3e00 a7 c0')
    # #9AE4 и #6774 оставили слова возврата, затем в стек добавлены пять слов рамки
    step = 2 * (3 + 2)
    first = 0x5FFF - 2 * 2 - step
    # RET снимка снимает HL, следующий CALL #CBEB тут же занимает то же слово
    # до RET NZ по #654A остаются три PUSH снимка, CALL #63C3, пять PUSH и CALL #6547
    depth = 2 * (3 + 1 + 5 + 1)
    frames = (first - depth - 0x4000) // step + 2
    last = first - step * (frames - 1)
    assert last + step - depth == 0x4007 and last - depth == 0x3FFD
    # ПЗУ модели возвращает #4299 вместо адреса продолжения после CALL #6547
    rom = (HERE / 'vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    assert len(rom) == 0x4000 and observed['final_page'] == 0x17
    assert int.from_bytes(rom[last-depth:last-depth+2], 'little') == observed['final_PC'] == 0x4299
    assert observed['final_SP'] == last - depth + 2 == 0x3FFF
    assert observed['repaint'] == dict(entries_by_PC={pc: frames for pc in ('6774', 'CBFE', 'BE7F', 'A49F')},
                                     first_key=25, repeated_key=0xCC0C, key_at_handler=0xCBEB,
                                     first_SP=first, last_SP=last, bytes_per_recursion=step, all_frames_verified=True)
    return first, step, depth, frames, digest(rom)


def verify_steps(payload, offset, observed, remaining, first, step, depth, frames):
    # адрес обработчика вместо обёртки содержит CALL #CBEB, его операнд не совпадает с DE=#CC0C
    keys = list(remaining)
    accesses = Counter()
    log = []
    checkpoints = []
    for k in range(frames):
        target = 25 if k == 0 else 0xCC0C
        assert target not in keys
        keys.append(0xCBEB)
        marker = HEAD + 2 * len(keys)
        sp = first - step * k
        assert (sp - depth < 0x4000) == (k == frames - 1)
        # поиск читает прежний ограничитель, заменяет его адресом обработчика и пишет следующий
        for addr in range(START, marker, 2):
            for byte in (addr, addr + 1):
                assert accesses['write', byte] > 0
                accesses['read', byte] += 1
                if byte >= FIRST:
                    val = 1 if addr == marker - 2 else (0x74, 0x67)[byte & 1]
                    log.append(('read', byte, (0xBE3E, 0xBE40)[byte & 1], val, val))
        for byte, pc, old, new in ((marker - 1, 0xBE80, 1, 0x67), (marker - 2, 0xBE82, 1, 0x74),
                                   (marker, 0xBE85, 0, 1), (marker + 1, 0xBE88, 0, 1)):
            if byte >= START:
                assert accesses['write', byte] == old
                accesses['write', byte] += 1
            if byte >= FIRST:
                log.append(('write', byte, pc, old, new))
        if marker >= FIRST:
            checkpoints.append([len(keys), marker, sp, len(log)])
    end = marker + 2
    assert len(keys) == observed['final_list_count'] == 853 and marker == observed['marker'] == 0xFA88
    assert checkpoints == observed['checkpoints'] and len(checkpoints) == 25
    assert digest(json.dumps(log).encode()) == observed['trace_sha256']
    assert observed['read_extent'] == [FIRST, marker] and observed['written_extent'] == [FIRST, end]
    assert observed['observed_until'] == 65536 and observed['first_remaining_file_offset'] == end - BASE
    assert observed['combined_written_extent'] == [0xF4DE, end]
    # сверка каждого байта и всех трёх физических отрезков с сохранённой моделью
    for a in range(START, end):
        assert accesses['read', a] == len(keys) - (a - HEAD) // 2
        assert accesses['write', a] == (2 if a < marker else 1)
    assert observed['accesses_by_address'] == [
        dict(address=a, disk_offset=offset + a - BASE, reads=accesses['read', a], writes=accesses['write', a],
             final_value=(0x74, 0x67)[a & 1] if a < marker else 1) for a in range(FIRST, end)]
    sums = []
    for start, stop in ((START, 0xF4DC), (0xF4DC, 0xF4DE), (0xF4DE, end)):
        sums.append(dict(start=start, end_exclusive=stop, file_offset=start - BASE,
                         original_disk_offset=offset + start - BASE, bytes=stop - start,
                         original_sha256=digest(payload[start - BASE:stop - BASE]),
                         first_marker_at_length=(start - HEAD) // 2, original_zeros_read=False,
                         reads=sum(accesses['read', a] for a in range(start, stop)),
                         writes=sum(accesses['write', a] for a in range(start, stop)),
                         first_write_pair=[0xBE85, 0xBE88]))
    assert observed['draw_list_spans'] == sums
    return end, len(log), len(checkpoints)


def follow_screen_return(cpu, selected, entry, end):
    """Продолжение от RET NZ в #654A, без замены кадров, момента прерывания или содержимого ПЗУ."""
    from skoolkit.simutils import B, C, F, PC, SP
    from CheckBootBankFileReads import watch_addresses
    m, r = cpu.memory, cpu.registers
    original = tuple(cpu.opcodes)
    rom = bytes(m[:0x4000])
    assert rom == (HERE / 'vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    assert (r[PC], r[SP], m.o7ffd) == (0x4299, 0x3FFF, 0x17)
    # Десять байтов между соседними сохранениями IX включают адрес продолжения первого CALL.
    frame = bytes.fromhex('8E CC') + (entry + 3).to_bytes(2, 'little') + bytes.fromhex('0C CC 0C 18 0C CC')
    assert bytes(m[0x4299:0x479B]) == frame*128 + frame[:2]
    assert bytes(m[0x4C8E:0x4C91]) == bytes(m[0xCC8E:0xCC91]) == bytes.fromhex('CC 8E CC')
    assert bytes(m[0x7E1F:0x7E24]) == bytes.fromhex('32 06 69 3E 01')
    assert r[C] == 0
    repeats, irq_stack, handler, limit = {
        25: (152, 0x3ECB, 0x1028, 0x11DC),
        26: (2933, 0x2911, 0x23E5, 0x11DC),
        27: (123, 0x3F05, 0x7E20, 0x2078),
    }[selected]
    assert 0x3FFD-2*repeats-2 == irq_stack
    assert int.from_bytes(rom[irq_stack:irq_stack+2], 'little') == handler
    count = Counter()
    first = []
    roll = sha256()
    destinations = []
    last = None
    # Каждая команда выполняется исходным ядром. Храним точные места входа и выхода ISR.
    def instrument(op):
        def trace():
            nonlocal last
            pc, sp, page = r[PC], r[SP], m.o7ffd
            i = count['steps']
            assert i < 160000
            if i < 768:
                j, k = divmod(i, 6)
                # Первый заход начинается с SavedIX, затем оба его байта выбираются как адрес CALL.
                offsets = (0, 1, 4, 5, 8, 9) if j == 0 else (2, 3, 4, 5, 8, 9)
                assert pc == 0x4299 + j*10 + offsets[k], (i, hex(pc))
                assert sp == 0x3FFF and page == 0x17
                if i == 1 or k in (3, 5):
                    assert bool(r[F] & 64) == (i == 767)
                if k == 5:
                    assert r[C] == (2*j+2)&255
            elif i < 768+repeats:
                assert pc == 0xCC8E and sp == 0x3FFD-2*(i-768) and page == 0x17
                assert r[F] & 64
            elif i == 768+repeats:
                assert (pc, sp, page) == (0x8181, irq_stack, 0x17)
            if 0x3D00 <= pc < 0x3E00:
                count['disk_rom_window'] += 1
            if pc == 0x8181:
                count['IRQ'] += 1
                if len(first) < 2:
                    first.append([i, sp, m[sp]+256*m[(sp+1)&65535]])
            if pc == 0x9C10:
                destinations.append(m[pc+1]+256*m[pc+2])
            if last == 0x9C10:
                assert pc == destinations[-1]
            if pc in (0x7E20, 0x7E22, 0x7E35, 0x7E38, 0x9EED, 0x0000, 0x11CB, 0xFFFE):
                count[f'{pc:04X}'] += 1
            if pc == 0x7E20:
                assert sp == 0x3F07 and page == 0x17
            if last == 0x7E20:
                assert pc == 0x7E22 and r[B] == 0x69
            if pc == 0x7E35:
                assert sp == 0x3F07
            if last == 0x7E35:
                # Последний CALL прерывается до первого PUSH BC, механический адрес возврата в ПЗУ.
                assert (pc, sp) in ((0x9EED, 0x3F05), (0x8181, 0x3F03)), (i, pc, sp)
            count['steps'] += 1
            roll.update(bytes((pc & 255, pc >> 8, sp & 255, sp >> 8, page)))
            last = pc
            op()
        return trace

    with watch_addresses(cpu, range(end, 65536), 0) as accesses:
        try:
            cpu.opcodes[:] = [instrument(op) for op in original]
            cpu.run(start=0x4299, stop=limit, interrupts=True)
        finally:
            cpu.opcodes[:] = original
    assert destinations[0] == handler and not accesses
    assert not count['disk_rom_window'] and m.o7ffd == 0x17, (count, m.o7ffd)
    if selected == 27:
        assert destinations == [0x7E20, 0x2078] and count['7E38'] == 0
        assert count['7E20'] == count['7E22'] == count['7E35'] == 280, count
        assert count['9EED'] == 279 and first[1][1:] == [0x3F03, 0x2078], (first, count)
    else:
        assert count['11CB'] == 1
    return dict(frame=frame.hex(), first_screen_pc=0x4299, taken_call=0x4798, self_call=0xCC8E,
                self_calls_before_IM2=repeats, first_interrupts=first, resumed_by_ISR=destinations,
                stop=limit, final_SP=r[SP], counts=dict(count), trace_sha256=roll.hexdigest(),
                remaining_tail_accesses=len(accesses), tail_bank=0, from_address=end,
                full_continuation_after_ROM_entry_proved=False)


def check_sale_panels(code, flow, payload, observed, frames, first, step, end):
    # заголовки таблицы кнопок и тела удаляемых обработчиков берём из той же записи STATIONF
    import CheckStationSuffixDrawList as route
    from copy import deepcopy
    from skoolkit.simutils import A, D, E, H, L, PC, SP

    def word(data, index):
        return data[index] + 256 * data[index + 1]

    entries = {i: word(payload, 0xF103 - BASE + 16 * i) + 3 for i in range(46)}
    via_repaint = [i for i, addr in entries.items() if flow.get(addr, {}).get('operation')
                   in ('CALL #CBE0', 'CALL #CBE2', 'CALL #CBEB')]
    assert len(via_repaint) == 21 and set(via_repaint).intersection(range(25, 31)) == {25, 26, 27}
    assert [entries[k] for k in range(25, 28)] == [0x6774, 0x683A, 0x6916]
    code(0x683A, 'cde0cb')
    code(0x6916, 'cdebcb')
    code(0xCBE0, 'cbbf 08 3ea7 3217cc 08 1807')
    profiles = []
    # контрольный порядок всех обращений от #FA58 до конца физического банка
    expected = [(kind, addr, pc) for kind, addr, pc, _, _ in route.expected_scan() if addr >= FIRST]
    assert len(expected) == 698

    def observe(cpu, mouse, rom, follow):
        # запуск через исходную загрузку и новости, затем открытие тех же 41 окна
        follow()
        m, r = cpu.memory, cpu.registers
        original_read = mouse.read_port
        drag = None
        samples = 0

        def read_port(registers, port, offset=0):
            nonlocal samples
            if port == 0xFADF and registers[PC] >= 0x4000:
                samples += 1
                if drag and samples > drag[0]:
                    mouse.y = drag[1]
                    if samples > drag[0] + 1:
                        mouse.buttons = route.IDLE
            return original_read(registers, port, offset)

        mouse.read_port = read_port
        cpu.set_tracer(mouse)

        def frame(x, y, buttons, motion=None):
            nonlocal samples, drag
            samples, drag = 0, motion
            mouse.x, mouse.y, mouse.buttons = x, y, buttons
            mouse.button_samples, mouse.release_after_samples = [], None
            cpu.run(0x9A81, 0x9A81, interrupts=True)
            assert (r[PC], r[SP], m.o7ffd) == (0x9A81, 0x5FFF, 0x10)
            if motion:
                assert samples == motion[0] + 2

        def items():
            values = []
            for i in range(47):
                wrapper = word(m, HEAD + 2 * i)
                if wrapper == 0x0101:
                    return values
                values.append(word(m, wrapper + 1))
            raise AssertionError('нет ограничителя списка')

        for x, y, sequence in route.INPUT[:-1]:
            if len(sequence) == 2:
                frame(x, y, route.IDLE)
                frame(x, y, route.IDLE)
                frame(x, y, route.LEFT, sequence)
                frame(x, sequence[1], route.IDLE)
            else:
                for buttons in sequence:
                    frame(x, y, buttons)
        assert items() == observed['initial_keys']
        assert (m[0x9E78], word(m, 0x9E7E), word(m, 0x9E8B), m[0x67D7]) == (255, 30, 0x79C7, 0)
        # сохраняем все восемь банков, регистры с тактами и модель портов перед сдвигом мыши
        banks = [bank[:] for bank in m.banks]
        registers = r[:]
        ports = {k: deepcopy(v) for k, v in vars(mouse).items() if k not in ('read_port', 'memory')}
        for selected, x in ((25, 0x12), (26, 0x66), (27, 0x32)):
            for bank, before in zip(m.banks, banks):
                bank[:] = before
            m.out7ffd(0x10)
            r[:] = registers
            for k, value in ports.items():
                setattr(mouse, k, deepcopy(value))
            cpu.set_tracer(mouse)
            assert items() == observed['initial_keys']
            entry = entries[selected]
            operand = word(m, entry + 1)
            assert operand == (0xCBE0 if selected == 26 else 0xCBEB)
            buttons = [route.LEFT] if selected == 26 else [route.LEFT] * 3 + [0xFC]
            counts = Counter()
            selectors = []
            original = tuple(cpu.opcodes)
            previous = None
            used_steps = 0

            def instrument(operation):
                def trace():
                    nonlocal previous, used_steps
                    pc, sp = r[PC], r[SP]
                    used_steps += 1
                    assert used_steps <= 14000000
                    if pc == 0x4299 and sp == 0x3FFF:
                        assert previous == 0x654A and m.o7ffd == 0x17
                        raise route.ScreenReturn
                    previous = pc
                    if pc == entry and m.o7ffd & 7 == 0:
                        if not counts['search']:
                            selectors.append(r[A])
                            assert r[D] * 256 + r[E] == selected
                            assert m[0x6307:0x6309] == [2 * x, 28]
                        else:
                            counts['repeat'] += 1
                            assert r[D] * 256 + r[E] == 0xCC0C and r[A] == 0x18
                    elif pc == 0x79C7:
                        counts['callback'] += 1
                        assert m[0x67D7] == 0
                    elif pc == 0xCBFE and m.o7ffd & 7 == 0:
                        k = counts['search']
                        if k == 0:
                            assert items() == observed['keys_after_callback']
                        assert r[H] * 256 + r[L] == entry
                        assert r[D] * 256 + r[E] == (selected if k == 0 else 0xCC0C)
                        assert sp == first - k * step + 4
                        assert word(m, entry + 1) == operand and operand != 0xCC0C
                        assert m[0xCC17] == (0xA7 if selected == 26 else 0x37)
                        counts['search'] += 1
                    elif pc == 0xBE7F and counts['search'] and m.o7ffd & 7 == 0:
                        assert word(m, sp) == entry
                        counts['append'] += 1
                    elif pc == 0xA49F and counts['search']:
                        k = counts['stack']
                        assert sp == first - k * step and m.o7ffd in (0x10, 0x18)
                        assert word(m, sp) == entry and word(m, sp + 2) == 0xCC0C
                        assert word(m, sp + 10) == entry + 3
                        a = HEAD - 0xC000 + 2 * (len(observed['keys_after_callback']) + k)
                        assert word(m.banks[0], a) == entry and word(m.banks[0], a + 2) == 0x0101
                        counts['stack'] += 1
                    elif pc == 0x9AEA:
                        counts['interrupts'] += 1
                    operation()
                return trace

            # Последняя копия трёх байтов из видимого экрана в банк 7.
            pages = dict.fromkeys(range(FIRST, 0x10000), 0)
            pages.update(dict.fromkeys(range(0xCC8E, 0xCC91), 7))
            with route.watch_addresses(cpu, pages, pages) as events:
                try:
                    for i, operation in enumerate(original):
                        cpu.opcodes[i] = instrument(operation)
                    for n, mask in enumerate(buttons):
                        frame(x, 0xD8, mask)
                except route.ScreenReturn:
                    assert n == len(buttons) - 1
                else:
                    raise AssertionError('не достигнут выход в экранный код')
                finally:
                    cpu.opcodes[:] = original
                accesses = [e for e in events if e[1] >= FIRST]
                assert accesses == expected
                video = [e for e in events if e[1] < FIRST and e[0] == 'write']
                assert video[-3:] == [('write', 0xCC8E+i, 0xA5D1+2*i) for i in range(3)], video[-3:]
            assert counts['callback'] == 1 and counts['repeat'] == frames - 1
            assert counts['search'] == counts['append'] == counts['stack'] == frames
            assert selectors == ([0x81] if selected == 26 else [0x81] * 3 + [2]), selectors
            start = HEAD + 2 * len(observed['keys_after_callback'])
            tail = m.banks[0]
            assert bytes(tail[start - 0xC000:end - 0xC000]) == entry.to_bytes(2, 'little') * frames + b'\1\1'
            assert not any(tail[end - 0xC000:])
            profiles.append(dict(index=selected, handler=entry, handler_operand=operand, pointer=[x * 2, 28],
                                 mouse_ports=[x, 0xD8], buttons=buttons, selectors=selectors,
                                 entries=dict(counts), last_marker=end - 2, accesses_from_FA58=len(accesses),
                                 final_PC=r[PC], final_SP=r[SP], remaining_tail_accesses=0,
                                 copy_to_page7=video[-3:], screen_path=follow_screen_return(cpu, selected, entry, end)))
        raise route.ScreenReturn

    try:
        route.opening.check(first_press_chord=True, activation_key=2, mouse_observer=observe)
    except route.ScreenReturn:
        assert len(profiles) == 3
    else:
        raise AssertionError('не завершён ввод на трёх панелях')
    return profiles


def main():
    if not __debug__:
        raise RuntimeError('нужен запуск с включёнными assert')
    disk_sha, offset, payload = original()
    observed = report('StationSuffixDrawListVerification')
    assert observed['passed'] and observed['original_disk_sha256'] == disk_sha
    assert observed['physical_bank'] == 0 and observed['original_slot'] == 4
    assert observed['script_sha256'] == digest((HERE / 'CheckStationSuffixDrawList.py').read_bytes())
    assert observed['opening_sha256'] == digest((HERE / 'CheckMapCallbackMouseOrigin.py').read_bytes())
    flow, code = instructions(payload)
    wrappers, universe, group = possible_keys(payload, flow, code)
    removed, remaining = after_sale(code, observed, wrappers, universe, group)
    first, step, depth, frames, rom_sha = repaint_stack(code, observed)
    end, events, checkpoints = verify_steps(payload, offset, observed, remaining, first, step, depth, frames)
    panels = check_sale_panels(code, flow, payload, observed, frames, first, step, end)
    result = dict(
        passed=True, script_sha256=digest(Path(__file__).read_bytes()), original_disk_sha256=disk_sha,
        original_slot=4, original_file_disk_offset=offset, physical_bank=0, model_rom_sha256=rom_sha,
        reference='StationSuffixDrawListVerification.json', reference_trace_sha256=observed['trace_sha256'],
        conditions=[
            'до обработки события разные штатные обёртки из исходного списка и 35 прямых входов в #CBA9',
            'индексы, флаги группы, адреса процедур и ограничитель сохранены, активная 30 присутствует',
            'ветвь #79C7 удаляет группу продажи, в остатке появляется только уведомление 10',
            'повторяется наблюдённый путь без иных изменений списка или стека, на #654A выполняется RET NZ',
            'граница до первого выхода в экранный код в ПЗУ сохранённого опыта'],
        wrapper_count=len(wrappers), candidate_keys=sorted(universe), event_suppressing_keys=sorted(group),
        max_keys_before_sale=len(universe - group), removed_in_order=removed,
        keys_after_sale=sorted(remaining), max_keys_after_sale=len(remaining),
        first_SP=first, bytes_per_recursion=step, nested_stack_bytes=depth, last_SP=first - (frames - 1) * step,
        return_word_in_rom=first - (frames - 1) * step - depth, final_PC=observed['final_PC'],
        computed_frames=frames, matched_checkpoints=checkpoints, matched_trace_events=events,
        conditional_max_list_count=len(remaining) + frames, marker=end - 2, first_unreached_address=end,
        first_unreached_file_offset=end - BASE, first_unreached_disk_offset=offset + end - BASE,
        remaining_bytes=65536 - end, global_upper_bound_proved=False,
        panel_profiles=panels, reached_keys=[p['index'] for p in panels],
        selection_by_mouse_ports=True, assembly_executed=False, cpu_rerun=True, native_execution=False)
    target = REPORTS / 'StationShipSaleListBoundVerification.json'
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f"{target.name}  {frames} рамок, {result['conditional_max_list_count']} указателей, "
          f"с #{end:04X} остаётся {65536-end} байтов")


if __name__ == '__main__':
    main()
