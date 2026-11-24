"""Базы одиннадцати IX-записей кадрового обхода эффектов.

Документация: ../../../Docs/ActionWideVectorState.md#база-ix-кадрового-обхода-эффектов
"""
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'Action'
            for row in group['instructions']}
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = {row['name']: row for row in json.loads(functions_bytes) if row['region'] == 'Action'}
    census_bytes = (reports / 'WideTargetIndexedStoresInspection.json').read_bytes()
    census = json.loads(census_bytes)
    pool_bytes = (reports / 'WideTargetControlBasesInspection.json').read_bytes()
    pool = json.loads(pool_bytes)
    for report, producer in ((census, 'InspectWideTargetIndexedStores.py'),
                             (pool, 'InspectWideTargetControlBases.py')):
        assert report['passed'] and report['original_disk_sha256'] == manifest['sha256']
        assert report['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
        assert report['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research' / producer).read_bytes()).hexdigest()
    assert pool['indexed_census_sha256'] == sha256(census_bytes).hexdigest()
    assert pool['symbols_sha256'] == sha256((reports / 'Symbols.json').read_bytes()).hexdigest()
    assert pool['effect_terminal_address'] == 0xA82C and pool['original_effect_terminal_value'] == 255
    checked = []

    def body(name):
        owner = functions[name]
        pc = owner['address']
        stop = pc + owner['end_offset'] - owner['offset']
        result = []
        while pc < stop:
            row = code[pc]
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked.append(pc)
            result.append(row)
            pc += len(raw)
        assert pc == stop
        return result

    walk = body('UpdateVisualEffects')
    resume = body('ResumeVisualEffect')
    selector = body('SelectMemoryPage')
    compute = body('ComputePatchedVector')
    # Проверка начальной базы, шага и отказа по отрицательному State до первой записи.
    assert [row['operation'] for row in walk if 0x6D48 <= row['address'] < 0x6D58] == [
        'LD IX,#A783', 'LD DE,#0012', 'ADD IX,DE', 'LD A,(IX+#07)',
        'AND A', 'RET M', 'JR Z,#6D4F']
    assert [row['operation'] for row in walk if row['operation'].startswith(
        ('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'POP IX', 'EX (SP),IX'))] == [
        'LD IX,#A783', 'ADD IX,DE']
    assert not any(row['operation'].startswith(('CALL ', 'RST ')) for row in walk)
    assert [row['operation'] for row in walk[-3:]] == ['LD (#6DD2),SP', 'LD IY,#6DD1', 'JP #AF43']
    # Проверка восстановления IX вычислителем и сохранения слота вокруг растеризатора.
    assert compute[-2]['operation'] == 'LD IX,#0000' and compute[-1]['operation'] == 'JP (IY)'
    assert compute[0]['operation'] == f'LD (#{compute[-2]["address"] + 2:04X}),IX'
    assert resume[0]['operation'] == 'LD SP,#0000'
    raster_call = next(index for index, row in enumerate(resume) if row['operation'] == 'CALL #FA3A')
    assert [row['operation'] for row in resume[raster_call - 1:raster_call + 2]] == [
        'PUSH IX', 'CALL #FA3A', 'POP IX']
    assert [row['operation'] for row in resume if 'IX' in row['operation'] and
            not row['operation'].startswith(('LD A,(IX', 'LD L,(IX', 'LD H,(IX', 'LD E,(IX', 'LD D,(IX'))] == ['PUSH IX', 'POP IX']
    assert [row['operation'] for row in resume if row['operation'].startswith('CALL ')] == [
        'CALL #AB1B', 'CALL #FA3A', 'CALL #AB1B']
    assert [row['operation'] for row in resume if row['operation'].startswith(('JP ', 'JR '))] == [
        'JP PE,#6D4C', 'JP NZ,#6D4C', 'JP Z,#6D4C', 'JP #6D4C']
    assert not any('IX' in row['operation'] or row['operation'].startswith(('CALL ', 'RST ')) for row in selector)
    sites = [row for row in census['sites'] if row['source'] == functions['UpdateVisualEffects']['path']]
    assert len(sites) == 11 and all(row['index_register'] == 'IX' for row in sites)
    assert {row['signed_displacement'] for row in sites} == set(range(6)) | {7, 8, 9, 12}
    # Расчёт всех восьми слотов до сохранного отрицательного ограничителя.
    targets = set(census['fixed_and_upper_alias_targets'])
    profiles = []
    for first_negative in range(9):
        addresses = {0xA795 + index * 18 + row['signed_displacement']
                     for index in range(first_negative) for row in sites}
        assert not targets.intersection(addresses)
        profiles.append(dict(first_negative_slot=first_negative,
            possible_destination_bytes=sorted(addresses)))
    assert 0xA783 + 9 * 18 + 7 == 0xA82C
    assert profiles[-1]['possible_destination_bytes'][0] == 0xA795
    assert profiles[-1]['possible_destination_bytes'][-1] == 0xA81F
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(), indexed_census_sha256=sha256(census_bytes).hexdigest(),
        effect_pool_report_sha256=sha256(pool_bytes).hexdigest(), checked_original_instructions=len(checked),
        qualified_sites=sites, count=11, initial_IX=0xA783, stride=18,
        full_conditional_destination_interval=[0xA795, 0xA81F], terminal_State=0xA82C,
        early_negative_profiles=profiles,
        assumptions=['Normal public UpdateVisualEffects entry, original Action bank 0 code',
                     'Terminal State A82C remains negative, an earlier negative State may terminate the walk',
                     'ComputePatchedVector honors its existing IX restoration and IY continuation contract',
                     'ResumeVisualEffect stack restore, rasterizer normal return, and SelectMemoryPage contracts hold',
                     'SavedIX, saved SP and CPU return frames remain intact, no IRQ/reentrancy corruption'],
        child_contracts_reproved_for_all_inputs=False, marker_preserved_over_all_game_paths_proved=False,
        all_other_IX_bases_or_global_WideTargetIndex_domain_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/WideTargetEffectIXBasesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('WideTargetIndex: 11 effect-walk IX stores disjoint under original terminal and child return contracts')
