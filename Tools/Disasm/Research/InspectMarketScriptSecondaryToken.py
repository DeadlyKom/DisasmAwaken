"""Проверка команды i в исходном торговом сценарии, без сборки и исполнения.

Документация: ../../../Docs/StationTransportTradeTables.md#команда-i-в-неизменённом-торговом-сценарии
Документация: ../../../Docs/StationTransportTradeTables.md#конечные-поля-присваиваний-исходного-сценария
Документация: ../../../Docs/ExpressionStack.md#вложенность-исходного-marketscript
Документация: ../../../Docs/ScriptLanguage.md#сохранность-сценария-в-активном-вызове
Документация: ../../../Docs/ScriptLanguage.md#составной-реестр-активного-вызова-с-irq
"""
from hashlib import sha256
import json
from pathlib import Path
import re
from InspectZ80 import decoder
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from InspectMarketScriptCommandWrites import inspect_other_commands
from InspectStationLangIrqComposition import inspect as inspect_station_irq


ROOT = Path(__file__).resolve().parents[3]
REPORT = 'Tools/Disasm/Reports/MarketScriptSecondaryTokenInspection.json'


def inspect_expression_operators(lang, operations, functions, code):
    """Сохранение альтернативного HL и возврат каждого исходного бинарного оператора."""
    expected = (('=', 'CompareEqual'), ('*', 'MultiplyWithChecks'), ('+', 'AddSaturated'),
                ('-', 'SubtractSaturated'), ('<', 'CompareLess'), ('>', 'CompareGreater'),
                ('[', 'CompareNotGreater'), (']', 'CompareNotLess'), ('&', 'AndWords'),
                ('!', 'OrWords'), (':', 'CopyRightOperand'))
    result = []
    for index, (symbol, name) in enumerate(expected):
        address = 0xC962 + 3 * index
        raw = lang[address - 0xC000:address - 0xC000 + 3]
        fn = next(fn for fn in functions if fn['region'] == 'Text' and fn['name'] == name)
        assert raw[0] == ord(symbol) and int.from_bytes(raw[1:], 'little') == fn['address']
        operations(name)
        rows = {row['address']: row for row in code if fn['offset'] <= row['offset'] < fn['end_offset']}
        pending = [fn['address']]
        visited = set()
        returns = set()
        branches = []
        while pending:
            pc = pending.pop()
            if pc in visited:
                continue
            visited.add(pc)
            row = rows[pc]
            op = row['operation']
            # Разрешены только основные регистры и арифметика, RET читает внешний CPU-стек.
            assert '(' not in op and ')' not in op and "'" not in op
            assert not any(register in op for register in ('IX', 'IY', 'SP'))
            assert op.split(' ', 1)[0] in ('LD', 'SLA', 'RL', 'JR', 'JP', 'ADD', 'EX',
                                           'OR', 'SBC', 'RET', 'DEC', 'INC', 'AND')
            if op.startswith('EX '):
                assert op == 'EX DE,HL'
            if op.startswith('LD '):
                assert re.fullmatch(r'LD (?:A|B|C|D|E|H|L|BC|DE|HL),(?:A|B|C|D|E|H|L|BC|DE|HL|#[0-9A-F]{4})', op)
            if op.startswith('RET'):
                assert re.fullmatch(r'RET(?: (?:NZ|Z|NC|C|PO|PE|P|M))?', op)
                returns.add(pc)
                if op == 'RET':
                    continue
            branch = re.fullmatch(r'(?:JR|JP) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', op)
            if branch:
                target = int(branch[2], 16)
                assert target in rows and target > pc
                branches.append(dict(PC=pc, target=target))
                pending.append(target)
                if branch[1] is None:
                    continue
            else:
                assert not op.startswith(('JR ', 'JP '))
            following = pc + len(bytes.fromhex(row['hex']))
            assert following in rows
            pending.append(following)
        assert visited == set(rows) and returns
        result.append(dict(symbol=symbol, binding_address=address, handler=fn['address'],
                           source=fn['path'], instructions=len(rows),
                           all_instruction_positions_reached=True,
                           forward_branches=branches, RET_positions=sorted(returns),
                           source_sha256=sha256((ROOT / fn['path']).read_bytes()).hexdigest()))
    return dict(method='physical_operator_bindings_and_acyclic_register_only_CFG',
                handlers=result, all_conditional_edges_included=True,
                alternate_HL_preserved_for_all_operand_values=True,
                no_expression_buffer_or_other_data_writes=True,
                no_CPU_stack_writes=True, valid_external_RET_word_required=True,
                original_opcode_bytes_and_branch_targets_required=True,
                IRQ_NMI_and_reentrancy_excluded=True)


def inspect_simple_expression_readers(script, lang, operations, functions):
    """Первое совпадение символа и точный прирост HL' простых исходных читателей."""
    assert operations('DispatchReadField') == ['LD A,(IX+#00)', 'INC IX', 'LD HL,#C980', 'LD B,#24']
    assert operations('DispatchToken') == ['CALL #C7E3', 'INC HL', 'LD A,(HL)', 'INC HL',
                                           'LD H,(HL)', 'LD L,A', 'JP (HL)']
    assert operations('FindToken') == ['LD DE,#0003', 'ADD HL,DE', 'CP (HL)', 'RET Z',
                                      'DJNZ #C7E6', 'JP #C01B']
    effective = {}
    shadowed = []
    for index in range(36):
        address = 0xC983 + 3 * index
        raw = lang[address - 0xC000:address - 0xC000 + 3]
        target = int.from_bytes(raw[1:], 'little')
        fn = next(fn for fn in functions if fn['region'] == 'Text' and fn['address'] == target)
        row = dict(symbol=chr(raw[0]), binding_address=address, handler=target,
                   source=fn['path'], name=fn['name'])
        if raw[0] in effective:
            shadowed.append(dict(first=effective[raw[0]], later=row))
        else:
            effective[raw[0]] = row
    assert len(shadowed) == 1 and shadowed[0]['first']['name'] == 'PushTrue'
    assert shadowed[0]['later']['name'] == 'ReadFieldLowery'
    byte_tail = ['EXX', 'LD (HL),A', 'INC HL', 'LD (HL),#00', 'INC HL', 'EXX', 'RET']
    assert operations('PushUsedTonnage') == ['LD A,(#9850)'] + byte_tail
    prefixes = dict(PushTonnageCapacity='LD A,(#9851)', PushTrue='LD A,#01',
                    PushFalse='XOR A', ReadEventCode='LD A,(#983A)',
                    ReadFieldLoweru='LD A,(#984B)')
    for name, prefix in prefixes.items():
        assert operations(name) == [prefix, 'JP #C244']
    assert operations('ReadCredits') == ['LD DE,(#984E)']
    assert operations('PushExpressionWord') == ['PUSH DE', 'EXX', 'POP DE', 'LD (HL),E',
                                               'INC HL', 'LD (HL),D', 'INC HL', 'EXX', 'RET']
    credits = next(fn for fn in functions if fn['region'] == 'Text' and fn['name'] == 'ReadCredits')
    assert credits['address'] + 4 == 0xC1B9
    assert operations('ReadFieldCode1') == ['DEC IX', 'CALL #C6EA', 'EX DE,HL', 'JP #C1B9']
    decimal = operations('ReadDecimal5')
    # Числовой помощник работает с основным HL, не переключает банк HL' и не пишет через него.
    assert all(op != 'EXX' and "'" not in op for op in decimal)
    assert not any(op.startswith(('CALL ', 'LD (', 'LD SP,', 'JP (')) for op in decimal)
    assert all(not op.startswith('EX ') or op == 'EX DE,HL' for op in decimal)
    certified_names = set(prefixes) | {'PushUsedTonnage', 'ReadCredits', 'ReadFieldCode1'}
    present = [row for symbol, row in effective.items() if symbol in script]
    certified = [row for row in present if row['name'] in certified_names]
    remaining = [row for row in present if row['name'] not in certified_names
                 and row['symbol'] != '(']
    assert len(certified) == 17 and len({row['name'] for row in certified}) == 8
    assert {row['symbol'] for row in remaining} == set('okGOKgmtL')
    return dict(method='first_match_reader_bindings_and_exact_shared_append_sequences',
                certified_bindings=certified, remaining_nonparenthesis_bindings=remaining,
                shadowed_bindings=shadowed,
                expression_pointer_delta_bytes_modulo_65536=2,
                expression_buffer_byte_writes_per_normal_return=2,
                numeric_helper_preserves_alternate_HL=True,
                numeric_helper_return_contract_required=True,
                CPU_stack_disjoint_from_expression_buffer_required=True,
                expression_buffer_disjoint_from_executing_code_required=True,
                original_tables_opcodes_and_shared_fallthrough_required=True,
                all_readers_proved=False)


