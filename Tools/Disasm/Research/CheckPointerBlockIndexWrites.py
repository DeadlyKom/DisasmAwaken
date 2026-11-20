"""Четыре LDI указателя для всех допустимых координат и сохранение индексов интерфейса.

Документация: ../../../Docs/MoveDrawItem.md#блочные-записи-указателя
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT
from CheckInsetFrame import bitmap_address
from CheckMusic import PC, SP, Simulator, get_registers
from CheckRowHighlight import make_context


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {e['slot']: e for e in manifest['entries']}
    source, _, banks = make_context()
    assert bytes(source) == disk[entries[4]['offset']:entries[4]['offset'] + entries[4]['allocated_length']]
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    boot = [r for g in flow if g['name'] == 'StationBoot' for r in g['instructions'] if 0x4254 <= r['address'] < 0x4278]
    code = {r['address']: r for g in flow if g['name'] == 'Station' for r in g['instructions']}
    symbols = json.loads((reports / 'Symbols.json').read_bytes())
    draw = symbols['Station.DrawPointer.Entry']
    restore = symbols['Station.RestorePointer.Entry']
    clear = symbols['Station.ClearWorkspace.Entry']
    binding_bytes = (reports / 'StationBootBoundItemIndicesVerification.json').read_bytes()
    items = json.loads(binding_bytes)['bound_draw_handlers']
    fields = {item['operand'] + i for item in items for i in range(2)}
    assert len(fields) == 92
    save_sites, restore_sites = (0x64DE, 0x64E0), (0x655B, 0x655D)
    for pc in save_sites + restore_sites:
        row = code[pc]
        assert row['operation'] == 'LDI'
        raw = bytes.fromhex(row['hex'])
        assert source[row['offset']:row['offset'] + len(raw)] == raw

    class Memory(list):
        recording = False

        def __setitem__(self, address, value):
            if self.recording:
                assert isinstance(address, int)
                self.writes.append((self.cpu.registers[PC], address, value))
            super().__setitem__(address, value)

    memory = Memory([0] * 65536)
    for bank, address in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        memory[address:address + 0x4000] = banks[bank]
    for row in boot:
        raw = bytes.fromhex(row['hex'])
        assert source[row['offset']:row['offset'] + len(raw)] == raw
        memory[row['address']:row['address'] + len(raw)] = raw
    cpu = Simulator(memory, config={'fast_ldir': False, 'fast_djnz': False})
    memory.cpu = cpu
    cpu.registers[:] = get_registers(dict(PC=0x4254, SP=0xBFFE, IY=0x5C3A), None, False)
    for _ in range(3000):
        if cpu.registers[PC] == 0x4278:
            break
        cpu.run()
    else:
        raise AssertionError('binding_limit')
    memory[0x7FFE:0x8000] = [255, 63]
    # Отдельная рамка вызова исключает зависимость возврата от оставшегося стека связывания.
    cpu.registers[:] = get_registers(dict(PC=clear, SP=0x7FFE, IY=0x5C3A), None, False)
    for clear_steps in range(2000):
        if cpu.registers[PC] == 0x3FFF:
            break
        cpu.run()
    else:
        raise AssertionError('clear_workspace_limit')
    assert cpu.registers[SP] == 0x8000
    assert memory[0x8600:0x8900] == [0] * 768
    screen = bytes((i * 73 + (i >> 8) * 19 + 17) & 255 for i in range(8192))
    initial = get_registers(dict(SP=0x7FFE, IX=0x2468, IY=0x5C3A, AF=0x5A5D), None, False)
    saved_destinations, restored_destinations = set(), set()
    cases = total_saved = total_restored = 0
    extremes = []

    def run(entry):
        cpu.registers[:] = initial
        cpu.registers[PC] = entry
        memory.writes = []
        memory.recording = True
        for _ in range(1500):
            if cpu.registers[PC] == 0x3FFF:
                break
            cpu.run()
        else:
            raise AssertionError(('pointer_limit', entry, x, y))
        memory.recording = False
        assert cpu.registers[SP] == 0x8000
        assert not fields.intersection(address for _, address, _ in memory.writes)
        return memory.writes

    # Полный перебор координат, нулевой владелец выбирает обычную форму без вызова callback.
    for y in range(192):
        for x in range(256):
            rows = min(8, 192 - y)
            pixels = [bitmap_address(y + row, x // 8) + byte for row in range(rows) for byte in range(2)]
            capture = list(range(0x6575, 0x6575 + 2 * rows))
            assert not fields.intersection(pixels) and not fields.intersection(capture)
            memory[0x4000:0x6000] = screen
            memory[0x7FFE:0x8000] = [255, 63]
            memory[0x6307:0x6309] = [x, y]
            memory[0x6548] = 1
            draw_writes = run(draw)
            saved = [(pc, address, value) for pc, address, value in draw_writes if pc in save_sites]
            assert saved == [(save_sites[i & 1], address, screen[pixels[i] - 0x4000]) for i, address in enumerate(capture)]
            restored = [(pc, address, value) for pc, address, value in run(restore) if pc in restore_sites]
            assert restored == [(restore_sites[i & 1], address, screen[address - 0x4000]) for i, address in enumerate(pixels)]
            assert bytes(memory[0x4000:0x6000]) == screen
            assert all(memory[e['operand']:e['operand'] + 2] == [e['index'], 0] for e in items)
            saved_destinations.update(capture)
            restored_destinations.update(pixels)
            total_saved += len(saved)
            total_restored += len(restored)
            cases += 1
            if x == 255 and y in (0, 184, 185, 191):
                extremes.append(dict(x=x, y=y, rows=rows, restored_addresses=pixels))
        if y in (63, 127):
            print(json.dumps(dict(rows_checked=y + 1, coordinate_cases=cases)), flush=True)
    assert cases == 49152 and saved_destinations == set(range(0x6575, 0x6585))
    assert (min(restored_destinations), max(restored_destinations)) == (0x4000, 0x5800)
    parent_bytes = (reports / 'ScreenCopyBoundIndicesVerification.json').read_bytes()
    parent = json.loads(parent_bytes)
    assert parent['passed'] and parent['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    remaining = [r for r in parent['remaining_block_sites'] if r['PC'] not in save_sites + restore_sites]
    assert len(remaining) == 13
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        boot_binding_report_sha256=sha256(binding_bytes).hexdigest(), screen_copy_report_sha256=sha256(parent_bytes).hexdigest(),
        coordinate_cases=cases, original_pointer_calls=2 * cases,
        save_LDI_sites=list(save_sites), restore_LDI_sites=list(restore_sites),
        saved_byte_writes=total_saved, restored_byte_writes=total_restored,
        saved_destination_range=[0x6575, 0x6584], restore_destination_range=[0x4000, 0x5800],
        right_bottom_profiles=extremes, original_binding_and_lookup_tables_used=True,
        clear_workspace_explicit_call_frame=True, clear_workspace_steps=clear_steps,
        all_bound_indices_preserved=True, all_8192_screen_bytes_restored=True,
        normal_shape_and_zero_owner_fixture=True, valid_X_0_255_Y_0_191_and_saved_state_required=True,
        other_owner_shape_or_arbitrary_saved_state_CPU_profiles_exhausted=False,
        other_stack_positions_or_interrupts_exhausted=False,
        remaining_block_sites=remaining, covered_block_sites_under_stated_conditions=283,
        whole_station_list_invariant_or_tail_unused_proved=False,
        assembly_executed=False, native_execution=False)
    (reports / 'PointerBlockIndexWritesVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, coordinate_cases=cases, original_pointer_calls=2 * cases, remaining_block_sites=13)))


if __name__ == '__main__':
    check()
