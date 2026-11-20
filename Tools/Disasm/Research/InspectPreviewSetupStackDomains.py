"""Стек SetupPreviewModel с реальными настройщиком границ и построителем таблиц.

Документация: ../../../Docs/PreviewSetup.md#символьный-стек-подготовки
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
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    keys = (('D3D', 'SetupPreviewModel'), ('D3D', 'ConfigurePreviewClip'), ('Station', 'BuildSpriteLineTable'))
    selected = [row for row in functions if (row['region'], row['name']) in keys]
    assert len(selected) == 3
    code, own = {}, {}
    for function in selected:
        own[function['name']] = set()
        for group in flow:
            if group['name'] != function['region']:
                continue
            for row in group['instructions']:
                if row['slot'] == function['slot'] and function['offset'] <= row['offset'] < function['end_offset']:
                    raw = bytes.fromhex(row['hex'])
                    start = entries[row['slot']]['offset'] + row['offset']
                    assert disk[start:start + len(raw)] == raw
                    assert row['address'] not in code
                    code[row['address']] = row
                    own[function['name']].add(row['address'])
    proof = walk(code, 0xE13C)
    assert set(code).issubset(proof['visited'])
    assert proof['write_offsets_from_entry_SP'] == list(range(-4, 0))
    assert proof['exit_SP_offsets'] == [2]
    covered = {row['PC'] for row in proof['write_sites']}
    assert covered == {0xE13C, 0xE13D, 0xE141}
    assert [code[pc]['operation'] for pc in sorted(covered)] == ['PUSH AF', 'CALL #E011', 'CALL #6322']
    assert all(not code[pc]['operation'].startswith(('PUSH', 'CALL', 'RST'))
               for name in ('ConfigurePreviewClip', 'BuildSpriteLineTable') for pc in own[name])
    # Входное начало построителя отличается от эффективного на его собственные байтовые отступы.
    start = 0x6322
    first_operations = []
    for _ in range(5):
        first_operations.append(code[start]['operation'])
        start += len(bytes.fromhex(code[start]['hex']))
    assert first_operations == ['LD A,E', 'ADD A,#08', 'LD E,A', 'LD A,D', 'ADD A,#10']
    for pc, operation in ((0xE13C, 'POP AF'), (0x6322, 'LD SP,#C000')):
        changed = dict(code)
        changed[pc] = dict(code[pc], operation=operation)
        try:
            walk(changed, 0xE13C)
        except AssertionError:
            pass
        else:
            raise AssertionError(('negative_control_not_rejected', pc, operation))
    parent_bytes = (reports / 'PreviewClassifierStackDomainsInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    assert parent['passed'] and parent['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    pending = set(parent['pending_stack_sites'])
    assert covered.issubset(pending)
    for stack in range(0x4004, 0xBFFF):
        assert 0x4000 <= stack - 4 and stack + 1 < 0xC000
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        stack_walker_source_sha256=sha256((Path(__file__).parent / 'InspectPreviewClipArithmeticStackDomains.py').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        original_instructions_checked=len(code), result=proof,
        all_root_and_helper_instructions_reached=True, helpers_fully_interpreted_not_stubbed=True,
        D3D_upper_bank_4_and_fixed_Station_helper_required=True,
        sufficient_fixed_RAM_entry_SP_interval=[0x4004, 0xBFFE], negative_controls_rejected=2,
        line_table_input_origin_insets=dict(x=8, y=16), origin_addition_modulo_256=True,
        rotation_fixture_input_origin=dict(x=88, y=80), rotation_fixture_effective_origin=dict(x=96, y=96),
        parent_coverage_report_sha256=sha256(parent_bytes).hexdigest(),
        newly_covered_stack_sites=sorted(covered), newly_covered_stack_site_count=3,
        covered_conditionally_in_combined_registry=parent['covered_conditionally_in_combined_registry'] + 3,
        pending_stack_sites=sorted(pending - covered), pending_local_domains=len(pending - covered),
        assumptions=['Вход с E13C, банк 4 и фиксированный станционный код доступны, исходные команды и цели',
                     'Стек не перекрывает код и читаемые данные, слова возврата сохранены',
                     'Входной S в достаточном интервале, IRQ/NMI и внешние писатели не вмешиваются'],
        actual_S_from_all_callers_or_full_frame_stack_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    assert result['covered_conditionally_in_combined_registry'] == 297 and result['pending_local_domains'] == 43
    (reports / 'PreviewSetupStackDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, newly_covered_stack_sites=3,
                         covered_conditionally=297, pending_local_domains=43)))


if __name__ == '__main__':
    inspect()
