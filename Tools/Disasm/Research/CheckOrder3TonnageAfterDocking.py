"""Ненулевые количества Order3 и их вклад в тоннаж после стыковки.

Документация: ../../../Docs/StationOrderCompatibleSlots.md#вклад-трёх-количеств-после-стыковки
"""
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from unittest.mock import patch

import CheckActionStationTemplateFlight as flight
from CheckAuxiliaryMarkerDockingRoundTrip import install
from CheckBootBankFileReads import check_intro_transition
from CheckStationFlightCycle import DISK, ROOT, payload


SECONDARY_STATION = range(0x98F6, 0x9904)
SECONDARY_ACTION = range(0x9C78, 0x9C86)
SECONDARY_BUFFER = range(0x40BB, 0x40C9)
TRANSFERS = ((0x7EB0, SECONDARY_STATION, SECONDARY_BUFFER), (0x4240, SECONDARY_BUFFER, SECONDARY_ACTION),
             (0x421E, SECONDARY_ACTION, SECONDARY_BUFFER), (0x423E, SECONDARY_BUFFER, SECONDARY_ACTION),
             (0xDD09, SECONDARY_ACTION, SECONDARY_BUFFER), (0x4229, SECONDARY_BUFFER, SECONDARY_STATION))


def inspect():
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    symbols = json.loads((ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes())
    station = payload(4)
    profile_slice = slice(SECONDARY_STATION.start - 0x6000, SECONDARY_STATION.stop - 0x6000)
    original = station[profile_slice]
    factors = station[0x3633:0x364F:2]
    assert original == b'\xFF' * 14 and len(factors) == len(original)
    assert [factors[index] for index in (0, 1, 13)] == [1, 2, 7]
    dock = flight.dock_from_navigation

    def profile(quantities):
        events = Counter()

        def watch(cpu, *args, **kwargs):
            bank = cpu.memory.banks[2]
            extent = slice(SECONDARY_STATION.start - 0x8000, SECONDARY_STATION.stop - 0x8000)
            assert bytes(bank[extent]) == original

            def seed_before_approach(cpu, *args, **kwargs):
                action_extent = slice(SECONDARY_ACTION.start - 0x8000, SECONDARY_ACTION.stop - 0x8000)
                assert bytes(bank[action_extent]) == original
                bank[action_extent] = quantities
                return dock(cpu, *args, **kwargs)

            install(cpu, events, {*SECONDARY_STATION, *SECONDARY_ACTION, *SECONDARY_BUFFER})
            with patch.object(flight, 'dock_from_navigation', seed_before_approach):
                result = flight.check_route(cpu, *args, **kwargs, symbols=symbols, dock=True)
            assert bytes(bank[extent]) == quantities
            return result

        with redirect_stdout(io.StringIO()):
            route = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=watch)['flight_transition']
        assert route['hyperjump']['accepted'] and route['docking']['docking_frame'] == 246
        for pc, source, target in TRANSFERS:
            expected = quantities if pc in (0xDD09, 0x4229) else original
            for value, read_at, write_at in zip(expected, source, target, strict=True):
                assert events['read', pc, read_at, value] == events['write', pc, write_at, value] == 1
        first_frame = route['docking']['news_and_order']['station_first_frame']
        assert first_frame['reads'] == [dict(address=address, PC=0xC8D2) for address in SECONDARY_STATION]
        assert all(events['read', 0xC8D2, address, value] for address, value in zip(SECONDARY_STATION, quantities))
        return route['hyperjump'], first_frame

    changed = bytearray(original)
    changed[0], changed[1], changed[13] = 0xFE, 1, 0xFC
    jump, base = profile(original)
    changed_jump, modified = profile(bytes(changed))
    full_quantities = bytes(1 + index % 3 for index in range(len(original)))
    full_codes = bytes(code ^ 0xFF for code in full_quantities)
    positive_jump, positive_frame = profile(full_quantities)
    complemented_jump, complemented_frame = profile(full_codes)
    contributions = [(raw ^ 0xFF if raw & 0x80 else raw) * weight
                     for raw, weight in zip(changed, factors, strict=True)]
    assert sum(contributions) == 24 and base['used_tonnage'] == 15 and modified['used_tonnage'] == 39
    full_contributions = [count * weight for count, weight in zip(full_quantities, factors, strict=True)]
    full_tonnage = base['used_tonnage'] + sum(full_contributions)
    assert full_tonnage == 70
    assert positive_frame['used_tonnage'] == complemented_frame['used_tonnage'] == full_tonnage
    for other in (changed_jump, positive_jump, complemented_jump):
        assert all(jump[key] == other[key] for key in ('selected_context', 'measured_cost', 'final_stock'))
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                original_quantities_hex=original.hex(), changed_quantities_hex=changed.hex(),
                tested_fields=[dict(row=index, station=SECONDARY_STATION[index], action=SECONDARY_ACTION[index],
                                    factor=factors[index], code=changed[index], contribution=contributions[index])
                               for index in (0, 1, 13)],
                station_first_frame_original=base, station_first_frame_variant=modified,
                all_quantities=dict(positive_codes=full_quantities.hex(), complemented_codes=full_codes.hex(),
                                    weights=list(factors), contributions=full_contributions,
                                    positive_first_frame=positive_frame,
                                    complemented_first_frame=complemented_frame),
                transfer_PCs=[row[0] for row in TRANSFERS], bytes_compared_per_transfer=14,
                changed_codes_begin_after_navigation_before_docking=True, nonzero_roundtrip_PC=[0xDD09, 0x4229],
                test_fields_assigned_only_in_model_RAM=True, jump_destination_cost_and_fuel_match=True,
                docking_frame=246, secondary_purchase_or_original_delivery_role_proved=False,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/Order3TonnageAfterDockingVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Тоннаж при стыковке: 15 без добавок, 39 с тремя количествами, 70 со всеми четырнадцатью')
