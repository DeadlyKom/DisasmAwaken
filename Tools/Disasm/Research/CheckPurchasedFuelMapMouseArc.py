"""Первые дуги после покупки топлива и штатного ввода мышью.

Документация: ../../../Docs/ArcWorkspace.md#первая-дуга-при-открытии-мышью-с-купленным-топливом
"""
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
from unittest.mock import patch

import CheckMapCallbackMouseOrigin as mouse
from CheckBootBankFileReads import watch_addresses
from CheckPurchasedFuelMapQuadrant import BANKS, QUADRANT, RADIUS
from CheckPurchasedHyperJump import purchase
from CheckStationFlightCycle import DISK, ROOT, payload
from CheckStationMapStackOrigin import observer_controls
from skoolkit.simutils import PC, SP


def inspect():
    original_loader = mouse.check_intro_transition
    original_writer = Path.write_text
    previous_report = ROOT / 'Tools/Disasm/Reports/MapCallbackFirstPressChordVerification.json'
    previous = previous_report.read_bytes()
    karta = payload(7)
    assert karta[QUADRANT - 0xC000:RADIUS - 0xC000 + 1] == bytes.fromhex('0F 28')
    assert karta[0x09E:0x0A4] == bytes.fromhex('32 AD DF CD C3 DF')

    def preserve_report(path, data, *args, **kwargs):
        return len(data) if path == previous_report else original_writer(path, data, *args, **kwargs)

    def profile(stock, initial_quadrant):
        trace = {}

        def boot(*args, **kwargs):
            input_route = kwargs['flight_check']

            def route(cpu, ports, basic, dos, set_rom, *, mark_context):
                assert not trace and not mark_context
                memory = cpu.memory
                before_purchase = cpu.registers.copy()
                banks_before_purchase = [bytes(bank) for bank in memory.banks]
                prices, _ = purchase(cpu, (0, stock))
                fuel = bytes(memory[0x988E:0x9890])
                assert fuel == bytes((0, stock))
                # Прямые вызовы LANG меняют интерфейс, для кадрового опыта переносится только запас.
                for bank, previous_bank in zip(memory.banks, banks_before_purchase, strict=True):
                    bank[:] = previous_bank
                cpu.registers[:] = before_purchase
                memory.banks[2][0x188E:0x1890] = fuel
                arc = memory.banks[1]
                assert bytes(arc[QUADRANT - 0xC000:RADIUS - 0xC000 + 1]) == bytes.fromhex('0F 28')
                arc[QUADRANT - 0xC000] = initial_quadrant
                with watch_addresses(cpu, BANKS, BANKS) as accesses:
                    result = input_route(cpu, ports, basic, dos, set_rom, mark_context=mark_context)
                assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 0x10)
                first = next(event for event in accesses if event[1] == QUADRANT)
                assert first == ('write', QUADRANT, 0xC09E)
                observed = Counter(accesses)
                assert observed['read', RADIUS, 0xDFD8] == observed['write', QUADRANT, 0xC09E] > 0
                assert arc[RADIUS - 0xC000] == 3 * stock
                quadrant_reads = {(pc, count) for (kind, address, pc), count in observed.items()
                                  if kind == 'read' and address == QUADRANT}
                writes = observed['write', QUADRANT, 0xC09E]
                assert quadrant_reads == (set() if stock == 2 else {(0xDFE6, writes), (0xE20C, 2 * writes)})
                trace.update(purchased_stock=stock, fuel_price=prices[1], radius=3 * stock,
                             arc_reads_and_writes=accesses, final_quadrant=arc[QUADRANT - 0xC000],
                             final_registers=list(cpu.registers), final_ram_sha256=sha256(
                                 b''.join(bytes(bank) for bank in memory.banks)).hexdigest())
                return result

            return original_loader(*args, **(kwargs | {'flight_check': route}))

        with patch.object(mouse, 'check_intro_transition', boot), patch.object(Path, 'write_text', preserve_report), \
                redirect_stdout(io.StringIO()):
            origin = mouse.check(first_press_chord=True)
        assert origin['passed'] and trace and previous_report.read_bytes() == previous
        trace['input_frames'] = origin['frames']
        return trace

    small = profile(2, 0x0F)
    visible = profile(3, 0x0F)
    changed = profile(3, 0xFF)
    assert visible == changed
    path = ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom'
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                original_station_callback_executed=True, purchased_fuel_written_by_original_LANG=True,
                fuel_market_entry_prepared=True, only_fuel_bytes_carried_into_mouse_run=True,
                original_quadrant=0x0F, variant_quadrant=0xFF,
                trace_and_final_state_equal_for_changed_quadrant=True,
                observer_controls=observer_controls(path.read_bytes(), BANKS),
                profiles=[small, visible], native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/PurchasedFuelMapMouseArcVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверено открытие карты мышью с радиусами 6 и 9, включая изменённый исходный квадрант')
