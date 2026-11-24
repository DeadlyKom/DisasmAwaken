"""Собственные обращения LANG не адресуют InterfaceItems физического банка 0.

Документация: ../../../Docs/Interface.md#собственные-обращения-lang-и-физический-банк
"""
from hashlib import sha256
from collections import deque
import json
from pathlib import Path
import re
from CheckIntro import ROOT
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from InspectInterfaceFlagAccessors import station_store_census, move_draw_item_scalar_domains, memory_store_kind


def outputs_port(raw):
    cursor = 0
    while cursor < len(raw) and raw[cursor] in (0xDD, 0xFD):
        cursor += 1
    if cursor >= len(raw):
        return False
    if raw[cursor] == 0xD3:
        return True
    return (raw[cursor] == 0xED and cursor+1 < len(raw)
            and raw[cursor+1] in (0x41, 0x49, 0x51, 0x59, 0x61, 0x69, 0x71, 0x79,
                                 0xA3, 0xAB, 0xB3, 0xBB))


def bank(address, selected):
    if address < 0x4000:
        return None
    return 5 if address < 0x8000 else 2 if address < 0xC000 else selected


def external_helpers(flow, functions, verify, outgoing):
    """Замкнутая цепочка характеристик и индекса, без очереди текста и перехода к полёту."""
    selected = (
        ('Station', 0xA480, 'DescribeCurrentKeyForLang'),
        ('Station', 0xA48B, 'DescribeKeyForLang'),
        ('Station', 0xA464, 'DescribeCurrentKey'),
        ('Station', 0xA46E, 'DescribeKeyBanked'),
        ('Map', 0xC9B9, 'DescribeKey'),
        ('Map', 0xE779, 'ClassifyKeyRegion'),
        ('Station', 0xA9F3, 'StepSignatureKey'),
        ('Station', 0xAA1D, 'SumBank4Index'),
    )
    entries = {address for _, address, _ in selected} | {0x6396}
    profiles = []
    all_rows = {}
    for region, address, name in selected:
        owner = next(f for f in functions if f['region'] == region and f['address'] == address)
        assert owner['name'] == name
        rows = [r for r in flow[region] if r['slot'] == owner['slot']
                and owner['offset'] <= r['offset'] < owner['end_offset']]
        cursor = address
        own_pcs = {r['address'] for r in rows}
        accesses, calls = [], []
        for row in rows:
            verify(region, row)
            pc, op, raw = row['address'], row['operation'], bytes.fromhex(row['hex'])
            assert pc == cursor
            cursor += len(raw)
            all_rows[region, pc] = row
            assert not outputs_port(raw)
            memory = absolute_operand(raw)
            if '(' in op:
                assert memory is not None and memory[0] in ('read', 'write'), (region, pc, op)
                mode, target, width = memory
                # Только два чтения SumBank4Index находятся в сменяемом окне, страница 4 проверяется ниже.
                if target >= 0xC000:
                    assert name == 'SumBank4Index' and mode == 'read' and target in (0xE146, 0xE148)
                    page = 4
                else:
                    page = None
                    assert 0x4000 <= target < 0xC000 and target+width <= 0xC000
                physical = [bank(a, page) for a in range(target, target+width)]
                assert 0 not in physical
                accesses.append(dict(PC=pc, mode=mode, address=target, width=width, physical_banks=physical))
            if op.startswith(('CALL ', 'JP ', 'JR ', 'DJNZ ')):
                match = re.search(r'#([0-9A-F]{4})$', op)
                assert match is not None
                target = int(match[1], 16)
                if op.startswith('CALL '):
                    assert target in entries, (region, pc, op)
                    calls.append(dict(PC=pc, target=target))
                else:
                    assert target in own_pcs, (region, pc, op)
            assert op not in ('EX (SP),HL', 'EX (SP),IX', 'EX (SP),IY')
            assert op not in ('LDI', 'LDIR', 'LDD', 'LDDR', 'INI', 'INIR', 'IND', 'INDR', 'RLD', 'RRD')
            assert not op.startswith(('RST ', 'OUT ', 'OUTI', 'OUTD', 'OTIR', 'OTDR', 'LD SP,',
                                      'INC SP', 'DEC SP', 'ADD SP,', 'POP SP'))
        assert cursor == address+owner['end_offset']-owner['offset']
        assert rows[-1]['operation'] == 'RET' or cursor in entries
        profiles.append(dict(region=region, function=name, source=owner['path'], entry=address,
            instruction_count=len(rows), absolute_data_accesses=accesses, calls=calls,
            fixed_RAM_stack_required=True, indirect_memory_or_external_branch=False))
    def sequence(region, start, operations):
        for operation in operations:
            row = all_rows[region, start]
            assert row['operation'] == operation
            start += len(bytes.fromhex(row['hex']))
    # Проверка временной страницы данных SumBank4Index и возврата LANG.
    sequence('Station', 0xAA1D, ['LD A,#14', 'CALL #6396', 'LD BC,(#E146)', 'LD A,(#E148)',
        'ADD A,C', 'LD C,A', 'LD B,#00', 'LD A,#16', 'CALL #6396', 'RET'])
    # Банковое ядро характеристики исполняется в KARTA 1, затем обёртки возвращают LANG 6.
    sequence('Station', 0xA46E, ["EX AF,AF'", 'LD A,#11', 'CALL #6396', "EX AF,AF'",
        'CALL #C9B9', "EX AF,AF'", 'LD A,#10', 'CALL #6396', "EX AF,AF'", 'RET'])
    for start, target in ((0xA480, 0xA464), (0xA48B, 0xA46E)):
        sequence('Station', start, [f'CALL #{target:04X}', "EX AF,AF'", 'LD A,#16',
            'CALL #6396', "EX AF,AF'", 'RET'])
    excluded, remaining = [], []
    for site in outgoing:
        owner = next(f for f in functions if f['region'] == 'Text'
                     and f['address'] <= site['PC'] < f['address']+f['end_offset']-f['offset'])
        site = dict(site, owner=owner['name'], source=owner['path'])
        match = re.fullmatch(r'(?:CALL|JP) (?:(?:NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', site['operation'])
        target = int(match[1], 16) if match else None
        if target in (0xA480, 0xA48B, 0xAA1D):
            excluded.append(site)
        else:
            remaining.append(site)
    assert len(excluded) == 9 and len(remaining) == 11
    return dict(procedures=profiles, excluded_external_sites=excluded, remaining_external_sites=remaining,
        selector_already_physically_verified=True, all_called_bodies_included_except_verified_selector=True,
        same_entry_contracts_and_fixed_RAM_stack_required=True,
        arbitrary_or_corrupted_entry_or_IRQ_contexts_exhausted=False)