def inspect_remaining_expression_readers(lang, operations, functions, disk, manifest, writer_symbols):
    """Эффект девяти читателей и шести фабрик писателя, включая банковый вызов Map."""
    flow = json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    code = {group['name']: {row['address']: row for row in group['instructions']}
            for group in flow if group['name'] in ('Text', 'Station', 'Map')}
    configurations = (
        ('ReadEquipmentQuantity', 0xC9EC, 2, 0xC1D8),
        ('ReadSelectedPrimaryFields', 0xCA1C, 3, 0xC21A),
        ('ReadMarketField', 0xCA13, 3, 0xC27D),
        ('CheckEquipmentThreshold', 0xC9F8, 4, 0xC29F),
        ('ReadBank4PrimaryFields', 0xCA1C, 3, 0xC2E6),
        ('ReadCargoField', 0xCA10, 1, 0xC31A),
        ('ReadCurrentKeyParams', 0xCA25, 3, 0xC392))
    suffix_targets = set()
    default_targets = set()
    suffix_bindings = []
    for name, anchor, count, default in configurations:
        ops = operations(name)
        assert any(ops[index:index + 3] == ['EXX', f'LD B,#{count:02X}', 'EXX']
                   for index in range(len(ops)))
        assert ops.index(f'LD DE,#{anchor:04X}') < ops.index(f'LD HL,#{default:04X}') < ops.index('JP #C7EE')
        default_targets.add(default)
        for index in range(count):
            address = anchor + 3 + 3 * index
            raw = lang[address - 0xC000:address - 0xC000 + 3]
            target = int.from_bytes(raw[1:], 'little')
            assert target in code['Text']
            suffix_targets.add(target)
            suffix_bindings.append(dict(reader=name, address=address, symbol=chr(raw[0]), target=target))
    assert operations('ParseFieldSuffix') == [
        'LD (#C804),HL', 'LD L,C', 'LD H,#00', 'LD A,(IX+#00)', 'CP #2E', 'JR Z,#C815',
        'CP #30', 'JR C,#C803', 'CP #3A', 'JR C,#C806', 'JP #0000', 'PUSH BC', 'PUSH DE',
        'CALL #C6EA', 'POP DE', 'POP BC', 'DEC HL', 'LD A,(IX+#00)', 'CP #2E', 'JR NZ,#C803',
        'INC IX', 'INC IX', 'PUSH HL', 'EX DE,HL', 'EXX', 'LD A,B', 'EXX', 'LD B,A',
        'LD A,(IX-#01)', 'JP #C7DA']
    banked = next(fn for fn in functions if fn['region'] == 'Station' and fn['name'] == 'DescribeKeyBanked')
    banked_ops = [row['operation'] for row in code['Station'].values()
                  if banked['offset'] <= row['offset'] < banked['end_offset']]
    assert banked_ops == ["EX AF,AF'", 'LD A,#11', 'CALL #6396', "EX AF,AF'", 'CALL #C9B9',
                          "EX AF,AF'", 'LD A,#10', 'CALL #6396', "EX AF,AF'", 'RET']
    names = ('ReadFieldLowero', 'ReadFieldLowerk', 'ReadFieldUpperG', 'ReadFieldUpperO',
             'ReadFieldUpperK', 'ReadFieldLowerg', 'ReadFieldLowerm', 'ReadFieldLowert', 'ReadFieldUpperL')
    reader_roots = {('Text', next(fn['address'] for fn in functions if fn['region'] == 'Text' and fn['name'] == name))
                    for name in names}
    symbols_data = (ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes()
    symbols = json.loads(symbols_data)
    writer_names = dict(c='PushWordFieldWriter', u='PushByteUWriter', J='PushByteJWriter',
                        g='PushCargo7BitWriter', G='PushMarket7BitWriter', o='PushEquipmentQuantityWriter')
    assert set(writer_symbols) == set(writer_names)
    writer_roots = set()
    creators = []
    for index in range(7):
        address = 0xCA3D + 3 * index
        raw = lang[address - 0xC000:address - 0xC000 + 3]
        symbol = chr(raw[0])
        if symbol not in writer_symbols:
            continue
        fn = next(fn for fn in functions if fn['region'] == 'Text' and fn['name'] == writer_names[symbol])
        assert int.from_bytes(raw[1:], 'little') == fn['address']
        invoke_name = 'PushCargo7BitWriter' if symbol == 'G' else fn['name']
        invoke = symbols[f'Text.{invoke_name}.Invoke']
        assert code['Text'][invoke]['operation'] == 'POP DE'
        ops = operations(fn['name'])
        if symbol in 'cuJ':
            assert ops[:2] == [f'LD DE,#{invoke:04X}', 'JP #C1B9']
        elif symbol == 'g':
            assert ops[:6] == ['CALL #C30A', 'LD A,E', 'LD (#C697),HL',
                               'LD (#C69A),A', f'LD DE,#{invoke:04X}', 'JP #C1B9']
        elif symbol == 'G':
            assert ops == ['CALL #C26D', 'JP #C688']
        else:
            assert ops[:5] == ['CALL #C1C8', 'LD (#C6CD),HL', 'LD (#C6D0),A',
                               f'LD DE,#{invoke:04X}', 'JP #C1B9']
        writer_roots.add(('Text', fn['address']))
        creators.append(dict(symbol=symbol, binding_address=address, entry_PC=fn['address'],
                             source=fn['path'], Invoke=invoke, Invoke_source=invoke_name))
    assert len(writer_roots) == len(creators) == 6
    roots = reader_roots | writer_roots
    pending = [(entry, *entry, 0) for entry in roots]
    visited, returns, calls, emitters, aborts = set(), set(), set(), set(), set()

    def location(region, pc, caller):
        if pc < 0xC000:
            return 'Station', pc
        if region == 'Station':
            assert caller == 0xA475 and pc == 0xC9B9, (region, hex(pc), caller)
            return 'Map', pc
        return region, pc

    def follow(entry, region, pc, parity, caller):
        pending.append((entry, *location(region, pc, caller), parity))

    while pending:
        entry, region, pc, parity = pending.pop()
        state = entry, region, pc, parity
        if state in visited:
            continue
        visited.add(state)
        if region == 'Text' and pc == 0xC01B:
            assert parity == 0
            aborts.add(entry)
            continue
        if region == 'Text' and pc in (0xC1B9, 0xC244):
            # Помощник не может незаметно добавить слово до повторной записи самой обёрткой.
            assert entry in roots and parity == 0, (entry, hex(pc), parity)
            emitters.add((entry, pc))
            continue
        assert pc in code[region], (region, hex(pc))
        row = code[region][pc]
        op = row['operation']
        assert not op.startswith('RST '), (region, hex(pc), op)
        if parity:
            # При активном альтернативном наборе разрешены только исходные операции метаданных B.
            assert op in ('EXX', 'LD A,B') or re.fullmatch(r'LD B,#[0-9A-F]{2}', op), (region, hex(pc), op)
        if op == 'EXX':
            parity ^= 1
        if op.startswith('RET'):
            assert re.fullmatch(r'RET(?: (?:NZ|Z|NC|C|PO|PE|P|M))?', op)
            assert parity == 0 and entry not in roots
            returns.add((entry, region, pc))
            if op == 'RET':
                continue
        if op.startswith('CALL '):
            assert parity == 0
            match = re.fullmatch(r'CALL (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', op)
            assert match
            target = location(region, int(match[2], 16), pc)
            assert target not in roots, ('Скрытая упаковка слова через CALL', target)
            calls.add((entry, region, pc, target))
            pending.append((target, *target, 0))
        elif op.startswith(('JP ', 'JR ', 'DJNZ ')):
            if region == 'Text' and pc in (0xC803, 0xC7E2):
                targets = default_targets if pc == 0xC803 else suffix_targets
                for target in targets:
                    follow(entry, region, target, parity, pc)
                continue
            match = re.fullmatch(r'(?:JP|JR|DJNZ) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', op)
            assert match, (region, hex(pc), op)
            follow(entry, region, int(match[2], 16), parity, pc)
            if match[1] is None and not op.startswith('DJNZ '):
                continue
        follow(entry, region, pc + len(bytes.fromhex(row['hex'])), parity, pc)
    assert {entry for entry, pc in emitters} == roots and len(emitters) == 15
    units = []
    for unit in sorted({entry for entry, region, pc, parity in visited}):
        units.append(dict(region=unit[0], entry_PC=unit[1], reader_root=unit in reader_roots,
                          writer_creator_root=unit in writer_roots,
                          reached_positions=len({(region, pc) for entry, region, pc, parity in visited if entry == unit}),
                          normal_RET_positions=[dict(region=region, PC=pc)
                                                for entry, region, pc in sorted(returns) if entry == unit],
                          expression_emitters=[pc for entry, pc in sorted(emitters) if entry == unit],
                          SkipLine_reachable=unit in aborts))
    entries = {row['slot']: row for row in manifest['entries']}
    unique = {(region, pc) for entry, region, pc, parity in visited if pc in code[region]
              and not (region == 'Text' and pc in (0xC01B, 0xC1B9, 0xC244))}
    source_paths = set()
    stores = {}
    port_outputs = []
    page_calls = []
    for region in code:
        memory = bytearray(65536)
        for row in code[region].values():
            raw = bytes.fromhex(row['hex'])
            first = entries[row['slot']]['offset'] + row['offset']
            assert disk[first:first + len(raw)] == raw
            memory[row['address']:row['address'] + len(raw)] = raw
        disassembler = decoder(memory)
        for scoped_region, pc in sorted(unique):
            if scoped_region != region:
                continue
            row = code[region][pc]
            raw = bytes.fromhex(row['hex'])
            decoded = disassembler.disassemble(pc, pc + len(raw), 'h')
            assert len(decoded) == 1 and decoded[0].bytes == raw and decoded[0].operation == row['operation']
            owners = [fn for fn in functions if fn['region'] == region and fn['slot'] == row['slot']
                      and fn['offset'] <= row['offset'] < fn['end_offset']]
            assert len(owners) == 1
            source_paths.add(owners[0]['path'])
            op = row['operation']
            if op.split(' ', 1)[0] in ('OUT', 'OUTI', 'OUTD', 'OTIR', 'OTDR'):
                assert region == 'Station' and pc == 0x63A6 and op == 'OUT (C),A'
                port_outputs.append(dict(region=region, PC=pc, operation=op))
            if op in ('CALL #6396', 'CALL #639F', 'JP #6396', 'JP #639F'):
                previous = [candidate for candidate in code[region].values()
                            if candidate['address'] + len(bytes.fromhex(candidate['hex'])) == pc]
                assert len(previous) == 1
                match = re.fullmatch(r'LD A,#([0-9A-F]{2})', previous[0]['operation'])
                assert match and 0x10 <= int(match[1], 16) <= 0x1F
                page_calls.append(dict(region=region, PC=pc, target=int(op[-4:], 16),
                                       literal_A=int(match[1], 16)))
            # CPU-стек учитывается отдельным условием, остальные записи должны иметь явную базу.
            assert op.split(' ', 1)[0] not in ('LDI', 'LDIR', 'LDD', 'LDDR', 'INI', 'INIR', 'IND', 'INDR', 'RLD', 'RRD')
            assert not re.match(r'(?:INC|DEC|RLC|RRC|RL|RR|SLA|SRA|SLL|SRL|SET|RES) .*\(', op)
            assert not op.startswith('EX (SP)')
            if op.startswith('LD ('):
                operand = absolute_operand(raw)
                assert operand is not None and operand[0] == 'write', (region, hex(pc), op)
                _, address, width = operand
                touched = set(range(address, address + width))
                assert not touched & set(range(0x9802, 0x9839))
                assert not touched & set(range(0xCA8F, 0xCF18))
                assert not touched & set(range(0xCA67, 0xCA8F))
                stores[region, pc] = dict(region=region, PC=pc, address=address, width=width, operation=op)
    return dict(method='per_call_unit_EXX_parity_and_closed_helper_graph',
                reader_roots=[dict(region=region, PC=pc) for region, pc in sorted(reader_roots)],
                literal_writer_creators=creators, symbols_registry_sha256=sha256(symbols_data).hexdigest(),
                abstract_states=len(visited), call_units=len({entry for entry, region, pc, parity in visited}),
                call_unit_summaries=units,
                decoded_physical_instruction_positions=len(unique),
                calls=len(calls), normal_RET_states=len(returns),
                port_output_sites=port_outputs, constant_paging_call_sites=page_calls,
                helper_paging_only_through_standard_driver=True,
                normal_reader_emitters=sum(entry in reader_roots for entry, pc in emitters),
                normal_writer_creator_emitters=sum(entry in writer_roots for entry, pc in emitters),
                suffix_bindings=suffix_bindings, allowed_suffix_targets=sorted(suffix_targets),
                allowed_default_targets=sorted(default_targets),
                banked_Map_call=dict(caller=0xA475, target=0xC9B9, selected_page=0x11),
                source_sha256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in sorted(source_paths)},
                memory_operand_decoder_sha256=sha256((ROOT / 'Tools/Disasm/Research/InspectRenderHeaderAbsoluteAccesses.py').read_bytes()).hexdigest(),
                instruction_decoder_sha256=sha256((ROOT / 'Tools/Disasm/InspectZ80.py').read_bytes()).hexdigest(),
                non_CPU_stack_store_sites=[stores[key] for key in sorted(stores)],
                helper_alternate_HL_unchanged_on_normal_return=True,
                no_helper_reaches_expression_emitter=True,
                no_CALL_targets_word_emitting_root=True,
                all_nine_roots_normal_exits_are_one_word_emitter_or_abort=True,
                all_six_literal_writer_creators_emit_one_Invoke_word_on_normal_exit=True,
                helper_non_CPU_stack_stores_cannot_touch_transport_tables_or_script=True,
                helper_non_CPU_stack_stores_cannot_touch_expression_buffers=True,
                original_suffix_tables_and_captured_default_targets_required=True,
                selected_bank_contexts_and_unlocked_7FFD_required=True,
                CPU_frames_and_instruction_opcodes_not_overwritten_required=True,
                external_CPU_stack_disjoint_from_code_data_and_expression_buffers_required=True,
                IRQ_NMI_and_reentrancy_excluded=True,
                all_helper_termination_or_numeric_results_proved=False,
                CPU_execution=False, assembly_executed=False, native_execution=False)


