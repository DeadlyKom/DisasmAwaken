"""Наблюдение 408 байтов неполных копий во всех маршрутах архивного меню BANK.

Документация: ../../../Docs/BankScreenStrips.md#обращения-к-неполным-копиям-всех-маршрутов
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckBankStripArchiveConsumer import (ROOT, DISK, FIXED_OFFSET, BANK_OFFSET,
    ExtendedMemory, ArchivePorts, Simulator, put, load_banks, check_renderer, SLOTS,
    get_registers, PC)


RANGES = {12: (0xE65C, 0xE7A0), 13: (0xE65C, 0xE6B0)}


class PartialMemory(ExtendedMemory):
    def __init__(self):
        self.partial_watching = False
        self.partial_reads = Counter()
        self.partial_writes = Counter()
        super().__init__()

    def observed_target(self, address):
        if not self.partial_watching or not isinstance(address, int):
            return None
        page = (self.o7ffd & 7) | ((self.o7ffd & 0x40) >> 3)
        bounds = RANGES.get(page)
        return (page, address) if bounds and bounds[0] <= address < bounds[1] else None

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if target := self.observed_target(address):
            self.partial_reads[target] += 1
        return value

    def __setitem__(self, address, value):
        super().__setitem__(address, value)
        if target := self.observed_target(address):
            self.partial_writes[target] += 1


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(DISK).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    files = {}
    for slot in SLOTS:
        entry = entries[slot]
        files[slot] = DISK[entry['offset']:entry['offset'] + entry['length']]
        assert len(files[slot]) == 0x4000
    parent_bytes = (reports / 'BankPartialStripCopiesVerification.json').read_bytes()
    parent = json.loads(parent_bytes)
    assert parent['passed'] and parent['partial_copy_bytes'] == 408
    for row in parent['copies']:
        page = 8 + row['slot'] - 33
        assert RANGES[page] == (0xC000 + row['offset'], 0xC000 + row['end'])
        assert sha256(files[row['slot']][row['offset']:row['end']]).hexdigest() == row['sha256']
    memory = PartialMemory()
    put(memory, 0x6000, DISK[FIXED_OFFSET:FIXED_OFFSET + 0x1000])
    put(memory, 0xC000, DISK[BANK_OFFSET:BANK_OFFSET + 0x4000])
    cpu = Simulator(memory)
    memory.cpu = cpu
    ports = ArchivePorts(memory)
    cpu.set_tracer(ports)
    keys = load_banks(cpu, files, ports)
    # Наблюдение начинается после полной загрузки файлов, её записи не выдаются за использование растров.
    memory.partial_watching = True
    sides = []
    for right in (False, True):
        tables, strips, pixels, wrapped, tails = check_renderer(cpu, files, ports, right=right)
        assert len(tables) == 12 and strips == 166 and pixels == 105060
        assert not memory.partial_reads and not memory.partial_writes
        sides.append(dict(right=right, routes=len(tables), frame_pairs=sum(len(row['strip_pairs']) for row in tables),
                          unique_strips=strips, raster_bytes_written=pixels,
                          partial_copy_reads=0, partial_copy_writes=0))
    # Положительный контроль каждого байта настоящей исходной LDIR по 608E, один перенос при BC=1.
    assert DISK[FIXED_OFFSET + 0x8E:FIXED_OFFSET + 0x90] == bytes.fromhex('edb0')
    assert bytes(memory[0x608E:0x6090]) == bytes.fromhex('edb0')
    expected = Counter()
    for page, (begin, end) in RANGES.items():
        memory.out7ffd(0x50 + page - 8)
        for address in range(begin, end):
            old = memory.banks[page][address - 0xC000]
            cpu.registers[:] = get_registers(dict(PC=0x608E, HL=address, DE=0x67D7, BC=1, SP=0xBFFC), None, False)
            cpu.run()
            assert cpu.registers[PC] == 0x6090
            cpu.registers[:] = get_registers(dict(PC=0x608E, HL=0x67D7, DE=address, BC=1, SP=0xBFFC), None, False)
            cpu.run()
            assert cpu.registers[PC] == 0x6090
            memory.banks[page][address - 0xC000] = old
            expected[page, address] = 1
    assert sum(expected.values()) == 408
    assert memory.partial_reads == memory.partial_writes == expected
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        consumer_script_sha256=sha256((Path(__file__).parent / 'CheckBankStripArchiveConsumer.py').read_bytes()).hexdigest(),
        bank_layout_helper_sha256=sha256((Path(__file__).parent / 'BankScreenStrips.py').read_bytes()).hexdigest(),
        parent_partial_copy_report_sha256=sha256(parent_bytes).hexdigest(),
        ranges=[dict(extended_page=page, begin=begin, end_exclusive=end, bytes=end - begin)
                for page, (begin, end) in sorted(RANGES.items())],
        loaded_keys=keys, sides=sides, partial_copy_reads_in_all_routes=0,
        partial_copy_writes_in_all_routes=0, positive_control_bytes=408,
        positive_read_events=408, positive_write_events=408, positive_control_original_LDIR_PC=0x608E,
        all_route_frame_pairs_each_side=101, source_files_unchanged=True,
        scope='all_12_original_BANK_routes_both_renderer_sides_after_load',
        global_unusedness_proved=False, active_game_entry_proved=False,
        trdos_substituted=True, machine_paging_model=True,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    assert all(row['frame_pairs'] == 101 for row in sides)
    (reports / 'BankPartialCopyAccessVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, frame_pairs=202, watched_bytes=408, reads=0, writes=0,
                         positive_control_events=816)))


if __name__ == '__main__':
    main()
