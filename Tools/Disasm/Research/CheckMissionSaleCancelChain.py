"""Принятие, продажа и отмена миссии на одной RAM без подстановки активной миссии.

Документация: ../../../Docs/CargoField.md#принятие-продажа-и-отмена-на-одной-памяти
"""
from hashlib import sha256
import argparse
import json
from pathlib import Path

from CheckMissionActionFlow import ROOT, Simulator, OfferWordWatch, make_context
from CheckMissionActionFlow import get_registers, PC, SP, H, L, D, A, F, PortTrace, put
from CheckInsetFrame import bitmap_address


class ContextByteWatch(OfferWordWatch):
    """Наблюдение неизвестных соседних байтов в фиксированном банке 2."""
    context_watch_enabled = False

    @staticmethod
    def context_addresses(index):
        if isinstance(index, int):
            return (index,) if index in (0x9907, 0x9909) else ()
        return tuple(address for address in (0x9907, 0x9909)
                     if address in range(*index.indices(65536)))

    def __getitem__(self, index):
        if self.context_watch_enabled:
            for address in self.context_addresses(index):
                self.context_reads.append([self.cpu.registers[PC], address])
        return super().__getitem__(index)

    def __setitem__(self, index, value):
        if self.context_watch_enabled:
            for address in self.context_addresses(index):
                self.context_writes.append([self.cpu.registers[PC], address])
        super().__setitem__(index, value)


