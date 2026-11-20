"""Замкнутый обход E171 с собственным кадром E1E2/BC/следующий индекс.

Документация: ../../../Docs/PreviewClipPolygon.md#символьный-стек-полного-обхода
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckIntro import ROOT

BRANCH = re.compile(r'(CALL|JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]{4})')


def walk(code, roots, own):
    initial = (('external', 0x3FFF),)
    pending = [(0xE171, initial)]
    seen, visited, writes, exits, sites = set(), set(), set(), set(), {}
    normal_seen = special_seen = False
    while pending:
        pc, stack = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        assert len(seen) < 200000
        offset = 2 - 2 * len(stack)
        if pc == 0x3FFF:
            assert not stack
            exits.add(offset)
            continue
        assert pc in code, ('external_target', pc)
        row = code[pc]
        operation = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        visited.add(pc)
        if pc == 0xE1E2:
            assert stack == initial + (('list', 0), ('counter', 0))
            normal_seen = True
        if pc == 0xE85D:
            assert stack == initial + (('list', 0), ('counter', 0), ('continue', 0xE1E2))
            special_seen = True
        if operation == 'JP (HL)':
            assert pc == 0xE1E1
            assert stack == initial + (('list', 0), ('counter', 0), ('continue', 0xE1E2))
            pending.extend((target, stack) for target in roots)
        elif branch := BRANCH.fullmatch(operation):
            mnemonic, condition, target = branch.groups()
            target = int(target, 16)
            if mnemonic == 'CALL':
                writes.update((offset - 2, offset - 1))
                sites.setdefault(pc, set()).update((offset - 2, offset - 1))
                pending.append((target, stack + (('return', following),)))
            else:
                pending.append((target, stack))
            if condition or mnemonic == 'DJNZ':
                pending.append((following, stack))
        elif operation.startswith('PUSH '):
            if pc in own:
                if operation == 'PUSH HL':
                    value = ('list', 0)
                elif operation == 'PUSH BC':
                    value = ('counter', 0)
                else:
                    assert pc == 0xE1E0 and operation == 'PUSH DE'
                    assert code[0xE1DD]['operation'] == 'LD DE,#E1E2'
                    value = ('continue', 0xE1E2)
            else:
                value = ('data', 0)
            writes.update((offset - 2, offset - 1))
            sites.setdefault(pc, set()).update((offset - 2, offset - 1))
            pending.append((following, stack + (value,)))
        elif operation.startswith('POP '):
            if pc in own:
                wanted = 'list' if operation == 'POP HL' else 'counter'
                assert operation in ('POP HL', 'POP BC')
            elif 0xE85D <= pc <= 0xE860:
                wanted = {'POP AF': 'continue', 'POP BC': 'counter', 'POP HL': 'list'}[operation]
            else:
                wanted = 'data'
            assert stack and stack[-1][0] == wanted, (pc, operation, stack)
            pending.append((following, stack[:-1]))
        elif operation == 'RET' or operation.startswith('RET '):
            assert stack and stack[-1][0] in ('return', 'external', 'continue'), (pc, operation, stack)
            pending.append((stack[-1][1], stack[:-1]))
            if operation != 'RET':
                pending.append((following, stack))
        else:
            assert 'SP' not in operation
            assert not operation.startswith(('RST', 'JP', 'JR', 'CALL', 'DJNZ', 'HALT', 'RETI', 'RETN'))
            pending.append((following, stack))
    assert exits == {2} and normal_seen and special_seen
    assert writes == set(range(-14, 0))
    return dict(abstract_states=len(seen), visited=sorted(visited),
        write_offsets_from_entry_SP=sorted(writes), exit_SP_offsets=sorted(exits),
        normal_resume_and_special_unwind_reached=True,
        write_sites=[dict(PC=pc, operation=code[pc]['operation'], offsets=sorted(offsets))
                     for pc, offsets in sorted(sites.items())])


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 6)
    data = disk[entry['offset']:entry['offset'] + entry['length']]
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {row['address']: row for group in flow if group['name'] == 'D3D' for row in group['instructions']}
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        assert data[row['offset']:row['offset'] + len(raw)] == raw
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    function = next(row for row in functions if row['region'] == 'D3D' and row['name'] == 'ClipPreviewPolygon')
    own = {pc for pc, row in code.items() if function['offset'] <= row['offset'] < function['end_offset']}
    sides = (0, 1, 2, 4, 5, 6, 8, 9, 10)
    roots = sorted({data[0xC00 + 16 * a + b] + 256 * data[0xD00 + 16 * a + b] for a in sides for b in sides})
    assert len(roots) == 71
    assert code[0xE1DD]['operation'] == 'LD DE,#E1E2'
    assert not any((m := BRANCH.fullmatch(row['operation'])) and int(m[3], 16) in (0xE1E0, 0xE1E1)
                   for row in code.values())
    proof = walk(code, roots, own)
    assert own.issubset(proof['visited'])
    for pc, operation in ((0xE171, 'LD SP,#C000'), (0xE1DD, 'LD DE,#E1E3'), (0xE1B1, 'POP BC')):
        changed = dict(code)
        changed[pc] = dict(code[pc], operation=operation)
        try:
            walk(changed, roots, own)
        except AssertionError:
            pass
        else:
            raise AssertionError(('negative_control_not_rejected', pc, operation))
    parent_bytes = (reports / 'PreviewClipDispatcherStackInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    assert parent['passed'] and parent['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    pending = set(parent['pending_stack_sites'])
    sites = {row['PC'] for row in proof['write_sites']}
    newly = sites & pending
    assert newly == {0xE17B, 0xE1B0, 0xE1B1, 0xE1E0}
    first, last = 0x400E, 0xBFFE
    for stack in range(first, last + 1):
        assert 0x4000 <= stack - 14 and stack + 1 < 0xC000
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        original_D3D_instructions_checked=len(code), entry=0xE171, result=proof, table_roots=roots,
        distinct_saved_list_counter_and_resume_words=True, handler_resume=0xE1E2,
        shared_final_RET=0xE1EB, both_DJNZ_paths_followed=True,
        loop_stack_shape_fixed_and_not_accumulating=True,
        all_local_clip_instructions_reached=True, arithmetic_helpers_fully_interpreted_not_stubbed=True,
        sufficient_fixed_RAM_entry_SP_interval=[first, last], negative_controls_rejected=3,
        parent_coverage_report_sha256=sha256(parent_bytes).hexdigest(),
        newly_covered_stack_sites=sorted(newly), newly_covered_stack_site_count=4,
        covered_conditionally_in_combined_registry=parent['covered_conditionally_in_combined_registry'] + 4,
        pending_stack_sites=sorted(pending - sites), pending_local_domains=len(pending - sites),
        assumptions=['Вход с E171, исходные команды и таблицы, допустимые полные коды сторон',
                     'Слова стека сохранены, читаемые данные не повреждают код или кадры',
                     'Входной S в достаточном интервале, IRQ/NMI и внешние писатели не вмешиваются'],
        numerical_termination_or_contour_geometry_proved=False,
        actual_S_from_all_callers_or_full_frame_stack_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    assert result['covered_conditionally_in_combined_registry'] == 292 and result['pending_local_domains'] == 48
    (reports / 'PreviewPolygonClipStackInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, abstract_states=proof['abstract_states'], combined_depth=14,
                         newly_covered_stack_sites=4, covered_conditionally=292, pending_local_domains=48)))


if __name__ == '__main__':
    inspect()
