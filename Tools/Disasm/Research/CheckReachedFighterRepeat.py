"""Выбор повтора и перехода к следующей позе после ROM-загрузки ENGINE.

Документация: ../../../Docs/FighterAssets.md#повтор-поз-в-непрерывном-цикле-engine
"""
import argparse
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

from CheckArchiveEngineSource import ARCHIVE, ROOT, compare_source
from CheckArchiveFighterRelease import compare_release
from CheckArchiveResidualSpriteCode import check as boot_check
from CheckBankStripArchiveConsumer import ArchivePorts, ExtendedMemory
from CheckMusic import Simulator
from FighterAssetData import original
from skoolkit.simutils import A, F, H, IFF, IXh, IXl, L, PC, SP, T


WALK_SCHEDULE = ((32, None), (40, (0xFDFE, 4)), (8, None),
                 (40, (0xDFFE, 4)), (16, None))


def key_schedule():
    archive = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveMortalKombatDemo02.zip'
    release = compare_release(archive)
    schedule = [(32, None)]
    labels = [None]
    for profile in release['controls']:
        for key in (*profile['primary'], *profile['extra']):
            schedule.extend(((14, (key['port'], key['mask'])), (16, None)))
            labels.extend((dict(fighter=profile['record'], name=key['key'], role=key['role']), None))
    return tuple(schedule), labels


def chord_schedule():
    archive = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveMortalKombatDemo02.zip'
    release = compare_release(archive)
    graph = json.loads((ROOT / 'Tools/Disasm/Reports/FighterActionClosureInspection.json').read_bytes())
    bar, _ = original()
    assert graph['passed'] and graph['BAR_sha256'] == sha256(bar).hexdigest()
    chords = sorted({(edge['primary'], edge['effective_extra']) for edge in graph['edges']
                     if edge['kind'] == 'first_matching_rule' and edge['source'] != edge['target']
                     and edge['primary'] < 32 and edge['effective_extra'] < 16
                     and edge['primary'].bit_count() + edge['effective_extra'].bit_count() > 1})
    assert len(chords) == 9
    schedule = [(32, None)]
    labels = [None]
    for profile in release['controls']:
        by_name = {key['key']: key for key in profile['primary']}
        primary_orders = (profile['primary'], [by_name[name] for name in profile['mirrored_key_order']])
        seen = set()
        for primary, extra in chords:
            for primary_order in primary_orders:
                keys = [key for table, bits in ((primary_order, primary), (profile['extra'], extra))
                        for index, key in enumerate(table) if bits & (1 << index)]
                rows = {}
                for key in keys:
                    port = key['port']
                    rows[port] = rows.get(port, 0) | key['mask']
                pressed = tuple(sorted(rows.items()))
                if pressed not in seen:
                    seen.add(pressed)
                    schedule.extend(((18, pressed), (22, None)))
                    labels.extend((dict(fighter=profile['record'], keys=[key['key'] for key in keys]), None))
    return tuple(schedule), labels


