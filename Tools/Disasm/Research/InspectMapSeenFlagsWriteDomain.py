"""Условная область нестековых писателей SeenFlags в KARTA.

Документация: ../../../Docs/ClipCases.md#нестековые-писатели-seenflags-в-полном-модуле-karta
"""
from hashlib import sha256
from inspect import getsource
import json
from pathlib import Path
import re

from InspectMapLayoutWriteDomains import inspect as prove_layout_domains
from InspectInterfaceFlagAccessors import memory_store_kind
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from CheckMapCharacterTextIdentity import constant_HL_candidates
from InspectActionRecordByte11Accesses import constant_pair_candidates

ROOT = Path(__file__).resolve().parents[3]
TARGET = 0xDE39
TARGET_HIGH = 0xDF39


def inspect_explicit_target_addresses(flow, functions, disk, entries, known_writers):
    watched = {TARGET,TARGET_HIGH}
    exact_targets = watched|{address-1 for address in watched}
    immediate_sites = []
    checked = 0
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)] == raw
            checked += 1
            operand = absolute_operand(raw)
            if operand is None:
                continue
            mode,address,width = operand
            if mode=='immediate_word' and address in exact_targets:
                immediate_sites.append((group['name'],row['address'],address))
            else:
                assert not watched.intersection((address+i)&0xFFFF for i in range(width))
    expected = sorted(('Map',writer['prefix'][0]['address'],TARGET) for writer in known_writers)
    assert sorted(immediate_sites)==expected
    prefixes = {'HL':constant_HL_candidates(flow,functions,exact_targets)}
    prefixes.update({pair:constant_pair_candidates(flow,functions,exact_targets,pair) for pair in ('DE','BC')})
    bases = {(address-displacement)&0xFFFF for address in watched for displacement in range(-128,128)}
    prefixes.update({pair:constant_HL_candidates(flow,functions,bases,observed_pair=pair) for pair in ('IX','IY')})
    assert sorted((hit['region'],hit['instruction_prefix'][-1]['address'],hit['value'])
                  for hit in prefixes['HL']['candidates'])==expected
    assert all(not prefixes[pair]['candidates'] for pair in ('DE','BC','IX','IY'))
    return dict(original_instruction_positions_checked=checked,explicit_memory_accesses=[],
                literal_HL_loads=[dict(region=region,PC=pc,target=address) for region,pc,address in expected],
                signed_index_base_count=len(bases),constant_prefixes=prefixes,
                table_address_calculation_and_runtime_pointers_exhausted=False)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    layout_path = reports / 'MapLayoutWriteDomainsInspection.json'
    layout_bytes = layout_path.read_bytes()
    layout = json.loads(layout_bytes)
    # Повторное выполнение исходных доказательств доменов, без экспорта исходников и изменения прежнего отчёта.
    assert prove_layout_domains() == layout
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    functions_bytes = (reports / 'Functions.json').read_bytes()
    map_bytes = (reports / 'SourceMap.json').read_bytes()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256'] == layout['original_disk_sha256']
    assert layout['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert layout['functions_sha256'] == sha256(functions_bytes).hexdigest()
    assert layout['producer_sha256'] == sha256(Path(__file__).with_name('InspectMapLayoutWriteDomains.py').read_bytes()).hexdigest()
    assert layout['store_classifier_sha256'] == sha256(getsource(memory_store_kind).encode('utf-8')).hexdigest()
    entries = {row['slot']: row for row in manifest['entries']}
    physical = next(row for row in json.loads(map_bytes) if row['path'] == 'Source/Map/Data/ClipCornerState.asm')
    assert (physical['slot'], physical['offset'], physical['length'], physical['origin']) == (7, 0x1E39, 2, TARGET)
    offset = entries[7]['offset'] + physical['offset']
    assert disk[offset:offset + 2] == b'\0\0'
    assert disk[entries[7]['offset'] + TARGET_HIGH - 0xC000] == 0
    code = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'Map'
            for row in group['instructions']}
    absolute, hits, high_hits, stores = [], [], [], []
    # Проверка каждого исходного байта и ширины абсолютных записей, включая перекрывающий второй байт слова.
    for pc, row in sorted(code.items()):
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        kind = memory_store_kind(raw)
        if kind:
            stores.append(dict(PC=pc, kind=kind, operation=row['operation']))
        if kind != 'absolute_data':
            continue
        match = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|BC|DE|HL|SP|IX|IY)', row['operation'])
        assert match
        width = 1 if match[2] == 'A' else 2
        absolute.append(pc)
        written = {(int(match[1], 16) + n) & 65535 for n in range(width)}
        if TARGET in written:
            hits.append(pc)
        if TARGET_HIGH in written:
            high_hits.append(pc)
    assert stores == layout['store_sites']
    assert len(absolute) == 210 and not hits and not high_hits

    indirect_kinds = {'indirect_data', 'block_data', 'block_port_input'}
    indirect = [row for row in stores if row['kind'] in indirect_kinds]
    covered, selected, excluded = {}, [], []
    # Проверка каждого ранее доказанного домена именно относительно SeenFlags.
    for domain in layout['table_destination_domains']:
        low, high = domain['destination_interval']
        assert not low <= TARGET_HIGH <= high
        for site in domain['sites']:
            pc = site['PC']
            assert pc not in covered
            covered[pc] = domain['function']
            if low <= TARGET <= high:
                assert domain['function'] == 'MapClipCases'
                bit = re.fullmatch(r'SET ([0-3]),\(HL\)', code[pc]['operation'])
                assert bit
                before = [code[p] for p in sorted(code) if p < pc][-4:]
                start = max(i for i, row in enumerate(before) if row['operation'] == 'LD HL,#DE39')
                allowed = {f'BIT {n},(HL)' for n in range(4)}
                allowed |= {f'JP NZ,#{address:04X}' for address in (0xDAB0, 0xDABB, 0xDAC6, 0xDAD1)}
                assert all(row['operation'] in allowed for row in before[start + 1:])
                selected.append(dict(PC=pc, bit=int(bit[1]), target=TARGET,
                                     prefix=before[start:], assumptions=domain['assumptions']))
            else:
                excluded.append(dict(PC=pc, function=domain['function'], interval=[low, high]))
    low, high = layout['offset_loop_destination_interval']
    assert not low <= TARGET <= high and 0xCA3E not in covered
    assert not low <= TARGET_HIGH <= high
    covered[0xCA3E] = 'RefreshSecondaryPointOrder'
    excluded.append(dict(PC=0xCA3E, function='RefreshSecondaryPointOrder', interval=[low, high]))
    assert set(covered) == {row['PC'] for row in indirect} and len(indirect) == 162
    assert len(selected) == 20 and len(excluded) == 142
    assert all(sum(row['bit'] == bit for row in selected) == 5 for bit in range(4))

    # Расчёт замыкания по всем подмножествам четырёх SET, без утверждения геометрической достижимости каждой комбинации.
    closure_cases = 0
    for initial in range(256):
        for mask in range(16):
            result = initial | mask
            assert result & 0xF0 == initial & 0xF0
            assert result & initial == initial
            closure_cases += 1
    remaining = [row for row in stores if row['kind'] != 'absolute_data' and row['kind'] not in indirect_kinds]
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(), source_map_sha256=sha256(map_bytes).hexdigest(),
        layout_report_sha256=sha256(layout_bytes).hexdigest(), layout_domain_proofs_reexecuted=True,
        original_Map_instructions_checked=len(code), phase='original KARTA code with bank 1 selected',
        target=TARGET, physical_bank=1, initial_SeenFlags=0,
        absolute_store_sites=len(absolute), absolute_overlaps=hits,
        paired_dispatch_high_byte=TARGET_HIGH, paired_high_byte_initial_value=0,
        paired_high_byte_absolute_overlaps=high_hits,
        paired_high_byte_indirect_block_writers_conditionally_excluded=len(indirect),
        indirect_block_sites=len(indirect), other_indirect_block_sites_excluded=excluded,
        conditional_SET_writers=selected, closure_cases=closure_cases,
        original_absolute_and_prefix_scope=inspect_explicit_target_addresses(
            json.loads(flow_bytes),json.loads(functions_bytes),disk,entries,selected),
        conditional_nonstack_effect='SeenFlags_after=SeenFlags_before OR subset_of_0F',
        conditional_initial_zero_upper_nibble_remains_zero=True,
        conditional_index_39_ROM_target_upper_bound=[0, 15],
        all_16_ROM_targets_reachable_proved=False,
        all_16_masks_geometrically_reachable_proved=False,
        stack_or_other_store_sites_not_excluded=remaining,
        external_stack_overwrite_ROM_reload_IRQ_NMI_other_phases_generated_code_exhausted=False,
        original_domain_assumptions=[{key: row[key] for key in ('function', 'destination_interval', 'assumptions')}
                                     for row in layout['table_destination_domains']],
        offset_loop_assumptions=layout['assumptions'],
        global_unused_bits_or_authorial_purpose_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'MapSeenFlagsWriteDomainInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{len(absolute)} прямых и {len(indirect)} косвенных позиций, 20 SET младших битов, {len(remaining)} прочих позиций вне доказательства')
    return result


if __name__ == '__main__':
    inspect()