def queue_text_exclusion(flow, functions, verify, disk, entries, flags):
    code = {r['address']: r for r in flow['Station']}
    bodies = {}
    for name in ('QueueTextRowForLang', 'QueueTextRow', 'RestoreItemBounds', 'MoveItemToTail', 'GetItemField'):
        owner = next(f for f in functions if f['region'] == 'Station' and f['name'] == name)
        rows = [r for r in flow['Station'] if r['slot'] == owner['slot']
                and owner['offset'] <= r['offset'] < owner['end_offset']]
        for row in rows:
            verify('Station', row)
        bodies[name] = rows
    def expected(name, operations):
        assert [r['operation'] for r in bodies[name]] == operations.split('|')
    expected('QueueTextRowForLang', 'PUSH AF|LD A,#10|CALL #6396|POP AF|CALL #A85F|LD A,#16|CALL #6396|RET')
    expected('QueueTextRow', 'PUSH AF|LD (#6E91),A|LD HL,#6E8A|CALL #CBA9|POP AF|RET')
    expected('GetItemField', 'PUSH BC|ADD HL,HL|ADD HL,HL|ADD HL,HL|ADD HL,HL|LD C,#FD|ADD A,C|'
        'LD C,A|LD A,#F0|ADC A,#00|LD B,A|ADD HL,BC|OR A|POP BC|RET')
    expected('RestoreItemBounds', 'XOR A|LD (#9A82),A|INC HL|LD E,(HL)|INC HL|LD D,(HL)|'
        'DEC HL|DEC HL|CALL #BE38|PUSH HL|PUSH BC|PUSH IX|LD H,D|LD L,E|XOR A|CALL #9EED|'
        'PUSH HL|POP IX|LD A,(IX+#08)|LD (IX+#00),A|LD A,(IX+#09)|LD (IX+#01),A|'
        'LD A,(IX+#0A)|LD (IX+#02),A|LD A,(IX+#0B)|LD (IX+#03),A|POP IX|POP BC|POP HL|RET')
    # Независимое адресное следствие четырёх удвоений и нулевого смещения, включая оборачивание слова.
    geometry_reads, geometry_writes = set(), set()
    for index in range(65536):
        base = (16*index+0xF0FD) & 65535
        geometry_writes.update((base+offset) & 65535 for offset in range(4))
        geometry_reads.update((base+offset) & 65535 for offset in range(8, 12))
    flag_set = set(flags)
    assert not geometry_reads & flag_set and not geometry_writes & flag_set
    assert len(geometry_reads) == len(geometry_writes) == 16384
    # Положительный контроль, ошибочный пятый байт восстановления действительно достигает Flags.
    forbidden_fifth = {(16*index+0xF0FD+4) & 65535 for index in range(65536)}
    assert flag_set <= forbidden_fifth
    census = station_store_census([dict(name=name, instructions=rows) for name, rows in flow.items()], functions)
    scalar = move_draw_item_scalar_domains(code, census, flag_set)
    # Исходное тело MoveItemToTail уже проверено помощником, LDIR пишет со следующей позиции минус два.
    assert code[0xBE5E]['operation'] == 'LDIR'
    block_reads, block_writes = set(), set()
    for length in range(65):
        for found in range(length):
            destination = 0xF3DE+2*found
            block_writes.update(range(destination, destination+128))
            block_reads.update(range(destination+2, destination+130))
    assert not block_reads & flag_set and not block_writes & flag_set
    assert [min(block_writes), max(block_writes)+1] == [0xF3DE, 0xF4DC]
    # Индексные слова исходных 46 обёрток события и 46 рисования также находятся вне Flags.
    original_handlers = []
    for index in range(46):
        for field in (6, 12):
            offset = entries[4]['offset']+0x90FD+16*index+field
            handler = int.from_bytes(disk[offset:offset+2], 'little')
            addresses = [(handler+1) & 65535, (handler+2) & 65535]
            assert not set(addresses) & flag_set
            original_handlers.append(dict(item=index, pointer_field_offset=field,
                handler=handler, index_word_addresses=addresses))
    verify('Station', code[0x6E8A])
    assert code[0x6E8A]['operation'] == 'LD HL,#0000'
    return dict(entry=0xA86B, excluded_LANG_site=0xC0F8,
        own_chain_instruction_positions=sum(len(rows) for rows in bodies.values()),
        procedure_names=list(bodies), selected_wrapper=0x6E8A,
        index_word_may_be_rebound_by_station_boot=True,
        geometry_indices_checked=65536, geometry_read_cells=len(geometry_reads), geometry_write_cells=len(geometry_writes),
        geometry_read_offsets=[8, 9, 10, 11], geometry_write_offsets=[0, 1, 2, 3],
        fifth_byte_positive_control_hits_all_46_Flags=True,
        fixed_absolute_write_addresses=[0x6E91, 0x9A82],
        move_scalar_domains=scalar, block_write_range_end_exclusive=[min(block_writes), max(block_writes)+1],
        block_read_range_end_exclusive=[min(block_reads), max(block_reads)+1],
        original_handler_index_words=original_handlers,
        assumptions=['bank selector contracts, successful return of the original chain, no IRQ NMI or external changes',
            'all CPU stack bytes used by the chain are in fixed RAM, frames and original code remain intact',
            'HeadOperand=F3DE, at most 64 pointers and preserved high-byte-01 terminator, 128-byte shift accessible',
            'all list handler index words are readable and outside Flags, original table handlers satisfy this exclusion'],
        geometry_or_draw_list_changed=True, Flags_read_or_written=False,
        DrawQueuedMessagePanel_executed=False, arbitrary_list_or_global_bit3_invariant_proved=False)


