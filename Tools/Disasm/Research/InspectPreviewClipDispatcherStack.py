"""Связь SP диспетчера с кадром трёх EB08 и всеми допустимыми обработчиками.

Документация: ../../../Docs/PreviewClipSegment.md#стек-диспетчера-и-всех-обработчиков
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckIntro import ROOT

BRANCH = re.compile(r'(JP|JR) (?:(\w+),)?#([0-9A-F]{4})')


def prefix(code):
    pending = [(0xEAB6, (), None)]
    seen, visited, writes, push_sites, boundaries = set(), set(), set(), set(), set()
    while pending:
        pc, words, de = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        if pc == 0xEB07:
            assert code[pc]['operation'] == 'JP (HL)'
            assert words == (0xEB08,) * 3 and de == 0xEB08
            boundaries.add(-2 * len(words))
            visited.add(pc)
            continue
        assert 0xEAB6 <= pc < 0xEB07
        row = code[pc]
        operation = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        visited.add(pc)
        if branch := BRANCH.fullmatch(operation):
            _, condition, target = branch.groups()
            pending.append((int(target, 16), words, de))
            if condition:
                pending.append((following, words, de))
        elif operation == 'LD DE,#EB08':
            pending.append((following, words, 0xEB08))
        elif operation == 'PUSH DE':
            assert de == 0xEB08
            offset = -2 * len(words)
            writes.update((offset - 2, offset - 1))
            push_sites.add(pc)
            pending.append((following, words + (de,), de))
        else:
            assert 'SP' not in operation
            assert not operation.startswith(('PUSH', 'POP', 'RET', 'RST', 'JP', 'JR', 'CALL', 'DJNZ', 'HALT'))
            # До загрузки EB08 значение DE считается неизвестным, даже после формально нейтральной команды.
            pending.append((following, words, None))
    assert boundaries == {-6} and writes == set(range(-6, 0))
    assert push_sites == {0xEB04, 0xEB05, 0xEB06}
    assert visited == {pc for pc in code if 0xEAB6 <= pc <= 0xEB07}
    return dict(abstract_states=len(seen), visited=sorted(visited),
        push_sites=sorted(push_sites), write_offsets_from_dispatcher_SP=sorted(writes),
        handler_SP_offset=-6, pushed_words=[0xEB08] * 3)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 6)
    data = disk[entry['offset']:entry['offset'] + entry['length']]
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {row['address']: row for group in flow if group['name'] == 'D3D'
            for row in group['instructions'] if 0xEAB6 <= row['address'] < 0xEB10}
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        assert data[row['offset']:row['offset'] + len(raw)] == raw
    proof = prefix(code)
    parent_bytes = (reports / 'PreviewClipCaseStackDomainsInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    assert parent['passed'] and parent['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    sides = parent['valid_sides']
    roots = sorted({data[0xC00 + 16 * a + b] + 256 * data[0xD00 + 16 * a + b] for a in sides for b in sides})
    assert roots == parent['table_roots'] and len(roots) == 71
    assert parent['frame_word_count'] == 3 and parent['frame_word_value'] == 0xEB08
    assert parent['handler_exit_SP_delta'] == 8
    handler_offset = proof['handler_SP_offset']
    handler_writes = {handler_offset + offset for offset in parent['common_handler_write_offsets']}
    all_writes = set(proof['write_offsets_from_dispatcher_SP']) | handler_writes
    assert all_writes == set(range(-14, 0))
    first, last = 0x400E, 0xBFFE
    # Композиция достаточных интервалов проверяется для каждого допустимого входного S диспетчера.
    for stack in range(first, last + 1):
        h = stack - 6
        assert parent['sufficient_fixed_RAM_handler_SP_interval'][0] <= h <= parent['sufficient_fixed_RAM_handler_SP_interval'][1]
        assert 0x4000 <= stack - 14 and stack + 1 < 0xC000
        assert h + parent['handler_exit_SP_delta'] == stack + 2
    for pc, operation in ((0xEAB6, 'LD SP,#C000'), (0xEB01, 'LD DE,#EB09')):
        changed = dict(code)
        changed[pc] = dict(code[pc], operation=operation)
        try:
            prefix(changed)
        except AssertionError:
            pass
        else:
            raise AssertionError(('negative_control_not_rejected', pc, operation))
    pending = set(parent['pending_stack_sites'])
    newly = set(proof['push_sites'])
    assert newly.issubset(pending)
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), original_dispatcher_instructions_checked=len(code),
        prefix=proof, original_valid_table_targets=roots,
        parent_case_report_sha256=sha256(parent_bytes).hexdigest(),
        handler_SP_equals_dispatcher_SP_minus_6=True,
        combined_write_offsets_from_dispatcher_SP=sorted(all_writes),
        full_exit_SP_delta=2, sufficient_fixed_RAM_dispatcher_SP_interval=[first, last],
        sufficient_interval_values_checked=last - first + 1, negative_controls_rejected=2,
        newly_covered_stack_sites=sorted(newly), newly_covered_stack_site_count=3,
        covered_conditionally_in_combined_registry=parent['covered_conditionally_in_combined_registry'] + 3,
        pending_stack_sites=sorted(pending - newly), pending_local_domains=len(pending - newly),
        no_angle_overlap_under_assumptions=True,
        assumptions=['Вход с EAB6, допустимые полные коды сторон и исходные таблицы CC/CD',
                     'Исходные команды и цели, стек и данные не повреждают код и слова возврата',
                     'Входной S в достаточном интервале, IRQ/NMI и внешние писатели не вмешиваются'],
        actual_dispatcher_S_from_all_callers_proved=False,
        ClipPreviewPolygon_different_frame_proved=False,
        full_frame_stack_or_global_angle_preservation_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    assert result['covered_conditionally_in_combined_registry'] == 288 and result['pending_local_domains'] == 52
    (reports / 'PreviewClipDispatcherStackInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, combined_depth=14, newly_covered_stack_sites=3,
                         covered_conditionally=288, pending_local_domains=52)))


if __name__ == '__main__':
    inspect()
