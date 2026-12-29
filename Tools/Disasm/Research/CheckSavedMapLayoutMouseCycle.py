"""Проверяет чтение позиции и открытие карты мышью после SAVE.

Документация: ../../../Docs/SecondaryPointOrder.md#от-щелчка-по-save0-до-рисования-карты
Исходные позиции: ../../../Docs/AuxiliaryMapPoints.md#пять-исходных-позиций-через-меню-и-кнопку-карты
"""
import argparse
from contextlib import nullcontext
from hashlib import sha256
import json

from CheckBootBankFileReads import watch_addresses
from CheckInterfaceBit3SlotPanels import follow
from CheckMissionMouseCycle import inspect as boot
from CheckSavedMapLayoutHighBits import reached_route
from CheckStationFlightCycle import DISK, ENTRIES, ROOT, payload
from CheckStationTradeSavedTailMouse import owner_at
from skoolkit.simutils import A, B, C, D, E, H, IXh, IXl, L, PC, SP


LAYOUT = 0x9970
BLOCK = slice(0x983B, 0x9A3B)
FRAME = 0x9A81
LOAD = 0x74B7
RESTORE = 0x74F9
DRAW_PANEL = 0x6D58
DRAW_SCENE = 0xC000
DRAW_CHAIN = 0xD1AC


