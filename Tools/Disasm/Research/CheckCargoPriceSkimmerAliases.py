"""Условные чтения Price хвостом ComputeWeightedLoad при байтовом индексе скимера.

Документация: ../../../Docs/CargoField.md
Документация: ../../../Docs/WeightedLoad.md
Документация: ../../../Docs/StationTransportTradeTables.md
Документация: ../../../Docs/Bank4Index.md
Документация: ../../../Docs/RowHover.md
Документация: ../../../Docs/UnaryModes.md
"""
from collections import defaultdict
from hashlib import sha256
import json
import re

from CheckCargoPriceTradeAccess import (
    ROOT, PriceMemory, LangWorkspaceMemory, PRICE_ADDRESSES, Simulator, get_registers,
    PC, SP, make_context, put, probe,
)
from CheckMatrixKey import add_flags
from skoolkit.simutils import A, F, C, R


SPEED_ADDRESSES = tuple(0x9828 + 5 * row for row in range(4))


def inspect_selection_origins():
    """Прямые писатели выбора и исходные значения, без вывода о достижимости."""
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    widths = dict(A=1, HL=2, DE=2, BC=2, SP=2, IX=2, IY=2)
    writers = []
    component_hits = set()
    checked = 0
    # Проверка физических инструкций и абсолютных записей, включая перекрытие словом.
    for region in flow:
        for row in region['instructions']:
            code = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(code)] == code
            checked += 1
            match = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)', row['operation'])
            if match and any((int(match[1], 16) + i) & 65535 == 0x984A
                             for i in range(widths[match[2]])):
                writers.append(dict(region=region['name'], **row))
            if match:
                for i in range(widths[match[2]]):
                    address = (int(match[1], 16) + i) & 65535
                    if address in (0xE146, 0xE148):
                        component_hits.add((region['name'], row['address'], address))
    assert [(row['region'], row['address'], row['hex']) for row in writers] == [
        ('Text', 0xC1B1, '324a98')]
    # Проверка исходного сценария от фиксированного начала до первого терминатора NUL.
    lang_start = entries[5]['offset']
    lang = disk[lang_start:lang_start + entries[5]['allocated_length']]
    assert lang[:4] == bytes.fromhex('dd218fca')
    script = lang[0xA8F:]
    script = script[:script.index(0) + 1]
    assert len(script) == 1161 and script.count(b'R') == 0
    assert script.count(b'+K') == 2 and script.count(b'-K') == 3
    assert lang[0xA64:0xA67] == bytes.fromhex('52a7c1')
    original_script_selection = dict(start=0xCA8F, length_including_NUL=len(script),
        sha256=sha256(script).hexdigest(), uppercase_R_bytes=0,
        plus_K_occurrences=2, minus_K_occurrences=3,
        unary_R_table_entry=dict(address=0xCA64, symbol=82, handler=0xC1A7),
        fixed_initial_IX_instruction_physically_checked=True,
        modified_runtime_script_or_other_entrypoints_exhausted=False)
    # Проверка ссылок во весь диапазон процедуры с разделением банковых совпадений.
    selection_references = []
    for region in flow:
        for row in region['instructions']:
            targets = [int(value, 16) for value in re.findall(r'#([0-9A-F]{4})', row['operation'])]
            if any(0xC1A7 <= target < 0xC1B5 for target in targets):
                selection_references.append(dict(region=region['name'], **row))
    assert [(row['region'], row['address'], row['operation']) for row in selection_references] == [
        ('Text', 0xC1AD, 'JR NZ,#C1B1'),
        ('Action', 0xC2B2, 'JP M,#C1AE'),
        ('ThreeD', 0xC2B2, 'JP M,#C1AE')]
    word_hits = [(offset, lang[offset] + 256 * lang[offset + 1])
                 for offset in range(len(lang) - 1)
                 if 0xC1A7 <= lang[offset] + 256 * lang[offset + 1] < 0xC1B5]
    assert word_hits == [(0x85C, 0xC1B1), (0x868, 0xC1B1), (0xA65, 0xC1A7)]
    assert lang[0x85B:0x85E] == lang[0x867:0x86A] == bytes.fromhex('edb1c1')
    assert lang[0x1A6] == 0xC9
    original_script_selection.update(
        entire_handler_range=[0xC1A7, 0xC1B5], literal_instruction_references=selection_references,
        external_direct_LANG_references=0, preceding_instruction_RET_physically_checked=True,
        LANG_word_occurrences=[dict(offset=offset, value=value,
            role='unary_R_handler' if offset == 0xA65 else 'overlapping_CPIR_POP_BC_opcodes')
            for offset, value in word_hits],
        bank0_action_and_ThreeD_address_overlaps_are_not_LANG_entrypoints=True)
    # Сопоставление всех прямых записей с реестром по физическим байтам операндов банка 4.
    registry_bytes = (reports / 'ModifiedCode.json').read_bytes()
    registry = json.loads(registry_bytes)
    instructions = {(region['name'], row['address']): row
                    for region in flow for row in region['instructions']}
    component_writers = [row for row in registry if row.get('target_bank') == 4
                         and any(row['target'] <= pc < row['target'] + row['size'] for pc in (0xE146, 0xE148))]
    assert len(component_writers) == 7
    assert {(row['region'], row['writer'], row['target']) for row in component_writers} == component_hits == {
        ('Station', 0x67B9, 0xE146), ('Station', 0x79D4, 0xE146),
        ('Station', 0x7A2B, 0xE146), ('Station', 0x7A6B, 0xE146),
        ('Station', 0x7E4A, 0xE146),
        ('D3D', 0xE106, 0xE148), ('D3D', 0xE111, 0xE148)}
    for item in component_writers:
        row = instructions[item['region'], item['writer']]
        assert row['operation'] == f"LD (#{item['target']:04X}),A"
        assert row['slot'] == item['writer_slot'] and row['offset'] == item['writer_offset']
        assert (item['target_region'], item['target_slot'], item['size']) == ('D3D', 6, 1)
        assert item['target_offset'] == item['target'] - 0xC000
        assert item['target_instruction'] == item['target'] - 1
        target = instructions['D3D', item['target_instruction']]
        assert target['offset'] + 1 == item['target_offset'] and len(bytes.fromhex(target['hex'])) == 2
    # ResetShipPanelSelection выбирает банк 4, обнуляет только строку и возвращает банк 0.
    reset = [instructions['Station', pc] for pc in (0x7E44, 0x7E46, 0x7E49, 0x7E4A, 0x7E4D, 0x7E4F, 0x7E52)]
    assert [row['operation'] for row in reset] == [
        'LD A,#14', 'CALL #6396', 'XOR A', 'LD (#E146),A', 'LD A,#10', 'CALL #6396', 'RET']
    # Проверка всех шестнадцати исходных рыночных баз скиммеров.
    station_start = entries[4]['offset']
    skimmer_bases = list(disk[station_start + 0x34BD:station_start + 0x34DC:2])
    assert skimmer_bases == [3, 3, 3, 3, 2, 2, 2, 2, 1, 1, 1, 1, 0, 0, 0, 0]
    # Проверка ограничителя для сохранённой исходной высоты панели при любом счётчике строк.
    item_offset = 0xF0FD - 0x6000 + 25 * 16
    saved_height = disk[station_start + item_offset + 11]
    assert saved_height == 10
    item_flags = disk[station_start + item_offset + 4]
    assert item_flags == 1
    clamp = disk[station_start + 0x428F:station_start + 0x42A4]
    memory = [0] * 65536
    memory[0xA28F:0xA2A4] = clamp
    memory[0xB003] = saved_height
    put(memory, 0x7FFE, [255, 63])
    extents = set()
    for count in range(256):
        cpu = Simulator(memory)
        cpu.registers[:] = get_registers(dict(PC=0xA28F, SP=0x7FFE,
            IX=0xB000, DE=(count << 8) | 27), None, False)
        for _ in range(16):
            if cpu.registers[PC] == 0x3FFF:
                break
            cpu.run()
        else:
            raise AssertionError(('Ограничитель не вернулся', count))
        extent = min((count * 8) & 255, 48)
        assert cpu.registers[4] == extent and cpu.registers[5] == 27
        assert cpu.registers[A] == 48 and cpu.registers[SP] == 0x8000
        extents.add(extent)
    assert extents == {0, 8, 16, 24, 32, 40, 48}
    possible_rows = set(range(6)) | extents
    possible_indices = {row + base for row in possible_rows for base in skimmer_bases}
    speed_alias_codes = {52, 103, 154, 205, 53, 104, 155, 206, 54, 105, 156, 207}
    assert max(possible_indices) == 51 and possible_indices.isdisjoint(speed_alias_codes)
    # Проверка исходного запрета изменения размера при каждом байте кэша Flags.
    resize_gate = disk[station_start + 0x6A1F:station_start + 0x6A25]
    assert resize_gate == bytes.fromhex('3e00e60220f0')
    memory[0xCA1F:0xCA25] = resize_gate
    for flags in range(256):
        memory[0xCA20] = flags
        cpu = Simulator(memory)
        cpu.registers[PC] = 0xCA1F
        for _ in range(3):
            cpu.run()
        assert cpu.registers[PC] == (0xCA15 if flags & 2 else 0xCA25)
    # Проверка значения индекса в исходной станции и каждом физическом SAVE.
    initial_values = []
    for slot in (4, 11, 12, 13, 14, 15, 16):
        entry = entries[slot]
        offset = 0x384A if slot == 4 else 0x984A - 0x983B
        value = disk[entry['offset'] + offset]
        assert value == (0 if slot == 15 else 255)
        initial_values.append(dict(slot=slot, file_offset=offset, value=value))
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(), modified_code_sha256=sha256(registry_bytes).hexdigest(),
        registered_component_writers_match_absolute_overlaps=True,
        reset_row_in_bank4=dict(sequence=reset, written_value=0, base_written=False),
        original_instructions_checked=checked, absolute_store_writers=writers,
        original_script_selection=original_script_selection,
        bank4_component_writers=component_writers, original_market_skimmer_bases=skimmer_bases,
        stock_geometry_hover=dict(saved_height=saved_height, pixel_inset=27,
            original_item_flags=item_flags, stock_flags_block_resize=False,
            resize_gate_CPU_cases=256, complete_resize_loop_executed=False,
            original_clamp_CPU_cases=256, returned_pixel_extents=sorted(extents),
            successful_rows_upper_bound=5, late_failure_returns_extent=True,
            market_index_upper_bound=51, speed_alias_codes_excluded=True,
            active_geometry_equals_saved_height_required=True,
            complete_hover_or_IRQ_timing_executed=False),
        initial_values=initial_values, word_store_overlaps_checked=True,
        computed_indirect_and_block_writers_exhausted=False,
        native_origin_of_out_of_range_indices_proved=False,
        CPU_executed=True, assembly_executed=False)
    (reports / 'SkimmerSelectionOriginsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, instructions=checked, direct_writers=len(writers))))


class SpeedMemory(LangWorkspaceMemory):
    """Наблюдение четырёх физических полей скорости, включая записи CPU."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.price_recording = False
        self.price_reads = []
        self.price_writes = []

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if self.price_recording and isinstance(address, int) and address in SPEED_ADDRESSES:
            self.price_reads.append((self.registers[PC], address, value))
        return value

    def __setitem__(self, address, value):
        if self.price_recording and address in SPEED_ADDRESSES:
            self.price_writes.append((self.registers[PC], address, value))
        super().__setitem__(address, value)


def main(*, skimmer_speeds=False):
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    sources = {}
    # Проверка физических байтов фикстуры и полного исходного хвоста расчёта.
    for slot in (4, 5, 7):
        entry = next(row for row in manifest['entries'] if row['slot'] == slot)
        source = (ROOT / (entry['path'] + '.sectors.bin')).read_bytes()
        assert source == disk[entry['offset']:entry['offset'] + entry['allocated_length']]
        sources[slot] = source
    code = sources[5][0x8EB:0x900]
    assert code == bytes.fromhex('3a4a983c280d3d5f0707835f1600212998197e81c9')
    _, _, banks = make_context()
    banks[6][:len(sources[5])] = sources[5]
    probe()
    targets = SPEED_ADDRESSES if skimmer_speeds else PRICE_ADDRESSES
    memory_class = SpeedMemory if skimmer_speeds else PriceMemory
    aliases = defaultdict(list)
    cases = price_reads = 0
    for option in range(256):
        # Расчёт адреса по байтовому вращению, старшие биты кода возвращаются в младшие.
        offset = ((((option << 2) | (option >> 6)) & 255) + option) & 255
        address = None if option == 255 else 0x9829 + offset
        if address in targets:
            aliases[targets.index(address)].append(option)
        for pattern in range(3):
            memory = memory_class(banks=[bank.copy() for bank in banks], out7ffd=0x16)
            for row, target in enumerate(targets):
                memory[target] = (0, 255, (73 * row + 19) & 255)[pattern]
            memory[0x984A] = option
            put(memory, 0x7FFE, [255, 63])
            for total in (0, 1, 127, 128, 255):
                # Оригинальный хвост принимает сумму в C, остальные таблицы и циклы здесь не исполняются.
                cpu = Simulator(memory)
                cpu.registers[:] = get_registers(dict(PC=0xC8EB, SP=0x7FFE,
                    HL=0x1357, DE=0x2468, BC=0xAB00 + total, AF=0x5A5D,
                    R=0xF9, IX=0x5678, IY=0x5C3A), None, False)
                saved = list(cpu.registers)
                memory.registers = cpu.registers
                value = 0 if address is None else memory[address]
                memory.price_reads.clear()
                memory.price_writes.clear()
                memory.price_recording = True
                for _ in range(20):
                    if cpu.registers[PC] == 0x3FFF:
                        break
                    cpu.run()
                else:
                    raise AssertionError(('Хвост расчёта не вернулся', option))
                memory.price_recording = False
                registers = cpu.registers
                # Проверка адреса чтения, байтовой суммы, флагов и сохранённых регистров.
                assert registers[A] == (value + total) & 255
                assert registers[F] == add_flags(value, total)
                assert registers[2:4] == saved[2:4] and registers[C] == total
                expected_pairs = saved[4:8] if address is None else [0, offset, address >> 8, address & 255]
                assert registers[4:8] == expected_pairs
                assert registers[8:12] == saved[8:12] and registers[14] == saved[14]
                assert registers[16:24] == saved[16:24] and registers[26:] == saved[26:]
                assert registers[SP] == 0x8000
                increments = 5 if address is None else 15
                assert registers[R] == (saved[R] & 128) | ((saved[R] + increments) & 127)
                expected_reads = [(0xC8FD, address, value)] if address in targets else []
                assert memory.price_reads == expected_reads and memory.price_writes == []
                price_reads += len(expected_reads)
                cases += 1
    if skimmer_speeds:
        assert dict(aliases) == {1: [52, 103, 154, 205],
                                 2: [53, 104, 155, 206],
                                 3: [54, 105, 156, 207]}
        assert cases == 3840 and price_reads == 180
        result = dict(passed=True, cases=cases, original_disk_sha256=manifest['sha256'],
            original_tail_sha256=sha256(code).hexdigest(),
            all_256_skimmer_bytes_tested=True, input_sums=[0, 1, 127, 128, 255],
            speed_patterns=['zero', 'FF', '73*row+19 modulo 256'],
            aliases=[dict(row=row, address=targets[row], skimmer_codes=values)
                     for row, values in sorted(aliases.items())],
            observed_speed_reads=price_reads, speed_writes=0,
            result_flags_registers_and_exact_R_checked=True,
            normal_indices_0_to_3_and_FF_do_not_read_speeds=True,
            out_of_range_codes_native_origin_proved=False,
            full_weighted_load_executed=False, original_speed_units_proved=False,
            assembly_executed=False, native_execution=False)
        target = ROOT / 'Tools/Disasm/Reports/SkimmerSpeedLoadAliasesVerification.json'
        target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(dict(passed=True, cases=cases, speed_reads=price_reads)))
        return
    assert cases == 3840 and len(aliases) == 12
    assert not any(option in (0, 1, 2, 3, 255) for values in aliases.values() for option in values)
    result = dict(passed=True, cases=cases, original_disk_sha256=manifest['sha256'],
        original_physical_files_checked=[4, 5, 7], original_tail_start=0xC8EB,
        original_tail_end_exclusive=0xC900, original_tail_sha256=sha256(code).hexdigest(),
        all_256_skimmer_bytes_tested=True, input_sums=[0, 1, 127, 128, 255],
        price_patterns=['zero', 'FF', '73*row+19 modulo 256'],
        price_aliases=[dict(row=row, address=PRICE_ADDRESSES[row], skimmer_codes=values)
                       for row, values in sorted(aliases.items())],
        conditional_price_rows=12, observed_price_reads=price_reads, price_writes=0,
        all_30_CPU_read_write_probes_passed=True, result_flags_registers_and_exact_R_checked=True,
        valid_four_record_indices_and_FF_do_not_read_prices=True,
        full_weighted_load_or_trade_script_executed=False,
        out_of_range_codes_native_origin_proved=False, all_RAM_and_cycle_bus_sequence_compared=False,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    target = ROOT / 'Tools/Disasm/Reports/CargoPriceSkimmerAliasesVerification.json'
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=cases, price_rows=len(aliases), price_reads=price_reads)))


if __name__ == '__main__':
    main()
