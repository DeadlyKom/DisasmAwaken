"""Разные владельцы IX в противоракетной команде и окне создания ракеты.

Документация: ../../../Docs/ActionWideVectorState.md#ix-противоракетной-команды-и-окна-пуска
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

    command = body('ActivateAntimissileSystem')
    command_sites = [row for row in census['sites'] if row['source'] == by_name['ActivateAntimissileSystem']['path']]
    assert len(command_sites) == 2 and all(row['index_register'] == 'IX' for row in command_sites)
    command_stores = {row['PC'] for row in command_sites}
    pending = [(0x722E, None, None, None, None, ())]
    seen = set()
    qualified = set()
    # Сканируемый адрес отслеживается по модулю 40, исходный IX не задаёт выбранную ракету.
    while pending:
        state = pending.pop()
        pc, ix, hl, de, a, stack = state
        if pc == 0x727F:
            assert ix == 'candidate' and len(stack) == 1 and stack[0][0] == 'IX'
            continue
        if state in seen:
            continue
        seen.add(state)
        row = command[pc]
        op = row['operation']
        if pc in command_stores:
            assert ix == 'candidate'
            qualified.add(pc)
        if pc == 0x7255:
            assert hl == 1 and de == 0
        if match := re.fullmatch(r'LD (HL|DE),#([0-9A-F]{4})', op):
            if match[1] == 'HL':
                hl = int(match[2], 16) & 63
            else:
                de = int(match[2], 16) & 63
        elif op == 'ADD HL,DE':
            hl = None if hl is None or de is None else (hl + de) & 63
        elif op in ('INC L', 'DEC L'):
            hl = None if hl is None else (hl + (1 if op == 'INC L' else -1)) & 63
        elif op == 'LD A,L':
            a = hl
        elif op == 'LD L,A':
            hl = a
        elif match := re.fullmatch(r'(ADD A,|SUB )#([0-9A-F]{2})', op):
            a = None if a is None else (a + int(match[2], 16) * (1 if match[1] == 'ADD A,' else -1)) & 63
        elif op.startswith('LD A,') or op.startswith('AND '):
            a = None
        elif op in ('PUSH DE', 'PUSH IX', 'PUSH HL'):
            register = op[5:]
            stack += ((register, {'DE': de, 'IX': ix, 'HL': hl}[register]),)
        elif op.startswith('POP '):
            assert stack
            register, value = stack[-1]
            stack = stack[:-1]
            if op == 'POP DE':
                assert pc == 0x723F and register == 'DE'
                de = value
            else:
                assert pc == 0x7275 and op == 'POP IX' and register == 'HL' and value == 0
                ix = 'candidate'
        elif op == 'CALL #6040':
            assert pc == 0x723C
            ix, hl, de, a = None, None, None, None
        else:
            assert not op.startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'EX (SP),IX', 'LD L,', 'CALL ', 'RST '))
        if op.startswith('RET'):
            assert not stack
            if op == 'RET':
                continue
        branch = re.fullmatch(r'(?:JP|JR) (?:(\w+),)?#([0-9A-F]{4})', op)
        if branch:
            pending.append((int(branch[2], 16), ix, hl, de, a, stack))
            if branch[1] is None:
                continue
        else:
            assert not op.startswith(('JP ', 'JR ', 'DJNZ '))
        pending.append((pc + len(bytes.fromhex(row['hex'])), ix, hl, de, a, stack))
    assert qualified == command_stores

    window = body('CheckMissileSpawnWindow')
    timed = {pc: row for pc, row in body('StepTimedLinkedOverlay').items() if pc < 0xF3EA}
    graph = dict(window)
    graph.update(timed)
    table_offset = entries[17]['offset'] + 0xEF70 - 0x6000
    assert int.from_bytes(disk[table_offset:table_offset + 2], 'little') == 0xF3C8

    def owner_name(pc):
        row = code[pc]
        owners = [item for item in functions if item['slot'] == row['slot']
                  and item['offset'] <= row['offset'] < item['end_offset']]
        assert len(owners) == 1
        return owners[0]['name']

    helper_names = set()
    helpers = {}
    names_pending = [owner_name(int(row['operation'][6:], 16)) for row in graph.values()
                     if row['operation'].startswith('CALL #')]
    while names_pending:
        name = names_pending.pop()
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
                names_pending.append(owner_name(int(call[1], 16)))
            branch = re.fullmatch(r'(?:JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]{4})', op)
            if branch:
                names_pending.append(owner_name(int(branch[2], 16)))
            else:
                assert not op.startswith(('JP ', 'JR ', 'DJNZ ', 'RST '))
            if op != 'RET' and not (branch and branch[1] is None and not op.startswith('DJNZ ')):
                names_pending.append(owner_name(pc + len(bytes.fromhex(row['hex']))))
    window_sites = [row for row in census['sites'] if row['index_register'] == 'IX'
                    and row['source'] == by_name['CheckMissileSpawnWindow']['path']]
    assert len(window_sites) == 1 and window_sites[0]['PC'] == 0xF249
    window_pending = [0xF3C8]
    window_seen = set()
    while window_pending:
        pc = window_pending.pop()
        if pc in (0xF0F8, 0xF3EA) or pc in window_seen:
            continue
        window_seen.add(pc)
        row = graph[pc]
        op = row['operation']
        assert not op.startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'POP IX', 'EX (SP),IX'))
        call = re.fullmatch(r'CALL #([0-9A-F]{4})', op)
        if call:
            assert int(call[1], 16) in helpers
        branch = re.fullmatch(r'(?:JP|JR) (?:(\w+),)?#([0-9A-F]{4})', op)
        if branch:
            window_pending.append(int(branch[2], 16))
            if branch[1] is None:
                continue
        else:
            assert not op.startswith(('JP ', 'JR ', 'DJNZ ', 'RET', 'RST '))
        window_pending.append(pc + len(bytes.fromhex(row['hex'])))
    assert 0xF249 in window_seen
    sites = command_sites + window_sites
    targets = set(census['fixed_and_upper_alias_targets'])
    for base in range(0, 65536, 64):
        assert not targets.intersection((base + row['signed_displacement']) & 65535 for row in sites)
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(function_bytes).hexdigest(), indexed_census_sha256=sha256(census_bytes).hexdigest(),
        frame_report_sha256=sha256(frame_bytes).hexdigest(), checked_original_instructions=len(checked),
        qualified_sites=sites, count=3,
        antimissile=dict(entry=0x722E, boundary=0x727F, abstract_states=len(seen),
            scanned_IX_alignment=64, queue_call_IX_preservation_assumed=False,
            incoming_IX_selects_candidate=False, post_flag_projection_and_caller_IX_restore_covered=False),
        spawn_window=dict(normal_StateCode=0x10, table_address=0xEF70, entry=0xF3C8,
            window_entry=0xF222, reachable_positions=len(window_seen), helper_functions=sorted(helper_names),
            constructor_preserves_full_IX=True, overlay_boundary=0xF3EA,
            other_callers_or_offset_compute_tail_covered=False),
        assumptions=['Normal command entry and original State10 dispatcher-frame entry respectively',
                     'Original code/banks, normal calls and intact saved words, records do not overlap executing code or stack',
                     'The early text-queue call returns normally without corrupting its saved DE word',
                     'No IRQ/reentrant register corruption, pointer constants and original instruction layout intact'],
        branch_flags_overapproximated=True, record_pool_bounds_or_termination_proved=False,
        global_WideTargetIndex_domain_proved=False, CPU_execution=False,
        assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/WideTargetMissileIXBasesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Missile paths: two scanned-candidate IX writes and one preserved-current-record IX write')
