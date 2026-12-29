"""Обращения к полям ACTION и CONTROL в трёх ветвях из общего снимка полёта.

Документация: ../../../Docs/ConformancePlan.md#поля-в-достигнутом-полёте
"""
from collections import Counter, defaultdict
from contextlib import contextmanager, redirect_stdout
from hashlib import sha256
from pathlib import Path
import io
import json

from CheckAwakenBasicRun import BasicLoadMemory
from CheckMusic import Simulator
from CheckRenderQueueStateLifetime import (DESTINATION, DISK, FRAME, ObservedKeys, PC, REPORTS, ROOT,
    SEGMENTS, SP, check_flight, check_intro_transition, payload, steer)
from skoolkit.simutils import H, L


def physical(address, page):
    return ((5, 2, page)[(address >> 14)-1], address & 0x3FFF)


def queue_gaps():
    # Отдельный контроль всех пропусков исходного пула из 18 узлов в банке 2.
    assert payload(17)[0x2F00:0x2FFC] == bytes(252)
    return {0x8F00 + 14*i + j: 'FActionRenderNode.' + name for i in range(18)
            for j, name in ((1, 'GapAfterNext'), (2, 'GapBeforeMode'))}


def select_fields(fields):
    selected = {}
    layout = {}
    for row in fields:
        key = row['structure'] + '.' + row['field']
        for item in row['disk_instances']:
            slot = item['slot']
            if slot not in (17, 23):
                continue
            addr, offset, width = item['address'], item['file_offset'], item['width']
            if slot == 23:
                assert addr - offset == 0xDADE and 0xE68D <= addr < 0xE6BD
                page = 1
            elif addr < 0x8000:
                assert addr - offset == 0x5DC3 and 0x77C1 <= addr <= 0x7857
                page = 5
            else:
                assert addr - offset == 0x6000 and addr < 0xC000
                page = 2
            raw = bytes.fromhex(item['original_hex'])
            source = item['disk_offset']
            assert DISK[source:source+width] == payload(slot)[offset:offset+width] == raw
            for i, byte in enumerate(raw):
                target = physical(addr+i, page)
                assert target[0] == page and target not in selected
                selected[target] = key
                layout[target] = (source+i, byte)
    return selected, layout


class Accesses:
    def __init__(self, memory, targets):
        self.memory = memory
        self.targets = targets
        self.addresses = set()
        self.counts = Counter()
        self.touched = defaultdict(set)
        self.other_page = Counter()
        self.changed = Counter()
        for bank, offset in targets:
            self.addresses.add(0xC000 + offset)
            if bank in (2, 5):
                self.addresses.add((0x8000 if bank == 2 else 0x4000) + offset)

    def append(self, event):
        kind, addr, pc = event
        page = self.memory.o7ffd & 7
        target = physical(addr, page)
        if target not in self.targets:
            self.other_page[page] += 1
            return
        field = self.targets[target]
        pc_bank = 'ROM' if pc < 0x4000 else str(physical(pc, page)[0])
        self.counts[field, kind, pc_bank, pc, addr >= 0xC000 and target[0] in (2, 5)] += 1
        self.touched[field, kind].add(target)

    @contextmanager
    def watch(self, cpu):
        m = self.memory
        assert not m.watched_addresses and m.watched_upper_bank is None
        saved = m.registers, m.watched_accesses
        m.registers = cpu.registers
        m.watched_addresses = frozenset(self.addresses)
        m.watched_accesses = self
        try:
            yield
        finally:
            m.registers, m.watched_accesses = saved
            m.watched_addresses = frozenset()

    def summary(self):
        rows = []
        for name, size in sorted(Counter(self.targets.values()).items()):
            stats = {}
            for op in ('read', 'write'):
                sites = [dict(bank=bank, pc=pc, via_upper_alias=alias, count=count)
                         for (field, kind, bank, pc, alias), count in sorted(self.counts.items())
                         if field == name and kind == op]
                stats[op] = dict(count=sum(s['count'] for s in sites), sites=sites,
                                 distinct_bytes=len(self.touched[name, op]))
            rows.append(dict(name=name, bytes=size, different_at_start=self.changed[name], **stats))
        return dict(fields=rows,
                    read_fields=sum(bool(r['read']['count']) for r in rows),
                    written_fields=sum(bool(r['write']['count']) for r in rows),
                    untouched_fields=sum(not (r['read']['count'] or r['write']['count']) for r in rows))


def controls(basic, targets):
    memory = BasicLoadMemory()
    memory.roms = (basic, basic)
    cpu = Simulator(memory)
    orig = [bytes(b) for b in memory.banks]
    probe = Accesses(memory, targets)
    expected = Counter()
    with probe.watch(cpu):
        for page in (0, 1, 2, 5):
            memory.out7ffd(16 | page)
            for op, opcode in (('read', 0x7E), ('write', 0x77)):
                pc = basic.index(bytes([opcode]))
                for address in sorted(probe.addresses):
                    cpu.registers[H], cpu.registers[L] = divmod(address, 256)
                    cpu.registers[PC] = pc
                    cpu.registers[0] = memory.memory[address >> 14][address & 0x3FFF]
                    cpu.run()
                    assert cpu.registers[PC] == pc + 1
                    bank = 5 if address < 0x8000 else 2 if address < 0xC000 else page
                    target = bank, address & 0x3FFF
                    if target in targets:
                        expected[targets[target], op, 'ROM', pc, address >= 0xC000 and bank in (5, 2)] += 1
    assert expected == probe.counts and orig == [bytes(b) for b in memory.banks]
    assert sum(expected.values()) + sum(probe.other_page.values()) == 8 * len(probe.addresses)
    return dict(operations=8*len(probe.addresses), wrong_pages=sum(probe.other_page.values()),
                read_and_same_value_write=True, pages=[0, 1, 2, 5])


