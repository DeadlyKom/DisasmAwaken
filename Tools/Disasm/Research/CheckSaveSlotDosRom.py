"""Запись и чтение SAVE оригинальным ПЗУ через контроллер в памяти."""
import argparse
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
from unittest.mock import patch

from CheckAuxiliaryMarkerDockingRoundTrip import install
from CheckAwakenBasicRun import model_rom_context
from CheckBasicIntroDiskRead import FileReadPorts
from CheckControlsLegacySectorRead import run_with_rom
from CheckSaveSlotProtocol import MODES
from CheckScreenUpdate import PortTrace
from CheckStationFlightCycle import DISK, ENTRIES, ROOT, payload
from ProbeShipPreviewCallbacks import Fixture, make_context, put
from skoolkit.simulator import Simulator
from skoolkit.simutils import A, B, C, D, E, H, I, IFF, IM, L, PC, SP


UNRESOLVED_SAVE_OFFSETS = (0xCC, 0xCE)
OFFER_MIDDLE_OFFSETS = tuple(range(0x79, 0x81))
NEWS_OFFSETS = tuple(range(0x84, 0x8B))
TRACED_SAVE_OFFSETS = (*OFFER_MIDDLE_OFFSETS, *NEWS_OFFSETS, *UNRESOLVED_SAVE_OFFSETS)
WATCHED_SAVE_ADDRESSES = {0x983B + offset for offset in TRACED_SAVE_OFFSETS}


class SaveSlotPorts(FileReadPorts):
    def __init__(self, memory, disk):
        super().__init__(0)
        self.memory = memory
        self.disk = disk
        self.pending_offset = None
        self.output = bytearray()
        self.written_sectors = []

    def write_port(self, registers, port, value, offset):
        if registers[PC] >= 0x4000 and port == 0x7FFD:
            self.memory.out7ffd(value)
            return
        low = port & 0xFF
        if low == 0x1F and value == 0xA0:
            assert self.pending_offset is None
            track = self.track * 2 + self.side
            self.pending_offset = (track * 16 + self.sector - 1) * 256
            self.output.clear()
            self.written_sectors.append((track, self.sector))
        elif low == 0x7F and self.pending_offset is not None:
            self.output.append(value)
            if len(self.output) == 256:
                start = self.pending_offset
                self.disk[start:start + 256] = self.output
                self.pending_offset = None
        super().write_port(registers, port, value, offset)

    def read_port(self, registers, port, offset=0):
        low = port & 0xFF
        if self.commands[-1:] == [0xA0]:
            if low == 0xFF:
                return 0x40 if self.pending_offset is not None else 0x80
            if low == 0x1F:
                return 0
        return super().read_port(registers, port, offset)


class SlotCPU(Simulator):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.dos_calls = []
        self.transfer_requests = []
        self.rom_interrupt_enablers = set()

    def run(self, *args, **kwargs):
        registers = self.registers
        pc, iff = registers[PC], registers[IFF]
        single_step = not args and not kwargs
        if single_step and pc == 0x3D13:
            self.dos_calls.append((registers[C], registers[A]))
            if registers[C] in (5, 6):
                self.transfer_requests.append(dict(
                    track=registers[D], sector=registers[E], count=registers[B],
                    buffer=registers[H] * 256 + registers[L],
                    descriptor=bytes(self.memory[0x5CDD:0x5CED]).hex()))
        result = super().run(*args, **kwargs)
        if single_step and pc < 0x4000 and not iff and registers[IFF]:
            assert self.memory[pc] == 0xFB
            self.rom_interrupt_enablers.add(pc)
        return result


def prepare_slot(banks, sysvars, mode, row, disk, block):
    entry, _, draw, key, hover, _, _ = mode
    fixture = Fixture(banks, cpu_type=SlotCPU)
    memory, cpu = fixture.memory, fixture.sim
    registers = cpu.registers
    record = 0xF0FD + 16 * key
    put(memory, record, (0, 0, 12, 8, 6, memory[record + 5]))
    put(memory, draw + 1, (key, 0))
    put(memory, 0x9CA6, (0xDE, 0xF3))
    put(memory, 0xF3DE, (*draw.to_bytes(2, 'little'), 1, 1))
    put(memory, 0x5C00, sysvars)
    put(memory, 0x983B, block)
    memory[hover] = row
    memory[0x9E78], memory[0xCA20], memory[0x9A82] = 0, 6, 0xA7
    memory[0x5D06] = 9
    registers[6:8] = [draw >> 8, draw & 255]
    registers[4:6] = [0, key]
    registers[8:12] = [record >> 8, record & 255, 0x13, 0x57]
    registers[A], registers[I], registers[PC] = 1, 0x80, entry
    ports = SaveSlotPorts(memory, disk)
    cpu.set_tracer(ports)
    return cpu, ports


