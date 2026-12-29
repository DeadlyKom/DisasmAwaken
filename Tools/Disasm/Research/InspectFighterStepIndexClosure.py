"""Замыкание индексов кадров BAR при всех допустимых запросах действий.

Документация: ../../../Docs/FighterAssets.md#область-шагов-при-произвольной-смене-действия
"""

from collections import defaultdict, deque
from hashlib import sha256
import json

from CheckArchiveEngineSource import DISK_OFFSET, PHYSICAL_SIZE, compare_source
from CheckStationFlightCycle import DISK, ROOT, payload
from FighterAssetData import decode
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from skoolkit.traceutils import disassemble


ORPHAN = range(0x04DC, 0x04EE)
KEEP_INDEX = range(0x1C, 0x22)


def code_context():
    raw = DISK[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    instructions = []
    assert compare_source(raw, instructions_out=instructions) == (1325, 653)
    operations = dict(instructions)
    for pc, encoding in (
        (0x4030, 'CD1644 CDE941 CDD240 CD3642 CD5D41'),
        (0x40D2, 'C9'),
        (0x4178, '3A5748 47 3AAA48 B8 C2D340'),
        (0x41F8, 'DD7E05 DDBE06 2030'),
        (0x4211, 'DD770F DD BE 18 D8 DD CB 1D 76'),
        (0x4221, 'DD770F C9 DD7E4F DD7705 AF DD770F C9'),
        (0x424A, 'DD460F C9'),
        (0x4283, '0600 FE01 CC5842 FE02 CC4E42'),
        (0x428F, 'FE1C CC4A42 FE1D CC4A42 FE1E CC4A42 FE1F CC4A42 FE20 CC4A42 FE21 CC4A42'),
        (0x42D4, '1919 5E23 56E1 19'),
        (0x42DD, 'DD7718 7E23 DD771D 7E23 DD7748 7E23 DD774F'),
        (0x42F1, 'DD7319 DD721A DD700F'),
        (0x4309, 'DD5E0F 1600 CB23 CB12 62 6B 292929 B7 ED52 DD5E19 DD561A 19'),
        (0x4321, '7E23 DD7710 4E23 4623 E5 DD7150 DD7051'),
        (0x435E, 'E1 4E23 4623 E5 DD7E14 6F 2600 CD0B44 7D'),
    ):
        opcode = bytes.fromhex(encoding)
        assert pc in operations and raw[pc - 0x4000:pc - 0x4000 + len(opcode)] == opcode
    states = []
    for fighter, base in ((0x4842, 0xC000), (0x4895, 0xD000)):
        offset = fighter - 0x4000
        assert tuple(raw[offset + item] for item in (5, 6, 15, 16, 24)) == (0, 0xFF, 0, 0, 0)
        assert int.from_bytes(raw[offset + 13:offset + 15], 'little') == base
        states.append(dict(address=fighter, BarBase=base, initial_request=0, initial_loaded=0xFF, initial_index=0))
    return raw, states, operations


def inspect_unindexed_group_pointers(raw,bar,operations,groups,physical_fighters):
    """Отличает адреса группы BAR от совпадений указателей в других страницах."""
    windows={base+offset for base in (row['BarBase'] for row in physical_fighters) for offset in ORPHAN}
    memory=bytes(0x4000)+raw
    for pc in operations:
        _,size=disassemble(memory,pc,prefix='#')
        decoded=absolute_operand(memory[pc:pc+size])
        if decoded:
            _,address,width=decoded
            assert not windows.intersection((address+i)&65535 for i in range(max(width,1)))

    def matching_words(data):
        addresses=windows|{ORPHAN.start}
        return [(index,int.from_bytes(data[index:index+2],'little'))
                for index in range(len(data)-1)
                if int.from_bytes(data[index:index+2],'little') in addresses]

    assert matching_words(raw)==[]
    assert matching_words(bar)==[(0x064C,0xC4EC)]
    group,=[row for row in groups if row['offset']==0x0630]
    step=group['records'][1]
    assert step==dict(offset=0x0642,bank=3,address=0xC4EC,width=6,height=105)
    assert step['offset']+10==0x064C
    sprite_codes=raw[0x1014:0x1018]
    assert sprite_codes==bytes.fromhex('08090a0b')
    source_bytes=bar[step['offset']:step['offset']+14]
    assert source_bytes[9:]==bytes.fromhex('03ecc40669')
    size=2*step['width']*step['height']
    resource_offset=step['address']-0xC000
    assert resource_offset+size<=len(payload(43))

    reports=ROOT/'Tools/Disasm/Reports'
    flow=json.loads((reports/'ControlFlow.json').read_bytes())
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(DISK).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    matches=[]
    checked=0
    for region in flow:
        for row in region['instructions']:
            encoding=bytes.fromhex(row['hex'])
            at=entries[row['slot']]['offset']+row['offset']
            assert DISK[at:at+len(encoding)]==encoding
            checked+=1
            decoded=absolute_operand(encoding)
            if decoded:
                mode,address,width=decoded
                if windows.intersection((address+i)&65535 for i in range(max(width,1))):
                    matches.append(dict(region=region['name'],PC=row['address'],slot=row['slot'],
                                        operation=row['operation'],kind=mode))
    assert matches==[dict(region='Map',PC=0xD4D6,slot=7,operation='LD DE,#D4DD',kind='immediate_word')]
    return dict(archive_engine_instructions_checked=len(operations),active_game_instructions_checked=checked,
                cpu_windows_end_exclusive=[[base+ORPHAN.start,base+ORPHAN.stop]
                                          for base in (row['BarBase'] for row in physical_fighters)],
                original_ENGINE_word_matches=0,BAR_word_match=dict(file_offset=0x064C,sprite_step=step,
                    logical_page=sprite_codes[step['bank']], resource_slot=43,
                    resource_range_end_exclusive=[resource_offset,resource_offset+size]),
                active_game_numeric_matches=matches,
                indirect_stack_and_graphics_stream_accesses_excluded=False)


def load_index(previous_action, index, request):
    if request in KEEP_INDEX:
        return index
    if (previous_action, request) in ((1, 2), (2, 1)):
        return 9 - index if 1 <= index <= 9 else 8
    return 0


def closure(groups):
    reached = {(action, 0) for action in range(len(groups))}
    queue = deque(reached)
    while queue:
        action, index = queue.popleft()
        group = groups[action]
        # Истечение шага, ожидание сохраняет пару и не расширяет множество.
        following = (index + 1) & 255
        if following < group['count']:
            successors = [(action, following)]
        elif group['flags'] & 64:
            successors = [(action, group['repeat'])]
        else:
            successors = [(group['next_action'], 0)]
        # Любой другой допустимый запрос заведомо включает все варианты клавиш.
        successors.extend((request, load_index(action, index, request))
                          for request in range(len(groups)) if request != action)
        for successor in successors:
            if successor not in reached:
                reached.add(successor)
                queue.append(successor)
    return reached


def inspect_rule_indices(raw, bar, groups, all_pairs, physical_headers):
    """Индексы с исходными запросами, включая раздельные Request и LoadedAction после поворота."""
    from InspectFighterActionClosure import inspect as inspect_actions
    graph = inspect_actions()
    assert graph['ENGINE_sha256'] == sha256(raw).hexdigest() and graph['BAR_sha256'] == sha256(bar).hexdigest()
    assert graph['keyboard_and_all_byte_graphs_equal']
    choices, turns = defaultdict(set), set()
    for edge in graph['edges']:
        if edge['kind'] in ('first_matching_rule', 'no_match'):
            choices[edge['source']].add(edge['target'])
        elif edge['kind'] == 'immediate_turn_request':
            assert edge['target'] == 0x22
            turns.add(edge['source'])
    assert turns == {0, 1, 2, 4, 9, 11} and choices[0x22] == {0x22}
    incoming = {(a, b) for a in choices for b in choices[a] if a != b and b in KEEP_INDEX}
    assert incoming == {(3, 28), (3, 31), (7, 29), (7, 32), (8, 30), (8, 33)}
    assert all(g['next_action'] not in KEEP_INDEX for g in groups)
    # Перед опросом первой пары бойцов уже применена нулевая группа.
    pending = deque([(0, 0, 0)])
    visited, applied = set(), set()
    while pending:
        request, loaded, index = state = pending.popleft()
        if state in visited:
            continue
        visited.add(state)
        assert request == loaded or request == 0x22 and loaded in turns
        group = groups[loaded]
        for selected in choices[request]:
            if selected != loaded:
                # При смене заявки AdvanceFighterStep пропускает продвижение прежнего шага.
                action, step = selected, load_index(loaded, index, selected)
            elif index + 1 < group['count']:
                action, step = loaded, index + 1
            elif group['flags'] & 64:
                action, step = loaded, group['repeat']
            else:
                action, step = group['next_action'], 0
            # Ожидание задержки оставляет ту же пару и не добавляет индексов.
            applied.add((action, step))
            pending.append((action, action, step))
            if action in turns:
                pending.append((0x22, action, step))
    assert len(applied) == 209 and applied < all_pairs
    assert all_pairs - applied == {(a, n) for a in (29, 30, 32, 33) for n in range(13, 17)}
    # Сопоставляем все 14 читаемых позиций с реальными вторыми байтами 37 заголовков.
    flags = {p + 1 for p in physical_headers}
    assert len(flags) == 37
    overlaps = []
    for action, index in sorted(all_pairs):
        first = groups[action]['offset'] + 4 + 14 * index
        for pos in sorted(flags.intersection(range(first, first + 14))):
            assert pos - first in (1, 5) and bar[pos] == 0 and bar[pos+1] == 0
            owner, = [g['action'] for g in groups if g['offset'] + 1 == pos]
            overlaps.append(dict(action=action, index=index, step_start=first, header_action=owner,
                                 flags_offset=pos, original_word=int.from_bytes(bar[pos:pos+2], 'little'),
                                 step_field='MoveX' if pos == first+1 else 'DrawX',
                                 read_PC=0x4326 if pos == first+1 else 0x435F,
                                 allowed_by_rule_graph=(action, index) in applied))
    active = {(r['action'], r['index']): r for r in overlaps if r['allowed_by_rule_graph']}
    assert set(active) == {(a, groups[a]['count']) for a in KEEP_INDEX}
    assert all(r['step_field'] == 'MoveX' and r['header_action'] == r['action']+1 for r in active.values())
    assert len(overlaps) == 7 and overlaps[-1]['flags_offset'] == 0x0BF3
    assert not overlaps[-1]['allowed_by_rule_graph'] and overlaps[-1]['step_field'] == 'DrawX'
    # Проверяем, какие локальные сочетания подтверждены уже записанным опросом портов.
    evidence = (ROOT / 'Tools/Disasm/Reports/ArchivePreservedFrameKeyboardBoundaryVerification.json').read_bytes()
    previous = json.loads(evidence)
    assert previous['passed'] and previous['keyboard_port_scan_executed']
    assert previous['original_engine_sha256'] == graph['ENGINE_sha256']
    assert previous['original_BAR_sha256'] == graph['BAR_sha256']
    source = ROOT / 'Tools/Disasm/Research/InspectArchiveFighterUnknownFields.py'
    assert sha256(source.read_bytes()).hexdigest() == previous['source_script_sha256']
    matches = defaultdict(int)
    for row in previous['boundary_cases']:
        pair = row['target_action'], row['preserved_index']
        assert (row['source_action'], pair[0]) in incoming
        start = active[pair]['step_start']
        assert row['BAR_read_offset'] == start and row['reads_following_group_header']
        assert bytes.fromhex(row['bytes_interpreted_as_step']) == bar[start:start+14]
        matches[pair, row['record']] += 1
    assert matches == {(pair, base): 2 for pair in active for base in (0x4842, 0x4895)}
    return dict(request_loaded_index_states=len(visited), applied_pairs=len(applied),
                active_transitions=sorted(incoming), pairs_excluded_by_rules=sorted(all_pairs-applied),
                header_flag_aliases=overlaps, original_request_pairs=graph['input_pairs'],
                keyboard_evidence_sha256=sha256(evidence).hexdigest(), matched_keyboard_cases=sum(matches.values()),
                keyboard_evidence_reexecuted=False, all_keyboard_sequences_proven_realizable=False,
                intact_rules_and_frame_order_required=True, raster_or_external_writes_covered=False)


def inspect():
    raw, physical_fighters, operations = code_context()
    bar = payload(39)
    pointers, groups, _, _ = decode(bar, [payload(slot) for slot in range(40, 44)])
    group_by_offset = {group['offset']: group for group in groups}
    action_groups = []
    for action, offset in enumerate(pointers):
        group = group_by_offset[offset]
        count, flags, repeat, next_action = bar[offset:offset + 4]
        assert group['count'] == count and flags in (0, 64)
        assert next_action < 36 and (not flags or repeat < count)
        action_groups.append(dict(action=action, offset=offset, count=count, flags=flags,
                                  repeat=repeat, next_action=next_action))
    assert len(set(pointers)) == 36 and set(group_by_offset) - set(pointers) == {ORPHAN.start}
    assert group_by_offset[ORPHAN.start]['end'] == ORPHAN.stop
    reached = closure(action_groups)
    checked = defaultdict(list)
    out_of_group = []
    for action, index in sorted(reached):
        group = action_groups[action]
        offset = group['offset'] + 4 + 14 * index
        touched = range(offset, offset + 14)
        assert len(touched) == 14 and all(byte not in ORPHAN for byte in touched)
        checked[action].append(index)
        if index >= group['count']:
            assert action in KEEP_INDEX
            out_of_group.append(dict(action=action, index=index, file_offset=offset))
    assert len(reached) == 225 and len(out_of_group) == 22
    assert max(index for _, index in reached) == 16
    # Без предела счётчика группа перед #04DC дала бы то же смещение как шаг 2.
    preceding = action_groups[11]
    assert preceding['offset'] + 4 + 14 * preceding['count'] == ORPHAN.start
    assert preceding['count'] == 2 and checked[11] == [0, 1]
    pointer_evidence=inspect_unindexed_group_pointers(raw,bar,operations,groups,physical_fighters)
    rule_indices = inspect_rule_indices(raw, bar, action_groups, reached, group_by_offset)
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                original_rule_indices=rule_indices,
                archive_engine_sha256=sha256(raw).hexdigest(), BAR_sha256=sha256(bar).hexdigest(),
                physical_fighters=physical_fighters, pairs=len(reached), header_pointer_count=len(pointers),
                groups=[row | dict(indices=checked[row['action']]) for row in action_groups],
                out_of_group_read_windows=out_of_group, unindexed_window=[ORPHAN.start, ORPHAN.stop],
                immediately_preceding_action=11, header_and_step_reads_into_unindexed_window=0,
                direct_pointer_evidence=pointer_evidence,
                includes_all_requests_0_to_35=True, intact_BAR_fighter_fields_and_bases_required=True,
                excludes_all_other_accesses_to_unindexed_window=False, CPU_execution=False,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/FighterStepIndexClosureInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены 225 пар действия и шага, 209 допускаются правилами, 6 читают RepeatFlags как часть MoveX')
