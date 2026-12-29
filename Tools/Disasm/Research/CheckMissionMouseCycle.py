"""Принятие и отмена предложения исходным мышиным вводом.

Документация: ../../../Docs/MissionOffer.md#принятие-и-отмена-после-rom-загрузки
"""
import argparse
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
from unittest.mock import patch

import CheckMapCallbackMouseOrigin as opening
from CheckBootBankFileReads import watch_addresses
from CheckStationMapStackOrigin import observer_controls
from CheckStationTradeSavedTailMouse import owner_at, word
from skoolkit.simutils import PC, SP


OFFER = range(0x98B0, 0x98C0)
UNKNOWN = range(0x98B4, 0x98BC)
ACTIVE, COMPLETED = 0x99A3, 0x99A4
ENTRY, CANCEL = 0x6E9C, 0x6F5D


def follow(cpu, mouse, basic, *, accepted_observer=None, interface_watch=None,
           expected_words=bytes(8)):
    memory = cpu.memory
    fields = dict.fromkeys(OFFER, 2) | dict.fromkeys((ACTIVE, COMPLETED, 0x9850, 0x9852, 0x9853), 2)
    fields.update(dict.fromkeys((ENTRY, CANCEL, 0x6F54), 5))
    if interface_watch:
        fields.update(interface_watch)
    controls = observer_controls(basic, fields)
    before_attempts = tuple(mouse.attempts)
    original_words = bytes(memory[UNKNOWN.start:UNKNOWN.stop])
    assert original_words == expected_words and memory[ACTIVE] == memory[COMPLETED] == 0
    assert bytes(memory[0x983F:0x9843]) != bytes(memory[OFFER.start:OFFER.start + 4])
    frames, events = [], []
    steps = 0
    dispatch = tuple(cpu.opcodes)

    def bounded(operation):
        def execute():
            nonlocal steps
            steps += 1
            assert steps < 1000000, (len(frames) + 1, hex(cpu.registers[PC]),
                                     memory[ACTIVE], memory[0x6F54], mouse.buttons)
            return operation()
        return execute

    cpu.opcodes[:] = [bounded(operation) for operation in dispatch]
    initial = dict(credits=word(memory, 0x984E), used=memory[0x9850], goods=memory[0x9852],
                   requirement=memory[0x98BE])

    def send(frame, x, y, button):
        nonlocal steps
        steps = 0
        mouse.x, mouse.y = x // 2, (-y // 2) & 255
        mouse.buttons = button
        mouse.release_after_samples = 8 if button != 255 else None
        mouse.button_samples = []
        with watch_addresses(cpu, fields, fields) as accesses:
            cpu.run(0x9A81, 0x9A81, interrupts=True)
        assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 0x10)
        assert bytes(memory[UNKNOWN.start:UNKNOWN.stop]) == original_words
        events.extend((frame, kind, address, pc) for kind, address, pc in accesses)
        frames.append(dict(frame=frame, button=button, ports=[mouse.x, mouse.y],
                           active=memory[ACTIVE], completed=memory[COMPLETED],
                           row=memory[0x6F54], credits=word(memory, 0x984E),
                           used=memory[0x9850], goods=memory[0x9852]))

    x, y = memory[0xF0FD + 16 * 31:0xF0FF + 16 * 31]
    x, y = 8 * x + 24, 8 * y + 24
    assert owner_at(memory, x, y) == 31
    for index, button in enumerate((255, 254, 255, 255), 1):
        send(index, x, y, button)
    y -= 12
    assert owner_at(memory, x, y) == 31, (x, y, frames)
    for index, button in enumerate((255, 255, 255, 253, 253, 252, 255, 255, 255) * 2, 5):
        assert owner_at(memory, x, y) == 31, (index, frames[-1:] or None)
        send(index, x, y, button)
        if index == 8 and accepted_observer is not None:
            assert memory[ACTIVE] == 1
            accepted_observer(cpu, mouse)
    cpu.opcodes[:] = dispatch
    assert tuple(mouse.attempts) == before_attempts
    assert not any(address in UNKNOWN for _, _, address, _ in events)
    accepted = [item for item in frames if item['active'] == 1]
    assert [row['frame'] for row in accepted] == list(range(8, 17)), frames
    assert accepted[0]['used'] == (initial['used'] + initial['requirement']) & 255
    assert accepted[0]['goods'] == (initial['goods'] + initial['requirement']) & 255
    assert frames[-1]['used'] == initial['used'] and frames[-1]['goods'] == initial['goods']
    assert frames[-1]['active'] == frames[-1]['completed'] == 0
    assert frames[-1]['credits'] == max(0, initial['credits'] - 1000)
    assert [(stage, pc) for stage, kind, address, pc in events if kind == 'write' and address == ACTIVE] == [
        (8, 0x6EF0), (17, 0x6F5E)]
    assert {pc for _, kind, address, pc in events if kind == 'read' and address == pc} >= {ENTRY, CANCEL}
    return dict(initial=initial, frames=frames, untouched_words=original_words.hex(),
                accesses=[dict(frame=frame, kind=kind, address=address, PC=pc, count=count)
                          for (frame, kind, address, pc), count in sorted(Counter(events).items())],
                observer_controls=controls)