def inspect_original_expression_storage(script, operations):
    """Условная оценка числа слов, числовые значения операндов не ограничиваются."""
    test = operations('TestExpression')
    assert test == ['EXX', 'LD HL,#CA67', 'EXX', 'CALL #C7D0', 'CALL #C79C',
                    'CALL #C7D0', 'CALL #C825', 'LD A,(IX+#00)', 'CP #3A', 'JR Z,#C00C',
                    'CP #40', 'JR NZ,#C041', 'JR #C00C']
    assignment = operations('AssignValue')
    assert assignment[:7] == ['EXX', 'PUSH HL', 'LD HL,#CA7B', 'EXX',
                              'CALL #C7C3', 'CALL #C79C', 'CALL #C7D0']
    assert operations('ReadFieldCode28') == [
        'CALL #C7D0', 'CALL #C79C', 'CALL #C7D0', 'CALL #C825',
        'LD A,(IX+#00)', 'CP #29', 'JR NZ,#C32F', 'INC IX', 'RET']
    assert operations('PushExpressionWord') == [
        'PUSH DE', 'EXX', 'POP DE', 'LD (HL),E', 'INC HL', 'LD (HL),D', 'INC HL', 'EXX', 'RET']
    assert operations('EmitOperator')[-6:] == ['LD (HL),E', 'INC HL', 'LD (HL),D',
                                              'INC HL', 'EXX', 'RET']
    assert operations('CallExpression') == [
        'LD HL,#C1B9', 'PUSH HL', 'EXX', 'LD DE,#FFFA', 'ADD HL,DE',
        'LD E,(HL)', 'INC HL', 'LD D,(HL)', 'INC HL', 'PUSH DE', 'EXX', 'POP DE',
        'EXX', 'LD E,(HL)', 'INC HL', 'LD D,(HL)', 'INC HL', 'PUSH DE', 'EXX',
        'POP HL', 'EXX', 'LD E,(HL)', 'INC HL', 'LD D,(HL)', 'PUSH DE',
        'LD DE,#FFFB', 'ADD HL,DE', 'EXX', 'POP BC', 'JP (HL)']
    depth = maximum = 0
    parentheses = []
    for offset, value in enumerate(script):
        if value == 0x28:
            depth += 1
            maximum = max(maximum, depth)
            parentheses.append(dict(address=0xCA8F + offset, kind='open', depth=depth))
        elif value == 0x29:
            assert depth > 0
            parentheses.append(dict(address=0xCA8F + offset, kind='close', depth=depth))
            depth -= 1
    assert depth == 0 and maximum == 1 and len(parentheses) == 4
    # Тройка сворачивается в одно слово, каждый незавершённый внешний уровень оставляет два.
    words = 3 + 2 * maximum
    bounds = [dict(root=root, base=base, words_upper_bound=words,
                   last_written_upper_bound=base + 2 * words - 1)
              for root, base in (('TestExpression', 0xCA67), ('AssignValue', 0xCA7B))]
    assert [row['last_written_upper_bound'] for row in bounds] == [0xCA70, 0xCA84]
    return dict(method='original_literal_parentheses_and_three_to_one_stack_reduction',
                parentheses=parentheses, maximum_literal_parenthesis_depth=maximum,
                word_bound_formula='3 + 2 * maximum_parenthesis_depth', root_bounds=bounds,
                original_command_and_parenthesis_entry_positions_required=True,
                atom_readers_append_one_word_or_abort_required=True,
                operators_preserve_rewound_expression_pointer_and_return_required=True,
                original_dispatch_opcodes_and_valid_CPU_stack_required=True,
                unchanged_script_required=True,
                numbers_and_selected_field_values_unrestricted=True,
                expression_buffer_writes_cannot_reach_CA85_or_MarketScript_under_conditions=True,
                CPU_stack_or_external_stores_exhausted=False,
                whole_runtime_script_immutability_proved=False)


