"""Базы IX совместного графа создания и завершения объектной записи.

Документация: ../../../Docs/ActionWideVectorState.md#база-ix-общего-создания-и-завершения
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
    regions = {group['name']: {row['address']: row for row in group['instructions']}
               for group in json.loads(flow_bytes)}
    code = regions['Action']
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = {row['name']: row for row in json.loads(functions_bytes) if row['region'] == 'Action'}
    census_bytes = (reports / 'WideTargetIndexedStoresInspection.json').read_bytes()
    census = json.loads(census_bytes)
    assert census['passed'] and census['original_disk_sha256'] == manifest['sha256']
    assert census['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert census['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/InspectWideTargetIndexedStores.py').read_bytes()).hexdigest()
    search_bytes = (reports / 'WideTargetChildBasesInspection.json').read_bytes()
    search = json.loads(search_bytes)
    assert search['passed'] and search['original_disk_sha256'] == manifest['sha256']
    assert search['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert search['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/InspectWideTargetChildBases.py').read_bytes()).hexdigest()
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
            checked.add(('Action', pc))
            pc += len(raw)
        assert pc == stop
        return result

    names = ('ScheduleSpawn', 'SpawnAlternate', 'FinishSpawnRecord')
    graph = {}
    for name in names:
        graph.update(body(name))
    calls = {int(row['operation'][6:], 16) for row in graph.values() if row['operation'].startswith('CALL #')}
    # Проверка детей, сохраняющих IX непосредственно либо через общий генератор без индексных регистров.
    simple_names = ('MaxFoldedVectorHigh', 'SelectMemoryPage', 'FindReusableRecord',
                    'FindRecordByCode', 'NextActiveRecord', 'MarkIYRecordForReuse', 'StepFoldedRandom')
    for name in simple_names:
        rows = body(name)
        assert not any(row['operation'].startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'POP IX', 'EX (SP),IX'))
                       for row in rows.values())
        if name == 'SelectMemoryPage':
            assert not any(row['operation'].startswith(('CALL ', 'RST ')) for row in rows.values())
    random_calls = set()
    for name, owner in functions.items():
        if name.startswith('NextRandomWord') and owner['address'] in calls:
            rows = body(name)
            operations = [row['operation'] for row in rows.values()]
            assert operations[0] == 'EXX' and operations[1].startswith('LD HL,#')
            assert operations[2:] == ['JP #EC08']
            random_calls.add(owner['address'])
    header = body('ReadObjectHeaderWord')
    assert not any('IX' in row['operation'] or 'IY' in row['operation'] for row in header.values())
    assert {row['operation'] for row in header.values() if row['operation'].startswith('CALL ')} == {'CALL #AB1B'}
    # Проверка конкретной цели обоих банковых вызовов и отсутствия IX в её коде.
    for pc in (0x7A20, 0x7C5A):
        assert code[pc - 3]['operation'] == 'LD HL,#EC00'
        assert code[pc]['operation'] == 'CALL #6CEF'
    for pc, row in regions['Voxel'].items():
        if 0xEC00 <= pc < 0xEC7F:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            assert 'IX' not in row['operation']
            assert not row['operation'].startswith(('CALL ', 'RST '))
            branch = re.fullmatch(r'(?:JP|JR|DJNZ) (?:(?:\w+),)?#([0-9A-F]{4})', row['operation'])
            if branch:
                assert 0xEC00 <= int(branch[1], 16) < 0xEC7F
            else:
                assert not row['operation'].startswith(('JP ', 'JR ', 'DJNZ '))
            checked.add(('Voxel', pc))
    dispatcher = body('DispatchBank3Callback')
    assert not any('IX' in row['operation'] for row in dispatcher.values())
    assert {row['operation'] for row in dispatcher.values() if row['operation'].startswith('CALL ')} == {'CALL #AB1B'}
    return_owner = next(name for name, owner in functions.items() if owner['address'] == 0x6D00)
    bank_return = body(return_owner)
    assert not any('IX' in row['operation'] for row in bank_return.values())
    assert {row['operation'] for row in bank_return.values() if row['operation'].startswith('CALL ')} == {'CALL #AB1B'}
    # Движение имеет отдельные сложные договоры сохранения IX, их тела сверяются, все дети заново не доказываются.
    body('SelectWideTargetAndStep')
    body('StepRecordTowardWideVector')
    preserving = random_calls | {0x699C, 0xAACC, 0xAB1B, 0xF03D, 0x7E9D, 0x7EB7}
    align_IY = {0xE9A1, 0xE98D}
    assert calls == preserving | align_IY | {0x6CEF, 0xDE9A}
    sites = [row for row in census['sites'] if row['index_register'] == 'IX'
             and row['source'] in {functions[name]['path'] for name in names}]
    assert len(sites) == 81
    stores = {row['PC']: row for row in sites}
    # Расчёт всех ветвей общего графа, входной IX не считается выровненным до действительного выбора слота.
    pending = [(functions[name]['address'], False, False) for name in ('ScheduleSpawn', 'SpawnAlternate')]
    seen = set()
    qualified = set()
    exits = set()
    while pending:
        pc, ix, iy = pending.pop()
        if (pc, ix, iy) in seen:
            continue
        seen.add((pc, ix, iy))
        if pc == 0x64DF:
            exits.add(pc)
            continue
        row = graph[pc]
        op = row['operation']
        if pc in stores:
            assert ix, (pc, 'Запись через IX до доказанного выбора слота')
            qualified.add(pc)
        if op == 'POP IX':
            assert pc in (0x79D2, 0x7B75) and graph[pc - 2]['operation'] == 'PUSH IY'
            assert iy
            ix = True
        elif (pc, op) in ((0x789C, 'LD IXL,A'), (0x789F, 'LD IXH,A'), (0x7938, 'ADD IX,BC')):
            ix = False
        else:
            assert not op.startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'EX (SP),IX')), (pc, op)
        if op.startswith(('LD IY', 'ADD IY', 'INC IY', 'DEC IY', 'POP IY', 'EX (SP),IY')):
            iy = False
        if op.startswith('CALL #'):
            target = int(op[6:], 16)
            if target in align_IY:
                iy = True
            elif target == 0xDE9A:
                ix, iy = False, False
            elif target == 0x6CEF or target in (0x7E9D, 0x7EB7):
                iy = False
            else:
                assert target in preserving
                iy = False
        next_pc = pc + len(bytes.fromhex(row['hex']))
        if op == 'RET':
            continue
        branch = re.fullmatch(r'(?:JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]{4})', op)
        if branch:
            pending.append((int(branch[2], 16), ix, iy))
            if branch[1] is None and not op.startswith('DJNZ '):
                continue
        else:
            assert not op.startswith(('JP ', 'JR ', 'DJNZ ', 'RST '))
        pending.append((next_pc, ix, iy))
    assert qualified == set(stores) and exits == {0x64DF}
    # Проверка всех выровненных баз, единственная позиция с реальным смещением 26 остаётся писателем поля.
    targets = set(census['fixed_and_upper_alias_targets'])
    can_touch = {row['PC'] for row in sites if any(
        ((base + row['signed_displacement']) & 65535) in targets for base in range(0, 65536, 64))}
    assert can_touch == {0x7DC1}
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(), indexed_census_sha256=sha256(census_bytes).hexdigest(),
        search_base_report_sha256=sha256(search_bytes).hexdigest(), checked_original_instructions=len(checked),
        CFG_states=len(seen), normal_roots=[0x7B58, 0x7859], external_exit=0x64DF,
        qualified_sites=sites, qualified_count=81, conditionally_disjoint_positions=80,
        actual_field_writer_positions=[0x7DC1], record_selection_POP_IX=[0x79D2, 0x7B75],
        template_counter_operations_invalidate_IX_alignment=[0x789C, 0x789F, 0x7938],
        IY_alignment_forgotten_after_nonselector_calls=True,
        callback_IX_preservation=dict(dispatcher=0x6CEF, target=0xEC00,
            voxel_instruction_interval=[0xEC00, 0xEC7F], voxel_branches_closed=True,
            voxel_has_no_IX_use_or_nested_calls=True, bank_return=0x6D00,
            page_selector_has_no_IX_mutation_or_nested_calls=True,
            object_header_IX_preserved=True, requires_unlocked_paging=True,
            requires_original_code_and_normal_intact_return_frames=True,
            independent_of_spawn_parent_branch_choices=True),
        assumptions=['Normal roots and original branch/opcode layout, bank 0 Action and expected child banks',
                     'Calls return normally, accessible stack and saved frames do not overlap code or records',
                     'SelectWideTargetAndStep and StepRecordTowardWideVector honor existing IX-preserving child contracts',
                     'The two bank-3 callback calls target EC00, unlocked paging and original normal bank-return code',
                     'No IRQ, reentrancy, unregistered code corruption or external internal-entry calls'],
        all_joint_child_inputs_or_actual_opcode_lifetime_reproved=False,
        arbitrary_direct_FinishSpawnRecord_inputs_covered=False,
        global_WideTargetIndex_domain_proved=False, CPU_execution=False,
        assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/WideTargetSpawnIXBasesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('WideTargetIndex: shared spawn graph qualifies 81 IX positions, 80 disjoint and original writer 7DC1 retained')
