"""Исходное копирование иконки после связывания индексов интерфейса.

Документация: ../../../Docs/MoveDrawItem.md#перенос-иконки-окна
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
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {item['slot']: item for item in manifest['entries']}
    source, _, banks = make_context()
    assert bytes(source) == disk[entries[4]['offset']:entries[4]['offset'] + entries[4]['allocated_length']]
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {row['address']: row for group in flow if group['name'] == 'Station' for row in group['instructions']}
    boot = [row for group in flow if group['name'] == 'StationBoot' for row in group['instructions']
            if 0x4254 <= row['address'] < 0x4278]
    code.update({row['address']: row for row in boot})
    binding_bytes = (reports / 'StationBootBoundItemIndicesVerification.json').read_bytes()
    items = json.loads(binding_bytes)['bound_draw_handlers']
    fields = {item['operand'] + i for item in items for i in (0, 1)}
    assert len(fields) == 92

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

    def run(entry, stop=0x3FFF):
        cpu.registers[PC] = entry
        for _ in range(3000):
            pc = cpu.registers[PC]
            if pc == stop:
                return
            row = code[pc]
            raw = bytes.fromhex(row['hex'])
            assert source[row['offset']:row['offset'] + len(raw)] == raw
            assert bytes(memory[pc:pc + len(raw)]) == raw
            cpu.run()
        raise AssertionError(('instruction_limit', entry, stop))

    # Исходное связывание индексов предшествует любому изменению экранного снимка.
    cpu.registers[:] = get_registers(dict(SP=0xBFFE, IY=0x5C3A), None, False)
    run(0x4254, 0x4278)
    image = bytes((i * 19 + 0x35) & 255 for i in range(128))
    memory[0x9000:0x9080] = image
    screen = bytes((i * 73 + (i >> 8) * 19 + 17) & 255 for i in range(8192))
    sites = (0xA03B, 0xA03D, 0xA03F, 0xA041)
    assert all(code[pc]['operation'] == 'LDI' for pc in sites)
    destinations = set()
    cases = writes = attribute_profiles = overflow_profiles = beyond_attribute_profiles = 0
    right_edge_profiles = []
    for y in range(20):
        for x in range(28):
            # Настройка внутреннего окна исполняется исходной процедурой, размеры 6 на 5 знакомест.
            memory[0x7FFE:0x8000] = [255, 63]
            cpu.registers[:] = get_registers(dict(SP=0x7FFE, BC=y * 256 + x, DE=0x0506), None, False)
            run(0xC233)
            assert cpu.registers[SP] == 0x8000
            assert memory[0xAEBB] == 8 * x + 3 and memory[0xAEC7] == 8 * y + 3
            memory[0x4000:0x6000] = screen
            memory[0x7FFE:0x8000] = [255, 63]
            cpu.registers[:] = get_registers(dict(SP=0x7FFE, HL=0x9000, BC=0, IY=0x5C3A), None, False)
            memory.writes = []
            memory.recording = True
            run(0xA020)
            memory.recording = False
            assert cpu.registers[SP] == 0x8000
            # Независимый расчёт последовательности адресов сохраняет перенос внутри четырёх LDI.
            address = bitmap_address(8 * (y + 1), x + 1)
            expected = []
            overflow = False
            for row in range(32):
                expected.extend((sites[byte], address + byte, image[4 * row + byte]) for byte in range(4))
                after = address + 4
                overflow |= after >> 8 != address >> 8
                high, low = ((after >> 8) + 1) & 255, address & 255
                if high & 7 == 0:
                    low += 32
                    if low <= 255:
                        high = (high - 8) & 255
                    low &= 255
                address = high * 256 + low
            assert memory.writes == [(0xA020, 0x7FFC, 0), (0xA020, 0x7FFD, 0x90)] + expected
            assert not fields.intersection(address for _, address, _ in memory.writes)
            assert all(memory[item['operand']:item['operand'] + 2] == [item['index'], 0] for item in items)
            expected_screen = bytearray(screen)
            for _, address, value in expected:
                assert 0x4000 <= address < 0x6000
                expected_screen[address - 0x4000] = value
                destinations.add(address)
            assert bytes(memory[0x4000:0x6000]) == expected_screen
            cases += 1
            writes += len(expected)
            attribute_profiles += any(address >= 0x5800 for _, address, _ in expected)
            beyond_attribute_profiles += any(address >= 0x5B00 for _, address, _ in expected)
            overflow_profiles += overflow
            if x == 27:
                right_edge_profiles.append(dict(x=x, y=y,
                    destinations=[address for _, address, _ in expected],
                    destination_max=max(address for _, address, _ in expected)))
    assert cases == 560 and writes == 71680
    previous_bytes = (reports / 'SecondaryBlockIndexWritesInspection.json').read_bytes()
    previous = json.loads(previous_bytes)
    assert previous['passed'] and previous['input_report_sha256']['ControlFlow.json'] == sha256(flow_bytes).hexdigest()
    remaining = [row for row in previous['remaining_block_sites'] if row['PC'] not in sites]
    assert len(remaining) == 7
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        binding_report_sha256=sha256(binding_bytes).hexdigest(),
        previous_block_report_sha256=sha256(previous_bytes).hexdigest(),
        positions_checked=cases, LDI_writes=writes, newly_covered_block_sites=list(sites),
        destination_envelope=[min(destinations), max(destinations)],
        attribute_write_profiles=attribute_profiles, low_byte_overflow_profiles=overflow_profiles,
        beyond_attribute_profiles=beyond_attribute_profiles, right_edge_profiles=right_edge_profiles,
        original_setup_and_binding_executed=True, original_instructions_checked_at_every_step=True,
        all_130_writes_per_icon_and_full_screen_compared=True, all_bound_indices_preserved=True,
        BC_zero_and_source_9000_fixture=True, X_0_27_Y_0_19_required=True,
        prepared_original_lookup_tables_required=True, interrupts_or_other_stack_positions_exhausted=False,
        physical_paging_executed=False, destinations_are_fixed_screen_RAM=True,
        covered_block_sites_under_stated_conditions=previous['covered_block_sites_under_stated_conditions'] + 4,
        remaining_block_sites=remaining, whole_station_list_invariant_or_tail_unused_proved=False,
        assembly_executed=False, native_execution=False)
    (reports / 'WindowIconBoundIndicesVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, positions=cases, writes=writes,
                         destination_envelope=result['destination_envelope'], remaining_block_sites=len(remaining))))


if __name__ == '__main__':
    check()
