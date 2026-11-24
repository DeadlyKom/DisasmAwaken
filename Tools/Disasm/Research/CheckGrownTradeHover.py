"""Увеличение торговой панели, наведение и запись исходной продажи в порядок карты.

Документация: ../../../Docs/TradePanel.md#наведение-после-исходного-увеличения-панели
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckTrackGeometry import main as grow_panel
from CheckRowHighlight import ROOT, make_context, Simulator, get_registers
from CheckScreenUpdate import PortTrace, put
from CheckMusic import PC, SP
from CheckTradeMapOrderAlias import Memory
from CheckTradePanelHover import make_late_mouse_interrupt
from ProbeShipPreviewCallbacks import Trace, Fixture
from types import SimpleNamespace


def check(real_irq=False, dispatch_click=False, finish_redraw=False):
    assert not dispatch_click or real_irq
    assert not finish_redraw or dispatch_click
    growth, snapshot = grow_panel(trade_panel_growth_only=True, return_growth_memory=True)
    _, _, original_banks = make_context()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == growth['original_disk_sha256']
    lang_entry = next(row for row in manifest['entries'] if row['slot'] == 5)
    lang = disk[lang_entry['offset']:lang_entry['offset'] + lang_entry['allocated_length']]
    profiles = []
    # Проверка обеих развилок повторного попадания на одном и том же результате изменения размера.
    for leaves in (False, True):
        banks = [bank.copy() for bank in original_banks]
        for bank, start in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
            banks[bank][:] = snapshot[start:start + 0x4000]
        banks[6][:len(lang)] = lang
        memory = Memory(banks=banks, out7ffd=0x10)
        cpu = Simulator(memory)
        memory.registers = cpu.registers
        trace = Trace(cpu) if real_irq else PortTrace(cpu)
        cpu.set_tracer(trace)
        if real_irq:
            # Создание исходной таблицы IM2 и перехода 8181 реальными командами загрузчика.
            station_entry = next(row for row in manifest['entries'] if row['slot'] == 4)
            for group in json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()):
                if group['name'] == 'StationBoot':
                    for row in group['instructions']:
                        if 0x4196 <= row['address'] < 0x41B1:
                            raw = bytes.fromhex(row['hex'])
                            offset = station_entry['offset'] + row['offset']
                            assert raw == disk[offset:offset + len(raw)]
                            put(memory, row['address'], raw)
            cpu.run(start=0x4196, stop=0x41B1)
            assert memory[0x8181:0x8184] == [0xC3, 0xEA, 0x9A]
            memory[0x9B62] = memory[0x99B2] = memory[0x9A99] = 0
            put(memory, 0x9A8D, [255, 255])
            put(memory, 0x9A90, [0x58, 0x9A])
            put(memory, 0x9A89, [0x58, 0x9A])
        original_record = bytes(memory[0xF31D:0xF32D])
        assert original_record[:4] == bytes((0, 0, 25, 23))
        assert memory[0x7026:0x7028] == [0, 0]
        put(memory, 0x9CA6, [0, 0xE0])
        put(memory, 0xE000, [0, 0x5F, 0x71, 0x70, 1, 1])
        put(memory, 0x8500, bytes([0x80, 255]) * 128)
        put(memory, 0x8600, bytes(768))
        memory[0x6548], memory[0x6306] = 1, 0x10
        # Подготовка порядка с двумя корректными смещениями, Order01=5 не является номером груза.
        put(memory, 0x9970, [0x22, 0, 5])
        original_order = bytes(memory[0x9970:0x997B])
        steps = 0

        def until(stop):
            nonlocal steps
            previous = None
            for _ in range(200000):
                if cpu.registers[PC] == stop:
                    return previous
                previous = cpu.registers[PC]
                cpu.run()
                steps += 1
            raise AssertionError(('нет завершения', hex(stop), hex(cpu.registers[PC])))

        def call(address, **registers):
            put(memory, 0x7FFE, [255, 63])
            cpu.registers[:] = get_registers(dict(PC=address, SP=0x7FFE, **registers), None, False)
            until(0x3FFF)
            assert cpu.registers[SP] == 0x8000

        # Настройка окна по реально изменённым полям, без повторной записи геометрии.
        x, y, width, height = original_record[:4]
        call(0xC233, BC=(y << 8) | x, DE=(height << 8) | width)
        assert memory[0xAEAB] == 173 and memory[0xAEB3] == 196
        call(0x7154)
        call(0x708E, HL=0)
        hover_rows = memory[0x7063]
        assert hover_rows == 18
        # Подготовка первого попадания, отсутствие прежней полосы задаётся отдельным входным состоянием.
        put(memory, 0x6307, [50, 35])
        memory[0x7068] = 255
        put(memory, 0x7FFE, [255, 63])
        cpu.registers[:] = get_registers(dict(PC=0x6FEE, SP=0x7FFE, IX=0xF31D, IY=0x5C3A,
                                              I=0x80 if real_irq else 0),
                                         {'iff': 1, 'im': 2} if real_irq else None, False)
        previous_pc = until(0xA337)
        assert cpu.registers[4] == 144
        irq_steps = 0
        if real_irq:
            # Изменение координаты выполняет исходный ISR, стенд задаёт только счётчики мыши.
            interrupt = make_late_mouse_interrupt(SimpleNamespace(memory=memory, sim=cpu, trace=trace), leaves,
                                                  moving_counter=220 if dispatch_click else 238)
            interrupt(previous_pc)
            irq_steps = interrupt.observation['steps']
            assert memory[0x6308] == ((19 if dispatch_click else 0) if leaves else 35)
        elif leaves:
            memory[0x6308] = 0
        until(0x3FFF)
        expected = 144 if leaves else 0
        assert memory[0x7068] == expected and cpu.registers[SP] == 0x8000
        assert bytes(memory[0xF31D:0xF32D]) == original_record
        assert memory.o7ffd == memory[0x6306] == 0x10
        assert memory[0x7026:0x7028] == [0, 0]
        assert bytes(memory[0x9970:0x997B]) == original_order
        # Исполнение неизменённой продажи, CargoRow и CargoBase остаются результатом предыдущих вызовов.
        if not dispatch_click:
            memory.out7ffd(0x16)
            memory[0x6306] = 0x16
        memory[0x983A] = 0xA7 if dispatch_click else 10
        memory[0x984A], memory[0x9851] = 255, 200
        put(memory, 0x9852, bytes(60))
        put(memory, 0x988E, bytes(52))
        put(memory, 0x98F6, bytes(14))
        put(memory, 0x984E, bytes(2))
        memory[0x9555 + 2 * expected], memory[0x9556 + 2 * expected] = 1, 1
        put(memory, 0x6E8B, [10, 0])
        put(memory, 0x9CA6, [0xDE, 0xF3])
        put(memory, 0xF3DE, [0x8A, 0x6E, 1, 1])
        memory[0x9A82] = memory[0x6E91] = 0xA7
        if dispatch_click:
            # Настройка штатного выбранного владельца и единственного рисователя перед настоящим кликом.
            put(memory, 0x7072, [34, 0])
            put(memory, 0x9CA6, [0, 0xE0])
            put(memory, 0xE000, [0x71, 0x70, 1, 1])
            put(memory, 0x8500, [34, 0])
            px, py = memory[0x6307:0x6309]
            memory[0x8600 + (py // 8) * 32 + px // 8] = 1
            memory[0x9E78] = 0
            if finish_redraw:
                # Восстановление допустимой геометрии статусной строки из её исходных Saved-полей.
                put(memory, 0xF0FD, memory[0xF105:0xF109])
        memory.order_writes, memory.recording = [], True
        if dispatch_click:
            put(memory, 0x7FFE, [255, 63])
            cpu.registers[:] = get_registers(dict(PC=0x9DBA, SP=0x7FFE, AF=0x0200,
                                                  I=0x80 if finish_redraw else 0),
                                             {'iff':1,'im':2} if finish_redraw else None, False)
            until(0x7044)
            assert cpu.registers[0] == 10 and memory[0x7068] == expected
            until(0x704F)
            assert cpu.registers[SP] == 0x7FFE and memory[0x983A] == 10
        else:
            call(0xC000, IX=0x2468, IY=0x5C3A)
        memory.recording = False
        expected_order = bytearray(original_order)
        if leaves:
            expected_order[2] = 4
            assert memory.order_writes == [dict(PC=0xC6B4, address=0x9972, value=4)]
            assert memory[0x984E:0x9850] == [1, 0]
        else:
            assert memory.order_writes == [] and memory[0x984E:0x9850] == [0, 0]
        assert bytes(memory[0x9970:0x997B]) == expected_order
        assert memory[0x7068] == expected and memory[0x7026:0x7028] == [0, 0]
        assert memory.o7ffd == memory[0x6306] == 0x16
        # Проверка физической записи станции после переключения окна на LANG в банке 6.
        assert bytes(memory.banks[0][0x331D:0x332D]) == original_record
        assert bytes(memory.banks[6][0xA8F:0x1000]) == lang[0xA8F:0x1000]
        post_steps, post_wakeups = 0, 0
        if finish_redraw:
            # Продолжение исходного вызова после LANG, все встретившиеся HALT обслуживает настоящий ISR.
            wake_context = SimpleNamespace(memory=memory, sim=cpu, trace=trace, wakes=0)
            memory.recording = True
            for _ in range(500000):
                if cpu.registers[PC] == 0x3FFF:
                    break
                if memory[cpu.registers[PC]] == 0x76:
                    Fixture.wake(wake_context, cpu.registers[PC])
                else:
                    cpu.run()
                post_steps += 1
            else:
                raise AssertionError(('нет возврата после перерисовки', hex(cpu.registers[PC])))
            memory.recording = False
            post_wakeups = wake_context.wakes
            assert cpu.registers[SP] == 0x8000
            assert memory.o7ffd == memory[0x6306] == 0x10
            assert memory[0x7068] == 255 and memory[0x7063] == 18
            assert bytes(memory[0x9970:0x997B]) == expected_order
            assert bytes(memory.banks[0][0x331D:0x3321]) == original_record[:4]
            assert bytes(memory.banks[6][0xA8F:0x1000]) == lang[0xA8F:0x1000]
            assert len(memory.order_writes) == int(leaves)
        profiles.append(dict(pointer_leaves=leaves, hover_rows=hover_rows,
                             cargo_base=0, cargo_row=expected, default_index=expected,
                             final_Order01=memory[0x9972], trade_writes=memory.order_writes,
                             IRQ_steps=irq_steps,
                             mouse_counter_after=(220 if dispatch_click else 238) if leaves and real_irq else 212 if real_irq else None,
                             stop_PC=cpu.registers[PC], stop_SP=cpu.registers[SP],
                             post_trade_outer_steps=post_steps, post_trade_real_IRQ_wakeups=post_wakeups,
                             final_CargoRow=memory[0x7068],
                             instructions_after_growth=steps))
    result = dict(passed=True, original_disk_sha256=growth['original_disk_sha256'],
                  script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  geometry_model_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckTrackGeometry.py').read_bytes()).hexdigest(),
                  helper_sha256={name: sha256((ROOT / 'Tools/Disasm/Research' / name).read_bytes()).hexdigest()
                                 for name in ('CheckTradePanelHover.py', 'ProbeShipPreviewCallbacks.py',
                                              'CheckTradeMapOrderAlias.py')},
                  profiles=profiles, geometry_from_original_tracker_preserved=True,
                  original_columns_and_hover_executed=True,banked_context_initialized_from_actual_growth_snapshot=True,
                  no_CargoRow144_injected=True, hover_rows_obtained_from_original_draw=True,
                  draw_list_owner_and_external_call_frames_prepared=True,
                  late_pointer_change_injected=not real_irq, IRQ_executed=real_irq,
                  input_port_counters_prepared=real_irq, IRQ_at_prepared_boundary=real_irq,
                  music_disabled_in_IRQ_profile=real_irq,
                  initial_order_and_market_fixture_prepared=True,
                  original_trade_script_executed=True, trade_index_not_reinjected=True,
                  event_dispatch_executed=dispatch_click,
                  stopped_after_LANG_before_post_trade_redraw=dispatch_click and not finish_redraw,
                  post_trade_redraw_and_full_dispatch_return_executed=finish_redraw,
                  assembly_executed=False, native_execution=False)
    report_name = ('GrownTradeClickReturnVerification.json' if finish_redraw else
                   'GrownTradeClickIrqVerification.json' if dispatch_click else
                   'GrownTradeHoverIrqVerification.json' if real_irq else 'GrownTradeHoverVerification.json')
    (ROOT / 'Tools/Disasm/Reports' / report_name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, profiles=profiles)))
    return result


if __name__ == '__main__':
    check()
