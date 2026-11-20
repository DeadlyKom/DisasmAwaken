"""Композиция обычного стека обходов групп с сохранением SP генератором.

Документация: ../../../Docs/PreviewModelGroups.md#символьный-стек-обходов-групп
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckIntro import ROOT
from InspectPreviewFaceTraversalStack import compose

BRANCH = re.compile(r'(JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]{4})')


def generator_protocol(code, pcs):
    pending = [(0xD908, False, False, None)]
    seen, visited, exits, transfers = set(), set(), set(), set()
    while pending:
        pc, saved, working, hl = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        assert len(seen) < 10000
        if pc == 0x3FFF:
            assert saved and not working
            exits.add(2)
            continue
        assert pc in pcs
        row = code[pc]
        op = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        visited.add(pc)
        if op == 'LD (#DA11),SP':
            assert pc == 0xD908 and not working
            pending.append((following, True, working, None))
        elif op == 'LD SP,#C600':
            assert pc == 0xD90C and saved
            pending.append((following, saved, True, None))
        elif pc == 0xDA10:
            assert op == 'LD SP,#0000' and saved and working
            pending.append((following, saved, False, None))
        elif op == 'RET':
            assert pc == 0xDA13 and saved and not working
            pending.append((0x3FFF, saved, working, None))
        elif branch := BRANCH.fullmatch(op):
            mnemonic, condition, target = branch.groups()
            target = int(target, 16)
            if target == 0xDA14:
                assert working and saved and hl in pcs
                transfers.add(pc)
                # Статическая композиция с договором ProjectPreviewVertex, не CPU-заглушка.
                pending.append((hl, saved, working, None))
            else:
                pending.append((target, saved, working, hl))
            if condition or mnemonic == 'DJNZ':
                pending.append((following, saved, working, hl))
        elif match := re.fullmatch(r'LD HL,#([0-9A-F]{4})', op):
            pending.append((following, saved, working, int(match[1], 16)))
        else:
            assert 'SP' not in op or op == 'ADD HL,SP'
            assert not op.startswith(('PUSH', 'POP', 'CALL', 'RST', 'JP', 'JR', 'DJNZ', 'HALT'))
            pending.append((following, saved, working, None))
    assert visited == pcs and exits == {2}
    assert len(transfers) == 10
    return dict(abstract_states=len(seen), visited=sorted(visited), projector_transfer_sites=sorted(transfers),
        captured_normal_SP_at=0xD908, restore_operand=0xDA11,
        restore_instruction=0xDA10, normal_stack_writes=[], exit_SP_delta=2,
        required_projector_contract='return to input HL, work SP increases by five, saved normal SP is not overwritten')


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocation = next(row for row in manifest['entries'] if row['slot'] == 6)
    data = disk[allocation['offset']:allocation['offset'] + allocation['length']]
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {row['address']: row for group in flow if group['name'] == 'D3D' for row in group['instructions']}
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        assert data[row['offset']:row['offset'] + len(raw)] == raw
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    def own(name):
        function = next(row for row in functions if row['region'] == 'D3D' and row['name'] == name)
        return {pc for pc, row in code.items() if function['offset'] <= row['offset'] < function['end_offset']}
    inputs = {}
    def read(name):
        raw = (reports / (name + '.json')).read_bytes()
        value = json.loads(raw)
        assert value['passed']
        if 'control_flow_sha256' in value:
            assert value['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
        inputs[name + '.json'] = sha256(raw).hexdigest()
        return value
    prefix = read('PreviewVertexProductStackDomainsInspection')
    assert prefix['stop_before_generator'] == 0xD908
    assert all(row['exit_SP_offsets'] == [0] for row in prefix['functions'])
    perspective = read('PreviewPerspectiveWorkStackDomainsInspection')
    assert perspective['all_exit_SP_offsets'] == [5]
    assert perspective['single_vertex_domain_for_arbitrary_C6_cursor_inclusive'] == [0xC5FA, 0xC6FE]
    group_pcs = own('ProjectPreviewVertexGroup')
    protocol = generator_protocol(code, group_pcs)
    scale_pcs = own('ConfigurePreviewProjectionScale')
    scale_ops = [code[pc]['operation'] for pc in sorted(scale_pcs)]
    assert len(scale_ops) == 8 and scale_ops[-1] == 'RET'
    assert all('SP' not in op and not op.startswith(('PUSH', 'POP', 'CALL', 'RST', 'JP', 'JR', 'DJNZ')) for op in scale_ops)
    summaries = {0xDBD9: [], 0xD85E: [-2, -1], 0xD8BE: [-2, -1]}
    roots, covered = [], set()
    for name in ('ProjectPlanarModelGroups', 'ProjectPreviewModelGroups'):
        pcs = own(name)
        function = next(row for row in functions if row['region'] == 'D3D' and row['name'] == name)
        entry = function['address']
        assert min(pcs) == entry
        proof = compose(code, entry, pcs, summaries)
        assert proof['normal_write_offsets'] == list(range(-6, 0))
        covered.update(proof['own_stack_sites'])
        roots.append(dict(name=name, entry=entry, **proof))
    assert covered == {0xD846, 0xD856, 0xD857, 0xD8A6, 0xD8B6, 0xD8B7}
    for pc, op in ((0xD908, 'NOP'), (0xDA10, 'LD SP,#C000')):
        changed = dict(code)
        changed[pc] = dict(code[pc], operation=op)
        try:
            generator_protocol(changed, group_pcs)
        except AssertionError:
            pass
        else:
            raise AssertionError(('negative_control_not_rejected', pc, op))
    for stack in range(0x4006, 0xBFFF):
        assert 0x4000 <= stack - 6 and stack + 1 < 0xC000
    parent_bytes = (reports / 'PreviewFaceTraversalStackInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    assert parent['passed'] and parent['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    pending = set(parent['pending_stack_sites'])
    assert covered.issubset(pending)
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        composition_helper_sha256=sha256((Path(__file__).parent / 'InspectPreviewFaceTraversalStack.py').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        original_D3D_instructions_checked=len(code), reused_report_sha256=inputs,
        generator_saved_SP_protocol=protocol, scale_helper_instructions=sorted(scale_pcs), functions=roots,
        ordinary_write_offsets=list(range(-6, 0)), working_stack_domain=[0xC5FA, 0xC6FE],
        sufficient_fixed_RAM_entry_SP_interval=[0x4006, 0xBFFE], negative_controls_rejected=2,
        parent_coverage_report_sha256=sha256(parent_bytes).hexdigest(),
        newly_covered_stack_sites=sorted(covered), newly_covered_stack_site_count=6,
        covered_conditionally_in_combined_registry=parent['covered_conditionally_in_combined_registry'] + 6,
        pending_stack_sites=sorted(pending - covered), pending_local_domains=len(pending - covered),
        mode='static_contract_composition_not_CPU_stub_execution',
        assumptions=['Исходные команды и продолжения сохранены, банк 4 выбран',
                     'Договор проектора соблюдён, каждый рабочий p и последующие p+5*k остаются в странице C6',
                     'Подготовлены показатели масштаба 1..6 и корректные данные, слова стека и SavedSP не повреждаются',
                     'Входной S в достаточном интервале, стек отделён от данных, IRQ/NMI и внешние писатели не вмешиваются'],
        projector_input_preconditions_or_all_normal_S_provenance_proved_by_caller=False,
        full_frame_stack_or_global_angle_preservation_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    assert result['covered_conditionally_in_combined_registry'] == 319 and result['pending_local_domains'] == 21
    (reports / 'PreviewModelGroupStackInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, newly_covered_stack_sites=6,
                         covered_conditionally=319, pending_local_domains=21)))


if __name__ == '__main__':
    inspect()
