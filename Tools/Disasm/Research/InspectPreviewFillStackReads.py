"""Происхождение слов, читаемых из заимствованного стека заливки.

Документация: ../../../Docs/PreviewRootSamples.md#чтения-заимствованного-стека-заливки
"""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

from InspectPreviewFillStackDomain import walk as write_walk, SPAN_TARGETS, BRANCH
from StationLegacyReturnPublication import inspect_delta

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def walk(code):
    pending, seen = [(0xD4DC, ())], set()
    reads = defaultdict(set)
    while pending:
        pc, stack = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        if pc == 0xD27D:
            assert not stack
            continue
        assert len(seen) < 10000
        row = code[pc]
        op = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        sp = 0xFFE0 - 2 * len(stack)
        if op == 'JP (HL)':
            assert pc == 0xD269
            pending.extend((target, stack) for target in SPAN_TARGETS)
        elif branch := BRANCH.fullmatch(op):
            kind, condition, target = branch.groups()
            target = int(target, 16)
            if kind == 'CALL':
                pending.append((target, stack + (('return', following, pc),)))
            else:
                pending.append((target, stack))
            if condition or kind == 'DJNZ':
                pending.append((following, stack))
        elif op.startswith('PUSH '):
            pending.append((following, stack + (('saved', op[5:], pc),)))
        elif op.startswith('POP '):
            assert stack and stack[-1][:2] == ('saved', op[4:])
            reads[pc].add((sp, sp + 1, stack[-1][2]))
            pending.append((following, stack[:-1]))
        elif op == 'RET' or op.startswith('RET '):
            assert stack and stack[-1][0] == 'return'
            reads[pc].add((sp, sp + 1, stack[-1][2]))
            pending.append((stack[-1][1], stack[:-1]))
            if op != 'RET':
                pending.append((following, stack))
        else:
            assert 'SP' not in op or op in ('ADD IX,SP', 'ADD IY,SP')
            assert not op.startswith(('RST', 'CALL', 'JP', 'JR', 'DJNZ', 'HALT', 'RETI', 'RETN'))
            pending.append((following, stack))
    assert len(reads) == 16
    assert all(0xFFDA <= low < high < 0xFFE0 for rows in reads.values() for low, high, writer in rows)
    projected = {(pc, tuple(frame[:2] for frame in stack)) for pc, stack in seen}
    return reads, len(seen), len(projected)


def inspect():
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 6)
    code = {row['address']: row for region in json.loads(flow_bytes) if region['name'] == 'D3D'
            for row in region['instructions']}
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        start = entry['offset'] + row['offset']
        assert disk[start:start + len(raw)] == raw
    parent_bytes = (REPORTS / 'PreviewFillStackDomainInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    assert parent['passed']
    legacy_delta = None
    if parent['control_flow_sha256'] != sha256(flow_bytes).hexdigest():
        legacy_delta = inspect_delta()
        assert legacy_delta['previous_control_flow_sha256'] == parent['control_flow_sha256']
        assert legacy_delta['previous_D3D_region_unchanged']
    assert parent['source_script_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewFillStackDomain.py').read_bytes()).hexdigest()
    assert write_walk(code) == parent['result']
    reads, states, projected_states = walk(code)
    assert projected_states == parent['result']['states'] == 560
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_producer_sha256=parent['source_script_sha256'], parent_report_sha256=sha256(parent_bytes).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), original_disk_sha256=manifest['sha256'],
        parent_registry_delta=legacy_delta,
        abstract_states=states, states_without_writer_tags=projected_states,
        read_PCs=sorted(reads), address_domain=[0xFFDA, 0xFFDF],
        reads=[dict(PC=pc, operation=code[pc]['operation'],
                    sources=[dict(low=low, high=high, writer_PC=writer) for low, high, writer in sorted(rows)])
               for pc, rows in sorted(reads.items())],
        all_read_words_previously_written_by_matching_PUSH_or_CALL=True,
        valid_span_targets_original_code_and_no_stack_corruption_required=True,
        ordinary_stack_after_restore_IRQ_and_global_caller_paths_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (REPORTS / 'PreviewFillStackReadsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'16 stack read positions, {states} writer-tagged states, FFDA..FFDF.')
    return result


if __name__ == '__main__':
    inspect()
