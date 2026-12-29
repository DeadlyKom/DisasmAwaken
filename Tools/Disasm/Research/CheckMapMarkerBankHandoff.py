"""Смена владельца конечных пар KARTA при вылете мышью в ACTION.

Документация: ../../../Docs/MapMarkerSprites.md#смена-владельца-при-вылете-с-карты
"""
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path

from CheckMapCallbackMouseOrigin import ROOT, check
from CheckBootBankFileReads import watch_addresses, run_with_rom
from CheckStationTradeSavedTailMouse import owner_at
from MarkerSpriteTables import RESOURCES
from skoolkit.simutils import PC, SP


TAILS = tuple(base + 16*phase + offset for _, base in RESOURCES
              for phase in range(8) for offset in (14, 15))


class Departure(Exception):
    pass


def depart(cpu, mouse):
    """От открытой карты до #4200 только опросом мыши и перехватом границы перехода."""
    m, r = cpu.memory, cpu.registers
    # Закрытие карты в верхней строке и поиск кнопки вылета в карте владельцев.
    mouse.x, mouse.y = 70, 254
    for buttons in (255, 254, 255, 255, 255, 255):
        mouse.buttons = buttons
        mouse.release_after_samples, mouse.button_samples = None, []
        cpu.run(0x9A81, 0x9A81, interrupts=True)
        assert (r[SP], m.o7ffd) == (0x5FFF, 0x10)
    cells = [(x, y) for y in range(4, 192, 8) for x in range(4, 256, 8)
             if m[0x8600 + 32*(y//8) + x//8] and owner_at(m, x, y) == 8]
    x, y = cells[len(cells)//2]
    mouse.x, mouse.y = x//2, (-y//2) & 255
    operations = tuple(cpu.opcodes)
    reached = []
    steps = 0

    def wrap(op):
        def trace():
            nonlocal steps
            steps += 1
            assert steps < 2000000
            if r[PC] in (0x7E53, 0x7E5A, 0x4200):
                reached.append(r[PC])
            if r[PC] == 0x4200:
                raise Departure
            return op()
        return trace

    cpu.opcodes[:] = [wrap(op) for op in operations]
    try:
        for buttons in (255, 253):
            mouse.buttons = buttons
            mouse.release_after_samples, mouse.button_samples = None, []
            cpu.run(0x9A81, 0x9A81, interrupts=True)
    except Departure:
        pass
    finally:
        cpu.opcodes[:] = operations
    assert r[PC] == 0x4200 and 0x7E5A in reached
    mouse.buttons = 255
    return x, y, reached


def inspect(control, disk, slots, code):
    events = {}
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    assert dos[0x3FEC:0x3FEE] == bytes.fromhex('eda2')
    karta, flight = slots[7]['offset'], slots[22]['offset']
    expected = bytes(disk[flight + address - 0xC000] for address in TAILS)
    assert [address for address, value in zip(TAILS, expected) if value == 0] == [0xCE31]
    assert disk[flight + 0xE30:flight + 0xE32] == bytes.fromhex('c600')

    def observer(cpu, mouse, basic, follow):
        m, r = cpu.memory, cpu.registers

        def rom(image):
            m.memory[0] = image

        def tails():
            return bytes(m.banks[1][address - 0xC000] for address in TAILS)

        # Снимки из физического банка не добавляют обращений CPU в журнал.
        assert bytes(m.banks[1][0xDC3:0x10C3]) == disk[karta + 0xDC3:karta + 0x10C3]
        assert tails() == bytes(96)
        with watch_addresses(cpu, TAILS, 1) as log:
            result = follow()
            assert not log and result['mouse_frames'] == 8
            x, y, reached = depart(cpu, mouse)
            # Исходная загрузка ACTION, затем выбор банка 1 и вызов загрузчика CONTROL0.
            for stop in (0x6000, 0x425C, 0x426D):
                run_with_rom(cpu, basic, dos, rom, stop, step_limit=7000000)
            assert m.o7ffd == 0x19 and not log and tails() == bytes(96)
            assert bytes(m[0x426D:0x4270]) == bytes.fromhex('cdc642')
            # Контроль единственного совпадающего нуля только во второй копии модели.
            if control:
                m.banks[1][0xE31] = 0xA5
            assert m.banks[1][0xE31] == (0xA5 if control else 0)
            start = len(mouse.attempts)
            run_with_rom(cpu, basic, dos, rom, 0x4270, step_limit=7000000)
            sectors = [(i//16, i%16 + 1) for i in range(flight//256, flight//256 + 27)]
            assert mouse.attempts[start:] == [(0, 1), (0, 2), (0, 2)] + sectors
            assert log == [('write', address, 0x3FEC) for address in TAILS]
            assert tails() == expected and bytes(m.banks[1][:0x1B00]) == disk[flight:flight + 0x1B00]
            # CONTROL начинается выше области маркеров. До кадрового входа других чтений нет.
            for stop in (0x427C, 0xA85E):
                run_with_rom(cpu, basic, dos, rom, stop, step_limit=7000000)
                assert len(log) == 96 and tails() == expected
            for _ in range(64):
                cpu.run(0xA85E, 0xA85E, interrupts=True)
                assert (r[SP], m.o7ffd) == (0xBFFC, 0x10)
            assert tails() == expected
            reads = Counter(log[96:])
            sites = []
            for (mode, address, pc), count in sorted(reads.items()):
                row = code[pc]
                raw = bytes.fromhex(row['hex'])
                assert mode == 'read' and row['slot'] == 22 and row['offset'] == pc - 0xC000
                assert pc <= address < pc + len(raw)
                assert raw == disk[flight + row['offset']:flight + row['offset'] + len(raw)]
                sites.append([pc, address, count])
            assert sum(reads.values()) == 48320 and len({a for _, a, _ in reads}) == 31
            assert all(address != 0xCE31 for _, address, _ in reads)
            events.update(button_pixels=[x, y], departure_entries=reached,
                CONTROL0_sectors=[sectors[0], sectors[-1]], writes_before_CONTROL0=0,
                INI_PC=0x3FEC, INI_writes=96, first_read_PC_address=list(log[96][1:][::-1]),
                addresses_read=len({a for _, a, _ in reads}), instruction_sites=len({p for _, _, p in reads}),
                post_load_reads=sum(reads.values()), read_PC_address_count=sites,
                log_sha256=sha256(json.dumps(log).encode()).hexdigest(),
                bank1_after_frames_sha256=sha256(bytes(m.banks[1])).hexdigest())
        return result

    with redirect_stdout(io.StringIO()):
        outcome = check(first_press_chord=True, activation_key=3, mouse_observer=observer)
    assert outcome['observed_callback_target'] == 0x7AC4 and not outcome['trdos_calls_substituted']
    events.update(ROM_sha256=outcome['ROM_sha256'])
    return events


def main():
    disasm = ROOT / 'Tools/Disasm'
    disk = (disasm / 'Disk/original.trd').read_bytes()
    manifest = json.loads((disasm / 'Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    slots = {e['slot']: e for e in manifest['entries']}
    flow = (disasm / 'Reports/ControlFlow.json').read_bytes()
    code = {r['address']: r for g in json.loads(flow) if g['name'] == 'Controls' for r in g['instructions']}
    original = inspect(False, disk, slots, code)
    assert original == inspect(True, disk, slots, code)
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow).hexdigest(),
        helpers={name: sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                 for name in ('CheckMapCallbackMouseOrigin.py', 'CheckBootBankFileReads.py',
                              'CheckStationTradeSavedTailMouse.py', 'MarkerSpriteTables.py')},
        original_flags_and_game_data=True, control_only_before_426D=dict(address=0xCE31, value=0xA5),
        identical_event_logs_and_final_bank1=True, pre_load_reads=0, physical_bank=1, flight_frames=64,
        observer_forced_departure=False, assembly_executed=False, native_execution=False, **original)
    (disasm / 'Reports/MapMarkerBankHandoffVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, reads=original['post_load_reads'], sites=original['instruction_sites'])))


if __name__ == '__main__':
    main()
