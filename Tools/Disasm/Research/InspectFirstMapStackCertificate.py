"""Достигнутый входной SP первой карты и условные символьные области стека.

Документация: ../../../Docs/MapMarkerSprites.md#стек-первого-достигнутого-вызова-карты
"""
from hashlib import sha256
import json
from pathlib import Path

from MarkerSpriteTables import RESOURCES

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    origin_bytes = (reports / 'StationMapStackOriginVerification.json').read_bytes()
    domain_bytes = (reports / 'MapStackReadDomainsInspection.json').read_bytes()
    inventory_bytes = (reports / 'MapImplicitReadFrontierInspection.json').read_bytes()
    origin, domains, inventory = map(json.loads, (origin_bytes, domain_bytes, inventory_bytes))
    assert origin['passed'] and domains['passed'] and inventory['passed']
    disk_hash = sha256((ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest()
    assert origin['original_disk_sha256'] == domains['original_disk_sha256'] == inventory['original_disk_sha256'] == disk_hash
    for field, filename in (('control_flow_sha256', 'ControlFlow.json'), ('functions_sha256', 'Functions.json')):
        assert domains[field] == inventory[field] == sha256((reports / filename).read_bytes()).hexdigest()
    for name, digest in domains['helper_sha256'].items():
        assert digest == sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
    for relative, digest in domains['callee_contract_source_sha256'].items():
        assert digest == sha256((ROOT / relative).read_bytes()).hexdigest()
    for report, key, relative in (
            (origin, 'producer_sha256', 'Tools/Disasm/Research/CheckStationMapStackOrigin.py'),
            (origin, 'loader_harness_sha256', 'Tools/Disasm/Research/CheckBootBankFileReads.py'),
            (origin, 'line_oracle_sha256', 'Tools/Disasm/Research/CheckMapLine.py'),
            (origin, 'symbols_sha256', 'Tools/Disasm/Reports/Symbols.json'),
            (origin, 'basic_rom_sha256', 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom'),
            (origin, 'trdos_rom_sha256', 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'),
            (domains, 'producer_sha256', 'Tools/Disasm/Research/InspectMapStackReadDomains.py'),
            (inventory, 'producer_sha256', 'Tools/Disasm/Research/InspectMapImplicitReadFrontier.py')):
        assert report[key] == sha256((ROOT / relative).read_bytes()).hexdigest(), relative
    assert origin['input_ports_only_changed'] and origin['SP_or_callback_or_map_items_not_assigned_by_observer']
    assert not origin['trdos_calls_substituted'] and not origin['native_execution']
    entries = [row for row in origin['observed_entries'] if row['name'] == 'DrawMapScene']
    assert len(entries) == 1
    entry = entries[0]
    assert (entry['PC'], entry['SP'], entry['return_address']) == (0xC000, 0x5FF7, 0x6D9B)
    call = origin['observed_scene_CALL_sites']
    assert len(call) == 1 and call[0]['SP'] - 2 == entry['SP']
    # Применение достигнутого SP к профилю всех сохранённых геометрических развилок перед заимствованием стека.
    profile = next(row for row in domains['symbolic_profiles'] if row['root'] == 0xC000 and row['stop'] == 0xC173)
    assert profile['model_scope'] == 'Map' and profile['saved_CPU_SP_at_boundary'] == [True]
    assert not profile['SP_contract_summary_sites']
    stack_reads = {(entry['SP'] + offset) & 65535 for offset in profile['stack_read_byte_offsets']}
    stack_writes = {(entry['SP'] + offset) & 65535 for offset in profile['own_Map_stack_write_byte_offsets']}
    restored = next(row for row in domains['restored_return_profiles'] if row['root'] == 0xC000)
    assert restored['RET'] == 0xC230
    return_reads = {entry['SP'], entry['SP'] + 1}
    tails = {start + 16 * phase + byte for _, start in RESOURCES for phase in range(8) for byte in (14, 15)}
    absolute_code = {address for row in inventory['fixed_absolute_reads']
                     for address in range(row['PC'], row['PC'] + len(bytes.fromhex(row['hex'])))}
    assert not (stack_reads | stack_writes | return_reads).intersection(tails)
    assert not stack_writes.intersection(absolute_code)
    complete = stack_reads | stack_writes | return_reads
    assert [min(complete), max(complete)] == origin['observed_panel_scene_call_envelope'] == [0x5FDF, 0x5FF8]
    borrowed = next(row for row in domains['borrowed_stack_profiles'] if row['start'] == 0xC173)
    assert borrowed['read_interval'] == [0xF1FE, 0xF5FF] and borrowed['all_POP_reads_outside_phase_tails']
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                original_disk_sha256=disk_hash, origin_report_sha256=sha256(origin_bytes).hexdigest(),
                domain_report_sha256=sha256(domain_bytes).hexdigest(), inventory_report_sha256=sha256(inventory_bytes).hexdigest(),
                observed_entry=entry, fixed_stack_byte_envelope=[min(complete), max(complete)],
                fixed_stack_reads=sorted(stack_reads), own_Map_stack_writes=sorted(stack_writes),
                final_RET_reads=sorted(return_reads), sector_POP_read_interval=borrowed['read_interval'],
                first_scene_stack_outside_marker_tails=True, own_stack_writes_outside_absolute_read_code=True,
                symbolic_conditions_return_words_and_restore_operands_remain_required=True,
                retained_original_ROM_CPU_origin_used=True, retained_CPU_reexecuted_by_this_inspector=False,
                other_callers_asynchronous_IRQ_or_global_tail_role_proved=False,
                CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = inspect()
    (ROOT / 'Tools/Disasm/Reports/FirstMapStackCertificateInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, scene_SP=report['observed_entry']['SP'],
                         stack_envelope=report['fixed_stack_byte_envelope'])))
