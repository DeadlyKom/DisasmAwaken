"""Все координаты и три формы указателя, семь косвенных писателей и рамка IRQ.

Документация: ../../../Docs/PointerInputs.md#экранные-записи-указателя-и-стек-irq
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckRowHighlight import ROOT, make_context
from CheckMusic import Simulator, get_registers, PC, SP
from CheckInsetFrame import bitmap_address
from InspectZ80 import decoder


class Memory(list):
    recording = False

    def __setitem__(self, address, value):
        if self.recording:
            assert isinstance(address, int)
            self.writes.append((self.cpu.registers[PC], address, value))
        super().__setitem__(address, value)


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    station, _, banks = make_context()
    entry = next(row for row in manifest['entries'] if row['slot'] == 4)
    assert bytes(station) == disk[entry['offset']:entry['offset'] + entry['allocated_length']]
    memory = Memory([0] * 65536)
    for bank, start in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        memory[start:start + 0x4000] = banks[bank]
    flow_data = (reports / 'ControlFlow.json').read_bytes()
    functions = json.loads((reports / 'Functions.json').read_bytes())
    code = {row['address']: row for group in json.loads(flow_data) if group['name'] == 'Station'
            for row in group['instructions']}
    original_pcs = {pc for pc in code if 0x6496 <= pc < 0x6575}
    source_paths = {fn['path'] for fn in functions if fn['region'] == 'Station'
                    and any(fn['offset'] <= code[pc]['offset'] < fn['end_offset'] for pc in original_pcs)}
    for pc in original_pcs:
        row = code[pc]
        raw = bytes.fromhex(row['hex'])
        assert station[row['offset']:row['offset'] + len(raw)] == raw
        assert bytes(memory[pc:pc + len(raw)]) == raw
    assert [code[pc]['operation'] for pc in (0x6417, 0x6444, 0x645D, 0x6462)] == [
        'LD DE,#6000', 'LD DE,#6100', 'LD DE,#6200', 'LD DE,#6000']
    save_sites, raster_sites, restore_sites = (0x64DE, 0x64E0), (0x6510, 0x652A, 0x6531), (0x655B, 0x655D)
    sites = set(save_sites + raster_sites + restore_sites)
    cpu = Simulator(memory, config={'fast_ldir': False, 'fast_djnz': False})
    memory.cpu = cpu
    disassembler = decoder(memory.copy())
    variants = {}
    destinations = {pc: set() for pc in sites}
    events = {pc: 0 for pc in sites}
    protected = set(range(0x9C2D, 0x9C43))
    memory[0x9C2D:0x9C43] = bytes((index * 37 + 19) & 255 for index in range(22))
    saved_context = bytes(memory[0x9C2D:0x9C43])
    screen = bytes((index * 73 + (index >> 8) * 19 + 17) & 255 for index in range(8192))

    def run(pc, sp, return_pc, de=0):
        memory[sp:sp + 2] = [return_pc & 255, return_pc >> 8]
        cpu.registers[:] = get_registers(dict(PC=pc, SP=sp, DE=de, IY=0x5C3A), None, False)
        memory.writes = []
        memory.recording = True
        for _ in range(1500):
            current = cpu.registers[PC]
            if current == return_pc:
                break
            assert current in original_pcs
            key = current, bytes(memory[current:current + 4])
            if key not in variants:
                disassembler.snapshot[current:current + 4] = list(key[1])
                operation = disassembler.disassemble(current, current + 1, 'h')[0].operation
                assert not operation.startswith(('OUT', 'IN ', 'EI', 'HALT', 'DEFB'))
                variants[key] = operation
            cpu.run()
        else:
            raise AssertionError(('pointer_phase_did_not_return', hex(pc)))
        memory.recording = False
        assert cpu.registers[SP] == sp + 2
        assert bytes(memory[sp:sp + 2]) == bytes((return_pc & 255, return_pc >> 8))
        assert bytes(memory[0x9C2D:0x9C43]) == saved_context
        assert not protected.intersection(address for _, address, _ in memory.writes)
        for writer, address, value in memory.writes:
            if writer in sites:
                destinations[writer].add(address)
                events[writer] += 1
        return memory.writes

    cases = 0
    for shape in (0x6000, 0x6100, 0x6200):
        for y in range(192):
            for x in range(256):
                rows = min(8, 192 - y)
                screen_rows = [bitmap_address(y + index, x // 8) for index in range(rows)]
                background = list(range(0x6575, 0x6575 + 2 * rows))
                # Создание штатного состояния перед общим CheckSaved, выбор владельца уже завершён.
                memory[0x4000:0x6000] = screen
                memory[0x6307:0x6309] = [x, y]
                memory[0x6548] = 1
                writes = run(0x6496, 0x9C2B, 0x9B1D, shape)
                saved = [(writer, address) for writer, address, _ in writes if writer in save_sites]
                assert saved == [(save_sites[index & 1], address) for index, address in enumerate(background)]
                drawn = [(writer, address) for writer, address, _ in writes if writer in raster_sites]
                expected_draw = [(0x6510, address) for address in screen_rows] if x >= 248 else [
                    item for address in screen_rows for item in ((0x652A, address), (0x6531, address + 1))]
                assert drawn == expected_draw
                restored = [(writer, address) for writer, address, _ in run(0x6547, 0x9C29, 0x6413)
                            if writer in restore_sites]
                expected_restore = [(restore_sites[index], address + index)
                                    for address in screen_rows for index in range(2)]
                assert restored == expected_restore
                assert bytes(memory[0x4000:0x6000]) == screen
                cases += 1
            if y in (63, 127, 191):
                print('Форма', hex(shape), 'строк', y + 1, 'случаев', cases, flush=True)
    assert cases == 3 * 49152 and all(events.values())
    for pc in save_sites:
        assert destinations[pc] <= set(range(0x6575, 0x6585))
    for pc in raster_sites:
        assert min(destinations[pc]) >= 0x4000 and max(destinations[pc]) <= 0x57FF
    for pc in restore_sites:
        assert min(destinations[pc]) >= 0x4000 and max(destinations[pc]) <= 0x5800
    assert 0x5800 in destinations[0x655D]
    dependencies = ('Tools/Disasm/Research/CheckRowHighlight.py', 'Tools/Disasm/Research/CheckMusic.py',
                    'Tools/Disasm/Research/CheckInsetFrame.py', 'Tools/Disasm/InspectZ80.py',
                    'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/simulator.py')
    report = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        dependencies_sha256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in dependencies},
        source_sha256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in sorted(source_paths)},
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_data).hexdigest(),
        coordinate_shape_cases=cases, shapes=[0x6000, 0x6100, 0x6200],
        draw_entry=0x6496, draw_SP=0x9C2B, draw_return_PC=0x9B1D,
        restore_entry=0x6547, restore_SP=0x9C29, restore_return_PC=0x6413,
        sites=[dict(PC=pc, writes=events[pc], first=min(destinations[pc]), last=max(destinations[pc]),
                    distinct_addresses=len(destinations[pc])) for pc in sorted(sites)],
        instruction_variants_decoded=len(variants),
        all_seven_store_sites_checked=True, saved_IRQ_context_bytes_checked=22,
        normal_external_returns_preserved=True, screen_restored_including_first_attribute=True,
        correct_original_screen_tables_and_valid_saved_background_required=True,
        entry_after_owner_and_shape_selection=True, full_UpdatePointer_or_IRQ_executed=False,
        arbitrary_corrupt_tables_or_saved_state_excluded=True,
        assembly_executed=False, native_execution=False)
    (reports / 'PointerIrqWriteDomainsVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Проверены семь писателей, случаев:', cases, flush=True)
    return report


if __name__ == '__main__':
    check()
