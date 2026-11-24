"""Базы IX случайных переходов состояния и ранней ветви сближения.

Документация: ../../../Docs/ActionWideVectorState.md#ix-общих-переходов-фаз-и-раннего-сближения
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
    function_bytes = (reports / 'Functions.json').read_bytes()
    functions = [row for row in json.loads(function_bytes) if row['region'] == 'Action']
    by_name = {row['name']: row for row in functions}
    census_bytes = (reports / 'WideTargetIndexedStoresInspection.json').read_bytes()
    census = json.loads(census_bytes)
    frame_bytes = (reports / 'WideTargetObjectLoopIXBasesInspection.json').read_bytes()
    frame = json.loads(frame_bytes)
    for report, producer in ((census, 'InspectWideTargetIndexedStores.py'), (frame, 'InspectWideTargetObjectLoopIXBases.py')):
        assert report['passed'] and report['original_disk_sha256'] == manifest['sha256']
        assert report['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
        assert report['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research' / producer).read_bytes()).hexdigest()
    assert frame['abstract_handler_return']['handler_entry_IX_aligned']
    checked = set()

    def body(name):
        owner = by_name[name]
        pc = owner['address']
        stop = pc + owner['end_offset'] - owner['offset']
        rows = {}
        while pc < stop:
            row = code[pc]
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            rows[pc] = row
            checked.add(pc)
            pc += len(raw)
        assert pc == stop
        return rows

    core_names = ('CheckObjectPhaseTransition', 'CheckLinkedTargetTransition',
                  'CheckLinkedDistanceAndStepCodes', 'EnterTimedPhaseFromMotion')
    graph = {}
    for name in core_names:
        graph.update(body(name))
    graph.update({pc: row for pc, row in body('HandleLinkedTargetState').items() if pc <= 0xF201})
    for name, pc in (('UpdatePhaseAndNearVector', 0xF07C), ('UpdateLinkedOrNearPhase', 0xF081)):
        graph[pc] = body(name)[pc]
    assert graph[0xF201]['operation'] == 'CALL #624B'
    roots = []
    for state, pc in ((2, 0xF138), (3, 0xF081), (0x0F, 0xF07C)):
        address = 0xEF50 + 2 * state
        offset = entries[17]['offset'] + address - 0x6000
        assert int.from_bytes(disk[offset:offset + 2], 'little') == pc
        roots.append(dict(StateCode=state, entry=pc, table_address=address))
    # Проверка замыкания прямых детей, не включающего неизвестный диспетчер классов и дальнее движение.
    def owner_name(pc):
        row = code[pc]
        owners = [item for item in functions if item['slot'] == row['slot']
                  and item['offset'] <= row['offset'] < item['end_offset']]
        assert len(owners) == 1
        return owners[0]['name']

    pending_names = []
    for row in graph.values():
        match = re.fullmatch(r'CALL #([0-9A-F]{4})', row['operation'])
        if match and int(match[1], 16) not in graph and int(match[1], 16) != 0x64DF:
            pending_names.append(owner_name(int(match[1], 16)))
    helpers = {}
    helper_names = set()
    while pending_names:
        name = pending_names.pop()
        if name in helper_names:
            continue
        helper_names.add(name)
        rows = body(name)
        helpers.update(rows)
        for pc, row in rows.items():
            op = row['operation']
            assert not op.startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'POP IX', 'EX (SP),IX'))
            call = re.fullmatch(r'CALL (?:(?:\w+),)?#([0-9A-F]{4})', op)
            if call:
                pending_names.append(owner_name(int(call[1], 16)))
            branch = re.fullmatch(r'(?:JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]{4})', op)
            if branch:
                pending_names.append(owner_name(int(branch[2], 16)))
            else:
                assert not op.startswith(('JP ', 'JR ', 'DJNZ ', 'RST '))
            if op != 'RET' and not (branch and branch[1] is None and not op.startswith('DJNZ ')):
                pending_names.append(owner_name(pc + len(bytes.fromhex(row['hex']))))
    sites = [row for row in census['sites'] if row['index_register'] == 'IX'
             and row['source'] in {by_name[name]['path'] for name in
                                   ('CheckObjectPhaseTransition', 'CheckLinkedTargetTransition', 'EnterTimedPhaseFromMotion')}]
    assert len(sites) == 10
    stores = {row['PC'] for row in sites}
    boundaries = {0x6265, 0xF0F8, 0xF6BD, 0xF24F, 0xF21C}
    pending = [(root['entry'], True, ()) for root in roots]
    seen = set()
    qualified = set()
    motion_call_aligned = False
    while pending:
        state = pending.pop()
        pc, aligned, stack = state
        if pc in boundaries:
            assert not stack
            continue
        if state in seen:
            continue
        seen.add(state)
        row = graph[pc]
        op = row['operation']
        assert not op.startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'POP IX', 'EX (SP),IX'))
        if pc in stores:
            assert aligned and not stack
            qualified.add(pc)
        if op in ('PUSH HL', 'PUSH DE', 'PUSH BC'):
            assert pc in (0x624B, 0x624C, 0x624D)
            stack += (op[5:],)
        elif op.startswith('POP '):
            assert pc in (0x6262, 0x6263, 0x6264, 0x62B5, 0x62B6, 0x62B7)
            assert stack and stack[-1] == op[4:]
            stack = stack[:-1]
        call = re.fullmatch(r'CALL #([0-9A-F]{4})', op)
        if call:
            target = int(call[1], 16)
            if target in graph:
                assert pc in (0xF07C, 0xF081, 0xF201) and aligned and not stack
                if pc == 0xF201:
                    motion_call_aligned = True
                # Возврат к продолжению вызывающего лежит за границей данного префикса.
                pending.append((target, aligned, stack))
                continue
            if target == 0x64DF:
                aligned = False
            else:
                assert target in helpers and aligned
        if op == 'RET':
            assert not stack
            continue
        if op == 'JP (HL)':
            assert pc == 0xF175 and not stack
            continue
        branch = re.fullmatch(r'(?:JP|JR) (?:(\w+),)?#([0-9A-F]{4})', op)
        if branch:
            pending.append((int(branch[2], 16), aligned, stack))
            if branch[1] is None:
                continue
        else:
            assert not op.startswith(('JP ', 'JR ', 'DJNZ ', 'RST '))
        pending.append((pc + len(bytes.fromhex(row['hex'])), aligned, stack))
    assert qualified == stores and motion_call_aligned
    targets = set(census['fixed_and_upper_alias_targets'])
    for base in range(0, 65536, 64):
        assert not targets.intersection((base + row['signed_displacement']) & 65535 for row in sites)
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(function_bytes).hexdigest(), indexed_census_sha256=sha256(census_bytes).hexdigest(),
        frame_report_sha256=sha256(frame_bytes).hexdigest(), checked_original_instructions=len(checked),
        normal_roots=roots, CFG_states=len(seen), helper_functions=sorted(helper_names),
        qualified_sites=sites, count=10, motion_call_F201_IX_aligned=True,
        near_branch_restores_three_saved_words_before_writes=True,
        far_motion_boundary=0x6265, root_return_continuations_excluded=True,
        assumptions=['Normal entries from the original State02/State03/State0F dispatcher frame',
                     'Original code and banks, normal helper calls/returns and intact saved register/return words',
                     'Records and code do not overlap stacks, no IRQ or reentrancy corruption'],
        unknown_class_dispatch_IX_preservation_assumed=False,
        far_motion_or_other_incoming_IX_paths_covered=False,
        global_WideTargetIndex_domain_proved=False, CPU_execution=False,
        assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/WideTargetPhaseTransitionIXBasesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Phase transitions:', result['count'], 'IX positions, saved motion words restored on the near branch')
