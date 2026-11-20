"""Настоящий второй подготовитель таблиц и общий печататель строк оснащения."""
import json
import re

from CheckEquipmentRows import Fixture, ROOT, SP, RowsCPU, make_context, put, reference
from CheckEquipmentListAction import prepare
from ProbeShipPreviewCallbacks import PC, payload
from skoolkit.simutils import A, H, L
from CheckPreviewFrame import FrameRefreshTrace
from CheckPreviewCoordinateMultiply import Memory
from skoolkit.simulator import Simulator


BASES = (0x98F6, 0x95D4, 0x9632, 0x9484, 0xF066)


def check_interface_references():
    station = payload(4)
    targets = {0x735F, 0x7386, 0x73D7, 0x73DE, 0x7403}
    # Обе физические точки входа каждой записи FInterfaceItem.
    records = [station[0x90FD + 16 * i:0x910D + 16 * i] for i in range(46)]
    callbacks = [(int.from_bytes(row[6:8], 'little'), int.from_bytes(row[12:14], 'little')) for row in records]
    assert not any(targets.intersection(pair) for pair in callbacks)
    assert callbacks[6] == (0x7DBB, 0x7DE1) and callbacks[38] == (0x7172, 0x7227)
    captions = station[0x8399:].split(b'\n', 10)
    assert records[38][5] == 6 and captions[7].decode('cp866') == 'Оснащение корабля'
    assert captions[8].decode('cp866') == 'Оснащение скиммера'
    flows = json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    references = [(region['name'], insn['address'], insn['operation']) for region in flows for insn in region['instructions']
                  if any(int(word, 16) in targets for word in re.findall(r'#([0-9A-F]{4})\b', insn['operation']))]
    assert references == [('Station', 0x73AA, 'CALL #73D7'), ('Station', 0x73D0, 'CALL #73DE'),
                          ('Station', 0x73D7, 'LD DE,#73DE'), ('Station', 0x73FB, 'CALL #7403')]
    return dict(interface_records=len(records), installed_secondary_entries=0, decoded_literal_references=references)


def check_original_frame_quantity_reads(base):
    station = payload(4)
    fixture = Fixture(base)
    memory, registers = fixture.memory, fixture.sim.registers
    assert bytes(memory[0xF0FD:0xF10D]) == station[0x90FD:0x910D]
    assert bytes(memory[0xF066:0xF100]) == station[0x9066:0x9100]
    frame = None

    def capture_frame(_, pc):
        nonlocal frame
        if pc == 0x73FB:
            frame = ([bytes(bank) for bank in memory.banks], registers.copy())

    fixture.run(0x73DE, capture_frame)
    assert frame is not None and fixture.wakes == 1
    profiles = []
    for slot in (4, *range(11, 17)):
        block = station[0x383B:0x3A3B] if slot == 4 else payload(slot)
        for top in range(14):
            for bank, saved in zip(memory.banks, frame[0], strict=True):
                bank[:] = saved
            registers[:] = frame[1]
            put(memory, 0x983B, block)
            registers[H], registers[L] = 0, top
            reads, decoded = [], []

            def observe(_, pc):
                if pc == 0x729D:
                    address = registers[H] * 256 + registers[L]
                    reads.append((address, memory[address]))
                elif pc == 0x72A7:
                    decoded.append(registers[A])

            fixture.run(0x73FB, observe)
            assert (memory[0xAEB3], memory[0xAEAB], memory[0x73D9]) == (252, 245, 21)
            first = 0x98F6 + top
            expected = list(enumerate(block[first - 0x983B:first - 0x983B + 21], first))
            assert reads == expected
            assert decoded == [value ^ 255 if value & 128 else value for _, value in expected]
            assert bytes(memory[0x983B:0x9A3B]) == block and fixture.wakes == 1
            aliases = [(address, value, quantity) for (address, value), quantity in zip(reads, decoded, strict=True)
                       if address in (0x9904, 0x9905, 0x9907, 0x9909)]
            assert len(aliases) == 4
            profiles.append(dict(slot=slot, top_row=top, first_quantity=first,
                                 last_quantity=reads[-1][0], quantity_reads=len(reads), aliases=aliases))
    return dict(frame_entry=0x73DE, render_rows_entry=0x73FB, quantity_read_pc=0x729D, decoded_quantity_pc=0x72A7,
                original_item=0, width=252, height=245, names_replaced=False, irqs_in_row_profiles=0,
                runtime_caller_proved=False, cases=profiles)


