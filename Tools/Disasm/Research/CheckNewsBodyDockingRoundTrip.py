"""Проверяет ненулевое тело NEWS при вылете, гиперпереходе и стыковке.

Документация: ../../../Docs/StationNewsTransfer.md#ненулевое-тело-news-при-полном-возврате
"""
from collections import Counter
from contextlib import redirect_stdout
from functools import partial
from hashlib import sha256
import io
import json
from unittest.mock import patch

import CheckActionStationTemplateFlight as flight
from CheckAuxiliaryMarkerDockingRoundTrip import install
from CheckBootBankFileReads import check_intro_transition
from CheckStationFlightCycle import DISK, ROOT, payload


STATION = range(0x98BF, 0x98C6)
FLIGHT = range(0x9C41, 0x9C48)
BUFFER = range(0x4084, 0x408B)
TRANSFERS = ((0x7EB0, STATION, BUFFER), (0x4240, BUFFER, FLIGHT), (0x421E, FLIGHT, BUFFER),
             (0x423E, BUFFER, FLIGHT), (0xDD09, FLIGHT, BUFFER), (0x4229, BUFFER, STATION))


def inspect():
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    symbols = json.loads((ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes())
    original = payload(4)[STATION.start - 0x6000:STATION.stop - 0x6000]
    assert original == bytes.fromhex('01 00 00 00 00 00 01')

    def profile(record):
        events, outcome = Counter(), {}

        def watch(cpu, *args, **kwargs):
            memory = cpu.memory
            bank = memory.banks[2]
            extent = slice(STATION.start - 0x8000, STATION.stop - 0x8000)
            assert bytes(bank[extent]) == original
            bank[extent] = record
            install(cpu, events, {*STATION, *FLIGHT, *BUFFER})
            check_news = partial(flight.open_news_after_docking, expected_news=record)
            with patch.object(flight, 'open_news_after_docking', check_news):
                result = flight.check_route(cpu, *args, **kwargs, symbols=symbols, dock=True)
            assert bytes(bank[extent]) == record
            outcome.update(screen_sha256=sha256(bytes(memory.banks[5][:0x1B00])).hexdigest(),
                           registers=list(cpu.registers), page=memory.o7ffd)
            return result

        with redirect_stdout(io.StringIO()):
            route = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=watch)['flight_transition']
        assert route['hyperjump']['accepted'] and route['docking']['docking_frame'] == 246
        for pc, source, destination in TRANSFERS:
            for value, read_at, write_at in zip(record, source, destination, strict=True):
                assert events['read', pc, read_at, value] == events['write', pc, write_at, value] == 1
        docking = route['docking']
        transferred = docking['news_and_order']['restored_hex']
        panel = docking['station_news_panel_after_docking']
        assert bytes.fromhex(panel['restored_NEWS_hex']) == record
        assert bytes.fromhex(transferred)[:7] == record and panel['NEWS_body_accesses'] == 0
        panel['restored_NEWS_hex'] = (record[:1] + original[1:]).hex()
        docking['news_and_order']['restored_hex'] = transferred[:2] + original[1:].hex() + transferred[14:]
        outcome['route'] = route
        return outcome

    sample = bytes.fromhex('13 38 4B FA 44 02')
    baseline = profile(original)
    variant = profile(original[:1] + sample)
    assert baseline == variant
    zero_selector = profile(b'\x00' + original[1:])
    zero_variant = profile(b'\x00' + sample)
    assert zero_selector == zero_variant
    result = baseline['route']['docking']['station_news_panel_after_docking']
    zero_panel = zero_selector['route']['docking']['station_news_panel_after_docking']
    assert zero_panel['text_reads'] != result['text_reads']
    assert zero_panel['open_panel_screen_banks_sha256'] == result['open_panel_screen_banks_sha256']
    zero_screen = zero_panel['drawn_panel_screen_banks_sha256']
    one_screen = result['drawn_panel_screen_banks_sha256']
    assert zero_screen[5] != one_screen[5] and zero_screen[7] == one_screen[7]
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                body_original_hex=original[1:].hex(), body_test_hex=sample.hex(),
                initial_body_changed_in_station_RAM_only=True, unchanged_message_selector=1,
                verified_transfers=[dict(PC=pc, source=source.start + 1, destination=target.start + 1, body_bytes=6)
                                    for pc, source, target in TRANSFERS],
                both_valid_selectors_copied_at_each_transfer=True,
                selector_zero_prepared_in_station_RAM=True,
                open_panel_screen_matches_between_selectors=True,
                drawn_visible_screen_differs_between_selectors=True,
                selector_zero_panel=zero_panel, selector_one_panel=result,
                reached_same_hyperjump_and_docking_frame=True, docking_frame=246,
                final_registers_and_bitmap_match=True, bitmap_and_attributes_sha256=baseline['screen_sha256'],
                panel_selector_reads=result['selector_reads'], panel_body_accesses=result['NEWS_body_accesses'],
                current_gameplay_role_beyond_roundtrip_proved=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/NewsBodyDockingRoundTripVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверено шесть копирований NEWS, гиперпереход, стыковка и панель новостей')