def inspect_assignment_field_domains(script, lang, disk, manifest):
    """Конечные записи полей, без обобщения на временные стеки и оператор выражения."""
    reports = ROOT / 'Tools/Disasm/Reports'
    functions = json.loads((reports / 'Functions.json').read_bytes())
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    entries = {row['slot']: row for row in manifest['entries']}
    code = [row for group in flow if group['name'] == 'Text' for row in group['instructions']]
    selected_functions = {}
    memory = bytearray(65536)
    memory[0xC000:0xC000 + len(lang)] = lang
    original_decoder = decoder(memory)

    def operations(name):
        fn = next(fn for fn in functions if fn['region'] == 'Text' and fn['name'] == name)
        rows = [row for row in code if fn['offset'] <= row['offset'] < fn['end_offset']]
        for row in rows:
            raw = bytes.fromhex(row['hex'])
            first = entries[row['slot']]['offset'] + row['offset']
            assert disk[first:first + len(raw)] == raw
            decoded = original_decoder.disassemble(row['address'], row['address'] + len(raw), 'h')
            assert len(decoded) == 1 and decoded[0].bytes == raw and decoded[0].operation == row['operation']
        selected_functions[name] = dict(source=fn['path'], instructions=len(rows),
            source_sha256=sha256((ROOT / fn['path']).read_bytes()).hexdigest())
        return [row['operation'] for row in rows]

    # Оба исходных селектора оборачивают сумму байтов и обнуляют B.
    assert operations('DispatchWriteField') == ['LD A,(IX+#00)', 'INC IX', 'LD HL,#CA3A',
                                               'LD B,#07', 'JP #C7DA']
    for name, first, second in (('GetCargoIndex', '#7068', '#7026'),
                                 ('GetEquipIndex', '#7217', '#71B9')):
        assert operations(name) == [f'LD A,({first})', 'LD C,A', f'LD A,({second})',
                                    'ADD A,C', 'LD C,A', 'LD B,#00', 'RET']
    suffix = operations('ParseFieldSuffix')
    operations('ReadDecimal5')
    assert suffix[:3] == ['LD (#C804),HL', 'LD L,C', 'LD H,#00']
    assert ['CALL #C6EA', 'POP DE', 'POP BC', 'DEC HL'] == suffix[13:17]
    for name, expected in (
        ('ReadCargoField', ['ADD HL,HL', 'LD DE,#9852', 'ADD HL,DE']),
        ('ReadMarketField', ['ADD HL,HL', 'LD DE,#9555', 'ADD HL,DE']),
        ('ReadEquipmentQuantity', ['LD DE,#988E', 'ADD HL,DE']),
    ):
        ops = operations(name)
        assert any(ops[index:index + len(expected)] == expected for index in range(len(ops)))
    for name, store in (('PushWordFieldWriter', 'LD (#984E),DE'),
                        ('PushByteUWriter', 'LD (#984B),A'),
                        ('PushByteJWriter', 'LD (#9851),A')):
        assert operations(name)[-2:] == [store, 'RET']
    for name in ('PushCargo7BitWriter', 'PushMarket7BitWriter', 'PushEquipmentQuantityWriter'):
        operations(name)
    assert operations('PushCargo7BitWriter')[:3] == ['CALL #C30A', 'LD A,E', 'LD (#C697),HL']
    assert operations('PushMarket7BitWriter') == ['CALL #C26D', 'JP #C688']
    assert operations('PushEquipmentQuantityWriter')[:2] == ['CALL #C1C8', 'LD (#C6CD),HL']

    # Берётся надмножество всех букв сразу после '=', включая сравнения и пропускаемый текст.
    candidates = []
    for match in re.finditer(rb'=([A-Za-z])([0-9]*)', script):
        candidates.append(dict(offset=match.start(), symbol=match[1].decode(),
                               digits=match[2].decode(), next_byte=script[match.end()]))
    bindings = {}
    for index in range(7):
        address = 0xCA3D + 3 * index
        raw = lang[address - 0xC000:address - 0xC000 + 3]
        assert len(raw) == 3
        handler = int.from_bytes(raw[1:], 'little')
        fn = next(fn for fn in functions if fn['region'] == 'Text' and fn['address'] == handler)
        bindings[chr(raw[0])] = dict(address=address, handler=handler, source=fn['path'])
    assert set(bindings) == set('cugGoiJ')
    possible = sorted({row['symbol'] for row in candidates} & set(bindings))
    assert set(possible) == set('cugGoJ')
    for row in candidates:
        if row['symbol'] not in bindings:
            continue
        assert row['next_byte'] != 0x2E
        assert not row['digits'] or (row['symbol'] == 'o' and 1 <= int(row['digits']) <= 256)
    specs = dict(c=(0x984E, 1, 1, 2), u=(0x984B, 1, 1, 1), J=(0x9851, 1, 1, 1),
                 g=(0x9852, 256, 2, 1), G=(0x9555, 256, 2, 1), o=(0x988E, 256, 1, 1))
    speeds = {0x9805 + 5 * index for index in range(11)}
    domains = []
    # В STATIONF восьми одинаковым исходным кодам соответствуют восемь нулевых ключей.
    auxiliary_keys = range(0x9983, 0x99A3)
    auxiliary_codes = range(0x99A5, 0x99AD)
    station_offset = entries[4]['offset'] - 0x6000
    assert disk[station_offset + auxiliary_keys.start:station_offset + auxiliary_keys.stop] == bytes(32)
    assert disk[station_offset + auxiliary_codes.start:station_offset + auxiliary_codes.stop] == bytes([1]) * 8
    overlap = {}
    for symbol in possible:
        base, count, stride, width = specs[symbol]
        touched = {base + stride * index + byte for index in range(count) for byte in range(width)}
        assert not touched & speeds
        assert not touched & set(range(0x9802, 0x9839))
        assert not touched & set(range(0xCA8F, 0xCF18))
        domains.append(dict(symbol=symbol, first=min(touched), last=max(touched),
                            target_count=count, target_stride=stride, store_width=width,
                            writer_binding=bindings[symbol]))
        overlap[symbol] = dict(key_bytes=sorted(touched.intersection(auxiliary_keys)),
                               code_bytes=sorted(touched.intersection(auxiliary_codes)))
    assert overlap['g'] == dict(key_bytes=list(range(0x9984, 0x99A3, 2)),
                                code_bytes=list(range(0x99A6, 0x99AD, 2)))
    assert overlap['o'] == dict(key_bytes=list(range(0x9983, 0x998E)), code_bytes=[])
    assert all(not hits['key_bytes'] and not hits['code_bytes']
               for symbol, hits in overlap.items() if symbol not in ('g', 'o'))
    field_functions = dict(selected_functions)
    expression_storage = inspect_original_expression_storage(script, operations)
    expression_storage['verified_functions'] = {
        name: selected_functions[name] for name in ('TestExpression', 'AssignValue', 'ReadFieldCode28',
                                                   'PushExpressionWord', 'EmitOperator', 'CallExpression')}
    expression_storage['original_binary_operator_proof'] = inspect_expression_operators(
        lang, operations, functions, code)
    expression_storage.pop('operators_preserve_rewound_expression_pointer_and_return_required')
    expression_storage['original_binary_operators_preserve_rewound_pointer_and_return_proved'] = True
    expression_storage['simple_reader_proof'] = inspect_simple_expression_readers(
        script, lang, operations, functions)
    expression_storage['simple_reader_proof']['verified_functions'] = {
        name: selected_functions[name] for name in
        ('ReadCredits', 'PushUsedTonnage', 'PushTonnageCapacity', 'PushTrue', 'PushFalse',
         'ReadEventCode', 'ReadFieldLoweru', 'ReadFieldCode1', 'ReadDecimal5', 'PushExpressionWord',
         'DispatchReadField', 'DispatchToken', 'FindToken')}
    expression_storage.pop('atom_readers_append_one_word_or_abort_required')
    expression_storage['remaining_atom_readers_append_one_word_or_abort_required'] = [
        row['name'] for row in expression_storage['simple_reader_proof']['remaining_nonparenthesis_bindings']]
    expression_storage['remaining_reader_proof'] = inspect_remaining_expression_readers(
        lang, operations, functions, disk, manifest, possible)
    expression_storage.pop('remaining_atom_readers_append_one_word_or_abort_required')
    expression_storage['all_effective_original_script_atom_reader_word_effects_covered'] = True
    expression_storage['literal_assignment_writer_creator_word_effects_covered'] = True
    return dict(method='literal_field_token_superset_and_original_index_address_formulas',
                functions_registry_sha256=sha256((reports / 'Functions.json').read_bytes()).hexdigest(),
                control_flow_sha256=sha256((reports / 'ControlFlow.json').read_bytes()).hexdigest(),
                candidates=candidates, possible_writer_symbols=possible,
                nonwriter_candidate_symbols=sorted({row['symbol'] for row in candidates} - set(bindings)),
                final_field_store_domains=domains,
                auxiliary_marker_address_overlap=[dict(symbol=symbol, **hits) for symbol, hits in overlap.items()],
                verified_functions=field_functions,
                original_expression_storage_bound=expression_storage,
                all_default_byte_selector_values_covered=True,
                literal_equipment_indices_covered=True,
                final_field_stores_cannot_touch_transport_trade_tables=True,
                final_field_stores_cannot_touch_MarketScript=True,
                original_IX_dispatch_and_valid_captured_target_frames_required=True,
                unchanged_script_required=True,
                expression_operator_stack_patch_and_external_stores_exhausted=False,
                whole_runtime_script_immutability_proved=False)