def check_secondary_pointer_gate(base):
    # Проверка реального поиска без запуска рисователя, совпадение завершает модель на его границе.
    flows = json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    rows = [insn for region in flows if region['name'] == 'Station' for insn in region['instructions']]
    prefixes = [dict(address=insn['address'], hex=bytes.fromhex(insn['hex'])[
        :2 if bytes.fromhex(insn['hex'])[0] in (0xCB, 0xDD, 0xED, 0xFD) else 1].hex()) for insn in rows]
    own = [insn for insn in rows if 0x73D7 <= insn['address'] < 0x73DE]
    station = payload(4)
    for insn in own:
        data = bytes.fromhex(insn['hex'])
        assert station[insn['offset']:insn['offset'] + len(data)] == data
    assert len(own) == 3
    counts = dict(found=0, absent=0, sentinel_target=0)
    seeds = set()
    costs = set()
    for target in (0x73DE, 0xFFFF, 0x0100, 0x0000, 0x7420):
        profiles = ((), (target,), (target ^ 0x0200, target),
                    (target ^ 1, target), (target ^ 0x0200, target ^ 1))
        for pointers in profiles:
            for variant in range(16):
                f = prepare(base)
                m, r = f.memory, f.sim.registers
                put(m, 0x73D8, target.to_bytes(2, 'little'))
                put(m, 0xF3DE, b''.join(word.to_bytes(2, 'little') for word in pointers) + b'\x01\x01')
                r[6:8] = [0x13, 0x57]
                r[1] = (variant * 17) & 255
                seed = ((counts['found'] + counts['absent']) * 73 + 19) & 255
                r[15] = seed
                seeds.add(seed)
                before = r.copy()
                banks = [bytearray(bank) for bank in m.banks]
                # Расчёт поиска по старшему байту с ограничителем, затем по младшему байту.
                searched = low_compares = 0
                carry = r[1] & 1
                found = False
                for pointer in (*pointers, 0x0101):
                    if pointer >> 8 == 1:
                        break
                    searched += 1
                    carry = int((pointer >> 8) < (target >> 8))
                    if pointer >> 8 != target >> 8:
                        continue
                    low_compares += 1
                    carry = int((pointer & 255) < (target & 255))
                    if pointer == target:
                        found = True
                        break
                total = 3 + 8 * searched + 7 * low_compares + (6 if found else 9)
                trace = FrameRefreshTrace(prefixes, seed)
                r[PC] = 0x73D7
                for _ in range(200):
                    if r[PC] in (0x73DE, 0x3FFF):
                        break
                    trace.before(m, r[PC], r[15])
                    f.sim.run()
                    trace.after(r[15])
                else:
                    raise AssertionError('secondary_pointer_gate_limit')
                trace.finish(r[15])
                assert trace.m1 == total
                costs.add(total)
                expected = before.copy()
                expected[:2] = [0, 0x50] if found else [1, carry]
                expected[4:6] = [target >> 8, target & 255]
                expected[SP] = 0x7FFE if found else 0x8000
                expected[PC] = 0x73DE if found else 0x3FFF
                expected[15] = (seed & 128) | ((seed + total) & 127)
                assert all(r[i] == value for i, value in enumerate(expected) if i != 25)
                # Проверка четырёх физических байтов вызова и сохранённого HL, прочая RAM не меняется.
                banks[5][0x3FFA:0x3FFE] = bytes((0x57, 0x13, 0xDD, 0x73))
                assert [bytes(bank) for bank in m.banks] == [bytes(bank) for bank in banks]
                counts['found' if found else 'absent'] += 1
                counts['sentinel_target'] += int(target >> 8 == 1)
    assert len(seeds) == 256
    return dict(cases=counts['found'] + counts['absent'], paths=counts,
                all_final_registers_except_time=True, initial_R_values=256,
                full_gate_R_verified=True, m1_observed=sorted(costs),
                exact_four_stack_bytes=True, draw_body_executed=False,
                instruction_prefixes_checked=True, mutable_pointer_operand=True)


