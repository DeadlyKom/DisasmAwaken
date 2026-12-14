"""Цикл дополнительных точек с неизменённым контекстом, прочитанным ROM TR-DOS.

Документация: ../../../Docs/AuxiliaryMapPoints.md#цикл-карты-после-чтения-save-через-rom
"""
from hashlib import sha256
import json

from CheckAwakenBasicRun import model_rom_context
from CheckMapScene import marker
from CheckSaveSlotDosRom import prepare_slot, run_slot
from CheckSaveSlotProtocol import MODES
from CheckScreenUpdate import PortTrace
from CheckStationFlightCycle import DISK, ENTRIES, ROOT, payload
from ProbeShipPreviewCallbacks import make_context, put
from skoolkit.simutils import B, C, D, E, H, IXh, IXl, L, PC, SP


def inspect():
    rom = ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'
    basic, dos, sysvars = model_rom_context(rom)
    _, _, banks = make_context()
    initial = payload(4)[0x383B:0x3A3B]
    saved = {entry['name']: entry for entry in ENTRIES.values() if entry['name'].startswith('SAVE')}
    load = MODES[1]
    map_data = payload(7)
    profiles = []

    for row in range(6):
        name = f'SAVE{row}'
        entry = saved[name]
        direct = row == 5
        cpu, ports = prepare_slot(banks, sysvars, load, row if direct else 0xFF,
                                  bytearray(DISK), initial)
        memory, registers = cpu.memory, cpu.registers
        if not direct:
            state = registers[:]
            put(memory, 0x6307, (32, 3 + 8 * row))
            cpu.set_tracer(PortTrace(cpu))
            cpu.run(start=0x74A7, stop=0x3FFF)
            assert registers[SP] == 0x8000 and memory[load[4]] == row
            registers[:] = state
            put(memory, registers[SP], bytes.fromhex('FF3F'))
            cpu.set_tracer(ports)
        run_slot(cpu, basic, dos)
        raw = bytes(memory[0x983B:0x9A3B])
        assert raw == payload(entry['slot'])
        assert [number for number, _ in cpu.dos_calls] == [0x0A, 8, 5]
        assert cpu.dos_calls[1] == (8, entry['slot'])
        assert bytes(ports.disk) == DISK and not ports.written_sectors
        sectors = [(index // 16, index % 16 + 1)
                   for index in range(entry['offset'] // 256, entry['offset'] // 256 + 2)]
        assert ports.attempts[-2:] == sectors

        # Подготовка только рамки цикла, его таблицы читаются из результата DOS.
        memory.out7ffd(0x11)
        loaded_map = bytes(memory[0xC000:0xC000 + len(map_data)])
        map_changes = [(0xC000 + index, before, after)
                       for index, (before, after) in enumerate(zip(map_data, loaded_map, strict=True))
                       if before != after]
        assert map_changes == ([] if direct else [(0xC91D, 0, 0x54)]), map_changes
        for pc, extra in ((0xC49B, {D: 0, E: 0}), (0xD0C3, {H: 95, L: 127})):
            for index, value in extra.items():
                registers[index] = value
            registers[SP] = 0x7FFE
            put(memory, registers[SP], bytes.fromhex('FF3F'))
            cpu.run(start=pc, stop=0x3FFF)
            assert registers[SP] == 0x8000
        put(memory, 0x6300, bytes.fromhex('FDFDFFFF8060'))
        screen = bytes(memory[0x4000:0x5B00])
        expected = list(screen)
        code_start = 0x99A3
        saved_end = 0x9A3B
        if direct:
            # Первые байты за SAVE принадлежат неизменённому окружению станции.
            suffix = payload(4)[0x3A3B:0x3A4A]
            assert suffix == bytes(14) + b'\xFF'
            assert bytes(memory[saved_end:saved_end + len(suffix)]) == suffix
            codes = raw[0x168:] + suffix
            assert codes == bytes(166) + b'\xFF'
        else:
            codes = bytes.fromhex('000001010101010101010081')
        registers[PC] = 0xC0F9
        reads, calls, pixel_counts = [], [], []
        seen_screen = screen
        for _ in range(30000):
            pc = registers[PC]
            if pc == 0xC124:
                break
            if pc == 0xC100:
                pointer = registers[H] * 256 + registers[L]
                assert pointer == code_start + len(reads) and len(reads) < len(codes)
                reads.append((pointer, memory[pointer]))
            if pc == 0xC231:
                args = (registers[H] * 256 + registers[L],
                        registers[D] * 256 + registers[E], registers[B] * 256 + registers[C])
                calls.append(args)
                marker(expected, map_data, *args, 0xFFFD, 0xFFFD, 128, 96)
            if pc == 0xC11B:
                current = bytes(memory[0x4000:0x5B00])
                assert current == bytes(expected), (name, calls, [
                    (hex(0x4000 + index), found, wanted)
                    for index, (found, wanted) in enumerate(zip(current, expected, strict=True))
                    if found != wanted][:16])
                pixel_counts.append(sum(left != right for left, right in zip(seen_screen, current, strict=True)))
                seen_screen = current
            cpu.run()
        else:
            raise AssertionError(('Цикл карты не завершился', name))
        assert registers[PC] == 0xC124
        assert (registers[H] * 256 + registers[L]) == code_start + len(codes)
        key_pointer = registers[IXh] * 256 + registers[IXl]
        assert key_pointer == 0x997B + 4 * (len(codes) - 1)
        expected_markers = 0 if direct else 8
        assert reads == list(zip(range(code_start, code_start + len(codes)), codes))
        assert calls == [(0xCEC3, 0, 0)] * expected_markers
        assert pixel_counts == [7] * expected_markers
        assert bytes(memory[0x4000:0x5B00]) == screen == bytes(expected)
        assert bytes(memory[0x983B:0x9A3B]) == raw and registers[SP] == 0x8000
        profiles.append(dict(file=name, disk_slot=entry['slot'], save_sha256=sha256(raw).hexdigest(),
                             load_selection='prepared_row' if direct else 'original_hover',
                             map_stop_PC=registers[PC], next_code_pointer=code_start + len(codes),
                             final_key_pointer=key_pointer,
                             stop_code_address=reads[-1][0], stop_code=reads[-1][1],
                             code_reads_beyond_save=sum(address >= saved_end for address, _ in reads),
                             sectors=sectors, map_changes_before_cycle=map_changes,
                             reads=reads, marker_arguments=calls,
                             changed_screen_bytes_each_marker=pixel_counts,
                             final_screen_sha256=sha256(screen).hexdigest()))
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                TRDOS_ROM_sha256=sha256(dos).hexdigest(), map_sha256=sha256(map_data).hexdigest(),
                profiles=profiles, direct_preparation_of_hover_geometry_and_viewport=True,
                original_hover_load_and_map_cycle=True, save_block_not_replaced_after_load=True,
                native_execution=False, assembly_executed=False, IRQ_schedules_proved=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/DosLoadedAuxiliaryMapVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены пять видимых строк SAVE и прямой вход SAVE5 через ROM TR-DOS')
