"""Стек подготовителей произведений до настоящей границы генератора группы.

Документация: ../../../Docs/PreviewVertexProducts.md#стек-до-входа-в-генератор
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT
from InspectPreviewMatrixStackDomains import walk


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
    roots = ('ProjectPlanarVertexGroup', 'PreparePreviewVertexProducts')
    helpers = tuple('LookupPreviewProduct' + suffix for suffix in 'BCD')
    selected = [row for row in functions if row['region'] == 'D3D' and row['name'] in roots + helpers]
    assert len(selected) == 5
    boundary = [row for row in functions if row['region'] == 'D3D' and row['name'] == 'ProjectPreviewVertexGroup']
    assert len(boundary) == 1 and boundary[0]['address'] == 0xD908
    stop = boundary[0]['address']
    code, own = {}, {}
    # Проверка полных тел двух подготовителей и трёх табличных помощников по оригинальному TRD.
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
    results, covered, helper_visited = [], set(), set()
    for name in roots:
        function = next(row for row in selected if row['name'] == name)
        proof = walk(code, function['address'], stop_before=stop)
        assert own[name].issubset(proof['visited'])
        assert proof['exit_SP_offsets'] == [0]
        helper_visited.update(set(proof['visited']) - own[name])
        covered.update(row['PC'] for row in proof['write_sites'])
        results.append(dict(name=name, entry=function['address'], source=function['path'], **proof))
        # Неизвестная запись и подмена SP должны отвергаться и в режиме остановки перед продолжением.
        for operation in ('PUSH HL', 'LD SP,#C000'):
            changed = dict(code)
            changed[function['address']] = dict(code[function['address']], operation=operation)
            try:
                walk(changed, function['address'], stop_before=stop)
            except AssertionError:
                pass
            else:
                raise AssertionError(('negative_control_not_rejected', name, operation))
    assert set().union(*(own[name] for name in helpers)).issubset(helper_visited)
    assert [len(proof['write_sites']) for proof in results] == [4, 9]
    assert len(covered) == 13
    parent_bytes = (reports / 'PreviewMatrixStackDomainsInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    assert parent['passed'] and parent['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    helper_bytes = (Path(__file__).parent / 'InspectPreviewMatrixStackDomains.py').read_bytes()
    assert parent['source_script_sha256'] == sha256(helper_bytes).hexdigest()
    pending = set(parent['pending_stack_sites'])
    assert covered.issubset(pending)
    first, last = 0x4002, 0xBFFE
    for stack in range(first, last + 1):
        assert 0x4000 <= stack - 2 <= stack - 1 < 0xC000 and stack + 1 < 0xC000
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        stack_walker_source_sha256=sha256(helper_bytes).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        original_instructions_checked=len(code), functions=results,
        all_root_and_helper_instructions_reached=True, helper_names=list(helpers),
        helpers_fully_interpreted_not_stubbed=True, stop_before_generator=stop,
        current_return_word_preserved_at_boundary=True, boundary_SP_equals_entry_SP=True,
        sufficient_fixed_RAM_entry_SP_interval=[first, last], negative_controls_rejected=4,
        newly_covered_stack_sites=sorted(covered), newly_covered_stack_site_count=13,
        parent_coverage_report_sha256=sha256(parent_bytes).hexdigest(),
        covered_conditionally_in_combined_registry=parent['covered_conditionally_in_combined_registry'] + 13,
        pending_stack_sites=sorted(pending - covered), pending_local_domains=len(pending - covered),
        assumptions=['Вход с начала подготовителя, исходные инструкции и цели, обычные RET помощников',
                     'Входной S в достаточном интервале, стек не перекрывает код и читаемые данные',
                     'IRQ/NMI и внешние писатели не повреждают слова возврата'],
        generator_or_projection_stack_after_boundary_proved=False,
        actual_S_from_all_callers_proved=False, full_frame_stack_or_global_angle_preservation_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    assert result['covered_conditionally_in_combined_registry'] == 89
    assert result['pending_local_domains'] == 251
    (reports / 'PreviewVertexProductStackDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, newly_covered_stack_sites=13,
                         covered_conditionally=89, pending_local_domains=251, stop_before=hex(stop))))


if __name__ == '__main__':
    inspect()