def writer_operator_exclusion(flow, functions, verify, disk, entries):
    code = {r['address']: r for r in flow['Text']}
    def sequence(start, operations):
        rows = []
        for operation in operations.split('|'):
            row = code[start]
            assert row['operation'] == operation
            verify('Text', row)
            rows.append(row)
            start += len(bytes.fromhex(row['hex']))
        return rows
    emitter = sequence(0xC79C, 'LD A,(IX+#00)|INC IX|LD HL,#C95F|LD B,#0B|CALL #C7E3|'
        'INC HL|LD E,(HL)|INC HL|LD D,(HL)|PUSH DE|EXX|POP DE|LD (HL),E|INC HL|LD (HL),D|INC HL|EXX|RET')
    lookup = sequence(0xC7E3, 'LD DE,#0003|ADD HL,DE|CP (HL)|RET Z|DJNZ #C7E6|JP #C01B')
    # FindToken прибавляет три перед сравнением, поэтому первый элемент следует за anchor.
    operators = []
    for index in range(11):
        address = 0xC95F+3*(index+1)
        offset = entries[5]['offset']+address-0xC000
        symbol = disk[offset]
        target = int.from_bytes(disk[offset+1:offset+3], 'little')
        owner = next(f for f in functions if f['region'] == 'Text' and f['address'] == target)
        assert target in code
        operators.append(dict(table_address=address, symbol=symbol, target=target,
            function=owner['name'], source=owner['path']))
    assert bytes(op['symbol'] for op in operators) == b'=*+-<>[]&!:'
    table_offset = entries[5]['offset']+0x962
    operator_table_sha256 = sha256(disk[table_offset:table_offset+33]).hexdigest()
    # Замыкание всех ветвей операторов, включая их вложенные прямые CALL и условные RET.
    pending = deque(op['target'] for op in operators)
    visited = set()
    while pending:
        pc = pending.popleft()
        if pc in visited:
            continue
        assert pc in code, ('operator_control_outside_LANG', hex(pc))
        visited.add(pc)
        row = code[pc]
        verify('Text', row)
        op = row['operation']
        assert not outputs_port(bytes.fromhex(row['hex']))
        next_pc = pc+len(bytes.fromhex(row['hex']))
        branch = re.fullmatch(r'(CALL|JP|JR|DJNZ) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', op)
        returned = re.fullmatch(r'RET(?: (NZ|Z|NC|C|PO|PE|P|M))?', op)
        if branch:
            target = int(branch[3], 16)
            assert target in code
            pending.append(target)
            if branch[1] in ('CALL', 'DJNZ') or branch[2]:
                pending.append(next_pc)
        elif returned:
            if returned[1]:
                pending.append(next_pc)
        else:
            assert not op.startswith(('JP ', 'JR ', 'CALL ', 'RET', 'RST ', 'DJNZ '))
            assert op not in ('HALT', 'EI')
            pending.append(next_pc)
    assert len(visited) == 166
    writer_specs = (
        (0xC648, 0xC651, 0xC652, 'PushWordFieldWriter', 'POP DE|LD HL,#C652|PUSH HL|LD HL,(#984E)|EX DE,HL|JP (HL)'),
        (0xC65D, 0xC668, 0xC669, 'PushByteUWriter', 'POP DE|LD HL,#C669|PUSH HL|LD HL,(#984B)|LD H,#00|EX DE,HL|JP (HL)'),
        (0xC674, 0xC67F, 0xC680, 'PushByteJWriter', 'POP DE|LD HL,#C680|PUSH HL|LD HL,(#9851)|LD H,#00|EX DE,HL|JP (HL)'),
        (0xC695, 0xC6A4, 0xC6A5, 'PushCargo7BitWriter', 'POP DE|LD HL,#0000|LD A,#00|PUSH HL|LD HL,#C6A5|PUSH HL|LD L,A|LD H,#00|EX DE,HL|JP (HL)'),
        (0xC6CB, 0xC6DA, 0xC6DB, 'PushEquipmentQuantityWriter', 'POP DE|LD HL,#0000|LD A,#00|PUSH HL|LD HL,#C6DB|PUSH HL|LD L,A|LD H,#00|EX DE,HL|JP (HL)'),
    )
    writers = []
    for invoke, jump, store, name, operations in writer_specs:
        rows = sequence(invoke, operations)
        assert rows[-1]['address'] == jump
        # DE получает Operator и не изменяется до последнего EX, числовые patches затрагивают только HL/A.
        assert rows[0]['operation'] == 'POP DE' and rows[-2]['operation'] == 'EX DE,HL'
        for row in rows[1:-2]:
            assert row['operation'] == 'PUSH HL' or re.fullmatch(r'LD (?:HL|H|L|A),.+', row['operation'])
        writers.append(dict(function=name, invoke=invoke, indirect_jump=jump, StoreReturn=store,
            source=f'Source/Text/{name}.asm', prefix_instruction_positions=len(rows),
            operator_source='word at entry SP, POP DE then unchanged until EX DE,HL',
            target_equals_entry_Operator=True))
    return dict(emitter_instructions=len(emitter), lookup_instructions=len(lookup), operators=operators,
        operator_table_range_end_exclusive=[0xC962, 0xC983], operator_table_sha256=operator_table_sha256,
        operator_control_closure_instruction_positions=len(visited), operator_external_control_transfers=[],
        writers=writers, excluded_indirect_jump_sites=[row['indirect_jump'] for row in writers],
        allowed_capture_immediate_bytes=[0xC697, 0xC698, 0xC69A, 0xC6CD, 0xC6CE, 0xC6D0],
        assumptions=['Operator is the unchanged word emitted from the original eleven-entry table',
            'correct FFieldInvokeFrame and compatible operator return to the named Store in LANG 6',
            'original opcodes and control flow, only the listed captured-target/value immediates patched',
            'same LANG bank, valid frames and no IRQ NMI or external paging/memory changes'],
        arbitrary_operator_words_or_all_runtime_frame_producers_exhausted=False,
        lookup_miss_jumps_to_C01B_without_own_RET=True,
        exclusion_uses_previously_verified_own_LANG_bank_domain=True)


def trace_frame_words(ops, word_names, initial_stack, target_word):
    """Общий символический перенос трёх слов, без CPU, флагов и физических стековых записей."""
    frame = [f'{name}.{part}' for name in word_names for part in ('low', 'high')]
    main = {reg: (f'initial_{reg}.low', f'initial_{reg}.high') for reg in ('HL', 'DE', 'BC')}
    alternate = dict(HL=6, DE=('alt_DE.low', 'alt_DE.high'), BC=('alt_BC.low', 'alt_BC.high'))
    stack = list(initial_stack)
    writes, reads = [], []
    maximum_depth = 2*(len(stack)-1)
    for op in ops:
        if op == 'EXX':
            main, alternate = alternate, main
        elif re.fullmatch(r'LD (HL|DE),#[0-9A-F]{4}', op):
            main[op[3:5]] = int(op[-4:], 16)
        elif op == 'ADD HL,DE':
            assert isinstance(main['HL'], int) and isinstance(main['DE'], int)
            main['HL'] = (main['HL']+main['DE']) & 65535
        elif op == 'INC HL':
            main['HL'] = (main['HL']+1) & 65535
        elif op in ('LD E,(HL)', 'LD D,(HL)'):
            address = main['HL']
            assert isinstance(address, int) and 0 <= address < 6
            reads.append(address)
            word = main['DE']
            pair = [word & 255, word >> 8] if isinstance(word, int) else list(word)
            pair[0 if op[3] == 'E' else 1] = frame[address]
            main['DE'] = tuple(pair)
        elif re.fullmatch(r'PUSH (HL|DE)', op):
            stack.append(main[op[5:]])
            displacement = -2*(len(stack)-1)
            writes.append(dict(offset_from_entry_SP=displacement, word=stack[-1]))
            maximum_depth = max(maximum_depth, -displacement)
        elif re.fullmatch(r'POP (HL|DE|BC)', op):
            assert len(stack) > 1
            main[op[4:]] = stack.pop()
        elif op == 'JP (HL)':
            assert main['HL'] == (target_word+'.low', target_word+'.high')
        else:
            raise AssertionError(('unsupported_symbolic_step', op))
    assert reads == list(range(6))
    assert alternate['HL'] == 0 and alternate['DE'] == 0xFFFB
    assert alternate['BC'] == ('alt_BC.low', 'alt_BC.high')
    return dict(main_register_words=main, alternate_register_words=alternate,
        frame_read_offsets=reads, logical_stack_word_writes=writes,
        final_stack_words=stack, maximum_depth_below_entry_SP=maximum_depth,
        SP_before_jump_relative_to_entry=-2*(len(stack)-1))


