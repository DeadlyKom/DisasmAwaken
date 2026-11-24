"""Последние семь IX-писателей записи, рамка кодирования направления и прямые входы состояний.

Документация: ../../../Docs/ActionWideVectorState.md#ix-кодов-направления-и-оставшихся-локальных-переходов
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

    # Проверка сохранённого IX обёртки независимо от значений математических результатов.
    encoder = body('EncodeHalfCoordinateDeltas')
    encoder_pending = [(0xAD5A, 'entry', ())]
    encoder_seen = set()
    encoder_returns = set()
    math_calls = set()
    while encoder_pending:
        state = encoder_pending.pop()
        pc, ix, stack = state
        if state in encoder_seen:
            continue
        encoder_seen.add(state)
        row = encoder[pc]
        op = row['operation']
        if op == 'PUSH IX':
            assert pc == 0xAD5A and ix == 'entry' and not stack
            stack += ('saved_IX',)
        elif op.startswith('PUSH '):
            assert op in ('PUSH HL', 'PUSH DE', 'PUSH BC', 'PUSH AF')
            stack += ('data',)
        elif op.startswith('POP '):
            assert stack
            tag = stack[-1]
            stack = stack[:-1]
            if op == 'POP IX':
                assert pc == 0xADB4 and tag == 'saved_IX'
                ix = 'entry'
            else:
                assert tag == 'data' and op in ('POP HL', 'POP DE', 'POP BC')
        elif op.startswith('CALL #'):
            target = int(op[6:], 16)
            assert target in (0xC6F4, 0xAD48, 0xAE24)
            math_calls.add(target)
            ix = 'unknown'
        else:
            assert not op.startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'LD SP', 'EX (SP)', 'RST '))
        if op == 'RET':
            assert ix == 'entry' and not stack
            encoder_returns.add(pc)
            continue
        branch = re.fullmatch(r'(?:JP|JR) (?:(\w+),)?#([0-9A-F]{4})', op)
        if branch:
            encoder_pending.append((int(branch[2], 16), ix, stack))
            if branch[1] is None:
                continue
        else:
            assert not op.startswith(('JP ', 'JR ', 'DJNZ ', 'RET'))
        encoder_pending.append((pc + len(bytes.fromhex(row['hex'])), ix, stack))
    assert encoder_returns == {0xADB6}

    selected_names = ('StepRecordTargetCodes', 'UpdateNearVectorPhase', 'SelectClass8ForRecord',
                      'StepSelectedWideVector', 'StepIdleObjectOffset')
    core_names = selected_names[:-1] + ('StepRecordTowardWideVector', 'UpdatePhaseAndNearVector', 'UpdateLinkedOrNearPhase')
    graph = {}
    for name in core_names:
        graph.update(body(name))
    graph.update({pc: row for pc, row in body('HandleSelectedRecordProximity').items() if pc < 0xF06F})
    graph.update({pc: row for pc, row in body('StepIdleObjectOffset').items() if pc < 0xF68A})
    roots = []
    for state, pc in ((0, 0xF67F), (1, 0xF0BE), (3, 0xF081), (0x0D, 0xF04A), (0x0F, 0xF07C)):
        address = 0xEF50 + state * 2
        offset = entries[17]['offset'] + address - 0x6000
        assert int.from_bytes(disk[offset:offset + 2], 'little') == pc
        roots.append(dict(StateCode=state, entry=pc, table_address=address))

    def owner_name(pc):
        row = code[pc]
        owners = [item for item in functions if item['slot'] == row['slot']
                  and item['offset'] <= row['offset'] < item['end_offset']]
        assert len(owners) == 1
        return owners[0]['name']

    helpers = {}
    helper_names = set()
    pending_names = []
    for row in graph.values():
        call = re.fullmatch(r'CALL #([0-9A-F]{4})', row['operation'])
        if call and int(call[1], 16) not in graph and int(call[1], 16) != 0xAD5A:
            pending_names.append(owner_name(int(call[1], 16)))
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
             and row['source'] in {by_name[name]['path'] for name in selected_names}]
    assert len(sites) == 7
    stores = {row['PC'] for row in sites}
    boundaries = {0xF0F8, 0xF06F, 0xF394, 0xF68A, 0xF691}
    pending = [(root['entry'], ()) for root in roots]
    seen = set()
    qualified = set()
    # Прямые вызовы между проверяемыми участками учитывают реальные адреса возврата.
    while pending:
        pc, returns = pending.pop()
        if pc in boundaries or (pc, returns) in seen:
            continue
        seen.add((pc, returns))
        row = graph[pc]
        op = row['operation']
        assert not op.startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'POP IX', 'EX (SP),IX'))
        if pc in stores:
            qualified.add(pc)
        next_pc = pc + len(bytes.fromhex(row['hex']))
        call = re.fullmatch(r'CALL #([0-9A-F]{4})', op)
        if call:
            target = int(call[1], 16)
            if target in graph:
                assert len(returns) < 4
                pending.append((target, returns + (next_pc,)))
                continue
            assert target in helpers or target == 0xAD5A
        if op.startswith('RET'):
            if returns:
                pending.append((returns[-1], returns[:-1]))
            if op == 'RET':
                continue
        branch = re.fullmatch(r'(?:JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]{4})', op)
        if branch:
            pending.append((int(branch[2], 16), returns))
            if branch[1] is None and not op.startswith('DJNZ '):
                continue
        else:
            assert not op.startswith(('JP ', 'JR ', 'DJNZ ', 'RST '))
        pending.append((next_pc, returns))
    assert qualified == stores
    targets = set(census['fixed_and_upper_alias_targets'])
    for base in range(0, 65536, 64):
        assert not targets.intersection((base + row['signed_displacement']) & 65535 for row in sites)
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(function_bytes).hexdigest(), indexed_census_sha256=sha256(census_bytes).hexdigest(),
        frame_report_sha256=sha256(frame_bytes).hexdigest(), checked_original_instructions=len(checked),
        roots=roots, CFG_states=len(seen), qualified_sites=sites, count=7,
        direction_wrapper=dict(entry=0xAD5A, return_PC=0xADB6, abstract_states=len(encoder_seen),
            opaque_math_calls=sorted(math_calls), child_IX_preservation_assumed=False,
            saved_IX_restored=True, normal_child_SP_and_saved_words_required=True),
        IX_preserving_helpers=sorted(helper_names), core_return_addresses_explicit=True,
        assumptions=['Normal original State00/State01/State03/State0D/State0F frame entries with aligned current record IX',
                     'Original code/banks, normal helper and math call/return protocols, intact saved stack words',
                     'Records and code do not overlap temporary stacks, no IRQ or reentrancy corruption'],
        branch_flags_overapproximated=True, other_callers_or_common_offset_tail_covered=False,
        numerical_direction_results_reproved=False, global_WideTargetIndex_domain_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/WideTargetRemainingRecordIXBasesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Record paths: seven IX writers, direction wrapper restores saved IX across opaque math calls')
