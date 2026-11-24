"""Удаление панели вариантов через действие карты и отключение периодического вызова.

Документация: ../../../Docs/PeriodicVariants.md#прямые-удаления-с-индексами-после-связывания
"""
from hashlib import sha256
import json
from pathlib import Path
import re
from VerifySources import structure_symbols

ROOT = Path(__file__).resolve().parents[3]


def prove_repaint_DE(code, ignored_restore=None, entry=0xCBEB):
    """Проверка рамки DE на всех ветвях исходного RepaintAndFlag с договорами детей."""
    pending = [(entry, 'incoming', ())]
    seen, returns = set(), set()
    while pending:
        pc, de, stack = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        row = code[pc]
        op = row['operation']
        next_pc = pc + len(bytes.fromhex(row['hex']))

        def returned():
            assert de == 'incoming' and not stack, (pc, de, stack)
            returns.add(pc)

        if op in ("EX AF,AF'", 'RES 7,A', 'LD A,#37', 'LD A,#A7',
                  'LD (#CC17),A', 'BIT 7,A', 'SCF', 'OR A'):
            pass
        elif op.startswith('PUSH '):
            reg = op[5:]
            assert reg in ('IX', 'DE', 'AF', 'HL')
            stack += ((reg, de if reg == 'DE' else 'opaque'),)
        elif op.startswith('POP '):
            reg = op[4:]
            assert stack and stack[-1][0] == reg, (pc, stack)
            if reg == 'DE':
                de = stack[-1][1] if pc != ignored_restore else 'unknown'
            stack = stack[:-1]
        elif op == 'LD DE,#CC0C':
            de = 'return_CC0C'
        elif op in ('CALL #9E77', 'CALL #BE38', 'CALL #A496'):
            # Нормальный возврат непрозрачного ребёнка сохраняет рамку, живой DE не предполагается сохранным.
            de = 'unknown'
        elif op == 'JP #A49F':
            # Два последовательных нормальных RET обёртки обновления и рисователя возвращают в AfterDraw.
            assert stack[-2:] == (('DE', 'return_CC0C'), ('HL', 'opaque'))
            pending.append((0xCC0C, 'unknown', stack[:-2]))
            continue
        elif op == 'JP Z,#CC19':
            pending.append((0xCC19, de, stack))
        elif op == 'JR #CBF2':
            pending.append((0xCBF2, de, stack))
            continue
        elif op == 'CALL NZ,#C87C':
            # Обе ветви сохраняют DE при отдельном договоре TrackItemGeometry.
            pass
        elif op == 'JP NZ,#C87C':
            returned()
        elif op in ('RET NZ', 'RET C'):
            returned()
        elif op == 'RET':
            returned()
            continue
        else:
            raise AssertionError(('unsupported DE transfer', pc, op))
        pending.append((next_pc, de, stack))
    assert returns == {0xCBF5, 0xCC16, 0xCC18, 0xCC1D, 0xCC20}
    return dict(entry=entry, abstract_states=len(seen), normal_return_sites=sorted(returns),
                incoming_DE_restored_on_every_normal_exit=True,
                opaque_children_DE_preservation_assumed=False,
                mutable_exit_37_or_A7_only_changes_flags_not_DE=True,
                normal_intact_child_frames_and_TrackItemGeometry_DE_contract_required=True)


def prove_slot_DE(body, ignored_restore=None):
    """Проверка собственного сохранённого ключа вокруг непрозрачных вызовов TR-DOS."""
    de, stack = 'incoming', []
    dos_calls, clobbers, restores = [], [], []
    for row in body:
        pc, op = row['address'], row['operation']
        if op.startswith('PUSH '):
            reg = op[5:]
            assert reg in ('IY', 'HL', 'AF', 'DE')
            stack.append((reg, de if reg == 'DE' else 'opaque'))
        elif op.startswith('POP '):
            reg = op[4:]
            assert stack and stack[-1][0] == reg, (pc, stack)
            if reg == 'DE':
                de = stack[-1][1] if pc != ignored_restore else 'unknown'
                restores.append(pc)
            stack.pop()
        elif op == 'CALL #3D13':
            dos_calls.append(pc)
            clobbers.append(pc)
            de = 'unknown'
        elif op == 'LDIR' or op.startswith('LD DE,'):
            clobbers.append(pc)
            de = 'unknown'
        elif re.fullmatch(r'LD (?:A|B|C|BC|HL|I|IY),.+|LD \(.+\),A', op):
            pass
        elif op in ('DI', 'IM 1', 'IM 2', 'ADD A,#30'):
            pass
        else:
            raise AssertionError(('unsupported slot DE transfer', pc, op))
    assert de == 'incoming' and not stack, (de, stack)
    assert len(dos_calls) == 3 and len(restores) == 1
    return dict(original_body_instructions=len(body), DOS_calls=dos_calls,
                DE_clobber_positions=clobbers, DE_restore_PC=restores[0],
                saved_key_restored_before_DropItemDraw=True,
                DOS_DE_preservation_assumed=False,
                normal_DOS_return_and_saved_words_intact_required=True)


