"""Ссылки на префикс сброса CONTROL и отдельный вход активации параметров.

Документация: ../../../Docs/ControlsResetFlightContext.md
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckIntro import ROOT


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    functions_bytes = (reports / 'Functions.json').read_bytes()
    source_map_bytes = (reports / 'SourceMap.json').read_bytes()
    flow, functions = json.loads(flow_bytes), json.loads(functions_bytes)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    source_map = json.loads(source_map_bytes)
    references, activation, checked = [], [], 0
    controls = {}
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            checked += 1
            if group['name'] == 'Controls':
                controls[row['address']] = row
            targets = [int(value, 16) for value in re.findall(r'#([0-9A-F]{4})', row['operation'])]
            prefix_targets = [value for value in targets if 0xDD87 <= value < 0xDE0A]
            direct_activation = row['operation'] in ('CALL #DE0A', 'JP #DE0A')
            if not prefix_targets and not direct_activation:
                continue
            owners = [f for f in functions if f['region'] == group['name'] and f['slot'] == row['slot']
                      and f['offset'] <= row['offset'] < f['end_offset']]
            assert len(owners) == 1
            item = dict(region=group['name'], PC=row['address'], slot=row['slot'], file_offset=row['offset'],
                operation=row['operation'], hex=row['hex'], source=owners[0]['path'])
            if prefix_targets:
                item.update(targets=prefix_targets,
                    category=('other_region_numeric_overlap' if group['name'] != 'Controls' else
                              'prefix_internal_reference' if 0xDD87 <= row['address'] < 0xDE0A else
                              'legacy_loader_external_reference'))
                references.append(item)
            if direct_activation:
                activation.append(item)
    categories = Counter(row['category'] for row in references)
    assert checked == 50957 and categories == dict(other_region_numeric_overlap=42,
        prefix_internal_reference=8, legacy_loader_external_reference=1)
    external = [row for row in references if row['category'] == 'legacy_loader_external_reference']
    assert external[0]['PC'] == 0x5E39 and external[0]['operation'] == 'CALL #DD87'
    assert controls[0x5E35]['operation'] == 'LD A,#11'
    assert controls[0x5E37]['operation'] == 'OUT (C),A'
    assert [(row['region'], row['PC']) for row in activation] == [('Action', 0x6983), ('Action', 0xA84B)]
    # Проверка самой свёртки, вход DE0A находится после её единственной исходной записи опкода.
    assert controls[0xDE07]['operation'] == 'LD (#7B60),A'
    # Проверка всех соседних байтов CONTROL, включая нечётные позиции и границы исходных файлов.
    control_entry = entries[23]
    payload = disk[control_entry['offset']:control_entry['offset'] + control_entry['length']]
    spans = [row for row in source_map if row['slot'] == 23]
    # Различение согласованных адресов старой копии и хранения тех же байтов в окне CONTROL.
    catalog_origin = control_entry['parameter']
    header = disk[16 * 23:16 * 24]
    assert int.from_bytes(header[9:11], 'little') == catalog_origin == 0xDADE
    legacy = external[0]
    span = next(row for row in spans if row['path'] == legacy['source'])
    assert span['origin'] == 0x5E1F and span['offset'] == 0x7F
    assert legacy['file_offset'] == span['offset'] + legacy['PC'] - span['origin']
    stored_entry, stored_call = catalog_origin + span['offset'], catalog_origin + legacy['file_offset']
    image = bytearray(65536)
    image[catalog_origin:catalog_origin + len(payload)] = payload
    assert (stored_entry, stored_call) == (0xDB5D, 0xDB77)
    assert bytes(image[stored_call:stored_call + 3]) == bytes.fromhex('cd87dd')
    # Абсолютная цель CALL остаётся DD87, сам префикс уже имеет тот же адрес в каталожном размещении.
    reset = next(row for row in spans if row['path'] == 'Source/Controls/ResetFlightContext.asm')
    assert reset['origin'] == catalog_origin + reset['offset'] == 0xDD87
    restored_stack_pc = stored_entry + 0x5E32 - span['origin']
    assert bytes(image[restored_stack_pc:restored_stack_pc + 3]) == bytes.fromhex('310000')
    legacy_storage = dict(source=legacy['source'], slot=23, catalog_load_address=catalog_origin,
        relocated_entry_PC=span['origin'], catalog_storage_entry_PC=stored_entry,
        relocated_call_PC=legacy['PC'], catalog_storage_call_PC=stored_call,
        absolute_call_target=0xDD87, original_call_hex='cd87dd',
        catalog_storage_RestoreStack_PC=restored_stack_pc, initial_RestoreStack_operand=0,
        callee_address_matches_its_catalog_storage_address=True,
        same_physical_instruction_not_two_callers=True,
        catalog_storage_alias_is_not_actual_entry_execution_proof=True,
        actual_legacy_relocation_and_game_caller_proved=False)
    adjacent = []
    for offset in range(len(payload) - 1):
        value = payload[offset] + 256 * payload[offset + 1]
        if not 0xDD87 <= value < 0xDE0A:
            continue
        byte_owners = []
        for index in (offset, offset + 1):
            owners = [row for row in spans if row['offset'] <= index < row['offset'] + row['length']]
            assert len(owners) == 1
            byte_owners.append(dict(path=owners[0]['path'], kind=owners[0]['kind']))
        adjacent.append(dict(file_offset=offset, value=value, byte_owners=byte_owners))
    assert len(adjacent) == 19
    typed = [row for row in adjacent if all(owner['kind'] == 'typed_data' for owner in row['byte_owners'])
             and len({owner['path'] for owner in row['byte_owners']}) == 1]
    table = next(row for row in spans if row['path'] == 'Source/Controls/Data/ObjectGlyphPointers.asm')
    assert table['length'] == 40 and table['origin'] == 0xE65D
    assert len(typed) == 1 and typed[0]['file_offset'] == 0xB8E and typed[0]['value'] == 0xDDE8
    assert typed[0]['file_offset'] - table['offset'] == 15
    words = [payload[table['offset'] + 2 * i] + 256 * payload[table['offset'] + 2 * i + 1] for i in range(20)]
    assert all(not 0xDD87 <= value < 0xDE0A for value in words)
    # Удвоенный байтовый индекс сохраняет чётность смещения относительно начала таблицы.
    assert all(((2 * index) & 255) != 15 for index in range(256))
    reader_pcs = (0xE5FC, 0xE5FE, 0xE600, 0xE601, 0xE603, 0xE605, 0xE606, 0xE607, 0xE608)
    assert [controls[pc]['operation'] for pc in reader_pcs] == ['SLA A', 'ADD A,#5D', 'LD L,A',
        'LD A,#E6', 'ADC A,#00', 'LD H,A', 'LD A,(HL)', 'INC HL', 'LD H,(HL)']
    pointer_results = []
    for index in range(256):
        offset = table['offset'] + ((2 * index) & 255)
        value = payload[offset] + 256 * payload[offset + 1]
        assert not 0xDD87 <= value < 0xDE0A
        pointer_results.append(dict(input_index=index, address=table['origin'] + ((2 * index) & 255), value=value))
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        source_map_sha256=sha256(source_map_bytes).hexdigest(),
        original_instructions_physically_checked=checked, prefix_interval=[0xDD87, 0xDE0A],
        reference_categories=dict(categories), prefix_numeric_references=references,
        legacy_loader_storage_and_relocated_contexts=legacy_storage,
        direct_activation_references=activation, activation_entry_skips_prefix_opcode_store=True,
        control_logical_bytes_scanned=len(payload), control_adjacent_word_candidates=adjacent,
        typed_candidate_scope='both_bytes_within_same_typed_source_span',
        sole_typed_candidate=dict(file_offset=0xB8E, value=0xDDE8, table_origin=table['origin'],
            relative_offset=15, crosses_pointer_entries=[7, 8], complete_pointer_words=words,
            aligned_pointer_in_prefix_range=False, reachable_by_doubled_byte_index=False),
        glyph_pointer_reader_instructions=[controls[pc] for pc in reader_pcs],
        glyph_pointer_all_byte_index_results=pointer_results,
        glyph_pointer_reader_returns_prefix_address_for_any_byte_index=False,
        arbitrary_pointer_tables_computed_or_generated_entries_exhausted=False,
        caller_paging_contracts_globally_proved=False,
        legacy_relocation_or_full_game_unreachability_proved=False,
        prefix_classified_unused_by_this_inspection=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'ResetFlightContextReferencesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(checked=checked, categories=dict(categories), direct_activation_entries=len(activation))))
    return result


if __name__ == '__main__':
    inspect()
