"""Горизонтальные границы scene1po при совместной ходьбе бойцов.

Документация: ../../../Docs/Scene1PixelPairs.md#оба-горизонтальных-предела-в-кадровом-цикле
"""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

from CheckArchiveEngineSource import ARCHIVE, ROOT, compare_source
from CheckArchiveMenuHandoff import HandoffMemory, HandoffPorts, catalogue_fixture, check_handoff, model_rom_context
from CheckArchiveResidualSpriteCode import check as boot_check
from CheckBankStripArchiveConsumer import ArchivePorts, ExtendedMemory
from CheckMusic import Simulator
from CheckStationFlightCycle import payload
from skoolkit.simutils import H, L, PC, SP, T


STRIDE, ROWS = 92, 203
WINDOW_ROWS = (*range(167), *range(177, 192))
FIELDS = (0x4A51, 0x4A52, 0x4A56)
SCHEDULE = ((16, {}), (160, {0xFDFE: 1, 0xDFFE: 16}), (16, {}),
            (290, {0xFDFE: 4, 0xDFFE: 4}), (16, {}))
EDGE_JUMPS = ((16, {}), (40, {0xFDFE: 1, 0xDFFE: 16}), (8, {}),
              (32, {0xFBFE: 2}), (24, {}),
              (96, {0xFDFE: 4, 0xDFFE: 4}), (16, {}),
              (32, {0xEFFE: 8}), (24, {}))