def inspect():
    basic = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    symbols = json.loads((REPORTS / 'Symbols.json').read_bytes())
    inventory = json.loads((REPORTS / 'OpenFieldReferencesInspection.json').read_bytes())
    replay = json.loads((REPORTS / 'RenderQueueStateLifetimeVerification.json').read_bytes())
    assert inventory['original_storage']['original_sha256'] == sha256(DISK).hexdigest() == replay['disk_sha256']
    targets, layout = select_fields(inventory['fields'])
    # Одновременно сохраняем контроль ModeBits за пределами подсчёта открытых полей.
    mode = 'FRenderHeaderState.ModeBits'
    mode_cell = physical(0x9B8D, 0)
    assert targets and mode_cell not in targets and payload(17)[0x3B8D] == 0
    header = 'FStoredMapOrder.Layout'
    cell = physical(0x9CF2, 0)
    assert cell not in targets and payload(17)[0x3CF2] == 0x22
    holes = {physical(addr, 0): name for addr, name in queue_gaps().items()}
    assert len(holes) == 36 and not targets.keys() & holes.keys()
    observed = targets | holes | {mode_cell: mode, cell: header}
    tested = controls(basic, observed)

    def trace(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context):
        boot = check_flight(cpu, ports, basic_rom, dos_rom, set_rom, mark_context=mark_context,
                            stock=(7, 0), symbols=symbols, coordinates=(250, 68), finish_first_frame=False)
        assert boot['selected_context'] == DESTINATION and boot['accepted']
        memory, registers = cpu.memory, cpu.registers
        saved = tuple(bytes(bank) for bank in memory.banks)
        initial = registers.copy()
        changed = Counter(targets[b, o] for (b, o), (_, byte) in layout.items() if saved[b][o] != byte)
        profiles, total = [], Accesses(memory, observed)
        for (profile, frames), ref in zip(SEGMENTS, replay['profiles'], strict=True):
            for bank, original in zip(memory.banks, saved, strict=True):
                bank[:] = original
            registers[:] = initial
            memory.out7ffd(16)
            keys = ObservedKeys(memory)
            cpu.set_tracer(keys)
            probe = Accesses(memory, observed)
            with probe.watch(cpu):
                for frame in range(1, frames + 1):
                    if profile == 'navigation':
                        steer(keys, frame)
                    elif profile == 'straight_boost':
                        keys.boost_pressed = frame >= 33
                    cpu.run(FRAME, FRAME, interrupts=True)
                    assert (registers[PC], registers[SP], memory.o7ffd) == (FRAME, 0xBFFC, 16)
            assert (ref['profile'], ref['frames'], ref['ports_sha256']) == (profile, frames, keys.ports.hexdigest())
            total.counts.update(probe.counts)
            for key, visits in probe.touched.items():
                total.touched[key].update(visits)
            checks = sum(n for key, n in probe.counts.items() if key[0] == mode)
            profiles.append(dict(profile=profile, frames=frames, accesses=sum(probe.counts.values()) - checks,
                                 mode_control_accesses=checks, wrong_upper_page_including_control=dict(probe.other_page),
                                 ports_sha256=keys.ports.hexdigest()))
        changed[mode] = int(saved[mode_cell[0]][mode_cell[1]] != payload(17)[0x3B8D])
        changed[header] = int(saved[cell[0]][cell[1]] != payload(17)[0x3CF2])
        for (bank, offset), name in holes.items():
            changed[name] += int(saved[bank][offset] != 0)
        total.changed = changed
        gaps = [r for r in total.summary()['fields'] if r['name'] in holes.values()]
        assert len(gaps) == 2 and all(row['bytes'] == 18 and not row['read']['count']
                                      and not row['write']['count'] for row in gaps)
        layout_control, = [r for r in total.summary()['fields'] if r['name'] == header]
        assert (layout_control['read']['count'], layout_control['write']['count']) == (0, 0)
        reference, = [r for r in total.summary()['fields'] if r['name'] == mode]
        assert (reference['read']['count'], reference['write']['count']) == (2846, 1000)
        # Выбираем только исходный набор наблюдений для сводки об открытых полях.
        active = Accesses(memory, targets)
        active.changed, active.counts, active.touched = changed, total.counts, total.touched
        summary = active.summary()
        assert sum(row['accesses'] for row in profiles) == sum(
            row[kind]['count'] for row in summary['fields'] for kind in ('read', 'write'))
        return dict(profiles=profiles, mode_control=reference, layout_control=layout_control, gap_controls=gaps, **summary)

    with redirect_stdout(io.StringIO()):
        run = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=trace)
    selection = sorted((bank, offset, *layout[bank, offset], name) for (bank, offset), name in targets.items())
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                selection_sha256=sha256(json.dumps(selection).encode()).hexdigest(),
                bytes_by_bank=dict(Counter(b for b, _ in targets)), controls=tested,
                all_fields_in_inventory=len(inventory['fields']), interrupts=True,
                unobserved_proves_unused=False, field_role_implied_by_address=False,
                native_execution=False, assembly_executed=False, **run['flight_transition'])


if __name__ == '__main__':
    report = inspect()
    (REPORTS / 'OpenFieldFlightVerification.json').write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('fields', len(report['fields']), 'read', report['read_fields'], 'written', report['written_fields'],
          'untouched', report['untouched_fields'])