def follow_loaded_map(cpu, mouse, basic, dos, block, *, row=0, subscribers=None):
    follow(cpu, mouse, basic, 'load')
    memory, registers = cpu.memory, cpu.registers
    entry, = (entry for entry in ENTRIES.values() if entry['name'] == f'SAVE{row}')
    assert 0 <= row <= 4 and mouse.disk == DISK
    start = entry['offset']
    if block is None:
        block = payload(entry['slot'])
    else:
        mouse.disk = DISK[:start] + block + DISK[start + len(block):]
    assert memory[LAYOUT] == 0x22

    original_opcodes = tuple(cpu.opcodes)
    dos_paged = False
    calls, events, restored, frames = [], [], [], []
    marker_passes, subscriber_accesses = [], []
    marker_pass, original_screen = None, None
    stage, steps, path = 0, 0, sha256()

    def observe_markers(pc):
        nonlocal marker_pass, original_screen
        if pc == 0xC0F9:
            assert marker_pass is None
            original_screen = bytes(memory[0x4000:0x5B00])
            marker_pass = dict(frame=stage, codes=[], markers=[])
        elif pc == 0xC100 and marker_pass is not None:
            address = 256 * registers[H] + registers[L]
            marker_pass['codes'].append([address, memory[address]])
        elif pc == 0xC231 and marker_pass is not None:
            marker_pass['markers'].append(dict(
                key_address=256 * registers[IXh] + registers[IXl],
                glyph=256 * registers[H] + registers[L],
                first_word=256 * registers[D] + registers[E],
                second_word=256 * registers[B] + registers[C]))
        elif pc == 0xC124 and marker_pass is not None:
            marker_pass['screen_unchanged'] = bytes(memory[0x4000:0x5B00]) == original_screen
            marker_passes.append(marker_pass)
            marker_pass = original_screen = None

    def execute(instruction):
        nonlocal dos_paged, steps
        pc = registers[PC]
        # Номер операции при входе через #3Dxx перечитывается уже из TR-DOS.
        if dos_paged and pc >= 0x4000:
            memory.memory[0] = basic
            dos_paged = False
        elif not dos_paged and 0x3D00 <= pc < 0x3E00:
            memory.memory[0] = dos
            dos_paged = True
            instruction = original_opcodes[memory[pc]]
        bank = (9 if dos_paged else 8) if pc < 0x4000 else (
            5 if pc < 0x8000 else 2 if pc < 0xC000 else memory.o7ffd & 7)
        path.update(bytes((pc & 255, pc >> 8, bank)))
        steps += 1
        assert steps < 2_000_000, (stage, pc)
        if dos_paged and pc == 0x3D13:
            calls.append(dict(frame=stage, command=registers[C], A=registers[A], key_length=memory[0x5D06]))
        if (bank, pc) in ((5, LOAD), (5, RESTORE), (5, DRAW_PANEL), (1, DRAW_SCENE), (1, DRAW_CHAIN)):
            events.append(dict(frame=stage, PC=pc, bank=bank))
        if (bank, pc) == (5, RESTORE):
            restored.append(bytes(memory[BLOCK]))
        if subscribers is not None and bank == 1:
            observe_markers(pc)
        instruction()

    def frame(x, y, buttons):
        nonlocal stage, steps, path
        stage += 1
        steps, path = 0, sha256()
        mouse.x, mouse.y, mouse.buttons = x // 2, (-y // 2) & 255, buttons
        mouse.release_after_samples = 8 if buttons != 255 else None
        mouse.button_samples = []
        number = len(mouse.attempts)
        before = bytes(memory[BLOCK])
        observation = (watch_addresses(cpu, subscribers, 0) if subscribers is not None else nullcontext(()))
        with observation as accesses:
            cpu.run(FRAME, FRAME, interrupts=True)
        subscriber_accesses.extend((stage, *event) for event in accesses)
        after = bytes(memory[BLOCK])
        assert (registers[PC], registers[SP], memory.o7ffd) == (FRAME, 0x5FFF, 0x10)
        assert not dos_paged and memory.memory[0] == basic
        banks = [bytearray(data) for data in memory.banks]
        banks[2][LAYOUT - 0x8000] &= 0x3F
        frames.append(dict(
            frame=stage, pointer=[x, y], buttons=buttons, steps=steps, path_sha256=path.hexdigest(),
            sectors=mouse.attempts[number:], layout=memory[LAYOUT],
            changed_offsets=[offset for offset, (old, new) in enumerate(zip(before, after, strict=True))
                             if old != new and offset != LAYOUT - BLOCK.start],
            bitmap_sha256=sha256(bytes(memory[0x4000:0x5800])).hexdigest(),
            registers=list(registers), bank_sha256=[sha256(data).hexdigest() for data in banks]))

    for index, operation in enumerate(original_opcodes):
        cpu.opcodes[index] = lambda operation=operation: execute(operation)
    try:
        left, top, width, height = memory[0xF3BD:0xF3C1]
        assert (width, height) == (7, 6)
        for buttons in (255, 255, 255, 253, 255, 255, 255, 255):
            frame(8 * left + 16, 8 * (top + row) + 6, buttons)
        assert restored == [block]
        for buttons in (255, 253, 255, 255, 255, 255):
            frame(32, 160, buttons)
    finally:
        cpu.opcodes[:] = original_opcodes
    expected_events = [
        dict(frame=4, PC=LOAD, bank=5), dict(frame=4, PC=RESTORE, bank=5),
        dict(frame=12, PC=DRAW_PANEL, bank=5), dict(frame=12, PC=DRAW_SCENE, bank=1),
    ]
    assert [event for event in events if event['PC'] != DRAW_CHAIN] == expected_events
    if subscribers is None:
        assert events == [*expected_events, dict(frame=12, PC=DRAW_CHAIN, bank=1)]
    assert [(row['frame'], row['command'], row['key_length']) for row in calls] == [
        (4, 0x0A, 9), (4, 0x08, 9), (4, 0x05, 9)]
    assert calls[1]['A'] == entry['slot']
    sectors = [(index // 16, index % 16 + 1) for index in range(start // 256, start // 256 + 2)]
    assert frames[3]['sectors'][-2:] == sectors
    assert [row['frame'] for row in frames if row['sectors']] == [4]
    assert [row['layout'] for row in frames] == [0x22] * 3 + [block[0x135]] * 11
    assert bytes(memory[0x993D:0x997B]) == block[0x102:0x140]
    result = dict(calls=calls, events=events, frames=frames, transferred_bytes=len(restored[0]),
                  transferred_sha256=sha256(restored[0]).hexdigest(), sectors=sectors)
    if subscribers is not None:
        assert marker_pass is None and not subscriber_accesses
        assert len(marker_passes) == 1 and marker_passes[0]['frame'] == 12
        assert mouse.disk == DISK
        result.update(marker_passes=marker_passes, subscriber_accesses=subscriber_accesses)
    return result


def inspect():
    rom = ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'
    dos = rom.read_bytes()
    route = reached_route()['block']
    baseline, profiles = None, []
    for mask in (0, 0x40, 0x80, 0xC0):
        block = route[:0x135] + bytes((route[0x135] | mask,)) + route[0x136:]

        def verify(cpu, mouse, basic):
            return follow_loaded_map(cpu, mouse, basic, dos, block)

        result = boot(verify)
        normalized = {key: value for key, value in result.items() if key != 'transferred_sha256'}
        normalized['frames'] = [row | dict(layout=row['layout'] & 0x3F) for row in result['frames']]
        if baseline is None:
            baseline = normalized
        else:
            assert normalized == baseline, mask
        profiles.append(dict(layout=block[0x135], transferred_sha256=result['transferred_sha256']))
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(), dos_rom_sha256=sha256(dos).hexdigest(),
                baseline=baseline, profiles=profiles, layout_only_difference_after_normalization=True,
                original_mouse_selected_save_and_map=True, original_ROM_executed=True,
                save_sector_contents_prepared_in_model=True, RAM_and_CPU_registers_not_prepared_after_opening_load_panel=True,
                assembly_executed=False, native_execution=False)


def follow_original_slot_contract(cpu, mouse, subscribers):
    memory = cpu.memory
    watched = (1, *range(0x98B0, 0x98C0), *range(0x997B, 0x99AF), *subscribers)
    expected_key = bytes(memory[0x98B0:0x98B4])
    marker_bytes = bytes(memory[0x997B:0x99AF])
    expected_accesses = [
        ('write', 0x98BF, 0x7CC8),
        ('read', 1, 0x7CCF), ('read', 1, 0x7CDE),
        ('read', 0x98B0, 0x7CEE), ('read', 0x98B1, 0x7CF0),
        ('read', 0x98B2, 0x7CF2), ('read', 0x98B3, 0x7CF4),
    ]
    frames = []
    disk_attempts = len(mouse.attempts)
    for index, buttons in enumerate((255, 253, 255, 255, 255, 255) * 2, 1):
        assert owner_at(memory, 92, 180) == 18
        mouse.x, mouse.y, mouse.buttons = 46, 166, buttons
        mouse.release_after_samples = 8 if buttons == 253 else None
        mouse.button_samples = []
        with watch_addresses(cpu, watched, 0) as accesses:
            cpu.run(FRAME, FRAME, interrupts=True)
        assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (FRAME, 0x5FFF, 0x10)
        assert len(mouse.attempts) == disk_attempts
        contract = [event for event in accesses if 0x7CC6 <= event[2] < 0x7CF8]
        assert contract == (expected_accesses if index in (3, 9) else [])
        if contract:
            assert bytes(memory[0x9844:0x9848]) == expected_key
            assert memory[0x98BF] == 1
        assert not any(address in subscribers for _, address, _ in accesses)
        assert bytes(memory[0x997B:0x99AF]) == marker_bytes
        frames.append(dict(frame=index, buttons=buttons, contract_accesses=contract,
            marker_code_reads=[address for kind, address, pc in accesses if kind == 'read' and pc == 0xC100]))
    assert all(row['marker_code_reads'] == list(range(0x99A3, 0x99AF))
               for row in frames if row['contract_accesses'])
    return dict(selected_key=expected_key.hex(), button_pixels=[92, 180], frames=frames,
                subscriber_accesses=[], marker_inputs_preserved=True, new_disk_attempts=0)


def inspect_original_slots():
    rom = ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'
    dos = rom.read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Reports/SourceMap.json').read_bytes())
    names_path = 'Source/Station/Resources/SubscriberSystemRows.bin'
    resource, = (record for record in manifest if record['path'] == names_path)
    names = (ROOT / names_path).read_bytes()
    origin = resource['origin']
    assert origin == 0xE0E4 and len(names) == resource['length'] == 382
    assert names == payload(4)[resource['offset']:resource['offset'] + len(names)]
    addresses = range(origin, origin + len(names))
    profiles = []

    for row in range(5):
        def verify(cpu, mouse, basic):
            assert bytes(cpu.memory.banks[0][origin - 0xC000:origin - 0xC000 + len(names)]) == names
            result = follow_loaded_map(cpu, mouse, basic, dos, None, row=row, subscribers=addresses)
            result['contract_button'] = follow_original_slot_contract(cpu, mouse, addresses)
            assert bytes(cpu.memory.banks[0][origin - 0xC000:origin - 0xC000 + len(names)]) == names
            return result

        result = boot(verify)
        marker_pass, = result['marker_passes']
        expected = bytes.fromhex('00 00 01 01 01 01 01 01 01 01 00 81')
        assert marker_pass['codes'] == [[0x99A3 + index, value] for index, value in enumerate(expected)]
        assert marker_pass['markers'] == [dict(key_address=0x997B + 4 * index, glyph=0xCEC3,
                                               first_word=0, second_word=0) for index in range(2, 10)]
        assert marker_pass['screen_unchanged'] and not result['subscriber_accesses']
        profiles.append(dict(file=f'SAVE{row}', **result))
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                dos_rom_sha256=sha256(dos).hexdigest(), unchanged_original_save_sectors=True,
                subscriber_physical_bank=0, subscriber_cpu_range=[addresses.start, addresses.stop],
                subscriber_sha256=sha256(names).hexdigest(), profiles=profiles,
                names_associated_with_slots=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--original-slots', action='store_true')
    args = parser.parse_args()
    evidence = inspect_original_slots() if args.original_slots else inspect()
    report_name = ('AuxiliaryOriginalSlotsMouseCycleVerification.json' if args.original_slots
                   else 'SavedMapLayoutMouseCycleVerification.json')
    report = ROOT / 'Tools/Disasm/Reports' / report_name
    report.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Проверены пять исходных позиций' if args.original_slots
          else 'Проверены четыре варианта чтения SAVE0 и открытия карты мышью')
