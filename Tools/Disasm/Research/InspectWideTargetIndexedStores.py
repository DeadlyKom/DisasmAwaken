"""Индексные скалярные записи и остаток адреса поля WideTargetIndex.

Документация: ../../../Docs/ActionWideVectorState.md#индексные-записи-и-выравнивание-базы
"""
from collections import Counter
from hashlib import sha256
import inspect as python_inspect
import json
from pathlib import Path

from InspectInterfaceFlagAccessors import memory_store_kind
from VerifySources import structure_symbols

ROOT = Path(__file__).resolve().parents[3]
PHASES = ('ActionBoot', 'Action', 'Controls', 'ThreeD', 'Voxel')


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    structures = structure_symbols()
    assert structures['FACTIONRECORD'] == 64 and structures['FACTIONRECORD.WIDETARGETINDEX'] == 38
    targets = {0xA126 + 64 * index for index in range(26)}
    targets |= {address + 0x4000 for address in targets}
    # Проверка полного диапазона знаковых смещений и всех выровненных словных баз с оборачиванием.
    possible = []
    for displacement in range(-128, 128):
        destinations = {(base + displacement) & 65535 for base in range(0, 65536, 64)}
        hits = targets.intersection(destinations)
        assert bool(hits) == (displacement % 64 == 38)
        if hits:
            assert hits == targets
            possible.append(displacement)
    assert possible == [-90, -26, 38, 102]
    sites, checked = [], Counter()
    # Проверка физических opcode, BIT не включается в записи, DDCB/FDCB учитывают знаковый байт адреса.
    for group in json.loads(flow_bytes):
        if group['name'] not in PHASES:
            continue
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked[group['name']] += 1
            if raw[0] not in (0xDD, 0xFD):
                continue
            assert len(raw) >= 2 and raw[1] not in (0xDD, 0xFD), 'unhandled repeated index prefix'
            if memory_store_kind(raw) != 'indirect_data':
                continue
            opcode = raw[1]
            if opcode not in (0xCB, 0x34, 0x35, 0x36) and not (0x70 <= opcode <= 0x77 and opcode != 0x76):
                continue
            assert len(raw) >= 3
            displacement = raw[2] if raw[2] < 128 else raw[2] - 256
            owners = [owner for owner in functions if owner['region'] == group['name']
                and owner['slot'] == row['slot'] and owner['offset'] <= row['offset'] < owner['end_offset']]
            assert len(owners) == 1
            sites.append(dict(phase=group['name'], PC=row['address'], source=owners[0]['path'],
                original_hex=row['hex'], operation=row['operation'], index_register='IX' if raw[0] == 0xDD else 'IY',
                signed_displacement=displacement, address_residue_if_base_aligned=displacement % 64,
                may_hit_WideTargetIndex_if_base_aligned=displacement in possible))
    candidates = [row for row in sites if row['may_hit_WideTargetIndex_if_base_aligned']]
    assert len(sites) == 404 and [(row['phase'], row['PC']) for row in candidates] == [('Action', 0x7DC1)]
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        classifier_function_sha256=sha256(python_inspect.getsource(memory_store_kind).encode()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(),
        structs_sha256=sha256((ROOT / 'Includes/Structs/Include.inc').read_bytes()).hexdigest(),
        checked_original_instructions_by_phase=dict(checked), indexed_store_positions=len(sites),
        sites_by_phase={phase: sum(row['phase'] == phase for row in sites) for phase in PHASES},
        all_signed_displacements_checked=256, aligned_base_values_per_displacement=1024,
        possible_signed_displacements=possible, fixed_and_upper_alias_targets=sorted(targets),
        sites=sites, candidates_under_aligned_base=candidates,
        other_positions_disjoint_only_if_base_aligned=403,
        assumptions=['Index base at each classified store is congruent to zero modulo 64',
                     'Original index prefix, opcode and signed displacement remain unchanged'],
        actual_index_bases_or_all_callers_proved=False,
        shifted_record_bases_and_other_structure_contexts_exhausted=False,
        ordinary_HL_DE_BC_stack_generated_and_block_writers_exhausted=False,
        global_WideTargetIndex_domain_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/WideTargetIndexedStoresInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('WideTargetIndex: 404 indexed stores, only 7DC1 matches field residue for a 64-byte-aligned base')
