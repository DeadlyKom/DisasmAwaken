"""Связывает три фиксированные цены генератора с исходными сделками LANG.

Документация: ../../../Docs/MarketGeneration.md#сделки-по-трём-фиксированным-ценам
"""

from collections import Counter
import argparse
from contextlib import redirect_stdout
from hashlib import sha256
import io
from itertools import product
import json
from pathlib import Path
from unittest.mock import patch

from CheckAuxiliaryMarkerDockingRoundTrip import install
from CheckOriginalTradeScript import LangWorkspaceMemory, PortTrace, Simulator, get_registers, make_context, put, reference
from CheckStationFlightCycle import DISK, ROOT, payload
from CheckWorldSignature import signature
from skoolkit.simutils import SP


SKIPPED_RULE_FIELDS = (0x94F7, 0x94F8, 0x94F9, 0x954F, 0x9551, 0x9553, 0x9554)


def inspect():
    station, _, baseline = make_context()
    assert bytes(station) == payload(4)
    lang = payload(5)
    baseline[6][:len(lang)] = lang
    prices = (0x954E, 0x9550, 0x9552)
    rows = (27, 28, 29)
    keys = [(first, 0x44FA, variant) for first, variant in product((0x4B38, 0x4738, 0x4937), (0, 1))
            if (info := signature(first, 0x44FA, variant))['result'] and info['major'] != 4]
    assert len(keys) >= 2
    outcomes = []
    initial = get_registers(dict(SP=0x7FFE), None, False)
    for (first, second, variant), index, event in product(keys, rows, (9, 10, 11)):
        memory = LangWorkspaceMemory(banks=[bank.copy() for bank in baseline], out7ffd=0x10)
        cpu = Simulator(memory)
        cpu.set_tracer(PortTrace(cpu))
        memory.registers = cpu.registers
        accesses = Counter()
        special_market = range(0x958B, 0x9591)
        install(cpu, accesses, {*SKIPPED_RULE_FIELDS, *prices, *special_market})
        put(memory, 0x983F, first.to_bytes(2, 'little') + second.to_bytes(2, 'little') + bytes((variant,)))
        put(memory, 0x7FFE, (0xFF, 0x3F))
        memory[0x6306] = 0x10
        cpu.registers[:] = initial
        cpu.run(0xA91B, 0x3FFF)
        assert {address for _, _, address, _ in accesses if address not in special_market} == set(prices)
        assert bytes(memory[0x958B:0x9591]) == bytes.fromhex('00E600F000FA')
        price_address = 0x9556 + 2 * index
        price = memory[price_address]
        stock_address = price_address - 1
        cargo_address = 0x9852 + 2 * index
        # Подготовленные средства и груз, рыночная строка получена генератором.
        cargo, money = (0 if event == 9 else 3), 2000
        put(memory, 0x9852, bytes(60))
        put(memory, 0x988E, bytes(52))
        put(memory, 0x98F6, bytes(14))
        put(memory, 0x984E, money.to_bytes(2, 'little'))
        put(memory, 0x6E8B, (10, 0))
        put(memory, 0x9CA6, (0xDE, 0xF3))
        put(memory, 0xF3DE, (0x8A, 0x6E, 1, 1))
        memory[cargo_address], memory[0x9851], memory[0x984A] = cargo, 255, 255
        memory[0x983A], memory[0x7026], memory[0x7068] = event, 0, index
        memory[0x6306] = 0x16
        memory.out7ffd(0x16)
        cpu.registers[:] = initial
        accesses.clear()
        cpu.run(0xC000, 0x3FFF)
        assert all(address in (stock_address, price_address) for _, _, address, _ in accesses)
        price_readers = {pc for mode, pc, address, value in accesses
                         if mode == 'read' and address == price_address and value == price}
        assert price_readers and cpu.registers[SP] == 0x8000
        actual = (memory[stock_address], memory[cargo_address], int.from_bytes(bytes(memory[0x984E:0x9850]), 'little'))
        assert actual == reference(event, 0, cargo, price, money, 0, 255)[:3]
        outcomes.append(dict(key=[first, second, variant], row=index, event=event, generated_price=price,
                             actual_price_readers=sorted(price_readers),
                             final_market_quantity=actual[0], final_cargo=actual[1], final_credits=actual[2]))
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(), cases=len(outcomes),
                skipped_rule_addresses=SKIPPED_RULE_FIELDS, outcomes=outcomes, original_markets_and_LANG_executed=True,
                actual_mouse_selection_executed=False, assembly_executed=False, native_execution=False)


