"""Обычный стек классификатора вершин и сборщика кодов грани.

Документация: ../../../Docs/PreviewFaceCodes.md#стек-сборщика-и-классификатора
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT
from InspectPreviewClipArithmeticStackDomains import walk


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
    names = ('ClassifyPreviewVertices', 'CollectPreviewFaceCodes')
    selected = [row for row in functions if row['region'] == 'D3D' and row['name'] in names]
    assert len(selected) == 2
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
    results, covered = [], set()
    for name in names:
        function = next(row for row in selected if row['name'] == name)
        proof = walk(code, function['address'])
        assert own[name].issubset(proof['visited'])
        assert proof['write_offsets_from_entry_SP'] == [-2, -1]
        assert proof['exit_SP_offsets'] == [2] and len(proof['write_sites']) == 1
        assert proof['write_sites'][0]['operation'] == 'PUSH HL'
        covered.update(row['PC'] for row in proof['write_sites'])
        results.append(dict(name=name, entry=function['address'], source=function['path'], **proof))
        pop = next(pc for pc in sorted(own[name]) if code[pc]['operation'] == 'POP HL')
        # RET не может использовать сохранённый HL, неизвестная подмена SP также отвергается.
        for pc, operation in ((pop, 'RET'), (function['address'], 'LD SP,#C000')):
            changed = dict(code)
            changed[pc] = dict(code[pc], operation=operation)
            try:
                walk(changed, function['address'])
            except AssertionError:
                pass
            else:
                raise AssertionError(('negative_control_not_rejected', name, pc, operation))
    assert covered == {0xDF46, 0xDDFF}
    parent_bytes = (reports / 'PreviewPolygonClipStackInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    assert parent['passed'] and parent['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    pending = set(parent['pending_stack_sites'])
    assert covered.issubset(pending)
    for stack in range(0x4002, 0xBFFF):
        assert 0x4000 <= stack - 2 and stack + 1 < 0xC000
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        stack_walker_source_sha256=sha256((Path(__file__).parent / 'InspectPreviewClipArithmeticStackDomains.py').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        original_instructions_checked=len(code), functions=results,
        all_local_instructions_reached=True, both_conditional_paths_followed=True,
        saved_HL_word_removed_before_every_return=True, loop_stack_shape_not_accumulating=True,
        sufficient_fixed_RAM_entry_SP_interval=[0x4002, 0xBFFE], negative_controls_rejected=4,
        parent_coverage_report_sha256=sha256(parent_bytes).hexdigest(),
        newly_covered_stack_sites=sorted(covered), newly_covered_stack_site_count=2,
        covered_conditionally_in_combined_registry=parent['covered_conditionally_in_combined_registry'] + 2,
        pending_stack_sites=sorted(pending - covered), pending_local_domains=len(pending - covered),
        assumptions=['Вход с начала процедуры, исходные команды и цели',
                     'Стек не перекрывает код и читаемые данные, слова возврата сохранены',
                     'Входной S в достаточном интервале, IRQ/NMI и внешние писатели не вмешиваются'],
        actual_S_from_all_callers_or_full_frame_stack_proved=False,
        numerical_counter_termination_or_geometry_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    assert result['covered_conditionally_in_combined_registry'] == 294 and result['pending_local_domains'] == 46
    (reports / 'PreviewClassifierStackDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, newly_covered_stack_sites=2,
                         covered_conditionally=294, pending_local_domains=46)))


if __name__ == '__main__':
    inspect()