def prove_mission_DE(code, ignored_restore=None):
    """Проверка общей рамки принятия, предупреждения и отмены до закрытия элемента."""
    domain = {pc: row for pc, row in code.items()
              if 0x6E9C <= pc < 0x6F42 or 0x6F5D <= pc < 0x6FB5}
    root_frame = (('ReturnAddress', 'original'),)
    pending = [(0x6E9C, 'incoming', root_frame)]
    seen, reached, children, early_returns = set(), set(), set(), set()
    maximum_words = 1
    while pending:
        pc, de, stack = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        maximum_words = max(maximum_words, len(stack))
        if pc in (0x6EA4, 0x6F2B):
            assert de == 'incoming' and stack == root_frame, (pc, de, stack)
            reached.add(pc)
            continue
        row = domain[pc]
        op = row['operation']
        next_pc = pc + len(bytes.fromhex(row['hex']))
        branch = re.fullmatch(r'(?:JP|JR) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', op)
        if branch:
            target = int(branch[2], 16)
            assert target in domain, (pc, target)
            pending.append((target, de, stack))
            if not branch[1]:
                continue
        elif op.startswith('PUSH '):
            reg = op[5:]
            assert reg in ('DE', 'HL', 'BC', 'AF', 'IX', 'IY')
            stack += ((reg, de if reg == 'DE' else 'opaque'),)
        elif op.startswith('POP '):
            reg = op[4:]
            assert stack and stack[-1][0] == reg, (pc, stack)
            if reg == 'DE':
                de = stack[-1][1] if pc != ignored_restore else 'unknown'
            stack = stack[:-1]
        elif op == 'CALL #CBEB':
            # Сохранение DE этим входом доказано отдельно для общей рамки перерисовки.
            pass
        elif op.startswith('CALL #'):
            children.add(int(op[-4:], 16))
            de = 'unknown'
        elif op.startswith(('LD DE,', 'LD D,', 'LD E,')):
            de = 'unknown'
        elif re.fullmatch(r'LD (?:A|B|C|BC|H|L|HL|IX|IY),.+|LD \(.+\),(?:A|HL)', op):
            pass
        elif op in ('XOR A', 'OR A', 'AND A', 'DEC A', 'INC A',
                    'ADD HL,DE', 'SBC HL,DE', 'CP #01', 'CP H'):
            pass
        elif op == 'HALT':
            # Нормальное пробуждение сохраняет слова кадра, живой DE может измениться.
            de = 'unknown'
        elif op.startswith('RET'):
            assert op in ('RET', 'RET C', 'RET Z')
            assert de == 'incoming' and stack == root_frame, (pc, de, stack)
            early_returns.add(pc)
            if op == 'RET':
                continue
        else:
            raise AssertionError(('unsupported mission DE transfer', pc, op))
        pending.append((next_pc, de, stack))
    assert reached == {0x6EA4, 0x6F2B}
    assert {0x6E9C, 0x6F14, 0x6F34, 0x6F5D, 0x6FA5, 0x6FAC} <= {pc for pc, _, _ in seen}
    assert maximum_words == 7 and early_returns == {0x6E9F}
    return dict(abstract_states=len(seen), reached_CloseMenuOnRow_calls=sorted(reached),
                own_frame_words_including_return=maximum_words,
                original_DE_restored_at_both_close_calls=True,
                opaque_child_targets=sorted(children), opaque_children_DE_preservation_assumed=False,
                normal_child_returns_wakeups_and_intact_saved_words_required=True,
                branch_flags_overapproximated=True, post_close_continuation_executed=False)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {row['address']: row for group in flow if group['name'] == 'Station'
            for row in group['instructions']}
    checked = set()

    def rows(low, high):
        result = [code[address] for address in sorted(code) if low <= address < high]
        cursor = low
        for row in result:
            raw = bytes.fromhex(row['hex'])
            assert row['address'] == cursor
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            cursor += len(raw)
            checked.add(row['address'])
        assert cursor == high
        return result

    # Проверяется вся непрерывная ветвь десяти удалений и непосредственный сброс callback.
    group = rows(0x6C21, 0x6C6E)
    sources = [0x7B52, 0x7BA9, 0x7C1F, 0x7C7F, 0x7CB7,
               0x7D25, 0x7D54, 0x7CF9, 0x7690, 0x788D]
    expected = []
    for address in sources:
        expected.extend([f'LD DE,(#{address:04X})', 'CALL #C873'])
    expected.extend(['LD HL,#9A58', 'LD (#9A89),HL', 'RET'])
    assert [row['operation'] for row in group] == expected
    assert group[-4]['address'] == 0x6C64
    assert group[-3]['address'] == 0x6C67 and group[-2]['address'] == 0x6C6A
    assert [row['operation'] for row in rows(0x9A58, 0x9A59)] == ['RET']
    # Обёртка удаления не исполняет callback и возвращается после единственного ребёнка.
    drop = rows(0xC873, 0xC87C)
    assert [row['operation'] for row in drop] == ['CALL #CB1C', 'RET Z',
        'XOR A', 'LD (#9A82),A', 'RET']
    remove = rows(0xCB1C, 0xCB52)
    branches = []
    for row in remove:
        operation = row['operation']
        assert not operation.startswith(('CALL ', 'RST ', 'JP (', 'IN ', 'OUT ', 'HALT', 'EI', 'DI'))
        match = re.fullmatch(r'(?:JP|JR)(?: (?:NZ|Z|NC|C|PO|PE|P|M),| )#([0-9A-F]{4})', operation)
        if match:
            target = int(match[1], 16)
            assert 0xCB1C <= target < 0xCB52 and target in code
            branches.append(dict(PC=row['address'], target=target))
    assert sum(row['operation'] == 'LDIR' for row in remove) == 1
    assert remove[-1]['operation'] == 'RET'
    # Перечень прямых входов удаления сохраняется целиком, остальные пути не объявляются разобранными.
    pattern = re.compile(r'(?:CALL|JP|JR)(?: (?:NZ|Z|NC|C|PO|PE|P|M),| )#C873$')
    callers = [dict(phase=region['name'], PC=row['address'], operation=row['operation'])
               for region in flow for row in region['instructions'] if pattern.fullmatch(row['operation'])]
    assert len(callers) == 31 and all(row['phase'] == 'Station' for row in callers)
    for caller in callers:
        address = caller['PC']
        rows(address, address + len(bytes.fromhex(code[address]['hex'])))
    # Сопоставление фиксированных источников ключей с физическими рисователями и исходным связыванием.
    binding_bytes = (reports / 'StationBootBoundItemIndicesVerification.json').read_bytes()
    binding = json.loads(binding_bytes)
    assert binding['passed'] and binding['original_disk_sha256'] == manifest['sha256']
    assert binding['high_index_bytes_all_zero'] and len(binding['bound_draw_handlers']) == 46
    source_map_bytes = (reports / 'SourceMap.json').read_bytes()
    table = next(row for row in json.loads(source_map_bytes)
                 if row['path'] == 'Source/Station/Data/InterfaceItems.asm')
    assert (table['slot'], table['origin'], table['length']) == (4, 0xF0FD, 46 * 16 + 1)
    bound = {}
    for item in binding['bound_draw_handlers']:
        index = item['index']
        assert 0 <= index < 46 and item['record'] == table['origin'] + 16 * index
        start = entries[4]['offset'] + table['offset'] + 16 * index + 12
        assert int.from_bytes(disk[start:start + 2], 'little') == item['draw_handler']
        assert item['operand'] == item['draw_handler'] + 1 and item['operand'] not in bound
        bound[item['operand']] = item
    assert len(bound) == 46
    boot = [row for region in flow if region['name'] == 'StationBoot'
            for row in region['instructions'] if 0x4254 <= row['address'] < 0x4278]
    assert [row['operation'] for row in boot] == [
        'CALL #CB7F', 'LD IX,#F0FD', 'LD C,#00', 'LD DE,#0010',
        'LD A,(IX+#00)', 'CP #80', 'JR Z,#4278', 'LD L,(IX+#0C)',
        'LD H,(IX+#0D)', 'INC HL', 'LD (HL),C', 'INC HL', 'LD (HL),#00',
        'INC C', 'ADD IX,DE', 'JP #4260']
    for row in boot:
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
    fixed, other = [], []
    ordered = sorted(code)
    for caller in callers:
        address = caller['PC']
        previous = code[ordered[ordered.index(address) - 1]]
        match = re.fullmatch(r'LD DE,\(#([0-9A-F]{4})\)', previous['operation'])
        if not match or int(match[1], 16) not in bound:
            other.append(address)
            continue
        rows(previous['address'], address + len(bytes.fromhex(code[address]['hex'])))
        item = bound[int(match[1], 16)]
        fixed.append(dict(PC=address, key_load_PC=previous['address'], key_operand=item['operand'],
                          canonical_index=item['index'], draw_handler=item['draw_handler'],
                          draw_source=item['source']))
    assert len(fixed) == 25
    assert other == [0x6E86, 0x747B, 0x7504, 0x7549, 0x9E48, 0xA7AD]
    assert [item['PC'] for item in fixed if item['canonical_index'] == 20] == [0x6C64]
    # Проверка ключа уведомления на исходном диспетчерном входе, отдельно от фиксированных загрузок DE.
    symbol_bytes = (reports / 'Symbols.json').read_bytes()
    symbols = json.loads(symbol_bytes)
    item = symbols['InterfaceItems.Item10']
    assert item == table['origin'] + 10 * 16
    event = symbols['Station.HandleQueuedMessageHover.Entry']
    action = symbols['Station.HandleQueuedMessageClick.Entry']
    event_start = entries[4]['offset'] + table['offset'] + 10 * 16 + 6
    assert int.from_bytes(disk[event_start:event_start + 2], 'little') == event
    assert event + 3 == action == 0x6E82
    dispatcher_tail = rows(0x9DDA, 0x9E0A)
    assert [row['operation'] for row in dispatcher_tail] == [
        'LD D,H', 'LD E,L', 'LD (#9E31),HL', 'PUSH HL', 'PUSH DE',
        'CALL #9E1F', 'POP DE', 'POP HL', 'LD A,(#9A82)', 'OR A',
        'JR Z,#9E0A', 'XOR A', 'CALL #9EED', 'PUSH HL', 'POP IX',
        'INC HL', 'INC HL', 'INC HL', 'INC HL', 'LD A,(HL)',
        'LD (#CA20),A', 'INC HL', 'INC HL', 'LD A,(HL)', 'INC HL',
        'LD H,(HL)', 'LD L,A', 'INC HL', 'INC HL', 'INC HL',
        'POP AF', 'DEC A', 'LD (#9839),A', 'JP (HL)']
    field_expected = ['PUSH BC', *(['ADD HL,HL'] * 4), 'LD C,#FD',
                      'ADD A,C', 'LD C,A', 'LD A,#F0', 'ADC A,#00',
                      'LD B,A', 'ADD HL,BC', 'OR A', 'POP BC', 'RET']
    field_pc = symbols['Station.GetItemField.Entry']
    assert field_pc == 0x9EED
    for operation in field_expected:
        row = code[field_pc]
        assert row['operation'] == operation
        next_pc = field_pc + len(bytes.fromhex(row['hex']))
        rows(field_pc, next_pc)
        field_pc = next_pc
    assert [row['operation'] for row in rows(0x6E82, 0x6E89)] == [
        'CALL #CBEB', 'RET C', 'JP #C873']
    rows(0xCBEB, 0xCC21)
    de_frame = prove_repaint_DE(code)
    for ignored in (0xCC10, 0xCC1A):
        try:
            prove_repaint_DE(code, ignored_restore=ignored)
        except AssertionError:
            pass
        else:
            raise AssertionError(('missing DE restore was accepted', ignored))
    geometry_bytes = (reports / 'TrackGeometryVerification.json').read_bytes()
    geometry = json.loads(geometry_bytes)
    physical_station = disk[entries[4]['offset']:entries[4]['offset'] + entries[4]['allocated_length']]
    assert geometry['passed'] and geometry['cases'] == 18432
    assert geometry['source_sha256'] == sha256(physical_station).hexdigest()
    # Проверка обеих ветвей закрытия исходного контекстного меню с тем же сохранённым DE.
    menu_item = symbols['InterfaceItems.Item40']
    assert menu_item == table['origin'] + 40 * 16
    menu_event = symbols['Station.HandleContextMenuHover.Entry']
    menu_action = symbols['Station.ActivateContextMenu.Entry']
    menu_start = entries[4]['offset'] + table['offset'] + 40 * 16 + 6
    assert int.from_bytes(disk[menu_start:menu_start + 2], 'little') == menu_event
    assert menu_event + 3 == menu_action == 0x753C
    menu_prefix = rows(0x753C, 0x754C)
    assert [row['operation'] for row in menu_prefix] == [
        'CALL #CBEB', 'RET C', 'DEC A', 'JP Z,#7549',
        'CALL #C85E', 'RET Z', 'RET', 'CALL #C873']
    close_menu = rows(0xC85E, 0xC873)
    assert [row['operation'] for row in close_menu] == [
        'LD A,(#6308)', 'SRL A', 'SRL A', 'SRL A', 'LD C,A',
        'LD A,(#AEC7)', 'SRL A', 'SRL A', 'SRL A', 'CP C', 'RET NZ']
    assert close_menu[-1]['address'] == 0xC872
    close_pattern = re.compile(r'(?:CALL|JP|JR)(?: (?:NZ|Z|NC|C|PO|PE|P|M),| )#C85E$')
    close_callers = [dict(phase=region['name'], PC=row['address'], operation=row['operation'])
                     for region in flow for row in region['instructions']
                     if close_pattern.fullmatch(row['operation'])]
    assert len(close_callers) == 21 and all(row['phase'] == 'Station' for row in close_callers)
    assert any(row['PC'] == 0x7544 for row in close_callers)
    for caller in close_callers:
        pc = caller['PC']
        rows(pc, pc + len(bytes.fromhex(code[pc]['hex'])))
    # Проверка сохранённого ключа обоих слотных окон без предположения о выходном DE TR-DOS.
    slot_contexts = []
    for index, name, call_pc in ((43, 'Save', 0x747B), (44, 'Load', 0x7504)):
        instance = f'InterfaceItems.Item{index:02d}'
        assert symbols[instance] == table['origin'] + 16 * index
        hover = symbols[f'Station.Handle{name}SlotHover.Entry']
        action = symbols[f'Station.Handle{name}SlotAction.Entry']
        transfer = symbols[f'Station.Handle{name}SlotAction.TransferState']
        word_at = entries[4]['offset'] + table['offset'] + 16 * index + 6
        assert int.from_bytes(disk[word_at:word_at + 2], 'little') == hover
        assert hover + 3 == action
        prefix = rows(action, transfer)
        assert [row['operation'] for row in prefix] == [
            'CALL #CBEB', 'RET C', 'DEC A', f'JP Z,#{transfer:04X}',
            'CALL #C85E', 'RET Z', 'RET']
        assert code[call_pc]['operation'] == 'CALL #C873'
        body = rows(transfer, call_pc)
        frame = prove_slot_DE(body)
        try:
            prove_slot_DE(body, ignored_restore=frame['DE_restore_PC'])
        except AssertionError:
            pass
        else:
            raise AssertionError(('missing slot key restore was accepted', name))
        slot_contexts.append(dict(
            action=name, instance=instance, original_item_index=index,
            original_EventHandler=hover, dispatched_action=action,
            original_prefix_instructions=len(prefix), transfer_entry=transfer,
            direct_drop_call=call_pc, implicit_close_call=prefix[4]['address'],
            direct_and_own_CloseMenuOnRow_keys_differ_from_variant_20=True,
            DE_frame=frame, negative_omitted_DE_restore_control_rejected=True,
            original_dispatch_DE_matches_item_index_required=True,
            original_EventHandler_and_shared_RepaintAndFlag_contract_required=True,
            descriptor_copies_and_DOS_must_not_corrupt_saved_words=True,
            actual_DOS_execution_or_all_other_callers_reproved=False))
    # Проверка сброса callback до любого удаления общим закрытием.
    close_all = rows(0xA781, 0xA7B7)
    assert [row['operation'] for row in close_all] == [
        'LD HL,#9A58', 'LD (#9A89),HL', 'LD IX,#F3DE',
        'LD H,(IX+#01)', 'DEC H', 'RET Z', 'INC H', 'LD L,(IX+#00)',
        'INC HL', 'LD A,(HL)', 'INC HL', 'LD H,(HL)', 'LD L,A',
        'PUSH HL', 'CALL #9EEB', 'LD A,(HL)', 'AND #C0', 'POP DE',
        'INC IX', 'INC IX', 'JR Z,#A7AD', 'LD A,(HL)', 'CPL', 'AND #60',
        'JR NZ,#A78B', 'CALL #C873', 'DEC IX', 'DEC IX', 'JP #A78B']
    assert [row['address'] for row in close_all if row['operation'] == 'LD (#9A89),HL'] == [0xA784]
    assert [row['operation'] for row in rows(0x9EEB, 0x9EED)] == ['LD A,#04']
    # Проверка полного решения о группе всплывающего элемента, включая сохранение результата CP до JP.
    popup = rows(0x9E1F, 0x9E4E)
    assert [row['operation'] for row in popup] == [
        'LD HL,(#9CA6)', 'INC HL', 'LD B,(HL)', 'DEC B', 'RET Z',
        'INC B', 'DEC HL', 'LD C,(HL)', 'INC BC', 'LD A,(BC)',
        'INC BC', 'LD E,A', 'LD A,(BC)', 'LD D,A', 'PUSH HL',
        'LD HL,#FFF0', 'XOR A', 'SBC HL,DE', 'JR Z,#9E40',
        'LD L,E', 'LD H,D', 'CALL #9EEB', 'LD A,(HL)', 'AND #E0',
        'CP #20', 'POP HL', 'INC HL', 'INC HL', 'JP NZ,#9E22',
        'CALL #C873', 'JP #9E1F']
    popup_bytes = (reports / 'VariantPopupRemovalVerification.json').read_bytes()
    popup_evidence = json.loads(popup_bytes)
    assert popup_evidence['passed'] and popup_evidence['cases'] == 1024
    assert popup_evidence['original_disk_sha256'] == manifest['sha256']
    assert popup_evidence['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert popup_evidence['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/CheckVariantPopupRemoval.py').read_bytes()).hexdigest()
    assert popup_evidence['totals'] == dict(kept=928, removed=96)
    assert len(popup_evidence['profiles']) == 1024
    for profile in popup_evidence['profiles']:
        assert profile['removed'] == (profile['skipped_index'] != 20 and profile['flags'] & 0xE0 == 0x20)
    # Младшие пять битов, включая неизвестный бит 3, не участвуют в выборе удаляемой группы.
    for flags in range(32):
        groups = {0 if skipped == 20 else flags & 0xE0 for skipped in range(65536)}
        assert groups == {0}
    # При неподтверждённом изменении группы вывод о сохранении панели действительно перестаёт действовать.
    assert dict(flags=0x20, skipped_index=0, removed=True, flag_reads=1) in popup_evidence['profiles']
    assert dict(flags=0x20, skipped_index=20, removed=False, flag_reads=0) in popup_evidence['profiles']
    rules = []
    fixed_by_pc = {row['PC']: row for row in fixed}
    for caller in callers:
        pc = caller['PC']
        if pc in fixed_by_pc:
            key = fixed_by_pc[pc]['canonical_index']
            rule = 'variant_removed_then_callback_cleared' if key == 20 else 'other_key_after_original_binding'
        elif pc == 0x6E86:
            rule = 'other_key_10_under_original_notification_dispatch'
        elif pc == 0x7549:
            rule = 'other_key_40_under_original_menu_dispatch'
        elif pc in (0x747B, 0x7504):
            rule = 'other_slot_key_restored_after_normal_DOS_return'
        elif pc == 0x9E48:
            rule = 'variant_kept_if_its_Flags_group_remains_zero'
        elif pc == 0xA7AD:
            rule = 'callback_cleared_before_any_close_all_removal'
        else:
            raise AssertionError(('direct removal has no conditional rule', pc))
        rules.append(dict(PC=pc, conditional_rule=rule))
    assert len(rules) == len({row['PC'] for row in rules}) == 31
    # Проверка коротких диспетчерных префиксов всех последовательных входов удаления.
    rows(0xCBE0, 0xCBEB)
    gate_frames = {f'{entry:04X}': prove_repaint_DE(code, entry=entry)
                   for entry in (0xCBE0, 0xCBE2, 0xCBEB)}
    for entry in (0xCBE0, 0xCBE2):
        for ignored in (0xCC10, 0xCC1A):
            try:
                prove_repaint_DE(code, ignored_restore=ignored, entry=entry)
            except AssertionError:
                pass
            else:
                raise AssertionError(('gate accepted missing DE restore', entry, ignored))
    action_indices = {}
    for index in range(46):
        word_at = entries[4]['offset'] + table['offset'] + 16 * index + 6
        target = (int.from_bytes(disk[word_at:word_at + 2], 'little') + 3) & 65535
        assert target in code
        action_indices.setdefault(target, []).append(index)
    function_bytes = (reports / 'Functions.json').read_bytes()
    functions = [row for row in json.loads(function_bytes) if row['region'] == 'Station']
    short_close, remaining_close = [], []
    for caller in close_callers:
        pc = caller['PC']
        row = code[pc]
        owner = [item for item in functions if item['slot'] == row['slot']
                 and item['offset'] <= row['offset'] < item['end_offset']]
        assert len(owner) == 1
        owner = owner[0]
        if pc == 0x6F2B:
            remaining_close.append(pc)
            continue
        prefix = rows(owner['address'], pc + len(bytes.fromhex(row['hex'])))
        gate = re.fullmatch(r'CALL #(CBE0|CBE2|CBEB)', prefix[0]['operation'])
        assert gate and len(action_indices[owner['address']]) == 1
        for instruction in prefix[1:-1]:
            op = instruction['operation']
            assert (op in ('RET C', 'RET Z', 'DEC A', 'AND A', 'LD A,(#9839)')
                    or re.fullmatch(r'(?:JP|JR) (?:Z|M),#[0-9A-F]{4}', op)), (pc, op)
        assert prefix[-1]['operation'] in ('CALL #C85E', 'JP #C85E')
        index = action_indices[owner['address']][0]
        short_close.append(dict(
            PC=pc, action_entry=owner['address'], action_name=owner['name'],
            original_item_index=index, gate=int(gate[1], 16),
            original_prefix_instructions=len(prefix),
            DE_preserved_on_original_prefix_path=True,
            original_variant_key=index == 20))
    assert len(short_close) == 20 and remaining_close == [0x6F2B]
    assert [(row['PC'], row['original_item_index']) for row in short_close
            if row['original_variant_key']] == [(0x7843, 20)]
    # Проверка флага выхода обёртки удаления, внутренние флаги поиска не подставляются вместо её результата.
    assert [row['operation'] for row in drop] == [
        'CALL #CB1C', 'RET Z', 'XOR A', 'LD (#9A82),A', 'RET']
    drop_zero_cases = []
    for child_Z in (False, True):
        # RET Z сохраняет единицу, другая ветвь получает её от XOR A перед собственным RET.
        return_Z = child_Z if child_Z else True
        assert return_Z
        drop_zero_cases.append(dict(RemoveItemDraw_return_Z=child_Z, DropItemDraw_return_Z=return_Z))
    variant_close_tail = rows(0x7843, 0x784F)
    assert [row['operation'] for row in variant_close_tail] == [
        'CALL #C85E', 'JR NZ,#784E', 'LD HL,#9A58', 'LD (#9A89),HL', 'RET']
    # Проверка последнего входа закрытия через физическую FMissionActionFrame обеих процедур.
    rows(0x6E9C, 0x6F42)
    rows(0x6F5D, 0x6FB5)
    frame_symbols = structure_symbols()
    assert frame_symbols['FMISSIONACTIONFRAME'] == 14
    for offset, field in enumerate(('SAVEDIY', 'SAVEDIX', 'SAVEDAF', 'SAVEDBC',
                                    'SAVEDHL', 'SAVEDDE', 'RETURNADDRESS')):
        assert frame_symbols['FMISSIONACTIONFRAME.' + field] == 2 * offset
    assert action_indices[0x6E9C] == [31]
    mission_frame = prove_mission_DE(code)
    try:
        prove_mission_DE(code, ignored_restore=0x6F2A)
    except AssertionError:
        pass
    else:
        raise AssertionError('Mission close accepted omitted DE restoration')
    close_rules = [dict(PC=item['PC'], original_item_index=item['original_item_index'],
                        proof='short_original_dispatch_prefix') for item in short_close]
    close_rules.append(dict(PC=0x6F2B, original_item_index=31, proof='shared_mission_stack_frame'))
    assert {item['PC'] for item in close_rules} == {item['PC'] for item in close_callers}
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        checked_original_instructions=len(checked), group_entry=0x6C21,
        removal_key_sources=sources, variant_key_source=0x788D, variant_drop_call=0x6C64,
        callback_clear_setup=0x6C67, callback_clear_store=0x6C6A,
        callback_target_word=0x9A89, callback_replacement=0x9A58, return_PC=0x6C6D,
        DropItemDraw_direct_call_census=callers,
        fixed_bound_key_callers=dict(
            binding_report_sha256=sha256(binding_bytes).hexdigest(),
            source_map_sha256=sha256(source_map_bytes).hexdigest(),
            physical_DrawHandler_words_checked=46, original_binding_instructions_checked=len(boot),
            fixed_key_call_sites=fixed, fixed_key_call_count=25,
            only_fixed_key_call_for_variant_panel=0x6C64,
            other_direct_key_contexts=other,
            original_binding_completed_and_operand_values_preserved_required=True,
            original_preceding_key_load_reaches_each_call_required=True,
            arbitrary_internal_entries_or_runtime_index_integrity_proved=False,
            binding_CPU_report_reexecuted=False,
            CloseMenuOnRow_fallthrough_still_separate=True),
        queued_message_dispatch_key=dict(
            call_PC=0x6E86, original_item_index=10, instance='InterfaceItems.Item10',
            original_event_handler=event, dispatched_action=action,
            symbol_registry_sha256=sha256(symbol_bytes).hexdigest(), DE_frame=de_frame,
            geometry_report_sha256=sha256(geometry_bytes).hexdigest(),
            geometry_CPU_cases_retained=18432, geometry_CPU_profiles_reexecuted=False,
            dispatcher_saved_DE_and_field_lookup_checked=True,
            dispatcher_tail_original_instructions=len(dispatcher_tail),
            GetItemField_original_instructions=len(field_expected),
            negative_omitted_DE_restore_controls_rejected=[0xCC10, 0xCC1A],
            original_dispatch_DE_matches_item_index_required=True,
            original_EventHandler_and_normal_helper_contracts_required=True,
            removal_key_10_differs_from_variant_key_20=True,
            all_other_callers_or_runtime_EventHandler_integrity_proved=False),
        remaining_direct_key_contexts_under_declared_contracts=[
            address for address in other if address not in (0x6E86, 0x747B, 0x7504, 0x7549)],
        save_load_dispatch_keys=slot_contexts,
        remaining_variable_key_context_rules=dict(
            CloseAllItems=dict(call_PC=0xA7AD, original_instructions=len(close_all),
                callback_clear_PC=0xA784, callback_replacement=0x9A58,
                clear_precedes_loop_and_all_removals=True,
                child_callback_calls=0,
                normal_children_and_list_stack_destinations_disjoint_from_callback_required=True,
                HeadOperand_must_match_fixed_list_F3DE=True),
            RemoveOtherPopups=dict(call_PC=0x9E48, original_instructions=len(popup),
                variant_key=20, qualified_Flags=list(range(32)), qualified_group=0,
                original_and_bit0_toggled_values=[2, 3],
                symbolic_skipped_index_values_per_Flags=65536,
                symbolic_Flags_and_skipped_word_combinations=32 * 65536,
                all_skipped_words_preserve_variant_under_qualified_Flags=True,
                retained_CPU_profiles_match_original_group_decision=True,
                retained_CPU_report_sha256=sha256(popup_bytes).hexdigest(),
                retained_CPU_cases=1024, retained_CPU_positive_removals=96,
                retained_CPU_profiles_reexecuted=False,
                correct_wrapper_index_and_original_GetItemFlags_contract_required=True,
                group_preservation_by_all_writers_proved=False)),
        direct_call_context_classification=rules,
        direct_call_contexts_with_conditional_rule=31,
        direct_contexts_without_conditional_rule=[],
        CloseMenuOnRow_short_dispatch_contexts=dict(
            functions_sha256=sha256(function_bytes).hexdigest(),
            original_EventHandler_words_checked=46, repaint_gate_frames=gate_frames,
            qualified_contexts=short_close, qualified_context_count=20,
            original_variant_close_context=0x7843,
            DropItemDraw_return_Z_cases=drop_zero_cases,
            DropItemDraw_all_normal_returns_have_Z_set=True,
            matching_CloseMenuOnRow_falls_through_to_DropItemDraw=True,
            variant_close_original_tail_instructions=len(variant_close_tail),
            variant_close_callback_clear_PC=0x784B,
            variant_close_locally_clears_callback_after_matching_row=True,
            separate_mission_frame_contexts=remaining_close,
            normal_dispatch_DE_and_original_EventHandler_required=True,
            normal_child_contracts_and_intact_frames_required=True,
            entry_after_external_tail_reentry_or_changed_prefix_not_covered=True,
            global_callback_request_and_list_invariant_proved=False),
        CloseMenuOnRow_mission_frame_context=dict(
            original_item_index=31, dispatched_action=0x6E9C, delayed_close_call=0x6F2B,
            CancelMission_entry=0x6F5D, shared_finish=0x6F14,
            structure='FMissionActionFrame', structure_bytes=14,
            structures_sha256=sha256((ROOT / 'Includes/Structs/Include.inc').read_bytes()).hexdigest(),
            structure_parser_sha256=sha256((ROOT / 'Tools/Disasm/VerifySources.py').read_bytes()).hexdigest(),
            frame_proof=mission_frame, negative_omitted_DE_restore_control_rejected=True,
            original_dispatch_DE_and_EventHandler_required=True,
            phase_handoffs_or_nonreturning_script_paths_not_reachability_proof=True,
            global_frame_integrity_or_callback_lifecycle_proved=False),
        CloseMenuOnRow_direct_context_classification=close_rules,
        CloseMenuOnRow_direct_contexts_with_conditional_rule=21,
        CloseMenuOnRow_contexts_without_conditional_rule=[],
        context_menu_dispatch_key=dict(
            call_PC=0x7549, original_item_index=40, instance='InterfaceItems.Item40',
            original_event_handler=menu_event, dispatched_action=menu_action,
            symbol_registry_sha256=sha256(symbol_bytes).hexdigest(),
            shared_RepaintAndFlag_DE_frame=de_frame,
            action_prefix_original_instructions=len(menu_prefix),
            direct_drop_key_40_differs_from_variant_key_20=True,
            CloseMenuOnRow_call_PC=0x7544,
            CloseMenuOnRow_original_instructions=len(close_menu),
            CloseMenuOnRow_direct_call_census=close_callers,
            CloseMenuOnRow_preserves_DE_before_fallthrough=True,
            implicit_DropItemDraw_entry=0xC873,
            implicit_drop_from_menu_uses_key_40=True,
            original_dispatch_DE_matches_item_index_required=True,
            original_EventHandler_and_normal_helper_contracts_required=True,
            other_20_CloseMenuOnRow_contexts_exhausted=False,
            all_other_callers_or_runtime_EventHandler_integrity_proved=False),
        RemoveItemDraw_branches=branches, child_callback_calls=0,
        periodic_call_between_variant_removal_and_clear=False,
        assumptions=['Достигнута исходная ветвь #6C21 с сохранным кодом',
                     'Индексы обёрток, список и стек удовлетворяют договорам удаления',
                     'Каждый вызов удаления нормально возвращается',
                     'Нет IRQ/NMI с повторным входом в MainLoop и внешнего изменения callback'],
        other_drop_paths_or_fallthrough_entries_exhausted=False,
        all_list_writers_or_global_callback_lifecycle_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = inspect()
    (ROOT / 'Tools/Disasm/Reports/VariantCallbackRemovalInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Группа карты: после удаления панели callback сбрасывается до возврата, дочерних callback нет.')