def call_expression_exclusion(flow, verify, writer_ops):
    code = {r['address']: r for r in flow['Text']}
    operations = ('LD HL,#C1B9|PUSH HL|EXX|LD DE,#FFFA|ADD HL,DE|LD E,(HL)|INC HL|'
        'LD D,(HL)|INC HL|PUSH DE|EXX|POP DE|EXX|LD E,(HL)|INC HL|LD D,(HL)|INC HL|'
        'PUSH DE|EXX|POP HL|EXX|LD E,(HL)|INC HL|LD D,(HL)|PUSH DE|LD DE,#FFFB|'
        'ADD HL,DE|EXX|POP BC|JP (HL)').split('|')
    cursor = 0xC825
    for operation in operations:
        row = code[cursor]
        assert row['operation'] == operation
        verify('Text', row)
        cursor += len(bytes.fromhex(row['hex']))
    assert cursor == 0xC849 and len(operations) == 30
    def trace(ops):
        result = trace_frame_words(ops, ('Left', 'Handler', 'Right'), ['ReturnAddress'], 'Handler')
        assert result['main_register_words']['DE'] == ('Left.low', 'Left.high')
        assert result['main_register_words']['BC'] == ('Right.low', 'Right.high')
        assert result['final_stack_words'] == ['ReturnAddress', 0xC1B9]
        assert result['maximum_depth_below_entry_SP'] == 4
        assert result['SP_before_jump_relative_to_entry'] == -2
        result['SP_before_operator_relative_to_entry'] = result.pop('SP_before_jump_relative_to_entry')
        return result
    symbolic = trace(operations)
    # Два контроля отвергают неверное начало записи и передачу Handler в другой регистр.
    rejected = 0
    for old, new in (('LD DE,#FFFA', 'LD DE,#FFFB'), ('POP HL', 'POP DE')):
        altered = list(operations)
        altered[altered.index(old)] = new
        try:
            trace(altered)
        except AssertionError:
            rejected += 1
        else:
            raise AssertionError(('symbolic_negative_control_accepted', old, new))
    # Проверка переноса относительных шести байтов на каждый возможный конец записи с modulo 65536.
    for end in range(65536):
        base = (end-6) & 65535
        addresses = [(base+offset) & 65535 for offset in symbolic['frame_read_offsets']]
        assert addresses == [(end+offset) & 65535 for offset in range(-6, 0)]
        assert (((end-6)+5-5) & 65535) == base
    return_ops = 'PUSH DE|EXX|POP DE|LD (HL),E|INC HL|LD (HL),D|INC HL|EXX|RET'.split('|')
    cursor = 0xC1B9
    for operation in return_ops:
        row = code[cursor]
        assert row['operation'] == operation
        verify('Text', row)
        cursor += len(bytes.fromhex(row['hex']))
    assert cursor == 0xC1C2
    return dict(entry=0xC825, excluded_indirect_jump_site=0xC848,
        prefix_instruction_positions=len(operations), result_return_instruction_positions=len(return_ops),
        symbolic_word_trace=symbolic, pointer_end_values_checked=65536, rejected_negative_controls=rejected,
        symbolic_data_words_unrestricted=True, full_CPU_register_flags_timing_or_bus_order_checked=False,
        handler_equals_frame_word_at_offset_2=True,
        reused_operator_table_sha256=writer_ops['operator_table_sha256'],
        reused_operator_closure_instruction_positions=writer_ops['operator_control_closure_instruction_positions'],
        assumptions=['six-byte FExpressionCall preserved while read, CPU stack disjoint from its six bytes and original code',
            'Handler is the unchanged word created by EmitOperator from the original eleven-entry table',
            'operator returns DE through RET, preserves frame-base HL prime and keeps LANG 6 selected',
            'valid return frames, original opcodes, no IRQ NMI or external memory/paging changes'],
        arbitrary_Handler_sources_or_full_producer_invariant_proved=False,
        exclusion_uses_previously_verified_own_LANG_bank_domain=True)


def assignment_exclusion(flow, functions, verify, disk, entries, writer_ops):
    code = {r['address']: r for r in flow['Text']}
    def sequence(start, text):
        operations = text.split('|')
        for operation in operations:
            row = code[start]
            assert row['operation'] == operation
            verify('Text', row)
            start += len(bytes.fromhex(row['hex']))
        return operations, start
    setup, end = sequence(0xC09F, 'EXX|PUSH HL|LD HL,#CA7B|EXX|CALL #C7C3|CALL #C79C|CALL #C7D0')
    assert end == 0xC0AE
    consume, end = sequence(0xC0AE, 'LD HL,#C0CF|PUSH HL|EXX|LD DE,#FFFA|ADD HL,DE|LD E,(HL)|'
        'INC HL|LD D,(HL)|INC HL|PUSH DE|EXX|POP HL|EXX|LD E,(HL)|INC HL|LD D,(HL)|INC HL|'
        'PUSH DE|LD E,(HL)|INC HL|LD D,(HL)|PUSH DE|LD DE,#FFFB|ADD HL,DE|EXX|POP BC|JP (HL)')
    assert end == 0xC0CF
    resume, end = sequence(0xC0CF, 'EXX|POP HL|EXX|JP #C00C')
    assert end == 0xC0D5
    def trace(operations):
        result = trace_frame_words(operations, ('Writer', 'Operator', 'Right'),
            ['ReturnAddress', 'SavedPreviousHLPrime'], 'Writer')
        assert result['main_register_words']['BC'] == ('Right.low', 'Right.high')
        assert result['final_stack_words'] == ['ReturnAddress', 'SavedPreviousHLPrime',
            0xC0CF, ('Operator.low', 'Operator.high')]
        assert result['maximum_depth_below_entry_SP'] == 8
        assert result['SP_before_jump_relative_to_entry'] == -6
        return result
    symbolic = trace(consume)
    rejected = 0
    for old, new in (('POP HL', 'POP DE'), ('LD DE,#FFFB', 'LD DE,#FFFC')):
        altered = list(consume)
        altered[altered.index(old)] = new
        try:
            trace(altered)
        except AssertionError:
            rejected += 1
        else:
            raise AssertionError(('assignment_negative_control_accepted', old, new))
    dispatch, _ = sequence(0xC7C3, 'LD A,(IX+#00)|INC IX|LD HL,#CA3A|LD B,#07|JP #C7DA')
    sequence(0xC7DA, 'CALL #C7E3|INC HL|LD A,(HL)|INC HL|LD H,(HL)|LD L,A|JP (HL)')
    # Все источники писателей приводят к статическому LD DE,Invoke перед PushExpressionWord.
    for start, text in (
        (0xC642, 'LD DE,#C648|JP #C1B9'),
        (0xC657, 'LD DE,#C65D|JP #C1B9'),
        (0xC66E, 'LD DE,#C674|JP #C1B9'),
        (0xC685, 'CALL #C30A'),
        (0xC688, 'LD A,E|LD (#C697),HL|LD (#C69A),A|LD DE,#C695|JP #C1B9'),
        (0xC6B6, 'CALL #C26D|JP #C688'),
        (0xC6BC, 'CALL #C1C8'),
        (0xC6BF, 'LD (#C6CD),HL|LD (#C6D0),A|LD DE,#C6CB|JP #C1B9'),
        (0xC6E4, 'CALL #C1EC|JP #C6BF'),
    ):
        sequence(start, text)
    invoke_by_factory = {0xC642:0xC648, 0xC657:0xC65D, 0xC66E:0xC674,
        0xC685:0xC695, 0xC6B6:0xC695, 0xC6BC:0xC6CB, 0xC6E4:0xC6CB}
    records = []
    for index in range(7):
        address = 0xCA3A+3*(index+1)
        offset = entries[5]['offset']+address-0xC000
        symbol = disk[offset]
        factory = int.from_bytes(disk[offset+1:offset+3], 'little')
        assert factory in invoke_by_factory
        owner = next(f for f in functions if f['region'] == 'Text' and f['address'] == factory)
        records.append(dict(symbol=symbol, table_address=address, factory=factory,
            factory_name=owner['name'], source=owner['path'], Invoke=invoke_by_factory[factory]))
    assert bytes(r['symbol'] for r in records) == b'cugGoiJ'
    assert {r['Invoke'] for r in records} == {w['invoke'] for w in writer_ops['writers']}
    table_offset = entries[5]['offset']+0xA3D
    return dict(entry=0xC09F, excluded_indirect_jump_site=0xC0CE,
        setup_instruction_positions=len(setup), consume_instruction_positions=len(consume),
        resume_instruction_positions=len(resume), dispatch_prefix_instruction_positions=len(dispatch),
        symbolic_word_trace=symbolic, rejected_negative_controls=rejected,
        scratch_address=0xCA7B, scratch_read_range_end_exclusive=[0xCA7B, 0xCA81],
        writer_table_range_end_exclusive=[0xCA3D, 0xCA52], writer_table_records=records,
        writer_table_sha256=sha256(disk[table_offset:table_offset+21]).hexdigest(),
        CPU_stack_offsets_are_relative_to_AssignValue_entry_not_consume_entry=True,
        maximum_depth_excludes_reader_writer_and_operator_calls=True,
        all_five_Invoke_bodies_reused=True, all_eleven_operators_reused=True,
        assumptions=['each successful factory, EmitOperator and RHS reader adds exactly one word to AssignmentScratch',
            'Writer and Operator words remain unchanged until consumed, captured targets and code remain compatible',
            'CPU stack disjoint from working expression bytes and code, valid writer/operator frames and returns',
            'LANG 6 selected, original opcode control flow and no IRQ NMI or external changes'],
        failure_paths_or_all_nested_RHS_storage_aliases_exhausted=False,
        successful_Resume_restores_saved_HL_prime_and_entry_SP=True,
        exclusion_uses_previously_verified_own_LANG_bank_domain=True)