def inspect(run_cycle=follow):
    original = opening.check_intro_transition
    write = Path.write_text
    base = opening.ROOT / 'Tools/Disasm/Reports/ContractCallbackFirstPressChordVerification.json'
    previous = base.read_bytes()
    result = {}

    def extended_boot(*args, **kwargs):
        station = kwargs['flight_check']

        def finish(cpu, ports, basic, dos, set_rom, *, mark_context):
            reached = station(cpu, ports, basic, dos, set_rom, mark_context=mark_context)
            result.update(run_cycle(cpu, cpu.tracer, basic))
            return reached

        return original(*args, **(kwargs | {'flight_check': finish}))

    def preserve_report(path, data, *args, **kwargs):
        if path == base:
            return len(data)
        return write(path, data, *args, **kwargs)

    with (patch.object(opening, 'check_intro_transition', extended_boot),
          patch.object(Path, 'write_text', preserve_report), redirect_stdout(io.StringIO())):
        opened = opening.check(first_press_chord=True, activation_key=4)
    assert base.read_bytes() == previous
    return dict(passed=True, disk_sha256=opened['original_disk_sha256'],
                original_opening_report_sha256=sha256(previous).hexdigest(),
                **result, input_ports_only=True, original_ROM_executed=True,
                native_execution=False, assembly_executed=False)


