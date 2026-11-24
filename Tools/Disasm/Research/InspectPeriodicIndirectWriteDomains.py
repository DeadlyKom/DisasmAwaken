"""Условные области первых групп косвенных записей относительно PeriodicCall."""
from hashlib import sha256
import inspect as python_inspect
import json
from pathlib import Path

import InspectInterfaceFlagAccessors as domains

ROOT = Path(__file__).resolve().parents[3]
TARGET = {0x9A89, 0x9A8A}
CPU_TARGETS = TARGET | {0xDA89, 0xDA8A}


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    codes = {group['name']: {row['address']: row for row in group['instructions']} for group in flow}
    code = codes['Station']
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    source_map_bytes = (reports / 'SourceMap.json').read_bytes()
    source_map = json.loads(source_map_bytes)
    census = domains.station_store_census(flow, functions)
    all_sites = {(group['region'], site['PC']) for group in census['groups']
                 if group['kind'] == 'indirect_data'
                 for site in group['sites']}
    assert len(all_sites) == census['potential_store_site_counts']['indirect_data'] == 733

    # Общие доказательства заново получают оба отображения двух физических байтов PeriodicCall.
    groups = dict(
        input=domains.input_scalar_store_domains(code, functions, census, source_map, disk, entries, CPU_TARGETS),
        glyphs=domains.glyph_scalar_store_domains(functions, census, manifest['sha256'],
            sha256(flow_bytes).hexdigest(), CPU_TARGETS),
        registration=domains.registration_scalar_domains(code, functions, census, CPU_TARGETS),
        low_byte_spans=domains.low_byte_span_store_domains(code, functions, census, CPU_TARGETS),
        rectangles=domains.rectangle_scalar_store_domains(code, functions, census, CPU_TARGETS),
        scroll_clear=domains.scroll_clear_scalar_domains(code, functions, census, CPU_TARGETS),
        fixed_fill_seeds=domains.fixed_fill_seed_domains(code, functions, census, CPU_TARGETS),
        vertical_outline=domains.vertical_outline_store_domains(code, functions, census, CPU_TARGETS),
        background=domains.background_scalar_store_domains(code, functions, census, CPU_TARGETS),
        save_name=domains.save_name_scalar_store_domains(code, functions, census, CPU_TARGETS),
        primary_map=domains.primary_map_edit_store_domains(code, functions, census, CPU_TARGETS),
        random_states=domains.random_state_store_domains(code, functions, census, flow, CPU_TARGETS),
        settings_labels=domains.settings_label_store_domains(code, census, flow, disk, entries, CPU_TARGETS),
        move_list=domains.move_draw_item_scalar_domains(code, census, CPU_TARGETS),
        rebuild_head=domains.rebuild_head_scalar_domains(code, census, CPU_TARGETS),
        market=domains.market_generation_scalar_domains(code, census, CPU_TARGETS),
        settings_actions=domains.settings_action_scalar_domains(code, census, CPU_TARGETS),
        draw_opcodes=domains.draw_list_opcode_store_domains(code, functions, census, disk, entries, CPU_TARGETS, flow),
        sprite_lines=domains.sprite_line_table_store_domains(code, census, CPU_TARGETS),
        index_invalidation=domains.invalidate_index_store_domain(code, census, CPU_TARGETS),
        transition_seeds=domains.flight_transition_seed_domains(code, census, CPU_TARGETS))

    # Сохранённое доказательство вторичного списка проверяется по производителю, диску и входным отчётам.
    secondary_bytes = (reports / 'SecondaryPointEditBoundsInspection.json').read_bytes()
    secondary = json.loads(secondary_bytes)
    assert secondary['passed'] and secondary['original_disk_sha256'] == manifest['sha256']
    assert secondary['source_script_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/InspectSecondaryPointEditBounds.py').read_bytes()).hexdigest()
    if 'control_flow_sha256' in secondary:
        assert secondary['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    for name, digest in secondary.get('input_report_sha256', {}).items():
        assert sha256((reports / name).read_bytes()).hexdigest() == digest
    groups['secondary_map'] = domains.secondary_map_edit_store_domains(census, secondary,
        sha256(secondary_bytes).hexdigest(), CPU_TARGETS)

    commit = domains.geometry_commit_store_domains(code, functions, census)
    commit_residues = {(0xF0FD + row['field_offset']) & 15 for row in commit['covered_sites']}
    assert not {address & 15 for address in CPU_TARGETS}.intersection(commit_residues)
    commit['PeriodicCall_excluded_by_record_field_residues'] = sorted(commit_residues)
    groups['geometry_commit'] = commit
    # Геометрический помощник проверяет исходные Flags, но экспортирует общий набор остатков адреса.
    geometry = domains.geometry_store_residue_domains(code, functions, census,
        {0xF101 + 16 * index for index in range(46)})
    residues = set(geometry['destination_low_nibbles'])
    assert not {address & 15 for address in CPU_TARGETS}.intersection(residues)
    geometry['PeriodicCall_target_low_nibbles'] = sorted({address & 15 for address in CPU_TARGETS})
    geometry['PeriodicCall_excluded_by_general_residue_proof'] = True
    groups['geometry'] = geometry

    pointer = domains.pointer_destination_domains(code)
    groups['pointer'] = domains.pointer_scalar_store_domains(code, census, pointer, CPU_TARGETS)
    groups['boot'] = domains.station_boot_scalar_domains(flow, census, groups['draw_opcodes'], CPU_TARGETS)

    # Числовой DA89 у распаковщика принадлежит банку 3, а физическая цель находится в банке 2.
    unpack_bytes = (reports / 'BackdropUnpackBoundIndicesVerification.json').read_bytes()
    unpack = json.loads(unpack_bytes)
    assert unpack['passed'] and unpack['original_disk_sha256'] == manifest['sha256']
    assert unpack['source_script_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/CheckBackdropUnpackBoundIndices.py').read_bytes()).hexdigest()
    if 'control_flow_sha256' in unpack:
        assert unpack['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    for name, digest in unpack.get('input_report_sha256', {}).items():
        assert sha256((reports / name).read_bytes()).hexdigest() == digest
    for key, name in (('screens_report_sha256', 'Screens.json'),
                      ('binding_report_sha256', 'StationBootBoundItemIndicesVerification.json'),
                      ('previous_block_report_sha256', 'ListShiftBoundIndicesInspection.json')):
        assert unpack[key] == sha256((reports / name).read_bytes()).hexdigest()
    assert unpack['CPU_upper_bank'] == 3
    backdrop = domains.backdrop_unpack_scalar_domains(census, unpack, sha256(unpack_bytes).hexdigest(), TARGET)
    for result in backdrop['per_site'].values():
        assert 0xC000 <= result['minimum'] <= result['maximum'] <= 0xDAFF
    backdrop['PeriodicCall_excluded_by_physical_bank'] = dict(output_bank=3, target_bank=2,
        fixed_window_targets=sorted(TARGET), upper_alias_targets=[0xDA89, 0xDA8A],
        numeric_upper_alias_overlap_is_not_physical_target_overlap=True)
    backdrop['CPU_reexecuted_in_this_inspection'] = False
    groups['backdrop'] = backdrop

    # Пять операций над Flags получают адрес с остатком 1, независимо от полного слова индекса.
    flag_prefix_rows = []
    def flag_operations(low, high):
        result = []
        position = low
        while position < high:
            row = code[position]
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            result.append(row['operation'])
            flag_prefix_rows.append(row)
            position += len(raw)
        assert position == high
        return result

    assert flag_operations(0x9EEB, 0x9EFF) == ['LD A,#04', 'PUSH BC', 'ADD HL,HL',
        'ADD HL,HL', 'ADD HL,HL', 'ADD HL,HL', 'LD C,#FD', 'ADD A,C', 'LD C,A',
        'LD A,#F0', 'ADC A,#00', 'LD B,A', 'ADD HL,BC', 'OR A', 'POP BC', 'RET']
    assert flag_operations(0x7E33, 0x7E3A) == ['LD A,#04', 'CALL #9EED', 'SET 0,(HL)']
    assert flag_operations(0x7E3D, 0x7E44) == ['LD A,#04', 'CALL #9EED', 'RES 0,(HL)']
    assert flag_operations(0x9EA9, 0x9EB4) == ['CALL #9EEB', 'LD A,(HL)', 'BIT 4,A',
        'JR NZ,#9EC0', 'XOR #01', 'LD (HL),A']
    assert flag_operations(0xA809, 0xA80E) == ['CALL #9EEB', 'RES 0,(HL)']
    assert flag_operations(0xA81C, 0xA821) == ['CALL #9EEB', 'SET 0,(HL)']
    flag_addresses = set()
    for index in range(65536):
        address = ((index * 16) + 0xF0FD + 4) & 65535
        assert address & 15 == 1 and address not in CPU_TARGETS
        flag_addresses.add(address)
    assert len(flag_addresses) == 4096
    groups['flag_bits'] = dict(covered_sites=[dict(PC=pc) for pc in census['known_own_Flags_store_sites']],
        covered_site_count=5, original_prefix_rows=flag_prefix_rows,
        index_cases_checked=65536, unique_possible_CPU_addresses=4096, destination_low_nibble=1,
        assumptions=['Original GetItemField and GetItemFlags and the checked prefixes remain intact',
                     'CALL return frames and live HL are not corrupted by IRQ/NMI or external code'],
        data_values_and_global_Flags_invariant_not_proved=True, CPU_execution=False)

    covered = set()
    sizes = {}
    for name, result in groups.items():
        group_phase = 'StationBoot' if result.get('station_boot_phase_only') else 'Station'
        sites = {(group_phase, row['PC']) for row in result['covered_sites']}
        assert sites and sites <= all_sites and not covered.intersection(sites)
        assert len(sites) == result['covered_site_count']
        for phase, pc in sites:
            row = codes[phase][pc]
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
        covered.update(sites)
        sizes[name] = len(sites)
    remaining = sorted(all_sites - covered)
    helpers = [domains.station_store_census, domains.memory_store_kind,
        domains.input_scalar_store_domains, domains.glyph_scalar_store_domains,
        domains.registration_scalar_domains, domains.geometry_store_residue_domains,
        domains.low_byte_span_store_domains, domains.rectangle_scalar_store_domains,
        domains.scroll_clear_scalar_domains, domains.fixed_fill_seed_domains,
        domains.vertical_outline_store_domains, domains.background_scalar_store_domains,
        domains.save_name_scalar_store_domains, domains.primary_map_edit_store_domains,
        domains.random_state_store_domains, domains.settings_label_store_domains,
        domains.move_draw_item_scalar_domains, domains.rebuild_head_scalar_domains,
        domains.market_generation_scalar_domains, domains.settings_action_scalar_domains,
        domains.draw_list_opcode_store_domains, domains.sprite_line_table_store_domains,
        domains.invalidate_index_store_domain, domains.flight_transition_seed_domains,
        domains.secondary_map_edit_store_domains, domains.geometry_commit_store_domains,
        domains.pointer_destination_domains, domains.pointer_scalar_store_domains,
        domains.station_boot_scalar_domains, domains.backdrop_unpack_scalar_domains]
    helper_text = '\n'.join(python_inspect.getsource(function) for function in helpers)
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_functions_sha256=sha256(helper_text.encode('utf-8')).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(), source_map_sha256=sha256(source_map_bytes).hexdigest(),
        structs_sha256=sha256((ROOT / 'Includes/Structs/Include.inc').read_bytes()).hexdigest(),
        target_bytes=sorted(TARGET), station_and_boot_indirect_scalar_sites=733,
        physical_target_bank=2, conservative_CPU_target_addresses=sorted(CPU_TARGETS),
        upper_window_alias_requires_bank2=True,
        site_counts_by_phase={'Station': 722, 'StationBoot': 11},
        group_site_counts=sizes, conditionally_excluded_site_count=len(covered),
        conditionally_excluded_sites=[dict(phase=phase, PC=pc) for phase, pc in sorted(covered)],
        remaining_site_count=len(remaining),
        remaining_sites=[dict(phase=phase, PC=pc) for phase, pc in remaining],
        pairwise_disjoint_partition=True, groups=groups,
        original_instructions_of_all_covered_sites_checked=True,
        assumptions_retained_in_each_group=True,
        historical_Flags_field_names_in_reused_details_do_not_change_target=True,
        stack_children_and_arbitrary_entry_safety_not_added=True,
        all_registered_indirect_scalar_sites_conditionally_accounted_for=not remaining,
        block_stack_generated_and_other_phase_writers_exhausted=False,
        global_PeriodicCall_value_invariant_proved=False,
        CPU_execution_in_reused_backdrop_evidence=True, CPU_reexecuted=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = inspect()
    (ROOT / 'Tools/Disasm/Reports/PeriodicIndirectWriteDomainsInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('PeriodicCall: условно исключены', report['conditionally_excluded_site_count'],
          'из 733 косвенных позиций, осталось', report['remaining_site_count'])
