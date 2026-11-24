"""Фактические чтения LoadFile с A=3 в подготовленных профилях двух загрузчиков.

Документация: ../../../Docs/ArchiveMenuHandoff.md#секторные-границы-loadfile-при-a3
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckBootBankFileReads import ACTION_CALLS, STATION_CALLS, check_profile


ROOT = Path(__file__).resolve().parents[3]


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    inspection_bytes = (reports / 'TrDosCallSitesInspection.json').read_bytes()
    inspection = json.loads(inspection_bytes)
    producer = ROOT / 'Tools/Disasm/Research/InspectTrDosCallSites.py'
    assert inspection['passed'] and inspection['original_disk_sha256'] == manifest['sha256']
    assert inspection['producer_sha256'] == sha256(producer.read_bytes()).hexdigest()
    keys = inspection['LoadFile_key_and_mode_origins']
    contexts = [row for row in keys['direct_local_key_sites'] + keys['shared_loader_contexts']
                if row['A'] == 3]
    # Проверка покрытия всех одиннадцати зарегистрированных контекстов A=3.
    assert len(contexts) == 11
    expected = {(row['phase'], row.get('helper_call_PC', row['PC']),
                 row['matched_catalog_slot']) for row in contexts}
    actual = set()
    basic_path = ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom'
    dos_path = ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'
    basic, dos = basic_path.read_bytes(), dos_path.read_bytes()
    assert sha256(basic).hexdigest() == '8d93c3342321e9d1e51d60afcd7d15f6a7afd978c231b43435a7c0757c60b9a3'
    assert sha256(dos).hexdigest() == 'e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13'
    archived = inspection['early_direct_sector_ranges']['archived_allocations']
    # Архивный блок расположен после всех проверяемых загрузок.
    archive_start = min(row['start'] for row in archived)
    assert archive_start == 0x87300 and len(archived) == 4
    for row in archived:
        header = disk[row['slot'] * 16:(row['slot'] + 1) * 16]
        assert header.hex() == row['raw_header_hex'] and header[0] == 0
        assert row['start'] == (header[15] * 16 + header[14]) * 256
        assert row['end_exclusive'] == row['start'] + header[13] * 256
    profiles = []
    for boot_slot, calls in ((4, STATION_CALLS), (17, ACTION_CALLS)):
        phase = 'StationBoot' if boot_slot == 4 else 'ActionBoot'
        for call in calls:
            slot, start, stop, destination, bank, pushed = call
            matching = [row for row in contexts if row['phase'] == phase
                        and row['matched_catalog_slot'] == slot]
            assert len(matching) == 1
            context = matching[0]
            site = context.get('helper_call_PC', context['PC'])
            assert start <= site < stop
            actual.add((phase, site, slot))
            entry = entries[slot]
            first = entry['offset'] // 256
            # Расчёт независимой ожидаемой последовательности физических секторов.
            expected_sectors = [[index // 16, index % 16 + 1]
                                for index in range(first, first + entry['sector_count'])]
            end = entry['offset'] + entry['allocated_length']
            assert end <= archive_start and entry['allocated_length'] == 256 * len(expected_sectors)
            for cylinder, fill in ((0, 0xA5), (entry['first_track'] // 2, 0x5A)):
                # Выполнение исходной выборки ключа и ROM без подмены дисковых вызовов.
                profile = check_profile(basic, dos, boot_slot, call, cylinder, fill)
                assert [list(row) for row in profile['data_reads']] == expected_sectors
                assert profile['sector_bytes_loaded'] == entry['allocated_length']
                profile.update(phase=phase, call_context_PC=site,
                               disk_start=entry['offset'], disk_end_exclusive=end,
                               archive_allocation_intersection=False)
                profiles.append(profile)
    assert actual == expected and len(profiles) == 22
    harness = ROOT / 'Tools/Disasm/Research/CheckBootBankFileReads.py'
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  original_disk_sha256=manifest['sha256'],
                  inventory_sha256=sha256(inspection_bytes).hexdigest(),
                  loader_harness_sha256=sha256(harness.read_bytes()).hexdigest(),
                  basic_rom_sha256=sha256(basic).hexdigest(), dos_rom_sha256=sha256(dos).hexdigest(),
                  profiles=profiles, registered_A3_contexts=11, CPU_profiles_executed=22,
                  real_ROM_and_modelled_FDC=True, disk_calls_substituted=False,
                  original_catalog_and_prepared_entry_state_required=True,
                  page_selection_and_stack_are_fixtures=True,
                  no_extra_data_sector_reads_in_these_profiles=True,
                  mode_A0_or_modified_catalog_covered=False,
                  all_game_paths_or_interrupt_phases_proved=False,
                  global_archive_nonuse_proved=False,
                  assembly_executed=False, native_execution=False)
    (reports / 'LoadFileMode3RangesVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('LoadFile A=3: 11 контекстов, 22 ROM-профиля, полные секторные последовательности совпали.')
    return result


if __name__ == '__main__':
    check()
