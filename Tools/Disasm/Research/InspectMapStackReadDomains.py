"""Привязка стековых чтений KARTA к существующим символьным обходам.

Документация: ../../../Docs/MapMarkerSprites.md#области-чтений-в-символьных-кадрах
"""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

import InspectMapArcStackDomain as arc
import InspectMapSectorStackDomain as sector
from InspectMapImplicitReadFrontier import inspect as frontier
from MarkerSpriteTables import RESOURCES
from InspectZ80 import decoder
from InspectInterfaceFlagAccessors import memory_store_kind

ROOT = Path(__file__).resolve().parents[3]


def intervals(values):
    """Компактная запись точного множества 16-битовых адресов без добавления промежутков."""
    result = []
    for value in sorted(values):
        if result and value == result[-1][1] + 1:
            result[-1][1] = value
        else:
            result.append([value, value])
    assert {value for first, last in result for value in range(first, last + 1)} == set(values)
    return result


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    inventory = frontier()
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    code = {row['address']: row for group in flow if group['name'] == 'Map' for row in group['instructions']}
    tail_bytes = {start + 16 * phase + byte for _, start in RESOURCES
                  for phase in range(8) for byte in (14, 15)}
    absolute_read_code = {address for row in inventory['fixed_absolute_reads']
                          for address in range(row['PC'], row['PC'] + len(bytes.fromhex(row['hex'])))}
    dispatch = json.loads((reports / 'MapClipDispatch.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entry = next(row for row in manifest['entries'] if row['slot'] == 7)
    original = disk[entry['offset']:entry['offset'] + entry['length']]
    codes = (0, 1, 2, 4, 5, 6, 8, 9, 10)
    assert dispatch['valid_outcodes'] == list(codes)
    assert {(row['first'], row['second'], row['index']) for row in dispatch['pairs']} == {
        (first, second, (first << 4) | second) for first in codes for second in codes}
    for row in dispatch['pairs']:
        assert row['target'] == original[0x1E00 + row['index']] + 256 * original[0x1F00 + row['index']]
    clip_targets = sorted({row['target'] for row in dispatch['pairs']})
    profiles = []
    observed_code = code
    model_scope = 'Map'
    summary_sites = []

    def observe(frame, event, result):
        # Наблюдение готовых состояний существующего обходчика, его логика и исходный файл не меняются.
        if event != 'return' or frame.f_code is not arc.walk.__code__ or not isinstance(result, dict):
            return
        state = frame.f_locals
        assert state['code'] is observed_code
        if model_scope == 'Map_and_lower_Station':
            assert not any(observed_code[pc]['operation'].startswith('OUT ')
                           for pc, *_ in state['seen'] if pc in observed_code)
        sites = defaultdict(set)
        write_sites = defaultdict(set)
        for pc, stack, saved, saved_cpu in state['seen']:
            if pc == state['stop'] or pc not in code:
                continue
            if code[pc]['operation'].startswith(('POP ', 'RET')):
                sites[pc].add(2 - 2 * len(stack))
            if memory_store_kind(bytes.fromhex(code[pc]['hex'])) == 'implicit_stack':
                assert code[pc]['operation'].startswith(('CALL ', 'PUSH ', 'RST '))
                write_sites[pc].add(-2 * len(stack))
        byte_offsets = {offset + byte for offsets in sites.values() for offset in offsets for byte in (0, 1)}
        forbidden = sorted({(tail - offset) & 65535 for tail in tail_bytes for offset in byte_offsets})
        write_offsets = {offset + byte for offsets in write_sites.values() for offset in offsets for byte in (0, 1)}
        forbidden_writes = {(address - offset) & 65535 for address in absolute_read_code for offset in write_offsets}
        profiles.append(dict(root=state['root'], stop=state['stop'], states=result['states'],
                             model_scope=model_scope,
                             lower_Station_code_included=model_scope == 'Map_and_lower_Station',
                             stack_write_offset_interval=(None if summary_sites else result['stack_write_offset_interval']),
                             SP_contract_summary_sites=list(summary_sites),
                             saved_CPU_SP_at_boundary=result['original_CPU_SP_saved_at_boundaries'],
                             read_sites=[dict(PC=pc, word_offsets=sorted(offsets)) for pc, offsets in sorted(sites.items())],
                             own_Map_stack_write_sites=[dict(PC=pc, word_offsets=sorted(offsets)) for pc, offsets in sorted(write_sites.items())],
                             own_Map_stack_write_byte_offsets=sorted(write_offsets),
                             forbidden_root_SP_intervals_for_own_writes_to_absolute_read_code=intervals(forbidden_writes),
                             stack_read_byte_offsets=sorted(byte_offsets),
                             conservative_forbidden_root_SP_values=forbidden,
                             actual_root_SP_proved=False))

    previous_profile = sys.getprofile()
    sys.setprofile(observe)
    try:
        for root in (0xE681, 0xE688, 0xE68F, 0xE696, 0xE69D, 0xE6A4, 0xDFC3):
            arc.walk(code, root)
        arc.walk(code, 0xC000, 0xC0A4)
        arc.walk(code, 0xC000, 0xC173, clip_targets)
        arc.walk(code, 0xC4E5, 0xC510)
    finally:
        sys.setprofile(previous_profile)
    assert len(profiles) == 10
    # Проверка абсолютных областей POP двух секторных проходов тем же счётчиковым обходчиком.
    borrowed = []
    for start, stop in ((0xC173, 0xC22D), (0xC510, 0xC5B5)):
        result, reads, hardware_words = sector.walk(code, start, stop)
        assert not reads.intersection(tail_bytes)
        borrowed.append(dict(start=start, stop=stop, POP_sites=result['POP_sites'],
                             read_interval=result['POP_read_interval'],
                             all_POP_reads_outside_phase_tails=True,
                             actual_IRQ_executed=False))
    known = {row['PC'] for row in inventory['stack_reads']}
    initial_relative = {row['PC'] for profile in profiles for row in profile['read_sites']}
    initial_absolute = {row['PC'] for profile in borrowed for row in profile['POP_sites']}
    remaining_paths = {path for row in inventory['stack_reads']
                       if row['PC'] not in initial_relative | initial_absolute for path in row['owners']}
    functions = json.loads((reports / 'Functions.json').read_bytes())
    candidates = [row for row in functions if row['region'] == 'Map' and row['path'] in remaining_paths]
    unresolved_roots = []
    # Проверка отдельных процедур за пределами исходных девяти обходов, неудачный обход не включается в охват.
    sys.setprofile(observe)
    try:
        for function in candidates:
            try:
                arc.walk(code, function['address'])
            except (KeyError, AssertionError) as error:
                unresolved_roots.append(dict(root=function['address'], name=function['name'],
                                            path=function['path'], boundary_type=type(error).__name__,
                                            boundary_arguments=list(error.args)))
    finally:
        sys.setprofile(previous_profile)
    # Проверка двух математических и строковых переходов через реально видимый нижний код станции.
    lower_station = [row for region in flow if region['name'] == 'Station'
                     for row in region['instructions'] if row['address'] < 0xC000]
    entries = {row['slot']: row for row in manifest['entries']}
    combined = dict(code)
    memory = bytearray(65536)
    for row in list(code.values()) + lower_station:
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        memory[row['address']:row['address'] + len(raw)] = raw
    instruction_decoder = decoder(memory)
    for row in lower_station:
        decoded, *_ = instruction_decoder.disassemble(row['address'], row['address'] + 1, 'h')
        assert decoded.bytes == bytes.fromhex(row['hex']) and decoded.operation == row['operation']
        assert row['address'] not in combined
        combined[row['address']] = row
    observed_code = combined
    model_scope = 'Map_and_lower_Station'
    sys.setprofile(observe)
    try:
        for name in ('DescribeKey', 'BuildSystemName'):
            function = next(row for row in functions if row['region'] == 'Map' and row['name'] == name)
            arc.walk(combined, function['address'])
    finally:
        sys.setprofile(previous_profile)
        observed_code = code
        model_scope = 'Map'
    relative = {row['PC'] for profile in profiles for row in profile['read_sites']}
    absolute = {row['PC'] for profile in borrowed for row in profile['POP_sites']}
    assert relative <= known and absolute <= known
    # Привязка двух конечных RET к сохранённому до заимствования стеку, исходный ноль операнда не трактуется как SP.
    scene = next(profile for profile in profiles if profile['root'] == 0xC000 and profile['stop'] == 0xC173)
    assert scene['saved_CPU_SP_at_boundary'] == [True]
    visible = next(profile for profile in profiles if profile['root'] == 0xC4E5 and profile['stop'] == 0xC510)
    assert visible['saved_CPU_SP_at_boundary'] == [True]
    restored_returns = []
    for root, save_pc, operand, restore_pc, ret_pc in (
            (0xC000, 0xC14C, 0xC22E, 0xC22D, 0xC230),
            (0xC4E5, 0xC4E6, 0xC5B6, 0xC5B5, 0xC5B8)):
        assert code[save_pc]['operation'] == f'LD (#{operand:04X}),SP'
        assert code[restore_pc]['operation'] == 'LD SP,#0000'
        assert restore_pc + len(bytes.fromhex(code[restore_pc]['hex'])) == ret_pc
        assert code[ret_pc]['operation'] == 'RET'
        restored_returns.append(dict(root=root, saved_at=save_pc, operand=operand,
                                     restored_at=restore_pc, RET=ret_pc, word_offsets=[0],
                                     saved_word_preservation_required=True, actual_root_SP_proved=False))
    restored = {profile['RET'] for profile in restored_returns}
    assert restored <= known
    # Отдельные собственные кадры двух родителей, внутренности суммированных помощников здесь не выдаются за исполненные.
    contracts = {function['address']: function for function in functions
                 if (function['region'], function['name']) in (
                     ('Map', 'BuildVisibleMapPoints'), ('Station', 'DrawGlyph'),
                     ('Station', 'StepSignatureKey'), ('Station', 'PrintWord'))}
    assert len(contracts) == 4
    contract_sources = {}
    for name in ('SelectNearestVisiblePoint', 'PrintVariantLabel'):
        function = next(row for row in functions if row['region'] == 'Map' and row['name'] == name)
        adapted = dict(code)
        summary_sites = []
        for pc, row in code.items():
            if not (function['slot'] == row['slot'] and function['offset'] <= row['offset'] < function['end_offset']):
                continue
            branch = arc.BRANCH.fullmatch(row['operation'])
            if not branch:
                continue
            mnemonic, condition, target = branch.groups()
            target = int(target, 16)
            if target not in contracts:
                continue
            assert condition is None and mnemonic in ('CALL', 'JP')
            replacement = f'JP #{pc + len(bytes.fromhex(row["hex"])):04X}' if mnemonic == 'CALL' else 'RET'
            adapted[pc] = dict(row, operation=replacement)
            callee = contracts[target]
            contract_sources[callee['path']] = sha256((ROOT / callee['path']).read_bytes()).hexdigest()
            summary_sites.append(dict(PC=pc, original_operation=row['operation'],
                                      symbolic_summary=replacement, callee=callee['path'],
                                      normal_return_restores_SP_and_Map_window_required=True,
                                      callee_internal_reads_and_callbacks_not_expanded=True))
        assert summary_sites
        observed_code, model_scope = adapted, 'Map_with_SP_contract_summaries'
        sys.setprofile(observe)
        try:
            arc.walk(adapted, function['address'])
        finally:
            sys.setprofile(previous_profile)
            observed_code, model_scope = code, 'Map'
            summary_sites = []
    relative = {row['PC'] for profile in profiles for row in profile['read_sites']}
    leaf = next(function for function in functions if function['region'] == 'Map' and function['name'] == 'SumSquares8')
    leaf_profile = next(profile for profile in profiles if profile['root'] == leaf['address'])
    assert leaf_profile['stack_write_offset_interval'] == []
    assert leaf_profile['stack_read_byte_offsets'] == [0, 1]
    all_stack_stores = {row['address'] for row in code.values() if memory_store_kind(bytes.fromhex(row['hex'])) == 'implicit_stack'}
    described_stack_stores = {row['PC'] for profile in profiles for row in profile['own_Map_stack_write_sites']}
    assert len(all_stack_stores) == 390 and described_stack_stores <= all_stack_stores
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                original_disk_sha256=inventory['original_disk_sha256'],
                control_flow_sha256=inventory['control_flow_sha256'], functions_sha256=inventory['functions_sha256'],
                helper_sha256={name: sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                               for name in ('InspectMapImplicitReadFrontier.py', 'InspectMapArcStackDomain.py',
                                            'InspectMapSectorStackDomain.py', 'MarkerSpriteTables.py')},
                original_implicit_read_positions=len(known), symbolic_profiles=profiles,
                borrowed_stack_profiles=borrowed, positions_in_relative_profiles=sorted(relative),
                separately_attempted_function_roots=len(candidates), Map_only_walk_boundaries=unresolved_roots,
                lower_Station_instructions_physically_checked_and_redecoded=len(lower_station),
                no_OUT_in_successful_combined_profiles=True,
                callee_contract_source_sha256=contract_sources,
                summary_profiles_do_not_execute_callees_or_establish_their_stack_write_depths=True,
                all_Map_stack_store_positions=sorted(all_stack_stores),
                Map_stack_store_positions_with_conditional_offsets=sorted(described_stack_stores),
                Map_stack_store_positions_outside_these_profiles=sorted(all_stack_stores - described_stack_stores),
                stack_write_intervals_are_entry_SP_conditions_not_actual_game_exclusion=True,
                positions_in_absolute_profiles=sorted(absolute),
                restored_return_profiles=restored_returns, positions_in_restored_return_profiles=sorted(restored),
                positions_not_in_these_profiles=sorted(known - relative - absolute - restored),
                coverage_is_root_conditional_not_global_site_exclusion=True,
                return_tokens_restore_operands_RasterStack_and_original_clip_table_required=True,
                actual_all_game_roots_or_global_phase_tail_role_proved=False,
                symbolic_branches_explored=True, data_arithmetic_evaluated=False,
                CPU_execution=False, IRQ_executed=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = inspect()
    (ROOT / 'Tools/Disasm/Reports/MapStackReadDomainsInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, relative_positions=len(report['positions_in_relative_profiles']),
                         absolute_positions=len(report['positions_in_absolute_profiles']),
                         remaining_positions=len(report['positions_not_in_these_profiles']))))
