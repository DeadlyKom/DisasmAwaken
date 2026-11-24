"""Прямые входы в страницу TR-DOS и исходные номера системных функций Awaken.

Документация: ../../../Docs/ArchiveMenuHandoff.md#прямые-входы-tr-dos-из-основного-кода-awaken
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
SERVICE_NAMES = {5: 'ReadSectors', 6: 'WriteSectors', 8: 'ReadCatalog',
                 10: 'FindFile', 14: 'LoadFile'}


def inspect_early_sector_ranges(disk, entries, flow, reports):
    """Границы двух первых физических чтений с отдельным сохранением области ROM-профилей."""
    code = {group['name']: {row['address']: row for row in group['instructions']} for group in flow}
    assert [code['Basic'][pc]['operation'] for pc in (0x5D4E, 0x5D52, 0x5D54, 0x5D56)] == [
        'LD DE,(#5CF4)', 'LD B,#2C', 'LD C,#05', 'JP #3D13']
    assert [code['Intro'][pc]['operation'] for pc in (0x660A, 0x660E, 0x6610, 0x6612)] == [
        'LD DE,(#5CEB)', 'LD B,#C0', 'LD C,#05', 'JP #3D13']
    key_setup = [row for pc, row in sorted(code['Intro'].items()) if 0x65ED <= pc < 0x6615]
    assert [row['operation'] for row in key_setup] == [
        'LD HL,#6615', 'LD DE,#5CDD', 'LD BC,#0009', 'LDIR',
        'LD C,#0A', 'CALL #3D13', 'LD A,C', 'LD C,#08', 'CALL #3D13',
        'LD HL,#6300', 'PUSH HL', 'LD HL,#6000', 'LD DE,(#5CEB)',
        'LD B,#C0', 'LD C,#05', 'JP #3D13']
    jump = code['Intro'][0x6612]
    key_start = entries[jump['slot']]['offset'] + jump['offset'] + len(bytes.fromhex(jump['hex']))
    key = disk[key_start:key_start + 9]
    assert key == b'STATIONFC'
    matched = [entry['slot'] for entry in entries.values() if not entry['deleted']
               and bytes.fromhex(entry['raw_name_hex']) + entry['extension'].encode('ascii') == key]
    assert matched == [4]
    # Сверка сохранённого полного перехода, дисковые функции и каталог в этих профилях не подменялись.
    boot_bytes = (reports / 'BootBankFileReadsVerification.json').read_bytes()
    boot = json.loads(boot_bytes)
    assert boot['passed'] and boot['disk_sha256'] == sha256(disk).hexdigest()
    assert boot['basic_interpreter_executed']
    rom_paths = {
        'basic_rom_sha256': 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom',
        'dos_rom_sha256': 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'}
    for field, path in rom_paths.items():
        assert boot[field] == sha256((ROOT / path).read_bytes()).hexdigest(), field
    assert len(boot['intro_transitions']) == 2
    basic = entries[3]
    assert not basic['deleted'] and basic['name'] == 'AWAKEN' and basic['extension'] == 'B'
    for entry in (basic, entries[4]):
        header = disk[16 * entry['slot']:16 * entry['slot'] + 16]
        assert bytes.fromhex(entry['raw_name_hex']) == header[:8]
        assert entry['extension'].encode('ascii') == header[8:9]
        assert entry['length'] == int.from_bytes(header[11:13], 'little')
        assert entry['sector_count'] == header[13]
        assert entry['offset'] == (16 * header[15] + header[14]) * 256
        assert entry['allocated_length'] == 256 * header[13]
    assert basic['sector_count'] == 45
    next_sector = basic['offset'] // 256 + 1
    next_track, next_in_track = divmod(next_sector, 16)
    next_word = next_track * 256 + next_in_track
    for profile in boot['intro_transitions']:
        prefix = profile['basic_run']
        assert not profile['trdos_calls_substituted'] and not prefix['catalogue_header_supplied']
        assert prefix['editor_command_parsing_executed'] and prefix['actual_basic_usr_entry'] == 0x5D41
        assert prefix['logical_basic_bytes'] == basic['length'] == 119
        assert prefix['next_intro_sector_word'] == next_word
        assert prefix['first_sector'] == [basic['first_track'], basic['first_sector'] + 1]
        assert profile['intro_sectors'] == 44 and profile['station_sectors'] == 192
        assert profile['station_boot_reached'] == 0x6300
    # Отдельный профиль последовательности секторов имел подготовленный каталоговый заголовок, это не скрывается.
    sequence = boot['intro_station_sector_read']
    assert sequence['catalogue_header_supplied']
    station = entries[4]
    first_station = station['offset'] // 256
    expected = [[sector // 16, sector % 16 + 1] for sector in range(first_station, first_station + 192)]
    assert sequence['data_reads'] == expected
    assert sequence['station_sectors_written_to_ram'] == 160 and sequence['sectors_addressed_to_rom'] == 32
    # Четыре сохранённых заголовка и их физические выделения читаются из самого TRD.
    archived = []
    for slot in range(44, 48):
        header = disk[16 * slot:16 * slot + 16]
        assert len(header) == 16 and header[0] == 0 and header[14] < 16 and header[13] > 0
        start = (16 * header[15] + header[14]) * 256
        stop = start + header[13] * 256
        assert start < stop <= len(disk)
        assert int.from_bytes(header[11:13], 'little') <= stop - start
        archived.append(dict(slot=slot, raw_header_hex=header.hex(), start=start, end_exclusive=stop))
    assert all(a['end_exclusive'] == b['start'] for a, b in zip(archived, archived[1:]))
    assert archived[0]['start'] == 0x87300
    cases = []
    for phase, pc, start, count in (('Basic', 0x5D56, next_sector * 256, 44),
                                    ('Intro', 0x6612, station['offset'], 192)):
        stop = start + 256 * count
        overlaps = [entry['slot'] for entry in archived
                    if max(start, entry['start']) < min(stop, entry['end_exclusive'])]
        assert not overlaps
        touched = []
        for entry in entries.values():
            size = min(stop, entry['offset'] + entry['allocated_length']) - max(start, entry['offset'])
            if size > 0:
                assert size % 256 == 0
                touched.append(dict(slot=entry['slot'], sectors=size // 256))
        cases.append(dict(phase=phase, PC=pc, start=start, end_exclusive=stop,
                          sectors=count, catalog_allocations_touched=touched,
                          archived_slots_overlapped=overlaps))
    assert cases[0]['end_exclusive'] == station['offset']
    assert cases[1]['catalog_allocations_touched'] == [dict(slot=4, sectors=160),
        dict(slot=5, sectors=16), dict(slot=6, sectors=16)]
    return dict(cases=cases, archived_allocations=archived,
                retained_boot_report_sha256=sha256(boot_bytes).hexdigest(),
                retained_full_intro_transitions=2, retained_full_transition_TRDOS_calls_substituted=False,
                retained_sector_sequence_profile_catalog_header_prepared=True,
                retained_boot_report_records_producer_hash=False,
                retained_ROM_hashes={field: boot[field] for field in rom_paths},
                ROM_profiles_reexecuted=False, source_station_key_hex=key.hex(),
                original_catalog_successful_search_and_descriptor_integrity_required=True,
                all_other_reads_or_global_archive_nonuse_proved=False)


def inspect_catalog_sector_ranges(disk, entries, flow, reports, archived):
    """Таблица фоновых потоков и все успешные исходные имена слотных операций."""
    code = {group['name']: {row['address']: row for row in group['instructions']} for group in flow}
    source_map_bytes = (reports / 'SourceMap.json').read_bytes()
    source_map = json.loads(source_map_bytes)

    def data(row):
        start = entries[row['slot']]['offset'] + row['offset']
        return disk[start:start + row['length']]

    keys = next(row for row in source_map if row['path'] == 'Source/StationBoot/Data/FileKeys.asm')
    sizes = next(row for row in source_map if row['path'] == 'Source/StationBoot/Data/BackdropSizes.asm')
    assert (keys['slot'], keys['origin'], keys['length']) == (4, 0x402A, 54)
    assert (sizes['slot'], sizes['origin'], sizes['length']) == (4, 0x4060, 16)
    key = data(keys)[18:27]
    assert key == b'stscr   C'
    matched = [entry for entry in entries.values() if not entry['deleted']
               and bytes.fromhex(entry['raw_name_hex']) + entry['extension'].encode('ascii') == key]
    assert len(matched) == 1 and matched[0]['slot'] == 9
    screen_file = matched[0]
    table = list(data(sizes))
    assert len(table) == 16 and all(0 < value < 256 for value in table)
    assert sum(table) == screen_file['sector_count'] == 239
    assert [code['StationBoot'][pc]['operation'] for pc in (0x4126, 0x4129, 0x412C, 0x412F,
                                                          0x413C, 0x413E, 0x4144, 0x4172)] == [
        'LD HL,#403C', 'LD DE,#5CDD', 'LD BC,#0009', 'LDIR',
        'LD A,R', 'AND #0F', 'LD DE,#4060', 'LD B,(HL)']
    # Сверка всех выходных координат старой CPU-проверки, её чтение диска было подменено.
    selection_bytes = (reports / 'StationBackdropSelectionVerification.json').read_bytes()
    selection = json.loads(selection_bytes)
    assert selection['passed'] and selection['total_cases'] == 256
    assert selection['all_refresh_register_bytes'] and selection['disk_read_substituted']
    assert selection['total_allocated_sectors'] == 239
    screens_bytes = (reports / 'Screens.json').read_bytes()
    screens = sorted((row for row in json.loads(screens_bytes) if row['slot'] == 9), key=lambda row: row['index'])
    assert [row['index'] for row in screens] == list(range(16))

    def bound(start, sectors):
        stop = start + sectors * 256
        overlaps = [row['slot'] for row in archived
                    if max(start, row['start']) < min(stop, row['end_exclusive'])]
        assert not overlaps and start < stop <= len(disk)
        return dict(start=start, end_exclusive=stop, sectors=sectors, archived_slots_overlapped=overlaps)

    backdrops, offset = [], 0
    for index, count in enumerate(table):
        screen = screens[index]
        assert screen['offset'] == offset * 256 and screen['allocated_size'] == count * 256
        assert 0 < screen['packed_size'] <= screen['allocated_size']
        start = screen_file['offset'] + offset * 256
        track, sector = divmod(start // 256, 16)
        assert selection['screen_locations'][str(index)] == dict(start_sector=sector, start_track=track, sectors=count)
        backdrops.append(dict(index=index, file_sector_offset=offset, **bound(start, count)))
        offset += count
    assert offset == 239 and backdrops[-1]['end_exclusive'] == screen_file['offset'] + screen_file['allocated_length']
    # В слове имени SAVE изменяется только пятый байт, тип исходного ключа равен строчной s.
    slot_key = next(row for row in source_map if row['slot'] == 4 and row['origin'] == 0x7530)
    assert slot_key['length'] == 9
    template = data(slot_key)
    assert template == b'SAVE1   s'
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    assert dos[0x1CCD:0x1CE1] == bytes.fromhex('11dd5c3a065d47afbe2003c11809cd1327c12806')
    assert dos[0x2713:0x271B] == bytes.fromhex('1abec0132310f9c9')
    for pc in (0x7448, 0x74BC):
        assert code['Station'][pc]['operation'] == 'LD HL,#7534'
    assert [code['Station'][pc]['operation'] for pc in (0x7465, 0x7469, 0x746B, 0x746D)] == [
        'LD DE,(#5CEB)', 'LD B,#02', 'LD C,#06', 'CALL #3D13']
    assert [code['Station'][pc]['operation'] for pc in (0x74EE, 0x74F2, 0x74F4, 0x74F6)] == [
        'LD DE,(#5CEB)', 'LD B,#02', 'LD C,#05', 'CALL #3D13']
    successful, failed = [], []
    for row_byte in range(256):
        name = template[:4] + bytes(((row_byte + 0x30) & 255,)) + template[5:]
        matches = [entry for entry in entries.values() if not entry['deleted']
                   and bytes.fromhex(entry['raw_name_hex']) + entry['extension'].encode('ascii') == name]
        if not matches:
            failed.append(row_byte)
            continue
        assert len(matches) == 1
        entry = matches[0]
        assert entry['sector_count'] == 2
        successful.append(dict(row_byte=row_byte, key_hex=name.hex(), slot=entry['slot'],
                               **bound(entry['offset'], 2)))
    assert {row['row_byte']: row['slot'] for row in successful} == {0: 16, 1: 11, 2: 12, 3: 13, 4: 14, 5: 15}
    assert len(failed) == 250
    return dict(source_map_sha256=sha256(source_map_bytes).hexdigest(),
                Screens_sha256=sha256(screens_bytes).hexdigest(),
                backdrop_read_PC=0x4178, backdrop_file_slot=9, backdrop_key_hex=key.hex(),
                sector_count_table=table, backdrop_ranges=backdrops,
                retained_selection_report_sha256=sha256(selection_bytes).hexdigest(),
                retained_selection_CPU_cases=256, retained_selection_disk_read_substituted=True,
                retained_selection_producer_hash_recorded=False, CPU_profiles_reexecuted=False,
                byte_prefix_sums_do_not_wrap=True,
                original_bootstrap_relocation_and_table_integrity_required=True,
                save_read_PC=0x74F6, save_write_PC=0x746D, save_template_hex=template.hex(),
                row_byte_values_checked=256, successful_slot_ranges=successful,
                failed_lookup_row_bytes=failed, failed_lookup_sector_ranges_proved=False,
                nine_byte_search_and_original_key_template_shape_required=True,
                original_ROM_literal_byte_compare_checked=True,
                successful_catalog_descriptors_not_mutated_required=True,
                arbitrary_disk_mutation_or_global_archive_nonuse_proved=False)


def inspect_failed_slot_ranges(disk, flow, reports, archived):
    """Первое провальное обращение слота с C=FF и исходной нулевой записью 255."""
    code = {group['name']: {row['address']: row for row in group['instructions']} for group in flow}
    for pcs in ((0x7459, 0x745C, 0x745D, 0x745F), (0x74E2, 0x74E5, 0x74E6, 0x74E8)):
        assert [code['Station'][pc]['operation'] for pc in pcs] == [
            'CALL #3D13', 'LD A,C', 'LD C,#08', 'CALL #3D13']
    descriptor_offset = 255 * 16
    descriptor = disk[descriptor_offset:descriptor_offset + 16]
    assert descriptor == bytes(16)
    # Сверка сохранённых фактических аргументов ROM, другой профиль с удалением SAVE2 не выдаётся за исходный каталог.
    evidence_bytes = (reports / 'SaveSlotDosRomVerification.json').read_bytes()
    evidence = json.loads(evidence_bytes)
    assert evidence['passed'] and evidence['original_disk_sha256'] == sha256(disk).hexdigest()
    assert evidence['real_dos_entry'] and evidence['controller_model']
    assert evidence['writes_in_memory_only'] and evidence['original_files_unchanged']
    for field, path in (
        ('dos_rom_sha256', 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'),
        ('basic_rom_sha256', 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom')):
        assert evidence[field] == sha256((ROOT / path).read_bytes()).hexdigest()
    profiles = [row for row in evidence['missing_file_profiles']
                if row['row'] == 255 and row['deleted_slot'] is None]
    assert len(profiles) == 1
    transfers = profiles[0]['transfers']
    assert {row['command'] for row in transfers} == {5, 6} and len(transfers) == 2
    for row in transfers:
        assert row['descriptor_index'] == 255
        assert row['transfer_request'] == dict(track=0, sector=0, count=2,
                                               buffer=0x983B, descriptor=descriptor.hex())
        assert row['actual_sectors'] == [[0, 1], [0, 2]]
    start, stop = 0, 512
    overlaps = [row['slot'] for row in archived
                if max(start, row['start']) < min(stop, row['end_exclusive'])]
    assert not overlaps
    return dict(
        retained_report_sha256=sha256(evidence_bytes).hexdigest(),
        retained_report_producer_hash_recorded=False, CPU_profiles_reexecuted=False,
        qualified_original_disk_failed_row_byte=255,
        qualified_FindFile_return_C=255, info_function_receives_A_255=True,
        original_descriptor_255_disk_offset=descriptor_offset,
        original_descriptor_255_hex=descriptor.hex(),
        first_failure_range=dict(start=start, end_exclusive=stop, sectors=2,
                                 archived_data_slots_overlapped=overlaps),
        read_call_PC=0x74F6, write_call_PC=0x746D, state_buffer=0x983B,
        failed_read_replaces_state_with_catalog_prefix=True,
        failed_save_can_replace_original_catalog_prefix=True,
        original_catalog_header_slots_covered=list(range(32)),
        original_catalog_preservation_after_failed_save_proved=False,
        all_250_failed_name_rows_CPU_tested=False,
        zero_descriptor_255_and_C_FF_path_required=True,
        descriptor_or_catalog_mutations_after_first_failure_not_covered=True,
        whole_disk_IO_or_global_archive_nonuse_proved=False)


def inspect_loadfile_keys(disk, entries, flow, functions, sites, reports):
    """Исходные ключи и A для всех прямых входов LoadFile и четырёх входов общего загрузчика."""
    source_map_bytes = (reports / 'SourceMap.json').read_bytes()
    source_map = json.loads(source_map_bytes)
    by_phase = {group['name']: group['instructions'] for group in flow}

    def key_at(slot, address):
        candidates = [row for row in source_map if row['slot'] == slot and row['kind'] == 'typed_data'
                      and row['origin'] is not None and row['origin'] <= address
                      and address + 9 <= row['origin'] + row['length']]
        assert len(candidates) == 1, (slot, address, candidates)
        row = candidates[0]
        offset = entries[slot]['offset'] + row['offset'] + address - row['origin']
        key = disk[offset:offset + 9]
        matches = [entry for entry in entries.values() if not entry['deleted']
                   and bytes.fromhex(entry['raw_name_hex']) + entry['extension'].encode('ascii') == key]
        assert len(matches) == 1
        entry = matches[0]
        return dict(key_hex=key.hex(), key_ascii=key.decode('ascii'), key_address=address,
                    key_source=row['path'], key_disk_offset=offset,
                    matched_catalog_slot=entry['slot'], matched_catalog_name=entry['name'],
                    matched_catalog_type=entry['extension'])

    def before(phase, slot, pc):
        rows = by_phase[phase]
        call = next(row for row in rows if row['slot'] == slot and row['address'] == pc)
        owners = [row for row in functions if row['region'] == phase and row['slot'] == slot
                  and row['offset'] <= call['offset'] < row['end_offset']]
        assert len(owners) == 1
        owner = owners[0]
        return [row for row in rows if row['slot'] == slot and owner['offset'] <= row['offset'] < call['offset']]

    def last_key_event(rows, allow_info):
        events = []
        for index, row in enumerate(rows):
            if row['operation'] == 'LDIR' and index >= 3:
                setup = [item['operation'] for item in rows[index - 3:index]]
                match = re.fullmatch(r'LD HL,#([0-9A-F]{4})', setup[0])
                if match and setup[1:] == ['LD DE,#5CDD', 'LD BC,#0009']:
                    events.append((index, int(match[1], 16), 'literal_nine_byte_copy'))
            elif allow_info and row['operation'] == 'CALL #42AB':
                match = re.fullmatch(r'LD HL,#([0-9A-F]{4})', rows[index - 1]['operation'])
                assert match
                events.append((index, int(match[1], 16), 'successful_GetFileLocation_descriptor'))
        assert events
        return events[-1]

    direct, shared = [], []
    loads = [row for row in sites if row.get('service') == 14]
    for site in loads:
        if site['phase'] == 'ActionBoot' and site['PC'] == 0x42CD:
            shared.append(site)
            continue
        rows = before(site['phase'], site['slot'], site['PC'])
        index, address, origin = last_key_event(rows, False)
        suffix = rows[index + 1:]
        setters = []
        for row in suffix:
            op = row['operation']
            if op in ('LD A,#03', 'XOR A'):
                setters.append(3 if op == 'LD A,#03' else 0)
            else:
                assert re.fullmatch(r'LD HL,#[0-9A-F]{4}|PUSH HL|LD C,#0E|'
                                    r'LD \(#5CF9\),A|LD DE,#[0-9A-F]{4}|PUSH DE', op), (site, op)
        assert len(setters) == 1
        mode = setters[0]
        if mode == 0:
            assert any(row['operation'] == 'LD (#5CF9),A' for row in suffix)
        direct.append(dict(phase=site['phase'], PC=site['PC'], A=mode,
                           descriptor_origin=origin, descriptor_copy_PC=rows[index]['address'],
                           suffix_has_no_child_call_or_descriptor_write=True,
                           **key_at(site['slot'], address)))
    assert len(direct) == 12 and len(shared) == 1
    boot_code = {row['address']: row for row in by_phase['ActionBoot']}
    assert [boot_code[pc]['operation'] for pc in (0x42C6, 0x42C9, 0x42CB, 0x42CD)] == [
        'LD HL,#C000', 'LD A,#03', 'LD C,#0E', 'JP #3D13']
    info = [row for row in by_phase['ActionBoot'] if 0x42AB <= row['address'] < 0x42C6]
    assert [row['operation'] for row in info] == [
        'LD DE,#5CDD', 'LD BC,#0009', 'LDIR', 'LD C,#0A', 'CALL #3D13',
        'LD A,C', 'LD C,#08', 'CALL #3D13', 'LD HL,(#5CEB)', 'INC L', 'LD A,(#5CEA)', 'RET']
    helper_contexts = []
    helper_transfer = re.compile(r'(?:CALL|JP|JR) (?:(?:NZ|Z|NC|C|PO|PE|P|M),)?#(42C6|42C9)$')
    for group in flow:
        for call in group['instructions']:
            match = helper_transfer.fullmatch(call['operation'])
            if not match:
                continue
            assert group['name'] == 'ActionBoot'
            rows = before(group['name'], call['slot'], call['address'])
            index, address, origin = last_key_event(rows, True)
            for row in rows[index + 1:]:
                op = row['operation']
                assert op in ('LD (#5E20),HL', 'LD (#5E23),A', 'LD HL,#DADE'), (call, op)
            helper_contexts.append(dict(
                phase='ActionBoot', PC=0x42CD, helper_call_PC=call['address'],
                helper_entry=int(match[1], 16), A=3, descriptor_origin=origin,
                successful_GetFileLocation_required=origin.startswith('successful_'),
                sequential_LoadFileToBank_entry_checked=True,
                **key_at(call['slot'], address)))
    assert [row['helper_call_PC'] for row in helper_contexts] == [0x4242, 0x426D, 0x4279, 0x428C]
    contexts = direct + helper_contexts
    assert len(contexts) == 16 and len({(row['phase'], row['PC']) for row in contexts}) == 13
    keys = sorted({row['key_hex'] for row in contexts})
    assert len(keys) == 14
    return dict(
        source_map_sha256=sha256(source_map_bytes).hexdigest(),
        direct_local_key_sites=direct, shared_loader_contexts=helper_contexts,
        qualified_LoadFile_sites=13, original_name_contexts=16, distinct_original_keys=14,
        original_key_hex_values=keys, original_key_data_and_catalog_names_matched=True,
        input_A_values=[0, 3], other_DOS_register_arguments_proved=False,
        original_key_copies_and_successful_catalog_information_required=True,
        original_key_data_and_descriptor_integrity_required=True,
        registered_direct_shared_helper_callers_exhausted=True,
        indirect_or_generated_shared_helper_callers_exhausted=False,
        LoadFile_actual_sector_reads_or_lookahead_bounded=False,
        full_game_path_reachability_or_global_archive_nonuse_proved=False)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    # Проверка полей всех используемых каталоговых записей по их исходным 16 байтам.
    for entry in entries.values():
        header = disk[16 * entry['slot']:16 * entry['slot'] + 16]
        assert bytes.fromhex(entry['raw_name_hex']) == header[:8]
        assert entry['extension'].encode('ascii') == header[8:9]
        assert entry['parameter'] == int.from_bytes(header[9:11], 'little')
        assert entry['length'] == int.from_bytes(header[11:13], 'little')
        assert entry['deleted'] == (header[0] == 1)
        assert entry['sector_count'] == header[13] and header[13] > 0 and header[14] < 16
        assert entry['first_sector'] == header[14] and entry['first_track'] == header[15]
        assert entry['offset'] == (header[15] * 16 + header[14]) * 256
        assert entry['allocated_length'] == header[13] * 256
        assert entry['offset'] + entry['allocated_length'] <= len(disk)
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    function_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(function_bytes)
    constants_path = ROOT / 'Includes/Const/Include.inc'
    constants_bytes = constants_path.read_bytes()
    trdos = constants_bytes.decode('utf-8').split('module TrDos', 1)[1].split('endmodule', 1)[0]
    constants = {name: int(value, 16) for name, value in re.findall(
        r'^\s*(\w+)\s+equ\s+#([0-9A-F]+)', trdos, re.MULTILINE)}
    assert constants['Dispatch'] == 0x3D13
    assert all(constants[name] == code for code, name in SERVICE_NAMES.items())
    calls, checked = [], Counter()
    transfer = re.compile(r'(?:CALL|JP|JR) (?:(?:NZ|Z|NC|C|PO|PE|P|M),)?#(3D[0-9A-F]{2})$')

    flow = json.loads(flow_bytes)
    for group in flow:
        instructions = group['instructions']
        owners = [row for row in functions if row['region'] == group['name']]
        for ordinal, row in enumerate(instructions):
            # Проверка каждой зарегистрированной инструкции, поиск не ограничивается удобными известными загрузчиками.
            raw = bytes.fromhex(row['hex'])
            entry = entries[row['slot']]
            assert 0 <= row['offset'] <= entry['allocated_length'] - len(raw)
            start = entry['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            checked[group['name']] += 1
            match = transfer.fullmatch(row['operation'])
            if not match:
                continue
            found = [owner for owner in owners if owner['slot'] == row['slot']
                     and owner['offset'] <= row['offset'] < owner['end_offset']]
            assert len(found) == 1
            owner = found[0]
            source_path = ROOT / owner['path']
            assert not Path(owner['path']).is_absolute()
            assert source_path.resolve().is_relative_to(ROOT) and source_path.is_file()
            target = int(match[1], 16)
            site = dict(phase=group['name'], PC=row['address'], target=target,
                        operation=row['operation'], original_hex=row['hex'],
                        slot=row['slot'], file_offset=row['offset'],
                        function=owner['name'], source=owner['path'])
            if target == 0x3D13:
                # В этих исходных подготовках между LD C,n и входом допустимы только команды, сохраняющие C.
                suffix, following = [], row
                for previous in reversed(instructions[max(0, ordinal - 3):ordinal]):
                    assert previous['slot'] == row['slot']
                    assert owner['offset'] <= previous['offset'] < owner['end_offset']
                    assert previous['address'] + len(bytes.fromhex(previous['hex'])) == following['address']
                    setter = re.fullmatch(r'LD C,#([0-9A-F]{2})', previous['operation'])
                    if setter:
                        service = int(setter[1], 16)
                        assert service in SERVICE_NAMES
                        site.update(service=service, service_name='TrDos.' + SERVICE_NAMES[service],
                                    service_set_PC=previous['address'],
                                    intervening_C_preserving_operations=list(reversed(suffix)))
                        break
                    assert re.fullmatch(r'LD A,#[0-9A-F]{2}|LD DE,#[0-9A-F]{4}|PUSH DE', previous['operation'])
                    suffix.append(previous['operation'])
                    following = previous
                else:
                    raise AssertionError(('unresolved C before TR-DOS entry', site))
                site['original_C_setter_path_required'] = True
            else:
                assert target == 0x3D2F and group['name'] == 'Controls' and row['address'] == 0x5ED8
                assert owner['name'] == 'CallLegacyDosRom'
                site.update(service=None, service_name=None,
                            legacy_internal_ROM_gateway=True, caller_argument_domain_proved=False)
            calls.append(site)

    assert sum(checked.values()) == 50957 and len(calls) == 29
    counts = Counter(row['service_name'] for row in calls if row['target'] == 0x3D13)
    assert counts == {'TrDos.ReadSectors': 4, 'TrDos.WriteSectors': 1,
                      'TrDos.ReadCatalog': 5, 'TrDos.FindFile': 5, 'TrDos.LoadFile': 13}
    reads = [row for row in calls if row.get('service') == 5]
    assert [(row['phase'], row['PC']) for row in reads] == [
        ('Basic', 0x5D56), ('Intro', 0x6612), ('StationBoot', 0x4178), ('Station', 0x74F6)]
    early_ranges = inspect_early_sector_ranges(disk, entries, flow, reports)
    catalog_ranges = inspect_catalog_sector_ranges(disk, entries, flow, reports, early_ranges['archived_allocations'])
    failed_ranges = inspect_failed_slot_ranges(disk, flow, reports, early_ranges['archived_allocations'])
    loadfile_keys = inspect_loadfile_keys(disk, entries, flow, functions, calls, reports)
    result = dict(
        passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(function_bytes).hexdigest(), constants_sha256=sha256(constants_bytes).hexdigest(),
        original_instructions_checked=sum(checked.values()), checked_by_phase=dict(checked),
        direct_TRDOS_page_entries=29, dispatcher_entries=28, legacy_gateways=1,
        dispatcher_services=dict(counts), sites=calls, direct_sector_read_sites=reads,
        early_direct_sector_ranges=early_ranges,
        catalog_based_direct_sector_ranges=catalog_ranges,
        first_failed_slot_sector_range=failed_ranges,
        LoadFile_key_and_mode_origins=loadfile_keys,
        original_catalog_records_verified=len(entries),
        all_four_registered_direct_ReadSectors_sites_conditionally_bounded=True,
        successful_original_catalog_read_range_sites_without_bound=[],
        service_numbers_proved_on_original_local_setter_paths=True,
        source_catalog_or_ROM_sector_ranges_proved=False,
        all_BC_DE_HL_B_register_arguments_proved=False,
        BASIC_interpreter_tokens_ROM_instructions_and_indirect_entries_included=False,
        archive_ENGINE_code_included_in_this_census=False,
        assumptions=['Каждый номер функции получен через проверенный исходный LD C,n',
                     'Между присваиванием и входом C не меняется прерыванием либо внешним кодом'],
        archive_sectors_unread_or_archive_code_globally_unused_proved=False,
        whole_disk_IO_graph_complete=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'TrDosCallSitesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('TR-DOS: successful reads and first C=FF slot failure bounded; later catalog mutation and other load paths remain open.')
    return result


if __name__ == '__main__':
    inspect()
