"""Старшие биты SeenFlags при достигнутой прокрутке и повторном открытии карты.

Документация: ../../../Docs/ClipCases.md#старшая-тетрада-при-достигнутой-отметке-угла
"""
from contextlib import redirect_stdout
from copy import deepcopy
from hashlib import sha256
import io
import json
from unittest.mock import patch

from CheckReachedMapRouteClear import observe_route_pan
import CheckStationMapStackOrigin as station
from CheckStationFlightCycle import DISK, ROOT
from skoolkit.simutils import PC, SP, T


MAP_BANK = 1
SEEN_OFFSET = 0xDE39 - 0xC000


def profile(mask):
    snapshots, interrupts = [], []
    panorama = {}
    boot = station.check_intro_transition

    def observe(cpu):
        memory = cpu.memory
        banks = [bytearray(bank) for bank in memory.banks]
        flags = banks[MAP_BANK][SEEN_OFFSET]
        assert flags & 0xF0 == mask
        banks[MAP_BANK][SEEN_OFFSET] &= 0x0F
        snapshots.append(dict(registers=list(cpu.registers), page=memory.o7ffd,
                              bank_sha256=[sha256(bank).hexdigest() for bank in banks]))

    def extended_boot(*args, flight_check, **kwargs):
        def finish(cpu, *rom_args, **options):
            route = flight_check(cpu, *rom_args, **options)
            original_accept = cpu.accept_interrupt

            def accept(registers, memory, previous_pc):
                boundary = (len(snapshots), registers[PC], registers[SP], registers[T], memory.o7ffd)
                accepted = original_accept(registers, memory, previous_pc)
                if accepted:
                    interrupts.append(boundary)
                return accepted

            with patch.object(cpu, 'accept_interrupt', accept):
                panorama.update(observe_route_pan(cpu, cpu.tracer, seen_high_bits=mask, observe_frame=observe))
            return route

        return boot(*args, flight_check=finish, **kwargs)

    with patch.object(station, 'check_intro_transition', extended_boot), redirect_stdout(io.StringIO()):
        route = station.check(add_route_point=True, second_route_point=True, fill_route=True, publish=False)
    assert route['passed'] and route['input_frames'][-1]['Layout_after'] == 0x2A
    assert len(snapshots) == 108 and interrupts
    return panorama, snapshots, interrupts


def with_seen_high_bits(panorama, mask):
    expected = deepcopy(panorama)
    groups = (expected, expected['further_pan'], expected['closed_and_reopened'])
    for group in groups:
        for frame in group['frames']:
            frame['clip_bytes'][0] |= mask
    for row in expected['further_pan']['top_left_seen_flag_operations']:
        row['before'] |= mask
        row['after'] |= mask
    expected['only_input_ports_changed'] = mask == 0
    return expected


def inspect():
    baseline, base_snapshots, base_irqs = profile(0)
    compared = []
    for mask in (0x10, 0xF0):
        panorama, snapshots, interrupts = profile(mask)
        assert panorama == with_seen_high_bits(baseline, mask)
        assert snapshots == base_snapshots and interrupts == base_irqs
        compared.append(dict(mask=mask, top_left_operations=panorama['further_pan']['top_left_seen_flag_operations'],
                             flags_after_reopening=panorama['closed_and_reopened']['frames'][-1]['clip_bytes'][0]))
    return dict(passed=True, disk_sha256=sha256(DISK).hexdigest(), physical_bank=MAP_BANK, address=0xDE39,
                route_points=10, matched_station_frames=len(base_snapshots), matched_IRQs=len(base_irqs),
                IRQ_sequence_sha256=sha256(json.dumps(base_irqs).encode()).hexdigest(),
                frame_boundary_sha256=sha256(json.dumps(base_snapshots).encode()).hexdigest(),
                original_top_left_operations=baseline['further_pan']['top_left_seen_flag_operations'],
                compared=compared, all_other_RAM_and_registers_equal_at_every_frame_boundary=True,
                did_not_reload_KARTA_during_comparison=True, global_field_purpose_proved=False,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ReachedMapSeenHighBitsVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Совпали 108 кадров прокрутки, закрытия и повторного открытия карты')