def inspect_mouse():
    import CheckMapCallbackMouseOrigin as opening
    from CheckBootBankFileReads import watch_addresses
    from CheckStationTradeSavedTailMouse import owner_at, word
    from skoolkit.simutils import PC

    original_boot = opening.check_intro_transition
    opening_report = ROOT / 'Tools/Disasm/Reports/TradeCallbackFirstPressChordVerification.json'
    prior_report = opening_report.read_bytes()
    write_text = Path.write_text
    observed = {}

    def follow(cpu, mouse):
        memory = cpu.memory
        column, row, _, height = memory[0xF0FD + 16 * 34:0xF101 + 16 * 34]
        x = column * 8 + 156
        top = row * 8
        scroll_y = top + 8 * height - 6
        assert owner_at(memory, x, scroll_y) == 34
        frames = []
        steps = 0
        skipped_accesses = Counter()
        install(cpu, skipped_accesses, set(SKIPPED_RULE_FIELDS))

        for opcode, operation in enumerate(tuple(cpu.opcodes)):
            def bounded(operation=operation):
                nonlocal steps
                steps += 1
                assert steps <= 1000000, (len(frames), mouse.x, mouse.y, mouse.buttons,
                                          hex(cpu.registers[PC]), word(memory, 0x7026))
                return operation()
            cpu.opcodes[opcode] = bounded

        def frame(y, buttons, release=None, *, pixel_x=x):
            nonlocal steps
            steps = 0
            mouse.x, mouse.y = pixel_x // 2, (-y // 2) & 255
            mouse.buttons, mouse.release_after_samples, mouse.button_samples = buttons, release, []
            cpu.run(0x9A81, 0x9A81, interrupts=True)
            assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 0x10)
            frames.append(dict(x=pixel_x, y=y, buttons=buttons, base=word(memory, 0x7026),
                               hover_row=memory[0x7068], money=word(memory, 0x984E)))

        for _ in range(3):
            frame(scroll_y, 255)
        bases = [word(memory, 0x7026)]
        for _ in range(27):
            frame(scroll_y, 254, 10)
            for _ in range(3):
                frame(scroll_y, 255)
            bases.append(word(memory, 0x7026))
            if 0 < bases[-1] == bases[-2]:
                break
        assert 0 < bases[-1] == bases[-2], bases
        end = bases[-1]
        purchases = []
        for index in (27, 28, 29):
            y = top + 36 + 8 * (index - end)
            assert owner_at(memory, x, y) == 34, (index, end, y)
            for _ in range(3):
                frame(y, 255)
            assert memory[0x7068] + word(memory, 0x7026) == index, (index, frames[-1])
            address = 0x9852 + index * 2
            price = memory[0x9556 + 2 * index]
            money, cargo = word(memory, 0x984E), memory[address]
            with watch_addresses(cpu, {address: 2}, 2) as events:
                frame(y, 253, 8 if index == 29 else None)
            assert ('write', address, 0xC6B4) in events
            assert memory[address] == cargo + 1 and word(memory, 0x984E) == money - price
            purchases.append(dict(index=index, price=price, address=address, before=cargo,
                                  after=memory[address], before_credits=money, after_credits=word(memory, 0x984E)))
        visible = []
        for y in range(top + 32, min(top + 8 * height, 192), 2):
            if not memory[0x8600 + 32 * (y // 8) + x // 8] or owner_at(memory, x, y) != 34:
                continue
            frame(y, 255)
            assert word(memory, 0x7026) == end
            if memory[0x7068] != 255:
                visible.append(dict(y=y, index=end + memory[0x7068]))
        assert visible
        sales = []
        sell_x = column * 8 + 120
        for purchase in purchases:
            index, address, price = purchase['index'], purchase['address'], purchase['price']
            y = top + 36 + 8 * (index - end)
            assert owner_at(memory, sell_x, y) == 34
            for _ in range(3):
                frame(y, 255, pixel_x=sell_x)
            assert memory[0x7068] + word(memory, 0x7026) == index
            stock_address = 0x9555 + 2 * index
            money = word(memory, 0x984E)
            assert (memory[stock_address], memory[address]) == (0, 1)
            watched = dict.fromkeys((address, stock_address), 2)
            with watch_addresses(cpu, watched, watched) as events:
                frame(y, 253, 8, pixel_x=sell_x)
            assert memory[0x983A] == 10
            assert (memory[stock_address], memory[address], word(memory, 0x984E)) == (1, 0, money + price)
            cpu_writes = [[pc, target] for kind, target, pc in events if kind == 'write']
            assert sorted(target for _, target in cpu_writes) == sorted(watched)
            sales.append(dict(index=index, price=price, stock_address=stock_address, cargo_address=address,
                              before_credits=money, after_credits=word(memory, 0x984E), writes=cpu_writes))
        assert not skipped_accesses and word(memory, 0x984E) == 2000
        observed.update(bases=bases, frames=frames, purchases=purchases,
                        hover_at_scroll_limit=visible, panel_height_in_cells=height,
                        sales=sales, skipped_rule_addresses=SKIPPED_RULE_FIELDS, skipped_rule_accesses=0)

    def boot(*args, flight_check, **kwargs):
        def watch(cpu, *rom_args, **options):
            result = flight_check(cpu, *rom_args, **options)
            follow(cpu, cpu.tracer)
            return result

        return original_boot(*args, flight_check=watch, **kwargs)

    def preserve(path, data, *args, **kwargs):
        if path == opening_report:
            return len(data)
        return write_text(path, data, *args, **kwargs)

    with (patch.object(opening, 'check_intro_transition', boot),
          patch.object(Path, 'write_text', preserve), redirect_stdout(io.StringIO())):
        opened = opening.check(first_press_chord=True, activation_key=5)
    assert opening_report.read_bytes() == prior_report and observed
    return dict(passed=True, original_disk_sha256=opened['original_disk_sha256'],
                **observed, input_ports_only=True, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mouse', action='store_true')
    args = parser.parse_args()
    result = inspect_mouse() if args.mouse else inspect()
    filename = 'SpecialMarketMouseVerification.json' if args.mouse else 'GeneratedSpecialMarketRowsVerification.json'
    report = ROOT / 'Tools/Disasm/Reports' / filename
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