def run_slot(cpu, basic, dos):
    memory = cpu.memory

    def set_rom(image):
        memory.memory[0] = image

    set_rom(basic)
    run_with_rom(cpu, basic, dos, set_rom, 0x3FFF, step_limit=250000)


def transfer(banks, sysvars, basic, dos, mode, row, disk, block, slot, *, byte_trace=None):
    cpu, ports = prepare_slot(banks, sysvars, mode, row, disk, block)
    memory, registers, command = cpu.memory, cpu.registers, mode[-1]
    if byte_trace is not None:
        install(cpu, byte_trace, WATCHED_SAVE_ADDRESSES)
    try:
        run_slot(cpu, basic, dos)
    except (AssertionError, IndexError) as error:
        raise AssertionError((row, command, hex(registers[PC]), ports.commands[-20:],
                              ports.attempts[-10:], ports.written_sectors)) from error
    assert [number for number, _ in cpu.dos_calls] == [0x0A, 0x08, command]
    assert cpu.dos_calls[1] == (0x08, slot)
    assert (registers[SP], registers[I], registers[IM], memory.o7ffd) == (0x8000, 0x80, 2, 0x10)
    assert bytes(memory[0x7530:0x7539]) == f'SAVE{row}   s'.encode('ascii')
    assert bytes(memory[0xF3DE:0xF3E0]) == b'\x01\x01' and memory[0x9A82] == 0
    assert registers[IFF] == 1 and cpu.rom_interrupt_enablers == {0x3EFB, 0x3F32}
    descriptor = bytes(disk[slot * 16:slot * 16 + 16])
    assert cpu.transfer_requests == [dict(track=descriptor[15], sector=descriptor[14],
                                          count=2, buffer=0x983B, descriptor=descriptor.hex())]
    return bytes(memory[0x983B:0x9A3B]), ports


def check_save_trace(trace, data, command, dos):
    operation, pc, opcode = ('write', 0x3FEC, b'\xED\xA2') if command == 5 else ('read', 0x3FD1, b'\xED\xA3')
    assert dos[pc:pc + 2] == opcode
    expected = [(operation, pc, 0x983B + offset, data[offset])
                for offset in TRACED_SAVE_OFFSETS]
    assert trace == Counter(expected), (command, trace, expected)
    return [dict(operation=kind, pc=pc, address=address, value=value)
            for kind, pc, address, value in expected if address - 0x983B in UNRESOLVED_SAVE_OFFSETS]


def check_missing_slot(banks, sysvars, basic, dos, row, *, deleted_slot=None):
    original = bytearray(DISK)
    if deleted_slot is not None:
        original[deleted_slot * 16] = 1
    pattern = bytes((index * 37 + row * 11 + 0x80) & 255 for index in range(512))
    results = []
    for mode in MODES:
        command = mode[-1]
        disk = original.copy()
        cpu, ports = prepare_slot(banks, sysvars, mode, row, disk, pattern)
        run_slot(cpu, basic, dos)
        memory, registers = cpu.memory, cpu.registers
        assert [number for number, _ in cpu.dos_calls] == [0x0A, 0x08, command]
        assert cpu.dos_calls[1] == (0x08, 0xFF)
        assert len(cpu.transfer_requests) == 1
        request = cpu.transfer_requests[0]
        assert request == dict(track=0, sector=0, count=2, buffer=0x983B, descriptor='00' * 16)
        assert (0, 16) in ports.attempts
        assert (registers[SP], registers[I], registers[IM], registers[IFF]) == (0x8000, 0x80, 2, 1)
        assert bytes(memory[0xF3DE:0xF3E0]) == b'\x01\x01' and memory[0x9A82] == 0
        if command == 6:
            assert ports.written_sectors == [(0, 1), (0, 2)] and ports.pending_offset is None
            assert disk[:512] == pattern and disk[512:] == original[512:]
            assert bytes(memory[0x983B:0x9A3B]) == pattern
        else:
            assert ports.attempts[-2:] == [(0, 1), (0, 2)] and not ports.written_sectors
            assert disk == original and bytes(memory[0x983B:0x9A3B]) == original[:512]
        results.append(dict(command=command, descriptor_index=0xFF, transfer_request=request,
                            actual_sectors=[(0, 1), (0, 2)], final_iff=registers[IFF]))
    return dict(row=row, deleted_slot=deleted_slot, transfers=results)


