"""Контекстное меню и удаление popup после ROM-загрузки, только вводом мыши.

Документация: ../../../Docs/PopupItems.md#удаление-меню-после-rom-загрузки-и-ввода-мыши
"""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from CheckAwakenBasicRun import BasicReadPorts
from CheckBootBankFileReads import check_intro_transition
from skoolkit.simutils import PC, SP, H, L, D, E


ROOT = Path(__file__).resolve().parents[3]


def check(*, select_popup=False):
    active = False
    steps = 0
    frame_number = 0
    IRQs = 0
    frames, removals, selected = [], [], []
    current = None

    def word(memory, address):
        return memory[address] + 256 * memory[address + 1]

    def draw_keys(memory):
        assert memory.o7ffd & 7 == 0 and word(memory, 0x9CA6) == 0xF3DE
        keys = []
        for index in range(65):
            pointer = word(memory, 0xF3DE + 2 * index)
            if pointer >> 8 == 1:
                assert len(keys) == len(set(keys)) and len(keys) <= 46
                return keys
            key = word(memory, pointer + 1)
            assert 0 <= key < 46
            assert word(memory, 0xF0FD + 16 * key + 12) == pointer
            keys.append(key)
        raise AssertionError('Нет ограничителя списка')

    def owner_key(memory, column, row):
        owner = memory[0x8600 + 32 * row + column]
        if owner == 0:
            return None
        assert 1 <= owner <= 128
        return word(memory, 0x8500 + 2 * (owner - 1))

    def probe(cpu):
        for opcode, original in enumerate(tuple(cpu.opcodes)):
            def execute(original=original):
                nonlocal steps, IRQs, current
                memory, r = cpu.memory, cpu.registers
                pc = r[PC]
                if active:
                    steps += 1
                    assert steps < 2000000, (frame_number, hex(pc))
                    if pc == 0x9AEA:
                        IRQs += 1
                    if memory.o7ffd & 7 == 0:
                        if pc == 0x9DDC:
                            key = r[H] * 256 + r[L]
                            current = dict(frame=frame_number, key=key,
                                before=draw_keys(memory), handler_transferred=False)
                            selected.append(current)
                        if pc == 0xC873:
                            removals.append(dict(frame=frame_number, key=r[D] * 256 + r[E],
                                caller_return=word(memory, r[SP]), before=draw_keys(memory)))
                        if pc == 0x9DE6:
                            assert current is not None
                            current.update(after=draw_keys(memory), EventEnabled=memory[0x9A82])
                            assert r[H] * 256 + r[L] == r[D] * 256 + r[E] == current['key']
                        if pc == 0x9E09:
                            assert current is not None
                            target = word(memory, 0xF0FD + 16 * current['key'] + 6) + 3
                            assert r[H] * 256 + r[L] == target
                            assert r[D] * 256 + r[E] == current['key']
                            current['handler_target'] = target
                            current['handler_transferred'] = True
                original()
            cpu.opcodes[opcode] = execute

    def mouse_phase(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context):
        nonlocal active, steps, frame_number
        assert not mark_context
        memory = cpu.memory

        class MousePorts(BasicReadPorts):
            x, y, buttons = 16, 176, 255

            def read_port(self, registers, port, offset=0):
                if registers[PC] >= 0x4000:
                    if port == 0xFADF:
                        return self.buttons
                    if port == 0xFBDF:
                        return self.x
                    if port == 0xFFDF:
                        return self.y
                return super().read_port(registers, port, offset)

        mouse = MousePorts(memory)
        for name, value in vars(ports).items():
            if name != 'memory':
                setattr(mouse, name, deepcopy(value))
        cpu.set_tracer(mouse)
        before_reads = len(mouse.attempts)
        active = True
        target = None
        for phase, buttons in [('background_idle', 255), ('configure_buttons', 253),
                ('configure_release', 255), ('background_press', 254),
                ('menu_release', 255), ('menu_idle', 255), ('target_idle', 255),
                ('target_press', 253), ('target_release', 255), ('final_idle', 255)]:
            if phase == 'background_idle':
                cells = [(c, r) for r in range(3, 24) for c in range(32)
                         if owner_key(memory, c, r) is None]
                assert cells, 'Нет фоновой ячейки для сценария'
                target = cells[len(cells) // 2]
            if phase == 'target_idle':
                assert 40 in draw_keys(memory), ('Контекстное меню не добавлено', frames)
                target_key = 40 if select_popup else 45
                cells = [(c, r) for r in range(3, 24) for c in range(32)
                         if owner_key(memory, c, r) == target_key]
                assert cells, ('Нет доступной ячейки элемента', target_key)
                # Верхняя граница меню выбирается отдельно от строк его команд.
                target = cells[0] if select_popup else cells[len(cells) // 2]
            column, row = target
            mouse.x = (8 * column + 4) // 2
            mouse.y = (-(8 * row + 4) // 2) & 255
            mouse.buttons = buttons
            steps = 0
            frame_number += 1
            cpu.run(0x9A81, 0x9A81, interrupts=True)
            assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 0x10)
            assert list(memory[0x6307:0x6309]) == [8 * column + 4, 8 * row + 4]
            frames.append(dict(frame=frame_number, phase=phase, cell=[column, row],
                ports=[mouse.x, mouse.y, buttons], keys=draw_keys(memory),
                EventEnabled=memory[0x9A82], pointer=list(memory[0x6307:0x6309]),
                owner_at_pointer=owner_key(memory, memory[0x6307] // 8, memory[0x6308] // 8),
                instructions=steps))
        active = False
        assert len(mouse.attempts) == before_reads
        return dict(PC=cpu.registers[PC], SP=cpu.registers[SP], page=memory.o7ffd)

    paths = ['Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom',
             'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom']
    roms = [(ROOT / path).read_bytes() for path in paths]
    assert [sha256(raw).hexdigest() for raw in roms] == [
        '8d93c3342321e9d1e51d60afcd7d15f6a7afd978c231b43435a7c0757c60b9a3',
        'e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13']
    underlying = check_intro_transition(*roms, 0, mark_context=False,
        cpu_probe=probe, flight_check=mouse_phase)
    target_events = [row for row in selected if row['frame'] == 8]
    assert len(target_events) == 1
    event = target_events[0]
    if select_popup:
        assert event['key'] == 40 and event['before'] == event['after']
        assert 40 in event['after'] and event['EventEnabled'] != 0 and event['handler_transferred']
        assert any(row['key'] == 40 and row['frame'] == 8 and row['caller_return'] == 0x754C
                   for row in removals)
        assert not any(row['key'] == 40 and row['frame'] == 8 and row['caller_return'] == 0x9E4B
                       for row in removals)
    else:
        assert any(row['key'] == 40 and row['caller_return'] == 0x9E4B for row in removals)
        assert event['key'] == 45 and 40 in event['before'] and 40 not in event['after']
        assert 45 in event['after'] and event['EventEnabled'] == 0 and not event['handler_transferred']
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=sha256((ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest(),
        ROM_sha256={path: sha256(raw).hexdigest() for path, raw in zip(paths, roms)},
        loader_harness_sha256=sha256((Path(__file__).parent / 'CheckBootBankFileReads.py').read_bytes()).hexdigest(),
        underlying_result_sha256=sha256(json.dumps(underlying, sort_keys=True).encode()).hexdigest(),
        selected_popup_profile=select_popup,
        frames=frames, selected_paths=selected, DropItemDraw_calls=removals,
        original_station_ISR_entries=IRQs, only_UI_mouse_ports_changed=True,
        trdos_calls_substituted=False, all_UI_paths_or_IRQ_schedules_proved=False,
        assembly_executed=False, native_execution=False)
    report_name = ('SelectedPopupMouseOriginVerification.json' if select_popup
                   else 'PopupMouseOriginVerification.json')
    (ROOT / 'Tools/Disasm/Reports' / report_name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Профиль выбранного меню:', select_popup, 'ключ:', event['key'],
          'меню после очистки:', 40 in event['after'],
          'передача обработчику:', event['handler_transferred'], 'ISR:', IRQs)
    return result


if __name__ == '__main__':
    check()
