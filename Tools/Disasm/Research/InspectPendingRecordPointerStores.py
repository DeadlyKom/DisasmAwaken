"""Пересечения условных неиндексных записей с физическим словом PendingRecord.

Документация: ../../../Docs/ActionRecordLinkEvent.md#косвенные-неиндексные-записи-в-слово-указателя
"""
from hashlib import sha256
import json
from pathlib import Path

from StationLegacyReturnPublication import inspect_delta

ROOT = Path(__file__).resolve().parents[3]
TARGETS = {0x635C, 0x635D, 0xE35C, 0xE35D}


def intersection(domain):
    if 'addresses' in domain:
        return sorted(TARGETS.intersection(domain['addresses']))
    if 'address' in domain:
        return sorted(TARGETS.intersection([domain['address']]))
    for key in ('range_end_exclusive', 'virtual_range_end_exclusive'):
        if key in domain:
            first, end = domain[key]
            return sorted(a for a in TARGETS if first <= a < end)
    if 'addresses_modulo_64' in domain:
        return sorted(a for a in TARGETS if a % 64 in domain['addresses_modulo_64'])
    raise AssertionError(('unknown domain representation', sorted(domain)))


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    parent_path = reports/'ActionPointerStoresInspection.json'
    original_parent = parent_path.read_bytes()
    parent = json.loads(original_parent)
    delta = inspect_delta()
    assert parent['passed'] and delta['previous_full_registries_reconstructed_byte_identically']
    assert parent['control_flow_sha256'] == delta['previous_control_flow_sha256']
    assert parent['original_disk_sha256'] == delta['original_disk_sha256']
    assert parent['source_script_sha256'] == sha256(
        (Path(__file__).parent/'InspectActionPointerStores.py').read_bytes()).hexdigest()
    for name, expected in parent['helper_source_sha256'].items():
        assert sha256((Path(__file__).parent/name).read_bytes()).hexdigest() == expected
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    current = {(g['name'], r['address']): r for g in flow for r in g['instructions']}
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == parent['original_disk_sha256']
    entries = {e['slot']: e for e in manifest['entries']}
    rows, unqualified = [], []
    for site in parent['sites']:
        instruction = current[site['region'], site['PC']]
        raw = bytes.fromhex(instruction['hex'])
        assert raw == bytes.fromhex(site['original_hex'])
        assert instruction['operation'] == site['operation']
        offset = entries[instruction['slot']]['offset'] + instruction['offset']
        assert disk[offset:offset+len(raw)] == raw
        row = dict(region=site['region'], PC=site['PC'], operation=site['operation'],
                   source=site['source'])
        domain = site.get('conditional_destination_domain')
        if domain is None:
            unqualified.append(row)
            continue
        row.update(conditional_destination_domain=domain,
                   potentially_touched_numeric_addresses=intersection(domain))
        assert not row['potentially_touched_numeric_addresses']
        rows.append(row)
    assert len(rows) == 150 and len(unqualified) == 1
    assert unqualified[0]['region'] == 'Action' and unqualified[0]['PC'] == 0xD1C0
    # Проверка чувствительности сравнения к каждому физическому байту и его псевдониму.
    assert all(intersection({'addresses': [a]}) == [a] for a in TARGETS)
    assert parent_path.read_bytes() == original_parent
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=parent['original_disk_sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        historical_parent_report_sha256=sha256(original_parent).hexdigest(),
        parent_producer_sha256=parent['source_script_sha256'],
        old_control_flow_reconstructed_byte_identically=True,
        original_scalar_store_sites_physically_rechecked=151,
        fixed_physical_bank=5, bank_offset=0x235C,
        fixed_numeric_addresses=[0x635C, 0x635D],
        upper_window_aliases_only_if_bank5_selected=[0xE35C, 0xE35D],
        conservative_unknown_page_aliases_checked=True,
        conditionally_disjoint_sites=rows, unqualified_sites=unqualified,
        inherited_parent_entry_input_and_original_opcode_conditions_required=True,
        inherited_parent_CPU_certificates_reexecuted=False,
        indexed_block_stack_absolute_generated_and_modified_opcode_writes_covered=False,
        all_PendingRecord_writers_or_lifetime_preservation_proved=False,
        historical_parent_report_preserved=True, CPU_execution=False,
        assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/PendingRecordPointerStoresInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, disjoint=len(result['conditionally_disjoint_sites']),
                         unqualified=len(result['unqualified_sites']))))
