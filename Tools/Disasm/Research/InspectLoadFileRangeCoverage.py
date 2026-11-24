"""Покрытие зарегистрированных контекстов LoadFile двумя отдельными ROM-проверками.

Документация: ../../../Docs/ArchiveMenuHandoff.md#покрытие-зарегистрированных-загрузок-loadfile
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
RESEARCH = ROOT / 'Tools/Disasm/Research'


def verify_profile(profile, mode, entry):
    """Сверка фактической последовательности секторов и обоих физических концов диапазона."""
    first = entry['offset'] // 256
    count = entry['sector_count'] if mode == 3 else entry['length'] // 256 + 1
    expected = [[index // 16, index % 16 + 1] for index in range(first, first + count)]
    actual = profile['data_reads'] if mode == 3 else [row[0] for row in profile['data_reads']]
    assert actual == expected
    assert profile['disk_start'] == first * 256
    assert profile['disk_end_exclusive'] == (first + count) * 256
    assert profile['archive_allocation_intersection'] is False
    assert profile['logical_bytes' if mode == 3 else 'logical_length'] == entry['length']
    if mode == 0:
        full, remainder = divmod(entry['length'], 256)
        assert profile['extra_sector_after_allocation'] == (remainder == 0)
        assert profile['full_sectors_to_destination'] == full
        assert profile['final_sector_bytes_copied_from_scratch'] == remainder
        assert profile['scratch_sector_256_original_byte_writes_verified']
        assert profile['initial_SP'] == profile['final_SP']


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk_hash = sha256(disk).hexdigest()
    assert disk_hash == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    inventory_bytes = (REPORTS / 'TrDosCallSitesInspection.json').read_bytes()
    inventory = json.loads(inventory_bytes)
    assert inventory['passed'] and inventory['original_disk_sha256'] == disk_hash
    assert inventory['producer_sha256'] == sha256((RESEARCH / 'InspectTrDosCallSites.py').read_bytes()).hexdigest()
    for name, field in [('ControlFlow.json', 'control_flow_sha256'), ('Functions.json', 'functions_sha256')]:
        assert sha256((REPORTS / name).read_bytes()).hexdigest() == inventory[field]
    assert sha256((ROOT / 'Includes/Const/Include.inc').read_bytes()).hexdigest() == inventory['constants_sha256']
    keys = inventory['LoadFile_key_and_mode_origins']
    assert sha256((REPORTS / 'SourceMap.json').read_bytes()).hexdigest() == keys['source_map_sha256']
    contexts = keys['direct_local_key_sites'] + keys['shared_loader_contexts']
    expected = {(row['phase'], row.get('helper_call_PC', row['PC']), row['matched_catalog_slot']): row
                for row in contexts}
    assert len(expected) == len(contexts) == 16
    evidence, covered, summaries = {}, Counter(), []
    for mode in (0, 3):
        stem = f'LoadFileMode{mode}RangesVerification'
        raw = (REPORTS / (stem + '.json')).read_bytes()
        report = json.loads(raw)
        assert report['passed'] and report['original_disk_sha256'] == disk_hash
        assert report['inventory_sha256'] == sha256(inventory_bytes).hexdigest()
        producer = RESEARCH / f'CheckLoadFileMode{mode}Ranges.py'
        assert report['producer_sha256'] == sha256(producer.read_bytes()).hexdigest()
        assert not report['disk_calls_substituted'] and not report['assembly_executed'] and not report['native_execution']
        if mode == 3:
            assert report['loader_harness_sha256'] == sha256((RESEARCH / 'CheckBootBankFileReads.py').read_bytes()).hexdigest()
            rom_hashes = [report['basic_rom_sha256'], report['dos_rom_sha256']]
        else:
            assert report['control_flow_sha256'] == inventory['control_flow_sha256']
            for name, digest in report['imported_harness_sha256'].items():
                assert sha256((RESEARCH / name).read_bytes()).hexdigest() == digest
            rom_hashes = report['ROM_sha256']
        paths = ['vendor/skoolkit-10.1/skoolkit/resources/128-1.rom', 'Runtime/Unreal/rom/trdos504t.rom']
        assert [sha256((RESEARCH / path).read_bytes()).hexdigest() for path in paths] == rom_hashes
        seen = set()
        for profile in report['profiles']:
            pc = profile['call_context_PC' if mode == 3 else 'call_PC']
            key = (profile['phase'], pc, profile['slot'])
            assert key in expected and expected[key]['A'] == mode
            entry = entries[profile['slot']]
            header = disk[entry['slot'] * 16:(entry['slot'] + 1) * 16]
            assert header[:9] == bytes.fromhex(expected[key]['key_hex'])
            assert int.from_bytes(header[11:13], 'little') == entry['length']
            assert header[13] == entry['sector_count']
            assert (header[15] * 16 + header[14]) * 256 == entry['offset']
            verify_profile(profile, mode, entry)
            identity = (key, profile['initial_cylinder'])
            assert profile['initial_cylinder'] in (0, entry['first_track'] // 2)
            assert identity not in seen
            seen.add(identity)
            covered[key] += 1
            assert profile['disk_end_exclusive'] <= 0x87300
            if profile['initial_cylinder'] == 0:
                summaries.append(dict(phase=key[0], context_PC=pc, slot=key[2], mode=mode,
                    disk_start=profile['disk_start'], disk_end_exclusive=profile['disk_end_exclusive'],
                    extra_sector_after_allocation=mode == 0 and entry['length'] % 256 == 0))
        assert len(seen) == (22 if mode == 3 else 10)
        evidence[stem] = sha256(raw).hexdigest()
    assert set(covered) == set(expected) and set(covered.values()) == {2}
    assert len(summaries) == 16
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=disk_hash, inventory_sha256=sha256(inventory_bytes).hexdigest(),
        ROM_report_sha256=evidence, contexts=summaries,
        registered_physical_LoadFile_entries=13, registered_key_contexts=16,
        retained_CPU_profiles=32, missing_registered_contexts=[],
        registered_original_catalog_LoadFile_ranges_conditionally_bounded=True,
        all_recursive_import_dependencies_versioned=False,
        indirect_generated_calls_and_legacy_gateway_covered=False,
        altered_catalog_and_all_game_states_covered=False,
        global_archive_nonuse_proved=False,
        CPU_profiles_reexecuted=False, assembly_executed=False, native_execution=False)
    (REPORTS / 'LoadFileRangeCoverageInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('LoadFile: 13 физических входов, 16 контекстов, 32 сохранённых ROM-профиля, пропусков нет.')
    return result


if __name__ == '__main__':
    inspect()