def inspect_registered_writers(disk, manifest):
    """Отдельно учитываем банковые совпадения адресов, не объявляя их записями LANG."""
    reports = ROOT / 'Tools/Disasm/Reports'
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    mutation_bytes = (reports / 'ModifiedCode.json').read_bytes()
    flow = json.loads(flow_bytes)
    mutations = json.loads(mutation_bytes)
    entries = {row['slot']: row for row in manifest['entries']}
    checked = 0
    stores = 0
    aliases = []
    for region in flow:
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked += 1
            match = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)', row['operation'])
            if not match:
                continue
            stores += 1
            target = int(match[1], 16)
            size = 1 if match[2] == 'A' else 2
            if any(0xCA8F <= ((target + index) & 0xFFFF) < 0xCF18 for index in range(size)):
                aliases.append(dict(region=region['name'], pc=row['address'],
                    slot=row['slot'], operation=row['operation'], target=target, size=size))
    text_stores = [row for row in aliases if row['region'] == 'Text']
    registered = [row for row in mutations if row.get('target_slot') == 5
                  and row['target'] < 0xCF18 and row['target'] + row['size'] > 0xCA8F]
    assert not text_stores and not registered
    return dict(control_flow_sha256=sha256(flow_bytes).hexdigest(),
        modified_code_sha256=sha256(mutation_bytes).hexdigest(),
        original_instructions_checked=checked, absolute_LD_stores_checked=stores,
        numeric_address_overlaps_in_other_regions=aliases,
        Text_absolute_LD_stores_touching_script=text_stores,
        registered_modified_code_writes_touching_LANG_script=registered,
        registered_mutation_count=len(mutations),
        other_region_bank_contexts_exhausted=False,
        indirect_indexed_stack_and_block_writes_exhausted=False,
        runtime_script_immutability_proved=False)


