"""Время двух опросов указателя при высотах и смещениях, дававших доступ к NEWS и ORDER.

Документация: ../../../Docs/EquipmentTrade.md#условные-записи-в-news-и-order
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckEquipmentHoverTiming import opening, owner_at, word, watch_addresses, PC, SP, T, REPORTS


def inspect():
    # Выбор всех пар высоты и базы прямо из отчёта с заданным моментом IM2.
    trial_bytes = (REPORTS/'EquipmentNewsOrderWritesVerification.json').read_bytes()
    trial = json.loads(trial_bytes)
    assert trial['passed'] and trial['IRQ_position_prepared']
    assert trial['producer_sha256'] == sha256(Path(__file__).with_name('CheckEquipmentNewsOrderWrites.py').read_bytes()).hexdigest()
    profiles = {(c['height'], c['base']): c['index'] for c in trial['purchases']}
    assert sorted(profiles.values()) == list(range(50, 104))
    assert all(8*(h-4)+base == i for (h, base), i in profiles.items())
    targets = [c for c in trial['purchases']+trial['sales'] if c['price'] is not None]
    assert all(profiles[c['height'], c['base']] == c['index'] for c in targets)
    samples, clicks, presses = [], [], []
    frame_count = 0

    def observe(cpu, mouse, basic_rom, start):
        # Одно открытие панели через меню. После него меняются только значения портов мыши.
        nonlocal frame_count
        opened = start()
        r, m = cpu.registers, cpu.memory
        duration = cpu.frame_duration
        assert (duration, cpu.int_active) == (69888, 32)
        assert m[0xF35D:0xF361] == [0, 0, 25, 16]
        assert bytes(m[0xA280:0xA283]) == bytes.fromhex('3a0863')
        assert bytes(m[0xA337:0xA33A]) == bytes.fromhex('cdb4a2')
        attempts = len(mouse.attempts)
        watched = dict.fromkeys(range(0x98C0, 0x98F6), 2)
        original = bytes(m[0x98C0:0x98F6])
        irqs, events, messages = [], [], []

        def frame(y=None, button=255, delta=0, measure=False):
            nonlocal frame_count
            # Расчёт аппаратных счётчиков от предыдущего опроса мыши исходным обработчиком.
            if y is not None:
                assert owner_at(m, 32, y) == 38, (frame_count, y, m[0xF360])
                mouse.x = (m[0x658C]+(32-m[0x6307])//2) & 255
                mouse.y = (m[0x658D]-(y-m[0x6308])//2) & 255
            mouse.buttons, mouse.button_samples = button, []
            mouse.release_after_samples = 8 if button in (252, 254) or delta else None
            moved = False
            hits, old_row, draw, hover, accepted = [], [], [], [], []

            def observe_instruction(operation):
                def execute():
                    nonlocal moved
                    pc = r[PC]
                    if pc == 0x9AEA:
                        irqs.append(r[T])
                    if pc == 0xC000 and m.o7ffd & 7 == 6:
                        events.append((frame_count+1, m[0x983A], m[0x6ACC]))
                    if pc == 0xA85F:
                        messages.append((frame_count+1, r[0]+1))
                    # Изменение высоты нижней кромкой и отпускание кнопки прокрутки.
                    if delta and (m.o7ffd & 7) == 0:
                        if pc == 0xCA40 and not moved:
                            mouse.y = (mouse.y-delta) & 255
                            moved = True
                        if pc == 0xCAD5:
                            mouse.buttons = 255
                    if button == 254 and pc == 0xA25C:
                        mouse.buttons = 255
                    if measure:
                        if pc == 0x7175:
                            accepted.append((r[0], word(m, 0x71B9), m[0x7217], m[0x6308]))
                        if pc == 0x7172:
                            hover.append((r[T], m[0x7212], m[0x7217]))
                        if pc == 0xA337:
                            draw.append(r[T])
                        if pc == 0xA280:
                            # Различаем снятие старой полосы и две проверки координаты по адресу возврата.
                            caller = word(m, r[SP])
                            if caller == 0xA2BF:
                                old_row.append(r[T])
                            if caller == 0xA2A7:
                                hits.append((r[T], m[0x6308]))
                                if len(hits) == 1:
                                    mouse.y = (mouse.y+1) & 255
                    operation()
                return execute

            # Наблюдение без установки PC внутри кадра и без принудительного вызова прерывания.
            ops = cpu.opcodes
            try:
                cpu.opcodes = [observe_instruction(op) for op in ops]
                with watch_addresses(cpu, watched, watched) as accesses:
                    cpu.run(0x9A81, 0x9A81, interrupts=True)
                assert not accesses, (frame_count, accesses[:5])
            finally:
                cpu.opcodes = ops
            frame_count += 1
            assert (r[PC], r[SP], m.o7ffd) == (0x9A81, 0x5FFF, 0x10)
            if measure:
                assert word(m, 0x9A89) == 0x9A58
                assert len(hover) == len(old_row) == len(draw) == 1 and len(hits) == 2, (hover, hits, old_row, draw)
                first, second = hits
                assert hover[0][0] < first[0] < old_row[0] < draw[0] < second[0]
                assert hover[0][1:] == (m[0xF360]-4, 1)
                assert first[1] == second[1] == 28
                if button == 253:
                    assert accepted == [(1, 3, 0, 28)], accepted
                    assert m[0x6ACC] == 3 and m[0x7217] == 255
                else:
                    assert not accepted and m[0x7217] == 0
                assert first[0]//duration == second[0]//duration
                assert second[0]-first[0] == 7084
                return first[0], old_row[0], draw[0], second[0]

        def scroll(height, top):
            # Каждый шаг прокрутки подтверждает изменение полного слова базы ровно на единицу.
            while word(m, 0x71B9) != top:
                before = word(m, 0x71B9)
                y = height*8-12 if before < top else 20
                for button in (255, 254, 255, 255):
                    frame(y, button)
                assert abs(word(m, 0x71B9)-top) == abs(before-top)-1, (height, before, top, word(m, 0x71B9))

        # Чередование направления убирает возврат наверх после каждого изменения высоты.
        for button in (255, 253, 255, 255):
            frame(106, button)
        for h in range(16, 9, -1):
            old = m[0xF360]
            if old != h:
                frame(8*(old-1))
                frame(8*(old-1), 253, h-old)
                assert m[0xF35D:0xF361] == [0, 0, 25, h]
                frame(36)
            for base in sorted((b for height, b in profiles if height == h), reverse=bool(h & 1)):
                scroll(h, base)
                frame(36)
                # Первый опрос получает Y=28. Изменение порта должно дать 26 при очередном опросе IM2.
                irqs.clear()
                first, old_row, draw, second = frame(28, measure=True)
                frame()
                assert m[0x6308] == 26 and m[0x7217] == 0 and word(m, 0x71B9) == base
                assert irqs[0] < first and not any(first <= t <= second for t in irqs)
                after = next(t for t in irqs if t > second)
                assert after//duration == second//duration+1
                samples.append(dict(index_if_late=profiles[h, base], frame=frame_count-1, height=h, base=base,
                                    first_T=first%duration, old_row_T=old_row%duration, draw_T=draw%duration,
                                    second_T=second%duration, until_next_period_T=duration-second%duration,
                                    until_next_ISR_T=after-second))

        assert not events and not messages
        # При высоте 10 и базе 3 нажимаем кнопку в обоих измеряемых проходах.
        # При заданном в прошлом опыте IM2 эта пара приводила к изменению SystemWord0.low.
        scroll(10, 3)
        for press in range(2):
            frame(36)
            irqs.clear()
            first, old_row, draw, second = frame(28, 253, measure=True)
            assert not any(first <= t <= second for t in irqs)
            after = next(t for t in irqs if t > second)
            assert after//duration == second//duration+1
            assert len(events) == press and m[0x6308] == 26
            presses.append(dict(frame=frame_count, first_T=first%duration, old_row_T=old_row%duration,
                                draw_T=draw%duration, second_T=second%duration, selected=0, index=m[0x6ACC],
                                until_next_period_T=duration-second%duration, until_next_ISR_T=after-second))
            frame()
            frame()
        assert bytes(m[0x98C0:0x98F6]) == original and len(mouse.attempts) == attempts
        assert len(events) == 1 and events[0][1:] == (5, 3), (events, messages, m[0x6ACC], m[0x7217])
        assert messages == [(events[0][0], 7)], messages
        clicks.extend(events)
        return opened

    opened = opening.check(activation_key=6, first_press_chord=True, mouse_observer=observe)
    assert opened['original_disk_sha256'] == trial['original_disk_sha256']
    assert len(samples) == 54 and {s['index_if_late'] for s in samples} == set(range(50, 104))
    return dict(passed=True, original_disk_sha256=opened['original_disk_sha256'],
                producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                comparison_profiles_sha256=sha256(trial_bytes).hexdigest(),
                first_menu_frames=len(opened['frames']), additional_frames=frame_count, frame_duration=69888,
                int_active=32, periodic_callback=0x9A58, samples=samples, IRQ_entry=0x9AEA,
                presses=presses, measured_click_events=clicks, click_message=7, conditional_write_profiles=len(targets),
                hover_only_events=0, observed_Y=[28, 28], next_pointer_Y=26, previous_row=1, selected_row=0,
                gap_T=7084, watched_bank=2, watched_start=0x98C0, watched_end=0x98F5, accesses=0,
                forced_interrupts_during_measurement=False, input_ports_only_after_opening=True,
                all_schedules_proved=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (REPORTS/'EquipmentNewsOrderTimingVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, separators=(',', ':'))+'\n', encoding='utf-8')
    print(dict(passed=True, frames=result['additional_frames'], samples=len(result['samples'])))
