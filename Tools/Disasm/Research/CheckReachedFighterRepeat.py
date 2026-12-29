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
from struct import pack
from unittest.mock import patch

from CheckArchiveEngineSource import ARCHIVE, ROOT, compare_source
from CheckArchiveFighterRelease import compare_release
from CheckArchiveResidualSpriteCode import check as boot_check
from CheckBankStripArchiveConsumer import ArchivePorts, ExtendedMemory
from CheckMusic import Simulator
from FighterAssetData import decode, original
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


def observe(snapshot, schedule=WALK_SCHEDULE, *, field_probe=None, observe_positions=False,
            header_mask=None, observe_unindexed_group=False):
    states = (0x4842, 0x4895)
    addresses = {address + 0x1D for address in states}
    flag_accesses, headers, ends, end_stores = Counter(), Counter(), Counter(), Counter()
    phase_headers, pressed_key_reads = Counter(), Counter()
    bar, sprites = original()
    raw = (ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()
    assert compare_source(raw) == (1325, 653)
    active = False
    probe_addresses = tuple(state + offset for state in states for offset in (8, 10))
    probe_accesses = Counter()
    path_digest, port_digest, frame_digest = sha256(), sha256(), sha256()
    compare_frames = field_probe is not None or header_mask is not None
    prepared_headers = set()
    unprepared_flag_reads = Counter()
    loaded_flags = set()
    bar_accesses, unindexed_accesses = Counter(), Counter()
    bar_windows = (0xC000, 0xD000)

    class Memory(ExtendedMemory):
        def watch(self, operation, address, value):
            if not active or not isinstance(address, int):
                return
            if observe_unindexed_group and address >= 0xC000 and self.memory[3] is self.banks[0]:
                bar_base = address & 0xF000
                if bar_base in bar_windows and address - bar_base < len(bar):
                    offset = address - bar_base
                    bar_accesses[operation, bar_base, offset] += 1
                    if 0x04DC <= offset < 0x04EE:
                        unindexed_accesses[operation, address, cpu.registers[PC]] += 1
            canonical = address
            if address >= 0xC000 and self.memory[3] is self.banks[5]:
                canonical -= 0x8000
            if canonical in addresses:
                flag_accesses[operation, cpu.registers[PC], canonical, value] += 1
                if operation == 'write':
                    loaded_flags.add(canonical)
                elif header_mask is not None and canonical not in loaded_flags:
                    unprepared_flag_reads[canonical, value] += 1
            if field_probe is not None and canonical in probe_addresses:
                probe_accesses[operation, cpu.registers[PC], canonical] += 1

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
    if observe_unindexed_group:
        assert header_mask is None
        for base in bar_windows:
            start = base - 0xC000
            assert memory.banks[0][start:start + len(bar)] == bar
    if header_mask is not None:
        assert header_mask & ~0xBF == 0
        _, groups, _, _ = decode(bar, sprites)
        for base in (0, 0x1000):
            assert bytes(memory.banks[0][base:base + len(bar)]) == bar
            prepared_headers.update(base + group['offset'] + 1 for group in groups)
        for offset in prepared_headers:
            memory.banks[0][offset] ^= header_mask
    if field_probe is not None:
        assert bytes(memory.banks[5][address - 0x4000] for address in probe_addresses) == bytes(4)
        for address, value in zip(probe_addresses, field_probe, strict=True):
            memory.banks[5][address - 0x4000] = value
    cpu = Simulator(memory)
    memory.cpu = cpu
    cpu.registers[:] = snapshot['registers']
    class ObservedPorts(ArchivePorts):
        pressed_rows = {}

        def read_port(self, registers, port):
            if port in self.pressed_rows:
                value = 255 ^ self.pressed_rows[port]
                pressed_key_reads[phase, registers[PC], port, value] += 1
            else:
                value = super().read_port(registers, port)
            if compare_frames:
                port_digest.update(pack('<BHHB', 0, registers[PC], port, value))
            return value

        def write_port(self, registers, port, value, offset):
            if compare_frames:
                port_digest.update(pack('<BHHB', 1, registers[PC], port, value))
            return super().write_port(registers, port, value, offset)

    ports = ObservedPorts(memory)
    cpu.set_tracer(ports)
    instructions = 0
    phase_positions = []

    def positions():
        bank = memory.banks[5]
        return [list(bank[ix - 0x4000 + 0x14:ix - 0x4000 + 0x16]) for ix in states]

    def step():
        nonlocal active, instructions
        registers = cpu.registers
        pc = registers[PC]
        if compare_frames:
            path_digest.update(pack('<HB', pc, memory.o7ffd))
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
            assert value == state[base+0x1D] == (bar[offset+1] ^ (header_mask or 0))
            headers[ix,loaded,value] += 1
            phase_headers[phase, ix, loaded] += 1
        if pc == 0x421C:
            assert bool(registers[F] & 0x40) == (flags & 0x40 == 0)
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
        if observe_positions:
            initial_positions = positions()
            distances = []
        for _ in range(count):
            registers = cpu.registers
            assert registers[PC]==0x4030 and registers[IFF]
            registers[T] = (registers[T]//cpu.frame_duration+1)*cpu.frame_duration
            active = compare_frames or observe_unindexed_group
            try:
                assert cpu.accept_interrupt(registers,memory,0x4048)
            finally:
                active = False
            to_frame()
            step()
            to_frame()
            assert registers[SP]==0x6000
            if observe_positions:
                first, second = positions()
                distances.append(abs(first[0] - second[0]))
            if compare_frames:
                frame_digest.update(json.dumps(tuple(registers)).encode('ascii'))
                if field_probe is not None:
                    assert bytes(memory.banks[5][address - 0x4000] for address in probe_addresses) == field_probe
                for bank, contents in enumerate(memory.banks):
                    if bank == 5 and field_probe is not None:
                        contents = bytearray(contents)
                        for address in probe_addresses:
                            contents[address - 0x4000] = 0
                    if bank == 0 and header_mask is not None:
                        contents = bytearray(contents)
                        for offset in prepared_headers:
                            assert contents[offset] == bar[offset % 0x1000] ^ header_mask
                            contents[offset] ^= header_mask
                    if bank == 5 and header_mask is not None:
                        contents = bytearray(contents)
                        for address in addresses:
                            contents[address - 0x4000] &= 0x40
                    frame_digest.update(contents)
        if observe_positions:
            phase_positions.append(dict(initial=initial_positions, final=positions(),
                                        minimum_horizontal_distance=min(distances)))
    assert {ix for ix,_,_,_,_ in ends}==set(states)
    assert {(ix,flags & 0x40) for ix,_,flags,_,_ in ends}=={
        (ix,flags) for ix in states for flags in (0,0x40)}
    assert {(op,pc) for op,pc,_,_ in flag_accesses}=={('read',0x4218),('write',0x42E2)}
    assert sum(ends.values())==sum(count for (op,_,_,_),count in flag_accesses.items() if op=='read')
    assert sum(headers.values())==sum(count for (op,_,_,_),count in flag_accesses.items() if op=='write')
    expected_stores = Counter()
    for (ix,_,flags,selected,_),count in ends.items():
        if flags & 0x40:
            expected_stores[ix,0x4221,ix+0x0F,selected] += count
        else:
            expected_stores[ix,0x4228,ix+0x05,selected] += count
            expected_stores[ix,0x422C,ix+0x0F,0] += count
    assert end_stores == expected_stores
    assert {(phase, port, value) for phase, _, port, value in pressed_key_reads} == expected_port_reads
    result = dict(frames=sum(count for count,_ in schedule),instruction_steps=instructions,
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
    if field_probe is not None:
        assert not probe_accesses, probe_accesses
        result['field_probe'] = dict(addresses=probe_addresses, CPU_accesses=0,
                                    path_sha256=path_digest.hexdigest(), ports_sha256=port_digest.hexdigest(),
                                    frame_state_except_probed_bytes_sha256=frame_digest.hexdigest())
    if header_mask is not None:
        result['header_probe'] = dict(
            physical_offsets=sorted(prepared_headers), path_sha256=path_digest.hexdigest(),
            ports_sha256=port_digest.hexdigest(), normalized_frame_state_sha256=frame_digest.hexdigest(),
            reads_before_first_load=[dict(address=address, value=value, count=count)
                                     for (address, value), count in sorted(unprepared_flag_reads.items())])
    if observe_positions:
        result['position_by_input_phase'] = phase_positions
    if observe_unindexed_group:
        bar_evidence = []
        for base in bar_windows:
            start = base - 0xC000
            assert memory.banks[0][start:start + len(bar)] == bar
            read_counts = {offset: count for (operation, window, offset), count in bar_accesses.items()
                           if operation == 'read' and window == base}
            assert any(offset < 72 for offset in read_counts)
            assert any(offset >= 72 for offset in read_counts)
            bar_evidence.append(dict(base=base, physical_bank=0, bytes=len(bar),
                                     total_reads=sum(read_counts.values()), unique_bytes_read=len(read_counts),
                                     unindexed_range=[base + 0x04DC, base + 0x04ED]))
        assert not any(operation == 'write' for operation, _, _ in bar_accesses)
        result['unindexed_group_observation'] = dict(
            BAR_windows=bar_evidence, unindexed_group_accesses=sum(unindexed_accesses.values()),
            unindexed_group_events=[dict(operation=op, address=address, PC=pc, count=count)
                                    for (op, address, pc), count in sorted(unindexed_accesses.items())],
            BAR_CPU_writes=0,
            complete_BAR_payloads_verified_before_and_after=True, keyboard_and_frame_IRQ_path_only=True)
    return result


def inspect_dimension_neighbours(schedule):
    result = {}
    pattern = bytes.fromhex('a5 5a 96 69')

    def capture(snapshot):
        assert not result
        baseline = observe(snapshot, schedule, field_probe=bytes(4))
        changed = observe(snapshot, schedule, field_probe=pattern)
        assert baseline == changed
        result.update(baseline)

    report = ROOT / 'Tools/Disasm/Reports/ArchiveResidualSpriteCodeVerification.json'
    original = report.read_bytes()
    write_text = Path.write_text

    def preserve_prior(path, value, *args, **kwargs):
        return len(value) if path == report else write_text(path, value, *args, **kwargs)

    with patch.object(Path, 'write_text', preserve_prior), redirect_stdout(StringIO()):
        boot = boot_check(engine_snapshot_observer=capture)
    assert boot['passed'] and result and report.read_bytes() == original
    probe = result['field_probe']
    return dict(passed=True, frames_per_profile=result['frames'], instruction_steps_per_profile=result['instruction_steps'],
                matched_profile_outputs=True, original_values=[0] * len(pattern), prepared_values=list(pattern),
                tested_input_schedule=result['input_schedule'], field_probe=probe,
                observed_BAR_actions=sorted({row['action'] for row in result['BAR_headers']}),
                original_disk_sha256=boot['original_disk_sha256'], original_ROM_and_controller_model_executed=True,
                catalogue_fixture_required=True, native_execution=False, assembly_executed=False)


def inspect_simultaneous_input(*, compare_header_bits=False):
    """Два бойца движутся и выбирают удары в одной серии кадров."""
    archive = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveMortalKombatDemo02.zip'
    controls = compare_release(archive)['controls']

    def presses(first, second):
        rows = {}
        for profile, key_name in zip(controls, (first, second), strict=True):
            key, = [item for item in (*profile['primary'], *profile['extra']) if item['key'] == key_name]
            rows[key['port']] = rows.get(key['port'], 0) | key['mask']
        return tuple(sorted(rows.items()))

    schedule = ((32, None), (64, presses('D', 'Y')), (16, None),
                (32, presses('C', 'K')), (16, None), (32, presses('G', 'P')), (24, None))
    result = {}
    variant = {}

    def capture(snapshot):
        assert not result
        mask = 0 if compare_header_bits else None
        result.update(observe(snapshot, schedule, observe_positions=True, header_mask=mask))
        if compare_header_bits:
            variant.update(observe(snapshot, schedule, observe_positions=True, header_mask=0xBF))

    report = ROOT / 'Tools/Disasm/Reports/ArchiveResidualSpriteCodeVerification.json'
    prior = report.read_bytes()
    write_text = Path.write_text

    def preserve_prior(path, value, *args, **kwargs):
        return len(value) if path == report else write_text(path, value, *args, **kwargs)

    with patch.object(Path, 'write_text', preserve_prior), redirect_stdout(StringIO()):
        boot = boot_check(engine_snapshot_observer=capture)
    assert boot['passed'] and result and report.read_bytes() == prior
    assert all({row['IX'] for row in result['BAR_headers_by_input_phase'] if row['phase'] == phase}
               == {0x4842, 0x4895} for phase in (1, 3, 5))
    approach = result['position_by_input_phase'][1]
    assert approach == dict(initial=[[37, 12], [52, 12]], final=[[42, 12], [47, 12]],
                            minimum_horizontal_distance=5)
    for fighter in (0x4842, 0x4895):
        branches = {(row['action'], row['flags'], row['repeat_step_or_next_action'])
                    for row in result['completed_groups'] if row['IX'] == fighter}
        assert branches >= {(1, 0x40, 0), (0x0C, 0, 0x16), (0x16, 0, 0), (0x0F, 0, 0)}
    filename = 'ReachedFighterSimultaneousInputVerification.json'
    if compare_header_bits:
        prior_reads = Counter({(row['address'], row['value']): row['count']
                               for row in result['header_probe']['reads_before_first_load']})
        expected_reads = Counter()
        for row in result['ActionFlags_accesses']:
            matched = prior_reads[row['address'], row['value']] if row['operation'] == 'read' else 0
            assert matched <= row['count']
            expected_reads[row['operation'], row['PC'], row['address'], row['value']] += matched
            expected_reads[row['operation'], row['PC'], row['address'], row['value'] ^ 0xBF] += row['count'] - matched
        observed_reads = Counter({(row['operation'], row['PC'], row['address'], row['value']): row['count']
                                  for row in variant.pop('ActionFlags_accesses')})
        assert observed_reads == expected_reads, (observed_reads - expected_reads, expected_reads - observed_reads)
        expected = [row | {'flags': row['flags'] ^ 0xBF} for row in result['BAR_headers']]
        assert sorted(map(json.dumps, variant.pop('BAR_headers'))) == sorted(map(json.dumps, expected))

        def branch_counts(rows):
            counts = Counter()
            for row in rows:
                counts[row['IX'], row['action'], row['flags'] & 0x40,
                       row['repeat_step_or_next_action'], row['next_PC']] += row['count']
            return counts

        assert branch_counts(variant.pop('completed_groups')) == branch_counts(result['completed_groups'])
        assert variant == {key: value for key, value in result.items()
                           if key not in ('ActionFlags_accesses', 'BAR_headers', 'completed_groups')}
        result['header_probe'].update(xor_mask=0xBF, compared_runtime_addresses=[0x485F, 0x48B2],
                                      equal_normalized_frames_and_paths=True)
        filename = 'ReachedFighterSimultaneousHeaderBitsVerification.json'
    result.update(passed=True, original_disk_sha256=boot['original_disk_sha256'],
                  original_ROM_and_controller_model_executed=True, catalogue_fixture_required=True,
                  fighter_fields_not_assigned=True, unknown_flag_roles_established=False,
                  native_execution=False, assembly_executed=False)
    (ROOT / 'Tools/Disasm/Reports' / filename).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--combat-keys', action='store_true')
    modes.add_argument('--combat-chords', action='store_true')
    modes.add_argument('--fighter-field-pair', action='store_true')
    modes.add_argument('--simultaneous-header-bits', action='store_true')
    args = parser.parse_args()
    if args.simultaneous_header_bits:
        evidence = inspect_simultaneous_input(compare_header_bits=True)
        print(json.dumps(dict(passed=True, frames=evidence['frames'])))
        raise SystemExit(0)
    if args.fighter_field_pair:
        schedule, _ = key_schedule()
        evidence = inspect_dimension_neighbours(schedule)
        (ROOT / 'Tools/Disasm/Reports/ReachedFighterDimensionNeighboursVerification.json').write_text(
            json.dumps(evidence, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        print(json.dumps(dict(passed=True, frames=evidence['frames_per_profile'], CPU_accesses=0)))
        raise SystemExit(0)
    schedule, labels = (chord_schedule() if args.combat_chords else
                        key_schedule() if args.combat_keys else (WALK_SCHEDULE, None))
    result = {}

    def capture(snapshot):
        assert not result
        result.update(observe(snapshot, schedule, observe_unindexed_group=True))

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
