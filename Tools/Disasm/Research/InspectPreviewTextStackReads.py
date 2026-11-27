"""Обычные стековые чтения текстовых входов с исходными маршрутами глифа.

Документация: ../../../Docs/PreviewRootSamples.md#стековые-чтения-текстовых-входов
"""
from hashlib import sha256
import json
from pathlib import Path

from InspectPreviewTextPrintStack import walk

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def inspect():
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    function_bytes = (REPORTS / 'Functions.json').read_bytes()
    functions = json.loads(function_bytes)
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocations = {row['slot']: row for row in manifest['entries']}
    names = {'CountPreviewTextRows': 24, 'PrintPreviewTextRows': 26, 'DrawPreviewPrices': 22}
    selected = [row for row in functions if row['region'] == 'D3D' and row['name'] in names]
    assert len(selected) == 3
    code = {}
    for group in json.loads(flow_bytes):
        for row in group['instructions']:
            include = group['name'] == 'Station' or (group['name'] == 'D3D' and
                any(owner['offset'] <= row['offset'] < owner['end_offset'] for owner in selected))
            if not include:
                continue
            assert row['address'] not in code
            raw = bytes.fromhex(row['hex'])
            start = allocations[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            code[row['address']] = row
    table_start = allocations[4]['offset'] + 0x3200
    table = disk[table_start:table_start + 512]
    assert len(table) == 512
    routes = {int.from_bytes(table[index:index + 2], 'little') for index in range(0, 512, 2)} - {0}
    assert len(routes) == 225 and routes <= set(code)
    assert code[0xBD4F]['operation'] == 'JP #BD08'
    reads, roots = set(), []
    for function in selected:
        proof = walk(code, function['address'], routes)
        depth = -min(proof['write_offsets_from_entry_SP'])
        assert depth == names[function['name']] and proof['exit_SP_offsets'] == [2]
        local = {pc for pc in proof['visited'] if pc >= 0xC000 and code[pc]['operation'].startswith(('POP ', 'RET'))}
        reads.update(local)
        roots.append(dict(name=function['name'], entry=function['address'], read_PCs=sorted(local),
            abstract_states=proof['abstract_states'], visited_instructions=len(proof['visited']),
            full_proof_sha256=sha256(json.dumps(proof, sort_keys=True).encode()).hexdigest(),
            read_bounds_relative_to_entry_SP=[-depth, 1], sufficient_entry_SP_interval=[0x4000 + depth, 0xBFFE]))
    assert reads == {0xE0DE, 0xE0E8, 0xE104, 0xE123, 0xE13B, 0xE169, 0xE170}
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        stack_walker_sha256=sha256((ROOT / 'Tools/Disasm/Research/InspectPreviewTextPrintStack.py').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(function_bytes).hexdigest(),
        original_disk_sha256=manifest['sha256'], route_table_slot=4, route_table_file_offset=0x3200,
        route_table_sha256=sha256(table).hexdigest(), route_targets=sorted(routes),
        read_PCs=sorted(reads), roots=roots, conditional_absolute_read_bounds=[0x4000, 0xBFFF],
        dry_and_pixel_glyph_paths_and_all_nonzero_original_routes_included=True,
        helper_bodies_interpreted_without_call_stubs=True,
        valid_glyph_and_LineEndCode_patches_preserved_text_and_stack_no_IRQ_required=True,
        all_actual_caller_SP_values_termination_and_global_preconditions_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (REPORTS / 'PreviewTextStackReadsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('7 D3D text stack read positions; depths 22, 24, 26; 225 glyph targets.')
    return result


if __name__ == '__main__':
    inspect()
