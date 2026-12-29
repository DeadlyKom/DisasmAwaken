"""Продажа корабля мышью после исходной ROM-загрузки и открытия панели.

Документация: ../../../Docs/ShipTrade.md#продажа-корабля-исходным-вводом-мыши
Документация: ../../../Docs/StationExit.md#непрерывная-продажа-и-callback-кнопки-вылета
Документация: ../../../Docs/RepaintChain.md#сочетание-кнопок-после-исходной-rom-загрузки
Документация: ../../../Docs/UnclassifiedRanges.md#завершённый-ограничитель-и-первое-чтение-хвоста
Документация: ../../../Docs/UnclassifiedRanges.md#стековая-граница-экранной-процедуры
"""
from hashlib import sha256
from contextlib import nullcontext
import json
from pathlib import Path

import CheckMapCallbackMouseOrigin as opening
from CheckBootBankFileReads import watch_addresses
from skoolkit.simutils import PC, SP, A, F, H, L, D, E, xA


ROOT = Path(__file__).resolve().parents[3]


def check(*, departure_after_sale=False, held_confirm_to_models=False, trace_draw_tail_write=False,
          trace_draw_tail_read=False, trace_draw_stack_boundary=False, draw_observer=None):
    assert not (departure_after_sale and held_confirm_to_models)
    assert not trace_draw_tail_write or held_confirm_to_models
    assert not trace_draw_tail_read or trace_draw_tail_write
    assert not trace_draw_stack_boundary or trace_draw_tail_read
    assert draw_observer is None or trace_draw_stack_boundary
    original_loader = opening.check_intro_transition
    reports = ROOT / 'Tools/Disasm/Reports'
    shared_report = reports / 'ShipCallbackFirstPressChordVerification.json'
    retained = shared_report.read_bytes()
    active = False
    steps = IRQs = 0
    frames, setters, callbacks = [], [], []
    phase = ''
    transaction = {}
    pending_setter = None
    pending_launch_close = None
    launch_entries, launch_action_returns, launch_close_returns = [], [], []
    launch_dispatches, launch_popup_removals = [], []
    latest_launch_dispatch = None
    held_witness = {}
    held_move = None

    class StopHeldMove(Exception):
        pass

    def word(memory, address):
        return memory[address] + 256 * memory[address + 1]

    def owner_key(memory, column, row):
        owner = memory[0x8600 + 32 * row + column]
        if owner == 0:
            return None
        assert 1 <= owner <= 128
        return word(memory, 0x8500 + 2 * (owner - 1))

    def draw_keys(memory):
        assert memory.o7ffd & 7 == 0 and word(memory, 0x9CA6) == 0xF3DE
        keys = []
        for index in range(65):
            pointer = word(memory, 0xF3DE + 2 * index)
            if pointer >> 8 == 1:
                assert len(keys) == len(set(keys)) and len(keys) <= 46
                return keys
            key = word(memory, pointer + 1)
            assert 0 <= key < 46 and word(memory, 0xF0FD + 16 * key + 12) == pointer
            keys.append(key)
        raise AssertionError('Нет ограничителя списка рисования')

    def raw_draw_entries(memory):
        rows = []
        # Наблюдатель читает снимок физического банка, не создавая фиктивных обращений CPU к хвосту.
        bank = memory.banks[0]
        for index in range(140):
            offset = 0x33DE + 2 * index
            pointer = bank[offset] + 256 * bank[offset + 1]
            if pointer >> 8 == 1:
                return rows
            rows.append(dict(pointer=pointer, key=word(memory, pointer + 1)))
        raise AssertionError('Нет ограничителя наблюдаемого списка')

    def loader(*args, **kwargs):
        original_probe = kwargs['cpu_probe']
        original_phase = kwargs['flight_check']

        def probe(cpu):
            original_probe(cpu)
            for opcode, original in enumerate(tuple(cpu.opcodes)):
                def execute(original=original):
                    nonlocal steps, IRQs, pending_setter, pending_launch_close, latest_launch_dispatch, held_move
                    if active and draw_observer is not None and 'screen_stack_boundary' in held_witness:
                        draw_observer(cpu, held_witness)
                        original()
                        return
                    if active:
                        memory, r = cpu.memory, cpu.registers
                        pc = r[PC]
                        assert pc != 0x4200, 'Неожиданный переход в загрузчик станции'
                        steps += 1
                        assert steps < 2000000, (phase, hex(pc))
                        if pc == 0x9AEA:
                            IRQs += 1
                        if held_confirm_to_models and phase.startswith('held_confirm_to_models') and memory.o7ffd & 7 == 0:
                            if trace_draw_stack_boundary and pc == 0xA49F and held_witness.get('captured'):
                                held_witness.setdefault('screen_update_entries', []).append(dict(PC=pc, SP=r[SP]))
                            if trace_draw_stack_boundary and pc == 0xA49F and r[SP] < 0x5B06:
                                # Проверка входа экранной процедуры, три PUSH опускают её рамку в экран.
                                assert bytes(memory[pc:pc + 3]) == bytes.fromhex('e5d5c5')
                                held_witness['screen_stack_boundary'] = dict(PC=pc, SP=r[SP],
                                    entry_opcode_hex='e5d5c5', frame_low_address=r[SP] - 6,
                                    screen_end_exclusive=0x5B00,
                                    completed_appends=len(held_witness['completed_appends']),
                                    list_count=held_witness['completed_appends'][-1]['count'],
                                    stopped_before_frame_PUSH_and_screen_copy=True)
                                if draw_observer is not None:
                                    # Продолжение в том же цикле CPU до границы отдельного наблюдателя.
                                    draw_observer(cpu, held_witness)
                                    original()
                                    return
                                raise StopHeldMove()
                            if trace_draw_tail_read and held_witness.get('first_tail_write') and not held_witness.get('first_tail_read'):
                                # Остановка после первого фактического чтения хвоста инструкцией игры.
                                reads = [item for item in memory.watched_accesses if item[0] == 'read']
                                if reads:
                                    assert len(reads) == 1
                                    assert reads[0] == ('read', 0xF4DE, 0xBE3E)
                                    assert memory[0xBE3E] == 0x4E and pc == 0xBE3F
                                    assert r[SP] == 0x5B5B and r[H] * 256 + r[L] == 0xF4DE
                                    assert bytes(memory.banks[0][0x34DE:0x34E0]) == bytes.fromhex('0101')
                                    assert memory.watched_accesses == [
                                        ('write', 0xF4DE, 0xBE85), ('write', 0xF4DF, 0xBE88),
                                        ('read', 0xF4DE, 0xBE3E)]
                                    held_witness['first_tail_read'] = dict(access=reads[0], after_PC=pc,
                                        opcode_hex='4e', physical_bank=0, value=memory.banks[0][0x34DE],
                                        SP=r[SP], HL=r[H] * 256 + r[L],
                                        marker_hex=bytes(memory.banks[0][0x34DE:0x34E0]).hex(),
                                        accesses=list(memory.watched_accesses))
                                    if not trace_draw_stack_boundary:
                                        raise StopHeldMove()
                            if pc in (0x9ADE, 0x9AE4):
                                held_witness.setdefault('MainLoop_routes', []).append(dict(PC=pc,
                                    current=r[A], previous=r[D], Carry=bool(r[F] & 1),
                                    Active=memory[0x9E78], active_key=word(memory, 0x9E7E)))
                            if pc == 0x9E09:
                                held_witness.setdefault('dispatcher_entries', []).append(dict(
                                    HL=r[H] * 256 + r[L], DE=r[D] * 256 + r[E], A=r[A], F=r[F]))
                            if pc in (0x6774, 0xCBF2):
                                held_witness.setdefault('selected_handler_prefixes', []).append(dict(
                                    PC=pc, A=r[A], F=r[F], Active=memory[0x9E78]))
                            if pc == 0xCBFE and r[D] * 256 + r[E] == 25:
                                held_move = dict(PC=pc, HL=r[H] * 256 + r[L], DE=25,
                                    Active=memory[0x9E78], ShipsRow=memory[0x67D7],
                                    entries=raw_draw_entries(memory))
                            if pc == 0xCC01 and held_move is not None and not held_witness.get('captured'):
                                rows = raw_draw_entries(memory)
                                held_witness.update(captured=True, before_Move=held_move,
                                    after_Move_entries=rows, last_opcode=memory[rows[-1]['pointer']],
                                    PC=pc, SP=r[SP], HL=r[H] * 256 + r[L], DE=r[D] * 256 + r[E],
                                    AF=[r[A], r[F]], Active=memory[0x9E78],
                                    reproduced_nonoriginal_wrapper=(rows[-1]['pointer'] == 0x6774 and rows[-1]['key'] == 0xCBEB))
                                if not trace_draw_tail_write:
                                    raise StopHeldMove()
                            if trace_draw_tail_write and pc == 0xCC01 and held_witness.get('captured'):
                                rows = raw_draw_entries(memory)
                                held_witness.setdefault('completed_appends', []).append(dict(
                                    count=len(rows), SP=r[SP], HL=r[H] * 256 + r[L], DE=r[D] * 256 + r[E]))
                            if trace_draw_tail_write and pc == 0xBE85 and r[H] * 256 + r[L] == 0xF4DE:
                                assert bytes(memory[pc:pc + 2]) == bytes.fromhex('3601')
                                old = memory.banks[0][0x34DE]
                                assert old == 0 and not memory.watched_accesses
                                prefix = [dict(pointer=word(memory, 0xF3DE + 2 * index),
                                               key=word(memory, word(memory, 0xF3DE + 2 * index) + 1))
                                          for index in range(128)]
                                assert sum(item['pointer'] == 0x6774 for item in prefix) == 117
                                before_SP = r[SP]
                                original()
                                assert memory.banks[0][0x34DE] == 1 and r[PC] == 0xBE87
                                assert memory.watched_accesses == [('write', 0xF4DE, 0xBE85)]
                                held_witness['first_tail_write'] = dict(PC=pc, opcode_hex='3601', physical_bank=0,
                                    address=0xF4DE, previous_value=old, written_value=1,
                                    after_PC=r[PC], SP=before_SP, pointer_prefix=prefix,
                                    pointer_words_already_written=128, nonoriginal_pointer_words=117,
                                    next_marker_high_byte=memory.banks[0][0x34DF],
                                    writes_observed=list(memory.watched_accesses))
                                if not trace_draw_tail_read:
                                    raise StopHeldMove()
                                return
                        if memory.o7ffd & 7 == 0 and phase.startswith('launch_without_ship_'):
                            if pc == 0x9DDC:
                                latest_launch_dispatch = dict(frame=len(frames) + 1,
                                    key=r[H] * 256 + r[L], before=draw_keys(memory),
                                    EventEnabled_before=memory[0x9A82], handler_transferred=False)
                                launch_dispatches.append(latest_launch_dispatch)
                            if pc == 0xC873:
                                launch_popup_removals.append(dict(frame=len(frames) + 1,
                                    key=r[D] * 256 + r[E], caller_return=word(memory, r[SP]),
                                    before=draw_keys(memory)))
                            if pc == 0x9DE6:
                                assert latest_launch_dispatch is not None
                                latest_launch_dispatch.update(after=draw_keys(memory), EventEnabled_after=memory[0x9A82])
                            if pc == 0x9E09:
                                assert latest_launch_dispatch is not None
                                latest_launch_dispatch['handler_transferred'] = True
                        if memory.o7ffd & 7 == 6 and pc == 0xC199:
                            assert pending_setter is None
                            assert bytes(memory[pc:pc + 3]) == bytes.fromhex('cd1daa')
                            pending_setter = dict(frame=len(frames) + 1, phase=phase,
                                event=memory[0x983A], mode=r[xA], previous_ship=memory[0x9849])
                        if memory.o7ffd & 7 == 6 and pc == 0xC1A3:
                            assert pending_setter is not None
                            assert bytes(memory[pc:pc + 3]) == bytes.fromhex('324998')
                            pending_setter.update(writer_PC=pc, written_A=r[A])
                            original()
                            assert memory[0x9849] == pending_setter['written_A']
                            setters.append(pending_setter)
                            pending_setter = None
                            return
                        if memory.o7ffd & 7 == 0 and pc == 0x9E8A:
                            callbacks.append(dict(frame=len(frames) + 1, phase=phase,
                                target=word(memory, 0x9E8B), index=word(memory, 0x9E7E), SP=r[SP]))
                            if held_confirm_to_models:
                                callbacks[-1].update(close_caller_return=word(memory, r[SP] + 4),
                                    saved_HL=word(memory, r[SP]), saved_DE=word(memory, r[SP] + 2),
                                    ShipsRow=memory[0x67D7])
                            if word(memory, 0x9E8B) == 0x7E56 and word(memory, 0x9E7E) == 8:
                                assert pending_launch_close is None
                                pending_launch_close = dict(SP=r[SP], saved_HL=word(memory, r[SP]),
                                    saved_DE=word(memory, r[SP] + 2), caller_return=word(memory, r[SP] + 4))
                        if memory.o7ffd & 7 == 0 and pc == 0x7E56:
                            assert bytes(memory[pc:pc + 3]) == bytes.fromhex('cd21cc')
                            launch_entries.append(dict(frame=len(frames) + 1, A=r[A], F=r[F],
                                HL=r[H] * 256 + r[L], DE=r[D] * 256 + r[E], SP=r[SP],
                                return_word=word(memory, r[SP]), ShipIndex=memory[0x9849]))
                        if memory.o7ffd & 7 == 0 and pc == 0x7E59:
                            launch_action_returns.append(dict(frame=len(frames) + 1, A=r[A], F=r[F],
                                Carry=bool(r[F] & 1), next_callback=word(memory, 0xCCA4)))
                        if pending_launch_close is not None and pc == pending_launch_close['caller_return']:
                            assert r[SP] == pending_launch_close['SP'] + 6
                            assert r[H] * 256 + r[L] == pending_launch_close['saved_HL']
                            assert r[D] * 256 + r[E] == pending_launch_close['saved_DE']
                            assert memory[0x9E78] == 0 and word(memory, 0x9E8B) == 0x9A58
                            launch_close_returns.append(dict(frame=len(frames) + 1, PC=pc, SP=r[SP],
                                HL=r[H] * 256 + r[L], DE=r[D] * 256 + r[E],
                                saved_frame=dict(pending_launch_close), Item08_geometry=list(memory[0xF17D:0xF181])))
                            pending_launch_close = None
                    original()
                cpu.opcodes[opcode] = execute

        def mouse_phase(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context):
            nonlocal active, steps, phase
            opening_result = original_phase(cpu, ports, basic_rom, dos_rom, set_rom, mark_context=mark_context)
            memory, mouse = cpu.memory, cpu.tracer
            before_reads = len(mouse.attempts)
            transaction.update(original_ship=memory[0x9849], original_money=word(memory, 0x984E))
            transaction.update(ship_price=word(memory, 0x9803 + 5 * transaction['original_ship']),
                sale_property=memory[0x9806 + 5 * transaction['original_ship']],
                original_capacity=memory[0x9851])
            active = True

            def target(key, first_model_row=False):
                cells = [(c, r) for r in range(24) for c in range(32) if owner_key(memory, c, r) == key]
                assert cells, (phase, 'Элемент не виден', key)
                if first_model_row:
                    y = 8 * memory[0xF0FD + 16 * key + 1] + 28
                    cells = [(c, r) for c, r in cells if r == y // 8]
                    assert cells, (phase, 'Первая строка недоступна', key, y)
                    choice = len(cells) // 2
                    if phase.endswith('_nudge'):
                        choice = min(choice + 1, len(cells) - 1)
                    column, _ = cells[choice]
                    pixels = (8 * column + 4, y)
                else:
                    column, row = cells[len(cells) // 2]
                    pixels = (8 * column + 4, 8 * row + 4)
                return pixels

            def frame(key, buttons, label, first_model_row=False):
                nonlocal steps, phase
                phase = label
                assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 0x10)
                pixels = target(key, first_model_row)
                mouse.x, mouse.y, mouse.buttons = pixels[0] // 2, (-pixels[1] // 2) & 255, buttons
                mouse.release_after_samples, mouse.button_samples = None, []
                steps = 0
                stopped = False
                scope = watch_addresses(cpu, range(0xF4DE, 0x10000), 0) if trace_draw_tail_write else nullcontext(None)
                with scope as tail_accesses:
                    try:
                        cpu.run(0x9A81, 0x9A81, interrupts=True)
                    except StopHeldMove:
                        stopped = True
                    if trace_draw_tail_write:
                        held_witness.setdefault('tail_access_frames', []).append(dict(phase=label, accesses=list(tail_accesses)))
                if not stopped:
                    assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 0x10)
                assert list(memory[0x6307:0x6309]) == list(pixels)
                frames.append(dict(phase=label, key=key, buttons=buttons, pixels=list(pixels),
                    actual_button_samples=mouse.button_samples, instructions=steps,
                    ShipIndex=memory[0x9849], ShipsRow=memory[0x67D7],
                    OwnedMode=memory[0x79DD], Selector=memory[0x6906],
                    money=word(memory, 0x984E), Active=memory[0x9E78],
                    active_key=word(memory, 0x9E7E), callback=word(memory, 0x9E8B)))
                if held_confirm_to_models:
                    frames[-1].update(frame_completed=not stopped, stop_PC=cpu.registers[PC], stop_SP=cpu.registers[SP])
                return not stopped

            def click(key, label, first_model_row=False):
                for count, button in enumerate((255, 255, 253, 255, 255, 255)):
                    frame(key, button, label + '_' + str(count), first_model_row)
                    if label == 'confirm_sale' and memory[0x9849] == 255:
                        break
                    if key == 8 and departure_after_sale and launch_close_returns:
                        break

            click(28, 'sale_mode')
            assert memory[0x79DD] != 0 and memory[0x6906] == 0, frames
            click(25, 'select_row_first', True)
            for attempt in range(4):
                frame(25, 255, 'final_row_hover_' + str(attempt) + ('_nudge' if attempt % 2 == 0 else ''), True)
                if memory[0x67D7] != 255:
                    break
            assert memory[0x67D7] != 255, frames
            transaction['selected_row_before_confirm'] = memory[0x67D7]
            if held_confirm_to_models:
                frame(30, 255, 'confirm_approach_0')
                frame(30, 255, 'confirm_approach_1')
                frame(30, 253, 'confirm_press_and_hold')
                assert memory[0x9E78] == 255 and word(memory, 0x9E7E) == 30 and word(memory, 0x9E8B) == 0x79C7
                held_witness['active_confirm_reached_from_ports'] = True
                for attempt in range(3):
                    if not frame(25, 253, 'held_confirm_to_models_' + str(attempt), True):
                        break
                if not held_witness.get('captured'):
                    frame(25, 252, 'held_confirm_to_models_chord', True)
                held_witness.setdefault('captured', False)
                held_witness.setdefault('reproduced_nonoriginal_wrapper', False)
                # Проверка отличия удержания от нового сочетания, оба пути получены только через мышиные порты.
                routes = held_witness['MainLoop_routes']
                assert [(item['current'], item['previous']) for item in routes] == [(2, 2)] * 3 + [(3, 2)]
                assert all(not item['Carry'] and item['active_key'] == 30 for item in routes)
                selectors = [item['A'] for item in held_witness['selected_handler_prefixes'] if item['PC'] == 0x6774]
                assert selectors[:4] == [0x81] * 3 + [2]
                if not trace_draw_tail_write:
                    assert len(selectors) == 4
                else:
                    repeat_count = 127 if trace_draw_stack_boundary else 117 if trace_draw_tail_read else 116
                    assert selectors[4:] == [0x18] * (repeat_count - 1 if trace_draw_stack_boundary else repeat_count)
                    assert [item['count'] for item in held_witness['completed_appends']] == list(range(12, 12 + repeat_count))
                    assert [item['SP'] for item in held_witness['completed_appends']] == [0x5FF5 - 10 * index for index in range(repeat_count)]
                    assert [item['DE'] for item in held_witness['completed_appends']] == [25] + [0xCC0C] * (repeat_count - 1)
                    assert all(item['HL'] == 0x6774 for item in held_witness['completed_appends'])
                    assert held_witness['first_tail_write']['address'] == 0xF4DE
                    assert all(not item['accesses'] for item in held_witness['tail_access_frames'][:-1])
                    if not trace_draw_tail_read:
                        assert held_witness['tail_access_frames'][-1]['accesses'] == [('write', 0xF4DE, 0xBE85)]
                    if trace_draw_stack_boundary:
                        assert [item['SP'] for item in held_witness['screen_update_entries']] == [0x5FF1 - 10 * index for index in range(127)]
                        boundary = held_witness['screen_stack_boundary']
                        assert (boundary['SP'], boundary['frame_low_address'], boundary['list_count']) == (0x5B05, 0x5AFF, 138)
                assert held_witness['captured'] and held_witness['reproduced_nonoriginal_wrapper']
                assert held_witness['before_Move']['HL'] == 0x6774 and held_witness['before_Move']['DE'] == 25
                assert len(held_witness['before_Move']['entries']) == 11 and len(held_witness['after_Move_entries']) == 12
                assert not any(item['key'] == 25 for item in held_witness['before_Move']['entries'])
                assert held_witness['last_opcode'] == 0xCD and held_witness['SP'] == 0x5FF5 and not held_witness['AF'][1] & 0x40
                trade_closes = [item for item in callbacks if item['phase'].startswith('held_confirm_to_models')]
                assert len(trade_closes) == 1
                assert (trade_closes[0]['target'], trade_closes[0]['index'], trade_closes[0]['close_caller_return'],
                        trade_closes[0]['saved_HL'], trade_closes[0]['saved_DE']) == (0x79C7, 30, 0xCBFE, 0x6774, 25)
                held_witness.update(original_input_origin_proved_in_ROM_CPU_model=True,
                    ordinary_hold_rejected_by_repeat_bit=True, chord_transition_bypasses_repeat_bit=True,
                    stopped_before_repaint_draw_chain=not trace_draw_tail_write)
                transaction.update(final_ship=memory[0x9849], final_money=word(memory, 0x984E),
                    final_capacity=memory[0x9851])
                assert transaction['final_ship'] == 255
                assert transaction['final_money'] == min(65535, transaction['original_money'] + transaction['ship_price'])
                assert transaction['final_capacity'] == (transaction['original_capacity'] if transaction['sale_property'] == 0 else 0)
                assert len(setters) == 1 and setters[0]['previous_ship'] == 6 and setters[0]['written_A'] == 255
                if trace_draw_tail_write:
                    # Связь достигнутого CPU-адреса с неизменённым физическим ресурсом оригинального TRD.
                    source_map_bytes = (reports / 'SourceMap.json').read_bytes()
                    span = next(item for item in json.loads(source_map_bytes) if item['slot'] == 4 and item['offset'] == 0x94DE)
                    assert span['kind'] == 'binary_resource' and span['length'] >= 4
                    resource = (ROOT / span['path']).read_bytes()
                    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
                    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
                    source_entry = next(item for item in manifest['entries'] if item['slot'] == 4)
                    start = source_entry['offset'] + span['offset']
                    assert resource == bytes(span['length']) == disk[start:start + len(resource)]
                    assert sha256(disk).hexdigest() == manifest['sha256']
                    held_witness['first_tail_write'].update(original_slot=4, original_file_offset=0x94DE,
                        source_resource=span['path'], source_resource_sha256=sha256(resource).hexdigest(),
                        source_map_sha256=sha256(source_map_bytes).hexdigest(),
                        reached_error_path_not_global_tail_semantic_classification=True)
                active = False
                assert len(mouse.attempts) == before_reads and pending_setter is None
                stopped_result = dict(opening_result, PC=cpu.registers[PC], SP=cpu.registers[SP], page=memory.o7ffd,
                                      added_UI_stopped_at_Move_result=not trace_draw_tail_write)
                if trace_draw_tail_write:
                    stopped_result['added_UI_stopped_at_first_tail_write'] = not trace_draw_tail_read
                    if trace_draw_tail_read:
                        stopped_result['added_UI_stopped_at_first_tail_read'] = not trace_draw_stack_boundary
                    if trace_draw_stack_boundary:
                        stopped_result['added_UI_stopped_at_screen_stack_boundary'] = True
                return stopped_result
            click(30, 'confirm_sale')
            frame(8, 255, 'after_sale_idle')
            transaction.update(final_ship=memory[0x9849], final_money=word(memory, 0x984E),
                final_capacity=memory[0x9851])
            assert transaction['final_ship'] == 255, (transaction, frames, setters)
            assert transaction['final_money'] == min(65535, transaction['original_money'] + transaction['ship_price'])
            assert transaction['final_capacity'] == (transaction['original_capacity'] if transaction['sale_property'] == 0 else 0)
            assert any(row['event'] == 2 and row['mode'] == 0 for row in setters)
            assert len(setters) == 1 and setters[0]['previous_ship'] == 6 and setters[0]['written_A'] == 255
            assert any(row['target'] == 0x79C7 and row['index'] == 30 for row in callbacks)
            assert pending_setter is None
            if departure_after_sale:
                for attempt in range(3):
                    click(8, 'launch_without_ship_' + str(attempt))
                    if launch_close_returns:
                        break
                assert len(launch_close_returns) == 1 and pending_launch_close is None
                assert len(launch_entries) == len(launch_action_returns) == 2
                assert [(row['A'], row['HL'], row['DE'], row['ShipIndex']) for row in launch_entries] == [
                    (1, 0x7E56, 8, 255), (0, 0x7F11, 8, 255)]
                assert launch_entries[1]['F'] == 0x44 and launch_entries[1]['return_word'] == 0x9E8D
                assert not launch_action_returns[0]['Carry'] and launch_action_returns[1]['Carry']
                assert launch_close_returns[0]['Item08_geometry'] == [6, 4, 20, 10]
                assert memory[0x9849] == 255
                assert len(launch_dispatches) == 2 and all(row['key'] == 8 for row in launch_dispatches)
                first, second = launch_dispatches
                assert first['EventEnabled_before'] == 1 and first['EventEnabled_after'] == 0
                assert not first['handler_transferred'] and 10 in first['before'] and 10 not in first['after']
                assert first['after'] == [key for key in first['before'] if key != 10]
                assert second['before'] == second['after'] and second['EventEnabled_after'] == 1
                assert second['handler_transferred']
                assert len(launch_popup_removals) == 1
                assert launch_popup_removals[0]['key'] == 10 and launch_popup_removals[0]['caller_return'] == 0x9E4B
            active = False
            assert len(mouse.attempts) == before_reads
            return opening_result

        kwargs.update(cpu_probe=probe, flight_check=mouse_phase)
        return original_loader(*args, **kwargs)

    opening.check_intro_transition = loader
    try:
        original_opening = opening.check(first_press_chord=True, activation_key=7)
    finally:
        opening.check_intro_transition = original_loader
        shared_report.write_bytes(retained)
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=original_opening['original_disk_sha256'],
        original_BASIC_intro_station_boot_and_UI_executed=original_opening['original_BASIC_intro_station_boot_and_UI_executed'],
        opening_scenario_sha256=sha256(Path(opening.__file__).read_bytes()).hexdigest(),
        opening_result_sha256=sha256(json.dumps(original_opening, sort_keys=True).encode()).hexdigest(),
        retained_opening_report_sha256=sha256(retained).hexdigest(),
        transaction=transaction, frames=frames, setter_entries=setters, callback_calls=callbacks,
        held_confirm_to_models=held_confirm_to_models, trace_draw_tail_write=trace_draw_tail_write,
        trace_draw_tail_read=trace_draw_tail_read,
        trace_draw_stack_boundary=trace_draw_stack_boundary,
        held_selection_witness=held_witness,
        departure_after_sale=departure_after_sale, launch_entries=launch_entries,
        launch_action_returns=launch_action_returns, launch_close_returns=launch_close_returns,
        launch_dispatches=launch_dispatches, launch_popup_removals=launch_popup_removals,
        copied_station_exit_not_entered=True,
        additional_original_ISR_entries=IRQs, only_mouse_ports_changed_in_added_UI=True,
        no_trade_fields_or_CPU_context_assigned=True, trdos_calls_substituted=False,
        all_trade_routes_or_IRQ_schedules_proved=False,
        assembly_executed=False, native_execution=False)
    report_name = ('ShipSaleDrawStackBoundaryMouseOriginVerification.json' if trace_draw_stack_boundary else
                   'ShipSaleDrawTailReadMouseOriginVerification.json' if trace_draw_tail_read else
                   'ShipSaleDrawTailWriteMouseOriginVerification.json' if trace_draw_tail_write else
                   'ShipSaleHeldSelectionMouseOriginVerification.json' if held_confirm_to_models else
                   'ShipSaleAndLaunchMouseOriginVerification.json' if departure_after_sale
                   else 'ShipSaleMouseOriginVerification.json')
    (reports / report_name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Продажа исходным вводом:', transaction, 'проходов', len(frames), 'ISR', IRQs)
    return result


if __name__ == '__main__':
    check()
