"""Заполнение и очистка маршрута при изменении Layout.7..6.

Документация: ../../../Docs/SecondaryPointOrder.md#парное-сравнение-в-карте-после-rom-загрузки
"""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from unittest.mock import patch

import CheckStationMapStackOrigin as station
from CheckReachedMapRouteClear import observe_route_clear


LAYOUT_BANK, LAYOUT_OFFSET = 2, 0x1970


def simulate(mask):
    states = []
    clear = {}

    def observe(stage, cpu):
        banks = [bytes(bank) for bank in cpu.memory.banks]
        layout_bank = bytearray(banks[LAYOUT_BANK])
        layout_value = layout_bank[LAYOUT_OFFSET]
        assert layout_value & 0xC0 == mask
        layout_bank[LAYOUT_OFFSET] &= 0x3F
        banks[LAYOUT_BANK] = bytes(layout_bank)
        states.append(dict(stage=stage, layout=layout_value, registers=list(cpu.registers),
                           page=cpu.memory.o7ffd,
                           bank_sha256=[sha256(bank).hexdigest() for bank in banks]))

    boot = station.check_intro_transition

    def run_with_clear(*args, flight_check, **kwargs):
        def finish(cpu, *rom_args, **options):
            route = flight_check(cpu, *rom_args, **options)

            def observe_clear_frame(stage, cpu):
                observe(132 + stage, cpu)

            attempts = len(cpu.tracer.attempts)
            clear.update(observe_route_clear(cpu, cpu.tracer, layout_high_bits=mask,
                                             observe_frame=observe_clear_frame))
            assert len(cpu.tracer.attempts) == attempts
            return route

        return boot(*args, flight_check=finish, **kwargs)

    with redirect_stdout(io.StringIO()), patch.object(station, 'check_intro_transition', run_with_clear):
        evidence = station.check(add_route_point=True, second_route_point=True, fill_route=True,
                                 layout_high_bits=mask, observe_frame=observe, publish=False)
    assert len(states) == 138 and len(evidence['input_frames']) == 132
    return evidence, states, clear


def without_clear_high_bits(clear):
    normalized = dict(clear)
    for key in ('before', 'after'):
        values = bytearray.fromhex(clear[key])
        values[51] &= 0x3F
        normalized[key] = values.hex()
    normalized['frames'] = [row | dict(layout=row['layout'] & 0x3F) for row in clear['frames']]
    return normalized


def inspect():
    base, base_states, base_clear = simulate(0)
    assert base['input_frames'][0]['Layout_before'] == 0x22
    assert [row['count'] for row in base['capacity_additions']] == list(range(3, 11))
    assert base['capacity_limit_attempt']['ten_records_terminator_and_layout_unchanged']
    assert base_states[-1]['layout'] == 0x20
    profiles = []
    for mask in (0x40, 0x80, 0xC0):
        candidate, states, clear = simulate(mask)
        for expected, actual in zip(base_states, states, strict=True):
            assert actual['layout'] == expected['layout'] | mask
            assert {k: v for k, v in actual.items() if k != 'layout'} == {
                k: v for k, v in expected.items() if k != 'layout'}, actual['stage']
        for expected, actual in zip(base['input_frames'], candidate['input_frames'], strict=True):
            normalized = actual | {key: actual[key] & 0x3F for key in ('Layout_before', 'Layout_after')}
            assert normalized == expected, actual['stage']
        for key in ('observed_entries', 'observed_scene_CALL_sites', 'secondary_chain_CALL_decisions',
                    'reached_line_pixel_verification', 'final_station'):
            assert candidate[key] == base[key], key
        assert without_clear_high_bits(clear) == base_clear
        profiles.append(dict(mask=mask, frames=[dict(stage=row['stage'], layout=row['layout']) for row in states],
                             equal_boundary_registers_and_pages=True,
                             equal_bank_digests_except_masked_layout=True,
                             equal_layout_access_sites_and_counts=True))
    return dict(passed=True, original_disk_sha256=base['original_disk_sha256'],
                loader_harness_sha256=base['loader_harness_sha256'],
                route_harness_sha256=base['producer_sha256'],
                layout_bank=LAYOUT_BANK, layout_CPU_address=0x8000 + LAYOUT_OFFSET,
                baseline_frames=base_states, compared_profiles=profiles,
                baseline_first_line=base['reached_line_pixel_verification'][0],
                baseline_clear=base_clear, route_capacity=10, eleven_point_attempt_refused=True,
                baseline_line_checks=len(base['reached_line_pixel_verification']),
                trdos_calls_substituted=False, native_execution=False, assembly_executed=False,
                every_game_path_or_authored_purpose_proved=False)


if __name__ == '__main__':
    result = inspect()
    report = station.ROOT / 'Tools/Disasm/Reports/ReachedMapLayoutHighBitsVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Совпали 138 кадров в каждом из трёх сравнений старших битов Layout')
