"""Композиция обычного стека RenderPreviewQueue с шестью договорами помощников.

Документация: ../../../Docs/PreviewQueueRender.md#символьный-стек-очереди
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT
from InspectPreviewFaceTraversalStack import compose


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocation = next(row for row in manifest['entries'] if row['slot'] == 6)
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    function = next(row for row in functions if row['region'] == 'D3D' and row['name'] == 'RenderPreviewQueue')
    code = {}
    for group in flow:
        if group['name'] != 'D3D':
            continue
        for row in group['instructions']:
            if function['offset'] <= row['offset'] < function['end_offset']:
                raw = bytes.fromhex(row['hex'])
                start = allocation['offset'] + row['offset']
                assert disk[start:start + len(raw)] == raw
                code[row['address']] = row
    inputs = {}
    def read(name):
        raw = (reports / (name + '.json')).read_bytes()
        value = json.loads(raw)
        assert value['passed'] and value['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
        inputs[name + '.json'] = sha256(raw).hexdigest()
        return value
    matrix = read('PreviewMatrixStackDomainsInspection')
    groups = read('PreviewModelGroupStackInspection')
    classifier = read('PreviewClassifierStackDomainsInspection')
    faces = read('PreviewFaceTraversalStackInspection')
    summaries, intervals = {}, {}
    for row in matrix['functions']:
        summaries[row['entry']] = row['write_offsets_from_entry_SP']
        intervals[row['entry']] = matrix['sufficient_fixed_RAM_entry_SP_interval']
    model = next(row for row in groups['functions'] if row['name'] == 'ProjectPreviewModelGroups')
    summaries[model['entry']] = model['normal_write_offsets']
    intervals[model['entry']] = groups['sufficient_fixed_RAM_entry_SP_interval']
    classify = next(row for row in classifier['functions'] if row['name'] == 'ClassifyPreviewVertices')
    summaries[classify['entry']] = classify['write_offsets_from_entry_SP']
    intervals[classify['entry']] = classifier['sufficient_fixed_RAM_entry_SP_interval']
    for row in faces['functions']:
        summaries[row['entry']] = row['normal_write_offsets']
        intervals[row['entry']] = row['sufficient_entry_SP_interval']
    assert set(summaries) == {0xEF5E, 0xD54C, 0xD896, 0xDF46, 0xDD4F, 0xDBE9}
    proof = compose(code, function['address'], set(code), summaries)
    assert proof['normal_write_offsets'] == list(range(-26, 0))
    assert len(proof['callee_contract_applications']) == 6
    assert all(row['callee_entry_SP_offset'] == -4 for row in proof['callee_contract_applications'])
    covered = set(proof['own_stack_sites'])
    assert covered == {0xEEF9, 0xEF33, 0xEF36, 0xEF39, 0xEF3C, 0xEF4C, 0xEF52}
    first, last = 0x401A, 0xBFFE
    # Условия каждого дочернего S проверяются после сдвига на сохранённый Next и слово CALL.
    for stack in range(first, last + 1):
        assert 0x4000 <= stack - 26 and stack + 1 < 0xC000
        for call in proof['callee_contract_applications']:
            child_sp = stack + call['callee_entry_SP_offset']
            low, high = intervals[call['target']]
            assert low <= child_sp <= high
    for pc, operation in ((function['address'], 'LD SP,#C000'), (0xEEF9, 'POP HL')):
        changed = dict(code)
        changed[pc] = dict(code[pc], operation=operation)
        try:
            compose(changed, function['address'], set(code), summaries)
        except AssertionError:
            pass
        else:
            raise AssertionError(('negative_control_not_rejected', pc, operation))
    parent_bytes = (reports / 'PreviewModelGroupStackInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    pending = set(parent['pending_stack_sites'])
    assert covered.issubset(pending)
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        composition_helper_sha256=sha256((Path(__file__).parent / 'InspectPreviewFaceTraversalStack.py').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        original_local_instructions_checked=len(code), result=proof, reused_report_sha256=inputs,
        all_local_instructions_reached=True, per_node_stack_shape_fixed=True,
        sufficient_fixed_RAM_entry_SP_interval=[first, last], child_sufficient_intervals=intervals,
        working_projection_stack_domain=groups['working_stack_domain'],
        borrowed_fill_stack_addresses=faces['borrowed_absolute_write_addresses'],
        negative_controls_rejected=2, parent_coverage_report_sha256=sha256(parent_bytes).hexdigest(),
        newly_covered_stack_sites=sorted(covered), newly_covered_stack_site_count=7,
        covered_conditionally_in_combined_registry=parent['covered_conditionally_in_combined_registry'] + 7,
        pending_stack_sites=sorted(pending - covered), pending_local_domains=len(pending - covered),
        mode='static_call_contract_composition_not_CPU_stub_execution',
        assumptions=['Все локальные договоры шести помощников соблюдены, допустимые модели и рабочие курсоры подготовлены',
                     'Исходные команды, таблицы, узлы Next и слова стека сохраняются',
                     'Пиксельные и прочие записи не повреждают стек, сохранённые SP и рабочие данные',
                     'Входной S в достаточном интервале, IRQ/NMI и внешние писатели не вмешиваются'],
        cyclic_queue_termination_proved=False, callee_preconditions_proved_by_caller=False,
        actual_S_from_frame_and_global_stack_safety_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    assert result['covered_conditionally_in_combined_registry'] == 326 and result['pending_local_domains'] == 14
    (reports / 'PreviewQueueRenderStackInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, ordinary_depth=26, newly_covered_stack_sites=7,
                         covered_conditionally=326, pending_local_domains=14)))


if __name__ == '__main__':
    inspect()
