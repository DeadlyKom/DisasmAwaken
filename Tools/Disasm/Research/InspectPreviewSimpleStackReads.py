"""Обычные кадры матриц, классификатора, сборщика кодов и подготовки модели.

Документация: ../../../Docs/PreviewRootSamples.md#обычные-кадры-матриц-и-подготовки
"""
from hashlib import sha256
import json
from pathlib import Path

from InspectPreviewMatrixStackDomains import walk as matrix_walk
from InspectPreviewClipArithmeticStackDomains import walk as data_walk
from InspectPreviewFaceTraversalStack import raster_protocol
from InspectPreviewMatrixStackDomains import BRANCH

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def leaf_walk(code, entry, own):
    pending, visited, returns = [entry], set(), set()
    while pending:
        pc = pending.pop()
        if pc in visited:
            continue
        assert pc in own
        visited.add(pc)
        row = code[pc]
        op = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        if op == 'RET' or op.startswith('RET '):
            returns.add(pc)
            if op != 'RET':
                pending.append(following)
        elif branch := BRANCH.fullmatch(op):
            kind, condition, target = branch.groups()
            assert kind != 'CALL'
            pending.append(int(target, 16))
            if condition or kind == 'DJNZ':
                pending.append(following)
        else:
            assert 'SP' not in op
            assert not op.startswith(('PUSH', 'POP', 'RST', 'CALL', 'JP', 'JR', 'DJNZ', 'HALT', 'RETI', 'RETN'))
            pending.append(following)
    assert visited == own and returns
    return dict(visited=sorted(visited), RET_sites=sorted(returns), own_stack_writes=[], exit_SP_delta=2)


def inspect():
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    function_bytes = (REPORTS / 'Functions.json').read_bytes()
    functions = json.loads(function_bytes)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocations = {row['slot']: row for row in manifest['entries']}
    line_builder = next(row for row in functions if row['region'] == 'Station' and row['name'] == 'BuildSpriteLineTable')
    code = {}
    for region in json.loads(flow_bytes):
        for row in region['instructions']:
            selected = region['name'] == 'D3D' or (region['name'] == 'Station'
                and line_builder['offset'] <= row['offset'] < line_builder['end_offset']
                and row['slot'] == line_builder['slot'])
            if not selected:
                continue
            assert row['address'] not in code
            raw = bytes.fromhex(row['hex'])
            start = allocations[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            code[row['address']] = row
    roots = ('ComposePreviewMatrix', 'BuildPreviewModelMatrix', 'ClassifyPreviewVertices',
             'CollectPreviewFaceCodes', 'SetupPreviewModel')
    reads, outside, results = set(), set(), []
    for name in roots:
        function = next(row for row in functions if row['region'] == 'D3D' and row['name'] == name)
        proof = (matrix_walk if name in roots[:2] else data_walk)(code, function['address'])
        assert proof['exit_SP_offsets'] == [2]
        depth = -min(proof['write_offsets_from_entry_SP'])
        assert depth == (4 if name == 'SetupPreviewModel' else 2)
        all_reads = {pc for pc in proof['visited'] if code[pc]['operation'].startswith(('POP ', 'RET'))}
        local = {pc for pc in all_reads if pc >= 0xC000}
        reads.update(local)
        outside.update(all_reads - local)
        results.append(dict(name=name, entry=function['address'], read_PCs=sorted(local),
            external_read_PCs=sorted(all_reads - local), read_bounds_relative_to_entry_SP=[-depth, 1],
            sufficient_entry_SP_interval=[0x4000 + depth, 0xBFFE], proof=proof))
    assert len(reads) == 23
    leaf_results = []
    for name in ('RasterizePreviewEdge', 'AdjustPreviewThird', 'ConfigurePreviewProjectionScale'):
        function = next(row for row in functions if row['region'] == 'D3D' and row['name'] == name)
        own = {pc for pc, row in code.items() if row['slot'] == function['slot']
               and function['offset'] <= row['offset'] < function['end_offset']}
        proof = (raster_protocol(code, own) if name == 'RasterizePreviewEdge'
                 else leaf_walk(code, function['address'], own))
        local = set(proof['RET_sites'])
        reads.update(local)
        leaf_results.append(dict(name=name, entry=function['address'], read_PCs=sorted(local),
            read_bounds_relative_to_entry_SP=[0, 1], sufficient_entry_SP_interval=[0x4000, 0xBFFE], proof=proof))
    assert len(reads) == 36
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(function_bytes).hexdigest(),
        original_disk_sha256=manifest['sha256'],
        dependency_sha256={name: sha256((ROOT / 'Tools/Disasm/Research' / name).read_bytes()).hexdigest()
            for name in ('InspectPreviewMatrixStackDomains.py', 'InspectPreviewClipArithmeticStackDomains.py',
                         'InspectPreviewFaceTraversalStack.py')},
        read_PCs=sorted(reads), external_Station_read_PCs=sorted(outside), roots=results, leaf_roots=leaf_results,
        conditional_absolute_read_bounds=[0x4000, 0xBFFF], all_helpers_interpreted_without_call_stubs=True,
        prepared_external_return_original_code_no_stack_alias_corruption_and_no_IRQ_required=True,
        all_actual_caller_SP_values_or_global_preconditions_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (REPORTS / 'PreviewSimpleStackReadsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('36 D3D stack read positions, five framed roots and three leaves.')
    return result


if __name__ == '__main__':
    inspect()