def inspect_interface_bit3():
    from CheckInterfaceBit3Purchases import CACHE, FLAGS, observe
    from CheckStationFlightCycle import payload

    original_station = payload(4)
    instructions = {0x9AF6: 'f5', 0x9C07: 'f1', 0x9DF7: '7e', 0x9DF8: '3220ca'}
    for pc, encoding in instructions.items():
        raw = bytes.fromhex(encoding)
        offset = pc - 0x6000
        assert original_station[offset:offset+len(raw)] == raw, (pc, encoding)

    def run_profile(mask):
        frames = []
        addresses = dict.fromkeys((0xC000 + offset for offset in (*FLAGS, CACHE)), 0)
        addresses[0x9C3E] = 2

        def observe_cycle(cpu, mouse, basic):
            def cycle(machine, pointer, _, rom):
                return follow(machine, pointer, rom, interface_watch=addresses)

            result, snapshots = observe(cpu, mouse, None, basic, cycle, mask, frame_count=22)
            frames.extend(snapshots)
            return result

        return inspect(observe_cycle), frames

    baseline, left = run_profile(0)
    changed, right = run_profile(8)
    assert baseline == changed
    evidence = []
    for event, original, variant in zip(baseline['frames'], left, right, strict=True):
        differences = []
        for bank, (before, after) in enumerate(zip(original['banks'], variant['banks'], strict=True)):
            differences.extend((bank, offset, old, new) for offset, (old, new) in
                               enumerate(zip(before, after, strict=True)) if old != new)
        flags = [(offset, old, new) for bank, offset, old, new in differences if bank == 0 and offset in FLAGS]
        assert {offset for offset, _, _ in flags} == set(FLAGS)
        assert all(old ^ new == 8 for _, old, new in flags)
        other = [(bank, offset, old, new) for bank, offset, old, new in differences
                 if bank != 0 or offset not in FLAGS]
        same = {key: original[key] == variant[key] for key in original if key != 'banks'}
        assert all(same.values()), (event, same, other)
        frame = event['frame']
        expected = ([] if frame == 1 else [(0, CACHE, 1, 9)])
        if frame == 2:
            expected.append((2, 0x1C3E, 1, 9))
        assert other == expected, (frame, other)
        evidence.append(dict(frame=event['frame'], active=event['active'], credits=event['credits'],
                             differences_outside_flags=other, equal_frame_metadata=same))
    watched = {0xC000 + offset for offset in (*FLAGS, CACHE)} | {0x9C3E}
    accesses = [event for event in baseline['accesses'] if event['address'] in watched]
    flag_accesses = [event for event in accesses if event['address'] - 0xC000 in FLAGS]
    assert flag_accesses and all(event['kind'] == 'read' for event in flag_accesses)
    cache_accesses = [event for event in accesses if event['address'] == 0xC000 + CACHE]
    assert [(event['frame'], event['kind'], event['PC'], event['count']) for event in cache_accesses] == [
        (frame, 'write', 0x9DF8, 1) for frame in (2, 8, 9, 10, 17, 18, 19)]
    stack_accesses = [event for event in accesses if event['address'] == 0x9C3E]
    assert {(event['kind'], event['PC']) for event in stack_accesses} == {('write', 0x9AF6), ('read', 0x9C07)}
    assert sum(event['count'] for event in stack_accesses if event['kind'] == 'write') == 44
    return dict(passed=True, frames=evidence, interface_accesses=accesses,
                changed_input_offsets=FLAGS, assigned_bit=3,
                original_instruction_bytes=instructions,
                cached_Flags_offset=CACHE, mission_state_and_watched_accesses_equal=True,
                original_disk_sha256=baseline['disk_sha256'], original_ROM_executed=True,
                input_ports_only_after_flag_preparation=True, assembly_executed=False, native_execution=False)


def inspect_archived_jobs():
    from CheckStationFlightCycle import payload
    from StationArchivedJobs import END, ORIGIN, START

    jobs = range(ORIGIN, ORIGIN + END - START)
    watched = dict.fromkeys(jobs, 2) | dict.fromkeys((address + 0x4000 for address in jobs), 2)
    original_jobs = payload(4)[START:END]
    assert original_jobs == bytes(160)

    def cycle(cpu, mouse, basic):
        def current_jobs():
            return bytes(cpu.memory.banks[2][jobs.start - 0x8000:jobs.stop - 0x8000])

        assert current_jobs() == original_jobs
        result = follow(cpu, mouse, basic, interface_watch=watched)
        assert current_jobs() == original_jobs
        return result

    baseline = json.loads((opening.ROOT / 'Tools/Disasm/Reports/MissionMouseCycleVerification.json').read_bytes())
    result = inspect(cycle)
    assert result['disk_sha256'] == baseline['disk_sha256']
    assert result['frames'] == baseline['frames']
    accesses = result['accesses']
    assert not any(row['address'] in watched for row in accesses)
    original_offer_reads = [row for row in accesses if row['kind'] == 'read' and row['address'] in OFFER]
    readers = {(row['frame'], row['PC'], row['address']) for row in original_offer_reads}
    assert readers >= {(8, 0x6EBC, 0x98B0), (8, 0x6EE1, 0x98BE), (17, 0x6F65, 0x98BE),
                       (17, 0xAC4A, 0x98B0), (17, 0xAC4E, 0x98B2), (17, 0xAC60, 0x98BE)}
    return dict(passed=True, original_disk_sha256=result['disk_sha256'], physical_bank=2,
                jlist_range=[jobs.start, jobs.stop], alternate_window_offset=0x4000,
                original_jlist_sha256=sha256(original_jobs).hexdigest(),
                frames=result['frames'], original_offer_reads=original_offer_reads,
                observer_controls=result['observer_controls'],
                jlist_reads=0, jlist_writes=0, other_paths_excluded=False,
                input_ports_only=True, original_ROM_executed=True, native_execution=False,
                assembly_executed=False)