def inspect_active_call_preservation(script, lang, fields, commands):
    """Объединение классов записи до первой предполагаемой порчи активного сценария."""
    expression = fields['original_expression_storage_bound']
    readers = expression['remaining_reader_proof']
    operators = expression['original_binary_operator_proof']
    assert expression['all_effective_original_script_atom_reader_word_effects_covered']
    assert expression['literal_assignment_writer_creator_word_effects_covered']
    assert expression['original_binary_operators_preserve_rewound_pointer_and_return_proved']
    assert operators['no_expression_buffer_or_other_data_writes']
    assert readers['helper_non_CPU_stack_stores_cannot_touch_expression_buffers']
    assert readers['no_CALL_targets_word_emitting_root']
    assert commands['message_callback_has_no_paging_IO']
    assert commands['page0_callback_writes_cannot_touch_physical_LANG_bank6']
    assert commands['selected_unary_symbols'] == ['K']
    assert commands['W_handoff_boundary'] == dict(region='Station', PC=0x7E5A)
    assert len(script) == 1161 and script[-1] == 0 and script.count(0x69) == 0
    protected_first, protected_end = 0xCA8F, 0xCA8F + len(script)
    assert protected_end == 0xCF18
    field_domains = fields['final_field_store_domains']
    assert len(field_domains) == 6 and all(row['last'] < 0xC000 for row in field_domains)
    buffers = expression['root_bounds']
    assert {row['base'] for row in buffers} == {0xCA67, 0xCA7B}
    assert all(row['base'] + 2 * row['words_upper_bound'] - 1 == row['last_written_upper_bound']
               and row['last_written_upper_bound'] < 0xCA8F for row in buffers)
    slots = {}
    for scope, rows in (
        ('reader_helpers_and_writer_creators', readers['non_CPU_stack_store_sites']),
        ('other_commands_and_entry', commands['non_CPU_stack_language_store_sites']),
    ):
        for row in rows:
            first, width = row['address'], row['width']
            if row.get('region', 'Text') != 'Text' or first < 0xC000:
                assert first + width <= 0xC000
                continue
            slots.setdefault((first, width), []).append(dict(component=scope, writer_PC=row['PC']))
    flow = json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    code = [row for group in flow if group['name'] == 'Text' for row in group['instructions']]
    assert max(row['address'] + len(bytes.fromhex(row['hex'])) for row in code) == 0xC935
    memory = bytearray(65536)
    memory[0xC000:0xC000 + len(lang)] = lang
    disassembler = decoder(memory)
    functions = json.loads((ROOT / 'Tools/Disasm/Reports/Functions.json').read_bytes())
    engine_calls = dict(TestExpression={0xC7D0, 0xC79C, 0xC825},
                        AssignValue={0xC7C3, 0xC79C, 0xC7D0},
                        ReadFieldCode28={0xC7D0, 0xC79C, 0xC825},
                        CallExpression=set(), EmitOperator={0xC7E3},
                        PushExpressionWord=set(), PushUsedTonnage=set())
    emitters = {'EmitOperator', 'PushExpressionWord', 'PushUsedTonnage'}
    engine_writes = []
    engine_count = 0
    engine_sources = {}
    for name, allowed_calls in engine_calls.items():
        fn = next(fn for fn in functions if fn['region'] == 'Text' and fn['name'] == name)
        engine_sources[fn['path']] = sha256((ROOT / fn['path']).read_bytes()).hexdigest()
        actual_calls = set()
        for row in code:
            if not fn['offset'] <= row['offset'] < fn['end_offset']:
                continue
            pc = row['address']
            raw = bytes.fromhex(row['hex'])
            decoded = disassembler.disassemble(pc, pc + len(raw), 'h')
            assert len(decoded) == 1 and decoded[0].bytes == raw and decoded[0].operation == row['operation']
            op = row['operation']
            assert op.split(' ', 1)[0] not in ('RST', 'LDI', 'LDIR', 'LDD', 'LDDR', 'INI', 'INIR', 'IND', 'INDR', 'RLD', 'RRD')
            assert not re.match(r'(?:INC|DEC|RLC|RRC|RL|RR|SLA|SRA|SLL|SRL|SET|RES) .*\(', op)
            assert not op.startswith('EX (SP)')
            if op.startswith('CALL '):
                match = re.fullmatch(r'CALL #([0-9A-F]{4})', op)
                assert match
                actual_calls.add(int(match[1], 16))
            if op.startswith('JP ('):
                assert op == 'JP (HL)' and name in ('AssignValue', 'CallExpression')
            if op.startswith('LD ('):
                assert name in emitters and op in ('LD (HL),E', 'LD (HL),D', 'LD (HL),A', 'LD (HL),#00')
                engine_writes.append(dict(source=fn['path'], PC=pc, operation=op,
                                          write_class='bounded_expression_buffer_word'))
            engine_count += 1
        assert actual_calls == allowed_calls
    assert engine_count == 125 and len(engine_writes) == 6
    bindings = []
    changed_bytes = set()
    for (first, width), writers in sorted(slots.items()):
        # Запись должна целиком лежать после opcode внутри одной исходной инструкции.
        owners = [row for row in code if row['address'] < first
                  and first + width <= row['address'] + len(bytes.fromhex(row['hex']))]
        assert len(owners) == 1
        owner = owners[0]
        raw = bytes.fromhex(owner['hex'])
        assert raw[0] in (0x31, 0x3E, 0x21, 0xC3, 0x06, 0xC6)
        assert len(raw) == (3 if raw[0] in (0x31, 0x21, 0xC3) else 2)
        assert lang[owner['address'] - 0xC000:owner['address'] - 0xC000 + len(raw)] == raw
        decoded = disassembler.disassemble(owner['address'], owner['address'] + len(raw), 'h')
        assert len(decoded) == 1 and decoded[0].bytes == raw and decoded[0].operation == owner['operation']
        touched = set(range(first, first + width))
        assert not touched & set(range(0xC935, protected_end))
        assert not touched & changed_bytes
        changed_bytes |= touched
        bindings.append(dict(address=first, width=width, instruction_PC=owner['address'],
                             instruction_hex=owner['hex'], instruction=owner['operation'], writers=writers))
    assert len(bindings) == 13 and len(changed_bytes) == 18
    jump_binding = next(row for row in bindings if row['instruction_hex'].lower().startswith('c3'))
    assert jump_binding['instruction_PC'] == 0xC803 and jump_binding['address'] == 0xC804
    assert len(readers['allowed_default_targets']) == 7
    return dict(method='closed_write_classes_and_first_altered_script_byte_argument',
                protected_bank=6, protected_first=protected_first, protected_end_exclusive=protected_end,
                token_tables_first=0xC935, token_tables_end_exclusive=0xCA67,
                expression_engine_instruction_positions=engine_count,
                expression_engine_buffer_store_sites=engine_writes,
                expression_engine_source_sha256=engine_sources,
                indirect_engine_JP_protocols=['AssignValue_to_captured_writer_Invoke', 'CallExpression_to_original_binary_operator'],
                decoded_Text_code_end_exclusive=0xC935,
                mutable_operand_bindings=bindings, mutable_operand_bytes=len(changed_bytes),
                mutable_JP_default_targets=readers['allowed_default_targets'],
                field_writer_targets_all_in_common_RAM=True,
                expression_buffer_upper_bounds=buffers,
                operators_write_no_data=True,
                station_message_callback_page=0,
                CPU_stack_required_in_common_RAM=True,
                fixed_language_stores_change_only_typed_operands=True,
                opcode_bytes_and_token_tables_preserved_by_covered_write_classes=True,
                unchanged_script_component_assumptions_discharged_by_first_write_argument=True,
                script_preserved_until_normal_return_or_W_handoff_under_conditions=True,
                literal_i_dispatch_excluded_in_that_scope=True,
                required_conditions=[
                    'Исходный LANG загружен в банк 6, обычный вход RunMarketScript и штатный разбор курсора.',
                    'CPU-стек и временные рамки находятся в общей RAM ниже C000, вне кода и всех изменяемых данных.',
                    'Вызываемые процедуры соблюдают договоры рамок, возвратов и захваченных целей.',
                    'Станционные списки и записи допустимы, callback не повреждает исполняемый код или CPU-рамки.',
                    'Тень страницы согласована с аппаратной, блокировка 7FFD.bit5 снята.',
                    'Нет IRQ, NMI, повторного входа, внешнего изменения RAM и внешних вызовов произвольных API LANG.',
                ],
                W_handoff_boundary=commands['W_handoff_boundary'],
                after_handoff_or_between_calls_script_preservation_proved=False,
                all_external_writers_and_whole_game_immutability_proved=False,
                speed_fields_globally_unused_proved=False,
                CPU_execution=False, assembly_executed=False, native_execution=False)


