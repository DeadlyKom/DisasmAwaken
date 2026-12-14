"""Наблюдение хвоста сохраняемого блока при действиях мышью в торговых панелях.

Документация: ../../../Docs/SavedStateLayout.md#торговые-панели-после-открытия-мышью
"""

from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
from unittest.mock import patch

from CheckBootBankFileReads import watch_addresses
import CheckMapCallbackMouseOrigin as opening
from CheckStationMapStackOrigin import observer_controls
from skoolkit.simutils import PC, SP


TAIL = range(0x9904, 0x990A)
SECONDARY_CODE = range(0x735F, 0x741E)


def word(memory, address):
    return memory[address] | (memory[address + 1] << 8)


def owner_at(memory, x, y):
    owner = memory[0x8600 + 32 * (y // 8) + x // 8]
    assert owner
    index = owner - 1
    offset = ((index << 1) & 255) | (index >> 7)
    return memory[0x8500 + offset] | (memory[0x8500 + ((offset + 1) & 255)] << 8)


def follow_row(cpu, mouse, activation, basic):
    equipment = activation == 6
    memory = cpu.memory
    key, header, local_x = (38, 27, 32) if equipment else (34, 35, 156)
    desired_row = 4 if equipment else 10
    row_address, scroll_base = (0x7217, 0x71B9) if equipment else (0x7068, 0x7026)
    primary = (0x7175, 0x724C) if equipment else (0x6FF1, 0x708E)
    base = 0xF0FD + 16 * key
    column, row, _, _ = memory[base:base + 4]
    x, y = column * 8 + local_x, (row * 8 + header + desired_row * 8 + 1) & 254
    assert owner_at(memory, x, y) == key
    ports = (x // 2, (-y // 2) & 255)
    tail_before = bytes(memory[TAIL.start:TAIL.stop])
    assert tail_before == bytes.fromhex('50ff64000000')
    buckets = dict.fromkeys(TAIL, 2)
    buckets.update(dict.fromkeys(SECONDARY_CODE, 5))
    controls = observer_controls(basic, buckets)
    buckets.update(dict.fromkeys(primary, 5))
    quantity_addresses = (0x9892,) if equipment else range(0x9852, 0x988E)
    buckets.update(dict.fromkeys(quantity_addresses, 2))
    buckets.update({0x983A: 2, 0xC000: 6})
    before_attempts = len(mouse.attempts)
    frames, purchases, accesses_by_site = [], [], Counter()
    buttons = (255,) * 3 + (253, 253, 252, 255, 255, 255) * 3
    for frame, button in enumerate(buttons, 1):
        assert owner_at(memory, x, y) == key
        mouse.x, mouse.y = ports
        mouse.buttons = button
        mouse.release_after_samples = 8 if button == 252 else None
        mouse.button_samples = []
        with watch_addresses(cpu, buckets, buckets) as accesses:
            cpu.run(0x9A81, 0x9A81, interrupts=True)
        assert (cpu.registers[PC], cpu.registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 0x10)
        assert not any(address in TAIL or address in SECONDARY_CODE for _, address, _ in accesses)
        assert bytes(memory[TAIL.start:TAIL.stop]) == tail_before
        accesses_by_site.update(accesses)
        purchases.extend(dict(frame=frame, address=address, PC=pc, raw_quantity=memory[address])
                         for operation, address, pc in accesses
                         if operation == 'write' and address in quantity_addresses)
        frames.append(dict(frame=frame, buttons=button, selected_row=memory[row_address],
                           scroll_base=word(memory, scroll_base), description_index=memory[0x6ACC],
                           event=memory[0x983A], credits=word(memory, 0x984E)))
    assert len(mouse.attempts) == before_attempts
    assert desired_row in [frame['selected_row'] for frame in frames]
    assert accesses_by_site['read', primary[0], primary[0]]
    assert accesses_by_site['read', primary[1], primary[1]]
    if equipment:
        assert [(row['frame'], row['address'], row['PC']) for row in purchases] == [(16, 0x9892, 0xC6E2)]
        assert purchases[0]['raw_quantity'] == 1
        assert frames[-1]['event'] == 5 and frames[-1]['credits'] == 1980
    else:
        assert [(row['frame'], row['address'], row['PC']) for row in purchases] == [
            (10, 0x9868, 0xC6B4), (16, 0x986A, 0xC6B4)]
        for purchase in purchases:
            preceding = frames[purchase['frame'] - 2]
            expected_index = preceding['scroll_base'] + preceding['selected_row']
            assert purchase['address'] == 0x9852 + 2 * expected_index
            assert purchase['raw_quantity'] == 1
        assert frames[-1]['event'] == 9 and frames[-1]['credits'] == 1878
    return dict(panel=key, pixels=[x, y], ports=ports, frames=frames, tail=tail_before.hex(),
                purchase_writes=purchases,
                accessed_sites=[dict(access=op, address=address, PC=pc, count=count)
                                for (op, address, pc), count in sorted(accesses_by_site.items())],
                observer_controls=controls, secondary_range=[SECONDARY_CODE.start, SECONDARY_CODE.stop],
                tail_accesses=0, secondary_range_accesses=0)


def inspect():
    original = opening.check_intro_transition
    original_write = Path.write_text
    profiles = []
    for key, name in ((6, 'Equipment'), (5, 'Trade')):
        base = opening.ROOT / 'Tools/Disasm/Reports' / (name + 'CallbackFirstPressChordVerification.json')
        previous = base.read_bytes()
        observed = {}

        def loaded(*args, **kwargs):
            station_fn = kwargs['flight_check']

            def at_station(cpu, ports, basic, dos, set_rom, *, mark_context):
                result = station_fn(cpu, ports, basic, dos, set_rom, mark_context=mark_context)
                observed.update(follow_row(cpu, cpu.tracer, key, basic))
                return result

            kwargs['flight_check'] = at_station
            return original(*args, **kwargs)

        def preserve_report(path, data, *args, **kwargs):
            if path == base:
                return len(data)
            return original_write(path, data, *args, **kwargs)

        with (patch.object(opening, 'check_intro_transition', loaded),
              patch.object(Path, 'write_text', preserve_report), redirect_stdout(io.StringIO())):
            opened = opening.check(first_press_chord=True, activation_key=key)
        assert base.read_bytes() == previous
        profiles.append(dict(opening_key=key, opening_frames=len(opened['frames']),
                             original_disk_sha256=opened['original_disk_sha256'], **observed))
    return dict(passed=True, profiles=profiles, physical_tail_bank=2, input_ports_only=True,
                original_station_and_TRDOS_ROM_executed=True, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = opening.ROOT / 'Tools/Disasm/Reports/StationTradeSavedTailMouseVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены две торговые панели станции и шесть байтов сохраняемого хвоста')
