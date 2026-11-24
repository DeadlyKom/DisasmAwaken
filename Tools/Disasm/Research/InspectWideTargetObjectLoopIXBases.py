"""Выравнивание IX обходчика, рамки диспетчера и выбранных фазовых обработчиков.

Документация: ../../../Docs/ActionWideVectorState.md#база-ix-обходчика-и-диспетчера
"""
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'Action'
            for row in group['instructions']}
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = {row['name']: row for row in json.loads(functions_bytes) if row['region'] == 'Action'}
    census_bytes = (reports / 'WideTargetIndexedStoresInspection.json').read_bytes()
    census = json.loads(census_bytes)
    assert census['passed'] and census['original_disk_sha256'] == manifest['sha256']
    assert census['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert census['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/InspectWideTargetIndexedStores.py').read_bytes()).hexdigest()
    checked = set()

    def body(name):
        owner = functions[name]
        pc = owner['address']
        stop = pc + owner['end_offset'] - owner['offset']
        result = {}
        while pc < stop:
            row = code[pc]
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            result[pc] = row
            checked.add(pc)
            pc += len(raw)
        assert pc == stop
        return result

    names = ('UpdateObjects', 'CheckRecordEffectThreshold', 'ResumeAfterRecordEffect',
             'DispatchObjectState', 'SetClass18ObjectState')
    graph = {}
    for name in names:
        graph.update(body(name))
    for name in ('CountClass3LinksUpToTwo', 'ApplyIndexedDelta'):
        child = body(name)
        assert not any(row['operation'].startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'POP IX', 'EX (SP),IX', 'CALL ', 'RST '))
                       for row in child.values())
        for row in child.values():
            branch = re.fullmatch(r'(?:JP|JR|DJNZ) (?:(?:\w+),)?#([0-9A-F]{4})', row['operation'])
            if branch:
                assert int(branch[1], 16) in child
    # Сложные дети учитываются по существующим договорам, исходные тела при этом сверяются с TRD.
    body('PrepareLargeEffect')
    body('PrepareRecordScale')
    assert [graph[pc]['operation'] for pc in (0xF729, 0xF735, 0xF738)] == [
        'LD IX,#A0C0', 'LD DE,#0040', 'ADD IX,DE']
    assert [graph[pc]['operation'] for pc in (0xF857, 0xF859, 0xF85C, 0xF85D, 0xF85E, 0xF860, 0xF863)] == [
        'PUSH IX', 'LD DE,#F85E', 'PUSH DE', 'JP (HL)', 'POP IX', 'CALL #E55C', 'JP #F735']
    sites = [row for row in census['sites'] if row['source'] in {functions[name]['path'] for name in names}]
    assert len(sites) == 10 and all(row['index_register'] == 'IX' for row in sites)
    stores = {row['PC']: row for row in sites}
    # Расчёт всех локальных ветвей с отдельным состоянием сохранённого IX, код обработчика не подменяется исполнением.
    pending = [(0xF729, False, None)]
    seen = set()
    qualified = set()
    while pending:
        pc, aligned, saved = pending.pop()
        if (pc, aligned, saved) in seen:
            continue
        seen.add((pc, aligned, saved))
        row = graph[pc]
        op = row['operation']
        if pc in stores:
            assert aligned, (pc, 'Не доказано выравнивание текущей записи')
            qualified.add(pc)
        if op == 'LD IX,#A0C0':
            assert pc == 0xF729
            aligned = True
        elif op == 'ADD IX,DE':
            assert pc == 0xF738 and graph[pc - 3]['operation'] == 'LD DE,#0040'
        elif op == 'PUSH IX':
            assert pc == 0xF857 and saved is None
            saved = aligned
        elif op == 'POP IX':
            assert pc == 0xF85E and saved is not None
            aligned, saved = saved, None
        else:
            assert not op.startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'EX (SP),IX'))
        if op == 'JP (HL)':
            assert pc == 0xF85D and saved is True and aligned
            # Абстрактный нормальный возврат, сам обработчик может менять IX, сохранённое слово остаётся прежним.
            pending.append((0xF85E, False, saved))
            continue
        call = re.fullmatch(r'CALL (?:(\w+),)?#([0-9A-F]{4})', op)
        if call:
            assert int(call[2], 16) in (0x62CF, 0x638C, 0xEA29, 0xE55C)
        if op == 'RET':
            continue
        next_pc = pc + len(bytes.fromhex(row['hex']))
        branch = re.fullmatch(r'(?:JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]{4})', op)
        if branch:
            pending.append((int(branch[2], 16), aligned, saved))
            if branch[1] is None and not op.startswith('DJNZ '):
                continue
        else:
            assert not op.startswith(('JP ', 'JR ', 'DJNZ ', 'RST '))
        pending.append((next_pc, aligned, saved))
    assert qualified == set(stores)
    loop_instruction_count = len(checked)
    # Проверка фактического выбора двух фазовых обработчиков из исходной таблицы.
    assert [graph[pc]['operation'] for pc in (0xF847, 0xF84A, 0xF84C, 0xF84D, 0xF84F,
                                            0xF852, 0xF853, 0xF854, 0xF855, 0xF856)] == [
        'LD A,(IX+#0A)', 'SLA A', 'LD L,A', 'LD H,#00', 'LD DE,#EF50',
        'ADD HL,DE', 'LD A,(HL)', 'INC HL', 'LD H,(HL)', 'LD L,A']
    phase_handlers = []
    phase_sites = []
    phase_specs = ((4, 'StepFastRecordPhases', (0xF6CD,), 5),
                   (0x11, 'StepTimedPhasePattern', (0xF0F8,), 5),
                   (7, 'StepTimedRecordDecay', (0xF0F8, 0xF394), 2),
                   (0x13, 'AdvanceObjectPhaseWait', (0xF0F8,), 3),
                   (0x14, 'AdvanceObjectOffsetRise', (0xF0F8,), 4),
                   (0x15, 'AdvanceObjectOffsetFall', (0xF0F8,), 3))
    table_map_bytes = (reports / 'SourceMap.json').read_bytes()
    table_map = next(row for row in json.loads(table_map_bytes)
                     if row['path'] == 'Source/Action/Data/ObjectStateHandlers.asm')
    assert (table_map['slot'], table_map['origin'], table_map['offset'], table_map['length']) == (17, 0xEF50, 0x8F50, 44)
    for state, name, tails, expected_count in phase_specs:
        rows = body(name)
        entry = min(rows)
        table_address = 0xEF50 + 2 * state
        table_offset = entries[17]['offset'] + table_address - 0x6000
        assert int.from_bytes(disk[table_offset:table_offset + 2], 'little') == entry
        assert not any(row['operation'].startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'POP IX',
                                                    'EX (SP),IX', 'CALL ', 'RST ')) for row in rows.values())
        # В обоих префиксах ветви уходят только в общий хвост после локальных записей.
        for row in rows.values():
            branch = re.fullmatch(r'(?:JP|JR|DJNZ) (?:(?:\w+),)?#([0-9A-F]{4})', row['operation'])
            if branch:
                assert int(branch[1], 16) in rows or int(branch[1], 16) in tails
        group_sites = [row for row in census['sites'] if row['source'] == functions[name]['path']]
        assert len(group_sites) == expected_count and all(row['index_register'] == 'IX' for row in group_sites)
        phase_sites.extend(group_sites)
        phase_handlers.append(dict(name=name, StateCode=state, table_address=table_address,
            original_word=disk[table_offset:table_offset + 2].hex(), entry=entry,
            qualified_sites=group_sites, count=expected_count,
            tail_exit=tails[0] if len(tails) == 1 else None, tail_exits=list(tails),
            tail_instructions_covered=False, no_local_calls_or_IX_mutations=True))
    # Проверка достигнутого из State07 хвоста удаления, IX не подменяется между передачей и записью.
    release = body('MarkRecordForReuse')
    assert [row['operation'] for row in release.values()] == [
        'LD (IX+#01),#80', 'LD (IX+#00),#00', 'LD (IX+#18),#FF', 'RET']
    release_sites = [row for row in census['sites'] if row['source'] == functions['MarkRecordForReuse']['path']]
    assert len(release_sites) == 3 and all(row['index_register'] == 'IX' for row in release_sites)
    # Проверка State05 и замкнутой группы детей, у которых нет команд изменения IX.
    linked = body('HandleLinkedPhaseState')
    linked_table_offset = entries[17]['offset'] + 0xEF5A - 0x6000
    assert int.from_bytes(disk[linked_table_offset:linked_table_offset + 2], 'little') == min(linked) == 0xF289
    helper_names = ('CheckCandidateListReady', 'CheckCandidateListClass', 'FindNearestListedRecord',
                    'RecordIndexToAddress', 'MaxRecordDeltaHigh', 'CreateCargoAndUpdateList',
                    'FindReusableRecord', 'RecordAddressToIndex', 'PrepareLinkedRecordContext',
                    'SpawnClass9ForClass8', 'SpawnLinkedClass9Records', 'NextRandomWord11',
                    'StepRandomizedThirdPhase', 'NextRandomWord0', 'StepFoldedRandom')
    helpers = {}
    for name in helper_names:
        helpers.update(body(name))
    for pc, row in helpers.items():
        op = row['operation']
        assert not op.startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'POP IX', 'EX (SP),IX')), (pc, op)
        call = re.fullmatch(r'CALL (?:(?:\w+),)?#([0-9A-F]{4})', op)
        if call:
            assert int(call[1], 16) in helpers
        branch = re.fullmatch(r'(?:JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]{4})', op)
        if branch:
            assert int(branch[2], 16) in helpers
        else:
            assert not op.startswith(('JP ', 'JR ', 'DJNZ ', 'RST '))
        if op != 'RET' and not (branch and branch[1] is None and not op.startswith('DJNZ ')):
            assert pc + len(bytes.fromhex(row['hex'])) in helpers
    linked_sites = [row for row in census['sites'] if row['source'] == functions['HandleLinkedPhaseState']['path']
                    and row['index_register'] == 'IX']
    helper_sites = [row for row in census['sites'] if row['index_register'] == 'IX'
                    and row['source'] in {functions[name]['path'] for name in helper_names}]
    assert len(linked_sites) == 6
    assert len([row for row in helper_sites if row['source'] == functions['StepRandomizedThirdPhase']['path']]) == 5
    linked_stores = {row['PC'] for row in linked_sites}
    linked_pending = [(0xF289, True)]
    linked_seen = set()
    linked_qualified = set()
    called_helper_entries = set()
    linked_tails = set()
    while linked_pending:
        pc, aligned = linked_pending.pop()
        if (pc, aligned) in linked_seen:
            continue
        linked_seen.add((pc, aligned))
        if pc not in linked:
            assert pc in (0xF0F8, 0xF24F, 0xF6BD, 0xF201)
            linked_tails.add(pc)
            continue
        row = linked[pc]
        op = row['operation']
        assert not op.startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'POP IX', 'EX (SP),IX'))
        if pc in linked_stores:
            assert aligned
            linked_qualified.add(pc)
        call = re.fullmatch(r'CALL #([0-9A-F]{4})', op)
        if call:
            target = int(call[1], 16)
            if target == 0x64DF:
                aligned = False
            else:
                assert target in helpers and aligned, (pc, op)
                called_helper_entries.add(target)
        if op == 'JP (HL)':
            assert pc == 0xF2C6
            continue
        branch = re.fullmatch(r'(?:JP|JR) (?:(\w+),)?#([0-9A-F]{4})', op)
        if branch:
            linked_pending.append((int(branch[2], 16), aligned))
            if branch[1] is None:
                continue
        linked_pending.append((pc + len(bytes.fromhex(row['hex'])), aligned))
    assert linked_qualified == linked_stores and 0x6201 in called_helper_entries
    # Проверка всех входов замкнутых детей, вызываемых из родителя, включая последовательный вход обёртки класса 8.
    reachable_helpers = set()
    helper_pending = list(called_helper_entries)
    while helper_pending:
        pc = helper_pending.pop()
        if pc in reachable_helpers:
            continue
        reachable_helpers.add(pc)
        row = helpers[pc]
        op = row['operation']
        call = re.fullmatch(r'CALL (?:(?:\w+),)?#([0-9A-F]{4})', op)
        if call:
            helper_pending.append(int(call[1], 16))
        branch = re.fullmatch(r'(?:JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]{4})', op)
        if branch:
            helper_pending.append(int(branch[2], 16))
        if op != 'RET' and not (branch and branch[1] is None and not op.startswith('DJNZ ')):
            helper_pending.append(pc + len(bytes.fromhex(row['hex'])))
    assert all(row['PC'] in reachable_helpers for row in helper_sites)
    # Проверка State0B/State12 и общих фазовых префиксов до передачи в вычислитель 6D06.
    classifier = body('ClassifyCoordinateRegion')
    for pc, row in classifier.items():
        op = row['operation']
        assert not op.startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'POP IX', 'EX (SP),IX', 'CALL ', 'RST '))
        branch = re.fullmatch(r'(?:JP|JR) (?:(?:\w+),)?#([0-9A-F]{4})', op)
        if branch:
            assert int(branch[1], 16) in classifier
    common_names = ('SpawnPeriodicClass3Record', 'AcquireLinkAndApplyOffsets',
                    'ApplyRecordLocalOffsets', 'PrepareObjectOffsetTransform', 'ResetRecordUpdateBases')
    common = {}
    for name in common_names:
        common.update(body(name))
    phase_common_graph = dict(common)
    phase_common_graph.update(release)
    phase_common_roots = []
    for group in phase_handlers:
        phase_common_graph.update(body(group['name']))
        phase_common_roots.append(group['entry'])
    additional_state_words = []
    for state, name in ((0x0B, 'SpawnPeriodicClass3Record'), (0x12, 'AcquireLinkAndApplyOffsets')):
        entry = functions[name]['address']
        address = 0xEF50 + state * 2
        offset = entries[17]['offset'] + address - 0x6000
        assert int.from_bytes(disk[offset:offset + 2], 'little') == entry
        phase_common_roots.append(entry)
        additional_state_words.append(dict(StateCode=state, table_address=address,
            entry=entry, original_word=disk[offset:offset + 2].hex()))
    common_sites = [row for row in census['sites'] if row['index_register'] == 'IX'
                    and row['source'] in {functions[name]['path'] for name in common_names}]
    assert len(common_sites) == 7
    common_seen = set()
    common_pending = list(phase_common_roots)
    while common_pending:
        pc = common_pending.pop()
        if pc == 0x6D06 or pc in common_seen:
            continue
        common_seen.add(pc)
        row = phase_common_graph[pc]
        op = row['operation']
        assert not op.startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'POP IX', 'EX (SP),IX'))
        call = re.fullmatch(r'CALL (?:(?:\w+),)?#([0-9A-F]{4})', op)
        if call:
            assert int(call[1], 16) in helpers or int(call[1], 16) == 0x6E2B
        branch = re.fullmatch(r'(?:JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]{4})', op)
        if branch:
            common_pending.append(int(branch[2], 16))
        else:
            assert not op.startswith(('JP ', 'JR ', 'DJNZ ', 'RST '))
        if op != 'RET' and not (branch and branch[1] is None and not op.startswith('DJNZ ')):
            common_pending.append(pc + len(bytes.fromhex(row['hex'])))
    assert all(row['PC'] in common_seen for row in common_sites)
    # Проверка локальных писателей State02 до первого сложного движения, сам вычислительный хвост не исполняется.
    linked_target = body('HandleLinkedTargetState')
    vector_loader = body('LoadLinkedRecordVectors')
    for pc, row in vector_loader.items():
        op = row['operation']
        assert not op.startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'POP IX', 'EX (SP),IX', 'CALL ', 'RST '))
        branch = re.fullmatch(r'(?:JP|JR) (?:(?:\w+),)?#([0-9A-F]{4})', op)
        if branch:
            assert int(branch[1], 16) in vector_loader
        else:
            assert not op.startswith(('JP ', 'JR ', 'DJNZ '))
    target_table_offset = entries[17]['offset'] + 0xEF54 - 0x6000
    assert int.from_bytes(disk[target_table_offset:target_table_offset + 2], 'little') == 0xF138
    target_sites = [row for row in census['sites'] if row['index_register'] == 'IX'
                    and row['source'] == functions['HandleLinkedTargetState']['path']]
    assert len(target_sites) == 6 and all(row['PC'] < 0xF201 for row in target_sites)
    target_stores = {row['PC'] for row in target_sites}
    target_pending = [(0xF138, True)]
    target_seen = set()
    target_qualified = set()
    target_boundaries = {0xF201, 0xF0F8, 0xF6BD, 0xF24F, 0xF21C}
    while target_pending:
        pc, aligned = target_pending.pop()
        if pc in target_boundaries or (pc, aligned) in target_seen:
            continue
        target_seen.add((pc, aligned))
        row = linked_target[pc]
        op = row['operation']
        assert not op.startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'POP IX', 'EX (SP),IX'))
        if pc in target_stores:
            assert aligned
            target_qualified.add(pc)
        call = re.fullmatch(r'CALL #([0-9A-F]{4})', op)
        if call:
            destination = int(call[1], 16)
            if destination == 0x64DF:
                aligned = False
            else:
                assert (destination in helpers or destination == 0xE794) and aligned, (pc, op)
        if op == 'JP (HL)':
            assert pc == 0xF175
            continue
        branch = re.fullmatch(r'(?:JP|JR) (?:(\w+),)?#([0-9A-F]{4})', op)
        if branch:
            target_pending.append((int(branch[2], 16), aligned))
            if branch[1] is None:
                continue
        target_pending.append((pc + len(bytes.fromhex(row['hex'])), aligned))
    assert target_qualified == target_stores
    # Проверка State08 до сообщения и временного переключения IX на целевой объект.
    arrival = body('ApproachTargetRecordAndResolve')
    arrival_helpers = dict(helpers)
    for name in ('SelectRecordByIndex', 'RecordIXToIndex', 'ApproachWordAndAccumulate', 'MarkRecordForReuse'):
        arrival_helpers.update(body(name))
    for pc, row in arrival_helpers.items():
        op = row['operation']
        assert not op.startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'POP IX', 'EX (SP),IX'))
        call = re.fullmatch(r'CALL (?:(?:\w+),)?#([0-9A-F]{4})', op)
        if call:
            assert int(call[1], 16) in arrival_helpers
        branch = re.fullmatch(r'(?:JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]{4})', op)
        if branch:
            assert int(branch[2], 16) in arrival_helpers
        else:
            assert not op.startswith(('JP ', 'JR ', 'DJNZ ', 'RST '))
        if op != 'RET' and not (branch and branch[1] is None and not op.startswith('DJNZ ')):
            assert pc + len(bytes.fromhex(row['hex'])) in arrival_helpers
    arrival_table_offset = entries[17]['offset'] + 0xEF60 - 0x6000
    assert int.from_bytes(disk[arrival_table_offset:arrival_table_offset + 2], 'little') == 0xF57F
    arrival_sites = [row for row in census['sites'] if row['index_register'] == 'IX'
                     and row['source'] == functions['ApproachTargetRecordAndResolve']['path']]
    assert len(arrival_sites) == 12 and all(row['PC'] < 0xF630 for row in arrival_sites)
    arrival_stores = {row['PC'] for row in arrival_sites}
    arrival_pending = [(0xF57F, True)]
    arrival_seen = set()
    arrival_qualified = set()
    arrival_release_called_aligned = False
    while arrival_pending:
        pc, aligned = arrival_pending.pop()
        if pc in (0xF630, 0xF65E) or (pc, aligned) in arrival_seen:
            continue
        arrival_seen.add((pc, aligned))
        row = arrival[pc]
        op = row['operation']
        assert not op.startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'POP IX', 'EX (SP),IX'))
        if pc in arrival_stores:
            assert aligned
            arrival_qualified.add(pc)
        call = re.fullmatch(r'CALL #([0-9A-F]{4})', op)
        if call:
            destination = int(call[1], 16)
            if destination == 0x6040:
                aligned = False
            else:
                assert destination in arrival_helpers and aligned, (pc, op)
                if destination == 0xF394:
                    assert pc == 0xF629
                    arrival_release_called_aligned = True
        if op == 'RET':
            continue
        branch = re.fullmatch(r'(?:JP|JR) (?:(\w+),)?#([0-9A-F]{4})', op)
        if branch:
            arrival_pending.append((int(branch[2], 16), aligned))
            if branch[1] is None:
                continue
        else:
            assert not op.startswith(('JP ', 'JR ', 'DJNZ ', 'RST '))
        arrival_pending.append((pc + len(bytes.fromhex(row['hex'])), aligned))
    assert arrival_qualified == arrival_stores and arrival_release_called_aligned
    # Перенос доказательства конкретного банкового вызова, независимо от ветвей родителя создания.
    callback_bytes = (reports / 'WideTargetSpawnIXBasesInspection.json').read_bytes()
    callback_report = json.loads(callback_bytes)
    assert callback_report['passed'] and callback_report['original_disk_sha256'] == manifest['sha256']
    assert callback_report['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert callback_report['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/InspectWideTargetSpawnIXBases.py').read_bytes()).hexdigest()
    callback = callback_report['callback_IX_preservation']
    assert callback['target'] == 0xEC00 and callback['bank_return'] == 0x6D00
    assert callback['voxel_branches_closed'] and callback['voxel_has_no_IX_use_or_nested_calls']
    assert callback['page_selector_has_no_IX_mutation_or_nested_calls'] and callback['object_header_IX_preserved']
    assert callback['independent_of_spawn_parent_branch_choices']
    effect_prefixes = []
    effect_sites = []
    for state, name, boundaries in ((6, 'StartSmallRecordEffect', ()),
                                     (0x10, 'StepTimedLinkedOverlay', (0xF3DA, 0xF0F8))):
        rows = body(name)
        entry = min(rows)
        table_address = 0xEF50 + state * 2
        offset = entries[17]['offset'] + table_address - 0x6000
        assert int.from_bytes(disk[offset:offset + 2], 'little') == entry
        group_sites = [row for row in census['sites'] if row['index_register'] == 'IX'
                       and row['source'] == functions[name]['path']]
        assert len(group_sites) == 2
        own_stores = {row['PC'] for row in group_sites}
        prefix_pending = [entry]
        prefix_seen = set()
        prefix_qualified = set()
        while prefix_pending:
            pc = prefix_pending.pop()
            if pc in boundaries or pc in prefix_seen:
                continue
            prefix_seen.add(pc)
            row = rows[pc]
            op = row['operation']
            assert not op.startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'POP IX', 'EX (SP),IX'))
            if pc in own_stores:
                prefix_qualified.add(pc)
            call = re.fullmatch(r'CALL #([0-9A-F]{4})', op)
            if call:
                assert state == 6 and int(call[1], 16) in (0xAACC, 0x6CEF)
                if int(call[1], 16) == 0x6CEF:
                    assert pc == 0xF70C and rows[0xF709]['operation'] == 'LD HL,#EC00'
            if op == 'RET':
                continue
            branch = re.fullmatch(r'(?:JP|JR) (?:(\w+),)?#([0-9A-F]{4})', op)
            if branch:
                prefix_pending.append(int(branch[2], 16))
                if branch[1] is None:
                    continue
            else:
                assert not op.startswith(('JP ', 'JR ', 'DJNZ ', 'RST '))
            prefix_pending.append(pc + len(bytes.fromhex(row['hex'])))
        assert prefix_qualified == own_stores
        effect_sites.extend(group_sites)
        effect_prefixes.append(dict(StateCode=state, name=name, table_address=table_address,
            original_word=disk[offset:offset + 2].hex(), entry=entry,
            qualified_sites=group_sites, count=2, CFG_positions=len(prefix_seen),
            boundaries=list(boundaries), bank_callback_preservation_required=state == 6,
            render_overlay_call_executed_or_assumed=False))
    targets = set(census['fixed_and_upper_alias_targets'])
    for base in range(0, 65536, 64):
        assert not targets.intersection((base + row['signed_displacement']) & 65535
                                        for row in sites + phase_sites + release_sites + linked_sites + helper_sites + common_sites + target_sites + arrival_sites + effect_sites)
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(), indexed_census_sha256=sha256(census_bytes).hexdigest(),
        checked_original_instructions=len(checked), CFG_states=len(seen), qualified_sites=sites, count=10,
        loop_original_instruction_count=loop_instruction_count,
        phase_handlers=phase_handlers, phase_handler_positions=22,
        object_state_table_source_map_sha256=sha256(table_map_bytes).hexdigest(),
        release_tail=dict(entry=0xF394, caller_StateCode=7, qualified_sites=release_sites,
            count=3, additional_verified_StateCode=8, additional_verified_call=0xF629,
            all_other_callers_covered=False),
        total_local_loop_and_phase_positions=35,
        linked_phase_state=dict(StateCode=5, table_address=0xEF5A, entry=0xF289,
            original_word=disk[linked_table_offset:linked_table_offset + 2].hex(),
            local_CFG_states=len(linked_seen), local_qualified_sites=linked_sites,
            helper_qualified_sites=helper_sites, helper_names=list(helper_names),
            reachable_helper_instruction_positions=len(reachable_helpers),
            helper_call_to_random_phase=0xF338, unknown_IX_after_class_dispatch=True,
            unknown_class_dispatch_path_has_no_later_local_stores=True,
            tail_exits=sorted(linked_tails), indirect_tail=0xF2C6,
            indirect_tail_targets_or_reentries_covered=False),
        common_phase_prefixes=dict(additional_state_words=additional_state_words,
            normal_roots=phase_common_roots, reachable_instruction_positions=len(common_seen),
            additional_qualified_sites=common_sites, additional_count=7, boundary=0x6D06,
            inherited_all_other_calls_from_closed_IX_preserving_helpers=True,
            classifier_IX_preservation_checked=True, every_other_incoming_path_or_compute_tail_covered=False),
        linked_target_prefix=dict(StateCode=2, table_address=0xEF54, entry=0xF138,
            original_word=disk[target_table_offset:target_table_offset + 2].hex(),
            qualified_sites=target_sites, count=6, local_CFG_states=len(target_seen),
            boundary_before_motion=0xF201, other_direct_boundaries=sorted(target_boundaries - {0xF201}),
            indirect_tail=0xF175, vector_loader_has_no_IX_mutations_or_calls=True,
            IX_forgotten_after_class_dispatch=True, later_motion_overlay_or_indirect_reentries_covered=False),
        arrival_prefix=dict(StateCode=8, table_address=0xEF60, entry=0xF57F,
            original_word=disk[arrival_table_offset:arrival_table_offset + 2].hex(),
            qualified_sites=arrival_sites, count=12, local_CFG_states=len(arrival_seen),
            main_boundary=0xF630, effect_boundary=0xF65E,
            IX_forgotten_after_text_queue_call=True, release_call_F629_IX_aligned=True,
            effect_target_IX_replacement_and_later_returns_covered=False),
        effect_prefixes=effect_prefixes, effect_prefix_positions=4,
        callback_IX_report_sha256=sha256(callback_bytes).hexdigest(),
        total_distinct_qualified_IX_positions=len({row['PC'] for row in sites + phase_sites + release_sites + linked_sites + helper_sites + common_sites + target_sites + arrival_sites + effect_sites}),
        normal_root=0xF729, stride=64, aligned_bases_exhausted=1024,
        abstract_handler_return=dict(dispatch=0xF85D, resume=0xF85E, saved_IX_required_intact=True,
            handler_entry_IX_aligned=True, handler_instructions_executed=False, handler_IX_may_change=True),
        assumptions=['Normal UpdateObjects Entry, original Action bank 0 code and branch targets',
                     'CountClass3LinksUpToTwo and ApplyIndexedDelta return normally without corrupting code or stack',
                     'PrepareLargeEffect and the complete PrepareRecordScale return chain honor existing IX-preserving contracts',
                     'Dispatched handler returns to F85E with the saved IX word/frame intact, arbitrary handler RAM effects not modeled',
                     'For six leaf phase-handler prefixes, original table words and normal dispatch frame entry',
                     'For State05, original EF5A table word, normal frame entry, original closed helper instructions and intact code/stack',
                     'For common prefixes, only the enumerated normal phase-frame roots and original State0B/State12 words',
                     'For State02 local stores, original EF54 table word, normal frame entry and intact original closed-helper/vector-loader instructions',
                     'For State08 local stores, original EF60 word, normal frame entry and intact closed index/approach helper code',
                     'Early text-queue call returns to its original continuation, nonlocal jumps/reentries are excluded',
                     'For State06, unlocked paging, original bank-3 EC00 callback and bank-0 return with intact frames',
                     'For State10 local stores, normal frame entry, no assumptions about the later overlay call',
                     'No IRQ/reentrancy corruption, records, code and temporary stacks do not overlap'],
        arbitrary_direct_NextRecord_or_dispatch_entries_covered=False,
        all_handler_input_states_or_targets_proved=False, record_pool_bound_or_termination_proved=False,
        global_WideTargetIndex_domain_proved=False, CPU_execution=False,
        assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/WideTargetObjectLoopIXBasesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('WideTargetIndex:', result['total_distinct_qualified_IX_positions'],
          'loop/state/helper IX positions disjoint under stated entry and return conditions')
