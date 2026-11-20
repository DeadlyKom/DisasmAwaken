"""Композиция стековых договоров двух проходов граней, без подмены CPU-вызовов.

Документация: ../../../Docs/PreviewFrame.md#стек-проходов-граней
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckIntro import ROOT
from CheckPreviewEdgeRaster import PATCHES, MODES

BRANCH = re.compile(r'(CALL|JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]{4})')


def fill_protocol(code):
    pending = [(0xD41B, 0, False, False)]
    seen, visited, exits = set(), set(), set()
    while pending:
        pc, offset, saved, borrowed = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        assert len(seen) < 5000
        if pc == 0x3FFF:
            assert offset == 2 and not borrowed
            exits.add(offset)
            continue
        row = code[pc]
        op = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        visited.add(pc)
        if pc == 0xD4DC:
            assert offset == -2 and saved and borrowed
            pending.append((0xD27D, offset, saved, borrowed))
        elif op == 'PUSH HL':
            assert pc == 0xD41B and offset == 0 and not borrowed
            pending.append((following, -2, saved, borrowed))
        elif op == 'LD (#D27E),SP':
            assert pc == 0xD4D5 and offset == -2 and not borrowed
            pending.append((following, offset, True, borrowed))
        elif op == 'LD SP,#FFE0':
            assert pc == 0xD4D9 and offset == -2 and saved
            pending.append((following, offset, saved, True))
        elif pc == 0xD27D:
            assert op == 'LD SP,#0000' and borrowed and saved and offset == -2
            pending.append((following, offset, saved, False))
        elif op == 'POP HL':
            assert pc == 0xD280 and offset == -2 and not borrowed
            pending.append((following, 0, saved, borrowed))
        elif op == 'RET':
            assert pc == 0xD281 and offset == 0 and not borrowed
            pending.append((0x3FFF, 2, saved, borrowed))
        elif branch := BRANCH.fullmatch(op):
            mnemonic, condition, target = branch.groups()
            assert mnemonic != 'CALL' and not borrowed
            pending.append((int(target, 16), offset, saved, borrowed))
            if condition or mnemonic == 'DJNZ':
                pending.append((following, offset, saved, borrowed))
        else:
            assert 'SP' not in op and not borrowed
            assert not op.startswith(('PUSH', 'POP', 'RET', 'RST', 'JP', 'JR', 'CALL', 'DJNZ', 'HALT'))
            pending.append((following, offset, saved, borrowed))
    assert exits == {2} and 0xD27D in visited and 0xD280 in visited
    return dict(abstract_states=len(seen), visited=sorted(visited),
                ordinary_write_sites=[0xD41B], ordinary_offsets=[-2, -1],
                saved_SP_offset=-2, exit_SP_delta=2,
                borrowed_summary_entry=0xD4DC, borrowed_summary_exit=0xD27D)


def raster_protocol(code, pcs):
    pending, seen, exits = [0xDE1C], set(), set()
    while pending:
        pc = pending.pop()
        if pc in seen:
            continue
        assert pc in pcs
        seen.add(pc)
        row = code[pc]
        op = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        if op == 'RET' or op.startswith('RET '):
            exits.add(pc)
            if op != 'RET':
                pending.append(following)
        elif branch := BRANCH.fullmatch(op):
            mnemonic, condition, target = branch.groups()
            assert mnemonic != 'CALL'
            pending.append(int(target, 16))
            if condition or mnemonic == 'DJNZ':
                pending.append(following)
        else:
            assert 'SP' not in op
            assert not op.startswith(('PUSH', 'POP', 'RST', 'JP', 'JR', 'CALL', 'DJNZ', 'HALT'))
            pending.append(following)
    assert seen == pcs and exits
    assert {mode[0] for mode in MODES.values()} == {0xA1, 0xA9, 0xB1}
    assert {mode[1] for mode in MODES.values()} == {0x30, 0x38}
    for pixel, branch in PATCHES:
        assert bytes.fromhex(code[pixel]['hex']) == b'\x00'
        assert bytes.fromhex(code[branch]['hex'])[0] == 0x38
    assert code[0xDE33]['operation'] == 'ADD A,#00'
    assert {mode[2] for mode in MODES.values()} == {0xB0, 0xB8}
    return dict(visited=sorted(seen), RET_sites=sorted(exits), own_stack_writes=[], exit_SP_delta=2,
                allowed_pixel_opcodes=[0xA1, 0xA9, 0xB1], allowed_branch_opcodes=[0x30, 0x38],
                valid_patch_modes_required=True)


def compose(code, entry, own, summaries):
    pending = [(entry, ())]
    seen, visited, own_sites, offsets = set(), set(), set(), set()
    calls = {}
    while pending:
        pc, stack = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        assert len(seen) < 10000
        assert pc in own
        row = code[pc]
        op = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        offset = -2 * len(stack)
        visited.add(pc)
        if branch := BRANCH.fullmatch(op):
            mnemonic, condition, target = branch.groups()
            target = int(target, 16)
            if mnemonic == 'CALL':
                assert target in summaries
                own_sites.add(pc)
                offsets.update((offset - 2, offset - 1))
                offsets.update(offset - 2 + child for child in summaries[target])
                calls[pc] = dict(target=target, callee_entry_SP_offset=offset - 2,
                                 callee_relative_writes=summaries[target])
                pending.append((following, stack))
            else:
                pending.append((target, stack))
            if condition or mnemonic == 'DJNZ':
                pending.append((following, stack))
        elif op.startswith('PUSH '):
            own_sites.add(pc)
            offsets.update((offset - 2, offset - 1))
            pending.append((following, stack + (op[5:],)))
        elif op.startswith('POP '):
            assert stack and stack[-1] == op[4:], (pc, op, stack)
            pending.append((following, stack[:-1]))
        elif op == 'RET' or op.startswith('RET '):
            assert not stack
            if op != 'RET':
                pending.append((following, stack))
        else:
            assert 'SP' not in op
            assert not op.startswith(('RST', 'JP', 'JR', 'CALL', 'DJNZ', 'HALT'))
            pending.append((following, stack))
    assert visited == own
    return dict(abstract_states=len(seen), visited=sorted(visited), own_stack_sites=sorted(own_sites),
        normal_write_offsets=sorted(offsets), full_exit_SP_delta=2,
        callee_contract_applications=[dict(PC=pc, **value) for pc, value in sorted(calls.items())])


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocation = next(row for row in manifest['entries'] if row['slot'] == 6)
    data = disk[allocation['offset']:allocation['offset'] + allocation['length']]
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {row['address']: row for group in flow if group['name'] == 'D3D' for row in group['instructions']}
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        assert data[row['offset']:row['offset'] + len(raw)] == raw
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    def own(name):
        function = next(row for row in functions if row['region'] == 'D3D' and row['name'] == name)
        return {pc for pc, row in code.items() if function['offset'] <= row['offset'] < function['end_offset']}
    inputs = {}
    def read(name):
        raw = (reports / (name + '.json')).read_bytes()
        value = json.loads(raw)
        assert value['passed']
        if 'control_flow_sha256' in value:
            assert value['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
        inputs[name + '.json'] = sha256(raw).hexdigest()
        return value
    face = read('PreviewFaceStackDomainInspection')
    classifier = read('PreviewClassifierStackDomainsInspection')
    polygon = read('PreviewPolygonClipStackInspection')
    dispatcher = read('PreviewClipDispatcherStackInspection')
    borrowed = read('PreviewFillStackDomainInspection')
    assert borrowed['entry'] == 0xD4DC and borrowed['stop_before'] == 0xD27D
    assert borrowed['result']['write_addresses'] == list(range(0xFFDA, 0xFFE0))
    fill = fill_protocol(code)
    assert own('FillPreviewPolygon').issubset(fill['visited'])
    raster = raster_protocol(code, own('RasterizePreviewEdge'))
    collect = next(row for row in classifier['functions'] if row['name'] == 'CollectPreviewFaceCodes')
    summaries = {0xDFA6: face['result']['write_offsets_from_entry_SP'],
                 0xDDFD: collect['write_offsets_from_entry_SP'],
                 0xE171: polygon['result']['write_offsets_from_entry_SP'],
                 0xEAB6: dispatcher['combined_write_offsets_from_dispatcher_SP'],
                 0xD41B: fill['ordinary_offsets'], 0xDE1C: []}
    roots, covered = [], {0xD41B}
    for name, entry, depth in (('RenderPreviewInsideFaces', 0xDD4F, 14),
                               ('RenderPreviewClippedFaces', 0xDBE9, 22)):
        pcs = own(name)
        proof = compose(code, entry, pcs, summaries)
        assert proof['normal_write_offsets'] == list(range(-depth, 0))
        covered.update(proof['own_stack_sites'])
        roots.append(dict(name=name, entry=entry, sufficient_entry_SP_interval=[0x4000 + depth, 0xBFFE], **proof))
        for stack in range(0x4000 + depth, 0xBFFF):
            assert 0x4000 <= stack - depth and stack + 1 < 0xC000
        push = next(pc for pc in sorted(pcs) if code[pc]['operation'].startswith('PUSH '))
        for pc, op in ((entry, 'LD SP,#C000'), (push, 'POP ' + code[push]['operation'][5:])):
            changed = dict(code)
            changed[pc] = dict(code[pc], operation=op)
            try:
                compose(changed, entry, pcs, summaries)
            except AssertionError:
                pass
            else:
                raise AssertionError(('negative_control_not_rejected', name, pc))
    changed = dict(code)
    changed[0xD4D5] = dict(code[0xD4D5], operation='NOP')
    try:
        fill_protocol(changed)
    except AssertionError:
        pass
    else:
        raise AssertionError('fill_saved_SP_control_not_rejected')
    changed = dict(code)
    changed[0xDE1C] = dict(code[0xDE1C], operation='PUSH HL')
    try:
        raster_protocol(changed, own('RasterizePreviewEdge'))
    except AssertionError:
        pass
    else:
        raise AssertionError('raster_stack_control_not_rejected')
    parent_bytes = (reports / 'PreviewSetupStackDomainsInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    assert parent['passed'] and parent['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    pending = set(parent['pending_stack_sites'])
    assert len(covered) == 16 and covered.issubset(pending)
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        raster_patch_source_sha256=sha256((Path(__file__).parent / 'CheckPreviewEdgeRaster.py').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        original_D3D_instructions_checked=len(code), reused_report_sha256=inputs,
        fill_ordinary_and_borrowed_stack_protocol=fill, raster_stack_protocol=raster,
        borrowed_absolute_write_addresses=borrowed['result']['write_addresses'], functions=roots,
        mode='static_call_contract_composition_not_CPU_stub_execution', negative_controls_rejected=6,
        parent_coverage_report_sha256=sha256(parent_bytes).hexdigest(),
        newly_covered_stack_sites=sorted(covered), newly_covered_stack_site_count=16,
        covered_conditionally_in_combined_registry=parent['covered_conditionally_in_combined_registry'] + 16,
        pending_stack_sites=sorted(pending - covered), pending_local_domains=len(pending - covered),
        assumptions=['Все предпосылки использованных локальных доказательств соблюдены',
                     'Исходные команды, таблицы, допустимые маски/растровые режимы и непрямые цели сохранены',
                     'Пиксельные и прочие записи не повреждают стек, сохранённый SP, код или рабочие данные',
                     'Входной S в достаточном интервале, IRQ/NMI и внешние писатели не вмешиваются'],
        arithmetic_geometry_or_callee_preconditions_proved_by_caller=False,
        actual_S_from_all_callers_or_full_frame_stack_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    assert result['covered_conditionally_in_combined_registry'] == 313 and result['pending_local_domains'] == 27
    (reports / 'PreviewFaceTraversalStackInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, normal_depths=[14, 22], newly_covered_stack_sites=16,
                         covered_conditionally=313, pending_local_domains=27)))


if __name__ == '__main__':
    inspect()
