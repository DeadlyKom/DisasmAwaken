"""Области обращений префикса выбора станционного шаблона, без запуска CPU.

Документация: ../../../Docs/ActionSpawnPhysicalRows.md#области-обращений-префикса-выбора
"""
import json
import re
from hashlib import sha256

from CheckIntro import ROOT
from CheckActionParameterActivation import flat_action
from CheckControlsTextQueue import base_memory


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    functions = json.loads((reports / 'Functions.json').read_bytes())
    specifications = (
        ('Action', 0x7859, 0x78A1),
        ('Action', 'Source/Action/SelectMemoryPage.asm'),
        ('Action', 'Source/Action/ClassifyCoordinateRegion.asm'),
        ('Controls', 'Source/Controls/BuildSeededIndices.asm'),
        ('Controls', 'Source/Controls/StepWordRandom.asm'))
    memories = {'Action': flat_action(), 'Controls': base_memory()}
    code = {}
    regions = []
    # Проверка каждого тела и его непрерывности по физическим байтам исходного TRD.
    for specification in specifications:
        region = specification[0]
        if len(specification) == 3:
            start, end = specification[1:]
            selected = [row for group in flow if group['name'] == region
                        for row in group['instructions'] if start <= row['address'] < end]
        else:
            owners = [row for row in functions if row['path'] == specification[1] and row['region'] == region]
            assert len(owners) == 1
            owner = owners[0]
            selected = [row for group in flow if group['name'] == region
                        for row in group['instructions'] if row['slot'] == owner['slot']
                        and owner['offset'] <= row['offset'] < owner['end_offset']]
            start = selected[0]['address']
            end = selected[-1]['address'] + len(bytes.fromhex(selected[-1]['hex']))
        cursor = start
        for row in selected:
            assert row['address'] == cursor and cursor not in code
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert raw == disk[offset:offset + len(raw)]
            assert raw == bytes(memories[region][cursor:cursor + len(raw)])
            code[cursor] = row
            cursor += len(raw)
        assert cursor == end
        regions.append(dict(region=region, start=start, end=end, instructions=len(selected)))

    # Проверка ветви TemplateMode=0 и точного преобразования результата L в указатель.
    assert [code[pc]['operation'] for pc in (0x7859, 0x785C, 0x785D)] == [
        'LD A,(#9B83)', 'AND A', 'JP NZ,#799B']
    pointer_ops = [code[pc]['operation'] for pc in sorted(code) if 0x7892 <= pc < 0x78A1]
    assert pointer_ops == ['DEC L', 'LD H,#00', 'ADD HL,HL', 'LD DE,#7799',
                           'ADD HL,DE', 'LD A,(HL)', 'INC HL', 'LD IXL,A', 'LD A,(HL)', 'LD IXH,A']
    # Проверка всех возможных выходных байтов генератора, L всегда лежит в 1..16.
    index_ops = [code[pc]['operation'] for pc in sorted(code) if 0xDEC2 <= pc <= 0xDEC9]
    assert index_ops == ['CPL', 'LD E,A', 'AND #3C', 'RRCA', 'RRCA', 'INC A', 'LD L,A']
    indices = {((value & 0x3C) >> 2) + 1 for value in range(256)}
    assert indices == set(range(1, 17))
    assert all(not re.match(r'(?:LD|INC|DEC) L\b', code[pc]['operation'])
               for pc in code if 0xDECA <= pc <= 0xDEDB)
    assert [code[pc]['operation'] for pc in (0x7884, 0x7886, 0x788A, 0x788D, 0x788F)] == [
        'LD A,#11', 'CALL #AB1B', 'CALL #DE9A', 'LD A,#10', 'CALL #AB1B']
    assert [code[pc]['operation'] for pc in sorted(code) if 0xAB1B <= pc <= 0xAB22] == [
        'PUSH BC', 'LD BC,#7FFD', 'OUT (C),A', 'POP BC', 'RET']

    reads, writes, calls, stack_sites = set(), set(), [], []
    memory_operations = []
    # Классификация всех команд, неявные блочные обращения и изменение SP не допускаются.
    memoryless = {'LD', 'AND', 'XOR', 'OR', 'INC', 'DEC', 'ADD', 'ADC', 'CP',
                  'EXX', 'EX', 'CPL', 'RRCA', 'RLCA'}
    widths = {'A': 1, 'HL': 2, 'DE': 2, 'BC': 2}
    for pc, row in sorted(code.items()):
        operation = row['operation']
        if operation.startswith('CALL '):
            target = int(operation[6:], 16)
            assert target in (0xAB1B, 0xDE9A, 0x6E2B, 0xDD5D) and target in code
            calls.append(dict(address=pc, target=target))
            stack_sites.append(pc)
        elif operation.startswith(('JP ', 'JR ', 'DJNZ ')):
            target = int(operation.rsplit('#', 1)[1], 16)
            assert target in code or (pc == 0x785D and target == 0x799B)
        elif operation.startswith(('PUSH ', 'POP ', 'RET')):
            assert operation in ('PUSH BC', 'POP BC', 'RET', 'RET C', 'RET NC')
            stack_sites.append(pc)
        elif operation == 'OUT (C),A':
            assert pc == 0xAB1F
        elif operation in ('LD A,(HL)',):
            assert pc in (0x789A, 0x789E)
            reads.update(range(0x7799, 0x77B9))
            memory_operations.append(dict(address=pc, operation=operation, domain='template_pointer_words'))
        elif '(' in operation:
            load = re.fullmatch(r'LD (A|HL|DE|BC),\(#([0-9A-F]{4})\)', operation)
            store = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC)', operation)
            assert load or store, (pc, operation)
            address = int((load[2] if load else store[1]), 16)
            width = widths[load[1] if load else store[2]]
            (reads if load else writes).update(range(address, address + width))
            memory_operations.append(dict(address=pc, operation=operation, domain=[address, address + width]))
        else:
            assert operation.split()[0] in memoryless and 'SP' not in operation, (pc, operation)

    # Проверка исходных указателей и обоих байтов каждого физического ограничителя.
    action = memories['Action']
    source_map = json.loads((reports / 'SourceMap.json').read_bytes())
    tables = [row for row in source_map if row['path'] == 'Source/Action/Data/SpawnTemplates.asm']
    assert len(tables) == 1
    table = tables[0]
    assert (table['slot'], table['length'], table['origin']) == (17, 192, 0x7799)
    physical = entries[17]['offset'] + table['offset']
    assert bytes(action[0x7799:0x7859]) == disk[physical:physical + 192]
    pointers = [action[0x7799 + 2*i] + 256*action[0x779A + 2*i] for i in range(16)]
    assert len(set(pointers)) == 16
    end_bytes = {pointer + offset for pointer in pointers for offset in (8, 9)}
    assert all(action[pointer + 8:pointer + 10] == [255, 128] for pointer in pointers)
    assert not end_bytes & (reads | writes)
    assert reads == set(range(0x7799, 0x77B9)) | set(range(0x9B15, 0x9B19)) | {
        0x9B83, 0x9B78, 0x9B79, 0x9B7B, 0x9B7C, 0x9B7E, 0x9B7F,
        0x9BC1, 0x9BC2, 0x9BC3, 0x9BC4, 0x9BC5}
    assert writes == set(range(0x9B15, 0x9B19)) | {0x9B82, 0x9B83, 0x792E}
    return dict(passed=True, method='static_memory_operand_domains_and_selector_index_range',
                original_disk_sha256=manifest['sha256'], regions=regions,
                original_instructions_checked=len(code), original_table_bytes_checked=192,
                memory_operations=memory_operations,
                data_read_domain=sorted(reads), data_write_domain=sorted(writes),
                call_sites=calls, stack_instruction_sites=stack_sites,
                index_domain=sorted(indices), pointer_words_file_addresses=[0x7799, 0x77B9],
                original_template_pointers=pointers, end_bytes=sorted(end_bytes),
                end_low_and_high_bytes_excluded_from_prefix_data_accesses=True,
                scope='TemplateMode=0, selector prefix and its four transitive helpers',
                stack_nonalias_required=True, instruction_fetches_not_data_reads=True,
                original_code_and_pointer_table_required=True, interrupts_excluded=True,
                other_TemplateMode_branch_executed=False, CPU_execution=False,
                global_low_byte_unusedness_proved=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = inspect()
    (ROOT / 'Tools/Disasm/Reports/SpawnTemplateSelectorAccessDomainsInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: report[key] for key in ('passed', 'original_instructions_checked',
        'index_domain', 'end_low_and_high_bytes_excluded_from_prefix_data_accesses',
        'global_low_byte_unusedness_proved', 'assembly_executed')}, indent=2))
