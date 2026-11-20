"""Единственный LDI Map, поиск префикса и конечные байты фаз маркеров.

Документация: ../../../Docs/MapMarkerSprites.md#блочное-копирование-имени-системы
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from CheckRowHighlight import make_context
from CheckScreenUpdate import put
from CheckSystemName import digits
from MarkerSpriteTables import RESOURCES
from skoolkit.pagingtracer import SliceableMemory


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    station, source, banks = make_context()
    for slot, data in ((4, station), (7, source)):
        assert bytes(data) == disk[entries[slot]['offset']:entries[slot]['offset'] + entries[slot]['allocated_length']]
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    block = [row for group in flow if group['name'] == 'Map' for row in group['instructions']
             if row['operation'] in ('LDI', 'LDIR', 'LDD', 'LDDR')]
    assert len(block) == 1 and block[0]['address'] == 0xE6B8 and block[0]['operation'] == 'LDI'
    code = {row['address']: row for group in flow for row in group['instructions']
            if group['name'] == 'Map' and 0xE6AB <= row['address'] < 0xE721
            or group['name'] == 'Station' and 0xA390 <= row['address'] < 0xA3A1}
    assert code[0xA398]['operation'] == 'CPIR'
    tails = {base + 16 * phase + byte for _, base in RESOURCES
             for phase in range(8) for byte in (14, 15)}
    assert len(tails) == 96

    class Memory(SliceableMemory):
        recording = False

        def __getitem__(self, address):
            if self.recording:
                assert isinstance(address, int)
                if address in tails:
                    self.tail_reads.append((self.cpu.registers[PC], address))
                pc = self.cpu.registers[PC]
                if pc in (0xE6B8, 0xA398) and address not in (pc, pc + 1):
                    self.table_reads.append((self.cpu.registers[PC], address))
            return super().__getitem__(address)

        def __setitem__(self, address, value):
            if self.recording:
                assert isinstance(address, int)
                if address in tails:
                    self.tail_writes.append((self.cpu.registers[PC], address, value))
            super().__setitem__(address, value)

    memory = Memory(banks=[bytearray(bank) for bank in banks], out7ffd=0x11)
    cpu = Simulator(memory, config={'fast_ldir': False, 'fast_djnz': False})
    memory.cpu = cpu
    starts, prefixes = [], []
    cursor = 0x2722
    for _ in range(16):
        end = source.index(10, cursor)
        starts.append(0xC000 + cursor)
        prefixes.append(bytes(source[cursor:end]))
        cursor = end + 1
    assert cursor == 0x2779
    table_domains = {0xE6B8: set(), 0xA398: set()}
    cases = 0
    # Все 96 наблюдаемых хвостов делают ненулевыми, чтобы их чтение не скрывалось нулевым содержимым.
    for i, address in enumerate(sorted(tails)):
        memory[address] = (i * 73 + 17) & 255
    expected_tails = {address: memory[address] for address in tails}
    assert all(expected_tails.values())
    marker_code = {row['address']: row for group in flow if group['name'] == 'Map'
                   for row in group['instructions'] if row['address'] in (0xC27B, 0xC27C)}
    assert [marker_code[pc]['operation'] for pc in (0xC27B, 0xC27C)] == ['XOR (HL)', 'LD (DE),A']
    for row in marker_code.values():
        raw = bytes.fromhex(row['hex'])
        assert bytes(source[row['offset']:row['offset'] + len(raw)]) == raw
        assert bytes(memory[row['address']:row['address'] + len(raw)]) == raw
    # Положительный контроль наблюдателя читает и записывает прежнее значение каждого хвостового байта.
    for address in sorted(tails):
        cpu.registers[:] = get_registers(dict(PC=0xC27B, HL=address, DE=address, AF=0, SP=0x7FFE), None, False)
        memory.tail_reads, memory.tail_writes, memory.table_reads = [], [], []
        memory.recording = True
        cpu.run()
        cpu.run()
        memory.recording = False
        assert memory.tail_reads == [(0xC27B, address)]
        assert memory.tail_writes == [(0xC27C, address, expected_tails[address])]
        assert memory[address] == expected_tails[address]
    for prefix in range(16):
        for alt_c in range(256):
            put(memory, 0x7FFE, [255, 63])
            cpu.registers[:] = get_registers(dict(SP=0x7FFE, HL=0x2468, DE=0xAB00 | prefix,
                BC=0x36C9, AF=0x5A5C, IY=0x5C3A,
                **{'^BC': ((255 - alt_c) << 8) | alt_c, '^HL': 0x369C,
                   '^DE': 0x47AD, '^AF': 0x69CF}), None, False)
            cpu.registers[PC] = 0xE6AB
            memory.tail_reads, memory.tail_writes, memory.table_reads = [], [], []
            memory.recording = True
            for _ in range(1500):
                pc = cpu.registers[PC]
                if pc == 0x3FFF:
                    break
                row = code[pc]
                raw = bytes.fromhex(row['hex'])
                data = source if row['slot'] == 7 else station
                assert bytes(data[row['offset']:row['offset'] + len(raw)]) == raw
                # Проверка кода выполняется вне наблюдения данных CPU, чтобы не добавлять чтения сценария.
                memory.recording = False
                assert bytes(memory[pc:pc + len(raw)]) == raw
                memory.recording = True
                cpu.run()
            else:
                raise AssertionError(('instruction_limit', prefix, alt_c))
            memory.recording = False
            assert cpu.registers[SP] == 0x8000
            expected = prefixes[prefix] + b'-' + digits(4) + b'/' + digits(43) + b'-' + bytes([0x8A, 10])
            assert bytes(memory[0x630B:0x630B + len(expected)]) == expected
            assert not memory.tail_reads and not memory.tail_writes
            assert all(memory[address] == value for address, value in expected_tails.items())
            ldi = [address for pc, address in memory.table_reads if pc == 0xE6B8]
            cpir = [address for pc, address in memory.table_reads if pc == 0xA398]
            assert ldi == list(range(starts[prefix], starts[prefix] + len(prefixes[prefix])))
            assert cpir == list(range(0xE721, starts[prefix]))
            for pc, domain in table_domains.items():
                domain.update(address for reader, address in memory.table_reads if reader == pc)
            cases += 1
    assert cases == 4096
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), cases=cases,
        prefixes_checked=16, alternative_C_values=256, alternative_B_pattern='255-C',
        Map_block_sites=[0xE6B8], helper_CPIR=0xA398,
        original_code_checked_at_every_step=True,
        exact_ordered_LDI_and_CPIR_source_addresses=True,
        read_domains={f'{pc:04X}': sorted(domain) for pc, domain in table_domains.items()},
        marker_tail_bytes_observed=96, marker_tail_reads=0, marker_tail_writes=0,
        positive_control_reads=96, positive_control_same_value_writes=96,
        marker_tails_unchanged=True, nonzero_tail_pattern_used=True,
        required_original_prefix_table=True, required_separator=10, required_upper_bank=1,
        normal_stack_at_7FFE_required=True, main_key_fixture=[0x2468, 0xAB00],
        arbitrary_separator_table_or_paging_exhausted=False,
        other_readers_or_global_tail_nonuse_proved=False,
        IRQ_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'MapNameMarkerTailDomainVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=cases,
        read_envelopes={pc: [min(domain), max(domain)] for pc, domain in result['read_domains'].items()},
        marker_tail_reads=0, marker_tail_writes=0)))


if __name__ == '__main__':
    check()
