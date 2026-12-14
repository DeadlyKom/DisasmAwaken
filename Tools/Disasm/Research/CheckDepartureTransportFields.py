"""Проверяет влияние табличных скоростей и тоннажа скиммеров на вылет мышью.

Документация: ../../../Docs/StationTransportTradeTables.md#сравнение-вылета-с-изменёнными-полями-таблицы
"""
from collections import Counter
from hashlib import sha256
import json
from unittest.mock import patch

import CheckMouseDepartureObjectGlyphs as departure
from CheckBootBankFileReads import watch_addresses
from CheckStationFlightCycle import DISK, ROOT, payload
from CheckStationMapStackOrigin import observer_controls
from skoolkit.simutils import PC


FIELDS = tuple(sorted({0x9805 + 5 * row for row in range(11)} |
                      {0x9825 + 5 * row for row in range(4)}))
FRAMES = 32


def capture(cpu, phase, exclude_table_fields):
    banks = [bytearray(bank) for bank in cpu.memory.banks]
    table_fields = bytes(banks[2][address - 0x8000] for address in FIELDS)
    if exclude_table_fields:
        for address in FIELDS:
            banks[2][address - 0x8000] = 0
    return dict(phase=phase, PC=cpu.registers[PC], registers=list(cpu.registers),
                selected_page=cpu.memory.o7ffd, table_field_bytes=table_fields.hex(),
                banks_sha256=[sha256(bank).hexdigest() for bank in banks])


def execute(mask):
    transition = departure.check_intro_transition
    expected = bytes(payload(4)[address - 0x6000] for address in FIELDS)
    checkpoints, touches = [], []

    def loader(*args, flight_check, **kwargs):
        def watch_departure(cpu, *flight_args, **flight_kwargs):
            assert bytes(cpu.memory[address] for address in FIELDS) == expected
            if mask:
                for address, value in zip(FIELDS, expected):
                    cpu.memory[address] = value ^ mask
            checkpoints.append(capture(cpu, 'station_before_mouse', True))
            run = cpu.run

            def watched_run(*run_args, **run_kwargs):
                if run_args == (0xA85E, 0xA85E) and run_kwargs.get('interrupts'):
                    if len(checkpoints) == 1:
                        checkpoints.append(capture(cpu, 'first_flight_frame_entry', False))
                    result = run(*run_args, **run_kwargs)
                    checkpoints.append(capture(cpu, 'flight_frame_return', False))
                    return result
                return run(*run_args, **run_kwargs)

            with patch.object(cpu, 'run', watched_run):
                with watch_addresses(cpu, FIELDS, dict.fromkeys(FIELDS, 2)) as events:
                    result = flight_check(cpu, *flight_args, **flight_kwargs)
            touches.extend(events)
            return result

        return transition(*args, flight_check=watch_departure, **kwargs)

    with patch.object(departure, 'check_intro_transition', loader):
        trace = departure.inspect(frames=FRAMES)
    assert len(checkpoints) == FRAMES + 2 and trace['radar_entries'] == FRAMES
    return checkpoints, touches, trace


def inspect():
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    controls = observer_controls(basic, dict.fromkeys(FIELDS, 2))
    original, original_touches, original_trace = execute(0)
    inverted, inverted_touches, inverted_trace = execute(0xFF)
    before_original = original[0]['table_field_bytes']
    before_inverted = inverted[0]['table_field_bytes']
    assert bytes(v ^ 0xFF for v in bytes.fromhex(before_original)).hex() == before_inverted
    assert dict(original[0], table_field_bytes=before_inverted) == inverted[0]
    assert original[1:] == inverted[1:]
    assert original_trace == inverted_trace
    assert dos[0x3FEC:0x3FEE] == bytes.fromhex('EDA2')
    assert original_touches == inverted_touches == [('write', address, 0x3FEC) for address in FIELDS]
    action_bytes = bytes(payload(17)[address - 0x6000] for address in FIELDS).hex()
    assert original[1]['table_field_bytes'] == action_bytes
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                changed_addresses=FIELDS, changes_applied_to_model_RAM_only=True,
                original_field_bytes=before_original, inverted_field_bytes=before_inverted,
                first_flight_boundary_matches_original_ACTION=True, loaded_action_bytes=action_bytes,
                replacement_instruction=dict(PC=0x3FEC, bytes='eda2', instruction='INI', rom_sha256=sha256(dos).hexdigest()),
                checkpoints_after_action_load=original[1:], accessed_fields=[
                    dict(mode=mode, address=address, PC=pc, count=count)
                    for (mode, address, pc), count in sorted(Counter(original_touches).items())],
                observer_controls=controls, frames_per_profile=FRAMES,
                arrival_at_flight_and_all_frame_boundaries_identical=True,
                all_possible_consumers_proved=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = ROOT / 'Tools/Disasm/Reports/DepartureTransportFieldsVerification.json'
    result = inspect()
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f'Два вылета, по {FRAMES} полных кадров, все восемь банков и регистры совпали')
