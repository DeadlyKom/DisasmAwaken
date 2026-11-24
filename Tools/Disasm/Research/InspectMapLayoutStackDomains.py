"""Условная область стековых записей DrawMapScene относительно Layout.

Документация: ../../../Docs/SecondaryPointOrder.md#стек-сцены-относительно-layout
"""
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    inputs = {}

    def retained(name, producer):
        raw = (reports / name).read_bytes()
        value = json.loads(raw)
        assert value['passed'] and value['original_disk_sha256'] == manifest['sha256']
        assert value['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
        assert value['source_script_sha256'] == sha256((ROOT / 'Tools/Disasm/Research' / producer).read_bytes()).hexdigest()
        inputs[name] = sha256(raw).hexdigest()
        return value

    arc = retained('MapArcStackDomainInspection.json', 'InspectMapArcStackDomain.py')
    sector = retained('MapSectorStackDomainInspection.json', 'InspectMapSectorStackDomain.py')
    clip_bytes = (reports / 'MapClipDispatch.json').read_bytes()
    assert arc['clip_dispatch_report_sha256'] == sha256(clip_bytes).hexdigest()
    inputs['MapClipDispatch.json'] = sha256(clip_bytes).hexdigest()
    assert arc['sector_stack_report_sha256'] == inputs['MapSectorStackDomainInspection.json']
    composition = arc['full_DrawMapScene_stack_composition']
    assert composition['ordinary_stack_write_offsets'] == [-24, -1]
    assert composition['original_SP_saved_at'] == 0xC14C
    assert composition['restore_instruction'] == 0xC22D and composition['final_RET'] == 0xC230
    assert composition['final_SP_offset'] == 2
    assert composition['sector_stack_profile'] == sector['profiles'][0]
    assert sector['profiles'][0]['SP_interval'] == [0xF1FE, 0xF600]
    assert sector['profiles'][1]['SP_interval'] == [0xF200, 0xF600]
    # Расчёт всех входных SP, для которых широкая область обычных записей пересекает Layout.
    targets = {0x9970, 0xD970}
    forbidden = {sp for sp in range(65536)
                 if any(((sp + offset) & 65535) in targets for offset in range(-24, 0))}
    expected = set(range(0x9971, 0x9989)) | set(range(0xD971, 0xD989))
    assert forbidden == expected and len(forbidden) == 48
    # Проверка позиций изменения SP и исходных команд сохранения до заимствования стека.
    code = {row['address']: row for group in flow if group['name'] == 'Map' for row in group['instructions']}
    entries = {row['slot']: row for row in manifest['entries']}
    sp_sites = []
    for pc, row in sorted(code.items()):
        if row['operation'].startswith(('LD SP,', 'INC SP', 'DEC SP', 'EX (SP),')) or pc in (0xC14C, 0xC4E6):
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            sp_sites.append(dict(PC=pc, operation=row['operation']))
    assert code[0xC14C]['operation'] == 'LD (#C22E),SP'
    assert code[0xC4E6]['operation'] == 'LD (#C5B6),SP'
    assert code[0xC22D]['operation'] == code[0xC5B5]['operation'] == 'LD SP,#0000'
    # Проверка реальной станционной обёртки, её собственный код не меняет SP между вызовами.
    station = {row['address']: row for group in flow if group['name'] == 'Station' for row in group['instructions']}
    panel = {pc: row for pc, row in station.items() if 0x6D58 <= pc < 0x6DA8}
    assert panel[0x6D98]['operation'] == 'CALL #C000'
    assert panel[0x6D6F]['operation'] == 'LD A,#11'
    assert panel[0x6D71]['operation'] == panel[0x6D9D]['operation'] == 'CALL #6396'
    assert panel[0x6D9B]['operation'] == 'LD A,#10'
    assert panel[0x6DA7]['operation'] == 'RET'
    calls = []
    for pc, row in sorted(panel.items()):
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        operation = row['operation']
        assert not operation.startswith(('PUSH ', 'POP ', 'LD SP,', 'INC SP', 'DEC SP', 'EX (SP),', 'RST '))
        if operation.startswith('CALL '):
            calls.append(dict(PC=pc, operation=operation))
    assert [row['PC'] for row in calls] == [0x6D5B, 0x6D71, 0x6D77, 0x6D7D, 0x6D92, 0x6D98, 0x6D9D]
    # Проверка сбалансированных временных слов селектора банка, они не изменяют SP вызывающего.
    selector_expected = ['PUSH BC', 'LD C,A', 'LD A,(#6306)', 'AND #F8', 'OR C', 'POP BC',
        'PUSH BC', 'LD (#6306),A', 'LD BC,#7FFD', 'OUT (C),A', 'POP BC', 'RET']
    pc = 0x6396
    for operation in selector_expected:
        row = station[pc]
        assert row['operation'] == operation
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        pc += len(raw)
    # Расчёт области сцены относительно входа обёртки, CALL добавляет ещё одно слово.
    panel_scene_forbidden = {sp for sp in range(65536)
        if any(((sp + offset) & 65535) in targets for offset in range(-26, 0))}
    assert panel_scene_forbidden == set(range(0x9971, 0x998B)) | set(range(0xD971, 0xD98B))
    assert len(panel_scene_forbidden) == 52
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        input_report_sha256=inputs, target_CPU_addresses=sorted(targets), physical_target_bank=2,
        ordinary_scene_stack_write_offsets=[-24, -1], input_SP_values_checked=65536,
        potentially_overlapping_input_SP_intervals=[[0x9971, 0x9988], [0xD971, 0xD988]],
        potentially_overlapping_input_SP_count=len(forbidden),
        intervals_are_conservative_not_reachability_witnesses=True,
        Map_SP_mutation_and_save_sites=sp_sites,
        sector_borrowed_SP_intervals=[profile['SP_interval'] for profile in sector['profiles']],
        sector_passes_no_software_stack_writes_under_retained_conditions=True,
        panel_scene_call_frame=dict(panel_entry=0x6D58, scene_CALL=0x6D98,
            scene_entry_SP_offset=-2, scene_and_CALL_write_offsets=[-26, -1],
            panel_own_SP_mutations=False, preceding_calls=calls,
            forbidden_panel_SP_intervals=[[0x9971, 0x998A], [0xD971, 0xD98A]],
            potentially_overlapping_panel_SP_count=52,
            helper_normal_return_and_SP_restoration_required=True,
            other_panel_helper_stack_depths_not_in_this_interval=True,
            actual_panel_entry_SP_or_all_game_callers_proved=False),
        assumptions=['Retained scene/sector stack proof contracts hold, return and fabricated clip words remain intact',
                     'Incoming scene SP is outside both conservative forbidden intervals',
                     'C22E and C5B6 restoration operands and RasterStack are not overwritten externally',
                     'Original clip table words and opcode layout remain intact, HALT wakeup preserves context',
                     'IRQ/NMI stack writes and arbitrary alternative entries are excluded'],
        retained_symbolic_walk_reexecuted=False, actual_caller_SP_proved=False,
        all_Map_stack_roots_or_other_phases_exhausted=False,
        all_Layout_writers_proved=False, high_bits_6_7_purpose_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/MapLayoutStackDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Map Layout: all 65536 incoming scene SP values checked, 48 conservative overlaps')