def suffix_default_exclusion(flow, functions, verify):
    code = {r['address']: r for r in flow['Text']}
    expected = ('LD (#C804),HL|LD L,C|LD H,#00|LD A,(IX+#00)|CP #2E|JR Z,#C815|CP #30|'
        'JR C,#C803|CP #3A|JR C,#C806|JP #0000|PUSH BC|PUSH DE|CALL #C6EA|POP DE|POP BC|'
        'DEC HL|LD A,(IX+#00)|CP #2E|JR NZ,#C803|INC IX|INC IX|PUSH HL|EX DE,HL|EXX|'
        'LD A,B|EXX|LD B,A|LD A,(IX-#01)|JP #C7DA').split('|')
    cursor = 0xC7EE
    parser_rows = []
    for operation in expected:
        row = code[cursor]
        assert row['operation'] == operation
        verify('Text', row)
        parser_rows.append(row)
        cursor += len(bytes.fromhex(row['hex']))
    assert cursor == 0xC825
    # В собственном теле только начальная запись данных, остальные записи относятся к CPU-стеку.
    for row in parser_rows:
        kind = memory_store_kind(bytes.fromhex(row['hex']))
        if row['address'] == 0xC7EE:
            assert kind == 'absolute_data' and bytes.fromhex(row['hex']) == bytes.fromhex('2204c8')
        else:
            assert kind in (None, 'implicit_stack')
    decimal_owner = next(f for f in functions if f['region'] == 'Text' and f['name'] == 'ReadDecimal5')
    decimal = [r for r in flow['Text'] if r['slot'] == decimal_owner['slot']
               and decimal_owner['offset'] <= r['offset'] < decimal_owner['end_offset']]
    decimal_pcs = {r['address'] for r in decimal}
    assert len(decimal) == 124 and min(decimal_pcs) == 0xC6EA
    def validate_decimal(row):
        op = row['operation']
        assert memory_store_kind(bytes.fromhex(row['hex'])) in (None, 'implicit_stack')
        assert not outputs_port(bytes.fromhex(row['hex']))
        assert not op.startswith(('LD SP,', 'INC SP', 'DEC SP', 'ADD SP,', 'RST ', 'JP ('))
        branch = re.fullmatch(r'(?:CALL|JP|JR|DJNZ) (?:(?:NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', op)
        if branch:
            assert int(branch[1], 16) in decimal_pcs
            if op.startswith(('CALL ', 'DJNZ ')) or ',' in op:
                assert row['address']+len(bytes.fromhex(row['hex'])) in decimal_pcs
        elif op.startswith(('CALL ', 'JP ', 'JR ', 'DJNZ ')):
            raise AssertionError(('unknown_decimal_control', op))
        elif op.startswith('RET'):
            assert re.fullmatch(r'RET(?: (?:NZ|Z|NC|C|PO|PE|P|M))?', op)
            if op != 'RET':
                assert row['address']+len(bytes.fromhex(row['hex'])) in decimal_pcs
        else:
            assert row['address']+len(bytes.fromhex(row['hex'])) in decimal_pcs
    for row in decimal:
        verify('Text', row)
        validate_decimal(row)
    rejected = 0
    for operation, raw in (('LD (#C804),HL', '2204c8'), ('LD SP,#C804', '3104c8'), ('CALL #6396', 'cd9663')):
        try:
            validate_decimal(dict(address=0xC6EA, operation=operation, hex=raw))
        except AssertionError:
            rejected += 1
        else:
            raise AssertionError(('suffix_negative_control_accepted', operation))
    # Каждая известная передача получает HL из непосредственно предшествующего LD HL,next_PC.
    callers = []
    for pc, row in sorted(code.items()):
        if not re.fullmatch(r'(?:CALL|JP|JR) (?:(?:NZ|Z|NC|C|PO|PE|P|M),)?#C7EE', row['operation']):
            continue
        assert row['operation'] == 'JP #C7EE'
        load = code[pc-3]
        assert load['operation'] == f'LD HL,#{pc+3:04X}' and pc+3 in code
        verify('Text', load)
        verify('Text', row)
        owner = next(f for f in functions if f['region'] == 'Text' and f['offset'] <= row['offset'] < f['end_offset'])
        callers.append(dict(tail_JP=pc, load_HL=pc-3, default_target=pc+3, function=owner['name'], source=owner['path']))
    assert len(callers) == len({c['default_target'] for c in callers}) == 14
    return dict(entry=0xC7EE, excluded_modified_jump_site=0xC803,
        parser_instruction_positions=len(parser_rows), decimal_instruction_positions=len(decimal),
        callers=callers, modified_operand_bytes=[0xC804, 0xC805], rejected_negative_controls=rejected,
        only_parser_data_write_is_entry_operand_patch=True, decimal_has_only_implicit_stack_writes=True,
        decimal_all_branches_and_calls_stay_in_own_body=True,
        dot_path_dispatch_target=0xC7DA, dot_path_not_mistaken_for_DefaultTarget=True,
        assumptions=['entry through the listed LD HL and JP pairs with preserved continuation immediates, initial patch executes before UseDefault',
            'CPU stack remains in fixed RAM and cannot overlap C804/C805 or original code',
            'ReadDecimal5 returns normally, preserved opcode/control flow and LANG 6 selected',
            'no recursive entry to ParseFieldSuffix, IRQ NMI or external operand/paging change'],
        input_characters_and_numbers_not_limited_to_previous_42_CPU_profiles=True,
        indirect_entry_prefix_bypass_and_all_runtime_operand_writers_exhausted=False,
        exclusion_uses_previously_verified_own_LANG_bank_domain=True)


