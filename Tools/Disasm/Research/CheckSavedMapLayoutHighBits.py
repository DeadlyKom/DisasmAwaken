"""Старшие биты заполненного маршрута при сохранении, чтении и рисовании.

Документация: ../../../Docs/SecondaryPointOrder.md#старшие-биты-после-чтения-save0
"""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from unittest.mock import patch

import CheckStationMapStackOrigin as station
from CheckAwakenBasicRun import model_rom_context
from CheckSaveSlotDosRom import prepare_slot, run_slot
from CheckSaveSlotProtocol import MODES
from CheckScreenUpdate import PortTrace, put
from CheckStationFlightCycle import DISK, ENTRIES, ROOT, payload
from skoolkit.simutils import D, E, H, L, PC, SP


def reached_route():
    snapshot = {}
    boot = station.check_intro_transition

    def observe_load(*args, flight_check, **kwargs):
        def finish(cpu, *rom_args, **options):
            result = flight_check(cpu, *rom_args, **options)
            assert not snapshot
            snapshot.update(banks=[bytearray(bank) for bank in cpu.memory.banks],
                            block=bytes(cpu.memory[0x983B:0x9A3B]),
                            origin_and_size=bytes(cpu.memory[0x6300:0x6306]))
            return result

        return boot(*args, flight_check=finish, **kwargs)

    with patch.object(station, 'check_intro_transition', observe_load), redirect_stdout(StringIO()):
        result = station.check(add_route_point=True, second_route_point=True, fill_route=True, publish=False)
    assert result['passed'] and snapshot['block'][0x135:0x140] == b'\x2A' + bytes(range(0, 50, 5))
    return snapshot


def draw_loaded_chain(cpu, origin_and_size):
    memory, registers = cpu.memory, cpu.registers
    memory.out7ffd(0x11)
    memory[0x6306] = 0x11
    put(memory, 0x6300, origin_and_size)
    put(memory, 0x7FFE, b'\xFF\x3F')
    registers[H], registers[L], registers[D], registers[E] = 0x99, 0x3D, 0x99, 0x70
    registers[SP], registers[PC] = 0x7FFE, 0xD1AC
    cpu.set_tracer(PortTrace(cpu))
    before = bytes(memory[0x4000:0x5800])
    trace = bytearray()
    for _ in range(60000):
        pc = registers[PC]
        if pc == 0x3FFF:
            break
        trace.extend(pc.to_bytes(2, 'little'))
        cpu.run()
    else:
        raise AssertionError('Рисователь маршрута не вернулся')
    assert registers[SP] == 0x8000 and memory.o7ffd == 0x11
    after = bytes(memory[0x4000:0x5800])
    changed = sum(a != b for a, b in zip(before, after, strict=True))
    assert changed > 0
    return dict(instructions=len(trace) // 2, trace_sha256=sha256(trace).hexdigest(),
                changed_bitmap_bytes=changed, bitmap_sha256=sha256(after).hexdigest())


def inspect():
    rom = ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'
    basic, dos, sysvars = model_rom_context(rom)
    reached = reached_route()
    entry = ENTRIES[16]
    assert entry['name'] == 'SAVE0'
    offset = entry['offset']
    sectors = [(index // 16, index % 16 + 1) for index in range(offset // 256, offset // 256 + 2)]
    profiles = []
    baseline = None
    for high_bits in (0, 0x40, 0x80, 0xC0):
        block = bytearray(reached['block'])
        block[0x135] |= high_bits
        disk = bytearray(DISK)
        operations = []
        for mode, initial in zip(MODES, (block, payload(16)), strict=True):
            cpu, ports = prepare_slot(reached['banks'], sysvars, mode, 0, disk, initial)
            run_slot(cpu, basic, dos)
            command = mode[-1]
            assert cpu.dos_calls[1] == (8, 16)
            assert [number for number, _ in cpu.dos_calls] == [0x0A, 8, command]
            assert cpu.registers[SP] == 0x8000 and cpu.memory.o7ffd == 0x10
            assert disk == DISK[:offset] + block + DISK[offset + 512:]
            assert bytes(cpu.memory[0x983B:0x9A3B]) == block
            actual = ports.written_sectors if command == 6 else ports.attempts[-2:]
            assert actual == sectors
            operations.append(dict(command=command, sectors=actual))

        draw = draw_loaded_chain(cpu, reached['origin_and_size'])
        assert bytes(cpu.memory[0x983B:0x9A3B]) == block
        banks = [bytearray(bank) for bank in cpu.memory.banks]
        banks[2][0x1970] &= 0x3F
        normalized = (banks, cpu.registers[:], draw)
        if baseline is None:
            baseline = normalized
        else:
            assert normalized == baseline, high_bits
        profiles.append(dict(Layout=block[0x135], transfer=operations, draw=draw,
                             save_block_sha256=sha256(block).hexdigest()))
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(), ROM_sha256=sha256(dos).hexdigest(),
                profiles=profiles, original_mouse_created_route=True,
                prepared_save_load_and_draw_frames=True, save_block_not_replaced_after_load=True,
                equal_registers_and_banks_except_prepared_bits=True,
                disk_changed_only_in_model=True, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    data = inspect()
    report = ROOT / 'Tools/Disasm/Reports/SavedMapLayoutHighBitsVerification.json'
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(len(data['profiles']))
