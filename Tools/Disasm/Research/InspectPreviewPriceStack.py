"""Стек заголовка и двух режимов списка цен, с полным графом исходных глифов.

Документация: ../../../Docs/PreviewPrices.md#стек-рисования-цен
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT
from InspectPreviewTextPrintStack import walk


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocations = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    function = next(row for row in functions if row['region'] == 'D3D' and row['name'] == 'DrawPreviewPrices')
    code = {row['address']: row for group in json.loads(flow_bytes) for row in group['instructions']
            if group['name'] == 'Station' or (group['name'] == 'D3D' and function['offset'] <= row['offset'] < function['end_offset'])}
    parent_bytes = (reports / 'PreviewTextPrintStackInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    assert parent['passed'] and parent['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert parent['source_script_sha256'] == sha256((Path(__file__).parent / 'InspectPreviewTextPrintStack.py').read_bytes()).hexdigest()
    # Проверка физических маршрутов глифа перед повторным использованием их множества целей.
    base = allocations[4]['offset'] + parent['route_table_file_offset']
    table = disk[base:base + 512]
    assert sha256(table).hexdigest() == parent['route_table_sha256']
    routes = {int.from_bytes(table[index:index + 2], 'little') for index in range(0, 512, 2)} - {0}
    assert sorted(routes) == parent['route_targets']
    proof = walk(code, function['address'], routes)
    assert proof['write_offsets_from_entry_SP'] == list(range(-22, 0))
    assert proof['exit_SP_offsets'] == [2]
    for pc in proof['visited']:
        row = code[pc]
        raw = bytes.fromhex(row['hex'])
        start = allocations[row['slot']]['offset'] + row['offset']
        assert disk[start:start + len(raw)] == raw
    own = {pc for pc, row in code.items() if row['slot'] == function['slot']
           and function['offset'] <= row['offset'] < function['end_offset']}
    assert own.issubset(proof['visited'])
    covered = {row['PC'] for row in proof['write_sites'] if row['PC'] in own}
    assert covered == {0xE0C5, 0xE0C6, 0xE0D5, 0xE0EC, 0xE0FC, 0xE109, 0xE114}
    assert code[0xBD4F]['operation'] == 'JP #BD08'
    first, last = 0x4016, 0xBFFE
    for stack in range(first, last + 1):
        assert 0x4000 <= stack - 22 and stack + 1 < 0xC000
    # Проверка отказа при неизвестном SP и потере сохранённого режима H.
    for pc, op in ((function['address'], 'LD SP,#C000'), (0xE0C5, 'NOP')):
        changed = dict(code)
        changed[pc] = dict(code[pc], operation=op)
        try:
            walk(changed, function['address'], routes)
        except AssertionError:
            pass
        else:
            raise AssertionError(('negative_control_not_rejected', pc))
    pending = set(parent['pending_stack_sites'])
    assert covered == pending
    inventory_bytes = (reports / 'PreviewStackWriterCoverageInspection.json').read_bytes()
    inventory = json.loads(inventory_bytes)
    # Проверка старого инвентаря через точную дельту двух RET, его область D3D не изменялась.
    from StationLegacyReturnPublication import inspect_delta
    publication = inspect_delta()
    assert inventory['passed'] and inventory['control_flow_sha256'] in {
        sha256(flow_bytes).hexdigest(), publication['previous_control_flow_sha256']}
    assert inventory['potential_stack_write_sites'] == 340
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        legacy_return_publication=publication,
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        stack_helper_sha256=sha256((Path(__file__).parent / 'InspectPreviewTextPrintStack.py').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        original_instructions_physically_checked=len(proof['visited']), result=proof,
        all_own_instructions_reached=True, sufficient_fixed_RAM_entry_SP_interval=[first, last],
        negative_controls_rejected=2, parent_coverage_report_sha256=sha256(parent_bytes).hexdigest(),
        initial_inventory_sha256=sha256(inventory_bytes).hexdigest(),
        newly_covered_stack_sites=sorted(covered), newly_covered_stack_site_count=7,
        covered_conditionally_in_combined_registry=parent['covered_conditionally_in_combined_registry'] + 7,
        pending_stack_sites=[], pending_local_domains=0,
        assumptions=['Соблюдены договоры исходных текстов, настроек окна и глифа, LineEndCode содержит исходный JP',
            'Таблицы глифа сохранны, Dispatch получает допустимые ненулевые цели исходной таблицы',
            'Код, данные и активные стековые слова не повреждаются пиксельными и прочими записями',
            'IRQ/NMI, повторный вход и внешние писатели не вмешиваются'],
        global_stack_safety_proved=False, entry_SP_from_callers_proved=False,
        angle_preservation_by_all_stack_writes_proved=False, termination_proved=False,
        whole_project_semantics_complete=False, CPU_execution=False,
        assembly_executed=False, native_execution=False)
    assert result['covered_conditionally_in_combined_registry'] == 340
    (reports / 'PreviewPriceStackInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, ordinary_depth=22, instructions=len(proof['visited']),
                         covered_conditionally=340, pending_local_domains=0)))


if __name__ == '__main__':
    inspect()