def check_secondary_panel_frames(base):
    flows = json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    own_rows = [insn for region in flows if region['name'] == 'Station'
                for insn in region['instructions'] if 0x73DE <= insn['address'] < 0x7403]
    station = payload(4)
    for insn in own_rows:
        data = bytes.fromhex(insn['hex'])
        assert station[insn['offset']:insn['offset'] + len(data)] == data
    counts = dict(body=0, header_reject=0, callback=0, real_caption_im2=0)
    costs = dict(frame=set(), callback=set())
    serial = 0
    def prepare_panel(top, page=0x10, rect=(0, 0, 32, 24)):
        f = Fixture(base, page=page)
        m = f.memory
        put(m, 0xF0FD, (*rect, 7, m[0xF102]))
        put(m, 0x737D, top.to_bytes(2, 'little'))
        m[0x73D8] = 0xA5
        if top > 1:
            # Подготовка конечного текста для граничных индексов, штатный CR-поиск не подменяется.
            put(m, 0xF066, bytes((13,)) * 257 + b'A\rB\n')
        nonlocal serial
        r = f.sim.registers
        r[15] = (serial * 73 + 19) & 255
        serial += 1
        trace = FrameRefreshTrace(own_rows, r[15])
        original_step = f.sim.run
        def traced_step(*args, **kwargs):
            own = 0x73DE <= r[PC] < 0x7403
            if own:
                assert not args and not kwargs
                trace.before(m, r[PC], r[15])
            result = original_step(*args, **kwargs)
            if own:
                trace.after(r[15])
            return result
        f.sim.run = traced_step
        return f, trace
    def expected_rows(f, top):
        m = f.memory
        origin = (m[0xAEBB] + 256 * m[0xAEBF], m[0xAEC7] + 256 * m[0xAECB])
        return reference(m, top, m[0xAEB3], m[0xAEAB], origin, bases=BASES, ship_address=0x984A)
    def compare_rows(f, expected):
        r, m = f.sim.registers, f.memory
        for start, words in ((2, expected['main']), (18, expected['alternate'])):
            assert tuple(r[start:start + 6]) == tuple(byte for word in words for byte in (word >> 8, word & 255))
        assert tuple(r[:2]) == expected['counter'] and tuple(r[16:18]) == expected['af']
        assert m[0x73D9] == r[0] and bytes(m[0x4000:0x5B00]) == bytes(expected['screen'])
        assert (m[0x6320], m[0x6321]) == (expected['x'], expected['y'])
        assert r[8:12] == f.initial[8:12] and r[SP] == 0x8000
    # Проверка обеих страниц, отказа заголовков и печати тела после настоящего IM2 рамки.
    for top in (0, 1, 12, 13):
        for page in (0x10, 0x18):
            for rect in ((0, 0, 32, 24), (0, 0, 24, 8), (0, 0, 2, 3)):
                f, trace = prepare_panel(top, page, rect)
                r, m = f.sim.registers, f.memory
                header = []
                body = []
                def observe(_, pc):
                    if pc == 0x73F2:
                        header.append((tuple(r[:8]), bytes(m[0x4000:0x5B00])))
                    if pc == 0x73FB:
                        body.append(expected_rows(f, top))
                f.run(0x73DE, observe)
                assert len(header) == 1
                if body:
                    assert len(body) == 1 and not header[0][0][1] & 1
                    compare_rows(f, body[0])
                    counts['body'] += 1
                else:
                    old, screen = header[0]
                    assert old[1] & 1 and r[:2] == [0, 0x44] and tuple(r[16:18]) == old[:2]
                    assert tuple(r[2:8]) == old[2:8] and m[0x73D9] == 0
                    assert bytes(m[0x4000:0x5B00]) == screen
                    counts['header_reject'] += 1
                expected_m1 = 16 if body else 14
                assert trace.steps == trace.m1 == expected_m1
                costs['frame'].add(expected_m1)
                assert m[0x73D8] == 255 and f.wakes == 1 and m.o7ffd == m[0x6306] == page
                counts['real_caption_im2'] += 1
    # Проверка входа прокрутки, рамка и сброс выбранной строки обходятся.
    for top in range(14):
        f, trace = prepare_panel(top)
        m, r = f.memory, f.sim.registers
        for address, value in ((0xBD26, 0), (0xBD73, 116), (0xBD7E, 134), (0xBD89, 156),
                               (0xBD94, 174), (0x72DD, 8), (0xAEB3, 188), (0xAEAB, 53),
                               (0xAEBB, 3), (0xAEBF, 0), (0xAEC7, 3), (0xAECB, 0)):
            m[address] = value
        r[6:8] = [top >> 8, top & 255]
        expected = expected_rows(f, top)
        f.run(0x73FB)
        compare_rows(f, expected)
        assert trace.steps == trace.m1 == 4 and f.wakes == 0 and m[0x73D8] == 0xA5
        costs['callback'].add(trace.m1)
        counts['callback'] += 1
    # Проверка самостоятельного хвоста, все AF' сопоставлены с независимыми AF без печати и IRQ.
    f = Fixture(base)
    memory = Memory(f.memory[0:65536])
    put(memory, 0x7FFE, (255, 63))
    sim = Simulator(memory)
    trace = FrameRefreshTrace([insn for insn in own_rows if insn['address'] >= 0x73FE], 0)
    for af in range(65536):
        sim.registers[:] = f.initial
        r = sim.registers
        r[:2] = [(af >> 8) ^ 0xA5, (af & 255) ^ 0x5A]
        r[16:18] = [af >> 8, af & 255]
        seed = (af >> 8) ^ (af & 255)
        r[15] = seed
        r[14] = seed ^ 0xA5
        r[26] = seed & 1
        r[27] = seed % 3
        r[PC] = 0x73FE
        wanted = r.copy()
        memory.recording = True
        memory.writes = []
        trace.initial_r = seed
        trace.m1 = trace.steps = 0
        for _ in range(3):
            trace.before(memory, r[PC], r[15])
            sim.run()
            trace.after(r[15])
        trace.finish(r[15])
        assert trace.steps == trace.m1 == 3 and memory.writes == [(0x73D9, af >> 8)]
        wanted[:2] = [af >> 8, af & 255]
        wanted[16:18] = [(af >> 8) ^ 0xA5, (af & 255) ^ 0x5A]
        wanted[SP] = 0x8000
        wanted[PC] = 0x3FFF
        wanted[15] = (seed & 128) | ((seed + 3) & 127)
        assert all(r[i] == value for i, value in enumerate(wanted) if i != 25)
    return dict(cases=24 + 14 + 65536, paths=counts, own_m1={key: sorted(value) for key, value in costs.items()},
                independent_body_bitmap_and_registers=True, whole_caption_bitmap_oracle=False,
                whole_caption_R_verified=False, own_full_instruction_bytes_and_R_checked=True,
                save_row_count_AF_pairs=65536, save_row_count_pairs_not_cartesian=True,
                save_row_count_single_byte_write=True, save_row_count_m1=3)


