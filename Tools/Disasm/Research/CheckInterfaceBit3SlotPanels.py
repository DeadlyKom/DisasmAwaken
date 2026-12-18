"""Выбор окон позиций через контекстное меню при двух значениях Flags.bit3.

Документация: ../../../Docs/ItemToggle.md#бит-3-в-окнах-позиций-записи-и-чтения
"""

from collections import Counter
import json

from CheckBootBankFileReads import watch_addresses
from CheckInterfaceBit3Purchases import CACHE, FLAGS, observe
from CheckMissionMouseCycle import inspect as boot
from CheckStationTradeSavedTailMouse import owner_at
from CheckMapCallbackMouseOrigin import ROOT
from skoolkit.simutils import PC, SP


OPTIONS = {
    'save': (7, 43, 0x7492, 0x7489),
    'load': (6, 44, 0x751B, 0x7512),
}


def follow(cpu, mouse, basic, option):
    row, index, entry, hover = OPTIONS[option]
    memory = cpu.memory
    fields = dict.fromkeys((0xC000 + offset for offset in (*FLAGS, CACHE)), 0)
    fields.update({entry: 5, 0x757A: 2, 0x9C3E: 2})
    frames, events = [], []
    initial_dos_attempts = tuple(mouse.attempts)

    def frame(x, y, buttons):
        mouse.x, mouse.y = x // 2, (-y // 2) & 255
        mouse.buttons = buttons
        mouse.release_after_samples = 8 if buttons != 255 else None
        mouse.button_samples = []
        with watch_addresses(cpu, fields, fields) as accesses:
            cpu.run(0x9A81, 0x9A81, interrupts=True)
        assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 0x10)
        number = len(frames) + 1
        events.extend((number, *event) for event in accesses)
        owner_code = memory[0x8600 + 32 * (y // 8) + x // 8]
        frames.append(dict(frame=number, coordinates=[x, y], buttons=buttons,
                           owner=owner_at(memory, x, y) if owner_code else None,
                           menu_row=memory[0x757A], slot_row=memory[hover]))

    assert memory[0x8682] == 0
    for buttons in (255, 254, 255, 255):
        frame(16, 32, buttons)
    assert frames[-1]['owner'] == 40
    y = 8 * (4 + row) + 6
    for buttons in (255, 255, 255, 253, 253, 252, 255, 255, 255):
        frame(32, y, buttons)
    assert frames[7]['menu_row'] == row
    assert [number for number, kind, address, pc in events
            if address == pc == entry and kind == 'read'] == [9]
    assert frames[8]['slot_row'] == 255

    record = 0xF0FD + 16 * index
    left, top, width, height = memory[record:record+4]
    assert (width, height) == (7, 6), (left, top, width, height)
    for slot_row in range(5):
        frame(8 * left + 16, 8 * (top + slot_row) + 6, 255)
        assert frames[-1]['owner'] == index and frames[-1]['slot_row'] == slot_row, frames[-1]
    assert tuple(mouse.attempts) == initial_dos_attempts
    return dict(frames=frames, accesses=[dict(frame=number, kind=kind, address=address, PC=pc, count=count)
                for (number, kind, address, pc), count in sorted(Counter(events).items())])


def run_profile(option, mask):
    snapshots = []

    def at_station(cpu, mouse, basic):
        def cycle(machine, pointer, _, rom):
            return follow(machine, pointer, rom, option)

        result, captured = observe(cpu, mouse, None, basic, cycle, mask, frame_count=18)
        snapshots.extend(captured)
        return result

    return boot(at_station), snapshots


def compare(option):
    original, left = run_profile(option, 0)
    stimulated, right = run_profile(option, 8)
    assert original == stimulated
    accesses = original['accesses']
    assert [(event['frame'], event['kind'], event['PC'], event['count']) for event in accesses
            if event['address'] == 0xC000 + CACHE] == [(8, 'write', 0x9DF8, 1)]
    differences = []
    evidence = []
    for frame, (before, after) in enumerate(zip(left, right, strict=True), 1):
        assert {k: v for k, v in before.items() if k != 'banks'} == {
            k: v for k, v in after.items() if k != 'banks'}
        changed = [(bank, offset, old, new)
                   for bank, (old_bank, new_bank) in enumerate(zip(before['banks'], after['banks'], strict=True))
                   for offset, (old, new) in enumerate(zip(old_bank, new_bank, strict=True)) if old != new]
        flags = [(offset, old, new) for bank, offset, old, new in changed if bank == 0 and offset in FLAGS]
        assert [offset for offset, _, _ in flags] == list(FLAGS)
        assert all(old ^ new == 8 for _, old, new in flags)
        other = [row for row in changed if row[0] != 0 or row[1] not in FLAGS]
        assert other == ([(0, CACHE, 0x26, 0x2E)] if frame >= 8 else []), (frame, other)
        differences.append(other)
        evidence.append({key: value for key, value in before.items() if key not in ('banks', 'registers')})
    return dict(passed=True, rom_reached_profile=original, compared_frames=evidence,
                observed_other_ram_differences=differences,
                register_values_match_at_frame_boundaries=True)


if __name__ == '__main__':
    results = {option: compare(option) for option in OPTIONS}
    report = ROOT / 'Tools/Disasm/Reports/InterfaceBit3SlotPanelsVerification.json'
    report.write_text(json.dumps(results, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены окна позиций записи и чтения')
