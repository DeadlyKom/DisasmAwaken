"""Принятие и отмена предложения исходным мышиным вводом.

Документация: ../../../Docs/MissionOffer.md#принятие-и-отмена-после-rom-загрузки
"""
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


def follow(cpu, mouse, basic, *, accepted_observer=None):
    memory = cpu.memory
    fields = dict.fromkeys(OFFER, 2) | dict.fromkeys((ACTIVE, COMPLETED, 0x9850, 0x9852, 0x9853), 2)
    fields.update(dict.fromkeys((ENTRY, CANCEL, 0x6F54), 5))
    controls = observer_controls(basic, fields)
    before_attempts = tuple(mouse.attempts)
    original_words = bytes(memory[UNKNOWN.start:UNKNOWN.stop])
    assert original_words == bytes(8) and memory[ACTIVE] == memory[COMPLETED] == 0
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


def inspect():
    original = opening.check_intro_transition
    write = Path.write_text
    base = opening.ROOT / 'Tools/Disasm/Reports/ContractCallbackFirstPressChordVerification.json'
    previous = base.read_bytes()
    result = {}

    def extended_boot(*args, **kwargs):
        station = kwargs['flight_check']

        def finish(cpu, ports, basic, dos, set_rom, *, mark_context):
            reached = station(cpu, ports, basic, dos, set_rom, mark_context=mark_context)
            result.update(follow(cpu, cpu.tracer, basic))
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


if __name__ == '__main__':
    evidence = inspect()
    report = opening.ROOT / 'Tools/Disasm/Reports/MissionMouseCycleVerification.json'
    report.write_text(json.dumps(evidence, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверено принятие и расторжение миссии мышью после ROM-загрузки')