def inspect_active_call_irq_extension(preservation, fields, commands, lang):
    """Сохранность текста при IRQ, отдельно от исходного доказательства без прерываний."""
    assert preservation['script_preserved_until_normal_return_or_W_handoff_under_conditions']
    assert preservation['literal_i_dispatch_excluded_in_that_scope']
    readers = fields['original_expression_storage_bound']['remaining_reader_proof']
    assert readers['helper_paging_only_through_standard_driver']
    assert commands['covered_command_paging_only_through_standard_driver']
    output = dict(region='Station', PC=0x63A6, operation='OUT (C),A')
    assert readers['port_output_sites'] == commands['port_output_sites'] == [output]
    page_calls = {row['PC']: row for component in (readers, commands) for row in component['constant_paging_call_sites']}
    assert len(page_calls) == 8 and {row['literal_A'] for row in page_calls.values()} == {0x10, 0x11, 0x14, 0x16}
    irq = inspect_station_irq()
    irq_path = 'Tools/Disasm/Reports/StationLangIrqCompositionInspection.json'
    irq_digest = sha256((ROOT / irq_path).read_bytes()).hexdigest()
    window_path = 'Tools/Disasm/Reports/PagingIrqWindowVerification.json'
    window_data = (ROOT / window_path).read_bytes()
    window = json.loads(window_data)
    assert window['passed'] and window['stable_IRQ_proof_sha256'] == irq_digest
    assert window['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/CheckPagingIrqWindow.py').read_bytes()).hexdigest()
    for path, digest in window['dependencies_sha256'].items():
        assert sha256((ROOT / path).read_bytes()).hexdigest() == digest, path
    assert window['conditional_window_extension_from_common_prefix_and_saved_register_proof']
    assert window['physical_bank6_store_events'] == 0
    flow_data = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    flow = json.loads(flow_data)
    assert window['control_flow_sha256'] == irq['control_flow_sha256'] == sha256(flow_data).hexdigest()
    text = next(group['instructions'] for group in flow if group['name'] == 'Text')
    memory = bytearray(65536)
    memory[0xC000:0xC000 + len(lang)] = lang
    disassembler = decoder(memory)
    # Проверка всего зарегистрированного Text, типизированные патчи активного вызова не меняют opcode.
    for row in text:
        raw = bytes.fromhex(row['hex'])
        decoded = disassembler.disassemble(row['address'], row['address'] + len(raw), 'h')
        assert len(decoded) == 1 and decoded[0].bytes == raw and decoded[0].operation == row['operation']
        assert not row['operation'].startswith(('OUT', 'OTIR', 'OTDR'))
    assert len(text) == 1325
    own = json.loads((ROOT / 'Tools/Disasm/Reports/StationIrqOwnWritesInspection.json').read_bytes())
    inputs = json.loads((ROOT / 'Tools/Disasm/Reports/StationInputPortDomainInspection.json').read_bytes())
    pointer = json.loads((ROOT / 'Tools/Disasm/Reports/PointerIrqWriteDomainsVerification.json').read_bytes())
    music = json.loads((ROOT / 'Tools/Disasm/Reports/MusicInputDependenciesVerification.json').read_bytes())
    # Проверка физических банков записи, код callback банка 0 и помощников KARTA банка 1 тоже должен сохраняться.
    assert all(address < 0xC000 for address in own['own_fixed_byte_addresses'])
    assert all(row['address'] + row['width'] <= 0xC000
               for row in inputs['explicit_write_domains']['fixed_store_sites'])
    assert all(address < 0xC000 for row in inputs['explicit_write_domains']['input_field_store_sites']
               for address in row['destinations'])
    assert all(row['last'] < 0xC000 for row in pointer['sites'])
    assert music['dependency_common_RAM_write_addresses'] == list(range(0x9C27, 0x9C2B))
    writable_banks = {2, 3, 5}
    preserved_banks = set(range(8)) - writable_banks
    assert {0, 1, 4, 6} <= preserved_banks
    footprint = set(own['own_fixed_byte_addresses']) | {0x6306} | set(range(0x9C25, 0x9C43))
    for row in inputs['explicit_write_domains']['fixed_store_sites']:
        footprint.update(range(row['address'], row['address'] + row['width']))
    for row in inputs['explicit_write_domains']['input_field_store_sites']:
        footprint.update(row['destinations'])
    for row in pointer['sites']:
        footprint.update(range(row['first'], row['last'] + 1))
    paths = set(readers['source_sha256']) | set(commands['source_sha256'])
    functions = json.loads((ROOT / 'Tools/Disasm/Reports/Functions.json').read_bytes())
    station = next(group['instructions'] for group in flow if group['name'] == 'Station')
    common = [row for row in station if row['address'] < 0xC000 and any(
        fn['region'] == 'Station' and fn['path'] in paths and fn['offset'] <= row['offset'] < fn['end_offset']
        for fn in functions)]
    common_code_bytes = {address for row in common
                         for address in range(row['address'], row['address'] + len(bytes.fromhex(row['hex'])))}
    assert common and not common_code_bytes & footprint
    return dict(method='active_write_closure_plus_station_IRQ_and_standard_paging_protocol',
        stationary_IRQ_proof=irq_path, stationary_IRQ_proof_sha256=irq_digest,
        paging_window_proof=window_path, paging_window_proof_sha256=sha256(window_data).hexdigest(),
        all_registered_Text_instructions_redecoded=len(text), Text_port_outputs=0,
        helper_and_command_port_output_sites=[output], paging_call_sites=[page_calls[pc] for pc in sorted(page_calls)],
        common_helper_instruction_positions_checked=len(common), common_helper_code_bytes=len(common_code_bytes),
        conservative_IRQ_common_write_bytes=len(footprint),
        IRQ_writable_physical_banks_under_conditions=sorted(writable_banks),
        IRQ_preserved_physical_banks_under_conditions=sorted(preserved_banks),
        callback_bank0_and_Map_helper_bank1_code_preserved=True,
        IRQ_writes_do_not_overlap_covered_common_helper_code=True,
        IRQ_restores_expression_registers_including_alternative_HL_and_IX=True,
        IRQ_preserves_physical_LANG_code_tables_expression_buffers_and_script=True,
        original_i_dispatch_stays_excluded_with_IRQ_under_conditions=True,
        scope='normal_RunMarketScript_until_normal_return_or_W_handoff',
        conditions=['Договоры курсора, рамок, захваченных целей и допустимых структур сохраняются на границах IRQ.',
                    'Прежний запрет IRQ заменён данным разбором, требование согласованной тени допускает только штатное окно селектора.',
                    'На границах IRQ соблюдены условия составного станционного разбора и допустимости указателя.',
                    'Тень и порт #10..#1F согласованы либо IRQ принят в двух штатных состояниях селектора #63A3/#63A6.',
                    'Действующие CPU-рамки и аппаратное слово PC не пересекают другие записи обработчика.',
                    'Музыка исходной композиции после исходной инициализации, без внешних изменений.',
                    'Нет NMI, вложенного IRQ, повторного входа, внешнего изменения RAM или иных API LANG.'],
        common_game_data_or_expression_results_unchanged=False,
        all_external_writers_or_between_call_immutability_proved=False,
        all_speed_field_consumers_exhausted=False,
        CPU_executed_by_this_inspector=False, assembly_executed=False, native_execution=False)


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    assert manifest['sha256'] == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    source_map = json.loads((ROOT / 'Tools/Disasm/Reports/SourceMap.json').read_bytes())
    source_path = 'Source/Text/Data/MarketScript.asm'
    span = next(row for row in source_map if row['path'] == source_path)
    entry = next(row for row in manifest['entries'] if row['slot'] == span['slot'])
    assert (span['slot'], span['origin'], span['length']) == (5, 0xCA8F, 1161)
    start = entry['offset'] + span['offset']
    original = disk[start:start + span['length']]

    # Проверяем сохранённые DB, не вызывая ассемблер или сборочные сценарии.
    rebuilt = bytearray()
    for line in (ROOT / source_path).read_text(encoding='utf-8-sig').splitlines():
        match = re.match(r'^\s*(?:\w+:\s*)?DB\s+(.+)$', line, re.I)
        if not match:
            continue
        text = match[1].split(';', 1)[0].strip()
        tokens = list(re.finditer(r'"([^"\r\n]*)"|#([0-9A-Fa-f]{2})', text))
        # Отказываемся от неподдерживаемых выражений вместо их молчаливого пропуска.
        assert re.sub(r'"[^"\r\n]*"|#[0-9A-Fa-f]{2}|[,\s]', '', text) == ''
        for token in tokens:
            if token[1] is not None:
                rebuilt.extend(token[1].encode('ascii'))
            else:
                rebuilt.append(int(token[2], 16))
    assert bytes(rebuilt) == original
    assert original[-1] == 0 and 0 not in original[:-1]
    assert original.count(0x69) == 0

    # Связываем отсутствие байта именно с физическими читателем и писателем i.
    lang = disk[entry['offset']:entry['offset'] + entry['length']]
    bindings = []
    for role, first, count, handler in (
        ('reader', 0xC983, 36, 0xC1E6),
        ('writer', 0xCA3D, 7, 0xC6E4),
    ):
        rows = [(first + 3 * index, lang[first - 0xC000 + 3 * index:first - 0xC000 + 3 * index + 3])
                for index in range(count)]
        matches = [(address, raw) for address, raw in rows if raw[0] == 0x69]
        assert len(matches) == 1
        address, raw = matches[0]
        assert int.from_bytes(raw[1:], 'little') == handler
        bindings.append(dict(role=role, address=address, raw=raw.hex(), handler=handler))

    result = dict(
        original_disk_sha256=manifest['sha256'], source=source_path,
        source_sha256=sha256((ROOT / source_path).read_bytes()).hexdigest(),
        inspection_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        slot=5, origin=span['origin'], length=len(original), disk_offset=start,
        script_bytes_sha256=sha256(original).hexdigest(),
        source_DB_matches_original=True, first_NUL_offset=len(original) - 1,
        registered_writer_inspection=inspect_registered_writers(disk, manifest),
        assignment_final_field_store_domains=inspect_assignment_field_domains(original, lang, disk, manifest),
        other_command_writes=inspect_other_commands(original, lang, disk, manifest),
        lower_i_count=original.count(0x69), upper_I_count=original.count(0x49),
        original_token_bindings=bindings,
        literal_i_dispatch_from_unchanged_script_excluded=True,
        computed_or_indirect_accesses_exhausted=False,
        runtime_script_writers_exhausted=False,
        all_speed_field_consumers_exhausted=False,
        CPU_execution_performed=False, build_performed=False, native_run_performed=False,
    )
    result['active_call_preservation'] = inspect_active_call_preservation(
        original, lang, result['assignment_final_field_store_domains'], result['other_command_writes'])
    result['active_call_IRQ_extension'] = inspect_active_call_irq_extension(
        result['active_call_preservation'], result['assignment_final_field_store_domains'],
        result['other_command_writes'], lang)
    (ROOT / REPORT).write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('MarketScript: 1161 исходный байт совпал, команда i отсутствует, обе привязки проверены')
    return result


if __name__ == '__main__':
    inspect()
