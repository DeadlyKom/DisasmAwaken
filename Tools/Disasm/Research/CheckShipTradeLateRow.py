"""Переход от позднего выхода указателя до чтения CNSK сценарием покупки корабля.

Документация: ../../../Docs/StationTransportTradeTables.md#поздний-выход-указателя-и-тоннаж-скиммера
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckShipTradeAction import ROOT, make_context, payload, prepare, put
from skoolkit.simutils import IFF, PC, SP, T


# ключи уровней 15, 13, 10, 7, 6 и 2 дают все шесть баз корабельного каталога
KEYS = ('384b104a00', '384b0d4a01', '384b1a4a00', '384b0c4a00', '384b024a00', '384b0a4a00')
# имя, исходный корабль, деньги, груз, поздний выход, значение тоннажа в контрольном снимке
SCENARIOS = (
    ('late', 255, 30000, 0, True, 0),
    ('cargo', 255, 30000, 1, True, 0),
    ('cargo_control', 255, 30000, 1, True, 1),
    ('short_of_money', 255, 14000, 0, True, 0),
    ('already_owned', 6, 30000, 0, True, 0),
    ('ordinary_hover', 255, 30000, 0, False, 0),
    ('ordinary_purchase', 255, 65535, 0, False, 0),
)


def timed_hover(cpu, memory, mouse, config):
    """Один проход MainLoop с периодическим IM2, без дополнительного входа по PC."""
    from skoolkit.simutils import FRAME_DURATIONS, INT_ACTIVE

    callback, refresh, phase = config
    r = cpu.registers
    # Выбор входного обработчика до запуска MainLoop, отдельная серия для каждого снимка.
    put(memory, 0x9A89, callback.to_bytes(2, 'little'))
    memory[0x68EB], memory[0x78D7], memory[0x78DC] = refresh, refresh, phase
    cpu.frame_duration, cpu.int_active = FRAME_DURATIONS[1], INT_ACTIVE[1]
    irqs, tests, calls = [], [], []
    start = None
    offered = False
    for step in range(300000):
        pc = r[PC]
        if pc == 0x9A81 and step:
            break
        if pc in (0x9A88, 0x9A8F):
            calls.append(int.from_bytes(bytes(memory[pc + 1:pc + 3]), 'little'))
        if pc == 0xA280 and start is not None:
            tests.append((r[T] - start, memory[0x6308]))
        if pc == 0xA32B and not offered:
            # Смена ответа порта не меняет PointerY сама по себе, её должен опросить ISR.
            mouse[0xFFDF] = 172
            offered = True
            offered_at = r[T] - start
        cpu.run()
        if r[IFF] and r[T] % cpu.frame_duration < cpu.int_active and cpu.accept_interrupt(r, memory, pc):
            assert r[PC] == 0x8181
            if start is None:
                assert pc == 0x9A87
                start = r[T]
            irqs.append((pc, r[T] - start))
    else:
        raise AssertionError(('нет возврата в начало цикла', config, r[PC]))
    assert start is not None and calls[0] == callback
    return dict(callback=callback, refresh=refresh, phase=phase, calls=calls,
                input_change_after_T=offered_at if offered else None,
                reads_after_T_and_Y=tests, accepted_IM2=irqs, row=memory[0x67D7],
                elapsed_after_first_IM2=r[T] - start, period=cpu.frame_duration, pulse=cpu.int_active)



def trace_zero_model(memory, cpu, selected, panel_irqs):
    """Очередь с указателем из выравнивания, затем первый периодический IM2.

    Документация: ../../../Docs/PreviewQueueBuild.md#нулевая-модель-после-покупки
    """
    from CheckActionNoiseExit import ROM128
    from skoolkit.simutils import R

    rom = Path(ROM128[1]).read_bytes()
    r = cpu.registers
    assert memory.o7ffd == 0x1C and bytes(memory[0:0x4000]) == rom
    assert rom[:6] == bytes.fromhex('F3AF11FFFFC3')
    pointer = 0xD002 + 4 * selected
    assert r[PC] == 0xED3F and r[SP] == pointer and r[IFF] == 1
    assert bytes(memory[0xD02C:0xD100]) == bytes(212)
    assert bytes(memory[0xED33:0xED38]) == bytes.fromhex('C60232FBCE')
    periodic = panel_irqs is not None
    assert (cpu.frame_duration, cpu.int_active) == ((70908,36) if periodic else (69888,32))
    # независимая последовательность, ED34 здесь выполняется как LD (BC),A
    path = (0xED3F,0xED40,0xED41,0xED42,0xED43,0xED45,0xED48,0xED49,0xED4A,0xED4C,
            0xED4E,0xED4F,0xED52,0xED55,0xED58,0xED59,0xED5B,0xED34,0xED35,0xED38,
            0xED3A,0xED3D,0xED3E)
    initial_t = r[T]
    registers, banks = None, None
    first_irq = None
    for i in range(10000):
        pc = r[PC]
        turn, pos = divmod(i, len(path))
        assert pc == path[pos] and r[IFF] == 1 and memory.o7ffd == 0x1C
        if not pos:
            assert r[SP] == (0xD0D7 if turn else pointer)
            assert r[T] == initial_t + turn*192
            if turn == 1:
                registers, banks = list(r), list(map(bytes, memory.banks))
            if turn == 17:
                # 16 оборотов по 24 M1 возвращают младшие семь разрядов R
                assert r[R] == registers[R] and r[T] - registers[T] == 3072
                assert all(r[j] == value for j, value in enumerate(registers) if j != T)
                assert banks == list(map(bytes, memory.banks))
        if pc == 0xED41:
            assert r[SP] == 0
        if pc == 0xED42:
            assert r[SP] == 2 and r[2:4] == [0xAF,0xF3]
        if pc == 0xED34:
            assert r[2:4] == [0x2F,0xF3] and r[0] == 0xD7
            assert all(memory[a] == 0xD7 for a in (0xED5C,0xEDC4,0xEDFD))
        cpu.run()
        # от первого POP HL разрешаем только периодический сигнал, без принуждения по адресу
        if r[T] % cpu.frame_duration < cpu.int_active and cpu.accept_interrupt(r, memory, pc):
            first_irq = (path[(pos+1) % len(path)], r[T] - initial_t - 19)
            break
    if periodic:
        assert first_irq == (0xED34,64270)
    else:
        assert first_irq in ((0xED4F,63248),(0xED52,63261))
    assert turn > 17
    assert bytes(memory[0:0x4000]) == rom
    assert (r[PC],r[SP]) == (0x8181,0)
    # сохранённый SP указывает на ROM, обе команды обработчика читают младшие адреса ПЗУ
    reads = []
    for _ in range(2000):
        pc = r[PC]
        if pc in (0x9BBD,0x9BBF):
            reads.append((pc, r[6]*256+r[7]))
        if pc == 0x9BC4:
            assert r[4:6] == [0xAF,0xF3]
        cpu.run()
        if pc == 0x9C10:
            break
    assert reads == [(0x9BBD,0),(0x9BBF,1)]
    assert (r[PC],r[SP],memory.o7ffd) == (0xAFF3,2,0x1C)
    assert bytes(memory[0x9C11:0x9C13]) == rom[:2]
    address0 = 0x00F3 if periodic else 0xCEFA
    assert r[:8] == [0xD7,0x93,0x2F,0xF3,0,0,address0 >> 8,address0 & 255]
    # шесть пар XOR с первым байтом A и пятью следующими байтами из ROM
    writes, destinations = [], []
    for _ in range(81):
        pc, address = r[PC], r[6]*256+r[7]
        assert memory.o7ffd == 0x1C
        if memory[pc] == 0x77:
            destinations.append((pc, address))
        before = memory[address]
        cpu.run()
        if before != memory[address]:
            writes.append((pc,address,before,memory[address]))
    expected = [(0xAFF6,0xCEFA,0x80,0x57),(0xAFFB,0xCEFB,0xD7,0x2E)]
    for line, left in enumerate((0x00,0x00,0x02,0xD9,0x57),1):
        src = rom[line]
        addr, pc = 0xCEFA + 256*line, 0xAFF6 + 15*line
        right = (0x00,0x00,0x0C,0xE1,0xD9)[line-1]
        expected.extend([(pc,addr,left,left^(src>>1)), (pc+5,addr+1,right,right^((src&1)<<7))])
    assert destinations == [(pc,address0 + address - 0xCEFA) for pc,address,_,_ in expected]
    assert writes == ([] if periodic else expected), writes
    assert bytes(memory[0:0x4000]) == rom
    assert r[PC] == 0xAEFF,(hex(r[PC]),r[:12])
    assert r[6:8] == [0xCD,0xC0] and bytes(memory[0xCDC0:0xCDC2]) == bytes(2)
    for pc in (0xAEFF,0xAF00,0xAF01,0xAF02,0xAF03,0xAF04,0xAF08,0xAF09):
        assert r[PC] == pc
        cpu.run()
    assert (r[PC],r[SP],r[IFF]) == (0,2,1)
    assert bytes(memory[0xAF0A:0xAF0C]) == bytes(2)
    return dict(index=selected, first_pointer=pointer, first_IRQ_instead_of=first_irq[0],
                first_IRQ_after_T=first_irq[1], complete_turns=turn, rom_sha256=sha256(rom).hexdigest(),
                panel_IM2=panel_irqs, first_destination=address0, changed_bytes=writes, final_PC=r[PC], final_SP=r[SP])


def check_sale_listing(memory, cpu, step, selected, actual_price, reopen, *, domain=False, periodic=False):
    """Изолированные вызовы после покупки с сохранённым индексом и теми же банками."""
    r = cpu.registers
    before = bytes(memory.banks[4])
    assert before[0x1842:0x1845] == bytes.fromhex('32 0D D9')
    assert memory[0x9849] == selected and memory[0x6906] == 0 and memory[0x79DD] == 0
    # Пропуск CR не останавливается на LF перед Карэном и на концах других списков.
    separators = [0xC000 + i for i in range(0xE40, len(before)) if before[i] == 13]
    assert separators[:12] == [0xCE40,0xCE4F,0xCE5C,0xCE69,0xCE74,0xCE80,
                          0xCE99,0xCEA7,0xCEB4,0xCEC1,0xCED9,0xD843]
    start, stop = separators[selected] + 1, separators[selected + 1]
    # Первым ограничителем вывода может оказаться исходный LF раньше подменённого CR.
    last = min(stop, 0xC000 + before.index(10, start - 0xC000))
    output = before[start-0xC000:last-0xC000]
    # адреса команд получателей, проверка операций и смещений повторяется по ControlFlow и TRD
    code = {10:0xD842, 11:0xD8A2, 12:0xDA0D, 13:0xDF4C, 16:0xEC34, 17:0xEE52, 18:0xEE84}
    if selected in code:
        assert stop - code[selected] == (2 if selected in (17,18) else 1)
    target = 0x1843
    projection = []
    before_projection = False
    writes, printed, skipped, entries = [], [], [], []
    original_type = type(memory)

    class ListingMemory(original_type):
        def __setitem__(self, address, value):
            if isinstance(address, int) and self.o7ffd & 7 == 4 and (0xCE40 <= address < 0xCEFA or address == stop):
                writes.append((r[PC], address, self.banks[4][address-0xC000], value))
            return super().__setitem__(address, value)

    memory.__class__ = ListingMemory
    active, body, count = False, False, 0
    irqs = [] if periodic else None
    start_t = r[T]
    try:
        # Между точками вызова кнопки и списка состояние интерфейса не пересоздаётся.
        calls = (0x7DF1, 0x7A24, 0x68CC) if reopen else (0x7A24, 0x67E0)
        for entry in calls:
            put(memory, 0x7FFE, (0xFF, 0x3F))
            r[SP], r[PC] = 0x7FFE, entry
            if entry == 0x7A24:
                r[4], r[5], r[1] = 0, 28, r[1] & 0xFE
            for _ in range(480000 if periodic else 140000):
                pc = r[PC]
                if pc == 0x3FFF:
                    break
                if domain and reopen and pc == 0xED3F and memory.o7ffd & 7 == 4:
                    # проверка восстановления временного LF до взятия нулевого указателя
                    assert before_projection and entries == [0xE101,0xE10D] and not active
                    assert writes == [(0xE0C9,0xCE8C,10,10),(0xE101,stop,13,10),(0xE10D,stop,10,13)]
                    assert memory.banks[4][stop-0xC000] == 13
                    return trace_zero_model(memory, cpu, selected, irqs)
                if active:
                    count += 1
                    assert memory.banks[4][stop-0xC000] == 10
                    if memory.o7ffd & 7 == 4:
                        if selected in code:
                            assert not code[selected] <= pc < code[selected] + 3
                if memory.o7ffd & 7 == 4:
                    if pc == 0xE117:
                        assert bytes(memory.banks[4][0xE40:target+2]) == before[0xE40:target+2]
                        before_projection = True
                    if pc in (0xD842, 0xD89C, 0xD8A2):
                        assert before_projection and not active
                        assert bytes(memory.banks[4][0x1842:0x1845]) == bytes.fromhex('32 0D D9')
                        projection.append((pc, r[6]*256+r[7]))
                    if pc == 0xE0FA:
                        assert r[0] == selected
                    if pc == 0xE101:
                        assert not active and (r[6]*256 + r[7], r[0]) == (stop, 13)
                        entries.append(pc)
                        active = True
                    if pc == 0xA36E:
                        assert active and r[0] == selected
                        body = True
                    if pc == 0xBD08 and body:
                        hl = r[6]*256 + r[7]
                        printed.append((hl, memory[hl]))
                    if pc == 0xBD2A and body:
                        hl = r[6]*256 + r[7]
                        skipped.append((hl, memory[hl]))
                    if pc == 0xE10D:
                        assert body and active and (r[4]*256 + r[5], r[0]) == (stop, 13)
                        entries.append(pc)
                        body = active = False
                if periodic:
                    # проверяем импульс на каждой границе команды, в том числе в HALT
                    cpu.run()
                    if r[IFF] and r[T] % cpu.frame_duration < cpu.int_active:
                        if cpu.accept_interrupt(r, memory, pc):
                            assert r[PC] == 0x8181
                            irqs.append((entry, pc, r[T] - start_t - 19))
                else:
                    step()
                if pc in (0xE101, 0xE10D):
                    assert memory.banks[4][stop-0xC000] == (10 if active else 13)
            else:
                raise AssertionError(('Вывод купленной модели', entry, selected, r[PC]))
            assert r[SP] == 0x8000 and memory.o7ffd == 0x10
            assert memory[0x79DD] == int(entry != 0x7DF1) and memory[0x9849] == selected
    finally:
        memory.__class__ = original_type
    assert entries == [0xE101, 0xE10D] and not active and count > 0
    assert writes == [(0xE0C9, 0xCE8C, 10, 10), (0xE101, stop, 13, 10), (0xE10D, stop, 10, 13)]
    assert memory[0x67D2] == 1 and memory.banks[4][0x2148] == selected
    assert before_projection and memory.banks[4][target] == 13
    if reopen:
        # Смещение модели и цены зависят от одного индекса, таблица указателей не пропускает Карэна.
        slot = 0x1000 + selected * 4 + 2
        model = int.from_bytes(before[slot:slot+2], 'little')
        assert memory.banks[4][0xDC6] == selected * 4
        assert projection == [(0xD89C,0xC000+slot), (0xD8A2,model)], projection
    else:
        assert not projection
    if domain:
        assert not reopen
        # у подготовленного списка после показа своего корабля изменяются только два операнда выбора
        expected = bytearray(before)
        expected[0x2146], expected[0x2148] = 0, selected
        assert bytes(memory.banks[4]) == bytes(expected)
        # в потоке допускаются команды 00 и 01, из-за которых PrintText выходит до следующего LF
        stream = bytearray(before)
        stream[stop-0xC000] = 10
        def stream_byte(addr):
            return stream[addr-0xC000]
        assert printed and printed == [(a, stream_byte(a)) for a in range(start, start+len(printed))]
        if skipped:
            edge = printed[-1][0]
            assert skipped == [(a, stream_byte(a)) for a in range(edge, last+1)]
        else:
            assert printed[-1][1] in (0,1,10)
        line = None
        if selected in (25,26,27,32,33,34,40,41,48):
            assert not skipped and printed[-1] == (stop,10)
            line = output.decode('cp866')
            assert line == {25:'', 32:'', 26:'Характеристики:', 33:'Характеристики:', 40:'Характеристики:',
                            27:'Скорость 130', 34:'Скорость 110', 41:'Скорость 140', 48:'Скорость 110'}[selected]
        return dict(index=selected, purchase_price=actual_price, first_character=start,
                    temporary_separator=stop, stores=writes, instructions_until_restore=count,
                    print_loop_reads=len(printed), last_print_byte=list(printed[-1]),
                    skip_line_reads=len(skipped), text_if_complete_description_line=line,
                    target_instruction=code.get(selected), changed_operand_executed=False,
                    compared_full_bank_after_row_and_base_update=True)
    if selected == 10:
        assert output == bytes([255])*31
        edge = 7 if reopen else 15
        assert printed == list(enumerate(output[:edge+1], start))
        assert skipped == list(enumerate(output[edge:] + b'\n', start + edge)), skipped
        label, price = b'', b''
    else:
        assert not skipped and printed == list(enumerate(output + b'\n', start))
        label, _, price = output.partition(b'\x02')
    assert label.decode('cp866') == {0:'Доминион', 1:'Софист', 2:'Мемфис', 8:'Протос', 9:'Алгол', 10:''}[selected]
    assert (int(price) if price else None) == {0:64000, 1:44000, 2:40000, 8:24000, 9:18000, 10:None}[selected]
    return dict(index=selected, purchase_price=actual_price, label=label.decode('cp866').rstrip(),
                price=int(price) if price else None, bytes_before_LF=len(output),
                print_loop_reads=len(printed), skip_line_reads=len(skipped), projection=projection,
                first_character=start, first_LF=last, temporary_separator=stop, stores=writes,
                instructions_until_restore=count, operand_executed_while_changed=False,
                original_bytes_restored=True, hover_rows=1)


def execute(base, b, scenario, *, timing=None, listings=None, reopen=False,
            rows=1, original_equipment=False, previous_write=None):
    name, owned, money, cargo, late, changed = scenario
    fixture = prepare(base, row=255, owned=owned, credits=money)
    m, cpu = fixture.memory, fixture.sim
    r = cpu.registers
    periodic = name == 'domain_zero_128'
    if periodic:
        from skoolkit.simutils import FRAME_DURATIONS, INT_ACTIVE
        cpu.frame_duration, cpu.int_active = FRAME_DURATIONS[1], INT_ACTIVE[1]
    mouse = fixture.trace.inputs.values
    # активная геометрия списка и кнопки, рисователь списка последний
    panel, button = 0xF0FD + 25 * 16, 0xF0FD + 30 * 16
    assert 1 <= rows <= 6 - b
    put(m, panel, (1, 1, 16, 4 + rows, 1))
    put(m, button, bytes(m[button + 8:button + 12]))
    pointers = (0x7A15, 0x6877, 0x6945, 0x7A55, 0x7A82, 0x7F35, 0x67E0)
    put(m, 0xF3DE, b''.join(p.to_bytes(2, 'little') for p in pointers) + b'\x01\x01')
    put(m, 0x983F, bytes.fromhex(KEYS[b]))
    m[0x9E78], m[0x9851], m[0x9852] = 0, 50, cargo
    if original_equipment:
        # возвращаем из STATIONF реальные количества, без принудительно пустого комплекта
        put(m, 0x988E, bytes(base[2][0x188E:0x18C0]))
        assert not cargo
    if previous_write:
        # передаём только результат проверенной записи LANG, подготовка панелей раздельная
        a = previous_write['station']
        assert late and owned == 255 and previous_write['credits'] == money
        assert 0x98C6 <= a < 0x98F6 and m[a] == previous_write['before'] == 0
        assert previous_write['message'] is None and previous_write['after'] == 1
        m[a] = previous_write['after']
    expected_row = 8 * rows if late else 0
    selected = expected_row + b
    target = 0x9802 + 5 * selected
    original = m[target]
    # первое слово цены и байт вместимости по фактической формуле обоих входов LANG
    limit = original
    price = m[target + 1] + 256 * m[target + 2]
    if selected == 11:
        # InterfaceCode и ScriptCode устанавливаются перед входом в LANG, таймер обнулён стендом
        assert target == 0x9839 and m[0x983B] == 0
        limit, price = 1, 1
    if selected < 11:
        assert original == (0 if late else (100, 90, 60, 70, 72, 80)[b])
        assert price == ((27000, 24000, 18000)[b] if late else (64000,44000,40000,35000,34000,27000)[b])
    if changed:
        # отдельный контроль причинной связи при единице груза, только в копии памяти
        assert late and cargo == 1
        m[target] = changed
    observed, writes, messages, actions = [], [], [], []
    capacity_indices, flow, halt_irqs = [], [], []
    event_writes, thresholds = [], []
    late_ticks = None

    class Watched(type(m)):
        def __getitem__(self, a):
            value = super().__getitem__(a)
            if isinstance(a, int) and (0x9802 <= a <= 0x9838 or
                    (0x9839 <= a < 0x98F6 and self.o7ffd & 7 == 6 and r[PC] in (0xC5F5, 0xC5F7, 0xC605))):
                observed.append((self.o7ffd & 7, r[PC], a, value))
            return value

        def __setitem__(self, a, value):
            if isinstance(a, int):
                if a in (0x9839, 0x983A):
                    event_writes.append((r[PC], a, value))
                assert not 0x9802 <= a <= 0x9838
                if a in (0x67D7, 0x9849, 0x9851) or a == 0xE146 and self.o7ffd & 7 == 4:
                    writes.append((self.o7ffd & 7, r[PC], a, value))
            super().__setitem__(a, value)

    m.__class__ = Watched

    def step():
        pc = r[PC]
        if m[pc] != 0x76:
            cpu.run()
            return
        # исходный HALT ждёт границы кадра симулятора, ISR проходит в том же цикле
        for _ in range(18000):
            cpu.run()
            if r[PC] == pc + 1:
                break
        else:
            raise AssertionError(('HALT', hex(pc)))
        assert cpu.accept_interrupt(r, m, pc) and r[PC] == 0x8181
        halt_irqs.append((pc, r[T]))

    for entry in (0x7A15, 0x67E0):
        put(m, 0x7FFE, (255, 63))
        r[SP], r[PC] = 0x7FFE, entry
        for _ in range(120000):
            if r[PC] == 0x3FFF:
                break
            step()
        else:
            raise AssertionError(('не завершён вывод панели', hex(entry)))
        assert r[SP] == 0x8000
    # сверка области печати со входными параметрами модели текста и режимом продолжения после CR
    assert (m[0xAEBB], m[0xAEBF], m[0xAEC7], m[0xAECB]) == (11, 0, 11, 0)
    assert (m[0xAEAB], m[0xAEB3]) == ((4 + rows) * 8 - 11, 16 * 8 - 4)
    assert (m[0xBD26], m[0xBD4F], m[0xBD73]) == (0, 0xC3, 36)
    assert m.banks[4][0x2148] == b and m[0x67D2] == rows and m[0x67D7] == 255
    # подготовка входа MainLoop, далее модель меняет только ответы мыши и момент IM2
    put(m, 0x6307, (26, 36))
    put(m, 0x658C, (42, 212))
    m[0x9B16], m[0x6548], m[0x9A82], m[0x9AD0] = 0, 1, 1, 0
    mouse[0xFBDF], mouse[0xFFDF] = 43, 212
    r[SP], r[PC] = 0x7FFE, 0x9A81
    if timing is not None:
        return timed_hover(cpu, m, mouse, timing)
    frame = 0
    for _ in range(180000):
        pc = r[PC]
        if pc == 0x9A81:
            assert r[SP] == 0x7FFE and m.o7ffd == 0x10
            frame += 1
            if frame == 4:
                break
            if frame == 2:
                mouse[0xFFDF] = 172
            mouse[0xFADF] = 254 if frame == 2 else 255
        if pc == 0xA323:
            assert m[0x6308] == 36 and r[4] == 8 * rows and r[3] == 0 and not r[1] & 1
        if late and pc == 0xA32B and late_ticks is None:
            # принудительный момент между принятым номером и приостановкой рисования указателя
            assert halt_irqs[-1][0] == 0x9A87 and m[0x9B16] == 0
            late_ticks = r[T] - halt_irqs[-1][1]
            mouse[0xFFDF] = 172
            assert cpu.accept_interrupt(r, m, 0xA32A) and r[PC] == 0x8181
            continue
        if pc == 0xA337:
            assert m[0x6308] == (116 if late else 36) and r[4] == 8 * rows
        if pc == 0x67DC:
            assert r[0] == expected_row and not r[1] & 0x40
        if pc == 0x9ACE:
            actions.append(r[0])
        if pc == 0x9E09:
            assert (r[4:8], m[0x6308]) == ([0, 30, 0x79, 0xC0], 116)
        if pc == 0x9E8A:
            assert m[0x9E78] == 0 and bytes(m[0x9E8B:0x9E8D]) == b'\xc7\x79'
        if pc == 0xC000 and m.o7ffd & 7 == 6:
            assert m[0x983A] == 1 and m[0x9849] == owned
            assert (m.banks[4][0x2146], m.banks[4][0x2148]) == (expected_row, b)
        if pc == 0xC50A and m.o7ffd & 7 == 6:
            addr = r[6] * 256 + r[7]
            thresholds.append((r[0], addr, m[addr]))
        if pc == 0xC5F9 and m.o7ffd & 7 == 6:
            capacity_indices.append(m[r[SP]])
        if pc == 0xA85F:
            messages.append(r[0] + 1)
        if pc in (0x6771, 0x67D0, 0xA311, 0xA323, 0xA337, 0x67DC, 0x9DBA,
                  0x9E09, 0x79C0, 0x9E8A, 0x79C7, 0x79D4, 0x79ED, 0x79F8):
            flow.append(pc)
        step()
    else:
        raise AssertionError(('не завершены три кадра', name, b, hex(r[PC])))
    assert actions == [0, 2, 0] and (late_ticks is not None) == late
    assert flow == [0x6771, 0x67D0, 0xA311, 0xA323, 0xA337, 0x67DC, 0x9DBA,
                    0x9E09, 0x79C0, 0x9E8A, 0x79C7, 0x79D4, 0x79ED, 0x79F8], flow
    # сравнение со смыслом полей именно выбранной физической строки
    assert event_writes == [(0x9E06, 0x9839, 1), (0x79ED, 0x983A, 1)]
    limit += changed
    weight = 13 if original_equipment else cargo
    message = 2 if owned != 255 else 1 if money < price else 3 if limit < weight else 12
    if original_equipment and message == 12:
        level = (15,13,10,7,6,2)[b]
        assert thresholds == [(level, 0x95F4, 1), (level, 0x95FA, 3)]
        if level < 3:
            message = 7
    else:
        assert not thresholds
    count = {1: 0, 2: 0, 3: 1, 7: 1, 12: 2}[message]
    assert messages == [message] and capacity_indices == [selected] * count, (
        name, selected, limit, price, weight, messages, observed, capacity_indices, m[0x9850])
    assert [event for event in observed if event[1] == 0xC605] == [(6, 0xC605, target, limit)] * count
    assert all(bank == 6 and pc in (0xC5F5, 0xC5F7, 0xC605) for bank, pc, a, v in observed), observed
    assert [(a, v) for bank, pc, a, v in observed if pc != 0xC605] == [
        (target + 1, price & 255), (target + 2, price >> 8)] * (0 if owned != 255 else 2 if message == 12 else 1)
    assert m[0x9849] == (selected if message == 12 else owned)
    assert m[0x9851] == (limit if message == 12 else 50)
    assert m[0x984E] + 256 * m[0x984F] == (money - price if message == 12 else money)
    assert m[0x9850] == weight
    expected_writes = [(0, 0x67EC, 0x67D7, 255), (0, 0x67DC, 0x67D7, expected_row),
                       (4, 0x79D4, 0xE146, expected_row)]
    if message == 12:
        expected_writes.extend([(6, 0xC1A3, 0x9849, selected), (6, 0xC681, 0x9851, limit)])
    assert writes == expected_writes
    assert late_ticks == (7118 if late else None)
    assert bytes(m.banks[6][0xA8F:0xF18]) == bytes(base[6][0xA8F:0xF18])
    # Снимок покупки до нового открытия панелей, дальнейшие обращения пишутся в отдельный журнал.
    purchase = dict(scenario=name, market_base=b, old_ship=owned, old_capacity=50, money=money, cargo=cargo,
                altered_table_byte=changed or None, extra_IM2_after_ticks=late_ticks, halts=len(halt_irqs),
                row=m[0x67D7], selected=selected, reads=observed.copy(), writes=writes.copy(), message=message,
                final_ship=m[0x9849], final_capacity=m[0x9851], balance=m[0x984E] + 256 * m[0x984F])
    if name.startswith('domain_'):
        # в отчёте домена сохраняем также причину и адрес обращения к данным за концом таблицы
        purchase.update(height=4+rows, hover_rows=rows, limit=limit, price=price, weight=weight,
                        target=target, original_equipment=original_equipment, thresholds=thresholds,
                        equipment_source_index=previous_write['index'] if previous_write else None)
    if listings is not None and name in ('domain_zero', 'domain_zero_128'):
        assert selected >= 11 and message == 12
        listings.append(check_sale_listing(m, cpu, step, selected, price, True, domain=True, periodic=periodic))
    if listings is not None and name == 'domain_empty':
        assert message == 12
        listings.append(check_sale_listing(m, cpu, step, selected, price, False, domain=True))
    if listings is not None and name in ('late', 'ordinary_purchase'):
        assert message == 12 and not changed and not cargo
        listings.append(check_sale_listing(m, cpu, step, selected, price, reopen))
    return purchase


def check_ship_index_domain(base, station, samples):
    """Граница после полной перерисовки рыночного списка и любого числа наведений.

    Документация: ../../../Docs/StationTransportTradeTables.md#какие-индексы-даёт-список-кораблей
    """
    from CheckPreviewPrices import after_cr, reference
    from skoolkit.simutils import D, get_registers
    from skoolkit.simulator import Simulator

    # окно станции и неизменённые данные D3D, перед выводом строк Карэн отделён LF
    memory = bytearray(65536)
    for low, bank in ((0x4000, 5), (0x8000, 2), (0xC000, 4)):
        memory[low:low+16384] = bytes(base[bank])
    memory[0xCE8C] = 10
    widths = memory[0x8900:0x8A00]
    assert widths == station[0x2900:0x2A00]
    columns = [36] + [memory[a] for a in (0xBD7E,0xBD89,0xBD94,0xBD9F)]
    # отдельная модель PrintText, горизонтальное переполнение в стиле 0 пропускает конец строки
    domain = {}
    for b in range(6):
        start = after_cr(memory, 0xCE40, b+1)
        suffix = memory[start:0xCE8D]
        assert suffix.count(13) == 5 - b and suffix.count(10) == 1
        domain[b] = set()
        for w in range(4,33):
            for h in range(3,25):
                result = reference(suffix, widths, 0, 24, w*8-4, h*8-11, 0, columns, (11,11), 32)
                count = (((result[2] - 24) & 255) >> 3) + 1
                domain[b].add(count)
        assert sorted(domain[b]) == list(range(1, 7-b))
    # ClampRowHeight при высоте любого байта, включая перенос при вращении
    memory[0xC000:] = bytes(base[0])
    assert memory[0xA28F:0xA2A4] == station[0x428F:0x42A4]
    cpu = Simulator(memory)
    extents = {}
    for count in range(1,7):
        observed = set()
        for height in range(256):
            memory[0xF290] = height
            memory[0x7FFE:0x8000] = bytes([255, 63])
            cpu.registers[:] = get_registers(dict(SP=0x7FFE, PC=0xA28F, IX=0xF28D,
                                                   DE=256*count + 27), None, False)
            cpu.run(stop=0x3FFF)
            available = ((((height << 3) | (height >> 5)) & 255) - 32) & 0xF8
            assert cpu.registers[D] == min(8 * count, available) and cpu.registers[SP] == 0x8000
            observed.add(cpu.registers[D])
        extents[count] = observed
        assert observed == set(range(0, 8 * count + 1, 8))
    # отказ без изменения сохраняет прежний элемент множества, первый отказ оставляет FF
    late, normal, states = set(), set(), {}
    for b, counts in domain.items():
        heights = set.union(*(extents[count] for count in counts)) - {0}
        valid = set(range(max(heights)//8))
        normal.update(b + row for row in valid)
        late.update(b + pixels for pixels in heights)
        states[b] = sorted(valid | heights | {255})
    witnessed = {p['selected'] for p in samples if p['scenario'] == 'domain_original'}
    assert witnessed == late and normal == set(range(6))
    assert not ({6,7} & (normal | late))
    return dict(geometries=6*29*22, window_width_cells=[4,32], window_height_cells=[3,24],
                rows_by_base={b:sorted(rows) for b, rows in domain.items()}, style=0,
                text_origin=[11,11], line_end_opcode=0xC3, other_origins_exhausted=False,
                clamp_cpu_cases=6*256, stored_rows=states, regular_indices=sorted(normal),
                late_indices=sorted(late), fresh_count_and_unchanged_category_required=True,
                stale_rows_and_other_writers_excluded=False)


def check_zero_models(base, catalogue, entries, disk, resources, flow):
    """Проверка источников и получателей записи при открытии группы панелей."""
    indices = catalogue['fresh_hover_domain']['late_indices'][3:]
    assert len(indices) == 18 and indices[0] == 11 and indices[-1] == 48
    cases = []
    for selected in indices:
        size, b = divmod(selected,8)
        execute(base, b, ('domain_zero',255,65535,0,True,0), rows=size, listings=cases)
    assert [c['index'] for c in cases] == indices
    writes = cases[0]['changed_bytes']
    rom = cases[0]['rom_sha256']
    for case in cases:
        assert case.pop('changed_bytes') == writes and case.pop('rom_sha256') == rom
    assert [c['index'] for c in cases if c['first_IRQ_instead_of'] == 0xED52] == [20,24,27,34]

    # отдельная серия с периодом 128K на всём участке повторного открытия
    series = []
    for selected in indices:
        size, b = divmod(selected, 8)
        execute(base, b, ('domain_zero_128',255,65535,0,True,0), rows=size, listings=series)
    assert [c['index'] for c in series] == indices
    for case in series:
        assert case.pop('changed_bytes') == [] and case.pop('rom_sha256') == rom
        events = case['panel_IM2']
        assert events[0][0] == 0x7A24 and events[-1][:2] == (0x68CC, 0x68BF)
        assert all(0 < cur[2]-prev[2] < 2*70908 for prev,cur in zip(events,events[1:]))

    # выводим владельцев байтов из двух разных слотов, проверяем команды по физическому TRD
    opcodes = {(row['slot'], row['address']):row for region in flow if region['name'] in ('Station','D3D')
               for row in region['instructions']}
    assert opcodes[6,0xED33]['hex'] == 'c602' and opcodes[6,0xED35]['hex'] == '32fbce'
    alignment, = [row for row in resources if row['offset'] == 0x102C]
    offset = entries[6]['offset'] + 0x102C
    assert alignment['length'] == 212 and disk[offset:offset+212] == bytes(212)
    assert (ROOT/alignment['path']).read_bytes() == bytes(212)
    conditional = []
    for pc, address, before, after in writes:
        sender = opcodes[4,pc]
        assert sender['hex'] == '77' and disk[entries[4]['offset'] + sender['offset']] == 0x77
        start = address - 0xC000
        recipient, = [row for row in resources if row['offset'] <= start < row['offset'] + row['length']]
        physical = entries[6]['offset'] + start
        item = dict(writer=pc,writer_region='Station',writer_slot=4,writer_offset=sender['offset'],
                    writer_path='Source/Station/SplitGlyphShift1.asm',target=address,target_slot=6,
                    target_bank=4,target_path=recipient['path'],target_disk_offset=physical,
                    initial_disk_byte=disk[physical],old=before,new=after,size=1)
        if address >= 0xD100:
            target = opcodes[6,address]
            assert target['offset'] == start and target['hex'] == format(before,'02x')
            assert before == disk[physical]
            item.update(target_instruction=address,target_operation=target['operation'])
        conditional.append(item)
    assert len(conditional) == 12 and sum('target_instruction' in x for x in conditional) == 6
    return dict(cases=cases,rom_sha256=rom, bank=4, page=0x1C, alias_loop_PC=0xED34,
                alias_loop_instruction='LD (BC),A', alias_loop_bytes='02',
                first_pointer_reads=2*len(cases), repeated_pointer=0xD0D7,
                instructions_per_turn=23, T_per_turn=192, M1_per_turn=24,
                same_registers_except_T_and_all_RAM_after_turns=16,
                periodic_IRQ_from_first_pointer_only=True, period_T=69888, pulse_T=32,
                reopened_128K=dict(period_T=70908, pulse_T=36, periodic_IRQ_from=0x7DF1,
                                   forced_IRQ_before_purchase=True, changed_bytes=[], cases=series),
                interrupt_stack_address=0, station_return_PC=0xAFF3, dispatch_address=0xCDC0,
                conditional_writes=conditional, execution_stopped_before_ROM=True,
                normal_play_reachability_proved=False, continuous_UI_from_purchase=False)


def check_catalogue(base, station, digest):
    """Шесть баз, все непустые длины суффикса и два состояния оснащения."""
    from CheckWorldSignature import signature
    levels = []
    for key in KEYS:
        data = bytes.fromhex(key)
        levels.append(signature(int.from_bytes(data[:2], 'little'),
                                int.from_bytes(data[2:4], 'little'), data[4])['level'])
    assert levels == [15, 13, 10, 7, 6, 2], levels
    bases = list(station[0x34BC:0x34DC:2])
    assert [bases[l - 1] for l in levels] == list(range(6)) and set(bases) == set(range(6))
    # рынок кончается перед Карэном, разделитель становится LF при печати
    assert bytes(base[4][0xE40:0xE8C]).count(13) == 6
    assert bytes(base[4][0xE40:0xE8C]).count(10) == 0
    assert bytes(base[2][0x18C6:0x18F6]) == station[0x38C6:0x38F6]
    rows_by_base, profiles, listings = {}, [], []
    for b in range(6):
        rows_by_base[b] = []
        for rows in range(1, 7 - b):
            for late, equipped in ((False, True), (True, False), (True, True)):
                name = 'domain_hover' if not late else ('domain_original' if equipped else 'domain_empty')
                sample = execute(base, b, (name, 255, 65535, 0, late, 0),
                                 rows=rows, original_equipment=equipped, listings=listings)
                assert sample['selected'] == b + (8 * rows if late else 0)
                profiles.append(sample)
            rows_by_base[b].append(rows)
    assert len(profiles) == 63 and len(listings) == 21
    by_index = {p['selected']:p for p in profiles if p['scenario'] == 'domain_original'}
    assert sorted(by_index) == [8,9,10,11,12,13,16,17,18,19,20,24,25,26,27,32,33,34,40,41,48]
    assert [i for i, p in sorted(by_index.items()) if p['message'] == 12] == [32,33,34]
    assert [(p['scenario'], p['selected'], p['message']) for p in profiles
            if p['scenario'] != 'domain_original' and p['message'] != 12] == [('domain_hover', 5, 7)]
    assert [(i, by_index[i]['limit'], by_index[i]['price']) for i in (11,12,13,32,33,34)] == [
        (11,1,1), (12,0,0x4B38), (13,0,0x4B38), (32,255,65535), (33,255,65535), (34,255,65280)]
    # четыре совпадения с записанными количествами из оборудования, включая обе половины цены
    directory = ROOT / 'Tools/Disasm/Reports'
    evidence = (directory / 'EquipmentNewsOrderWritesVerification.json').read_bytes()
    proof = json.loads(evidence)
    assert proof['passed'] and proof['original_disk_sha256'] == digest
    assert proof['producer_sha256'] == sha256(Path(__file__).with_name('CheckEquipmentNewsOrderWrites.py').read_bytes()).hexdigest()
    assert proof['writer_PC'] == 0xC6E2
    pairs = []
    for index, origin, limit, price in ((40,62,0,256), (41,67,0,256), (48,100,1,0), (48,101,0,1)):
        size, b = divmod(index, 8)
        source = next(p for p in proof['purchases'] if p['index'] == origin)
        assert by_index[index]['target'] <= source['station'] <= by_index[index]['target'] + 2
        for cargo in (0,1):
            case = ('domain_order', 255, source['credits'], cargo, True, 0)
            sample = execute(base, b, case, rows=size, previous_write=source)
            assert (sample['selected'], sample['limit'], sample['price']) == (index, limit, price)
            assert sample['message'] == (12 if cargo <= limit else 3)
            pairs.append(sample)
    domain = check_ship_index_domain(base, station, profiles)
    assert domain['rows_by_base'] == rows_by_base
    return dict(keys=KEYS, levels=levels, catalogue_bases=bases, fresh_hover_domain=domain,
                cases=profiles, order_cases=pairs, order_input_sha256=sha256(evidence).hexdigest(),
                listings_after_empty_purchase=sorted(listings, key=lambda row: row['index']),
                previous_write_and_balance_replayed=True, continuous_UI_from_equipment=False,
                interface_code_and_script_code_writes=[[0x9E06,0x9839,1],[0x79ED,0x983A,1]],
                initial_timer=0, prepared_ship_index=255, late_irq_injected=True,
                all_data_reads_watched=[0x9802,0x9838],
                additional_LANG_read_interval=[0x9839,0x98F5], additional_reader_PCs=[0xC5F5,0xC5F7,0xC605],
                normal_play_reachability_proved=False)


def check():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {e['slot']: e for e in manifest['entries']}
    station, map_data, base = make_context()
    for slot, data in ((4, station), (7, map_data), (6, payload(6)), (5, payload(5))):
        offset = entries[slot]['offset']
        assert disk[offset:offset + len(data)] == bytes(data)
        if slot in (5, 6):
            base[6 if slot == 5 else 4][:len(data)] = list(data)
    # проверка размещения таблиц, цен и оригинального входа K.t
    assert bytes(base[2][0x1802:0x1839]) == station[0x3802:0x3839]
    assert bytes(base[6][0x5F9:0x609]) == bytes.fromhex('110298e12600e52929c109195e1600c9')
    addresses = [0x982A, 0x982F, 0x9834]
    assert [0x9802 + 5 * (8 + b) for b in range(3)] == addresses
    assert all(station[a - 0x6000] == 0 for a in addresses)
    listings = []
    profiles = [execute(base, b, scenario, listings=listings) for b in range(3) for scenario in SCENARIOS]
    assert [row['index'] for row in listings] == [8, 0, 9, 1, 10, 2]
    reopened = []
    for b in range(3):
        for scenario in (SCENARIOS[0], SCENARIOS[-1]):
            result = execute(base, b, scenario, listings=reopened, reopen=True)
            assert result in profiles
    assert len(reopened) == len(listings)
    for before, current in zip(listings, reopened, strict=True):
        assert all(before[k] == current[k] for k in ('index', 'purchase_price', 'label', 'price', 'stores', 'hover_rows'))
    # Поиск временной записи в коде банка 4, проверяем операнд через физическое смещение D3D.
    d3d = payload(6)
    assert d3d[0x1842:0x1845] == bytes.fromhex('320DD9')
    assert d3d[0x2101:0x2103] == bytes.fromhex('360A') and d3d[0x210D] == 0x12
    assert d3d[0x1908:0x190C] == bytes.fromhex('ED7311DA')
    # проверка всех условных целей между командой поиска разделителя и восстановлением CR
    catalogue = check_catalogue(base, station, manifest['sha256'])
    resources = [row for row in json.loads((ROOT/'Tools/Disasm/Reports/SourceMap.json').read_bytes())
                 if row['slot'] == 6]
    flow = json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    instructions = [op for region in flow if region['name'] == 'D3D' for op in region['instructions']]
    catalogue['zero_model'] = check_zero_models(base, catalogue, entries, disk, resources, flow)
    writes = []
    for row in catalogue['listings_after_empty_purchase']:
        address = row['temporary_separator']
        offset = address - 0xC000
        owner, = [r['path'] for r in resources if r['offset'] <= offset < r['offset'] + r['length']]
        row['separator_owner'] = owner
        assert d3d[offset] == 13 and disk[entries[6]['offset']+offset] == 13
        hits = [op for op in instructions if op['address'] <= address < op['address'] + len(bytes.fromhex(op['hex']))]
        if not hits:
            assert row['target_instruction'] is None and '/Data/' in owner
            continue
        op, = hits
        raw = bytes.fromhex(op['hex'])
        assert len(raw) == 3 and op['slot'] == 6 and op['address'] == row['target_instruction']
        assert op['offset'] == op['address'] - 0xC000 and raw == d3d[op['offset']:op['offset']+3]
        assert raw[address-op['address']] == 13 and not row['changed_operand_executed']
        for pc, addr, old, new in row['stores'][1:]:
            assert addr == address
            writes.append(dict(region='D3D', writer=pc, writer_slot=6, writer_bank=4,
                               writer_offset=pc-0xC000, path='Source/D3D/DrawPreviewPrices.asm',
                               target=addr, target_slot=6, target_bank=4, target_offset=offset,
                               target_disk_offset=entries[6]['offset']+offset,
                               target_path=owner, target_instruction=op['address'], target_operation=op['operation'],
                               size=1, old=old, new=new, selected=row['index']))
    assert [x['selected'] for x in writes[::2]] == [10,11,12,13,16,17,18]
    assert [(x['writer'], x['old'], x['new']) for x in writes] == [(0xE101,13,10),(0xE10D,10,13)] * 7
    configs = [(0x9A58, 0, 128), (0x68EA, 0, 128), (0x78D6, 0, 1),
               (0x78D6, 0, 128), (0x68EA, 1, 128), (0x78D6, 1, 128)]
    periodic = [dict(base=b, **execute(base, b, SCENARIOS[5], timing=config))
                for b in range(3) for config in configs]
    for i, case in enumerate(periodic):
        assert case['period'] == 70908 and case['pulse'] == 36
        assert case['accepted_IM2'][0] == (0x9A87, 0)
        assert case['calls'][0] == case['callback']
        if case['refresh']:
            # Обновление панели меняет путь второго вызова или последний рисунок списка.
            assert case['input_change_after_T'] is None and not case['reads_after_T_and_Y']
            assert case['row'] == 255 and len(case['accepted_IM2']) > 1
            expected = 0x6837 if case['callback'] == 0x68EA else 0x6771
            assert case['calls'][1] == expected
        else:
            # Обе проверки Y успевают завершиться на первом интервале IM2.
            moment = (7118, 7515, 7544, 7161)[i % len(configs)]
            assert case['input_change_after_T'] == moment
            assert case['reads_after_T_and_Y'] == [(moment - 163, 36), (moment + 1019, 36)]
            assert case['row'] == 0 and case['calls'][1] == 0x6771
            assert len(case['accepted_IM2']) == 1 and case['elapsed_after_first_IM2'] < 70908
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
                  producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  addresses=addresses, disk_offsets=[entries[4]['offset'] + a - 0x6000 for a in addresses],
                  prepared_keys_hex=KEYS[:3], profiles=profiles, frames_per_profile=3,
                  ship_catalogue=catalogue,
                  original_IM2=True, late_IM2_injected_at=0xA32B, periodic_timing_proved=False,
                  periodic_controls=periodic, periodic_controls_have_no_injected_IRQ=True,
                  periodic_scope="один проход MainLoop после подготовки панелей, без задержек памяти",
                  separate_sale_entries_after_purchase=[0x7A24, 0x67E0],
                  stored_ship_index_retained=True, listings=listings,
                  reopened_panel_entries=[0x7DF1, 0x7A24, 0x68CC], full_panel_listings=reopened,
                  conditional_code_writes=writes, continuous_UI_from_purchase_to_listing=False,
                  complete_boot=False, native_run=False, assembly=False)
    (ROOT / 'Tools/Disasm/Reports/CheckShipTradeLateRow.json').write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    catalogue = result['ship_catalogue']
    print(f'Сценариев покупки {len(profiles)}, проверок периодического IM2 {len(periodic)}, '
          f'всех баз каталога {len(catalogue["cases"])}, проверок ORDER {len(catalogue["order_cases"])}')


if __name__ == '__main__':
    check()
