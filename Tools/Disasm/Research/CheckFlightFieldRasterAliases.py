"""Наложение линейного растра и прицела на поля фиксированного банка 2.

Документация: ../../../Docs/ActionRenderHeaderPhysicalData.md#пиксельные-записи-в-режим-и-соседние-поля
"""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from CheckActionLineRaster import MODES, raster
from CheckActionParameterActivation import RecordedBanks, flat_action, initial_registers
from CheckOpenFieldFlight import DISK, REPORTS, payload, queue_gaps, select_fields
from CheckMusic import Simulator, PC, SP
from ReferenceControlsMarker import marker


MODE = 0x9B8D


class RasterMemory(RecordedBanks):
    def __getitem__(self, address):
        if self.recording and isinstance(address, int) and address in self.watched:
            self.reads.append((self.cpu.registers[PC], address))
        return super().__getitem__(address)

    def __setitem__(self, address, value):
        if self.recording and address in self.watched:
            self.stores.append((self.cpu.registers[PC], address))
        super().__setitem__(address, value)


def prepare(targets, page):
    flat = flat_action()
    banks = [bytearray(16384) for _ in range(8)]
    banks[5][:], banks[2][:], banks[0][:] = flat[0x4000:0x8000], flat[0x8000:0xC000], flat[0xC000:]
    control = payload(23)
    banks[1][0x1ADE:0x1ADE+len(control)] = control
    assert all(len(bank) == 16384 for bank in banks)
    m = RasterMemory(banks=banks, out7ffd=16+page)
    m.watched = targets
    m.cpu = Simulator(m)
    m[0xBFFE], m[0xBFFF] = 255, 63
    return m


def execute(m, entry, expected, writes):
    cpu = m.cpu
    cpu.registers[:] = initial_registers(entry)
    m.writes, m.reads, m.stores = [], [], []
    m.recording = True
    try:
        for _ in range(512):
            if cpu.registers[PC] == 0x3FFF:
                break
            cpu.run()
        else:
            raise AssertionError((entry, cpu.registers[PC]))
    finally:
        m.recording = False
    assert cpu.registers[SP] == 0xC000
    assert Counter(m.writes) == Counter(writes)
    assert m.banks == expected
    return Counter(a for pc, a in m.reads), Counter(a for pc, a in m.stores)


def line(targets):
    m = prepare(targets, 0)
    assert bytes(m[0xDDF0:0xDEF0]) == payload(17)[0x7DF0:0x7EF0] == payload(19)[0x1DF0:0x1EF0]
    assert bytes(m[0xE010:0xE020]) == payload(19)[0x2010:0x2020]
    reads, stores, cases = set(), set(), Counter()
    by_row = Counter()
    for target in sorted(targets):
        y, col = divmod(target - 0x8000, 32)
        assert y > 95
        by_row[y] += 1
        for phase in range(8):
            x, bit = col*8 + phase, 128 >> phase
            first, second = (x, y), (x+1 if x < 255 else x-1, y)
            for opcode, branch, table, name in MODES:
                # Выбран фон, при котором проверяемая операция обязательно меняет целевой пиксель.
                old = 255 if name == 'and' else 0
                m[target] = old
                m[0x8D2A], m[0x8D2B] = first
                m[0x8D2C], m[0x8D2D] = second
                m[0x8D4E], m[0x8D4F], m[0xDE0F] = opcode, branch, table
                expected = [bytearray(bank) for bank in m.banks]
                plan = raster(first, second, opcode, branch, m[0xE000+table:0xE008+table], expected[2])
                writes = list(plan['writes'])
                for addr, value in ((0xDEED, 0xFE), (0xDEEE, 0xBF), (plan['patch'][0], opcode), (plan['patch'][1], branch)):
                    expected[0][addr-0xC000] = value
                    writes.append((0, addr-0xC000, value))
                r, w = execute(m, 0xDDF0, expected, writes)
                assert m[target] == old ^ bit and r[target] and w[target]
                reads.update(pc for pc, addr in m.reads if addr == target)
                stores.update(pc for pc, addr in m.stores if addr == target)
                cases[name] += 1
    return dict(CPU_cases=cases.total(), changed_by_mode=dict(cases), bytes_per_row=dict(by_row),
                target_reads=sorted(reads), target_writes=sorted(stores), original_slots=[17, 19],
                slot_19_identical_code_and_masks=True, executed_slot=17)


def sight(targets):
    m = prepare(targets, 1)
    flat = bytearray(m[0:65536])
    assert flat[0xF094:0xF10D] == payload(23)[0x15B6:0x162F]
    occurrences, changes, masks = Counter(), Counter(), defaultdict(int)
    mode_examples, mode_positions = {}, []
    positions = 0
    for pos in range(65536):
        planned = marker(flat, pos)
        hits = [(address, bits) for address, bits in planned if address in targets]
        if not hits:
            continue
        positions += 1
        m[0x9B19], m[0x9B1A] = pos & 255, pos >> 8
        expected = [bytearray(bank) for bank in m.banks]
        writes = []
        for address, bits in planned:
            expected[2][address-0x8000] ^= bits
            writes.append((2, address-0x8000, expected[2][address-0x8000]))
        r, w = execute(m, 0xF094, expected, writes)
        assert r == w == Counter(address for address, bits in hits)
        for address, bits in hits:
            occurrences[address] += 1
            changes[address] += bool(bits)
            masks[address] |= bits
            if address == MODE:
                mode_positions.append(pos)
                mode_examples.setdefault(bits, pos)
    assert set(occurrences) == set(targets)
    assert all(masks[a] == 255 for a in targets)
    return dict(surveyed=65536, CPU_positions=positions, field_stores=sum(occurrences.values()),
                changed_stores=sum(changes.values()), all_eight_bits_per_byte=True,
                mode_stores=occurrences[MODE], mode_changes=changes[MODE],
                mode_position_bounds=[min(mode_positions), max(mode_positions)], mode_example_by_mask=mode_examples)


def inspect():
    inventory = json.loads((REPORTS / 'OpenFieldReferencesInspection.json').read_bytes())
    assert inventory['original_storage']['original_sha256'] == sha256(DISK).hexdigest()
    selected, _ = select_fields(inventory['fields'])
    targets = {0x8000+offset: name for (bank, offset), name in selected.items() if bank == 2 and offset < 0x2000}
    # По-прежнему проверяем весь байт режима как пиксели независимо от остатка открытых полей.
    assert payload(17)[MODE-0x6000] == 0
    assert targets.setdefault(MODE, 'FRenderHeaderState.ModeBits') == 'FRenderHeaderState.ModeBits'
    assert payload(17)[0x3CF2] == 0x22 and 0x9CF2 not in targets
    targets[0x9CF2] = 'FStoredMapOrder.Layout'
    assert not targets.keys() & queue_gaps().keys()
    targets.update(queue_gaps())
    assert not any(0x8000 <= a < 0x8C00 for a in targets)
    lines = line(targets)
    markers = sight(targets)
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                bytes_by_structure=dict(Counter(name.split('.')[0] for name in targets.values())),
                watched=len(targets), addresses_by_name={name: sorted(a for a in targets if targets[a] == name)
                                                        for name in sorted(set(targets.values()))},
                line=lines, marker=markers, all_eight_banks_and_write_multiplicity_verified=True,
                artificial_coordinates=True, regular_game_paths_to_aliases_proved=False,
                interrupts=False, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    report = inspect()
    (REPORTS / 'FlightFieldRasterAliasesVerification.json').write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(report['watched'], report['line']['CPU_cases'], report['marker']['CPU_positions'])
