"""Четыре открытых байта PLAYER на маршруте к штатному шаблону станции.

Документация: ../../../Docs/ActionPanelPhysicalData.md#открытые-байты-player-в-177-кадрах-навигации
"""
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json

from CheckActionStationTemplateFlight import FRAME, FlightKeys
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


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/PlayerPanelNavigationVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены 177 кадров навигации с двумя наборами байтов PLAYER')