def observe(snapshot, schedule=WALK_SCHEDULE):
    states = (0x4842, 0x4895)
    addresses = {address + 0x1D for address in states}
    flag_accesses, headers, ends, end_stores = Counter(), Counter(), Counter(), Counter()
    phase_headers, pressed_key_reads = Counter(), Counter()
    bar, _ = original()
    raw = (ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()
    assert compare_source(raw) == (1325, 653)
    active = False

    class Memory(ExtendedMemory):
        def watch(self, operation, address, value):
            if not active or not isinstance(address, int):
                return
            canonical = address
            if address >= 0xC000 and self.memory[3] is self.banks[5]:
                canonical -= 0x8000
            if canonical in addresses:
                flag_accesses[operation, cpu.registers[PC], canonical, value] += 1

        def __getitem__(self, address):
            value = super().__getitem__(address)
            self.watch('read', address, value)
            return value

        def __setitem__(self, address, value):
            self.watch('write', address, value)
            if address >= 0x4000:
                super().__setitem__(address, value)

    memory = Memory()
    for bank, data in zip(memory.banks, snapshot['banks'], strict=True):
        bank[:] = data
    memory.roms = tuple(bytearray(image) for image in snapshot['roms'])
    memory.out7ffd(snapshot['page'])
    cpu = Simulator(memory)
    memory.cpu = cpu
    cpu.registers[:] = snapshot['registers']
    class ObservedPorts(ArchivePorts):
        pressed_rows = {}

        def read_port(self, registers, port):
            if port in self.pressed_rows:
                value = 255 ^ self.pressed_rows[port]
                pressed_key_reads[phase, registers[PC], port, value] += 1
                return value
            return super().read_port(registers, port)

    ports = ObservedPorts(memory)
    cpu.set_tracer(ports)
    instructions = 0

    def step():
        nonlocal active, instructions
        registers = cpu.registers
        pc = registers[PC]
        if pc in (0x421C, 0x4221, 0x4228, 0x422C, 0x42E2):
            ix = (registers[IXh] << 8) | registers[IXl]
            assert ix in states
            base = ix - 0x4000
            state = memory.banks[5]
            loaded = state[base + 6]
            assert loaded < 36
            flags = state[base + 0x1D]
            opcode_length = 2 if pc == 0x421C else 3
            assert bytes(memory[pc:pc+opcode_length]) == raw[pc-0x4000:pc-0x4000+opcode_length]
        active = True
        try:
            cpu.run()
        finally:
            active = False
        instructions += 1
        if pc == 0x42E2:
            offset = int.from_bytes(bar[2*loaded:2*loaded+2], 'little')
            value = registers[A]
            bar_base = int.from_bytes(state[base+0x0D:base+0x0F],'little')
            assert ((registers[H]<<8)|registers[L])-1 == bar_base+offset+1
            assert value == state[base+0x1D] == bar[offset+1] and value in (0,0x40)
            headers[ix,loaded,value] += 1
            phase_headers[phase, ix, loaded] += 1
        if pc == 0x421C:
            assert bool(registers[F] & 0x40) == (flags==0)
            assert registers[PC] == (0x421E if flags & 0x40 else 0x4225)
            selected = state[base+0x48] if flags & 0x40 else state[base+0x4F]
            ends[ix,loaded,flags,selected,registers[PC]] += 1
        if pc in (0x4221,0x4228,0x422C):
            field, value = {0x4221:(0x0F,state[base+0x48]),
                            0x4228:(0x05,state[base+0x4F]), 0x422C:(0x0F,0)}[pc]
            assert state[base+field] == registers[A] == value
            end_stores[ix,pc,ix+field,value] += 1

    def to_frame():
        for _ in range(500000):
            if cpu.registers[PC] == 0x4030:
                return
            step()
        raise AssertionError('Не достигнут следующий кадр ENGINE')

    expected_port_reads = set()
    for phase, (count, key) in enumerate(schedule):
        ports.pressed_rows = {} if key is None else dict((key,) if isinstance(key[0], int) else key)
        expected_port_reads.update((phase, port, 255 ^ mask) for port, mask in ports.pressed_rows.items())
        for _ in range(count):
            registers = cpu.registers
            assert registers[PC]==0x4030 and registers[IFF]
            registers[T] = (registers[T]//cpu.frame_duration+1)*cpu.frame_duration
            assert cpu.accept_interrupt(registers,memory,0x4048)
            to_frame()
            step()
            to_frame()
            assert registers[SP]==0x6000
    assert {ix for ix,_,_,_,_ in ends}==set(states)
    assert {flags for _,_,flags,_,_ in ends}=={0,0x40}
    assert {(ix,flags) for ix,_,flags,_,_ in ends}=={
        (ix,flags) for ix in states for flags in (0,0x40)}
    assert {(op,pc) for op,pc,_,_ in flag_accesses}=={('read',0x4218),('write',0x42E2)}
    assert sum(ends.values())==sum(count for (op,_,_,_),count in flag_accesses.items() if op=='read')
    assert sum(headers.values())==sum(count for (op,_,_,_),count in flag_accesses.items() if op=='write')
    expected_stores = Counter()
    for (ix,_,flags,selected,_),count in ends.items():
        if flags==0x40:
            expected_stores[ix,0x4221,ix+0x0F,selected] += count
        else:
            expected_stores[ix,0x4228,ix+0x05,selected] += count
            expected_stores[ix,0x422C,ix+0x0F,0] += count
    assert end_stores == expected_stores
    assert {(phase, port, value) for phase, _, port, value in pressed_key_reads} == expected_port_reads
    return dict(frames=sum(count for count,_ in schedule),instruction_steps=instructions,
        input_schedule=[dict(frames=count,key=key) for count,key in schedule],
        pressed_key_reads=[dict(phase=phase, PC=pc, port=port, value=value, count=count)
                           for (phase, pc, port, value), count in sorted(pressed_key_reads.items())],
        BAR_headers_by_input_phase=[dict(phase=phase, IX=ix, action=action, count=count)
                                     for (phase, ix, action), count in sorted(phase_headers.items())],
        ActionFlags_accesses=[dict(operation=op,PC=pc,address=address,value=value,count=count)
                              for (op,pc,address,value),count in sorted(flag_accesses.items())],
        BAR_headers=[dict(IX=ix,action=action,flags=flags,count=count)
                     for (ix,action,flags),count in sorted(headers.items())],
        completed_groups=[dict(IX=ix,action=action,flags=flags,
            repeat_step_or_next_action=selected,next_PC=next_pc,count=count)
            for (ix,action,flags,selected,next_pc),count in sorted(ends.items())],
        completed_group_stores=[dict(IX=ix,PC=pc,address=address,value=value,count=count)
                                for (ix,pc,address,value),count in sorted(end_stores.items())])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--combat-keys', action='store_true')
    modes.add_argument('--combat-chords', action='store_true')
    args = parser.parse_args()
    schedule, labels = (chord_schedule() if args.combat_chords else
                        key_schedule() if args.combat_keys else (WALK_SCHEDULE, None))
    result = {}

    def capture(snapshot):
        assert not result
        result.update(observe(snapshot, schedule))

    if args.combat_chords:
        # Родительский отчёт о загрузке сохраняет прежнюю опубликованную трассу.
        prior_report = ROOT / 'Tools/Disasm/Reports/ArchiveResidualSpriteCodeVerification.json'
        write_text = Path.write_text

        def preserve_prior(path, value, *args, **kwargs):
            return len(value) if path == prior_report else write_text(path, value, *args, **kwargs)

        with patch.object(Path, 'write_text', preserve_prior):
            with redirect_stdout(StringIO()):
                boot = boot_check(engine_snapshot_observer=capture)
    else:
        boot = boot_check(engine_snapshot_observer=capture)
    assert boot['passed'] and result
    result.update(passed=True,original_disk_sha256=boot['original_disk_sha256'],
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        boot_script_sha256=boot['source_script_sha256'],
        initial_bank_sha256=boot['initial_engine_checkpoint']['bank_sha256'],
        IRQ_scheduled_at_frame_boundaries=True,fighter_fields_not_assigned=True,
        restored_catalogue_fixture=True,assembly_executed=False,native_execution=False)
    if labels is not None:
        for row, label in zip(result['input_schedule'], labels, strict=True):
            row['published_key'] = label
    if args.combat_keys:
        expected = {0: {0, 3, 4, 6, 10, 12, 13, 14, 15, 22}, 0x40: {1, 2, 9, 18}}
        for fighter in (0x4842, 0x4895):
            for flags, actions in expected.items():
                assert {row['action'] for row in result['completed_groups']
                        if row['IX'] == fighter and row['flags'] == flags} == actions
    if args.combat_chords:
        prior_keys = ROOT / 'Tools/Disasm/Reports/ReachedFighterCombatKeysVerification.json'
        prior_bytes = prior_keys.read_bytes()
        prior = json.loads(prior_bytes)
        assert prior['passed'] and prior['original_disk_sha256'] == result['original_disk_sha256']
        for fighter in (0x4842, 0x4895):
            prior_actions = {row['action'] for row in prior['BAR_headers'] if row['IX'] == fighter}
            new_actions = {row['action']: row['flags'] for row in result['BAR_headers']
                           if row['IX'] == fighter and row['action'] not in prior_actions}
            assert new_actions == {7: 0, 8: 0, 11: 0x40, 34: 0, 35: 0}
        result['compared_single_key_report_sha256'] = sha256(prior_bytes).hexdigest()
        result['loaded_actions_additional_per_fighter'] = sorted(new_actions)
    filename = ('ReachedFighterCombatChordsVerification.json' if args.combat_chords
                else 'ReachedFighterCombatKeysVerification.json' if args.combat_keys
                else 'ReachedFighterRepeatVerification.json')
    (ROOT / 'Tools/Disasm/Reports' / filename).write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,frames=result['frames'],
                          observed_group_paths=len(result['completed_groups']))))