def check_panel_selection(banks, sysvars, basic, dos):
    # Пять подписей начинаются на третьем пикселе относительно верхней границы.
    entries = {entry['name']: entry for entry in ENTRIES.values()}
    station_state = payload(4)[0x383B:0x3A3B]
    profiles = []
    redraws = []
    for mode, hover_entry in zip(MODES, (0x741E, 0x74A7), strict=True):
        action, _, _, _, hover_operand, _, command = mode
        for pixel in range(40):
            line = pixel // 8
            entry = entries[f'SAVE{line}']
            disk = bytearray(DISK)
            cpu, ports = prepare_slot(banks, sysvars, mode, 0xFF, disk, station_state)
            memory, registers = cpu.memory, cpu.registers
            action_registers = registers[:]
            put(memory, 0x6307, (32, 3 + pixel))
            cpu.set_tracer(PortTrace(cpu))
            cpu.run(start=hover_entry, stop=0x3FFF)
            assert registers[SP] == 0x8000 and memory[hover_operand] == line
            assert not cpu.dos_calls and memory.o7ffd == 0x10

            # Действие получает свою рамку диспетчера и уже вычисленный байт строки.
            registers[:] = action_registers
            assert registers[PC] == action
            put(memory, registers[SP], b'\xFF\x3F')
            cpu.set_tracer(ports)
            run_slot(cpu, basic, dos)
            assert registers[PC] == 0x3FFF and registers[SP] == 0x8000
            assert bytes(memory[0x7530:0x7539]) == f'SAVE{line}   s'.encode('ascii')
            assert [number for number, _ in cpu.dos_calls] == [0x0A, 0x08, command]
            assert cpu.dos_calls[1] == (0x08, entry['slot']) and memory[0x9A82] == 0
            offset = entry['offset']
            if command == 5:
                assert bytes(memory[0x983B:0x9A3B]) == payload(entry['slot']) and disk == DISK
            else:
                assert disk == DISK[:offset] + station_state + DISK[offset + 512:]
            if pixel % 8 == 0:
                profiles.append(dict(command=command, printed_position=line + 1, hover_value=line,
                                     file=entry['name'], directory_slot=entry['slot']))
                if command == 5:
                    loaded = payload(entry['slot'])
                    assert bytes(memory[0xF3DE:0xF3E0]) == b'\x01\x01'
                    assert loaded[0x187:0x18D] == bytes.fromhex('00 00 05 00 00 00')
                    memory[0x9D48] = 0xA5
                    cpu.run(start=0x9A81, stop=0x9A87)
                    assert registers[SP] == 0x8000 and memory.o7ffd == 0x10
                    assert memory[0x9A82] == 1 and memory[0x9D48] == 0x28
                    assert bytes(memory[0x983B:0x9A3B]) == loaded and disk == DISK
                    redraws.append(dict(file=entry['name'], event_enabled=1, item_attribute=0x28))
    return dict(executions=80, stable_pointer_y=True, input_geometry_prepared=True,
                action_selector_prepared=1, profiles=profiles,
                rebuild_before_next_halt=dict(entry=0x9A81, halt=0x9A87, empty_draw_list=True,
                                              loaded_state_unchanged=True, profiles=redraws))


