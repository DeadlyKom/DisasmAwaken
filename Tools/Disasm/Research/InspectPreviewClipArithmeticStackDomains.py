"""Стек построителей произведений и добавителей пересечений с настоящей арифметикой.

Документация: ../../../Docs/PreviewClipIntersections.md#стек-полного-и-кэшированного-пересечения
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckIntro import ROOT

BRANCH = re.compile(r'(CALL|JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]{4})')


def walk(code, entry):
    pending = [(entry, (('return', 0x3FFF),))]
    seen, visited, writes, exits = set(), set(), set(), set()
    sites = {}
    while pending:
        pc, stack = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        assert len(seen) < 20000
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
            assert stack and stack[-1][0] == 'data', (pc, operation, stack)
            pending.append((following, stack[:-1]))
        elif operation == 'RET' or operation.startswith('RET '):
            assert stack and stack[-1][0] == 'return', (pc, operation, stack)
            pending.append((stack[-1][1], stack[:-1]))
            if operation != 'RET':
                pending.append((following, stack))
        else:
            assert 'SP' not in operation
            assert not operation.startswith(('RST', 'JP', 'JR', 'CALL', 'DJNZ', 'HALT', 'RETI', 'RETN'))
            pending.append((following, stack))
    assert exits == {2} and writes
    return dict(abstract_states=len(seen), visited=sorted(visited),
        write_offsets_from_entry_SP=sorted(writes), exit_SP_offsets=sorted(exits),
        write_sites=[dict(PC=pc, operation=code[pc]['operation'], offsets=sorted(offsets))
                     for pc, offsets in sorted(sites.items())])


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 6)
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    products = tuple('BuildPreviewClip' + side + 'Product' for side in ('Top', 'Bottom', 'Left', 'Right'))
    intersections = tuple('AppendPreviewClip' + side + 'Intersection' for side in ('Top', 'Bottom', 'Left', 'Right'))
    helpers = ('MultiplyPreviewSignedWords', 'DividePreviewClip32To16')
    selected = [row for row in functions if row['region'] == 'D3D'
                and row['name'] in products + intersections + helpers]
    assert len(selected) == 10
    code, own = {}, {}
    for function in selected:
        own[function['name']] = set()
        for group in flow:
            if group['name'] != 'D3D':
                continue
            for row in group['instructions']:
                if function['offset'] <= row['offset'] < function['end_offset']:
                    raw = bytes.fromhex(row['hex'])
                    start = entry['offset'] + row['offset']
                    assert disk[start:start + len(raw)] == raw
                    code[row['address']] = row
                    own[function['name']].add(row['address'])
    proofs, cached, covered, visited = [], [], set(), set()
    for name in products + intersections:
        function = next(row for row in selected if row['name'] == name)
        proof = walk(code, function['address'])
        assert own[name].issubset(proof['visited'])
        depth = 4 if name in products else 6
        assert proof['write_offsets_from_entry_SP'] == list(range(-depth, 0))
        visited.update(proof['visited'])
        covered.update(row['PC'] for row in proof['write_sites'])
        proofs.append(dict(name=name, entry=function['address'], source=function['path'], **proof))
        if name in intersections:
            assert code[function['address']]['operation'].startswith('CALL ')
            cached_entry = function['address'] + len(bytes.fromhex(code[function['address']]['hex']))
            cached_proof = walk(code, cached_entry)
            assert cached_proof['write_offsets_from_entry_SP'] == [-2, -1]
            cached.append(dict(name=name, entry=cached_entry, **cached_proof))
    assert set().union(*(own[name] for name in helpers)).issubset(visited)
    assert len(covered) == 13
    # Повреждение знакового PUSH и неизвестная подмена SP не могут пройти как нейтральные команды.
    multiplier_push = next(pc for pc, row in code.items() if row['operation'] == 'PUSH AF')
    root = next(row['address'] for row in selected if row['name'] == products[0])
    for pc, operation in ((multiplier_push, 'POP AF'), (root, 'LD SP,#C000')):
        changed = dict(code)
        changed[pc] = dict(code[pc], operation=operation)
        try:
            walk(changed, root)
        except AssertionError:
            pass
        else:
            raise AssertionError(('negative_control_not_rejected', pc, operation))
    parent_bytes = (reports / 'PreviewVertexProductStackDomainsInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    assert parent['passed'] and parent['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    pending = set(parent['pending_stack_sites'])
    newly_covered = covered & pending
    assert len(newly_covered) == 12 and covered - pending == {0xE86B}
    for stack in range(0x4006, 0xBFFF):
        assert 0x4000 <= stack - 6 <= stack - 1 < 0xC000 and stack + 1 < 0xC000
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        original_instructions_checked=len(code), full_entries=proofs, cached_entries=cached,
        all_root_and_helper_instructions_reached=True, helpers_fully_interpreted_not_stubbed=True,
        covered_stack_sites=sorted(covered), newly_covered_stack_sites=sorted(newly_covered),
        previously_covered_multiplier_PUSH=0xE86B, newly_covered_stack_site_count=12,
        sufficient_fixed_RAM_entry_SP_interval_for_all_entries=[0x4006, 0xBFFE],
        negative_controls_rejected=2, parent_coverage_report_sha256=sha256(parent_bytes).hexdigest(),
        covered_conditionally_in_combined_registry=parent['covered_conditionally_in_combined_registry'] + 12,
        pending_stack_sites=sorted(pending - covered), pending_local_domains=len(pending - covered),
        assumptions=['Вход с начала полного либо кэшированного обработчика, исходные команды и цели',
                     'Стек не перекрывает код и читаемые данные, слова возврата сохранены',
                     'Входной S в достаточном интервале, IRQ/NMI и внешние писатели не вмешиваются'],
        actual_S_from_all_callers_proved=False, full_frame_stack_or_global_angle_preservation_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    assert result['covered_conditionally_in_combined_registry'] == 101 and result['pending_local_domains'] == 239
    (reports / 'PreviewClipArithmeticStackDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, full_entries=8, cached_entries=4,
                         newly_covered_stack_sites=12, covered_conditionally=101, pending_local_domains=239)))


if __name__ == '__main__':
    inspect()