def token_dispatch_exclusion(flow, functions, verify, disk, entries, suffix):
    code = {r['address']: r for r in flow['Text']}
    def sequence(start, text):
        rows = []
        for operation in text.split('|'):
            row = code[start]
            assert row['operation'] == operation
            verify('Text', row)
            rows.append(row)
            start += len(bytes.fromhex(row['hex']))
        return rows, start
    dispatch, end = sequence(0xC7DA, 'CALL #C7E3|INC HL|LD A,(HL)|INC HL|LD H,(HL)|LD L,A|JP (HL)')
    assert end == 0xC7E3
    sequence(0xC7E3, 'LD DE,#0003|ADD HL,DE|CP (HL)|RET Z|DJNZ #C7E6|JP #C01B')
    contexts = []
    for name, start, text, anchor, count in (
        ('commands', 0xC031, 'LD HL,#C932|LD B,#0F|JP #C7DA', 0xC932, 15),
        ('readers', 0xC7D0, 'LD A,(IX+#00)|INC IX|LD HL,#C980|LD B,#24', 0xC980, 36),
        ('writers', 0xC7C3, 'LD A,(IX+#00)|INC IX|LD HL,#CA3A|LD B,#07|JP #C7DA', 0xCA3A, 7),
        ('unary', 0xC7B6, 'LD A,(IX+#00)|INC IX|LD HL,#CA4F|LD B,#07|JP #C7DA', 0xCA4F, 7),
    ):
        _, end = sequence(start, text)
        if name == 'readers':
            assert end == 0xC7DA
        contexts.append(dict(name=name, prefix=start, anchor=anchor, count=count))
    # Эти три помощника меняют только основные A/F/BC, поэтому DE и альтернативный B сохраняются.
    for start, left, right in ((0xC900, 0x7217, 0x71B9), (0xC90C, 0x73D8, 0x737D), (0xC918, 0x7068, 0x7026)):
        sequence(start, f'LD A,(#{left:04X})|LD C,A|LD A,(#{right:04X})|ADD A,C|LD C,A|LD B,#00|RET')
    suffix_contexts = []
    for caller in suffix['callers']:
        owner = next(f for f in functions if f['region'] == 'Text' and f['name'] == caller['function'])
        prefix = [r for r in flow['Text'] if owner['address'] <= r['address'] <= caller['tail_JP']]
        active = 0
        b = [None, None]
        de = [None, None]
        for index, row in enumerate(prefix):
            verify('Text', row)
            op = row['operation']
            if op == 'EXX':
                active ^= 1
            elif re.fullmatch(r'LD B,#[0-9A-F]{2}', op):
                b[active] = int(op[-2:], 16)
            elif re.fullmatch(r'LD DE,#[0-9A-F]{4}', op):
                de[active] = int(op[-4:], 16)
            elif re.fullmatch(r'LD BC,\(#[0-9A-F]{4}\)', op):
                b[active] = None
            elif op in ('CALL #C900', 'CALL #C90C', 'CALL #C918'):
                assert active == 0
                b[0] = 0
            elif op == 'CALL #AA1D':
                assert index == 0 and active == 0
                b[0], de[0] = None, None
            elif re.fullmatch(r'LD (?:HL|C),#[0-9A-F]{2,4}', op) or op == 'JP #C7EE':
                pass
            else:
                raise AssertionError(('unclassified_suffix_prefix', caller['function'], op))
        assert active == 0 and b[1] in (1, 2, 3, 4) and de[0] is not None
        item = dict(name=caller['function'], prefix=owner['address'], tail_JP=caller['tail_JP'],
            source=caller['source'], anchor=de[0], count=b[1])
        suffix_contexts.append(item)
        contexts.append(item)
    # Числовой индекс не меняет таблицу: DE сохраняется рамкой, а ReadDecimal5 не обращается к альтернативному набору.
    sequence(0xC806, 'PUSH BC|PUSH DE|CALL #C6EA|POP DE|POP BC')
    assert all(row['operation'] != 'EXX' for row in flow['Text'] if 0xC6EA <= row['address'] < 0xC79C)
    sequence(0xC815, 'INC IX|INC IX|PUSH HL|EX DE,HL|EXX|LD A,B|EXX|LD B,A|LD A,(IX-#01)|JP #C7DA')
    records = {}
    for index in range(102):
        address = 0xC935+3*index
        offset = entries[5]['offset']+address-0xC000
        handler = int.from_bytes(disk[offset+1:offset+3], 'little')
        owner = next(f for f in functions if f['region'] == 'Text' and f['address'] == handler)
        assert handler in code
        records[address] = dict(address=address, Symbol=disk[offset], Handler=handler,
            function=owner['name'], source=owner['path'])
    unique_contexts = {(ctx['anchor'], ctx['count']) for ctx in contexts}
    assert len(contexts) == 18 and len(suffix_contexts) == 14 and len(unique_contexts) == 14
    def window_addresses(anchor, count):
        addresses = [anchor+3*(index+1) for index in range(count)]
        assert 0 < count < 256 and all(address in records for address in addresses)
        return addresses
    rejected = 0
    for anchor, count in ((0xC932, 0), (0xC932, 256), (0xCA64, 2), (0xC933, 1)):
        try:
            window_addresses(anchor, count)
        except AssertionError:
            rejected += 1
        else:
            raise AssertionError(('token_window_negative_control_accepted', anchor, count))
    searched = set()
    windows = []
    for anchor, count in sorted(unique_contexts):
        addresses = window_addresses(anchor, count)
        searched.update(addresses)
        selected, misses = [], []
        # FindToken возвращается по первому совпадению, не все физические повторения символа достижимы в этом окне.
        for symbol in range(256):
            match = next((records[address] for address in addresses if records[address]['Symbol'] == symbol), None)
            if match is None:
                misses.append(symbol)
            else:
                selected.append(dict(Symbol=symbol, record_address=match['address'], Handler=match['Handler']))
        assert all(item['Handler'] in code for item in selected)
        windows.append(dict(anchor=anchor, count=count, record_addresses=addresses,
            matched_symbols=selected, missing_symbols=misses,
            shadowed_record_addresses=[address for address in addresses if address not in {item['record_address'] for item in selected}]))
    operator_records = {0xC962+3*index for index in range(11)}
    assert len(searched) == 91 and not searched & operator_records
    assert searched | operator_records == set(records)
    table_offset = entries[5]['offset']+0x935
    return dict(entry=0xC7DA, excluded_indirect_jump_site=0xC7E2, dispatch_instruction_positions=len(dispatch),
        contexts=contexts, distinct_table_windows=windows, physical_token_records=list(records.values()),
        physical_table_range_end_exclusive=[0xC935, 0xCA67],
        physical_table_sha256=sha256(disk[table_offset:table_offset+306]).hexdigest(),
        unique_handler_entries=len({record['Handler'] for record in records.values()}),
        handler_word_page_crossing_records=[address for address in records if (address+1) & 255 == 255],
        rejected_table_window_controls=rejected,
        dispatch_searched_record_count=len(searched), separate_operator_record_count=len(operator_records),
        table_window_symbol_cases=256*len(windows),
        all_selected_handlers_are_original_Text_function_entries=True,
        builtin_counts_are_nonzero_B_zero_256_case_not_used=True,
        assumptions=['entry through the listed direct prefixes or the fourteen preserved suffix prefixes',
            'original table words, anchor/count immediates, opcodes and control flow remain intact',
            'correct stack frames, preserved suffix DE and B prime, normal helper returns, LANG 6 selected',
            'no IRQ NMI, reentry or external change of table arguments or paging before the jump'],
        arbitrary_HL_B_tables_and_all_runtime_table_argument_writers_exhausted=False,
        all_future_effects_of_selected_handlers_exhausted=False,
        exclusion_uses_previously_verified_own_LANG_bank_domain=True)


