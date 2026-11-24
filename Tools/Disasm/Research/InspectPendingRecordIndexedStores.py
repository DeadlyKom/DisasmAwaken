"""Условная непересекаемость индексных записей с PendingRecord.

Документация: ../../../Docs/ActionRecordLinkEvent.md#индексные-записи-и-выравнивание-базы
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from InspectInterfaceFlagAccessors import memory_store_kind
from StationLegacyReturnPublication import inspect_delta

ROOT = Path(__file__).resolve().parents[3]
PHASES = ('ActionBoot', 'Action', 'Controls', 'ThreeD', 'Voxel')
TARGETS = {0x635C, 0x635D, 0xE35C, 0xE35D}


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    parent_bytes = (reports/'WideTargetIndexedStoresInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    delta = inspect_delta()
    assert parent['passed'] and delta['previous_full_registries_reconstructed_byte_identically']
    assert parent['control_flow_sha256'] in (
        delta['previous_control_flow_sha256'],
        sha256((reports/'ControlFlow.json').read_bytes()).hexdigest())
    assert parent['producer_sha256'] == sha256(
        (Path(__file__).parent/'InspectWideTargetIndexedStores.py').read_bytes()).hexdigest()
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256'] == parent['original_disk_sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    expected = {(s['phase'], s['PC']): s for s in parent['sites']}
    found, checked = {}, Counter()
    for group in json.loads(flow_bytes):
        if group['name'] not in PHASES:
            continue
        for instruction in group['instructions']:
            raw = bytes.fromhex(instruction['hex'])
            offset = entries[instruction['slot']]['offset']+instruction['offset']
            assert disk[offset:offset+len(raw)] == raw
            checked[group['name']] += 1
            if raw[0] not in (0xDD, 0xFD):
                continue
            assert raw[1] not in (0xDD, 0xFD)
            if memory_store_kind(raw) != 'indirect_data':
                continue
            opcode = raw[1]
            if opcode not in (0xCB, 0x34, 0x35, 0x36) and not (0x70 <= opcode <= 0x77 and opcode != 0x76):
                continue
            key = group['name'], instruction['address']
            original = expected[key]
            assert bytes.fromhex(original['original_hex']) == raw
            assert original['operation'] == instruction['operation']
            displacement = raw[2] if raw[2] < 128 else raw[2]-256
            assert displacement == original['signed_displacement']
            assert displacement % 64 not in {target % 64 for target in TARGETS}
            found[key] = dict(original,
                disjoint_if_base_aligned_to_64=True,
                arbitrary_base_counterexample_for_635C=(0x635C-displacement)&65535)
    assert set(found) == set(expected) and len(found) == 404
    # Проверка всех выровненных баз со знаковыми смещениями и оборачиванием адреса.
    matching_displacements = []
    for displacement in range(-128, 128):
        hits = TARGETS.intersection((base+displacement)&65535 for base in range(0, 65536, 64))
        assert bool(hits) == (displacement % 64 in (28, 29))
        if hits:
            matching_displacements.append(displacement)
    assert matching_displacements == [-100, -99, -36, -35, 28, 29, 92, 93]
    assert all((row['arbitrary_base_counterexample_for_635C']+row['signed_displacement'])&65535 == 0x635C
               for row in found.values())
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        parent_report_sha256=sha256(parent_bytes).hexdigest(),
        original_instructions_checked_by_phase=dict(checked), indexed_store_positions=404,
        target_numeric_addresses=sorted(TARGETS), target_residues_modulo_64=[28, 29],
        matching_signed_displacements=matching_displacements,
        all_256_signed_displacements_and_1024_aligned_bases_checked=True,
        sites=list(found.values()),
        actual_index_base_alignment_at_all_sites_proved=False,
        arbitrary_or_shifted_index_bases_excluded=False,
        opcode_preservation_and_no_external_writers_required=True,
        all_PendingRecord_writers_or_lifetime_preservation_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/PendingRecordIndexedStoresInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, conditional_positions=result['indexed_store_positions'])))
