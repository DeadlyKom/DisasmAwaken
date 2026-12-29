"""Два чтения Y в полном станционном кадре после открытия списка мышью.

Документация: ../../../Docs/EquipmentTrade.md#время-двух-опросов-при-обычном-прерывании
"""
from hashlib import sha256
import json
from pathlib import Path

import CheckMapCallbackMouseOrigin as opening
from CheckStationTradeSavedTailMouse import owner_at, word
from CheckBootBankFileReads import watch_addresses
from skoolkit.simutils import PC, SP, T

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT/'Tools/Disasm/Reports'


def inspect():
    samples = []
    frame_count = 0

    def observe(cpu, mouse, basic_rom, start):
        result = start()
        r, m = cpu.registers, cpu.memory
        duration, active = cpu.frame_duration, cpu.int_active
        assert (duration, active) == (69888, 32)
        assert m[0xF35D:0xF361] == [0, 0, 25, 16]
        assert bytes(m[0xA280:0xA283]) == bytes.fromhex('3a0863')
        assert bytes(m[0xA337:0xA33A]) == bytes.fromhex('cdb4a2')
        attempts = len(mouse.attempts)
        watched = dict.fromkeys([*range(0x98B4, 0x98BC), 0x9907, 0x9909], 2)

        def frame(y=None, button=255, delta=0, measure=False):
            nonlocal frame_count
            # Для нового положения считаем показания от последних аппаратных счётчиков.
            # После сдвига во время первого чтения оставляем показания неизменными до следующего кадра.
            if y is not None:
                assert owner_at(m, 32, y) == 38
                mouse.x = (m[0x658C]+(32-m[0x6307])//2) & 255
                mouse.y = (m[0x658D]-(y-m[0x6308])//2) & 255
            mouse.buttons, mouse.button_samples = button, []
            mouse.release_after_samples = 8 if button == 254 or delta else None
            reads, previous_row_read, irq, hover = [], [], [], []
            moved = False

            def observe_operation(operation):
                def execute():
                    nonlocal moved
                    pc = r[PC]
                    # Изменяются только показания мыши. Границы IRQ вычисляет исходный цикл Simulator.
                    if delta and (m.o7ffd & 7) == 0:
                        if pc == 0xCA40 and not moved:
                            mouse.y = (mouse.y-delta) & 255
                            moved = True
                        if pc == 0xCAD5:
                            mouse.buttons = 255
                    if button == 254 and pc == 0xA25C:
                        mouse.buttons = 255
                    if measure:
                        if pc == 0x9AEA:
                            irq.append(r[T])
                        if pc == 0x7172:
                            hover.append((r[T], m[0x7212], m[0x7217]))
                        # При снятии старой полосы A2BC тоже вызывает A280, но не проверяет координату.
                        if pc == 0xA280 and word(m, r[SP]) == 0xA2BF:
                            previous_row_read.append(r[T])
                        if pc == 0xA280 and word(m, r[SP]) == 0xA2A7:
                            reads.append((r[T], m[0x6308]))
                            if len(reads) == 1:
                                mouse.y = (mouse.y+1) & 255
                    operation()
                return execute

            opcodes = cpu.opcodes
            try:
                cpu.opcodes = [observe_operation(op) for op in opcodes]
                with watch_addresses(cpu, watched, watched) as accesses:
                    cpu.run(0x9A81, 0x9A81, interrupts=True)
                assert not accesses, accesses[:5]
            finally:
                cpu.opcodes = opcodes
            frame_count += 1
            assert (r[PC], r[SP], m.o7ffd) == (0x9A81, 0x5FFF, 0x10)
            if measure:
                assert word(m, 0x9A89) == 0x9A58
                assert len(hover) == 1 and len(reads) == 2 and irq, (hover, reads, irq, previous_row_read)
                first, second = reads
                assert len(previous_row_read) == 1 and first[0] < previous_row_read[0] < second[0]
                assert irq[0] < hover[0][0] < first[0] < second[0]
                assert not any(first[0] <= tick <= second[0] for tick in irq)
                assert first[0]//duration == second[0]//duration
                assert first[1] == second[1] == 28 and m[0x7217] == 0
                assert hover[0][1:] == (m[0xF360]-4, 1)
                assert second[0]-first[0] == 7084
                samples.append(dict(frame=frame_count, height=m[0xF360], top=word(m, 0x71B9),
                                    row_count=hover[0][1], previous_row=hover[0][2], selected=m[0x7217],
                                    first_T=first[0]%duration, previous_row_T=previous_row_read[0]%duration,
                                    second_T=second[0]%duration,
                                    gap_T=second[0]-first[0], next_frame_T=duration-second[0]%duration,
                                    pointer_Y=[first[1], second[1]]))

        # Вывод списка поверх остальных окон и последовательное изменение высоты его нижней кромкой.
        for button in (255, 253, 255, 255):
            frame(106, button)
        for height, positions in ((19, (1, 3)), (9, range(6)), (8, (4, 6, 7))):
            old = m[0xF360]
            frame(8*(old-1))
            frame(8*(old-1), 253, height-old)
            assert m[0xF35D:0xF361] == [0, 0, 25, height]
            frame(36)
            for top in positions:
                # Отпускаем кнопку во время ожидания после каждого принятого шага прокрутки.
                while word(m, 0x71B9) != top:
                    before = word(m, 0x71B9)
                    y = 8*height-12 if before < top else 20
                    for button in (255, 254, 255, 255):
                        frame(y, button)
                    assert abs(word(m, 0x71B9)-top) == abs(before-top)-1
                frame(36)
                frame(28, measure=True)
                frame()
                assert m[0x6308] == 26 and m[0x7217] == 0
                samples[-1]['next_pointer_Y'] = m[0x6308]
        assert len(mouse.attempts) == attempts
        return result

    opened = opening.check(activation_key=6, first_press_chord=True, mouse_observer=observe)
    proof = (REPORTS/'EquipmentSavedTailVerification.json').read_bytes()
    trials = json.loads(proof)
    assert trials['original_disk_sha256'] == opened['original_disk_sha256']
    required = {(19, row['scroll_steps'][-1]) for row in trials['profiles']}
    for row in trials['mission_offer_deals']:
        required.add((row['height'], row['scroll_steps'][-1]))
        if row['index'] == 38:
            required.add((8, 4))
    assert {(s['height'], s['top']) for s in samples} == required and len(samples) == 11
    return dict(passed=True, samples=samples, additional_frames=frame_count, frame_duration=69888, int_active=32,
                original_disk_sha256=opened['original_disk_sha256'], producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                comparison_profiles_sha256=sha256(proof).hexdigest(), periodic_callback=0x9A58,
                first_menu_frames=len(opened['frames']), forced_interrupts_during_measurement=False,
                input_ports_only_after_station_entry=True, watched_offer_and_tail_accesses=0,
                all_schedules_proved=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    data = inspect()
    (REPORTS/'EquipmentHoverTimingVerification.json').write_text(
        json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(dict(passed=True, frames=data['additional_frames'], samples=len(data['samples'])))
