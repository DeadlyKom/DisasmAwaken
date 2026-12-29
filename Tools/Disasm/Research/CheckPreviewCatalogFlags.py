"""Флаги рабочих записей при предпросмотре всех исходных моделей.

Документация: ../../../Docs/PreviewQueue.md#флаги-в-предпросмотре-всех-моделей-каталога
"""
from collections import Counter
from hashlib import sha256
import json

from CheckInitialZeroTailAccesses import WatchedCPU
from CheckStationFlightCycle import DISK, ROOT, payload
from PreviewModelGroups import records
from ProbeShipPreviewCallbacks import Fixture, make_context, put
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import A, PC, SP, get_registers


WORKING = 0xCEFA
NODES = tuple(0xC701 + index * 14 for index in range(18))
WATCHED = {WORKING, *NODES}
MASKS = range(0xC000, 0xC200)
EXPECTED_STORES = [(WORKING, 0xED07), (WORKING, 0xED49), (NODES[0], 0xEEEA), (WORKING, 0xEEFF)]


class FlagMemory(SliceableMemory):
    active = False

    def __init__(self, **options):
        super().__init__(**options)
        self.events = []
        self.mask_accesses = Counter()

    def bind_registers(self, registers):
        self.registers = registers

    def observe(self, kind, address, value):
        if self.active and self.o7ffd & 7 == 4:
            if address in WATCHED:
                self.events.append((kind, address, self.registers[PC], value))
            elif address in MASKS:
                self.mask_accesses[kind, address, self.registers[PC]] += 1

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if isinstance(address, int):
            self.observe('read', address, value)
        return value

    def __setitem__(self, address, value):
        self.observe('write', address, value)
        super().__setitem__(address, value)


def frame(fixture, entry, d3d, catalog_offset):
    memory = fixture.memory
    memory.events.clear()
    memory.mask_accesses.clear()
    headers = []
    angle_entries = []

    def observe(fixture, pc):
        if pc == 0xE07F and memory.o7ffd & 7 == 4:
            angle_entries.append((fixture.sim.registers[A], *memory[0xCDC7:0xCDCA]))
        if pc == 0xED41 and memory.o7ffd & 7 == 4:
            start = fixture.sim.registers[SP]
            assert start == records(d3d, catalog_offset)['pointer']
            headers.append((start, *memory[start:start + 2]))

    execution = fixture.run(entry, observe)
    assert bytes(memory.banks[4][:len(MASKS)]) == d3d[:len(MASKS)]
    if not execution['seen'].get('E07F'):
        assert not angle_entries and not headers and not memory.events and not memory.mask_accesses
        return dict(entry=entry, frame=False, IRQs=execution['wakes'])
    assert execution['seen']['E07F'] == len(headers) == 1
    model_pointer, size, scale = headers[0]
    (selector, first, second, third), = angle_entries
    angles_after = [8, (second + 2) & 255, 0] if selector == 1 else [
        (first + 1) & 255, (second + 2) & 255, (third + 3) & 255]
    assert memory.banks[4][0xDC7:0xDCA] == angles_after
    assert scale in (2, 3) and size in (96, 109, 120)
    stores = [(address, pc, value) for kind, address, pc, value in memory.events if kind == 'write']
    assert [(address, pc) for address, pc, _ in stores] == EXPECTED_STORES
    flags = stores[0][2]
    assert flags == int(angles_after[0] == angles_after[2] == 0)
    assert all(value == flags for _, _, value in stores)
    assert all(value == flags and address in (WORKING, NODES[0])
               for kind, address, pc, value in memory.events if kind == 'read')
    mask_indices = Counter()
    mask_sites = Counter()
    for (kind, address, pc), count in memory.mask_accesses.items():
        index = (address >> 1) & 7
        assert kind == 'read' and index < 5, (kind, address, pc, index)
        mask_indices[index] += count
        mask_sites[pc] += count
    return dict(entry=entry, frame=True, IRQs=execution['wakes'], flags=flags,
                selector=selector, angles_before=[first, second, third], angles_after=angles_after,
                mask_reads_by_index=dict(sorted(mask_indices.items())),
                mask_reads_by_PC=dict(sorted(mask_sites.items())),
                model_pointer=model_pointer, size=size, scale=scale,
                reads_by_PC=dict(sorted(Counter(pc for kind, _, pc, _ in memory.events
                                               if kind == 'read').items())))


def prepare_preview(banks, selector, model, rectangle):
    fixture = Fixture(banks, selector, model, rectangle, memory_type=FlagMemory, cpu_type=WatchedCPU)
    memory = fixture.memory
    matrix_boot = payload(4)[0x3F9:0x420]
    assert len(matrix_boot) == 0x27
    put(memory, 0x40E0, matrix_boot)
    page = memory.o7ffd
    memory.out7ffd(0x14)
    fixture.sim.run(start=0x40E0, stop=0x4107)
    assert bytes(memory[0xC20C:0xC21E]) == bytes.fromhex(
        'FF7F 0000 0000 0000 FF7F 0000 0000 0000 FF7F')
    memory.out7ffd(page)
    fixture.sim.registers[:] = fixture.initial
    return fixture


