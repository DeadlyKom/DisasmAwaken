"""Чтения после восстановления SP генератора, построителя очереди и кадра.

Документация: ../../../Docs/PreviewRootSamples.md#чтения-после-восстановления-обычного-sp
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectPreviewFaceTraversalStack import compose
from InspectPreviewMatrixStackDomains import walk as matrix_walk
from InspectPreviewClipArithmeticStackDomains import walk as ordinary_walk
from InspectPreviewModelGroupStack import generator_protocol
from InspectPreviewFrameStack import saved_stack_prefix

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def temporary_frame(code):
    pending, seen, reads = [(0xED62, ())], set(), {}
    while pending:
        pc, stack = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        if pc in (0xECAE, 0xEDB0):
            assert not stack
            continue
        assert 0xED62 <= pc < 0xEDB0
        row = code[pc]
        op = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        if pc == 0xED62:
            assert op == 'LD SP,(#EEEF)' and not stack
        elif op.startswith('PUSH '):
            assert op in ('PUSH BC', 'PUSH HL') and len(stack) < 2
            stack += ((op[5:], pc),)
        elif op.startswith('POP '):
            wanted = 'BC' if op == 'POP BC' else 'HL'
            assert op in ('POP BC', 'POP HL', 'POP DE') and stack and stack[-1][0] == wanted
            reads.setdefault(pc, set()).add((-2 * len(stack), -2 * len(stack) + 1, stack[-1][1]))
            stack = stack[:-1]
        else:
            assert 'SP' not in op and not op.startswith(('CALL', 'RST', 'RET'))
        branch = re.fullmatch(r'(?:JP|JR) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', op)
        if branch:
            pending.append((int(branch[2], 16), stack))
            if branch[1] is None:
                continue
        pending.append((following, stack))
    assert set(reads) == {0xED7E, 0xED92, 0xEDA3, 0xEDA4}
    assert all(-4 <= low < high <= -1 for rows in reads.values() for low, high, writer in rows)
    return dict(abstract_states=len(seen), reads={f'{pc:04X}': sorted(rows) for pc, rows in reads.items()},
        restore_PC=0xED62, saved_operand=0xEEEF)


def inspect():
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    function_bytes = (REPORTS / 'Functions.json').read_bytes()
    functions = json.loads(function_bytes)
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocations = {row['slot']: row for row in manifest['entries']}
    toggle = next(row for row in functions if row['region'] == 'Station' and row['name'] == 'TogglePreviewFaceFill')
    code = {}
    for group in json.loads(flow_bytes):
        for row in group['instructions']:
            if not (group['name'] == 'D3D' or group['name'] == 'Station' and row['slot'] == toggle['slot']
                    and toggle['offset'] <= row['offset'] < toggle['end_offset']):
                continue
            assert row['address'] not in code
            raw = bytes.fromhex(row['hex'])
            start = allocations[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            code[row['address']] = row

    def own(name):
        f = next(row for row in functions if row['name'] == name and row['region'] in ('D3D', 'Station'))
        return {pc for pc, row in code.items() if row['slot'] == f['slot'] and f['offset'] <= row['offset'] < f['end_offset']}

    def stack_reads(pcs):
        return {pc for pc in pcs if code[pc]['operation'].startswith(('POP ', 'RET'))}

    reads, roots = set(), []

    def save(name, entry, interval, local, proof):
        reads.update(local)
        roots.append(dict(name=name, entry=entry, sufficient_entry_SP_interval=interval,
            read_PCs=sorted(local), full_protocol_sha256=sha256(json.dumps(proof, sort_keys=True).encode()).hexdigest()))

    for entry in (0xD85E, 0xD8BE):
        proof = matrix_walk(code, entry, stop_before=0xD908)
        assert proof['exit_SP_offsets'] == [0] and proof['write_offsets_from_entry_SP'] == [-2, -1]
    generator = generator_protocol(code, own('ProjectPreviewVertexGroup'))
    save('ProjectPreviewVertexGroup_restored', 0xD908, [0x4000, 0xBFFE], {0xDA13}, generator)
    group_summaries = {0xDBD9: [], 0xD85E: [-2, -1], 0xD8BE: [-2, -1]}
    group_proofs = {}
    for name, entry in (('ProjectPlanarModelGroups', 0xD819), ('ProjectPreviewModelGroups', 0xD896)):
        proof = compose(code, entry, own(name), group_summaries)
        assert proof['normal_write_offsets'] == list(range(-6, 0))
        group_proofs[entry] = proof
        save(name, entry, [0x4006, 0xBFFE], stack_reads(proof['visited']), proof)
    traversal_bytes = (REPORTS / 'PreviewTraversalStackReadsInspection.json').read_bytes()
    traversal = json.loads(traversal_bytes)
    assert traversal['passed'] and traversal['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert traversal['producer_sha256'] == sha256((Path(__file__).parent / 'InspectPreviewTraversalStackReads.py').read_bytes()).hexdigest()
    for name, digest in traversal['dependency_sha256'].items():
        assert Path(name).name == name and digest == sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
    face_summaries = {int(pc, 16): offsets for pc, offsets in traversal['explicit_callee_write_offset_contracts'].items()}
    summaries = {entry: matrix_walk(code, entry)['write_offsets_from_entry_SP'] for entry in (0xD54C, 0xEF5E)}
    summaries[0xD896] = group_proofs[0xD896]['normal_write_offsets']
    summaries[0xDF46] = ordinary_walk(code, 0xDF46)['write_offsets_from_entry_SP']
    for name, entry, depth in (('RenderPreviewInsideFaces', 0xDD4F, 14), ('RenderPreviewClippedFaces', 0xDBE9, 22)):
        proof = compose(code, entry, own(name), face_summaries)
        assert proof['normal_write_offsets'] == list(range(-depth, 0))
        summaries[entry] = proof['normal_write_offsets']
    queue = compose(code, 0xEEF1, own('RenderPreviewQueue'), summaries)
    assert queue['normal_write_offsets'] == list(range(-26, 0))
    child_first = {0xEF5E: 0x4002, 0xD54C: 0x4002, 0xD896: 0x4006,
                   0xDF46: 0x4002, 0xDD4F: 0x400E, 0xDBE9: 0x4016}
    assert len(queue['callee_contract_applications']) == 6
    for call in queue['callee_contract_applications']:
        shift = call['callee_entry_SP_offset']
        assert shift == -4 and 0x401A + shift >= child_first[call['target']]
        assert 0xBFFE + shift <= 0xBFFE
    save('RenderPreviewQueue', 0xEEF1, [0x401A, 0xBFFE], stack_reads(queue['visited']), queue)
    capture = saved_stack_prefix(code, 0xEC28)
    temporary = temporary_frame(code)
    save('BuildPreviewQueue_temporary', 0xEC28, [0x4004, 0xBFFE], {int(pc, 16) for pc in temporary['reads']}, temporary)
    assert code[0xEEEE]['operation'] == 'LD SP,#0000'
    leaf = compose(code, 0x6364, own('TogglePreviewFaceFill'), {})
    assert not leaf['normal_write_offsets']
    frame = compose(code, 0xE07F, own('RenderPreviewFrame'), {0xEC28: queue['normal_write_offsets'], 0x6364: []})
    assert frame['normal_write_offsets'] == list(range(-28, 0))
    assert code[0xE0B0]['operation'] == 'EI'
    save('RenderPreviewFrame', 0xE07F, [0x401C, 0xBFFE], stack_reads(frame['visited']), frame)
    assert reads == {0xD84D, 0xD85A, 0xD8AD, 0xD8BA, 0xDA13, 0xED7E, 0xED92,
        0xEDA3, 0xEDA4, 0xEF55, 0xEF59, 0xE0B4}
    dependencies = ('InspectPreviewFaceTraversalStack.py', 'InspectPreviewMatrixStackDomains.py',
        'InspectPreviewClipArithmeticStackDomains.py', 'InspectPreviewModelGroupStack.py', 'InspectPreviewFrameStack.py')
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        dependency_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest() for name in dependencies},
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(function_bytes).hexdigest(),
        original_disk_sha256=manifest['sha256'], traversal_report_sha256=sha256(traversal_bytes).hexdigest(),
        roots=roots, read_PCs=sorted(reads), conditional_absolute_read_bounds=[0x4000, 0xBFFF],
        generator_protocol=generator, saved_queue_stack_capture=capture, temporary_queue_frame=temporary,
        saved_normal_SP_operands_and_external_return_words_preserved_required=True,
        valid_projector_continuations_scale_1_to_6_and_C6_work_cursor_required=True,
        build_reaches_EEEE_and_all_callee_return_contracts_required=True,
        no_interfering_IRQ_including_after_original_EI_required=True,
        all_actual_caller_SP_values_termination_and_global_preconditions_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (REPORTS / 'PreviewRestoredStackReadsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('12 restored/ordinary stack read positions, six explicit root protocols.')
    return result


if __name__ == '__main__':
    inspect()