def check(*, resell_after_cancel=False, retry_sale_after_redraw=False):
    assert not (resell_after_cancel and retry_sale_after_redraw)
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {entry['slot']: entry for entry in manifest['entries']}
    station, _, banks = make_context()
    entry = entries[4]
    assert bytes(station) == disk[entry['offset']:entry['offset'] + entry['allocated_length']]
    entry = entries[5]
    lang = disk[entry['offset']:entry['offset'] + entry['allocated_length']]
    banks[6][:len(lang)] = lang
    memory = ContextByteWatch(banks=[bytearray(bank) for bank in banks], out7ffd=0x10)
    cpu = Simulator(memory)
    memory.cpu = cpu
    cpu.set_tracer(PortTrace(cpu))
    # Проверка чувствительности к одиночному байту, пересекающему слову, срезу и записи прежнего значения.
    memory.context_reads, memory.context_writes = [], []
    memory.context_watch_enabled = True
    memory[0x9907]
    memory[0x9906:0x9908]
    memory[0x9908:0x990A]
    assert memory[0x9907] == 0
    memory[0x9907] = 0
    assert [address for _, address in memory.context_reads] == [0x9907, 0x9907, 0x9909, 0x9907]
    assert [address for _, address in memory.context_writes] == [0x9907]
    memory.context_watch_enabled = False
    # Подготовка интерфейсного окружения из существующей модели полного действия миссии.
    memory[0x6306] = 0x10
    memory[0x6548] = 1
    memory[0x9B16] = 0x5A
    put(memory, 0x6307, [50, 100])
    put(memory, 0x8500, bytes([0x80, 255]) * 128)
    put(memory, 0x8600, bytes(768))
    memory[0x9E78] = 0
    put(memory, 0x9CA6, [0, 0xE0])
    put(memory, 0xE000, [0xC5, 0x6F, 1, 1])
    for address, value in ((0xF0FD, [0, 0, 31, 5, 0, 0]),
                           (0xF2ED, [6, 10, 11, 4, 0, 4]),
                           (0xF2FD, [3, 5, 26, 18, 0, 4]),
                           (0xF31D, [4, 9, 24, 12, 1, 5]),
                           (0x7072, [34, 0]), (0x6E8B, [10, 0]),
                           (0x7F36, [0, 0]), (0x6FC6, [31, 0]), (0xAA86, [32, 0])):
        put(memory, address, value)
    # Подготовка торговли до принятия, поля количества, загрузки и вместимости остаются исходными.
    put(memory, 0x7026, [0, 0])
    memory[0x7068] = 0
    memory[0x984A] = 255
    put(memory, 0x984E, (2000).to_bytes(2, 'little'))
    memory[0x9555], memory[0x9556] = 10, 5
    assert bytes(memory[0x983F:0x9843]).hex() == '384bf34a'
    assert bytes(memory[0x98B0:0x98B4]).hex() == '394b0600'
    assert memory[0x98BE] == 15
    assert memory[0x99A3] == memory[0x9852] == 0
    assert (memory[0x9850], memory[0x9851]) == (13, 50)
    states, execution = [], []

    def snapshot(stage):
        states.append(dict(stage=stage, active=memory[0x99A3], quantity=memory[0x9852],
            used_tonnage=memory[0x9850], capacity=memory[0x9851],
            CargoRow=memory[0x7068],
            money=int.from_bytes(bytes(memory[0x984E:0x9850]), 'little'),
            current_key=bytes(memory[0x983F:0x9843]).hex(),
            offer_key=bytes(memory[0x98B0:0x98B4]).hex(), required=memory[0x98BE]))

    def execute(stage, entry):
        # Подготовка входа действия и обычного возврата, игровые поля миссии и груза не изменяются.
        if entry == 0x6E9C:
            memory[0x6F54] = 1
        put(memory, 0x7FFE, [255, 63])
        cpu.registers[:] = get_registers(dict(PC=entry, SP=0x7FFE, HL=0x1357, DE=31,
            BC=0x36C9, AF=0x0144, IX=0x2468, IY=0x5C3A), None, False)
        halts, cancel_context, scripts, trade_events = 0, None, 0, []
        owned_marks, pending_mark = [], None
        context_before = bytes(memory[address] for address in (0x9907, 0x9909))
        memory.context_reads, memory.context_writes = [], []
        memory.context_watch_enabled = True
        for steps in range(700000):
            pc = cpu.registers[PC]
            if pc == 0x3FFF:
                break
            if pc == 0x6F5D:
                cancel_context = [cpu.registers[H], cpu.registers[D]]
            if pc == 0x7044:
                trade_events.append(cpu.registers[A])
            if pc == 0x712D:
                # Проверка глифа пометки и физического количества перед исходным CALL рисователя.
                address = (cpu.registers[H] * 256 + cpu.registers[L] - 1) & 65535
                assert cpu.registers[A] == 0xFE and memory[0x6320] == 134
                assert memory[0xAEBF] == memory[0xAECB] == 0
                x, y = memory[0xAEBB] + memory[0x6320], memory[0xAEC7] + memory[0x6321]
                assert 0 <= x <= 248 and 0 <= y <= 184
                glyph = bytes(memory[0x91F0:0x91F8])
                assert glyph == bytes.fromhex('0000007070700000')
                expected = bytearray(memory[0x4000:0x5B00])
                # Расчёт независимого XOR только восьми строк пометки в фактическом окне.
                for row, bits in enumerate(glyph):
                    for bit in range(8):
                        if bits & (128 >> bit):
                            expected[bitmap_address(y + row, (x + bit) // 8) - 0x4000] ^= 128 >> ((x + bit) & 7)
                pending_mark = dict(quantity_address=address, quantity=memory[address],
                    cursor_x=134, cursor_y=memory[0x6321], pixel_x=x, pixel_y=y,
                    glyph_hex=glyph.hex(), expected_bitmap=expected)
            if pc == 0x7130 and pending_mark is not None:
                assert cpu.registers[A] == 0 and cpu.registers[F] == 0x45
                assert bytes(memory[0x4000:0x5B00]) == pending_mark.pop('expected_bitmap')
                owned_marks.append(dict(**pending_mark, glyph_return_AF=0x0045,
                    full_bitmap_matches_independent_single_glyph_XOR=True))
                pending_mark = None
            if pc == 0xC000 and memory.o7ffd & 7 == 6:
                scripts += 1
            if memory[pc] == 0x76:
                assert pc in (0xC089, 0x6F3A, 0x6F3B, 0x6F9A, 0x6F9B)
                cpu.registers[PC] += 1
                halts += 1
            else:
                cpu.run()
        else:
            raise AssertionError(('instruction_limit', stage, hex(cpu.registers[PC])))
        assert cpu.registers[SP] == 0x8000
        assert pending_mark is None
        memory.context_watch_enabled = False
        assert not memory.context_reads and not memory.context_writes
        assert bytes(memory[address] for address in (0x9907, 0x9909)) == context_before
        execution.append(dict(stage=stage, entry=entry, instructions_or_halt_wakeups=steps,
            explicit_halt_wakeups=halts, LANG_entries=scripts, cancel_H_D=cancel_context,
            trade_events=trade_events, owned_marks=owned_marks,
            unknown_context_reads=memory.context_reads, unknown_context_writes=memory.context_writes))

    snapshot('initial')
    execute('accept', 0x6E9C)
    snapshot('accepted')
    assert (memory[0x99A3], memory[0x9852], memory[0x9850]) == (1, 15, 28)
    # Продажа через исходный callback, код события, выбор банка и перерисовка выполняются самой игрой.
    execute('sell_callback', 0x7D63)
    assert execution[-1]['trade_events'] == [11] and execution[-1]['LANG_entries'] == 1
    assert memory[0x6306] == memory.o7ffd == 0x10 and memory[0x7068] == 0
    snapshot('sold')
    assert (memory[0x99A3], memory[0x9852], memory[0x9850]) == (1, 0, 13), states[-1]
    assert states[-1]['money'] == 2075
    execute('cancel', 0x6E9C)
    snapshot('cancelled')
    assert execution[-1]['cancel_H_D'] == [255, 75]
    assert memory[0x99A3] == 0 and memory[0x9852] == 0xF1
    assert (memory[0x9850], memory[0x9851], states[-1]['money']) == (126, 50, 1075)
    assert memory[0x7068] == 0
    if not resell_after_cancel:
        # Самостоятельная перерисовка панели сбрасывает выбранную строку, это отдельное продолжение цепочки.
        execute('redraw_after_cancel', 0x7071)
        assert len(execution[-1]['owned_marks']) == 1
        assert execution[-1]['owned_marks'][0]['quantity_address'] == 0x9852
        assert execution[-1]['owned_marks'][0]['quantity'] == 0xF1
        assert memory[0x9852] == 0xF1 and memory[0x7068] == 255
        snapshot('redrawn_after_cancel')
    resale_results = []
    if resell_after_cancel or retry_sale_after_redraw:
        # Повторный вход исходного callback без подстановки количества или выбранной строки.
        for number in (1, 2):
            before_quantity = memory[0x9852]
            before_money = int.from_bytes(bytes(memory[0x984E:0x9850]), 'little')
            before_stock, price = memory[0x9555], memory[0x9556]
            before_row = memory[0x7068]
            assert before_quantity & 128 and price == 5 and before_stock & 128 == 0
            assert before_row == (255 if retry_sale_after_redraw else 0)
            execute(f'retry_sale_after_cancel_{number}', 0x7D63)
            snapshot(f'after_sale_retry_{number}')
            expected_stock = before_stock if retry_sale_after_redraw else (
                127 if before_stock + before_quantity >= 256 else (before_stock + before_quantity) & 127)
            assert memory[0x9852] == (before_quantity if retry_sale_after_redraw else before_quantity & 128)
            assert states[-1]['money'] == before_money + (0 if retry_sale_after_redraw else price * before_quantity)
            assert memory[0x9555] == expected_stock
            if retry_sale_after_redraw:
                assert execution[-1]['trade_events'] == [] and execution[-1]['LANG_entries'] == 0
                assert execution[-1]['owned_marks'] == [] and memory[0x7068] == 255
            else:
                assert execution[-1]['trade_events'] == [11] and execution[-1]['LANG_entries'] == 1
                assert len(execution[-1]['owned_marks']) == 1 and memory[0x7068] == 0
                assert execution[-1]['owned_marks'][0]['quantity'] == 128
            assert memory[0x99A3] == 0 and memory[0x9851] == 50
            resale_results.append(dict(number=number, quantity_before=before_quantity,
                money_before=before_money, stock_before=before_stock, price=price,
                quantity_after=memory[0x9852], money_after=states[-1]['money'],
                stock_after=memory[0x9555], expected_stock=expected_stock,
                CargoRow_before=before_row, CargoRow_after=memory[0x7068],
                sale_skipped_before_LANG=retry_sale_after_redraw))
        assert [row['money_after'] for row in resale_results] == (
            [1075, 1075] if retry_sale_after_redraw else [2280, 2920])
    assert bytes(memory.banks[6][0xA8F:len(lang)]) == lang[0xA8F:]
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_source_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
            for name in ('CheckMissionActionFlow.py', 'CheckRowHighlight.py', 'CheckScreenUpdate.py',
                         'CheckInsetFrame.py')},
        same_memory_object=True, states=states, execution=execution,
        mission_active_cargo_and_used_tonnage_not_reassigned_after_initialization=True,
        initial_mission_active_cargo_and_keys_from_original_station=True,
        original_UsedTonnage_13_and_Capacity_50_preserved_at_start=True,
        action_entries_UI_row_graphics_tables_market_price_skimmer_and_money_prepared=True,
        sale_callback_sets_event_and_pages_and_executes_full_redraw=True,
        sale_callback_entry_forced_not_mouse_selected=True,
        full_mission_action_and_real_LANG_and_drawers_executed=True,
        resell_after_cancel=resell_after_cancel, resale_results=resale_results,
        retry_sale_after_redraw=retry_sale_after_redraw,
        LANG_script_bytes_after_A8F_unchanged=True, independent_full_bitmap_oracle=False,
        post_cancel_trade_panel_owned_FE_matches_independent_single_glyph_bitmap=True,
        unknown_context_bytes=dict(addresses=[0x9907, 0x9909], bank=2,
            scalar_slice_and_same_value_store_observer_controls_passed=True,
            executed_stages=len(execution), accesses_in_executed_stages=0, values_preserved=True,
            globally_unused_proved=False),
        IRQ_executed=False, HALT_wakeups_explicit=True, native_execution=False,
        assembly_executed=False, cargo_bit7_global_gameplay_purpose_proved=False)
    report_name = ('MissionSaleCancelResellChainVerification.json' if resell_after_cancel else
                   'MissionSaleCancelSaleRetryVerification.json' if retry_sale_after_redraw else
                   'MissionSaleCancelChainVerification.json')
    (reports / report_name).write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, states=states, resale_results=resale_results), ensure_ascii=False))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--resell-after-cancel', action='store_true')
    parser.add_argument('--retry-sale-after-redraw', action='store_true')
    args = parser.parse_args()
    check(resell_after_cancel=args.resell_after_cancel, retry_sale_after_redraw=args.retry_sale_after_redraw)
