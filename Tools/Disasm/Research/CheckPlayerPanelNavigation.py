"""Четыре открытых байта PLAYER на маршруте к штатному шаблону станции.

Документация: ../../../Docs/ActionPanelPhysicalData.md#открытые-байты-player-в-177-кадрах-навигации
"""
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from unittest.mock import patch

import CheckActionStationTemplateFlight as flight
from CheckActionStationTemplateFlight import FRAME, FlightKeys
from CheckAuxiliaryMarkerDockingRoundTrip import install
from CheckBootBankFileReads import check_intro_transition, watch_addresses
from CheckPurchasedHyperJump import check_flight
from CheckStationFlightCycle import DISK, ROOT, payload
from skoolkit.simutils import PC, SP


FIELDS = (0xA78D, 0xA78E, 0xA791, 0xA793)
PANEL = range(0xA78C, 0xA795)


def steer(keys, frame):
    keys.rows.clear()
    keys.boost_pressed = 59 <= frame <= 168
    if frame <= 26:
        keys.rows[0xBFFE] = 0xFD
    if 21 <= frame <= 26:
        keys.rows[0xFDFE] = 0xFD
    if 169 <= frame <= 176:
        keys.rows.update({0xBFFE: 0xFD, 0xFEFE: 0xFB})


def inspect():
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    symbols = json.loads((ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes())
    original = bytes(payload(17)[address - 0x6000] for address in FIELDS)
    assert original == bytes(4)

    def profile(values):
        def finish(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context):
            jump = check_flight(cpu, ports, basic_rom, dos_rom, set_rom, mark_context=mark_context,
                                stock=(7, 0), symbols=symbols, coordinates=(250, 68),
                                finish_first_frame=False)
            assert jump['accepted'] and jump['selected_context'] == '384bfa4400'
            memory, registers = cpu.memory, cpu.registers
            bank = memory.banks[2]
            offsets = [address - 0x8000 for address in FIELDS]
            assert bytes(bank[offset] for offset in offsets) == original
            for offset, value in zip(offsets, values, strict=True):
                bank[offset] = value
            keys = FlightKeys(memory)
            cpu.set_tracer(keys)
            states = []
            with watch_addresses(cpu, PANEL, 2) as accesses:
                for frame in range(1, 178):
                    steer(keys, frame)
                    cpu.run(FRAME, FRAME, interrupts=True)
                    assert (registers[PC], registers[SP], memory.o7ffd) == (FRAME, 0xBFFC, 16)
                    assert bytes(bank[offset] for offset in offsets) == values
                    normalized = bytearray(bank)
                    for offset, value in zip(offsets, original, strict=True):
                        normalized[offset] = value
                    digest = sha256(b''.join(normalized if index == 2 else bytes(page)
                                             for index, page in enumerate(memory.banks))).hexdigest()
                    states.append(dict(frame=frame, physical_banks_sha256=digest, registers=list(registers)))
            assert bank[0x2112] == 0x12 and bank[0x2106] == 0
            assert not any(address in FIELDS for _, address, _ in accesses)
            observed = Counter(accesses)
            assert any(address == 0xA78F and kind == 'read' for kind, address, _ in observed)
            return dict(states=states, adjacent_accesses=[dict(kind=kind, address=address, PC=pc, count=count)
                        for (kind, address, pc), count in sorted(observed.items())])

        with redirect_stdout(io.StringIO()):
            return check_intro_transition(basic, dos, 0, mark_context=False,
                                          flight_check=finish)['flight_transition']

    original_profile = profile(original)
    variant = bytes.fromhex('7F A5 42 81')
    assert profile(variant) == original_profile
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                fields=list(FIELDS), disk_values=original.hex(), tested_values=variant.hex(),
                tested_input_profiles=2, frame_count=177, exact_normalized_bank_and_register_matches=True,
                reached_station_object_record=0xA100, target_field_reads=0, target_field_writes=0,
                global_player_field_roles_proved=False, assembly_executed=False, native_execution=False,
                **original_profile)


def inspect_docking():
    """Четыре байта PLAYER от кадра навигации до возврата в STATIONF."""
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    symbols = json.loads((ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes())
    offsets = tuple(address - 0x8000 for address in FIELDS)
    original = bytes(payload(17)[address - 0x6000] for address in FIELDS)
    station_bytes = bytes(payload(4)[address - 0x6000] for address in FIELDS)
    assert original == bytes(4) and station_bytes == bytes.fromhex('01 25 DD 00')
    dock = flight.dock_from_navigation

    def profile(values):
        events = Counter()
        outcome = {}

        def watch_docking(cpu, *args, **kwargs):
            memory = cpu.memory
            bank = memory.banks[2]
            assert bytes(bank[offset] for offset in offsets) == original
            for offset, value in zip(offsets, values, strict=True):
                bank[offset] = value
            install(cpu, events, set(FIELDS))
            result = dock(cpu, *args, **kwargs)
            assert bytes(bank[offset] for offset in offsets) == station_bytes
            outcome.update(registers=list(cpu.registers), page=memory.o7ffd,
                           final_RAM_sha256=sha256(b''.join(bytes(page) for page in memory.banks)).hexdigest())
            return result

        def finish(cpu, *args, **kwargs):
            with patch.object(flight, 'dock_from_navigation', watch_docking):
                return flight.check_route(cpu, *args, **kwargs, symbols=symbols, dock=True)

        with redirect_stdout(io.StringIO()):
            route = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=finish)['flight_transition']
        assert route['hyperjump']['accepted'] and route['docking']['docking_frame'] == 246
        assert events == Counter(('write', 0x3FEC, address, value)
                                 for address, value in zip(FIELDS, station_bytes, strict=True))
        outcome['trace'] = events
        return outcome

    tested = bytes.fromhex('7F A5 42 81')
    base = profile(original)
    assert profile(tested) == base
    reads = sum(count for (kind, _, _, _), count in base['trace'].items() if kind == 'read')
    writes = sum(count for (kind, _, _, _), count in base['trace'].items() if kind == 'write')
    assert dos[0x3FEC:0x3FEE] == bytes.fromhex('ED A2')
    report = dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                  fields=list(FIELDS), physical_bank=2, original_at_frame_177=original.hex(),
                  prepared_at_frame_177=tested.hex(), after_station_reload=station_bytes.hex(),
                  docking_frame=246, reads=reads, writes=writes,
                  accesses=[dict(kind=kind, PC=pc, address=address, value=value, count=count)
                            for (kind, pc, address, value), count in sorted(base['trace'].items())],
                  final_RAM_sha256=base['final_RAM_sha256'], final_page=base['page'],
                  exact_final_registers_and_access_traces_match=True,
                  scope_starts_after_navigation_and_ends_after_station_news=True,
                  global_player_field_roles_proved=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/PlayerPanelDockingVerification.json').write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return report


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/PlayerPanelNavigationVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены 177 кадров навигации с двумя наборами байтов PLAYER')
