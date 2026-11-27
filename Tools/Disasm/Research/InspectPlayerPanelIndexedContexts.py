"""Индексные кандидаты соседних байтов PLAYER с разделением двух форматов записей.

Документация: ../../../Docs/ActionPanelPhysicalData.md#индексные-кандидаты-и-записи-другого-типа
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from InspectFlightIndexedAccesses import inspect as flight_accesses
from VerifySources import structure_symbols
from CheckIntro import ROOT


def inspect():
    inventory = flight_accesses()
    symbols = structure_symbols()
    assert symbols['FARCHIVEDPLAYERPANELTYPE'] == 3
    assert symbols['FARCHIVEDPLAYERPANELTYPE.BYTE0'] == 0
    assert symbols['FARCHIVEDPLAYERPANELTYPE.TYPECODE'] == 1
    assert symbols['FARCHIVEDPLAYERPANELTYPE.BYTE2'] == 2
    assert symbols['FACTIONRECORD'] == 64
    assert symbols['FACTIONRECORD.UNKNOWN11'] == 17
    assert symbols['FACTIONRECORD.EFFECTRESERVE'] == 19
    assert symbols['FVISUALEFFECT'] == 18 and symbols['FVISUALEFFECT.FRAMEHEIGHT'] == 17
    assert symbols['FVISUALEFFECT.STATE'] == 7
    fields = [('Byte0', 0xA791, 17), ('Byte2', 0xA793, 19)]
    summaries, selected = [], []
    # Полный знаковый байт смещения, базы кратны исходному размеру записи 64.
    for name, address, normal_offset in fields:
        possible = [delta for delta in range(-128, 128)
                    if any((base + delta) & 65535 == address for base in range(0, 65536, 64))]
        assert possible == [normal_offset - 128, normal_offset - 64, normal_offset, normal_offset + 64]
        rows = [row for row in inventory['sites'] if row['displacement'] in possible]
        assert all(row['displacement'] == normal_offset for row in rows)
        assert all((0xA780 + row['displacement']) & 65535 == address for row in rows)
        for row in rows:
            selected.append(dict(field=name, assumed_index_base=0xA780, assumed_address=address, **row))
        counts = Counter((row['register'], row['mode']) for row in rows)
        assert not any(row['register'] == 'IY' and row['mode'] in ('read', 'read_write') for row in rows)
        summaries.append(dict(field=name, address=address, signed_displacements_for_64_aligned_bases=possible,
            counts=[dict(register=register, mode=mode, positions=count)
                    for (register, mode), count in sorted(counts.items())]))
    assert len(selected) == 32
    effect_candidates = [row for row in selected if (row['region'], row['PC']) in (
        ('Action', 0x6DF4), ('Voxel', 0xEC7A))]
    assert len(effect_candidates) == 2 and all(row['field'] == 'Byte0' for row in effect_candidates)
    for row in effect_candidates:
        text = (ROOT / row['source']).read_text(encoding='utf-8-sig')
        assert '@FVisualEffect.FrameHeight' in text or 'FVisualEffect.FrameHeight' in text
    reports = ROOT / 'Tools/Disasm/Reports'
    flow_raw = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_raw)
    action = {row['address']: row for group in flow if group['name'] == 'Action'
              for row in group['instructions']}
    voxel = {row['address']: row for group in flow if group['name'] == 'Voxel'
             for row in group['instructions']}
    known_bases = [row for row in action.values() if row['operation'] in ('LD IX,#A783', 'LD IY,#A783')]
    assert len(known_bases) == 2
    assert voxel[0xEC33]['operation'] == 'LD BC,#0012'
    assert voxel[0xEC36]['operation'] == 'ADD IY,BC'
    assert voxel[0xEC38]['operation'] == 'LD A,(IY+#07)'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    for row in known_bases + [voxel[pc] for pc in (0xEC33, 0xEC36, 0xEC38)]:
        raw = bytes.fromhex(row['hex'])
        start = entries[row['slot']]['offset'] + row['offset']
        assert disk[start:start + len(raw)] == raw
    slot = entries[17]
    action_data = disk[slot['offset']:slot['offset'] + slot['length']]
    bases = [0xA783 + 18 * (index + 1) for index in range(8)]
    assert bases[0] == 0xA795 and bases[-1] + 17 == 0xA824
    marker = 0xA783 + 18 * 9
    assert marker == 0xA825 and action_data[marker + 7 - 0x6000] == 255
    full_record_addresses = {base + offset for base in bases for offset in range(18)}
    assert not full_record_addresses.intersection(range(0xA780, 0xA795))
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_raw).hexdigest(),
        helper_sha256={name: sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
            for name in ('InspectFlightIndexedAccesses.py', 'InspectActionIndexedStoreInventory.py')},
        structure_source_sha256=sha256((ROOT / 'Includes/Structs/Include.inc').read_bytes()).hexdigest(),
        function_registry_sha256=inventory['input_report_sha256']['Functions.json'],
        modified_code_registry_sha256=inventory['input_report_sha256']['ModifiedCode.json'],
        original_flight_instruction_positions_checked=sum(inventory['checked_instructions_by_phase'].values()),
        complete_indexed_inventory_positions=inventory['indexed_memory_instruction_positions'],
        fields=summaries, candidates=selected, candidate_count=32,
        IY_reads_at_Player_base_for_both_fields=0,
        numeric_displacement_matches_of_different_record_type=effect_candidates,
        ordinary_effect_context=dict(context_before_first=0xA783, stride=18, physical_bases=bases,
            physical_record_byte_interval=[0xA795, 0xA824], marker_address=marker, marker_State_address=marker+7,
            known_base_loads=known_bases, initial_pointer_skipped_before_State_read=True,
            all_normal_effect_fields_outside_21_byte_PLAYER=True,
            original_negative_marker_and_original_control_flow_required=True),
        conditional_assumed_base_not_actual_runtime_pointer_proof=True,
        other_runtime_bases_indirect_block_stack_ROM_and_generated_accesses_not_exhausted=True,
        original_Player_field_roles_or_unusedness_not_proved=True,
        CPU_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'PlayerPanelIndexedContextsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, candidates=32, IY_read_candidates=0, different_type_candidates=2)))
    return result


if __name__ == '__main__':
    inspect()