def flight_transition_exclusion(flow, verify):
    text = {r['address']: r for r in flow['Text']}
    station = {r['address']: r for r in flow['Station']}
    def sequence(region, code, start, operations):
        rows = []
        for operation in operations.split('|'):
            row = code[start]
            assert row['operation'] == operation
            verify(region, row)
            rows.append(row)
            start += len(bytes.fromhex(row['hex']))
        return rows, start
    command, end = sequence('Text', text, 0xC103, 'LD A,#FF|LD (#9AB7),A|JP #7E5A')
    assert end == 0xC10B
    rows, end = sequence('Station', station, 0x7E5A, 'LD A,(#9849)|CP #FF|JP NZ,#7E63|RET|DI|'
        'LD A,#1F|LD BC,#7FFD|OUT (C),A|LD HL,#D800|LD DE,#D801|LD BC,#02FF|LD (HL),L|LDIR|'
        'LD A,(#98AA)|INC A|JP Z,#7E86|LD A,(#9906)|ADD A,#1E|LD (#9906),A|'
        'LD HL,#5800|LD DE,#5801|LD BC,#02FF|LD (HL),L|LDIR|DI|IM 1|LD A,#3F|LD I,A|'
        'LD A,(#983D)|LD B,A|LD A,(#983E)|LD (#983D),A|LD A,B|LD (#983E),A|'
        'LD HL,#983B|LD DE,#4000|LD BC,#0200|LDIR|LD HL,#7EC0|LD DE,#4200|LD BC,#0100|LDIR|JP #4200')
    assert end == 0x7EC0
    all_rows = command+rows
    absolute_reads, absolute_writes = [], []
    for row in all_rows:
        raw = bytes.fromhex(row['hex'])
        memory = absolute_operand(raw)
        if memory and memory[0] in ('read', 'write'):
            kind, address, width = memory
            assert width == 1 and bank(address, 6) == bank(address, 7) == 2
            (absolute_reads if kind == 'read' else absolute_writes).append(dict(PC=row['address'], address=address))
        assert memory_store_kind(raw) != 'implicit_stack'
    block_specs = (
        (0x7E75, 0xD800, 0xD801, 0x02FF),
        (0x7E90, 0x5800, 0x5801, 0x02FF),
        (0x7EB0, 0x983B, 0x4000, 0x0200),
        (0x7EBB, 0x7EC0, 0x4200, 0x0100),
    )
    blocks = []
    for pc, source, destination, count in block_specs:
        assert station[pc]['operation'] == 'LDIR'
        sources = range(source, source+count)
        destinations = range(destination, destination+count)
        read_banks = sorted({bank(address, 7) for address in sources})
        write_banks = sorted({bank(address, 7) for address in destinations})
        assert 0 not in read_banks and 0 not in write_banks
        blocks.append(dict(PC=pc, count=count, selected_bank=7,
            source_range_end_exclusive=[source, source+count], destination_range_end_exclusive=[destination, destination+count],
            read_physical_banks=read_banks, write_physical_banks=write_banks))
    seeds = [dict(PC=0x7E74, address=0xD800, physical_bank=7), dict(PC=0x7E8F, address=0x5800, physical_bank=5)]
    for seed in seeds:
        assert station[seed['PC']]['operation'] == 'LD (HL),L'
        assert bank(seed['address'], 7) == seed['physical_bank'] != 0
    writes = {r['address'] for r in all_rows if memory_store_kind(bytes.fromhex(r['hex'])) not in (None,)}
    expected_writes = {entry['PC'] for entry in absolute_writes} | {entry['PC'] for entry in seeds} | {entry['PC'] for entry in blocks}
    assert writes == expected_writes and len(writes) == 10
    assert [r['address'] for r in all_rows if outputs_port(bytes.fromhex(r['hex']))] == [0x7E69]
    # OUT имеет константы A=1F, BC=7FFD, других инструкций порта до 4200 нет.
    assert {bank(address, 6) for address in range(65536)} == {None, 2, 5, 6}
    assert {bank(address, 7) for address in range(65536)} == {None, 2, 5, 7}
    assert all(entry['address'] != 0x6306 for entry in absolute_writes)
    assert all(not start <= 0x6306 < end for start, end in (b['destination_range_end_exclusive'] for b in blocks))
    handoff = dict(PC=0x4200, next_module='StationExit.LoadAction', selected_page=0x1F,
        CurrentPage_shadow_not_updated=True, I=0x3F, IM=1, IFF=0,
        copied_code_source=[0x7EC0, 0x7FC0], copied_code_destination=[0x4200, 0x4300],
        copied_code_executed_in_this_proof=False, requires_separate_phase_analysis=True)
    return dict(command_entry=0xC103, excluded_tail_jump_site=0xC108, command_instructions=len(command),
        fixed_transition_entry=0x7E5A, fixed_transition_instructions=len(rows),
        ActivateInterfaceCallback_executed=False, absolute_reads=absolute_reads, absolute_writes=absolute_writes,
        seed_writes=seeds, block_transfers=blocks, own_implicit_stack_write_instructions=False,
        early_return=dict(selection_byte=0xFF, PC=0x7E62, selected_bank=6,
            normal_Lang_caller_return_required=True), phase_handoff=handoff,
        assumptions=['original W and BeginTransition opcodes/control flow, bank LANG 6 selected at command entry',
            'paging unlocked, fixed RAM stack and valid interpreter caller return disjoint from the listed writes, no IRQ NMI or external changes',
            'all source/destination memory for the original copies accessible, source stage and code intact'],
        excludes_Flags_access_only_until_early_RET_or_JP_4200=True,
        code_after_4200_DOS_music_bridge_and_reentry_to_station_exhausted=False)


