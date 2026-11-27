"""Неявные стековые и абсолютные чтения сохранённых инструкций KARTA.

Документация: ../../../Docs/MapMarkerSprites.md#неявные-чтения-стека-и-абсолютные-адреса
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import inspect as python_inspect

from MarkerSpriteTables import RESOURCES
from InspectZ80 import decoder
from InspectInterfaceFlagAccessors import memory_store_kind

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    function_bytes = (reports / 'Functions.json').read_bytes()
    rows = next(group['instructions'] for group in json.loads(flow_bytes) if group['name'] == 'Map')
    functions = [row for row in json.loads(function_bytes) if row['region'] == 'Map']
    map_entry = entries[7]
    source = disk[map_entry['offset']:map_entry['offset'] + map_entry['length']]
    assert len(source) <= 0x4000
    memory = bytearray(65536)
    memory[0xC000:0xC000 + len(source)] = source
    instruction_decoder = decoder(memory)
    tails = {start + 16 * phase + offset for _, start in RESOURCES
             for phase in range(8) for offset in (14, 15)}
    assert len(tails) == 96
    stack_reads, absolute_reads, sp_assignments = [], [], []
    for row in rows:
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        decoded, *_ = instruction_decoder.disassemble(row['address'], row['address'] + 1, 'h')
        assert decoded.bytes == raw and decoded.operation == row['operation']
        operation = row['operation']
        owners = [function['path'] for function in functions
                  if function['slot'] == row['slot'] and function['offset'] <= row['offset'] < function['end_offset']]
        record = dict(PC=row['address'], operation=operation, hex=row['hex'], owners=owners)
        # Проверка всех программных инструкций, читающих слово по CPU-SP, условные RET включены как потенциальные чтения.
        if operation.startswith(('POP ', 'RET', 'EX (SP)')):
            assert owners, record
            stack_reads.append(dict(**record, word_addresses='SP, (SP+1)&65535',
                                    root_SP_or_saved_return_domain_proved=False))
        # Проверка фиксированных адресов чтения, включая загрузки SP из слова RasterStack.
        absolute = re.fullmatch(r'LD (A|BC|DE|HL|IX|IY|SP),\(#([0-9A-F]{4})\)', operation)
        if absolute:
            address = int(absolute[2], 16)
            width = 1 if absolute[1] == 'A' else 2
            addresses = [(address + byte) & 65535 for byte in range(width)]
            absolute_reads.append(dict(**record, source_addresses=addresses,
                                       intersects_phase_tail=bool(tails.intersection(addresses))))
        if operation.startswith(('LD SP,', 'INC SP', 'DEC SP')):
            sp_assignments.append(record)
    assert len(rows) == 4636 and len(stack_reads) == 261 and len(sp_assignments) == 10
    assert not any(row['intersects_phase_tail'] for row in absolute_reads)
    # Проверка всего исходного тела абсолютного чтения, зарегистрированная запись могла бы менять не только адрес, но и opcode.
    modified_bytes = (reports / 'ModifiedCode.json').read_bytes()
    modifications = [row for row in json.loads(modified_bytes) if row.get('target_slot') == 7]
    assert len(modifications) == 112 and all(row['target_region'] == 'Map' and row['target_bank'] == 1 for row in modifications)
    original_flow = json.loads(flow_bytes)
    writer_code = {(group['name'], row['address']): row for group in original_flow for row in group['instructions']}
    mutation_sites = []
    for modification in modifications:
        writer = writer_code[(modification['region'], modification['writer'])]
        assert (writer['slot'], writer['offset']) == (modification['writer_slot'], modification['writer_offset'])
        raw = bytes.fromhex(writer['hex'])
        offset = entries[writer['slot']]['offset'] + writer['offset']
        assert disk[offset:offset + len(raw)] == raw
        direct = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|BC|DE|HL|SP|IX|IY)', writer['operation'])
        if direct:
            assert int(direct[1], 16) == modification['target']
            assert modification['size'] == (1 if direct[2] == 'A' else 2)
        mutation_sites.append(dict(region=modification['region'], PC=writer['address'],
                                   writer_operation=writer['operation'], target=modification['target'],
                                   size=modification['size'], target_instruction=modification['target_instruction'],
                                   literal_destination_checked=direct is not None))
    intersections = []
    for read in absolute_reads:
        instruction_bytes = set(range(read['PC'], read['PC'] + len(bytes.fromhex(read['hex']))))
        for writer in mutation_sites:
            overlap = instruction_bytes.intersection(range(writer['target'], writer['target'] + writer['size']))
            if overlap:
                intersections.append(dict(read_PC=read['PC'], writer=writer, bytes=sorted(overlap)))
    assert not intersections
    assert all(row['literal_destination_checked'] for row in mutation_sites)
    # Независимый перечень прямых LD-писателей самой Map, отсутствие пересечения не выводится из полноты реестра.
    direct_stores = []
    absolute_instruction_bytes = {address for read in absolute_reads
                                  for address in range(read['PC'], read['PC'] + len(bytes.fromhex(read['hex'])))}
    for row in rows:
        direct = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|BC|DE|HL|SP|IX|IY)', row['operation'])
        if direct:
            target = int(direct[1], 16)
            size = 1 if direct[2] == 'A' else 2
            overlap = absolute_instruction_bytes.intersection((target + byte) & 65535 for byte in range(size))
            assert not overlap, (row, overlap)
            direct_stores.append(dict(PC=row['address'], target=target, size=size))
    # Сопоставление уже разобранных косвенных и блочных назначений с телами абсолютных чтений.
    domains_path = reports / 'MapLayoutWriteDomainsInspection.json'
    domains_bytes = domains_path.read_bytes()
    evidence = json.loads(domains_bytes)
    assert evidence['passed'] and evidence['original_disk_sha256'] == manifest['sha256']
    assert evidence['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert evidence['functions_sha256'] == sha256(function_bytes).hexdigest()
    assert evidence['producer_sha256'] == sha256(Path(__file__).with_name('InspectMapLayoutWriteDomains.py').read_bytes()).hexdigest()
    assert evidence['store_classifier_sha256'] == sha256(python_inspect.getsource(memory_store_kind).encode('utf-8')).hexdigest()
    assert evidence['all_registered_Map_indirect_block_sites_conditionally_accounted_for']
    assert not evidence['remaining_indirect_sites']
    reused_domains = []
    covered_stores = set()
    for domain in evidence['table_destination_domains']:
        low, high = domain['destination_interval']
        assert not any(low <= address <= high for address in absolute_instruction_bytes)
        sites = [row['PC'] for row in domain['sites']]
        covered_stores.update(sites)
        reused_domains.append(dict(function=domain['function'], sites=sites,
                                  destination_interval=[low, high], intersects_absolute_read_code=False))
    low, high = evidence['offset_loop_destination_interval']
    assert not any(low <= address <= high for address in absolute_instruction_bytes)
    covered_stores.add(0xCA3E)
    original_stores = {row['address'] for row in rows
                       if memory_store_kind(bytes.fromhex(row['hex'])) in ('indirect_data', 'block_data')}
    assert covered_stores == original_stores == {row['PC'] for row in evidence['excluded_indirect_sites']}
    assert len(covered_stores) == 162
    # Расчёт всех числовых SP, при которых двухбайтовое чтение захватило бы хотя бы один байт хвостов в окне банка 1.
    possible_sp = sorted(tails | {((address - 1) & 65535) for address in tails})
    assert len(possible_sp) == 144
    assert all((sp in possible_sp) == bool(tails.intersection((sp, (sp + 1) & 65535)))
               for sp in range(65536))
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
                functions_sha256=sha256(function_bytes).hexdigest(),
                marker_table_source_sha256=sha256(Path(__file__).with_name('MarkerSpriteTables.py').read_bytes()).hexdigest(),
                decoder_source_sha256=sha256((ROOT / 'Tools/Disasm/InspectZ80.py').read_bytes()).hexdigest(),
                all_instruction_operations_redecoded_from_original=True,
                original_Map_instruction_positions_checked=len(rows), phase_tail_bytes=len(tails),
                implicit_stack_read_positions=len(stack_reads),
                stack_read_kinds=dict(Counter(row['operation'].split()[0] for row in stack_reads)),
                stack_reads=stack_reads, fixed_absolute_reads=absolute_reads,
                all_original_absolute_read_operands_outside_marker_tails=True,
                runtime_absolute_operand_modifications_excluded=False,
                modified_code_sha256=sha256(modified_bytes).hexdigest(),
                registered_Map_mutation_sites=mutation_sites,
                registered_mutations_intersecting_absolute_read_instructions=intersections,
                registered_mutation_exclusion_is_not_global_code_immutability=True,
                all_Map_direct_absolute_LD_store_positions=direct_stores,
                all_Map_direct_absolute_LD_stores_outside_absolute_read_instructions=True,
                indirect_block_stack_other_phase_writes_and_initial_loads_excluded=False,
                reused_write_domain_report_sha256=sha256(domains_bytes).hexdigest(),
                reused_table_domains_vs_absolute_read_code=reused_domains,
                offset_loop_destination_interval=[low, high],
                all_162_Map_indirect_block_sites_conditionally_outside_absolute_read_code=True,
                reused_writer_preconditions_remain_required=True,
                explicit_SP_assignment_positions=sp_assignments,
                conservative_possible_tail_word_SP_values=possible_sp,
                conservative_SP_values_count=len(possible_sp), all_65536_word_starts_checked=True,
                SP_values_are_address_conditions_not_reachability_witnesses=True,
                actual_incoming_SP_saved_SP_return_targets_or_global_tail_nonuse_proved=False,
                other_phases_generated_code_opcode_fetch_and_hardware_interrupt_reads_exhausted=False,
                independent_phase_tail_format_role_proved=False,
                CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/MapImplicitReadFrontierInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: result[key] for key in ('passed', 'implicit_stack_read_positions',
                                                 'conservative_SP_values_count')}))
