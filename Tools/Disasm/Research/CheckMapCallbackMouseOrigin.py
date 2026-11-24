"""Callbacks открытия панелей после исходной ROM-загрузки и ввода мыши.

Документация: ../../../Docs/MapPanelOpening.md#callback-карты-после-rom-загрузки-и-ввода-мыши
Документация: ../../../Docs/HelpNewsOpening.md#callback-справки-внутри-repaint-после-rom-загрузки
Документация: ../../../Docs/HelpNewsOpening.md#callback-новостей-внутри-repaint-после-rom-загрузки
Документация: ../../../Docs/MarketPanelHelpers.md#callback-контрактов-внутри-repaint-после-rom-загрузки
Документация: ../../../Docs/ControlPanelGroups.md#callbacks-торговли-оснащения-и-корабля-внутри-repaint
"""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from CheckAwakenBasicRun import BasicReadPorts
from CheckBootBankFileReads import check_intro_transition
from skoolkit.simutils import PC, SP, H, L, D, E, F


ROOT = Path(__file__).resolve().parents[3]


def check(*, hold_and_chord=False, first_press_chord=False, activation_key=3):
    assert not (hold_and_chord and first_press_chord)
    assert activation_key in (2, 3, 4, 5, 6, 7, 9) and (activation_key == 3 or first_press_chord)
    installer_PC, callback_target, group_keys = {
        3: (0x7AC0, 0x7AC4, [21, 18, 19, 12, 13, 14, 15, 17, 16, 11, 20]),
        9: (0x7A8E, 0x7A92, [23, 22]),
        2: (0x7AAA, 0x7AAE, [24]),
        4: (0x7D83, 0x7D87, [31, 33, 32]),
        5: (0x7DA5, 0x7DA9, [35, 34]),
        6: (0x7DC1, 0x7DC5, [39, 36, 37, 38]),
        7: (0x7DED, 0x7DF1, [30, 29, 28, 25, 27, 26]),
    }[activation_key]
    paths = ['Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom',
             'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom']
    basic, dos = [(ROOT / path).read_bytes() for path in paths]
    assert sha256(basic).hexdigest() == '8d93c3342321e9d1e51d60afcd7d15f6a7afd978c231b43435a7c0757c60b9a3'
    assert sha256(dos).hexdigest() == 'e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13'
    active = False
    pending = None
    repaint = None
    ISR_entries = 0
    callbacks, repaints, frames, map_installer_calls = [], [], [], []
    current_input, close_input = {}, {}
    frame_steps = 0
    map_button_visible_cells = None
    welcome_target = {}
    activation_target = {}

    def word(memory, address):
        return memory[address] + 256 * memory[address + 1]

    def draw_list(memory):
        assert memory.o7ffd & 7 == 0
        head = word(memory, 0x9CA6)
        assert head == 0xF3DE
        rows = []
        for index in range(65):
            pointer = word(memory, head + 2 * index)
            if pointer >> 8 == 1:
                return rows
            key = word(memory, pointer + 1)
            assert 0 <= key < 46
            rows.append(dict(pointer=pointer, key=key))
        raise AssertionError('Нет ограничителя списка в пределах 64 указателей')

    def owner_key(memory, column, row):
        owner = memory[0x8600 + 32 * row + column]
        if not owner:
            return None
        value = owner - 1
        low = ((value << 1) & 255) | (value >> 7)
        return memory[0x8500 + low] + 256 * memory[0x8500 + ((low + 1) & 255)]

    def probe(cpu):
        for opcode, original in enumerate(tuple(cpu.opcodes)):
            def execute(original=original):
                nonlocal pending, repaint, ISR_entries, frame_steps
                memory, registers = cpu.memory, cpu.registers
                pc = registers[PC]
                if active:
                    frame_steps += 1
                    assert frame_steps < 2000000, ('UI_frame_limit', current_input, hex(pc))
                if active and pc == 0x9AEA:
                    ISR_entries += 1
                if active and memory.o7ffd & 7 == 0:
                    if pc == installer_PC:
                        assert bytes(memory[pc:pc + 3]) == b'\xCD\x21\xCC'
                        map_installer_calls.append(dict(mouse_input=dict(current_input),
                            DE=registers[D] * 256 + registers[E], HL=registers[H] * 256 + registers[L]))
                    if pc == 0x9ADE:
                        assert bytes(memory[0x9ADA:0x9AE4]) == bytes.fromhex('ba d2 e4 9a cd 77 9e c3 81 9a')
                        close_input.clear()
                        close_input.update(PC=pc, A=registers[0], D=registers[D],
                                           Carry=bool(registers[F] & 1))
                    if pc == 0x9E8A and word(memory, 0x9E8B) == callback_target:
                        assert bytes(memory[pc:pc + 3]) == b'\xCD' + callback_target.to_bytes(2, 'little')
                        sp = registers[SP]
                        assert pending is None
                        pending = dict(callback_PC=pc, callback=callback_target, callback_SP=sp,
                            close_caller_return=word(memory, sp + 4),
                            incoming_DE=word(memory, sp + 2), saved_HL=word(memory, sp),
                            mouse_input=dict(current_input), MainLoop_close_input=dict(close_input),
                            active_key=word(memory, 0x9E7E), list_before_callback=draw_list(memory),
                            entered_original_callback=False)
                        if pending['close_caller_return'] != 0x9AE1:
                            pending['MainLoop_close_input'] = None
                    if pending is not None:
                        if pc == callback_target:
                            pending['entered_original_callback'] = True
                        if pc == pending['close_caller_return'] and registers[SP] == pending['callback_SP'] + 6:
                            assert pending['entered_original_callback']
                            assert registers[D] * 256 + registers[E] == pending['incoming_DE']
                            assert registers[H] * 256 + registers[L] == pending['saved_HL']
                            assert registers[SP] == pending['callback_SP'] + 6
                            assert memory[0x9E78] == 0 and word(memory, 0x9E8B) == 0x9A58
                            pending.update(close_return_SP=registers[SP], list_after_callback=draw_list(memory),
                                           returned_to_RepaintItemCore=pc == 0xCBFE)
                            callbacks.append(pending)
                            pending = None
                    if pc == 0xCBFE:
                        assert repaint is None
                        selected = registers[D] * 256 + registers[E]
                        assert 0 <= selected < 46
                        repaint = dict(selected_key=selected, incoming_HL=registers[H] * 256 + registers[L],
                            mouse_input=dict(current_input), list_before_move=draw_list(memory), Append=False)
                    if repaint is not None and pc == 0xBE7F:
                        repaint['Append'] = True
                    if repaint is not None and pc == 0xCC01:
                        selected = repaint['selected_key']
                        pointer = registers[H] * 256 + registers[L]
                        expected = word(memory, 0xF0FD + 16 * selected + 12)
                        assert not repaint['Append'] and pointer == expected
                        assert registers[D] * 256 + registers[E] == selected
                        assert any(row['key'] == selected for row in repaint['list_before_move'])
                        repaint.update(returned_DrawHandler=pointer, expected_DrawHandler=expected,
                            list_after_move=draw_list(memory), move_Z=bool(registers[F] & 64))
                        repaints.append(repaint)
                        repaint = None
                original()
            cpu.opcodes[opcode] = execute

    def mouse_phase(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context):
        nonlocal active, frame_steps, map_button_visible_cells
        assert not mark_context
        memory = cpu.memory
        assert list(memory[0xF12D:0xF131]) == [2, 19, 4, 2]

        class MousePorts(BasicReadPorts):
            x, y, buttons = 16, 176, 255
            release_after_samples = None

            def read_port(self, registers, port, offset=0):
                if registers[PC] >= 0x4000:
                    if port == 0xFADF:
                        if self.release_after_samples == 0:
                            self.buttons = 255
                        elif self.release_after_samples is not None:
                            self.release_after_samples -= 1
                        self.button_samples.append(self.buttons)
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
        # Открытие карты прежней последовательностью, затем отдельный клик внутри её основной панели.
        sequence = [(phase, x, y, buttons, None)
                    for phase, x, y in (('open_map', 16, 176), ('click_map', 60, 236))
                    for buttons in (255, 253, 255, 255, 255, 255)]
        if first_press_chord:
            sequence = [('initial_idle', 16, 176, 255, None),
                        ('initial_press_button', 16, 176, 253, None),
                        ('hold_before_release', 0, 0, 253, None),
                        ('first_press_chord', 0, 0, 252, 8),
                        ('release_after_first_chord', 0, 0, 255, None),
                        ('idle_after_first_chord', 0, 0, 255, None),
                        ('idle_after_first_chord', 0, 0, 255, None),
                        ('idle_after_first_chord', 0, 0, 255, None)]
        if hold_and_chord:
            sequence += [('press_previous_map_cell', 16, 176, 253, None),
                         ('hold_inside', 60, 236, 253, None),
                         ('chord_inside', 60, 236, 252, 8),
                         ('release_inside', 60, 236, 255, None),
                         ('idle_inside', 60, 236, 255, None),
                         ('idle_inside', 60, 236, 255, None)]
        for phase, x, y, buttons, release_after in sequence:
            if phase == 'initial_press_button':
                if activation_key != 3:
                    cells = [(column, row) for row in range(24) for column in range(32)
                             if owner_key(memory, column, row) == activation_key]
                    assert cells
                    column, row = cells[len(cells) // 2]
                    pixels = (8 * column + 4, 8 * row + 4)
                    x, y = pixels[0] // 2, (-pixels[1] // 2) & 255
                activation_target.update(key=activation_key, ports=[x, y],
                                         pixels=[(2 * x) & 255, (-2 * y) & 255])
            if phase == 'hold_before_release':
                cells = [(column, row) for row in range(3, 24) for column in range(32)
                         if owner_key(memory, column, row) == 45]
                assert cells
                column, row = cells[len(cells) // 2]
                pixels = (8 * column + 4, 8 * row + 4)
                welcome_target.update(cell=[column, row], pixels=list(pixels),
                                      ports=[pixels[0] // 2, (-pixels[1] // 2) & 255])
            if first_press_chord and phase not in ('initial_idle', 'initial_press_button'):
                x, y = welcome_target['ports']
            if phase == 'press_previous_map_cell':
                map_button_visible_cells = [[column, row] for row in range(24) for column in range(32)
                                            if owner_key(memory, column, row) == 3]
            point = ((2 * x) & 255, (-2 * y) & 255)
            before_owner = owner_key(memory, point[0] // 8, point[1] // 8)
            if phase == 'initial_press_button':
                assert before_owner == activation_key
            if phase in ('hold_before_release', 'first_press_chord'):
                assert before_owner == 45
            mouse.x, mouse.y, mouse.buttons = x, y, buttons
            mouse.release_after_samples, mouse.button_samples = release_after, []
            frame_steps = 0
            current_input.update(phase=phase, frame=len(frames) + 1, ports=[x, y, buttons],
                                 release_after_button_samples=release_after)
            cpu.run(0x9A81, 0x9A81, interrupts=True)
            assert registers_state(cpu) == (0x9A81, 0x5FFF, 0x10)
            frames.append(dict(phase=phase, ports=[x, y, buttons], instructions=frame_steps,
                cell_owner_key_before_frame=before_owner,
                actual_button_samples=mouse.button_samples,
                release_after_button_samples=release_after,
                pointer=list(memory[0x6307:0x6309]),
                active=memory[0x9E78], active_key=word(memory, 0x9E7E),
                callback=word(memory, 0x9E8B), draw_list=draw_list(memory)))
        active = False
        assert pending is None and repaint is None and callbacks and repaints
        assert len(mouse.attempts) == before_reads
        return dict(PC=cpu.registers[PC], SP=cpu.registers[SP], page=memory.o7ffd,
                    mouse_frames=len(frames), observed_callback_returns=len(callbacks))

    def registers_state(cpu):
        return cpu.registers[PC], cpu.registers[SP], cpu.memory.o7ffd

    underlying = check_intro_transition(basic, dos, 0, mark_context=False,
                                        cpu_probe=probe, flight_check=mouse_phase)
    assert all(row['active_key'] == activation_key for row in callbacks)
    if not first_press_chord:
        assert callbacks[0]['close_caller_return'] == 0x9AE1
        assert callbacks[0]['mouse_input']['frame'] == 3
        assert callbacks[0]['MainLoop_close_input']['A'] < callbacks[0]['MainLoop_close_input']['D']
        assert callbacks[0]['MainLoop_close_input']['Carry']
    assert len(callbacks[0]['list_before_callback']) == 10
    assert [row['key'] for row in callbacks[0]['list_after_callback']] == [
        row['key'] for row in callbacks[0]['list_before_callback']] + group_keys
    if not first_press_chord:
        assert repaints[0]['selected_key'] == 11
        assert repaints[0]['mouse_input']['frame'] == 8
    else:
        assert frames[1]['active'] == 255 and frames[1]['active_key'] == activation_key and frames[1]['callback'] == callback_target
        assert len(callbacks) == len(repaints) == 1
        assert callbacks[0]['close_caller_return'] == 0xCBFE
        assert callbacks[0]['incoming_DE'] == 45 and callbacks[0]['mouse_input']['frame'] == 4
        assert callbacks[0]['returned_to_RepaintItemCore']
        assert repaints[0]['selected_key'] == 45 and repaints[0]['mouse_input']['frame'] == 4
    assert ISR_entries > 0
    assert len(map_installer_calls) == 1 and map_installer_calls[0]['mouse_input']['frame'] == 2
    assert map_installer_calls[0]['DE'] == activation_key and map_installer_calls[0]['HL'] == callback_target
    if not hold_and_chord and not first_press_chord:
        assert len(callbacks) == len(repaints) == 1
    disk_hash = sha256((ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest()
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=disk_hash, ROM_sha256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in paths},
        loader_harness_sha256=sha256((Path(__file__).parent / 'CheckBootBankFileReads.py').read_bytes()).hexdigest(),
        underlying_result_sha256=sha256(json.dumps(underlying, sort_keys=True).encode()).hexdigest(),
        actual_BASIC_usr_entry=underlying['usr_entry'], frames=frames, callbacks=callbacks, repaints=repaints,
        observed_CloseActiveItem_caller_returns=sorted({row['close_caller_return'] for row in callbacks}),
        callback_returned_to_RepaintItemCore=any(row['returned_to_RepaintItemCore'] for row in callbacks),
        prepared_Repaint_callback_chain_reached=(any(row['returned_to_RepaintItemCore'] for row in callbacks)
                                               if activation_key == 3 else None),
        input_profile='first_press_chord' if first_press_chord else 'hold_and_chord' if hold_and_chord else 'open_and_click',
        welcome_target_selected_from_actual_owner_map=welcome_target,
        activation_target_selected_from_actual_owner_map=activation_target,
        activation_key=activation_key, observed_callback_target=callback_target,
        map_button_visible_cells_before_extra_profile=map_button_visible_cells,
        actual_installer_calls=map_installer_calls,
        actual_map_installer_calls=map_installer_calls if activation_key == 3 else None,
        map_button_reactivated_in_extra_profile=(any(row['mouse_input']['frame'] > 12 for row in map_installer_calls)
                                                if hold_and_chord else None),
        original_BASIC_intro_station_boot_and_UI_executed=True, trdos_calls_substituted=False,
        UI_phase_only_mouse_ports_changed=True,
        UI_SP_callback_list_and_wrapper_indices_not_assigned_by_observer=True,
        original_station_ISR_used_for_modelled_interrupts=True,
        UI_ISR_entries=ISR_entries,
        all_mouse_inputs_callbacks_or_IRQ_schedules_proved=False,
        assembly_executed=False, native_execution=False)
    report_name = ('TradeCallbackFirstPressChordVerification.json' if activation_key == 5 else
                   'EquipmentCallbackFirstPressChordVerification.json' if activation_key == 6 else
                   'ShipCallbackFirstPressChordVerification.json' if activation_key == 7 else
                   'ContractCallbackFirstPressChordVerification.json' if activation_key == 4 else
                   'NewsCallbackFirstPressChordVerification.json' if activation_key == 2 else
                   'HelpCallbackFirstPressChordVerification.json' if activation_key == 9 else
                   'MapCallbackFirstPressChordVerification.json' if first_press_chord else
                   'MapCallbackMouseChordVerification.json' if hold_and_chord else 'MapCallbackMouseOriginVerification.json')
    (ROOT / 'Tools/Disasm/Reports' / report_name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('ROM и мышь, активный индекс', activation_key, ':', len(callbacks), 'возвратов callback, адреса',
          [hex(pc) for pc in result['observed_CloseActiveItem_caller_returns']],
          'цепочка Repaint достигнута:', result['callback_returned_to_RepaintItemCore'],
          'последующих найденных ключей:', len(repaints))
    return result


if __name__ == '__main__':
    check()