def observe(snapshot, schedule=SCHEDULE, *, watched_storage=(), frame_observer=None):
    source = payload(30)
    assert len(source) == STRIDE * ROWS
    raw = (ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()
    assert compare_source(raw) == (1325, 653)
    assert raw[0x72C:0x72E] == raw[0xA01:0xA03] == bytes.fromhex('ED A0')
    field_accesses = Counter()
    storage_accesses = Counter()

    mode = snapshot.get('mode', 0)
    memory_type = HandoffMemory if mode else ExtendedMemory

    class Memory(memory_type):
        tracing = False

        def watch(self, mode, address):
            if self.tracing and isinstance(address, int):
                if watched_storage and address >= 0x4000:
                    bank = (5 if address < 0x8000 else 2 if address < 0xC000 else
                            (self.o7ffd & 7) | ((self.o7ffd & 0x40) >> 3))
                    offset = address & 0x3FFF
                    if (bank, offset) in watched_storage:
                        storage_accesses[mode, self.cpu.registers[PC], bank, offset] += 1
                if address >= 0xC000 and self.memory[3] is self.banks[5]:
                    address -= 0x8000
                if address in FIELDS:
                    field_accesses[mode, self.cpu.registers[PC], address] += 1

        def __getitem__(self, address):
            self.watch('read', address)
            return super().__getitem__(address)

        def __setitem__(self, address, value):
            self.watch('write', address)
            super().__setitem__(address, value)

    port_type = HandoffPorts if mode else ArchivePorts

    class Keys(port_type):
        keys = {}

        def read_port(self, registers, port):
            return 255 ^ self.keys.get(port, 0)

    memory = Memory(mode) if mode else Memory()
    for bank, data in zip(memory.banks, snapshot['banks'], strict=True):
        bank[:] = data
    memory.roms = tuple(bytearray(rom) for rom in snapshot['roms'])
    if mode:
        memory.extended_page_bit = snapshot['extended_page_bit']
        memory.atm_window_pages[:] = snapshot['atm_window_pages']
    memory.out7ffd(snapshot.get('raw_7ffd', snapshot['page']))
    assert memory.o7ffd == snapshot['page']
    metadata_before = bytes(memory.banks[5][address - 0x4000] for address in FIELDS)
    cpu = Simulator(memory)
    memory.cpu = cpu
    cpu.registers[:] = snapshot['registers']
    regs = cpu.registers
    ports = Keys(memory)
    cpu.set_tracer(ports)
    phases = []
    background_reads = Counter()
    restored_rows = Counter()
    dos_paged = False
    for count, keys in schedule:
        ports.keys = keys
        columns = Counter()
        positions = Counter()
        for _ in range(count):
            assert regs[PC] == 0x4030
            regs[T] = (regs[T] // cpu.frame_duration + 1) * cpu.frame_duration
            assert cpu.accept_interrupt(regs, memory, 0x4048)
            row_starts = []
            offset = column = None
            for _ in range(500000):
                pc = regs[PC]
                if mode == 2:
                    # Отображение ROM меняется по адресу выборки, как при загрузке ENGINE.
                    if dos_paged and pc >= 0x4000:
                        memory.memory[0] = snapshot['basic_rom']
                        dos_paged = False
                    elif not dos_paged and 0x3D00 <= pc < 0x3E00:
                        memory.memory[0] = snapshot['dos_rom']
                        dos_paged = True
                if pc == 0x4974:
                    assert offset is None
                    offset = memory[0x4A55]
                    column = int.from_bytes(bytes(memory[0x4A57:0x4A59]), 'little')
                if pc == 0x4A01:
                    assert offset is not None
                    row_starts.append((regs[H] << 8) | regs[L])
                if pc == 0x472C:
                    page = (memory.o7ffd & 7) | ((memory.o7ffd & 0x40) >> 3)
                    address = (regs[H] << 8) | regs[L]
                    assert page in (13, 14) and 0xC000 <= address <= 0xFFFF
                    source_offset = address - 0xC000 if page == 13 else 178 * STRIDE + address - 0xC054
                    assert 0 <= source_offset < len(source)
                    assert memory.banks[page][address - 0xC000] == source[source_offset]
                    background_reads[page, source_offset % STRIDE] += 1
                    restored_rows[page, source_offset // STRIDE] += 1
                memory.tracing = True
                try:
                    cpu.run()
                finally:
                    memory.tracing = False
                if offset is not None and regs[PC] == 0x4030:
                    break
            else:
                raise AssertionError('Не достигнут следующий полный кадр ENGINE')
            assert regs[SP] == 0x6000 and 0 <= offset <= 11 and 0x7700 <= column <= 0x773A
            assert row_starts == [column + (offset + row) * STRIDE for row in WINDOW_ROWS]
            columns[column - 0x7700] += 1
            positions[column - 0x7700, offset] += 1
            if frame_observer is not None:
                frame_observer(cpu)
        phases.append(dict(keys=keys, frames=count, viewport_columns=dict(sorted(columns.items())),
                           positions=[dict(column=column, vertical_offset=y, frames=frames)
                                      for (column, y), frames in sorted(positions.items())]))
    assert set().union(*(row['viewport_columns'].keys() for row in phases)) == set(range(59))
    assert not field_accesses and not storage_accesses and background_reads
    assert metadata_before == bytes(memory.banks[5][address - 0x4000] for address in FIELDS)
    padding_reads = sum(count for (_, column), count in background_reads.items() if column >= 90)
    assert padding_reads == 0
    if schedule == SCHEDULE:
        assert all(position['vertical_offset'] == 0 for phase in phases for position in phase['positions'])
    else:
        expected_offsets = {0: 22, 5: 4, 7: 4, 11: 2}
        for phase, boundary in ((phases[3], 0), (phases[7], 58)):
            positions = {(row['column'], row['vertical_offset']): row['frames'] for row in phase['positions']}
            assert positions == {(boundary, y): count for y, count in expected_offsets.items()}, phase
        assert {row for page, row in restored_rows if page == 14} == set(range(178, 188))
        assert sum(count for (page, _), count in restored_rows.items() if page == 14) == 960
    result = dict(phases=phases, frame_count=sum(row['frames'] for row in phases),
                source_rows=ROWS, source_columns=STRIDE, viewport_columns_traced=59,
                background_reads_472C=[dict(bank=page, column=column, reads=count)
                                       for (page, column), count in sorted(background_reads.items())],
                background_rows_472C=[dict(bank=page, row=row, reads=count)
                                      for (page, row), count in sorted(restored_rows.items())],
                background_padding_reads=padding_reads,
                scene_metadata_accesses=0, SourceRows_and_Unknown0B_preserved=True)
    if mode == 1:
        assert {value for _, port, value in ports.paging_writes if port == 0x1FFD} == {0, 0x10}
    if mode == 2:
        assert {pc for pc, port, _ in ports.paging_writes if port == 0xFFF7} == {0x2A53}
        assert not dos_paged
    if mode:
        result['paging_writes'] = [dict(PC=pc, port=port, value=value, count=count)
                                   for (pc, port, value), count in sorted(ports.paging_writes.items())]
    return result


def inspect_machine_edge_jumps(mode):
    captured = []
    rom = model_rom_context(ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom')

    def capture(cpu):
        memory = cpu.memory
        assert cpu.registers[PC] == 0x4030 and memory.mode == mode and memory[0x5F5E] == mode
        captured.append(dict(banks=tuple(bytes(bank) for bank in memory.banks),
            roms=tuple(bytes(image) for image in memory.roms), page=memory.o7ffd,
            registers=tuple(cpu.registers), mode=mode, raw_7ffd=memory.raw_7ffd,
            extended_page_bit=memory.extended_page_bit, atm_window_pages=tuple(memory.atm_window_pages),
            basic_rom=rom[0], dos_rom=rom[1]))

    disk, entries = catalogue_fixture()
    boot = check_handoff(rom, disk, entries, mode=mode, engine_entry_observer=capture)
    assert len(captured) == 1 and boot['mode_at_both_entries'] == mode
    result = observe(captured[0], EDGE_JUMPS)
    pentagon = json.loads((ROOT / 'Tools/Disasm/Reports/ReachedArchiveSceneEdgeJumpVerification.json').read_bytes())
    for key in ('phases', 'background_reads_472C', 'background_rows_472C'):
        assert json.loads(json.dumps(result[key])) == pentagon[key]
    return result | dict(passed=True, machine='Scorpion' if mode == 1 else 'ATM-2', restored_catalogue_fixture=True,
                         viewport_positions_and_background_reads_match_pentagon=True,
                         original_disk_sha256=sha256((ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest(),
                         initial_bank_sha256=[sha256(bank).hexdigest() for bank in captured[0]['banks']],
                         assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--edge-jumps', action='store_true')
    modes.add_argument('--scorpion-edge-jumps', action='store_true')
    modes.add_argument('--atm-edge-jumps', action='store_true')
    args = parser.parse_args()
    if args.scorpion_edge_jumps or args.atm_edge_jumps:
        mode = 1 if args.scorpion_edge_jumps else 2
        result = inspect_machine_edge_jumps(mode)
        tag = 'Scorpion' if mode == 1 else 'Atm'
        report = ROOT / 'Tools/Disasm/Reports' / f'ReachedArchiveScene{tag}EdgeJumpVerification.json'
        report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        print(f"{result['machine']}: {result['frame_count']} кадров, истоки и границы фона проверены")
        raise SystemExit(0)
    result = {}

    def capture(snapshot):
        assert not result
        result.update(observe(snapshot, EDGE_JUMPS if args.edge_jumps else SCHEDULE))

    original_report = ROOT / 'Tools/Disasm/Reports/ArchiveResidualSpriteCodeVerification.json'
    original_bytes = original_report.read_bytes()
    write_text = Path.write_text

    def preserve_report(path, data, *args, **kwargs):
        if path == original_report:
            return len(data)
        return write_text(path, data, *args, **kwargs)

    with patch.object(Path, 'write_text', preserve_report):
        boot = boot_check(engine_snapshot_observer=capture)
    assert original_report.read_bytes() == original_bytes
    assert boot['passed'] and result
    result.update(passed=True, original_disk_sha256=boot['original_disk_sha256'],
                  producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  initial_bank_sha256=boot['initial_engine_checkpoint']['bank_sha256'],
                  IRQ_scheduled_at_frame_boundaries=True, restored_catalogue_fixture=True,
                  scene_fields_not_assigned=True, assembly_executed=False, native_execution=False)
    filename = ('ReachedArchiveSceneEdgeJumpVerification.json' if args.edge_jumps
                else 'ReachedArchiveSceneHorizontalVerification.json')
    (ROOT / 'Tools/Disasm/Reports' / filename).write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(result['frame_count'], result['viewport_columns_traced'], result['background_padding_reads'])