def check_reached_route_save(banks, sysvars, basic, dos):
    import CheckStationMapStackOrigin as route
    from CheckReachedMapRouteClear import observe_route_clear

    blocks = []
    loader = route.check_intro_transition

    def observe_load(*args, **kwargs):
        run_route = kwargs['flight_check']

        def filled_and_cleared(cpu, *rom_args, **options):
            result = run_route(cpu, *rom_args, **options)
            memory = cpu.memory
            blocks.append(bytes(memory[0x983B:0x9A3B]))
            observe_route_clear(cpu, cpu.tracer)
            blocks.append(bytes(memory[0x983B:0x9A3B]))
            return result

        return loader(*args, **(kwargs | {'flight_check': filled_and_cleared}))

    with patch.object(route, 'check_intro_transition', observe_load), redirect_stdout(io.StringIO()):
        reached = route.check(add_route_point=True, second_route_point=True, fill_route=True, publish=False)
    assert reached['passed'] and len(blocks) == 2
    assert [block[0x135] for block in blocks] == [0x2A, 0x20]
    assert all(block[0x136:0x140] == bytes(range(0, 50, 5)) for block in blocks)

    entry = next(row for row in ENTRIES.values() if row['name'] == 'SAVE0')
    offset, slot = entry['offset'], entry['slot']
    sectors = [(track, sector + 1) for track, sector in (divmod(offset // 256 + i, 16) for i in range(2))]
    effects = []
    for data, previous in zip(blocks, reversed(blocks), strict=True):
        disk = bytearray(DISK)
        saved, write_ports = transfer(banks, sysvars, basic, dos, MODES[0], 0, disk, data, slot)
        assert saved == data and disk == DISK[:offset] + data + DISK[offset + 512:]
        assert write_ports.written_sectors == sectors and write_ports.pending_offset is None
        loaded, read_ports = transfer(banks, sysvars, basic, dos, MODES[1], 0, disk, previous, slot)
        assert loaded == data and not read_ports.written_sectors and read_ports.attempts[-2:] == sectors
        effects.append(dict(Layout=loaded[0x135], record_starts=list(loaded[0x102:0x134:5]),
                            order_bytes=loaded[0x136:0x140].hex(), restored_block_sha256=sha256(loaded).hexdigest()))
    return dict(SAVE_slot=slot, sectors=sectors, results=effects, route_input_ports_only=True,
                menu_save_and_load_entrances_prepared=True, full_512_bytes_restored_in_each_profile=True)


def check_clip_state_not_transferred(sysvars, basic, dos):
    """Сверяет два переноса SAVE0 при отличающемся только байте отметок KARTA."""
    from CheckReachedMapRouteClear import inspect_route_pan

    snapshot = []

    def remember(cpu):
        snapshot.extend(bytes(bank) for bank in cpu.memory.banks)

    reached = inspect_route_pan(after_pan=remember)
    assert reached['closed_and_reopened']['top_left_mark_retained'] and len(snapshot) == 8
    destination = ENTRIES[16]
    assert destination['name'] == 'SAVE0'
    offset = destination['offset']
    sectors = [(track, sector + 1) for track, sector in (divmod(offset // 256 + i, 16) for i in range(2))]
    block = snapshot[2][0x183B:0x1A3B]
    previous_block = payload(16)
    assert block != previous_block and block[0x135] == 0x2A
    assert snapshot[1][0x1E39:0x1E3B] == bytes((8, 1))
    profiles = []
    for initial_mark in (8, 0):
        banks = [bytearray(bank) for bank in snapshot]
        banks[1][0x1E39] = initial_mark
        disk = bytearray(DISK)
        runs = []
        for mode, initial_block in zip(MODES, (block, previous_block), strict=True):
            board, ports = prepare_slot(banks, sysvars, mode, 0, disk, initial_block)
            before = bytes(board.memory.banks[1])
            assert before == banks[1]
            run_slot(board, basic, dos)
            command = mode[-1]
            assert [number for number, _ in board.dos_calls] == [0x0A, 0x08, command]
            assert board.dos_calls[1] == (0x08, 16)
            assert board.registers[SP] == 0x8000 and board.memory.o7ffd == 0x10
            assert bytes(board.memory.banks[1]) == before
            assert bytes(board.memory[0x983B:0x9A3B]) == block
            assert disk == DISK[:offset] + block + DISK[offset + 512:]
            assert ports.written_sectors == (sectors if command == 6 else [])
            if command == 5:
                assert ports.attempts[-2:] == sectors
            runs.append(dict(command=command, full_bank1_preserved=True,
                seen_flags=board.memory.banks[1][0x1E39], block_code=board.memory.banks[1][0x1E3A]))
        profiles.append(dict(initial_seen_flags=initial_mark, operations=runs))
    return dict(SAVE_slot=16, sector_transfers=sectors, state_block_sha256=sha256(block).hexdigest(),
                profiles=profiles, original_mark_generated_by_mouse=True,
                second_profile_uses_original_zero_mark_as_control=True,
                same_disk_contents_for_both_seen_flag_values=True,
                prepared_save_load_entries=True, writes_in_memory_only=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dos_rom', type=Path)
    args = parser.parse_args()
    basic, dos, sysvars = model_rom_context(args.dos_rom)
    _, _, banks = make_context()
    profiles = []
    for row in range(6):
        entry = next(entry for entry in ENTRIES.values() if entry['name'] == f'SAVE{row}')
        offset = entry['offset']
        sectors = [divmod(offset // 256 + index, 16) for index in range(2)]
        sectors = [(track, sector + 1) for track, sector in sectors]
        disk = bytearray(DISK)
        pattern = bytes((index * 37 + row * 11 + 0x80) & 255 for index in range(512))
        slot = entry['slot']
        original_read, patterned_write, patterned_read = Counter(), Counter(), Counter()
        data, reads = transfer(banks, sysvars, basic, dos, MODES[1], row, disk, pattern, slot,
                               byte_trace=original_read)
        assert data == payload(entry['slot']) and bytes(disk) == DISK
        assert all(data[offset] == 0 for offset in UNRESOLVED_SAVE_OFFSETS)
        original_events = check_save_trace(original_read, data, 5, dos)
        news_slice = slice(NEWS_OFFSETS[0], NEWS_OFFSETS[-1] + 1)
        original_news = data[news_slice].hex(' ')
        offer_slice = slice(OFFER_MIDDLE_OFFSETS[0], OFFER_MIDDLE_OFFSETS[-1] + 1)
        original_offer_middle = data[offer_slice]
        assert original_offer_middle == bytes(8)
        patterned_offer_middle = pattern[offer_slice]
        assert len(set(patterned_offer_middle)) == len(patterned_offer_middle) == 8
        assert reads.attempts[-2:] == sectors and not reads.written_sectors
        data, writes = transfer(banks, sysvars, basic, dos, MODES[0], row, disk, pattern, slot,
                                byte_trace=patterned_write)
        assert data == pattern and bytes(disk) == DISK[:offset] + pattern + DISK[offset + 512:]
        assert writes.written_sectors == sectors and writes.pending_offset is None
        written_events = check_save_trace(patterned_write, pattern, 6, dos)
        data, reload = transfer(banks, sysvars, basic, dos, MODES[1], row, disk, bytes(512), slot,
                                byte_trace=patterned_read)
        assert data == pattern and reload.attempts[-2:] == sectors and not reload.written_sectors
        reloaded_events = check_save_trace(patterned_read, pattern, 5, dos)
        profiles.append(dict(row=row, slot=slot, sectors=sectors, bytes_transferred=512, final_iff=1,
                             offsets_with_unresolved_role=UNRESOLVED_SAVE_OFFSETS,
                             original_read=original_events, patterned_write=written_events,
                             patterned_reload=reloaded_events, original_news=original_news,
                             original_offer_middle=original_offer_middle.hex(),
                             patterned_offer_middle_roundtrip=data[offer_slice].hex(),
                             patterned_news_roundtrip=data[news_slice].hex(' ')))
    save2 = next(entry['slot'] for entry in ENTRIES.values() if entry['name'] == 'SAVE2')
    missing = [check_missing_slot(banks, sysvars, basic, dos, 0xFF),
               check_missing_slot(banks, sysvars, basic, dos, 2, deleted_slot=save2)]
    panel_selection = check_panel_selection(banks, sysvars, basic, dos)
    report = dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                  dos_rom_sha256=sha256(dos).hexdigest(), basic_rom_sha256=sha256(basic).hexdigest(),
                  profiles=profiles, missing_file_profiles=missing, panel_selection=panel_selection,
                  news_trace=dict(save_offsets=NEWS_OFFSETS, station_address=0x98BF,
                                  rom_write_reads_pc=0x3FD1, rom_load_writes_pc=0x3FEC,
                                  accesses_per_byte_per_transfer=1),
                  offer_middle_trace=dict(save_offsets=OFFER_MIDDLE_OFFSETS, station_address=0x98B4,
                                          rom_write_reads_pc=0x3FD1, rom_load_writes_pc=0x3FEC,
                                          accesses_per_byte_per_transfer=1, original_and_patterned_transfers=18),
                  reached_route_save_roundtrip=check_reached_route_save(banks, sysvars, basic, dos),
                  map_clip_state_isolation=check_clip_state_not_transferred(sysvars, basic, dos),
                  rom_interrupt_enablers=[0x3EFB, 0x3F32], real_dos_entry=True,
                  controller_model=True, writes_in_memory_only=True,
                  original_files_unchanged=True, native_execution=False, assembly_executed=False)
    (ROOT / 'Tools/Disasm/Reports/SaveSlotDosRomVerification.json').write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
