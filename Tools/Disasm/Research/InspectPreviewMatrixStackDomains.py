"""Стек двух матричных процедур и четырёх настоящих табличных помощников.

Документация: ../../../Docs/PreviewFrame.md#стек-матричных-процедур
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckIntro import ROOT

BRANCH = re.compile(r'(CALL|JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]{4})')


def walk(code, entry, *, stop_before=None):
    pending = [(entry, (0x3FFF,))]
    visited, seen, sites, exits = set(), set(), {}, set()
    while pending:
        pc, stack = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        assert len(seen) < 10000
        offset = 2 - 2 * len(stack)
        if pc == stop_before:
            assert stack == (0x3FFF,)
            exits.add(offset)
            continue
        if pc == 0x3FFF:
            assert not stack
            exits.add(offset)
            continue
        assert pc in code, ('external_target', pc)
        row = code[pc]
        operation = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        visited.add(pc)
        if branch := BRANCH.fullmatch(operation):
            mnemonic, condition, target = branch.groups()
            target = int(target, 16)
            if mnemonic == 'CALL':
                sites.setdefault(pc, set()).update((offset - 2, offset - 1))
                pending.append((target, stack + (following,)))
            else:
                pending.append((target, stack))
            if condition or mnemonic == 'DJNZ':
                pending.append((following, stack))
        elif operation == 'RET' or operation.startswith('RET '):
            assert stack
            pending.append((stack[-1], stack[:-1]))
            if operation != 'RET':
                pending.append((following, stack))
        else:
            assert 'SP' not in operation
            assert not operation.startswith(('PUSH', 'POP', 'RST', 'JP', 'JR', 'CALL',
                                             'DJNZ', 'HALT', 'RETI', 'RETN'))
            pending.append((following, stack))
    assert exits == ({0} if stop_before is not None else {2}) and sites
    assert {offset for offsets in sites.values() for offset in offsets} == {-2, -1}
    return dict(abstract_states=len(seen), visited=sorted(visited), exit_SP_offsets=sorted(exits),
                stop_before=stop_before,
                write_offsets_from_entry_SP=[-2, -1],
                write_sites=[dict(PC=pc, operation=code[pc]['operation'], offsets=sorted(offsets))
                             for pc, offsets in sorted(sites.items())])


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    roots = ('ComposePreviewMatrix', 'BuildPreviewModelMatrix')
    helpers = tuple('LookupPreviewProduct' + suffix for suffix in 'BCDE')
    selected = [row for row in functions if row['region'] == 'D3D' and row['name'] in roots + helpers]
    assert len(selected) == 6
    code, own = {}, {}
    # Физическая сверка полных тел двух корней и четырёх помощников.
    for function in selected:
        name = function['name']
        own[name] = set()
        for group in flow:
            if group['name'] != 'D3D':
                continue
            for row in group['instructions']:
                if function['offset'] <= row['offset'] < function['end_offset']:
                    raw = bytes.fromhex(row['hex'])
                    start = entries[6]['offset'] + row['offset']
                    assert disk[start:start + len(raw)] == raw
                    code[row['address']] = row
                    own[name].add(row['address'])
    results, covered = [], set()
    helper_visited = set()
    for name in roots:
        function = next(row for row in selected if row['name'] == name)
        proof = walk(code, function['address'])
        assert own[name].issubset(proof['visited'])
        helper_visited.update(set(proof['visited']) - own[name])
        covered.update(row['PC'] for row in proof['write_sites'])
        results.append(dict(name=name, entry=function['address'], source=function['path'], **proof))
        # Отрицательные контроли не позволяют объявить неизвестную запись или подмену SP нейтральной.
        for operation in ('PUSH HL', 'LD SP,#C000'):
            changed = dict(code)
            changed[function['address']] = dict(code[function['address']], operation=operation)
            try:
                walk(changed, function['address'])
            except AssertionError:
                pass
            else:
                raise AssertionError(('negative_control_not_rejected', name, operation))
    assert set().union(*(own[name] for name in helpers)).issubset(helper_visited)
    assert len(covered) == 43
    coverage_bytes = (reports / 'PreviewStackWriterCoverageInspection.json').read_bytes()
    coverage = json.loads(coverage_bytes)
    assert coverage['passed'] and coverage['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    pending = {row['PC'] for row in coverage['sites'] if row['pending_local_stack_domain']}
    assert covered.issubset(pending)
    first, last = 0x4002, 0xBFFE
    for stack in range(first, last + 1):
        assert 0x4000 <= stack - 2 <= stack - 1 < 0xC000 and stack + 1 < 0xC000
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        original_instructions_checked=len(code), functions=results,
        all_root_and_helper_instructions_reached=True,
        helper_names=list(helpers), helpers_fully_interpreted_not_stubbed=True,
        newly_covered_stack_sites=sorted(covered), newly_covered_stack_site_count=43,
        sufficient_fixed_RAM_entry_SP_interval=[first, last], negative_controls_rejected=4,
        parent_coverage_report_sha256=sha256(coverage_bytes).hexdigest(),
        covered_conditionally_in_combined_registry=coverage['covered_conditionally'] + len(covered),
        pending_stack_sites=sorted(pending - covered), pending_local_domains=len(pending - covered),
        assumptions=['Вход с начала процедуры и исходные команды, включая сохранённые прямые цели',
                     'Входной S удовлетворяет достаточному интервалу, стек не перекрывает код и читаемые данные',
                     'IRQ, NMI и внешние писатели не повреждают слова возврата'],
        no_angle_overlap_under_assumptions=True, actual_S_from_all_callers_proved=False,
        full_frame_stack_or_global_angle_preservation_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    assert result['pending_local_domains'] == 264
    (reports / 'PreviewMatrixStackDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, newly_covered_stack_sites=43,
                         covered_conditionally=result['covered_conditionally_in_combined_registry'],
                         pending_local_domains=264)))


if __name__ == '__main__':
    inspect()
