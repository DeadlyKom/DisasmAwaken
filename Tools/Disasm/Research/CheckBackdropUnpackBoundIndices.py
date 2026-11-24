"""Распаковка 16 станционных фонов и физические записи связанных индексов.

Документация: ../../../Docs/MoveDrawItem.md#распаковка-станционных-фонов
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from CheckRowHighlight import make_context
from CheckScreenUpdate import put
from InspectRebuildBlockIndexWrites import physical
from PackedResourceCodec import decode
from skoolkit.pagingtracer import SliceableMemory


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    station, _, banks = make_context()
    assert bytes(station) == disk[entries[4]['offset']:entries[4]['offset'] + entries[4]['allocated_length']]
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {row['address']: row for group in flow if group['name'] == 'Station' for row in group['instructions']}
    boot = [row for group in flow if group['name'] == 'StationBoot' for row in group['instructions']
            if 0x417B <= row['address'] < 0x4184 or 0x4254 <= row['address'] < 0x4278]
    code.update({row['address']: row for row in boot})
    direct = [(group['name'], row['address']) for group in flow if group['name'] in ('Station', 'StationBoot')
              for row in group['instructions'] if row['operation'].startswith(('CALL ', 'JP '))
              and row['operation'].endswith('#9EFF')]
    assert direct == [('StationBoot', 0x4181)]
    assert [code[pc]['operation'] for pc in (0x417B, 0x417E, 0x4181)] == [
        'LD HL,#C000', 'LD DE,#C000', 'CALL #9EFF']
    screens_bytes = (reports / 'Screens.json').read_bytes()
    screens = [row for row in json.loads(screens_bytes) if row['slot'] == 9]
    assert len(screens) == 16
    binding_bytes = (reports / 'StationBootBoundItemIndicesVerification.json').read_bytes()
    items = json.loads(binding_bytes)['bound_draw_handlers']
    fields = {physical(item['operand'] + byte, 0) for item in items for byte in (0, 1)}
    assert len(fields) == 92
    sites = (0x9F18, 0x9F9C, 0x9FB5)
    assert [code[pc]['operation'] for pc in sites] == ['LDDR', 'LDIR', 'LDI']
    scalar_sites = (0x9F3B, 0x9FBC, 0x9FE7, 0x9FE9, 0xA00E)
    assert [code[pc]['operation'] for pc in scalar_sites] == [
        'LD (DE),A', 'LD (DE),A', 'LD (HL),E', 'LD (HL),D', 'LD (DE),A']
    flag_fields = {physical(0xF101 + 16 * index, 0) for index in range(46)}

    class Memory(SliceableMemory):
        recording = False

        def __setitem__(self, address, value):
            if self.recording:
                self.writes.append((self.cpu.registers[PC], address, physical(address, self.o7ffd & 7), value))
            super().__setitem__(address, value)

    memory = Memory(banks=[bytearray(bank) for bank in banks], out7ffd=0x10)
    for row in boot:
        put(memory, row['address'], bytes.fromhex(row['hex']))
    cpu = Simulator(memory, config={'fast_ldir': False, 'fast_djnz': False})
    memory.cpu = cpu

    def run(entry, stop, limit):
        cpu.registers[PC] = entry
        for _ in range(limit):
            pc = cpu.registers[PC]
            if pc == stop:
                return
            row = code[pc]
            raw = bytes.fromhex(row['hex'])
            assert station[row['offset']:row['offset'] + len(raw)] == raw
            assert bytes(memory[pc:pc + len(raw)]) == raw
            cpu.run()
        raise AssertionError(('instruction_limit', entry, stop))

    # Связывание выполняется заранее только для наблюдения сохранности индексов, не в штатном порядке загрузки.
    cpu.registers[:] = get_registers(dict(SP=0xBFFE, IY=0x5C3A), None, False)
    run(0x4254, 0x4278, 3000)
    profiles = []
    counts = Counter()
    aggregate_destinations = set()
    scalar_counts = Counter()
    scalar_destinations = {pc: set() for pc in scalar_sites}
    for screen in screens:
        start = entries[9]['offset'] + screen['offset']
        allocated = disk[start:start + screen['allocated_size']]
        raw = allocated[:screen['packed_size']]
        assert raw[:2] == b'HR'
        assert int.from_bytes(raw[2:4], 'little') == screen['unpacked_size'] == 6912
        assert int.from_bytes(raw[4:6], 'little') == len(raw)
        expected = decode(raw)['data']
        # Подстановка дискового чтения загружает исходные секторы в банк 3, дальнейшие команды настоящие.
        memory.out7ffd(0x13)
        put(memory, 0xC000, allocated)
        cpu.registers[:] = get_registers(dict(SP=0x5FFE, IY=0x5C3A, AF=0x5A5D), None, False)
        memory.writes = []
        memory.recording = True
        run(0x417B, 0x4184, 600000)
        memory.recording = False
        assert cpu.registers[SP] == 0x5FFE and memory.o7ffd == 0x13
        assert bytes(memory[0xC000:0xDB00]) == expected
        assert all(memory[item['operand']:item['operand'] + 2] == [item['index'], 0] for item in items)
        assert not fields.intersection(point for _, _, point, _ in memory.writes)
        block = [(pc, address, point, value) for pc, address, point, value in memory.writes if pc in sites]
        assert all(0xC000 <= address <= 0xDAFF and point[0] == 3 for _, address, point, _ in block)
        moved = [(address, value) for pc, address, _, value in block if pc == 0x9F18]
        base = 0xDB00 - len(raw)
        assert moved == [(base + i, raw[i]) for i in range(len(raw) - 1, 0, -1)]
        per_site = Counter(pc for pc, _, _, _ in block)
        counts.update(per_site)
        aggregate_destinations.update(address for _, address, _, _ in block)
        # Проверка скалярных выходных байтов отдельно от LZ-пересылок и CPU-стека.
        scalar = [(pc, address, point, value) for pc, address, point, value in memory.writes
                  if pc in scalar_sites]
        assert all(0xC000 <= address <= 0xDAFF and point[0] == 3
                   for _, address, point, _ in scalar)
        assert not flag_fields.intersection(point for _, _, point, _ in scalar)
        tail = [(pc, address, value) for pc, address, _, value in scalar if pc in (0x9FE7, 0x9FE9)]
        assert tail == [(0x9FE7 if byte % 2 == 0 else 0x9FE9, 0xDAFA + byte, expected[-6 + byte])
                        for byte in range(6)]
        scalar_per_site = Counter(pc for pc, _, _, _ in scalar)
        scalar_counts.update(scalar_per_site)
        for pc, address, _, _ in scalar:
            scalar_destinations[pc].add(address)
        profiles.append(dict(index=screen['index'], packed_size=len(raw), output_size=len(expected),
            relocated_base=base, block_writes_by_PC={f'{pc:04X}': per_site[pc] for pc in sites},
            scalar_writes_by_PC={f'{pc:04X}': scalar_per_site[pc] for pc in scalar_sites},
            scalar_tail_six_bytes_match=True, scalar_writes_avoid_interface_Flags=True,
            output_sha256=sha256(expected).hexdigest(), all_bound_indices_preserved=True))
    assert all(counts[pc] > 0 for pc in sites)
    assert all(scalar_counts[pc] > 0 for pc in scalar_sites)
    # Физическое сравнение назначений со всеми индексами, включая верхние банки 5 и 2.
    for upper in range(8):
        assert not fields.intersection(physical(address, upper) for address in aggregate_destinations)
    previous_bytes = (reports / 'ListShiftBoundIndicesInspection.json').read_bytes()
    previous = json.loads(previous_bytes)
    assert previous['passed'] and previous['input_report_sha256']['ControlFlow.json'] == sha256(flow_bytes).hexdigest()
    assert {row['PC'] for row in previous['remaining_block_sites']} == set(sites)
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), screens_report_sha256=sha256(screens_bytes).hexdigest(),
        binding_report_sha256=sha256(binding_bytes).hexdigest(), previous_block_report_sha256=sha256(previous_bytes).hexdigest(),
        direct_station_callers=[dict(region=region, PC=pc) for region, pc in direct],
        profiles=profiles, newly_covered_block_sites=list(sites),
        block_writes_by_PC={f'{pc:04X}': counts[pc] for pc in sites},
        block_destination_envelope=[min(aggregate_destinations), max(aggregate_destinations)],
        newly_covered_scalar_sites=list(scalar_sites),
        scalar_writes_by_PC={f'{pc:04X}': scalar_counts[pc] for pc in scalar_sites},
        scalar_destination_domains={f'{pc:04X}': dict(minimum=min(scalar_destinations[pc]),
            maximum=max(scalar_destinations[pc]), distinct_addresses=len(scalar_destinations[pc]))
            for pc in scalar_sites},
        scalar_all_46_interface_Flags_avoided=True,
        scalar_tail_restore_addresses=list(range(0xDAFA, 0xDB00)),
        physical_index_overlap_for_eight_upper_banks=False, CPU_upper_bank=3,
        source_and_output_C000_required=True, original_16_backdrop_streams_only=True,
        original_call_prefix_executed=True, disk_read_substituted=True,
        binding_prepared_before_unpack_for_observation=True, native_boot_order_reproduced=False,
        all_observed_writes_avoid_bound_indices=True, IRQ_execution=False,
        arbitrary_streams_or_indirect_call_contexts_exhausted=False,
        covered_block_sites_under_stated_conditions=296, remaining_block_sites=[],
        whole_station_list_invariant_or_tail_unused_proved=False,
        assembly_executed=False, native_execution=False)
    (reports / 'BackdropUnpackBoundIndicesVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, original_backdrops=len(profiles), block_writes=sum(counts.values()),
                         destination_envelope=result['block_destination_envelope'], remaining_block_sites=0)))


if __name__ == '__main__':
    check()
