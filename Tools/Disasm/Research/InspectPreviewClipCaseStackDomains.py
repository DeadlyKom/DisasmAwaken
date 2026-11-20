"""Все допустимые цели клиппинга с реальным протоколом трёх возвратов EB08.

Документация: ../../../Docs/PreviewClipCases.md#символьный-стек-всех-табличных-целей
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckIntro import ROOT

BRANCH = re.compile(r'(CALL|JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]{4})')
SIDES = (0, 1, 2, 4, 5, 6, 8, 9, 10)


def walk(code, entry, frame_pop_sites):
    initial = (('external', 0x3FFF),) + (('frame', 0xEB08),) * 3
    pending = [(entry, initial)]
    seen, visited, writes, exits, normal, special = set(), set(), set(), set(), set(), set()
    sites = {}
    while pending:
        pc, stack = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        assert len(seen) < 200000
        offset = 8 - 2 * len(stack)
        if pc == 0x3FFF:
            assert not stack
            exits.add(offset)
            continue
        assert pc in code, ('external_target', pc)
        if pc == 0xEB08:
            assert stack == initial[:3]
            normal.add(pc)
        if pc == 0xE85D:
            assert stack == initial
            special.add(pc)
        row = code[pc]
        operation = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        visited.add(pc)
        if branch := BRANCH.fullmatch(operation):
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
            writes.update((offset - 2, offset - 1))
            sites.setdefault(pc, set()).update((offset - 2, offset - 1))
            pending.append((following, stack + (('data', 0),)))
        elif operation.startswith('POP '):
            assert stack and stack[-1][0] == ('frame' if pc in frame_pop_sites else 'data'), (pc, operation, stack)
            pending.append((following, stack[:-1]))
        elif operation == 'RET' or operation.startswith('RET '):
            assert stack and stack[-1][0] in ('return', 'frame', 'external'), (pc, operation, stack)
            pending.append((stack[-1][1], stack[:-1]))
            if operation != 'RET':
                pending.append((following, stack))
        else:
            assert 'SP' not in operation
            assert not operation.startswith(('RST', 'JP', 'JR', 'CALL', 'DJNZ', 'HALT', 'RETI', 'RETN'))
            pending.append((following, stack))
    assert exits == {8}
    return dict(abstract_states=len(seen), visited=sorted(visited),
        write_offsets_from_handler_SP=sorted(writes), exit_SP_offsets_from_handler=sorted(exits),
        ordinary_epilogue_possible=bool(normal), special_unwind_possible=bool(special),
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
    case = next(row for row in functions if row['region'] == 'D3D' and row['name'] == 'PreviewClipCases')
    unwind = next(row for row in functions if row['region'] == 'D3D' and row['name'] == 'UnwindPreviewClipFrame')
    assert unwind['address'] == 0xE85D
    frame_pops = {pc for pc, row in code.items() if row['operation'].startswith('POP ')
                  and (unwind['offset'] <= row['offset'] < unwind['end_offset'] or 0xEB08 <= pc < 0xEB10)}
    assert len(frame_pops) == 5
    roots = sorted({data[0xC00 + 16 * a + b] + 256 * data[0xD00 + 16 * a + b] for a in SIDES for b in SIDES})
    assert len(roots) == 71
    proofs, visited, writes, sites = [], set(), set(), set()
    for root in roots:
        proof = walk(code, root, frame_pops)
        visited.update(proof['visited'])
        writes.update(proof['write_offsets_from_handler_SP'])
        sites.update(row['PC'] for row in proof['write_sites'])
        proofs.append(dict(entry=root, **proof))
    case_pcs = {pc for pc, row in code.items() if case['offset'] <= row['offset'] < case['end_offset']}
    assert case_pcs.issubset(visited)
    assert writes and min(writes) < 0 and max(writes) == -1
    # Неизвестный SP и снятие возврата вместо знакового контекста должны быть отвергнуты.
    active_root = next(root for root in roots if any(row['PC'] == 0xE86B
        for row in next(p for p in proofs if p['entry'] == root)['write_sites']))
    for pc, operation in ((active_root, 'LD SP,#C000'), (0xE86B, 'POP AF')):
        changed = dict(code)
        changed[pc] = dict(code[pc], operation=operation)
        try:
            walk(changed, active_root, frame_pops)
        except AssertionError:
            pass
        else:
            raise AssertionError(('negative_control_not_rejected', pc, operation))
    parent_bytes = (reports / 'PreviewClipArithmeticStackDomainsInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    assert parent['passed'] and parent['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    pending = set(parent['pending_stack_sites'])
    newly = sites & pending
    assert len(newly) == 184
    assert all(code[pc]['operation'].startswith('CALL ') and pc in case_pcs for pc in newly)
    depth = -min(writes)
    first, last = 0x4000 + depth, 0xBFF8
    # Вход обработчика уже содержит шесть служебных байтов и внешний возврат выше H.
    for stack in range(first, last + 1):
        assert 0x4000 <= stack - depth and stack + 7 < 0xC000
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        original_D3D_instructions_checked=len(code), valid_sides=list(SIDES), table_roots=roots,
        profiles=proofs, all_registered_case_instructions_reached=True,
        common_handler_write_offsets=sorted(writes), maximum_nested_bytes_below_handler_SP=depth,
        frame_word_count=3, frame_word_value=0xEB08, handler_exit_SP_delta=8,
        sufficient_fixed_RAM_handler_SP_interval=[first, last], frame_POP_sites=sorted(frame_pops),
        covered_stack_sites=sorted(sites), newly_covered_stack_sites=sorted(newly),
        newly_covered_stack_site_count=184, negative_controls_rejected=2,
        parent_coverage_report_sha256=sha256(parent_bytes).hexdigest(),
        covered_conditionally_in_combined_registry=parent['covered_conditionally_in_combined_registry'] + 184,
        pending_stack_sites=sorted(pending - sites), pending_local_domains=len(pending - sites),
        arithmetic_helpers_fully_interpreted_not_stubbed=True,
        assumptions=['Вход в одну из 71 исходных целей с тремя служебными словами EB08 и внешним возвратом',
                     'Исходные команды и прямые цели сохранены, данные не повреждают код и слова стека',
                     'Входной H в достаточном интервале, IRQ/NMI и внешние писатели не вмешиваются'],
        dispatcher_prefix_and_actual_handler_SP_provenance_proved=False,
        full_frame_stack_or_global_angle_preservation_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    assert result['covered_conditionally_in_combined_registry'] == 285 and result['pending_local_domains'] == 55
    (reports / 'PreviewClipCaseStackDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, roots=71, maximum_nested_bytes=depth,
                         newly_covered_stack_sites=184, covered_conditionally=285, pending_local_domains=55)))


if __name__ == '__main__':
    inspect()
