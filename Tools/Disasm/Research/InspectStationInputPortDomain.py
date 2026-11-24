"""Отсутствие OUT в графе детей ввода станционного ISR при штатной таблице направлений.

Документация: ../../../Docs/StationInterrupt.md#порты-детей-ввода-и-указателя
Документация: ../../../Docs/PointerInputs.md#граф-портовых-команд-детей-isr
Документация: ../../../Docs/PointerInputs.md#стек-детей-ввода-внутри-irq
Документация: ../../../Docs/PointerInputs.md#реестр-явных-записей-детей-ввода
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectZ80 import ROOT, decoder
from InspectRenderHeaderAbsoluteAccesses import absolute_operand


NAMES = ('ClearInputFlags', 'PollJoystick', 'PollKeys', 'PollMouse', 'UpdatePointer', 'CommitPointerInput')
BRANCH = re.compile(r'(CALL|JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]+)')


def walk(code, roots, targets):
    pending = list(roots)
    seen, calls, indirect, outputs = set(), set(), set(), []
    while pending:
        pc = pending.pop()
        if pc in seen:
            continue
        seen.add(pc)
        assert len(seen) < 5000
        row = code[pc]
        operation = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        if operation.split(' ', 1)[0] in {'OUT', 'OUTI', 'OUTD', 'OTIR', 'OTDR'}:
            outputs.append(dict(pc=pc, operation=operation))
        if operation == 'JP (HL)':
            assert pc == 0x66D2
            indirect.add(pc)
            pending.extend(targets)
        elif match := BRANCH.fullmatch(operation):
            mnemonic, condition, target = match.groups()
            target = int(target, 16)
            pending.append(target)
            # Проверка второго штатного варианта, настройка мыши заменяет два байта JR на NOP,NOP.
            if pc == 0x65C7:
                assert operation == 'JR #658E'
                pending.append(following)
            if mnemonic == 'CALL':
                calls.add((pc, target))
            if mnemonic in ('CALL', 'DJNZ') or condition:
                pending.append(following)
        elif operation == 'RET':
            continue
        elif operation.startswith('RET '):
            pending.append(following)
        else:
            assert not operation.startswith(('RST', 'JP', 'JR', 'CALL', 'DJNZ', 'HALT', 'RETI', 'RETN'))
            pending.append(following)
    assert len(seen) == 572 and not outputs
    assert indirect == {0x66D2} and len(calls) == 5
    return seen, calls


def walk_stacks(code, roots, targets, *, include_invalid_owner=False):
    """Стек CALL/PUSH/POP/RET, сохранённые данные не считаются адресами возврата."""
    profiles = []
    for name, entry in roots.items():
        if name == 'CommitPointerInput':
            continue
        pending, seen, returned, writes = [(entry, (-1,))], set(), set(), set()
        while pending:
            pc, stack = pending.pop()
            if (pc, stack) in seen:
                continue
            seen.add((pc, stack))
            assert len(seen) < 10000 and 1 <= len(stack) < 16
            row = code[pc]
            op = row['operation']
            following = pc + len(bytes.fromhex(row['hex']))
            assert not op.startswith(('LD SP,', 'INC SP', 'DEC SP', 'EX (SP)'))
            if op.startswith('PUSH '):
                sp = 0x9C2B - 2 * (len(stack) - 1)
                writes.update((sp - 2, sp - 1))
                value = 0x66D3 if pc == 0x66C7 else -2
                pending.append((following, stack + (value,)))
            elif op.startswith('POP '):
                assert len(stack) > 1, (name, hex(pc), 'POP внешнего возврата')
                pending.append((following, stack[:-1]))
            elif op.startswith('RET'):
                assert op == 'RET' or op in ('RET Z', 'RET NZ', 'RET C', 'RET NC')
                assert stack[-1] != -2, (name, hex(pc), 'RET по сохранённым данным')
                if stack[-1] == -1:
                    assert len(stack) == 1
                    returned.add(pc)
                else:
                    pending.append((stack[-1], stack[:-1]))
                if op != 'RET':
                    pending.append((following, stack))
            elif op == 'JP (HL)':
                assert pc == 0x66D2
                pending.extend((target, stack) for target in targets)
            elif match := BRANCH.fullmatch(op):
                mnemonic, condition, target = match.groups()
                target = int(target, 16)
                if mnemonic == 'CALL':
                    assert condition is None
                    sp = 0x9C2B - 2 * (len(stack) - 1)
                    writes.update((sp - 2, sp - 1))
                    pending.append((target, stack + (following,)))
                else:
                    # Проверка договора DrawPointer, индекс с H=#FF не является допустимым владельцем.
                    # Этот исходный путь уже описан в Pointer.md, он снимает внешний возврат через POP IX.
                    if pc == 0x6427:
                        assert op == 'JR Z,#6462'
                    if pc != 0x6427 or include_invalid_owner:
                        pending.append((target, stack))
                    if condition or mnemonic == 'DJNZ':
                        pending.append((following, stack))
                    if pc == 0x65C7:
                        assert op == 'JR #658E'
                        pending.append((following, stack))
            else:
                assert not op.startswith(('RST', 'JP', 'JR', 'CALL', 'DJNZ', 'HALT', 'RETI', 'RETN'))
                pending.append((following, stack))
        assert returned
        assert not writes or min(writes) >= 0x9C13 and max(writes) < 0x9C2B
        profiles.append(dict(name=name, entry=entry, states=len(seen),
                             external_return_sites=sorted(returned), stack_write_bytes=sorted(writes),
                             deepest_SP=0x9C2B - 2 * (max(len(stack) for pc, stack in seen) - 1),
                             SP_after_external_RET=0x9C2D))
    return profiles


def inspect_input_stores(code, seen):
    fixed, input_fields, pointer = [], [], []
    hl_stores = {}
    # Расчёт HL в трёх линейных префиксах, между полями допускается только INC HL.
    for first, last, expected in ((0x65AD, 0x65C0, 0x6585), (0x6689, 0x66B5, 0x66E8),
                                  (0x66D8, 0x66E6, 0x66E8)):
        pc, address = first, None
        while pc <= last:
            row = code[pc]
            op = row['operation']
            if pc == first:
                assert op == f'LD HL,#{expected:04X}'
                address = expected
            elif op == 'INC HL':
                address += 1
            elif op == 'LD (HL),A':
                hl_stores[pc] = address
            else:
                assert not re.search(r'\b(?:HL|H|L)\b', op) or op in ('PUSH HL', 'OR (HL)')
            pc += len(bytes.fromhex(row['hex']))
        assert pc == last + len(bytes.fromhex(code[last]['hex']))
    assert len(hl_stores) == 19
    indexed = {0x65ED: [0x6589], 0x65FB: [0x6588], 0x6617: [0x6586], 0x6625: [0x6587],
               0x65CA: [0x6585, 0x658A], 0x65CF: [0x6585, 0x658A], 0x65D4: [0x658B]}
    pointer_sites = {0x64DE, 0x64E0, 0x6510, 0x652A, 0x6531, 0x655B, 0x655D}
    for pc in sorted(seen):
        row, op = code[pc], code[pc]['operation']
        mnemonic = op.split(' ', 1)[0]
        is_write = op.startswith('LD (') or mnemonic == 'LDI'
        is_write |= mnemonic in ('INC', 'DEC', 'RL', 'RR', 'RLC', 'RRC', 'SLA', 'SRA', 'SRL', 'SLL', 'SET', 'RES') and '(' in op
        assert mnemonic not in ('RLD', 'RRD', 'INI', 'INIR', 'IND', 'INDR', 'LDIR', 'LDDR', 'LDD')
        if not is_write:
            continue
        operand = absolute_operand(bytes.fromhex(row['hex']))
        if operand and operand[0] == 'write':
            _, address, width = operand
            assert address + width <= 0x9C25
            fixed.append(dict(PC=pc, address=address, width=width))
        elif pc in hl_stores or pc in indexed:
            destinations = [hl_stores[pc]] if pc in hl_stores else indexed[pc]
            input_fields.append(dict(PC=pc, destinations=destinations, operation=op))
        else:
            assert pc in pointer_sites
            pointer.append(dict(PC=pc, operation=op))
    assert len(fixed) == 15 and len(input_fields) == 26 and len(pointer) == 7
    # Проверка отдельного CPU-доказательства геометрии, его результаты не заменяются именами процедур.
    proof_path = 'Tools/Disasm/Reports/PointerIrqWriteDomainsVerification.json'
    proof_data = (ROOT / proof_path).read_bytes()
    proof = json.loads(proof_data)
    assert proof['passed'] and proof['coordinate_shape_cases'] == 3 * 49152
    assert proof['all_seven_store_sites_checked'] and proof['saved_IRQ_context_bytes_checked'] == 22
    assert {row['PC'] for row in proof['sites']} == pointer_sites
    assert proof['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/CheckPointerIrqWriteDomains.py').read_bytes()).hexdigest()
    for path, digest in (proof['dependencies_sha256'] | proof['source_sha256']).items():
        assert sha256((ROOT / path).read_bytes()).hexdigest() == digest, path
    assert proof['control_flow_sha256'] == sha256((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()).hexdigest()
    assert proof['original_disk_sha256'] == sha256((ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest()
    return dict(fixed_store_sites=fixed, input_field_store_sites=input_fields,
                mouse_IX_base=0x6585, mouse_setup_PC=0x65AD,
                mouse_setup_must_dominate_indexed_stores=True,
                fixed_and_input_stores_below_private_stack=True,
                pointer_store_sites_requiring_geometry_contract=pointer,
                explicit_store_sites_classified=48,
                pointer_geometry_proof=proof_path, pointer_geometry_proof_sha256=sha256(proof_data).hexdigest(),
                all_explicit_stores_preserve_IRQ_context_under_stated_contracts=True,
                all_explicit_stores_preserve_IRQ_context_proved=False)


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_data = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    function_data = (ROOT / 'Tools/Disasm/Reports/Functions.json').read_bytes()
    flow, functions = json.loads(flow_data), json.loads(function_data)
    code = {row['address']: row for group in flow if group['name'] == 'Station'
            for row in group['instructions']}
    roots = {name: next(row['address'] for row in functions
                       if row['path'] == f'Source/Station/{name}.asm') for name in NAMES}
    # Проверка физической таблицы, после переноса #6322 из файлового #05CE она находится по #66EE.
    table_offset = 0x099A
    assert 0x6322 + table_offset - 0x05CE == 0x66EE
    start = entries[4]['offset'] + table_offset
    table = disk[start:start + 32]
    words = [int.from_bytes(table[index:index + 2], 'little') for index in range(0, 32, 2)]
    targets = set(words)
    assert len(targets) == 9 and all(address in code for address in targets)
    seen, calls = walk(code, roots.values(), targets)
    # Проверка всех достигнутых команд по исходным файловым смещениям, включая верхнее окно банка 0.
    memory = bytearray(65536)
    for pc in seen:
        row = code[pc]
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert row['slot'] == 4 and disk[offset:offset + len(raw)] == raw
        memory[pc:pc + len(raw)] = raw
    disassembler = decoder(memory)
    for pc in seen:
        row = code[pc]
        raw = bytes.fromhex(row['hex'])
        decoded = disassembler.disassemble(pc, pc + len(raw), 'h')
        assert len(decoded) == 1 and decoded[0].bytes == raw
        assert decoded[0].operation == row['operation']
    assert bytes.fromhex(code[0x65C7]['hex']) == bytes.fromhex('18c5')
    disassembler.snapshot[0x65C7:0x65C9] = [0, 0]
    assert [item.operation for item in disassembler.disassemble(0x65C7, 0x65C9, 'h')] == ['NOP', 'NOP']
    # Расчёт физических банков, доступных записи без единой команды портового вывода.
    # Требуется обычное отображение Spectrum 128, ROM по нижним адресам не становится RAM.
    writable_banks = {5, 2, 0}
    assert 6 not in writable_banks
    source_paths = {fn['path'] for fn in functions if fn['region'] == 'Station'
                    and any(fn['offset'] <= code[pc]['offset'] < fn['end_offset'] for pc in seen)}
    assert source_paths
    setup = next(row for row in code.values() if row['operation'] == 'LD DE,#66D3'
                 and 0x6688 <= row['address'] < 0x66D2)
    after_setup = setup['address'] + len(bytes.fromhex(setup['hex']))
    assert code[after_setup]['operation'] == 'PUSH DE' and roots['CommitPointerInput'] == 0x66D3
    assert setup['address'] in seen and after_setup in seen
    # Проверка всех трёх штатных патчей, открывающих опрос кнопок и переставляющих первые две кнопки.
    assert [code[pc]['operation'] for pc in (0x6596, 0x6597, 0x659A, 0x659C, 0x659F, 0x65A2)] == [
        'XOR A', 'LD (#65D1),A', 'LD A,#05', 'LD (#65CC),A', 'LD HL,#0000', 'LD (#65C7),HL']
    assert [code[pc]['operation'] for pc in (0x65CA, 0x65CF, 0x65D4)] == [
        'RL (IX+#00)', 'RL (IX+#05)', 'RL (IX+#06)']
    assert setup['address'] == 0x66C4 and after_setup == 0x66C7
    stack_profiles = walk_stacks(code, roots, targets)
    store_domains = inspect_input_stores(code, seen)
    # Проверка отказа при снятии договора допустимого владельца, дефект исходного пути не скрывается.
    try:
        walk_stacks(code, roots, targets, include_invalid_owner=True)
    except AssertionError as error:
        assert error.args[0] == ('UpdatePointer', '0x6469', 'POP внешнего возврата')
    else:
        raise AssertionError('Не обнаружен непарный POP IX недопустимого владельца')
    # Контроль, появление OUT на достигнутом пути не может остаться незамеченным.
    changed = dict(code)
    changed[roots['ClearInputFlags']] = dict(code[roots['ClearInputFlags']], operation='OUT (C),A')
    try:
        walk(changed, roots.values(), targets)
    except AssertionError:
        pass
    else:
        raise AssertionError('Не отклонён контрольный OUT')
    report = dict(passed=True, original_disk_sha256=sha256(disk).hexdigest(),
        control_flow_sha256=sha256(flow_data).hexdigest(), functions_sha256=sha256(function_data).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        instruction_decoder_sha256=sha256((ROOT / 'Tools/Disasm/InspectZ80.py').read_bytes()).hexdigest(),
        memory_operand_decoder_sha256=sha256((ROOT / 'Tools/Disasm/Research/InspectRenderHeaderAbsoluteAccesses.py').read_bytes()).hexdigest(),
        source_sha256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in sorted(source_paths)},
        roots=roots, original_instructions_checked=len(seen), reached_pcs=sorted(seen),
        independently_redecoded_instructions=len(seen),
        generated_NOP_instructions_independently_redecoded=2,
        direct_call_sites=[dict(pc=pc, target=target) for pc, target in sorted(calls)],
        direction_table_file_offset=table_offset, direction_table_runtime_address=0x66EE,
        direction_table_sha256=sha256(table).hexdigest(), direction_handlers=words,
        indirect_jump_pc=0x66D2, synthesized_return_setup=setup['address'],
        synthesized_return=0x66D3, OUT_instructions=0,
        generated_mouse_gate=dict(writer=0x65A2, first=0x65C7, last=0x65C8,
                                  original_hex='18c5', generated_hex='0000',
                                  original_target=0x658E, generated_continuation=0x65C9,
                                  both_gate_variants_followed=True),
        generated_mouse_button_displacements=dict(first=[0, 5], second=[5, 0], third=[6]),
        all_conditional_branches_and_call_continuations_followed=True,
        RET_targets_not_individually_computed=True, normal_subroutine_returns_assumed=True,
        explicit_commit_continuation_root_included=True, negative_control_rejected=True,
        standard_128K_mapping_required=True, entry_upper_window_bank=0,
        writable_physical_banks_under_conditions=sorted(writable_banks),
        physical_LANG_bank6_inaccessible_to_child_stores_under_conditions=True,
        full_ISR_LANG_preservation_proved=False,
        typed_stack_profiles=stack_profiles,
        explicit_write_domains=store_domains,
        invalid_owner_edge_excluded=dict(PC=0x6427, target=0x6462, condition='H после INC равен нулю'),
        invalid_owner_negative_control_rejected=True,
        external_entry_SP=0x9C2B, external_return_word_preserved_by_implicit_stack_stores=True,
        IRQ_saved_context_9C2D_9C42_preserved_by_implicit_stack_stores=True,
        explicit_data_stores_preserving_stack_frames_required=True,
        prerequisites=['Банк станции 0 выбран вызывающим ISR',
                       'Исходные инструкции и возвраты сохранены, разрешены только проверенные штатные патчи мыши',
                       'Таблица направлений сохранена',
                       'При разрешённом джойстике его выборка имеет нулевые биты 7 и 6',
                       'Соблюдены договоры геометрии указателя и допустимости владельца',
                       'IRQ/NMI и повторный вход не вмешиваются'],
        excluded=['Значения сохранённых регистров, реальные байты стека и полная регистровая арифметика',
                  'Входы JP (HL) при повреждённой таблице или старших битах джойстика',
                  'Доказательство непересечения всех записей RAM с кодом',
                  'Callback наведения после возврата в основной цикл'],
        CPU_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/StationInputPortDomainInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return dict(passed=True, instructions=len(seen), call_sites=len(calls), direction_handlers=len(targets),
                OUT_instructions=0, negative_control_rejected=True)


if __name__ == '__main__':
    print(json.dumps(inspect(), ensure_ascii=False))
