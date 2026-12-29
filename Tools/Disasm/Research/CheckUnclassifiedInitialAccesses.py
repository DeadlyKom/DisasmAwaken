"""Обращения к неизвестным дисковым байтам при начальной загрузке станции и ACTION.

Документация: ../../../Docs/UnclassifiedRanges.md#начальные-обращения-при-текущей-разметке
"""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

from CheckInitialZeroTailAccesses import WatchedCPU
from TraceFlight import Memory, PC, ROOT, main as trace


def canonical_load_address(address, page):
    """Адрес исходного отображения физического байта на момент загрузки файла."""
    if address < 0xC000 or page == 0:
        return address
    if page in (2, 5):
        return (0x8000 if page == 2 else 0x4000) + address - 0xC000
    return None


class RangeMemory(Memory):
    active = False

    def __init__(self, source, ranges):
        super().__init__(out7ffd=0x10)
        self.lookup = [None] * 65536
        self.first = defaultdict(dict)
        self.visits = defaultdict(Counter)
        self.source = source
        for index, row in enumerate(ranges):
            start = 0x6000 + row['offset']
            for address in range(start, start + row['length']):
                self.lookup[address] = index

    def observe(self, address, mode, value):
        if not self.active:
            return
        source_address = canonical_load_address(address, self.o7ffd & 7)
        index = self.lookup[source_address] if source_address is not None else None
        if index is None:
            return
        pc = self.registers[PC]
        code_bank = (self.o7ffd & 7) if pc >= 0xC000 else None
        self.visits[index][mode, pc, code_bank] += 1
        self.first[index].setdefault(address, (mode, pc, value, self.source[source_address - 0x6000]))


    def __getitem__(self, address):
        value = super().__getitem__(address)
        self.observe(address, 'read', value)
        return value

    def __setitem__(self, address, value):
        self.observe(address, 'write', value)
        super().__setitem__(address, value)


def main(*, report_name='UnclassifiedInitialAccessesCurrent.json'):
    reports = ROOT / 'Tools/Disasm/Reports'
    assert Path(report_name).name == report_name
    source_map = (reports / 'SourceMap.json').read_bytes()
    source_ranges = json.loads(source_map)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert hashlib.sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    # Команда CPU обращается через верхнее окно к нижнему физическому адресу банка 2.
    controls = RangeMemory(bytes(0xA000), [dict(offset=0x3907, length=1)])
    controls_cpu = WatchedCPU(controls, {'PC': 0x6100})
    controls.registers = controls_cpu.registers
    for location, value in enumerate(bytes.fromhex('3A 07 D9 32 07 D9'), 0x6100):
        controls[location] = value
    for page in (0, 1, 2, 5):
        controls.out7ffd(0x10 | page)
        controls_cpu.registers[PC] = 0x6100
        controls_cpu.run()
        controls_cpu.run()
    assert dict(controls.visits) == {0: Counter({('read', 0x6100, None): 1, ('write', 0x6103, None): 1})}
    assert controls.first[0] == {0xD907: ('read', 0x6100, 0, 0)}
    profiles = {}
    for profile, slot, filename, entry, frames in (
        ('station', 4, '04_STATIONF.C.bin', 0x6300, 8),
        ('flight', 17, '17_ACTION.C.bin', 0x6000, 65),
    ):
        source = (ROOT / 'Tools/Disasm/Extracted/Active' / filename).read_bytes()
        assert len(source) == 0xA000
        entry_record = entries[slot]
        assert source == disk[entry_record['offset']:entry_record['offset'] + entry_record['length']]
        assert hashlib.sha256(source).hexdigest() == entry_record['payload_sha256']
        ranges = [row for row in source_ranges if row['slot'] == slot and row['kind'] == 'unclassified']
        # Масштабы товара уже размечены. Их чтение по #C88F служит отдельным контролем наблюдателя.
        scale = [dict(offset=0x34FA, length=30)] if slot == 4 else []
        memory = RangeMemory(source, ranges + scale)
        for address, value in enumerate(source, 0x6000):
            memory[address] = value
        cpu = WatchedCPU(memory, {'PC': entry, 'SP': 0x5FFF, 'IY': 0x5C3A},
                         config={'fast_ldir': False, 'fast_djnz': False})
        memory.registers = cpu.registers
        result = trace(['--region', profile, '--frames', str(frames)], boot_simulator=cpu,
                       save_reports=False)
        assert result['reason'] == 'requested_frame_entries' and result['frame_entries'] == frames
        if scale:
            accesses = memory.visits.pop(len(ranges))
            actual = memory.first.pop(len(ranges))
            assert accesses == Counter({('read', 0xC88F, 6): 30}), accesses
            assert set(actual) == set(range(0x94FA, 0x9518))
            for a, event in actual.items():
                value = source[a-0x6000]
                assert event == ('read', 0xC88F, value, value)
            scale_control = dict(slot=slot, first_address=0x94FA, code_bank=6, pc=0xC88F, reads=len(actual),
                                 initial_codes=source[0x34FA:0x3518].hex())
        touched = []
        for index, by_address in sorted(memory.first.items()):
            row = ranges[index]
            first = Counter((mode, pc, value == initial) for mode, pc, value, initial in by_address.values())
            touched.append(dict(path=row['path'], file_offset=row['offset'], total_bytes=row['length'],
                addresses_reached=len(by_address), addresses=sorted(by_address),
                first=[dict(mode=mode, pc=pc, value_matches_initial=matches, distinct_addresses=count)
                       for (mode, pc, matches), count in sorted(first.items())],
                accesses=[dict(mode=mode, pc=pc, instruction_bank=bank, count=count)
                          for (mode, pc, bank), count in sorted(memory.visits[index].items())]))
        profiles[profile] = dict(frame_entries=frames, checked_ranges=len(ranges),
                                 checked_bytes=sum(row['length'] for row in ranges),
                                 touched_ranges=touched)
    proof = dict(passed=True, method='actual_cpu_accesses_at_initial_physical_load_addresses',
                 producer_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                 original_disk_sha256=manifest['sha256'],
                 source_map_sha256=hashlib.sha256(source_map).hexdigest(), profiles=profiles,
                 cargo_scale_control=scale_control,
                 original_logical_payloads_checked_against_disk=True,
                 trace_harness_sha256=hashlib.sha256((Path(__file__).parent / 'TraceFlight.py').read_bytes()).hexdigest(),
                 CPU_observer_sha256=hashlib.sha256((Path(__file__).parent / 'CheckInitialZeroTailAccesses.py').read_bytes()).hexdigest(),
                 all_runtime_aliases_tracked=False, semantic_classification_performed=False,
                 upper_window_fixed_bank_aliases_tracked=True,
                 alias_controls=dict(cpu_read_and_same_value_write_address=0xD907, matching_page=2,
                                     nonmatching_pages=[0, 1, 5]),
                 trdos_stub=True, native_execution=False, assembly_executed=False)
    (reports / report_name).write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(profiles, indent=2))


if __name__ == '__main__':
    main()