def check_angle_cycle(banks, d3d, selector, model, catalog_offset):
    fixture = prepare_preview(banks, selector, model, (1, 1, 16, 12))
    opened = frame(fixture, 0x6877, d3d, catalog_offset)
    assert opened['selector'] == selector
    start = tuple(opened['angles_after'])
    current = start
    samples = set()
    flags = Counter()
    readers = Counter()
    mask_indices, mask_sites = Counter(), Counter()
    for _ in range(128 if selector == 1 else 256):
        assert current not in samples
        samples.add(current)
        put(fixture.memory, 0x7FFE, (255, 63))
        fixture.sim.registers[:] = fixture.initial
        fixture.wakes = 0
        result = frame(fixture, 0x68EA, d3d, catalog_offset)
        assert result['selector'] == selector and tuple(result['angles_before']) == current
        assert result['model_pointer'] == opened['model_pointer']
        current = tuple(result['angles_after'])
        flags[result['flags']] += 1
        readers.update(result['reads_by_PC'])
        mask_indices.update(result['mask_reads_by_index'])
        mask_sites.update(result['mask_reads_by_PC'])
    assert current == start
    return dict(selector=selector, model=model, model_pointer=opened['model_pointer'],
                start_angles=start, end_angles=current, frames=len(samples), flags=dict(flags),
                mask_reads_by_index=dict(sorted(mask_indices.items())),
                mask_reads_by_PC=dict(sorted(mask_sites.items())),
                reads_by_PC=dict(sorted(readers.items())))


def check_mask_observer():
    memory = FlagMemory(banks=[[0] * 0x4000 for _ in range(8)])
    put(memory, 0x4000, (0x7E, 0x77))
    cpu = WatchedCPU(memory)
    memory.bind_registers(cpu.registers)
    controls = []
    for bank in (4, 0):
        memory.out7ffd(0x10 | bank)
        memory.mask_accesses.clear()
        before = bytes(memory.banks[bank])
        for address in MASKS:
            cpu.registers[:] = get_registers(dict(PC=0x4000, HL=address), None, False)
            cpu.run(start=0x4000, stop=0x4002)
        expected = Counter((kind, address, pc) for address in MASKS
                           for kind, pc in (('read', 0x4000), ('write', 0x4001))) if bank == 4 else Counter()
        assert memory.mask_accesses == expected and bytes(memory.banks[bank]) == before
        controls.append(dict(bank=bank, instructions=2 * len(MASKS), accesses=sum(expected.values())))
    return controls


def inspect():
    _, _, banks = make_context()
    d3d = payload(6)
    banks[4][:len(d3d)] = list(d3d)
    for pc, raw in ((0xED41, 'c1'), (0xED07, '32face'), (0xED49, '77'),
                    (0xEEEA, 'e5'), (0xEEFF, 'ed53face')):
        raw = bytes.fromhex(raw)
        assert d3d[pc - 0xC000:pc - 0xC000 + len(raw)] == raw
    profiles, angle_cycles = [], []
    for selector, model_count in ((0, 7), (1, 4)):
        for model in range(model_count):
            offset = 4 * (model + (7 if selector else 0))
            for rectangle in ((1, 1, 16, 12), (3, 2, 24, 18), (1, 1, 2, 3)):
                fixture = prepare_preview(banks, selector, model, rectangle)
                frames = [frame(fixture, 0x6877, d3d, offset)]
                if rectangle[2] >= 4:
                    for _ in range(3):
                        put(fixture.memory, 0x7FFE, (255, 63))
                        fixture.sim.registers[:] = fixture.initial
                        fixture.wakes = 0
                        frames.append(frame(fixture, 0x68EA, d3d, offset))
                assert all(row['frame'] == (rectangle[2] >= 4) for row in frames)
                profiles.append(dict(selector=selector, model=model, rectangle=rectangle, frames=frames))
            angle_cycles.append(check_angle_cycle(banks, d3d, selector, model, offset))
    values = Counter(row['flags'] for profile in profiles for row in profile['frames'] if row['frame'])
    assert len(profiles) == 33 and sum(values.values()) == 88
    assert sum(row['frames'] for row in angle_cycles) == 2304
    cycle_mask_indices = sum((Counter(row['mask_reads_by_index']) for row in angle_cycles), Counter())
    assert cycle_mask_indices and set(cycle_mask_indices) <= set(range(5))
    return dict(passed=True, disk_sha256=sha256(DISK).hexdigest(),
                d3d_sha256=sha256(d3d).hexdigest(), physical_bank=4, profiles=profiles,
                observed_flags=dict(sorted(values.items())), fixture_selected_catalog_rows=True,
                angle_cycles=angle_cycles,
                mask_cycle_reads_by_index=dict(sorted(cycle_mask_indices.items())),
                mask_observer_controls=check_mask_observer(),
                scene_matrix_initialized_by_original_StationBoot=[0x40E0, 0x4107],
                IRQ_only_at_explicit_HALT=True, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/PreviewCatalogFlagsVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(result['observed_flags'])