def main():
    interface = check_interface_references()
    _, _, base = make_context()
    cases = frame_count = original_text_cases = 0
    flows = json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    station_rows = [insn for region in flows if region['name'] == 'Station' for insn in region['instructions']]
    prefixes = [dict(address=insn['address'], hex=bytes.fromhex(insn['hex'])[
        :2 if bytes.fromhex(insn['hex'])[0] in (0xCB, 0xDD, 0xED, 0xFD) else 1].hex()) for insn in station_rows]
    own_rows = {insn['address']: bytes.fromhex(insn['hex']) for insn in station_rows if 0x7403 <= insn['address'] < 0x741E}
    station = payload(4)
    for insn in station_rows:
        if insn['address'] in own_rows:
            data = own_rows[insn['address']]
            assert station[insn['offset']:insn['offset'] + len(data)] == data
    assert len(own_rows) == 13
    row_seeds = set()
    row_costs = set()
    row_paths = dict(ordinary=0, swapped=0)
    for top in (0, 1, *range(2, 14), 0x0100, 0x0101, 0xFFFF):
        for width in (92, 156, 188):
            for height in (24, 29, 48, 192):
                for ship in (0, 1, 3, 6, 255, *((-1,) if (top, width, height) == (0, 188, 192) else ())):
                    special = ship == -1
                    ship = 0 if special else ship
                    origin = (-170, 161) if special else (3, 3)
                    fixture = Fixture(base, cpu_type=RowsCPU)
                    memory = fixture.memory
                    r = fixture.sim.registers
                    r[6:8] = [top >> 8, top & 255]
                    for address, value in (
                        (0xAEB3, width), (0xAEAB, height),
                        (0xAEBB, origin[0] & 255), (0xAEBF, (origin[0] >> 8) & 255), (0xAEC7, origin[1] & 255), (0xAECB, (origin[1] >> 8) & 255),
                        (0xBD26, 0), (0xBD73, 116), (0xBD7E, 134),
                        (0xBD89, 156), (0xBD94, 174), (0x72DD, 8), (0x984A, ship),
                    ):
                        memory[address] = value
                    if top > 1:
                        # Для произвольного индекса принудительно даём конечный CR-поток.
                        put(memory, 0xF066, bytes((13,)) * 257 + b'A\rB\n')
                    else:
                        original_text_cases += 1
                    if top > 13:
                        quantity = (0x98F6 + top) & 65535
                        put(memory, quantity, (1, 128))
                    if special:
                        # Подготовка одного несовпадающего набора типов, только маркер достигает нижней границы.
                        put(memory, 0x98F6, (1, 128))
                        put(memory, 0x95D4, (1, 0))
                        put(memory, 0x9632, (0, 1))
                        put(memory, 0x9484, (1, 2, 3, 4))
                    seed = (cases * 73 + 19) & 255
                    r[15] = seed
                    row_seeds.add(seed)
                    before_registers = r.copy()
                    fixture.sim.refresh = FrameRefreshTrace(prefixes, seed)
                    own_steps = 0
                    expected = reference(memory, top, width, height, origin, bases=BASES, ship_address=0x984A)

                    def observe(_, pc):
                        nonlocal frame_count, own_steps
                        if pc in own_rows:
                            # Проверка полных неизменяемых инструкций подготовителя перед общим кодом.
                            data = own_rows[pc]
                            assert bytes(memory[pc:pc + len(data)]) == data
                            own_steps += 1
                        if pc == 0x726C:
                            sp = r[SP]
                            words = [memory[sp + j] + 256 * memory[sp + j + 1] for j in range(0, 14, 2)]
                            assert sp == 0x7FF2 and words == [
                                top, 0x98F6, 0x9632, 0x9484, ship << 8 | fixture.initial[1],
                                0x95D4, 0x3FFF,
                            ]
                            frame_count += 1

                    fixture.run(0x7403, observe)
                    assert tuple(r[:2]) == expected['af']
                    for start, words in ((2, expected['main']), (18, expected['alternate'])):
                        assert tuple(r[start:start + 6]) == tuple(
                            byte for word in words for byte in (word >> 8, word & 255))
                    assert tuple(r[16:18]) == expected['counter'] and r[SP] == 0x8000
                    assert (memory[0x6320], memory[0x6321]) == (expected['x'], expected['y'])
                    assert bytes(memory[0x4000:0x5B00]) == bytes(expected['screen'])
                    assert memory[0x7306] == ship and not fixture.trace.writes
                    fixture.sim.refresh.finish(r[15])
                    assert own_steps == 13 and fixture.wakes == 0
                    row_costs.add(fixture.sim.refresh.m1)
                    wanted = before_registers.copy()
                    wanted[:2] = expected['af']
                    for start, words in ((2, expected['main']), (18, expected['alternate'])):
                        wanted[start:start + 6] = [byte for word in words for byte in (word >> 8, word & 255)]
                    wanted[16:18] = expected['counter']
                    wanted[SP] = 0x8000
                    wanted[PC] = 0x3FFF
                    wanted[15] = (seed & 128) | ((seed + fixture.sim.refresh.m1) & 127)
                    assert all(r[index] == value for index, value in enumerate(wanted) if index != 25)
                    row_paths['swapped' if expected['swapped'] else 'ordinary'] += 1
                    cases += 1
    assert cases == frame_count == 1021 and original_text_cases == 121
    assert row_paths == dict(ordinary=1020, swapped=1)
    base[6][:len(payload(5))] = list(payload(5))
    paths = dict(scroll=0, absent=0, changed=0, repeated=0, full_event=0, draw=0, gate=0, render_rows=0)

    def panel(row=255, mode=0, index=0):
        fixture = prepare(base, row, mode, index)
        memory = fixture.memory
        put(memory, 0xF0FD, (0, 0, 32, 12, 1, 0))
        put(memory, 0x98F6, (1, 128))
        memory[0xAEAB], memory[0xAEB3] = 24, 188
        put(memory, 0x73D8, (row, 2))
        return fixture

    # Проверка физических границ процедуры и её собственного вклада в R.
    flows = json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    own_rows = [insn for region in flows if region['name'] == 'Station'
                for insn in region['instructions'] if 0x735F <= insn['address'] < 0x7386]
    station = payload(4)
    for insn in own_rows:
        raw = bytes.fromhex(insn['hex'])
        assert station[insn['offset']:insn['offset'] + len(raw)] == raw
    assert len(own_rows) == 14
    # Непосредственный TopRow изменяется штатно, при исполнении сверяются префиксы и opcode.
    prefixes = [dict(address=insn['address'], hex=bytes.fromhex(insn['hex'])[
        :2 if bytes.fromhex(insn['hex'])[0] in (0xCB, 0xDD, 0xED, 0xFD) else 1].hex()) for insn in own_rows]
    scroll_costs = set()
    scroll_seeds = set()
    for row in (0, 1, 255):
        for top in (0, 1, 65535):
            fixture = panel(row)
            memory = fixture.memory
            put(memory, 0x737D, top.to_bytes(2, 'little'))
            r = fixture.sim.registers
            seed = (paths['scroll'] * 73 + 19) & 255
            r[15] = seed
            scroll_seeds.add(seed)
            own_trace = FrameRefreshTrace(prefixes, seed)
            original_step = fixture.sim.run
            def traced_step():
                own = 0x735F <= r[PC] < 0x7386
                if own:
                    own_trace.before(memory, r[PC], r[15])
                result = original_step()
                if own:
                    own_trace.after(r[15])
                return result
            fixture.sim.run = traced_step
            fixture.run(0x735F)
            assert own_trace.steps == 14 and own_trace.m1 == 15
            scroll_costs.add(own_trace.m1)
            assert memory[0x73D8] == 255
            assert memory[0xA265:0xA267] == [0xFB, 0x73] and memory[0xA235:0xA237] == [13, 0]
            assert bytes(memory[0x737D:0x737F]) == top.to_bytes(2, 'little') and memory[0xC6E3] == 24
            paths['scroll'] += 1

    # Проверка собственных инструкций выбора, изменяемые данные лежат вне этого диапазона.
    selection_rows = [insn for region in flows if region['name'] == 'Station'
                      for insn in region['instructions'] if 0x7386 <= insn['address'] < 0x73D7]
    for insn in selection_rows:
        data = bytes.fromhex(insn['hex'])
        assert station[insn['offset']:insn['offset'] + len(data)] == data
    selection_seeds = set()
    selection_costs = dict(absent=set(), changed=set(), before_lang=set(), full_event=set())
    def trace_selection(fixture):
        r = fixture.sim.registers
        seed = (sum(paths.values()) * 73 + 19) & 255
        r[15] = seed
        selection_seeds.add(seed)
        trace = FrameRefreshTrace(selection_rows, seed)
        original_step = fixture.sim.run
        def traced_step():
            own = 0x7386 <= r[PC] < 0x73D7
            if own:
                trace.before(fixture.memory, r[PC], r[15])
            result = original_step()
            if own:
                trace.after(r[15])
            return result
        fixture.sim.run = traced_step
        return trace

    # Проверка отказа FF, Carry сохраняется, RAM и все регистры кроме AF, R и времени неизменны.
    for flags in range(256):
        fixture = panel()
        trace = trace_selection(fixture)
        r = fixture.sim.registers
        r[1] = flags
        r[15] = flags
        before_registers = r.copy()
        before = [bytes(bank) for bank in fixture.memory.banks]
        fixture.run(0x7386)
        expected = before_registers.copy()
        expected[:2] = [0, 0x50 | (flags & 1)]
        expected[SP] = (before_registers[SP] + 2) & 65535
        expected[PC] = 0x3FFF
        expected[15] = (flags & 0x80) | ((flags + 3) & 0x7F)
        assert all(r[index] == value for index, value in enumerate(expected) if index != 25)
        assert trace.steps == trace.m1 == 3
        selection_costs['absent'].add(trace.m1)
        assert not fixture.trace.writes
        assert [bytes(bank) for bank in fixture.memory.banks] == before
        paths['absent'] += 1

    for row, top in ((0, 0), (1, 3), (254, 33)):
        fixture = panel(row, index=255)
        memory = fixture.memory
        memory[0x737D] = top
        calls = []

        def observe(_, pc):
            if pc in (0xA49F, 0x6AAF, 0x73D7, 0x73DE, 0xA496):
                calls.append(pc)

        trace = trace_selection(fixture)
        fixture.run(0x7386, observe)
        assert trace.steps == trace.m1 == 21
        selection_costs['changed'].add(trace.m1)
        assert calls == [0xA49F, 0x6AAF, 0x73D7, 0xA496]
        assert memory[0x6ACC] == (row + top + 30) & 255
        assert memory[0x6AA4:0x6AA6] == [0, 0] and memory[0x73D8] == row
        paths['changed'] += 1

    for mode in range(256):
        fixture = panel(1, mode, index=31)
        memory, simulator = fixture.memory, fixture.sim
        trace = trace_selection(fixture)
        simulator.registers[PC] = 0x7386
        for _ in range(100):
            if simulator.registers[PC] == 0xC000 and memory.o7ffd & 7 == 6:
                break
            simulator.run()
        else:
            raise AssertionError(('вход LANG', mode, simulator.registers[PC]))
        assert memory[0x983A] == 7 + int(mode != 0)
        assert trace.steps == trace.m1 == 20 + int(mode != 0)
        selection_costs['before_lang'].add(trace.m1)
        paths['repeated'] += 1

    for mode in (0, 1, 255):
        fixture = panel(1, mode, index=31)
        memory = fixture.memory
        calls = []

        def observe(_, pc):
            if pc in (0xC000, 0xA49F, 0x7F35, 0x73DE, 0xA496):
                calls.append((pc, memory.o7ffd & 7))

        trace = trace_selection(fixture)
        fixture.run(0x7386, observe)
        assert trace.steps == trace.m1 == 27 + int(mode != 0)
        selection_costs['full_event'].add(trace.m1)
        assert calls == [(0xC000, 6), (0xA49F, 0), (0x7F35, 0), (0x73DE, 0), (0xA496, 0)]
        assert memory[0x983A] == 7 + int(mode != 0) and memory[0x73D8] == 255
        assert memory.o7ffd == 0x10
        paths['full_event'] += 1

    for top in (0, 1):
        for listed in (False, True):
            fixture = panel()
            memory = fixture.memory
            put(memory, 0x737D, (top, 0))
            put(memory, 0x73D8, (0xDE, 0x73))
            put(memory, 0xF3DE, (0xDE, 0x73, 1, 1) if listed else (1, 1))
            fixture.run(0x73D7)
            assert fixture.wakes == int(listed)
            assert memory[0x73D8] == (255 if listed else 0xDE)
            if listed:
                assert memory[0x73D9] == fixture.sim.registers[0]
                paths['draw'] += 1
            paths['gate'] += 1

        fixture = panel()
        fixture.sim.registers[6:8] = [0, top]
        fixture.run(0x73FB)
        assert fixture.memory[0x73D8] == 255 and fixture.wakes == 0
        assert fixture.memory[0x73D9] == fixture.sim.registers[0]
        paths['render_rows'] += 1

    extra_cases = sum(paths.values()) - paths['draw']
    original_frame = check_original_frame_quantity_reads(base)
    pointer_gate = check_secondary_pointer_gate(base)
    panel_frames = check_secondary_panel_frames(base)
    report = dict(passed=True, total_cases=cases + extra_cases + len(original_frame['cases']) + pointer_gate['cases'] + panel_frames['cases'],
                  row_cases=cases, original_text_cases=original_text_cases,
                  frames_checked=frame_count, original_common_code_executed=True,
                  row_full_register_context_cases=cases, row_initial_R_values=len(row_seeds),
                  row_full_M1_range=[min(row_costs), max(row_costs)], row_own_M1=13,
                  row_register_return_paths=row_paths, row_full_R_without_IRQ_verified=True,
                  row_full_own_bytes_checked=True, row_child_opcode_prefixes_checked=True,
                  bitmap_and_both_register_banks_agree=True,
                  physical_secondary_bases=list(BASES), normal_game_caller_proved=False,
                  interface_reference_audit=interface,
                  secondary_pointer_gate=pointer_gate,
                  secondary_panel_frames=panel_frames,
                  original_frame_quantity_reads=original_frame,
                  panel_paths=paths, total_panel_cases=extra_cases,
                  scroll_own_instructions=14, scroll_own_m1=sorted(scroll_costs),
                  scroll_initial_R=sorted(scroll_seeds), scroll_full_child_R_verified=False,
                  scroll_tested_top_words=[0, 1, 65535],
                  selection_own_m1={key: sorted(values) for key, values in selection_costs.items()},
                  selection_initial_R=sorted(selection_seeds), selection_absent_all_F_and_R=True,
                  selection_full_child_R_verified=False,
                  assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/SecondaryEquipmentRowsVerification.json').write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