def inspect_preserved_words():
    from CheckInterfaceBit3Purchases import observe

    pattern = bytes.fromhex('3581e2496cb7da04')
    offset = UNKNOWN.start - 0x8000

    def run_profile(words):
        frames = []

        def observe_cycle(cpu, mouse, basic):
            assert bytes(cpu.memory[UNKNOWN.start:UNKNOWN.stop]) == bytes(len(words))
            cpu.memory.banks[2][offset:offset + len(words)] = words

            def cycle(machine, pointer, _, rom):
                return follow(machine, pointer, rom, expected_words=words)

            result, snapshots = observe(cpu, mouse, None, basic, cycle, 0, frame_count=22)
            frames.extend(snapshots)
            return result

        return inspect(observe_cycle), frames

    baseline, left = run_profile(bytes(len(pattern)))
    changed, right = run_profile(pattern)
    assert baseline.pop('untouched_words') == bytes(len(pattern)).hex()
    assert changed.pop('untouched_words') == pattern.hex()
    assert baseline == changed
    evidence = []
    for event, before, after in zip(baseline['frames'], left, right, strict=True):
        assert {k: v for k, v in before.items() if k != 'banks'} == {
            k: v for k, v in after.items() if k != 'banks'}, event
        for bank, (original, variant) in enumerate(zip(before['banks'], after['banks'], strict=True)):
            expected = (original[:offset] + pattern + original[offset + len(pattern):]
                        if bank == 2 else original)
            assert expected == variant, (event, bank)
        evidence.append(event | dict(instructions=before['steps'], path_sha256=before['path_sha256'],
                                     io_sha256=before['io_sha256']))
    writes = [event for event in baseline['accesses']
              if event['frame'] == 17 and event['kind'] == 'write'
              and event['address'] in OFFER]
    assert {event['address'] for event in writes} == set(OFFER) - set(UNKNOWN), writes
    return dict(passed=True, original_disk_sha256=baseline['disk_sha256'],
                prepared_bank=2, prepared_addresses=list(UNKNOWN), prepared_bytes=pattern.hex(),
                frames=evidence, cancellation_offer_writes=writes,
                intermediate_cpu_accesses=0, equal_cpu_state_paths_ports_and_remaining_RAM=True,
                original_ROM_executed=True, input_ports_only_after_preparation=True,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--interface-bit3', action='store_true')
    mode.add_argument('--preserved-words', action='store_true')
    mode.add_argument('--archived-jobs', action='store_true')
    args = parser.parse_args()
    if args.interface_bit3:
        evidence = inspect_interface_bit3()
        filename = 'MissionMouseInterfaceBit3Verification.json'
    elif args.preserved_words:
        evidence = inspect_preserved_words()
        filename = 'MissionMousePreservedWordsVerification.json'
    elif args.archived_jobs:
        evidence = inspect_archived_jobs()
        filename = 'MissionMouseArchivedJobsVerification.json'
    else:
        evidence = inspect()
        filename = 'MissionMouseCycleVerification.json'
    report = opening.ROOT / 'Tools/Disasm/Reports' / filename
    report.write_text(json.dumps(evidence, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверено принятие и расторжение миссии мышью после ROM-загрузки')
