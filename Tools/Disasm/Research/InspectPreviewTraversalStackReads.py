"""Стековые чтения заливки и проходов граней с явными договорами помощников.

Документация: ../../../Docs/PreviewRootSamples.md#стековые-чтения-проходов-граней
"""
from hashlib import sha256
import json
from pathlib import Path

from InspectPreviewFaceTraversalStack import fill_protocol, raster_protocol, compose
from InspectPreviewFaceStackDomain import walk as face_walk
from InspectPreviewClipArithmeticStackDomains import walk as ordinary_walk
from InspectPreviewPolygonClipStack import walk as polygon_walk
from InspectPreviewClipCaseStackDomains import walk as case_walk, SIDES
from InspectPreviewClipDispatcherStack import prefix
from InspectPreviewFillStackDomain import walk as borrowed_walk

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def inspect():
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    function_bytes = (REPORTS / 'Functions.json').read_bytes()
    functions = json.loads(function_bytes)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocation = next(row for row in manifest['entries'] if row['slot'] == 6)
    data = disk[allocation['offset']:allocation['offset'] + allocation['length']]
    code = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'D3D'
            for row in group['instructions']}
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        assert data[row['offset']:row['offset'] + len(raw)] == raw

    def own(name):
        function = next(row for row in functions if row['region'] == 'D3D' and row['name'] == name)
        return {pc for pc, row in code.items() if function['offset'] <= row['offset'] < function['end_offset']}

    def read_pcs(pcs):
        return {pc for pc in pcs if code[pc]['operation'].startswith(('POP ', 'RET'))}

    targets = sorted({data[0xC00 + 16 * first + second] + 256 * data[0xD00 + 16 * first + second]
                      for first in SIDES for second in SIDES})
    assert len(targets) == 71
    polygon = polygon_walk(code, targets, own('ClipPreviewPolygon'))
    assert polygon['write_offsets_from_entry_SP'] == list(range(-14, 0))
    dispatcher = prefix({pc: row for pc, row in code.items() if 0xEAB6 <= pc < 0xEB10})
    case_writes = set()
    for entry in targets:
        proof = case_walk(code, entry, {0xE85D, 0xE85E, 0xE85F, 0xEB0B, 0xEB0C})
        case_writes.update(proof['write_offsets_from_handler_SP'])
    dispatcher_writes = set(dispatcher['write_offsets_from_dispatcher_SP']) | {
        dispatcher['handler_SP_offset'] + offset for offset in case_writes}
    assert dispatcher_writes == set(range(-14, 0))
    fill = fill_protocol(code)
    borrowed = borrowed_walk(code)
    assert borrowed['write_addresses'] == list(range(0xFFDA, 0xFFE0))
    raster = raster_protocol(code, own('RasterizePreviewEdge'))
    face = face_walk(code)
    collect = ordinary_walk(code, 0xDDFD)
    summaries = {0xDFA6: face['write_offsets_from_entry_SP'],
        0xDDFD: collect['write_offsets_from_entry_SP'], 0xE171: polygon['write_offsets_from_entry_SP'],
        0xEAB6: sorted(dispatcher_writes), 0xD41B: fill['ordinary_offsets'], 0xDE1C: []}
    reads, roots = set(), []

    def save(name, entry, depth, local, proof):
        reads.update(local)
        roots.append(dict(name=name, entry=entry, read_PCs=sorted(local),
            read_bounds_relative_to_entry_SP=[-depth, 1], sufficient_entry_SP_interval=[0x4000 + depth, 0xBFFE],
            full_protocol_sha256=sha256(json.dumps(proof, sort_keys=True).encode()).hexdigest()))

    save('FillPreviewPolygon', 0xD41B, 2, read_pcs(fill['visited']), fill)
    save('ClipPreviewPolygon', 0xE171, 14, read_pcs(own('ClipPreviewPolygon')), polygon)
    for name, entry, depth in (('RenderPreviewInsideFaces', 0xDD4F, 14),
                               ('RenderPreviewClippedFaces', 0xDBE9, 22)):
        proof = compose(code, entry, own(name), summaries)
        assert proof['normal_write_offsets'] == list(range(-depth, 0))
        save(name, entry, depth, read_pcs(proof['visited']), proof)
    assert reads == {0xD280, 0xD281, 0xE1AD, 0xE1E2, 0xE1E5,
        0xDD51, 0xDDF6, 0xDDF7, 0xDBEB, 0xDD02, 0xDD03, 0xDD32}
    dependencies = ('InspectPreviewFaceTraversalStack.py', 'InspectPreviewFaceStackDomain.py',
        'InspectPreviewClipArithmeticStackDomains.py', 'InspectPreviewPolygonClipStack.py',
        'InspectPreviewClipCaseStackDomains.py', 'InspectPreviewClipDispatcherStack.py',
        'InspectPreviewFillStackDomain.py')
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        dependency_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest() for name in dependencies},
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(function_bytes).hexdigest(),
        original_disk_sha256=manifest['sha256'], roots=roots, read_PCs=sorted(reads),
        conditional_absolute_read_bounds=[0x4000, 0xBFFF], valid_table_side_codes=list(SIDES),
        table_targets=targets, explicit_callee_write_offset_contracts={f'{pc:04X}': offsets for pc, offsets in summaries.items()},
        fill_saved_stack_protocol=fill, borrowed_stack_protocol=borrowed, raster_stack_protocol=raster,
        original_code_valid_indirect_targets_and_callee_return_contracts_required=True,
        no_alias_corruption_of_saved_SP_code_frames_and_no_IRQ_required=True,
        all_actual_caller_SP_values_termination_and_global_preconditions_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (REPORTS / 'PreviewTraversalStackReadsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('12 traversal stack read positions, four root protocols, all helper contracts explicit.')
    return result


if __name__ == '__main__':
    inspect()
