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
from skoolkit.simutils import PC, SP


WORKING = 0xCEFA
NODES = tuple(0xC701 + index * 14 for index in range(18))
WATCHED = {WORKING, *NODES}
EXPECTED_STORES = [(WORKING, 0xED07), (WORKING, 0xED49), (NODES[0], 0xEEEA), (WORKING, 0xEEFF)]


class FlagMemory(SliceableMemory):
    active = False

    def __init__(self, **options):
        super().__init__(**options)
        self.events = []

    def bind_registers(self, registers):
        self.registers = registers

    def observe(self, kind, address, value):
        if self.active and self.o7ffd & 7 == 4 and address in WATCHED:
            self.events.append((kind, address, self.registers[PC], value))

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
    headers = []

    def observe(fixture, pc):
        if pc == 0xED41 and memory.o7ffd & 7 == 4:
            start = fixture.sim.registers[SP]
            assert start == records(d3d, catalog_offset)['pointer']
            headers.append((start, *memory[start:start + 2]))

    execution = fixture.run(entry, observe)
    if not execution['seen'].get('E07F'):
        assert not headers and not memory.events
        return dict(entry=entry, frame=False, IRQs=execution['wakes'])
    assert execution['seen']['E07F'] == len(headers) == 1
    model_pointer, size, scale = headers[0]
    assert scale in (2, 3) and size in (96, 109, 120)
    stores = [(address, pc, value) for kind, address, pc, value in memory.events if kind == 'write']
    assert [(address, pc) for address, pc, _ in stores] == EXPECTED_STORES
    flags = stores[0][2]
    assert flags in (0, 1)
    assert all(value == flags for _, _, value in stores)
    assert all(value == flags and address in (WORKING, NODES[0])
               for kind, address, pc, value in memory.events if kind == 'read')
    return dict(entry=entry, frame=True, IRQs=execution['wakes'], flags=flags,
                model_pointer=model_pointer, size=size, scale=scale,
                reads_by_PC=dict(sorted(Counter(pc for kind, _, pc, _ in memory.events
                                               if kind == 'read').items())))


def inspect():
    _, _, banks = make_context()
    d3d = payload(6)
    banks[4][:len(d3d)] = list(d3d)
    for pc, raw in ((0xED41, 'c1'), (0xED07, '32face'), (0xED49, '77'),
                    (0xEEEA, 'e5'), (0xEEFF, 'ed53face')):
        raw = bytes.fromhex(raw)
        assert d3d[pc - 0xC000:pc - 0xC000 + len(raw)] == raw
    profiles = []
    for selector, model_count in ((0, 7), (1, 4)):
        for model in range(model_count):
            offset = 4 * (model + (7 if selector else 0))
            for rectangle in ((1, 1, 16, 12), (3, 2, 24, 18), (1, 1, 2, 3)):
                fixture = Fixture(banks, selector, model, rectangle, memory_type=FlagMemory, cpu_type=WatchedCPU)
                frames = [frame(fixture, 0x6877, d3d, offset)]
                if rectangle[2] >= 4:
                    for _ in range(3):
                        put(fixture.memory, 0x7FFE, (255, 63))
                        fixture.sim.registers[:] = fixture.initial
                        fixture.wakes = 0
                        frames.append(frame(fixture, 0x68EA, d3d, offset))
                assert all(row['frame'] == (rectangle[2] >= 4) for row in frames)
                profiles.append(dict(selector=selector, model=model, rectangle=rectangle, frames=frames))
    values = Counter(row['flags'] for profile in profiles for row in profile['frames'] if row['frame'])
    assert len(profiles) == 33 and sum(values.values()) == 88
    return dict(passed=True, disk_sha256=sha256(DISK).hexdigest(),
                d3d_sha256=sha256(d3d).hexdigest(), physical_bank=4, profiles=profiles,
                observed_flags=dict(sorted(values.items())), fixture_selected_catalog_rows=True,
                IRQ_only_at_explicit_HALT=True, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/PreviewCatalogFlagsVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(result['observed_flags'])
