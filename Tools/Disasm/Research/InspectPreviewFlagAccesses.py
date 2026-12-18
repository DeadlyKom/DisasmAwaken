"""Полный поиск явных адресных обращений к рабочим Flags D3D.

Документация: ../../../Docs/PreviewQueue.md#явные-адресные-обращения-к-flags
"""
from collections import Counter, deque
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from InspectZ80 import decoder
from CheckMapCharacterTextIdentity import constant_HL_candidates


ROOT = Path(__file__).resolve().parents[3]
EXPECTED = {
    0xD54E: 'compose_base', 0xED07: 'orientation_seed',
    0xED45: 'join_model_bit7', 0xEE38: 'compare_head_bit7',
    0xEE66: 'compare_next_bit7', 0xEEE7: 'pack_full_word',
    0xEEFF: 'unpack_full_word', 0xEF30: 'matrix_argument',
    0xEF5E: 'model_matrix_base',
}


def matrix_pointer_domains(code, functions):
    """Проверка H и IY по всем рёбрам исходного CFG, без предположений об углах."""
    names = ('BuildPreviewModelMatrix', 'ComposePreviewMatrix')
    targets = (0xD518, 0xD525, 0xD532, 0xD53F)
    helpers = {}
    for target in targets:
        fn = next(fn for fn in functions if fn['region'] == 'D3D' and fn['address'] == target)
        rows = [row for row in code.values() if fn['offset'] <= row['offset'] < fn['end_offset']]
        register = {0xD518: 'E', 0xD525: 'B', 0xD532: 'C', 0xD53F: 'D'}[target]
        # Полный код помощника меняет L, но сохраняет H и IY, вложенных вызовов нет.
        expected = ('SRA A', f'LD L,{register}', 'SRA L', 'SUB L', 'LD L,A',
                    f'ADD A,{register}', 'LD E,(HL)', 'LD L,A', 'LD A,(HL)', 'SUB E', 'RET')
        assert tuple(row['operation'] for row in rows) == expected
        helpers[target] = dict(source=fn['path'], instructions=len(rows),
                               reads=[row['address'] for row in rows if '(HL)' in row['operation']])
    results = []
    for name in names:
        fn = next(fn for fn in functions if fn['region'] == 'D3D' and fn['name'] == name)
        rows = {pc: row for pc, row in code.items() if fn['offset'] <= row['offset'] < fn['end_offset']}
        pending = deque([(fn['address'], None, None, None)])
        visited = set()
        reads = set()
        calls = set()
        while pending:
            state = pending.popleft()
            if state in visited:
                continue
            visited.add(state)
            pc, high, low, iy = state
            row = rows[pc]
            op = row['operation']
            following = pc + len(bytes.fromhex(row['hex']))
            # Неизвестное изменение H/HL нельзя молча принять за сохранение страницы.
            if re.search(r'\b(?:H|HL)\b', op):
                assert op in ('LD HL,#CEFA', 'LD H,#C4', 'LD H,#C3', 'BIT 0,(HL)',
                              'LD A,(HL)', 'LD B,(HL)', 'LD C,(HL)'), (name, hex(pc), op)
            # Явные обмены и блочные операции отсутствуют, они требуют другого переноса состояния.
            assert not op.startswith(('EX', 'LDI', 'LDD', 'INI', 'IND', 'OUTI', 'OUTD'))
            assert not re.search(r'\((?:BC|DE|SP|IX)(?:\)|[+-])', op)
            if op == 'LD HL,#CEFA':
                high, low = 0xCE, 0xFA
            elif op.startswith('LD H,#'):
                high = int(op.split('#')[1], 16)
            elif op.startswith('LD L,'):
                low = None
            if 'IY' in op:
                assert op in ('LD IY,#CEFA', 'BIT 0,(IY+#00)', 'LD A,IYH', 'LD A,IYL',
                              'LD E,IYH', 'LD E,IYL', 'LD IYH,A', 'LD IYL,A'), (name, hex(pc), op)
                if op == 'LD IY,#CEFA':
                    iy = 0xCEFA
                elif op in ('LD IYH,A', 'LD IYL,A'):
                    iy = None
            if '(HL)' in op:
                if op == 'BIT 0,(HL)':
                    assert (high, low) == (0xCE, 0xFA)
                    reads.add((pc, 'Flags_bit0', 0xCEFA, 0xCEFA))
                else:
                    assert high == 0xC4, (name, hex(pc), high)
                    reads.add((pc, 'sine_table', high * 256, high * 256 + 255))
            if op == 'BIT 0,(IY+#00)':
                assert iy == 0xCEFA
                reads.add((pc, 'Flags_bit0', iy, iy))
            # Все CALL замыкаются на целиком проверенные помощники, H и IY сохраняются.
            if op.startswith('CALL '):
                target = int(op.split('#')[1], 16)
                assert op == f'CALL #{target:04X}' and target in helpers and high == 0xC3
                calls.add((pc, target))
                for reader in helpers[target]['reads']:
                    reads.add((reader, 'product_table', 0xC300, 0xC3FF))
                low = None
            if op == 'RET':
                continue
            # Условия не ограничиваются данными фикстуры, исследуются оба ребра каждой развилки.
            branch = re.fullmatch(r'(?:JP|JR) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', op)
            if branch:
                target = int(branch[2], 16)
                assert target in rows
                pending.append((target, high, low, iy))
                if branch[1] is None:
                    continue
            else:
                assert not op.startswith(('JP ', 'JR ', 'RET ', 'DJNZ'))
            assert following in rows, (name, hex(pc), op)
            pending.append((following, high, low, iy))
        assert {state[0] for state in visited} == set(rows), (name, 'unvisited_instructions')
        results.append(dict(source=fn['path'], instructions=len(rows),
                            abstract_states=len(visited), all_instruction_positions_reached=True,
                            all_conditional_edges_included=True,
                            indirect_reads=[dict(PC=pc, role=role, first=first, last=last)
                                            for pc, role, first, last in sorted(reads)],
                            calls=[dict(PC=pc, target=target) for pc, target in sorted(calls)]))
    return dict(method='H_low_and_IY_abstract_domains_on_original_CFG', procedures=results,
                helper_summaries=helpers, all_angles_and_coefficients_unrestricted=True,
                explicit_stack_and_absolute_operand_aliases_not_modelled=True,
                opcode_bytes_and_pointer_constants_unchanged_required=True,
                lookup_tables_and_instruction_stream_available_required=True,
                coefficient_immediates_may_vary_within_original_opcodes=True,
                separate_external_stack_required=True,
                full_register_or_undocumented_flag_equivalence_proved=False)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    inputs = {name: (reports / name).read_bytes() for name in ('ControlFlow.json', 'Functions.json')}
    flow = json.loads(inputs['ControlFlow.json'])
    functions = json.loads(inputs['Functions.json'])
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    references = []
    checked = Counter()
    node_flags = set(range(0xC701, 0xC7FC, 14))
    assert len(node_flags) == 18
    node_absolute_references = []
    node_literal_pointers = []
    page_loads = []
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            # Сначала сверяется физический источник каждой декодированной инструкции.
            assert disk[offset:offset + len(raw)] == raw
            checked[group['name']] += 1
            if re.fullmatch(r'LD (?:H|D|B|IXH|IYH),#(?:C7|CE)',row['operation']):
                page_loads.append(dict(region=group['name'],PC=row['address'],operation=row['operation']))
            operand = absolute_operand(raw)
            if operand is None:
                continue
            mode, address, width = operand
            touched_nodes = sorted(node_flags.intersection((address + i) & 0xFFFF for i in range(width)))
            if touched_nodes:
                node_absolute_references.append(dict(region=group['name'], PC=row['address'],
                    operation=row['operation'], width=width, touched_nodes=touched_nodes))
            if mode == 'immediate_word' and address in node_flags:
                node_literal_pointers.append(dict(region=group['name'], PC=row['address'],
                    operation=row['operation'], target=address))
            if not ((mode == 'immediate_word' and address == 0xCEFA)
                    or (mode != 'immediate_word' and address <= 0xCEFA < address + width)):
                continue
            owners = [fn for fn in functions if fn['region'] == group['name']
                      and fn['slot'] == row['slot'] and fn['offset'] <= row['offset'] < fn['end_offset']]
            assert len(owners) == 1
            references.append(dict(region=group['name'], PC=row['address'], slot=row['slot'],
                                   file_offset=row['offset'], hex=row['hex'], mode=mode,
                                   source=owners[0]['path'], role=EXPECTED.get(row['address'])))
    assert len(references) == len(EXPECTED)
    assert {row['PC'] for row in references} == set(EXPECTED)
    assert all(row['region'] == 'D3D' and row['slot'] == 6 for row in references)
    assert sum(checked.values()) == 50959
    assert not node_absolute_references and not node_literal_pointers
    assert [(row['region'],row['PC'],row['operation']) for row in page_loads] == [
        ('D3D',0xEE33,'LD IXH,#C7'),('D3D',0xEE5A,'LD IYH,#C7'),('D3D',0xEE9C,'LD H,#C7'),
        ('D3D',0xEEB4,'LD H,#C7'),('D3D',0xEEC3,'LD H,#C7'),('D3D',0xEEF4,'LD H,#C7')]
    signed_prefixes = {}
    for label,addresses in (('working_flags',{0xCEFA}),('node_flags',node_flags)):
        bases = {(address-displacement)&0xFFFF for address in addresses for displacement in range(-128,128)}
        prefixes = {pair:constant_HL_candidates(flow,functions,bases,observed_pair=pair) for pair in ('IX','IY')}
        expected = [('D3D',0xCEFA,0xD54E)] if label=='working_flags' else []
        assert not prefixes['IX']['candidates']
        assert [(hit['region'],hit['value'],hit['instruction_prefix'][-1]['address'])
                for hit in prefixes['IY']['candidates']]==expected
        signed_prefixes[label] = dict(possible_base_count=len(bases),constant_prefixes=prefixes)
    # Словное чтение с базы узла захватывает Flags вторым байтом.
    assert absolute_operand(bytes.fromhex('2A00C7')) == ('read', 0xC700, 2)
    assert node_flags.intersection(range(0xC700, 0xC702)) == {0xC701}
    code = {row['address']: row for group in flow if group['name'] == 'D3D'
            for row in group['instructions']}

    def fragment(start, operations):
        rows = []
        pc = start
        for operation in operations:
            row = code[pc]
            assert row['operation'] == operation, (hex(pc), row['operation'], operation)
            rows.append(dict(PC=pc, operation=operation, hex=row['hex']))
            pc += len(bytes.fromhex(row['hex']))
        return rows

    paths = dict(
        seed=fragment(0xECFA, ('LD A,(#C220)', 'LD B,A', 'LD A,(#C21E)', 'OR B',
                              'LD A,#01', 'JR Z,#ED07', 'XOR A', 'LD (#CEFA),A')),
        join=fragment(0xED42, ('LD A,B', 'AND #80', 'LD HL,#CEFA', 'OR (HL)', 'LD (HL),A')),
        head=fragment(0xEE38, ('LD A,(#CEFA)', 'OR (IX+#01)', 'JP M,#EE4F')),
        following=fragment(0xEE66, ('LD A,(#CEFA)', 'OR (IY+#01)', 'JP M,#EE81')),
        pack=fragment(0xEEE7, ('LD HL,(#CEFA)', 'PUSH HL', 'JP #ECAE')),
        unpack=fragment(0xEEF9, ('PUSH HL', 'INC L', 'LD E,(HL)', 'INC L',
                                'LD D,(HL)', 'INC L', 'LD (#CEFA),DE')),
        argument=fragment(0xEF30, ('LD HL,#CEFA', 'CALL #EF5E', 'CALL #D54C')),
        matrix=fragment(0xEF5E, ('LD HL,#CEFA', 'BIT 0,(HL)', 'JR Z,#EF92')),
        compose_base=fragment(0xD54E, ('LD IY,#CEFA', 'BIT 0,(IY+#00)', 'JR Z,#D560')))
    compose = next(fn for fn in functions if fn['path'] == 'Source/D3D/ComposePreviewMatrix.asm')
    indexed_tests = [dict(PC=row['address'], hex=row['hex'], operation=row['operation'])
                     for row in code.values() if compose['offset'] <= row['offset'] < compose['end_offset']
                     and bytes.fromhex(row['hex'])[:3] == bytes.fromhex('fdcb00')]
    assert len(indexed_tests) == 8
    assert all(row['hex'].lower() == 'fdcb0046' for row in indexed_tests)

    entry = entries[6]
    payload = disk[entry['offset']:entry['offset'] + entry['length']]
    assert all(payload[address - 0xC000] == 0 for address in node_flags)
    word_matches = []
    for offset in range(len(payload) - 1):
        if payload[offset:offset + 2] != bytes.fromhex('face'):
            continue
        owners = [row for row in references if row['file_offset'] <= offset
                  and offset + 2 <= row['file_offset'] + len(bytes.fromhex(row['hex']))]
        assert len(owners) == 1, ('unclassified_literal_word', offset)
        word_matches.append(dict(file_offset=offset, owner_PC=owners[0]['PC']))
    assert len(word_matches) == 9
    source_paths = {row['source'] for row in references}
    # Граф матриц строится по заново декодированным физическим байтам, не только строкам реестра.
    memory = bytearray(65536)
    memory[0xC000:0xC000 + len(payload)] = payload
    original_decoder = decoder(memory)
    matrix_names = ('BuildPreviewModelMatrix', 'ComposePreviewMatrix', 'LookupPreviewProductE',
                    'LookupPreviewProductB', 'LookupPreviewProductC', 'LookupPreviewProductD')
    matrix_functions = [fn for fn in functions if fn['region'] == 'D3D' and fn['name'] in matrix_names]
    redecoded = 0
    for pc, row in code.items():
        if not any(fn['offset'] <= row['offset'] < fn['end_offset'] for fn in matrix_functions):
            continue
        raw = bytes.fromhex(row['hex'])
        decoded = original_decoder.disassemble(pc, pc + len(raw), 'h')
        assert len(decoded) == 1 and decoded[0].bytes == raw and decoded[0].operation == row['operation']
        redecoded += 1
    assert redecoded == 442
    matrix_domains = matrix_pointer_domains(code, functions)
    matrix_domains['physical_instructions_redecoded'] = redecoded
    # Отрицательный контроль пропускает выбор страницы синусоиды на общей ветви.
    changed = dict(code)
    changed[0xEF63] = dict(code[0xEF63], operation='JR Z,#EF97', hex='2832')
    try:
        matrix_pointer_domains(changed, functions)
    except AssertionError as error:
        assert error.args == (('BuildPreviewModelMatrix', '0xef98', 0xCE),), error.args
    else:
        raise AssertionError('Пропуск LD H,#C4 не обнаружен анализом доменов')
    matrix_domains['negative_control_skipping_sine_page_selection_rejected'] = True
    source_paths.update(row['source'] for row in matrix_domains['helper_summaries'].values())
    report = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  input_sha256={name: sha256(data).hexdigest() for name, data in inputs.items()},
                  operand_decoder_sha256=sha256((Path(__file__).parent /
                      'InspectRenderHeaderAbsoluteAccesses.py').read_bytes()).hexdigest(),
                  instruction_decoder_sha256=sha256((ROOT / 'Tools/Disasm/InspectZ80.py').read_bytes()).hexdigest(),
                  original_disk_sha256=manifest['sha256'],
                  source_sha256={path: sha256((ROOT / path).read_bytes()).hexdigest()
                                 for path in sorted(source_paths)},
                  physically_checked_instructions=sum(checked.values()),
                  checked_by_region=dict(checked), references=references,
                  queue_node_flags=dict(addresses=sorted(node_flags), all_initial_flags_zero=True,
                      absolute_references=node_absolute_references, immediate_pointers=node_literal_pointers,
                      overlapping_word_read_control_passed=True,
                      runtime_use_through_indexed_and_stack_operands_unchanged=True),
                  explicit_queue_and_workspace_page_loads=page_loads,
                  signed_index_displacement_candidates=signed_prefixes,
                  reader_writer_prefixes=paths, compose_indexed_tests=indexed_tests,
                  matrix_indirect_pointer_domains=matrix_domains,
                  D3D_literal_word_matches=word_matches,
                  orientation_seed_then_header_join_domain=[0, 1, 128, 129],
                  unpacked_arbitrary_node_domain_restricted_to_81=False,
                  comparison_depends_on_bit7=True, matrix_branch_depends_on_bit0=True,
                  full_word_pack_and_unpack_preserve_all_bits=True,
                  arbitrary_computed_addresses_and_block_transfers_exhausted=False,
                  global_bits_6_to_1_unused_proved=False,
                  CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'PreviewFlagAccessesInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Flags D3D: проверено инструкций', sum(checked.values()),
          'явных обращений', len(references), 'индексных BIT 0', len(indexed_tests))
    return report


if __name__ == '__main__':
    inspect()
