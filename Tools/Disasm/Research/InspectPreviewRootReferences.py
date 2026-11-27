"""Прямые числовые кандидаты обращений к странице C500, без смешивания банков.

Документация: ../../../Docs/PreviewRootSamples.md#прямые-числовые-кандидаты
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectCharacterCoordinateAbsoluteAccesses import touched

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def preserves_h(operation):
    """Только встреченные формы, гарантированно сохраняющие старший байт HL."""
    return operation in {'LD L,A', 'LD L,B', 'LD A,L', 'LD A,(HL)',
                         'LD B,(HL)', 'LD C,(HL)', 'LD D,A', 'LD IXL,A',
                         'LD IYL,A', 'LD IYH,A', 'NEG', 'XOR A',
                         'LD A,#7F', 'ADD A,#40'} or bool(re.fullmatch(
                             r'LD A,\(#[0-9A-F]{4}\)|LD \(#[0-9A-F]{4}\),A', operation))


def sine_read_domains(flow):
    rows = next(region['instructions'] for region in flow if region['name'] == 'D3D')
    domains = []
    # Проверка, что потенциальный перенос в H или передача управления не проходят белый список.
    rejected_controls = ['INC H', 'INC HL', 'ADD HL,DE', 'LD H,A', 'POP HL',
                         'EX DE,HL', 'EXX', 'CALL #EF95', 'JP #EF95', 'LD A,(DE)']
    assert all(not preserves_h(operation) for operation in rejected_controls)
    assert all(preserves_h(operation) for operation in ('LD L,A', 'ADD A,#40', 'LD A,(HL)'))
    for index, first in enumerate(rows):
        if first['operation'] != 'LD H,#C4':
            continue
        expected_pc = first['address'] + len(bytes.fromhex(first['hex']))
        body, reads, writes = [], [], []
        for row in rows[index + 1:]:
            # Проверка физической непрерывности до первого изменения H либо возврата.
            assert row['address'] == expected_pc
            operation = row['operation']
            if operation == 'RET' or operation.startswith('LD H,'):
                last = row
                break
            assert preserves_h(operation), (row['address'], operation)
            if operation in ('LD A,(HL)', 'LD B,(HL)', 'LD C,(HL)'):
                reads.append(row['address'])
            write = re.fullmatch(r'LD \(#([0-9A-F]{4})\),A', operation)
            if write:
                writes.append(int(write[1], 16))
            body.append(dict(PC=row['address'], operation=operation, original_hex=row['hex']))
            expected_pc += len(bytes.fromhex(row['hex']))
        else:
            raise AssertionError('Не найдена граница последовательности чтений синусоиды')
        # Исключение самомодификации проверяемой последовательности её собственными записями.
        code_end = last['address'] + len(bytes.fromhex(last['hex']))
        assert not any(first['address'] <= address < code_end for address in writes)
        domains.append(dict(load_H_PC=first['address'], H=0xC4, instructions=body,
            read_PCs=reads, address_domain=[0xC400, 0xC4FF],
            stop_PC=last['address'], stop_operation=last['operation'],
            original_sequential_execution_and_no_external_register_or_code_change_required=True))
    assert [(row['load_H_PC'], len(row['read_PCs'])) for row in domains] == [
        (0xD824, 2), (0xEF6B, 2), (0xEF95, 6)]
    return dict(domains=domains, indirect_read_positions=10,
        rejected_H_or_control_flow_changes=rejected_controls,
        all_D3D_indirect_read_positions_covered=False,
        CPU_execution=False)


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    functions_bytes = (REPORTS / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    watched = set(range(0xC500, 0xC600))
    # Проверка обеих границ страницы, включая слово, начинающееся перед таблицей.
    controls = [('LD A,(#C500)', [0xC500]), ('LD (#C5FF),A', [0xC5FF]),
                ('LD HL,(#C4FF)', [0xC500]), ('LD (#C5FF),SP', [0xC5FF]),
                ('LD A,(#C4FF)', []), ('LD (#C600),HL', []),
                ('IN A,(#C500)', []), ('LD HL,#C500', [])]
    for operation, expected in controls:
        assert touched(operation, watched) == expected
    references, counts, branches = [], {}, {}
    flow = json.loads(flow_bytes)
    for region in flow:
        name = region['name']
        counts[name] = len(region['instructions'])
        branches[name] = 0
        for row in region['instructions']:
            # Сверка исходных инструкций, независимо от наличия числового совпадения.
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            operation = row['operation']
            addresses = touched(operation, watched)
            kind = 'absolute_memory' if addresses else None
            if re.fullmatch(r'LD (?:HL|DE|BC|IX|IY|SP),#C5[0-9A-F]{2}', operation):
                kind = 'immediate_pair'
            if re.fullmatch(r'LD (?:A|B|C|D|E|H|L),#C5', operation):
                kind = 'immediate_byte'
            # Подсчёт прямых переходов отдельно от чтения памяти и загрузки указателя.
            if re.fullmatch(r'(?:JP|JR|CALL) (?:(?:NZ|Z|NC|C|PO|PE|P|M),)?#C5[0-9A-F]{2}', operation):
                branches[name] += 1
            if kind is None:
                continue
            owners = [item for item in functions if item['region'] == name
                      and item['offset'] <= row['offset'] < item['end_offset']]
            references.append(dict(region=name, PC=row['address'], slot=row['slot'],
                file_offset=row['offset'], operation=operation, original_hex=row['hex'],
                kind=kind, touched_addresses=addresses,
                containing_functions=[dict(name=item['name'], path=item['path']) for item in owners],
                physical_bank_not_inferred=True))
    # Проверка фактического состава совпадений, без присвоения им банка таблицы корней.
    assert len(references) == 20 and sum(counts.values()) == 50959
    assert sum(row['kind'] == 'absolute_memory' for row in references) == 15
    pointers = [row for row in references if row['kind'] == 'immediate_pair']
    assert [(row['region'], row['PC']) for row in pointers] == [
        ('Controls', pc) for pc in (0xCAB3, 0xCAE3, 0xCB00, 0xCB9A, 0xCC75)]
    assert all(row['operation'].startswith('LD (#C5') for row in references
               if row['kind'] == 'absolute_memory')
    assert not any(row['region'] == 'D3D' for row in references)
    assert branches['D3D'] == 0
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        absolute_classifier_sha256=sha256((ROOT / 'Tools/Disasm/Research/InspectCharacterCoordinateAbsoluteAccesses.py').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(),
        checked_instruction_counts=counts, direct_branch_candidate_counts=branches,
        watched_virtual_page=[0xC500, 0xC5FF], classifier_controls=controls,
        references=references, D3D_direct_candidates=0,
        conditional_sine_read_domains=sine_read_domains(flow),
        D3D_computed_indirect_block_stack_and_generated_accesses_excluded=False,
        other_region_runtime_bank_ownership_proved=False,
        original_table_unused_proved=False, CPU_execution=False,
        assembly_executed=False, native_execution=False)
    (REPORTS / 'PreviewRootReferencesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('50959 исходных инструкций, 20 числовых кандидатов, прямых кандидатов D3D нет.')
    return result


if __name__ == '__main__':
    inspect()
