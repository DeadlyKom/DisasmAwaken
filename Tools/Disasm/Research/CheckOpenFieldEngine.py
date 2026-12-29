"""Поля отдельного ENGINE от загрузки через TR-DOS до кадров обоих бойцов.

Документация: ../../../Docs/ConformancePlan.md#поля-в-достигнутом-полёте
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckArchiveFighterFieldsDosLoad import FieldCPU, FieldMemory, model, model_rom_context
from CheckOpenFieldFlight import Accesses, DISK, REPORTS, ROOT, physical
from FighterAssetData import decode, original
from skoolkit.simutils import IFF, IXh, IXl, PC, SP, T


FRAME = 0x4030
BAR = 'FFighterPoseHeader.RepeatFlags'
ACTION = 'FArchiveEngineFighter.ActionFlags'


def select_fields(fields):
    targets, source = {}, {}
    for row in fields:
        for item in row['disk_instances']:
            slot, offset, width = item['slot'], item['file_offset'], item['width']
            if slot not in (39, 46):
                continue
            disk_offset = item['disk_offset']
            if slot == 39:
                assert disk_offset == model.ENTRIES[39]['offset'] + offset and width == 1
                copies = [(0, offset), (0, offset + 0x1000)]
            else:
                assert disk_offset == model.FIXED_OFFSET + offset and item['address'] == 0x4000 + offset
                copies = [(5, offset)]
            assert DISK[disk_offset:disk_offset + width].hex() == item['original_hex']
            for page, base in copies:
                for i in range(width):
                    target = page, base+i
                    assert target not in targets
                    targets[target] = row['structure'] + '.' + row['field']
                    source[target] = disk_offset+i
    return targets, source


class Memory(FieldMemory):
    handle = None

    def record(self, kind, address):
        if not self.inside_CPU or self.handle is None:
            return
        if not isinstance(address, int):
            for a in range(*address.indices(65536)):
                self.record(kind, a)
            return
        if address not in self.handle.addresses:
            return
        # Расширенный селектор использует бит 6 порта как старший разряд номера страницы.
        page = (self.o7ffd & 7) | ((self.o7ffd & 0x40) >> 3)
        target = physical(address, page)
        if target not in self.handle.targets:
            self.handle.other_page[page] += 1
            return
        bank, offset = target
        assert self.memory[address >> 14] is self.banks[bank]
        field = self.handle.targets[target]
        pc = self.cpu.registers[PC]
        pc_bank = 'ROM' if pc < 0x4000 else str(physical(pc, page)[0])
        self.handle.counts[field, kind, pc_bank, pc, address >= 0xC000 and bank == 5] += 1
        self.handle.touched[field, kind].add((bank, offset))


def branch_control(cpu):
    """На каждом достигнутом конце группы проверяем обе ветви отдельно от игрового прогона."""
    address = 256 * cpu.registers[IXh] + cpu.registers[IXl] + 0x1D
    assert address in (0x485F, 0x48B2)
    image = bytearray(65536)
    image[0x4000:0x8000] = cpu.memory.banks[5]
    assert image[0x4218:0x421E].hex() == 'ddcb1d762807'
    trial = model.Simulator(image)
    outcomes = {}
    for value in range(256):
        trial.memory[address] = value
        trial.registers[:] = cpu.registers
        trial.run()
        trial.run()
        branch = bool(value & 0x40)
        assert trial.registers[PC] == (0x421E if branch else 0x4225)
        registers = tuple(trial.registers)
        assert outcomes.setdefault(branch, registers) == registers
    return address


def play(cpu, targets, source, saved, initial, page, mask):
    m, r = cpu.memory, cpu.registers
    for bank, data in zip(m.banks, saved, strict=True):
        bank[:] = data
    r[:] = initial
    m.out7ffd(page)
    ports = model.ArchivePorts(m)
    cpu.set_tracer(ports)
    probe = Accesses(m, targets)
    m.handle = probe
    probe.changed = Counter(targets[b, o] for (b, o), pos in source.items() if m.banks[b][o] != DISK[pos])
    altered = [(b, o) for (b, o), name in targets.items() if name in (BAR, ACTION)]
    for b, o in altered:
        m.banks[b][o] ^= mask
    keys = [None] * 64 + [(0xFDFE, 4), None, (0xDFFE, 4), None]
    snapshots, displays = [], set()
    decisions = Counter()

    def observe(pc):
        if pc == 0x4218 and not mask:
            decisions[branch_control(cpu)] += 1

    for step, key in enumerate(keys):
        ports.menu_key = key
        assert r[PC] == FRAME and r[IFF]
        r[T] = (r[T] // cpu.frame_duration + 1) * cpu.frame_duration
        assert cpu.accept_interrupt(r, m, 0x4048)
        model.run_to(cpu, FRAME, observe)
        cpu.run()
        model.run_to(cpu, FRAME, observe)
        assert r[SP] == 0x6000 and m.o7ffd == 0x1F
        if step >= 64:
            side = model.STATE if step < 66 else model.SECOND_STATE
            expected = (2 if m[side] else 1) if key else 0
            assert m[side + 5] == m[side + 6] == expected
        displays.add(sha256(m.banks[7][:0x1800]).hexdigest())
        # Никакой коррекции памяти программы между кадрами.
        # Убираем проверяемые биты только из копий, участвующих в сравнении.
        image = [bytearray(bank) for bank in m.banks]
        for b, o in altered:
            image[b][o] ^= mask
        snapshots.append((tuple(r), tuple(ports.pages), tuple(sha256(bank).digest() for bank in image)))
    assert len(displays) > 1
    if not mask:
        assert set(decisions) == {0x485F, 0x48B2}
        assert sum(decisions.values()) == probe.counts[ACTION, 'read', '5', 0x4218, False]
    return probe.summary(), snapshots, len(displays), dict(probe.other_page), decisions


def repeat_controls():
    """Оставляем обе копии BAR и рабочие флаги в контроле независимо от списка открытых полей."""
    bar, banks = original()
    _, groups, _, _ = decode(bar, banks)
    offset = model.ENTRIES[39]['offset']
    assert DISK[offset:offset + len(bar)] == bar
    targets, source = {}, {}
    for group in groups:
        pos = group['offset'] + 1
        for base in (0, 0x1000):
            key = (0, base + pos)
            targets[key], source[key] = BAR, offset + pos
    for addr in (model.STATE, model.SECOND_STATE):
        key = (5, addr - 0x4000 + 0x1D)
        targets[key], source[key] = ACTION, model.FIXED_OFFSET + key[1]
        assert DISK[source[key]] == 0
    assert Counter(targets.values()) == {BAR: 74, ACTION: 2}
    return targets, source


def subset(report, names):
    rows = [r for r in report['fields'] if r['name'] in names]
    assert len(rows) == len(names)
    return dict(fields=rows, read_fields=sum(r['read']['count'] > 0 for r in rows),
                written_fields=sum(r['write']['count'] > 0 for r in rows),
                untouched_fields=sum(r['read']['count'] + r['write']['count'] == 0 for r in rows))


def inspect():
    inventory = json.loads((REPORTS / 'OpenFieldReferencesInspection.json').read_bytes())
    assert inventory['original_storage']['original_sha256'] == sha256(DISK).hexdigest()
    active, active_source = select_fields(inventory['fields'])
    controls, controls_source = repeat_controls()
    assert active.keys().isdisjoint(controls) and set(active.values()).isdisjoint(controls.values())
    # Отдельно следим за семью байтами, которые попадают в поток пикселей при ошибочной геометрии.
    idle = {0x4A51:'FArchiveEngineScene.SourceRows', 0x4A52:'FArchiveEngineScene.SourceRows',
            0x4A56:'FArchiveEngineScene.VerticalGap'}
    for base in (model.STATE, model.SECOND_STATE):
        idle[base+8] = 'FArchiveEngineFighter.WidthGap'
        idle[base+10] = 'FArchiveEngineFighter.HeightGap'
    dormant = {(5, addr-0x4000):name for addr,name in idle.items()}
    physical_source = {key:model.FIXED_OFFSET + key[1] for key in dormant}
    assert all(DISK[offset] == (203 if key[1] == 0xA51 else 0) for key,offset in physical_source.items())
    assert dormant.keys().isdisjoint(active | controls) and len(dormant) == 7
    targets, source = active | controls | dormant, active_source | controls_source | physical_source
    basic, dos, sysvars = model_rom_context(ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom')
    m = Memory()
    model.put(m, 0x4000, DISK[model.FIXED_OFFSET:model.FIXED_OFFSET+0x1100])
    model.put(m, 0x5C00, sysvars)
    m[0x5D06], m[0x5F5E] = 9, 0
    cpu = FieldCPU(m, {'PC': 0x4000, 'IY': 0x5C3A})
    cpu.set_tracer(model.ArchivePorts(m))
    boot = Accesses(m, targets)
    m.handle = boot
    requests = [(40+i, 0x58+i, 0xC000) for i in range(4)]
    requests.extend([(30, 0x5B, 0x7700), (39, 0x18, 0xC000), (39, 0x18, 0xD000)])
    loads = model.service_requests(cpu, requests, (basic, dos))
    model.run_to(cpu, FRAME)
    assert cpu.registers[SP] == 0x6000 and len(loads) == 7 and cpu.ROM_steps > 0
    assert all(row['physical_sectors'] for row in loads)
    assert len(boot.touched[BAR, 'write']) == boot.counts[BAR, 'write', 'ROM', 0x3FEC, False] == 74
    assert all(m.banks[b][o] == DISK[pos] for (b, o), pos in source.items() if targets[b, o] == BAR)
    state = tuple(bytes(bank) for bank in m.banks), cpu.registers.copy(), m.o7ffd
    assert len(state[0]) == 16
    base = play(cpu, targets, source, *state, 0)
    changed = play(cpu, targets, source, *state, 0xBF)
    for index, (a, b) in enumerate(zip(base[1], changed[1], strict=True)):
        assert a == b, (index, a[0] == b[0], a[1] == b[1],
                        [i for i in range(16) if a[2][i] != b[2][i]])
    assert base[:4] == changed[:4]
    boot_summary = boot.summary()
    for report in (boot_summary, base[0]):
        assert subset(report, set(idle.values()))['untouched_fields'] == 4
    for row in boot_summary['fields']:
        del row['different_at_start']
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                original_ENGINE_offset=model.FIXED_OFFSET, original_bytes=len(set(active_source.values())),
                physical_RAM_bytes=len(active), loads=loads, boot=subset(boot_summary, set(active.values())),
                frame_cycle=subset(base[0], set(active.values())),
                geometry_controls=dict(original_bytes=7, physical_RAM_bytes=7,
                    boot=subset(boot_summary, set(idle.values())), frame_cycle=subset(base[0], set(idle.values()))),
                repeat_controls=dict(original_bytes=len(set(controls_source.values())), physical_RAM_bytes=len(controls),
                    boot=subset(boot_summary, {BAR, ACTION}), frame_cycle=subset(base[0], {BAR, ACTION})),
                wrong_pages_including_controls=base[3], distinct_images=base[2],
                end_of_group_by_address=dict(base[4]), isolated_flag_pairs=sum(base[4].values()) * 128,
                repeat_branch=0x421E, next_action_branch=0x4225,
                frame_pairs=68, idle=64, key_press_release_pairs=2, XOR_mask_after_load=0xBF,
                normalized_in_comparison_only=True, registers_and_page_writes_and_all_16_banks_compared=True,
                interrupts_at_frame_boundaries=True, TRDOS_ROM_executed=True, DOS_controller_modelled=True,
                separate_ENGINE_entry=True, reached_from_Awaken=False, unobserved_proves_unused=False,
                all_fields_in_inventory=len(inventory['fields']), native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    report = inspect()
    (REPORTS / 'OpenFieldEngineVerification.json').write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('fields', len(report['frame_cycle']['fields']), 'frames', report['frame_pairs'])