def inspect():
    folder = ROOT/'Tools/Disasm/Reports'
    flow_bytes = (folder/'ControlFlow.json').read_bytes()
    flow = {g['name']: g['instructions'] for g in json.loads(flow_bytes)}
    functions_bytes = (folder/'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    language = entries[5]
    assert (language['name'], language['parameter'], language['length']) == ('LANG', 0xC000, 3864)
    # Проверка всех форм OUT, включая блочные команды и игнорируемые индексные префиксы.
    for encoded in ('d3fd', 'ed41', 'ed49', 'ed51', 'ed59', 'ed61', 'ed69', 'ed71',
                    'ed79', 'eda3', 'edab', 'edb3', 'edbb', 'ddfded79'):
        assert outputs_port(bytes.fromhex(encoded))
    for encoded in ('ed78', 'edb2', 'edb0', '32fd7f', 'c39f63', 'c9'):
        assert not outputs_port(bytes.fromhex(encoded))

    checked = set()
    def verify(region, row):
        raw = bytes.fromhex(row['hex'])
        off = entries[row['slot']]['offset']+row['offset']
        assert disk[off:off+len(raw)] == raw
        checked.add((region, row['address']))
    def sequence(region, start, wanted):
        code = {r['address']: r for r in flow[region]}
        rows = []
        for operation in wanted:
            row = code[start]
            assert row['operation'] == operation
            verify(region, row)
            rows.append(row)
            start += len(bytes.fromhex(row['hex']))
        return rows
    # Исходный загрузчик выбирает банк 6 и передаёт ключ LANG в TR-DOS.
    loader = sequence('StationBoot', 0x4107, ['LD A,#16', 'CALL #639F', 'LD HL,#4057',
        'LD DE,#5CDD', 'LD BC,#0009', 'LDIR', 'LD HL,#C000', 'LD C,#0E', 'LD A,#03', 'CALL #3D13'])
    assert all(row['slot'] == 4 and row['offset'] == 0x319+row['address']-0x4000 for row in loader)
    key_offset = entries[4]['offset']+0x319+0x57
    assert disk[key_offset:key_offset+9] == b'LANG    C'
    # Реальный вызов из отмены миссии обрамляет LANG выбором банков 6 и 0.
    caller = sequence('Station', 0x6F73, ['LD A,#16', 'CALL #6396', 'LD A,#11',
        'LD (#983A),A', 'CALL #C000', 'LD A,#10', 'CALL #6396'])
    selector = sequence('Station', 0x6396, ['PUSH BC', 'LD C,A', 'LD A,(#6306)',
        'AND #F8', 'OR C', 'POP BC', 'PUSH BC', 'LD (#6306),A', 'LD BC,#7FFD',
        'OUT (C),A', 'POP BC', 'RET'])
    # Все допустимые незаблокированные значения тени сохраняют выбор младших трёх битов 6.
    old_pages = [old for old in range(256) if not old & 0x20]
    assert len(old_pages) == 128
    assert all(((old & 0xF8) | 0x16) & 7 == 6 for old in old_pages)

    text = flow['Text']
    assert len(text) == 1325
    outgoing = []
    for row in text:
        verify('Text', row)
        assert row['slot'] == 5 and row['address'] == 0xC000+row['offset']
        assert 0 <= row['offset'] < language['length']
        assert not outputs_port(bytes.fromhex(row['hex']))
        # Внешние тела и вычисленные цели не подменяются исключением собственных инструкций LANG.
        op = row['operation']
        match = re.fullmatch(r'(CALL|JP|JR) (?:(?:NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', op)
        if match and not 0xC000 <= int(match[2], 16) < 0xC000+language['length']:
            outgoing.append(dict(PC=row['address'], operation=op))
        elif op.startswith(('JP (', 'RST ')):
            outgoing.append(dict(PC=row['address'], operation=op))
    # Полный CPU-диапазон не содержит отображений физического банка 0 при выбранном банке 6.
    mapped = {bank(address, 6) for address in range(65536)}
    assert mapped == {None, 2, 5, 6}
    flag_addresses = [0xF101+16*index for index in range(46)]
    from VerifySources import structure_symbols
    symbols = structure_symbols()
    assert symbols['FINTERFACEITEM'] == 16 and symbols['FINTERFACEITEM.FLAGS'] == 4
    layout = dict(X=0, Y=1, Width=2, Height=3, EventHandler=6, SavedX=8, SavedY=9,
                  SavedWidth=10, SavedHeight=11, DrawHandler=12)
    assert all(symbols['FINTERFACEITEM.'+name.upper()] == offset for name, offset in layout.items())
    expression_layout = dict(Left=0, Handler=2, Right=4)
    assert symbols['FEXPRESSIONCALL'] == 6
    assert all(symbols['FEXPRESSIONCALL.'+name.upper()] == offset for name, offset in expression_layout.items())
    assignment_layout = dict(Writer=0, Operator=2, Right=4)
    assert symbols['FASSIGNMENTEXPRESSION'] == 6
    assert all(symbols['FASSIGNMENTEXPRESSION.'+name.upper()] == offset for name, offset in assignment_layout.items())
    token_layout = dict(Symbol=0, Handler=1)
    assert symbols['FSCRIPTTOKEN'] == 3
    assert all(symbols['FSCRIPTTOKEN.'+name.upper()] == offset for name, offset in token_layout.items())
    assert all(bank(address, 0) == 0 and bank(address, 6) == 6 for address in flag_addresses)
    own_context_count = len(checked)-len(text)
    helpers = external_helpers(flow, functions, verify, outgoing)
    helper_count = len(checked)-len(text)-own_context_count
    before_queue = len(checked)
    queue = queue_text_exclusion(flow, functions, verify, disk, entries, flag_addresses)
    remaining = [site for site in helpers['remaining_external_sites'] if site['PC'] != queue['excluded_LANG_site']]
    assert len(remaining) == 10
    writer_ops = writer_operator_exclusion(flow, functions, verify, disk, entries)
    remaining = [site for site in remaining if site['PC'] not in writer_ops['excluded_indirect_jump_sites']]
    assert len(remaining) == 5
    expression = call_expression_exclusion(flow, verify, writer_ops)
    remaining = [site for site in remaining if site['PC'] != expression['excluded_indirect_jump_site']]
    assert len(remaining) == 4
    assignment = assignment_exclusion(flow, functions, verify, disk, entries, writer_ops)
    remaining = [site for site in remaining if site['PC'] != assignment['excluded_indirect_jump_site']]
    assert len(remaining) == 3
    assert {site['PC'] for site in remaining} == {0xC108, 0xC7E2, 0xC803}
    suffix = suffix_default_exclusion(flow, functions, verify)
    remaining = [site for site in remaining if site['PC'] != suffix['excluded_modified_jump_site']]
    assert {site['PC'] for site in remaining} == {0xC108, 0xC7E2}
    token_dispatch = token_dispatch_exclusion(flow, functions, verify, disk, entries, suffix)
    remaining = [site for site in remaining if site['PC'] != token_dispatch['excluded_indirect_jump_site']]
    assert {site['PC'] for site in remaining} == {0xC108}
    transition = flight_transition_exclusion(flow, verify)
    remaining = [site for site in remaining if site['PC'] != transition['excluded_tail_jump_site']]
    assert not remaining
    return dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        absolute_decoder_source_sha256=sha256((Path(__file__).parent/'InspectRenderHeaderAbsoluteAccesses.py').read_bytes()).hexdigest(),
        own_Text_instructions_checked=len(text), original_context_instructions_checked=own_context_count,
        external_helper_instruction_positions_checked=helper_count,
        external_helper_exclusions=helpers,
        queue_text_exclusion=queue, additional_queue_instruction_positions_checked=len(checked)-before_queue,
        interface_field_layout_checked=layout,
        writer_operator_exclusion=writer_ops,
        call_expression_exclusion=expression,
        expression_call_field_layout_checked=expression_layout,
        assignment_exclusion=assignment,
        assignment_field_layout_checked=assignment_layout,
        suffix_default_exclusion=suffix,
        token_dispatch_exclusion=token_dispatch,
        token_field_layout_checked=token_layout,
        flight_transition_exclusion=transition,
        combined_external_frontier=dict(excluded_positions=20, remaining_positions=remaining,
            phase_handoff_frontier=[transition['phase_handoff']],
            all_20_registered_sites_conditionally_classified=True,
            all_exclusions_retain_their_entry_contracts=True, global_Flags_invariant_proved=False),
        queue_domain_helper_sha256=sha256((Path(__file__).parent/'InspectInterfaceFlagAccessors.py').read_bytes()).hexdigest(),
        loader_relocated_origin=0x4000, loader_original_file_offset=0x319,
        language_key_relocated_address=0x4057, language_key_original_file_offset=0x370,
        loader=loader, real_caller=caller, fixed_RAM_selector=selector,
        paging_shadow_values_checked=len(old_pages), possible_physical_RAM_banks=[2, 5, 6],
        ROM_access_possible=True, own_OUT_instructions=0, port_decoder_controls=20,
        excluded_interface_flag_addresses=flag_addresses, excluded_physical_bank=0,
        external_or_computed_control_frontier=outgoing,
        arbitrary_numeric_memory_operands_allowed=True,
        assumptions=['LANG successfully loaded into bank 6, paging unlocked and shadow consistent',
            'own instruction execution belongs to the loaded LANG phase with bank 6 selected',
            'original opcodes preserved, no IRQ NMI or external paging change within an instruction'],
        all_fixed_RAM_callbacks_ROM_generated_code_and_external_effects_exhausted=False,
        global_bit3_unusedness_proved=False, CPU_executed=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/LanguageInterfaceBankDomainInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(passed=result['passed'], Text_instructions=result['own_Text_instructions_checked'],
        context_instructions=result['original_context_instructions_checked'], excluded_bank=0,
        excluded_transfers=result['combined_external_frontier']['excluded_positions'],
        remaining_transfers=len(result['combined_external_frontier']['remaining_positions']),
        separate_phase_handoffs=len(result['combined_external_frontier']['phase_handoff_frontier']))))
