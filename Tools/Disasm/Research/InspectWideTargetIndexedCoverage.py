"""Покрытие исходных индексных записей условными доказательствами баз.

Документация: ../../../Docs/ActionWideVectorState.md#воспроизводимая-сверка-покрытия-индексных-записей
"""
from collections import Counter
from hashlib import sha256
import inspect as python_inspect
import json
from pathlib import Path

from InspectInterfaceFlagAccessors import memory_store_kind

ROOT = Path(__file__).resolve().parents[3]
STEMS = ('Control', 'Voxel', 'Motion', 'Child', 'SpawnIX', 'EffectIX',
         'ObjectLoopIX', 'SweepIX', 'ClassIX', 'PhaseTransitionIX',
         'RenderQueueIX', 'MissileIX', 'RemainingRecordIX')


def position(row):
    return row['phase'], row['index_register'], row['PC']


def collect_sites(value, census, result):
    """Сбор позиций, а не числовых итогов, в том числе вложенных доказательств."""
    if isinstance(value, dict):
        if all(key in value for key in ('phase', 'index_register', 'PC')):
            key = position(value)
            assert key in census, ('position outside original census', key)
            original = census[key]
            for field in ('original_hex', 'signed_displacement'):
                assert value[field] == original[field], (key, field)
            result.add(key)
        for child in value.values():
            collect_sites(child, census, result)
    elif isinstance(value, list):
        for child in value:
            collect_sites(child, census, result)


def require_complete(census, coverage):
    assert set(coverage) == set(census), ('coverage mismatch',
                                        sorted(set(census) - set(coverage)),
                                        sorted(set(coverage) - set(census)))
    assert all(coverage[key] for key in census), 'position without proof owner'


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    digests = {}

    def digest(relative):
        if relative not in digests:
            digests[relative] = sha256((ROOT / relative).read_bytes()).hexdigest()
        return digests[relative]

    def report_path(stem):
        return f'Tools/Disasm/Reports/WideTarget{stem}BasesInspection.json'

    census_path = 'Tools/Disasm/Reports/WideTargetIndexedStoresInspection.json'
    raw_census = json.loads((ROOT / census_path).read_bytes())
    assert raw_census['passed']
    census = {position(row): row for row in raw_census['sites']}
    assert len(census) == len(raw_census['sites']) == 404
    disk_digest = digest('Tools/Disasm/Disk/original.trd')
    assert disk_digest == json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())['sha256']
    common = {
        'original_disk_sha256': 'Tools/Disasm/Disk/original.trd',
        'control_flow_sha256': 'Tools/Disasm/Reports/ControlFlow.json',
        'functions_sha256': 'Tools/Disasm/Reports/Functions.json',
        'indexed_census_sha256': census_path,
        'symbols_sha256': 'Tools/Disasm/Reports/Symbols.json',
        'structs_sha256': 'Includes/Structs/Include.inc',
        'structures_sha256': 'Includes/Structs/Include.inc',
        'structure_parser_sha256': 'Tools/Disasm/VerifySources.py',
        'source_map_sha256': 'Tools/Disasm/Reports/SourceMap.json',
        'object_state_table_source_map_sha256': 'Tools/Disasm/Reports/SourceMap.json',
        'effect_pool_report_sha256': report_path('Control'),
        'count_domain_report_sha256': 'Tools/Disasm/Reports/WideVectorCountDomainVerification.json',
        'search_base_report_sha256': report_path('Child'),
        'callback_IX_report_sha256': report_path('SpawnIX'),
        'spawn_IX_report_sha256': report_path('SpawnIX'),
        'dispatch_frame_report_sha256': report_path('ObjectLoopIX'),
        'frame_report_sha256': report_path('ObjectLoopIX'),
    }
    edges = []

    def check_edges(name, row, producer):
        assert row['passed']
        assert row['producer_sha256'] == digest('Tools/Disasm/Research/' + producer)
        for key, relative in common.items():
            if key in row:
                assert row[key] == digest(relative), (name, key, relative)
                edges.append(dict(report=name, field=key, dependency=relative))

    check_edges('census', raw_census, 'InspectWideTargetIndexedStores.py')
    assert raw_census['classifier_function_sha256'] == sha256(
        python_inspect.getsource(memory_store_kind).encode()).hexdigest()
    coverage = {key: [] for key in census}
    counts = {}
    retained = {}
    for stem in STEMS:
        row = json.loads((ROOT / report_path(stem)).read_bytes())
        check_edges(stem, row, f'InspectWideTarget{stem}Bases.py')
        retained[stem] = row
        sites = set()
        collect_sites(row, census, sites)
        if stem == 'Control':
            # Сопоставление старого компактного формата с единственной исходной позицией.
            for group in row['groups']:
                for pc in group['sites']:
                    matches = {key for key in census if key[0] == group['phase'] and key[2] == pc}
                    assert len(matches) == 1, (group['name'], pc)
                    sites.update(matches)
        for key in sites:
            coverage[key].append(stem)
        counts[stem] = len(sites)
        digest(report_path(stem))

    # Проверка вложенных зависимостей, не представленных общими полями отчётов.
    child = retained['Child']
    for stem, recorded in child['all_IY_inventory']['dependency_report_sha256'].items():
        assert recorded == digest(report_path(stem)), ('Child', stem)
    assert child['linked_pointer']['modified_code_sha256'] == digest('Tools/Disasm/Reports/ModifiedCode.json')
    assert child['linked_pointer']['overlap_helper_sha256'] == digest(
        'Tools/Disasm/Research/InspectModelOffsetAbsoluteStores.py')
    motion = retained['Motion']['retained_conditional_count_writer']
    for key, filename in (('report_sha256', 'SpawnGateOpcodeVerification.json'),
                          ('continuation_report_sha256', 'SpawnCounterWideIndexContinuationVerification.json')):
        assert motion[key] == digest('Tools/Disasm/Reports/' + filename), ('Motion', key)
    classes = retained['ClassIX']
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entry = next(row for row in manifest['entries'] if row['slot'] == 17)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    start = entry['offset'] + classes['table_physical_file_offset']
    assert classes['table_bytes_sha256'] == sha256(disk[start:start + 52]).hexdigest()

    require_complete(census, coverage)
    # Отрицательные контроли должны отвергать пропуск и фиктивного владельца позиции.
    sample = next(iter(census))
    for broken in ({key: value for key, value in coverage.items() if key != sample},
                   {**coverage, sample: []}):
        try:
            require_complete(census, broken)
        except AssertionError:
            pass
        else:
            raise AssertionError('negative coverage control accepted')

    result = dict(
        passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=disk_digest, input_sha256=digests,
        checked_top_level_dependency_edges=edges,
        coverage_positions=404, by_index_register=dict(Counter(key[1] for key in census)),
        by_phase=dict(Counter(key[0] for key in census)),
        per_report_unique_positions=counts, missing_positions=[],
        proof_reports={stem: dict(path=report_path(stem),
                                  assumptions=row.get('assumptions'),
                                  false_result_flags=[key for key, value in row.items() if value is False])
                       for stem, row in retained.items()},
        overlapping_positions=sum(len(value) > 1 for value in coverage.values()),
        positions=[dict(phase=key[0], index_register=key[1], PC=key[2],
                        source=census[key]['source'], proof_reports=value)
                   for key, value in sorted(coverage.items())],
        negative_missing_position_control_rejected=True,
        negative_empty_owner_control_rejected=True,
        proof_scope='inventory coverage under the assumptions of each named report',
        original_field_writer=dict(phase='Action', PC=0x7DC1),
        retained_conditional_motion_overlap=dict(PC=0x6943, bank=2, address=0xA126,
                                                 value=255, prepared_count=128),
        all_positions_globally_disjoint=False,
        all_recorded_child_algorithms_reexecuted=False,
        all_indirect_stack_block_or_generated_writers_covered=False,
        global_WideTargetIndex_domain_proved=False,
        full_semantic_analysis_complete=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'WideTargetIndexedCoverageInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Indexed coverage: 404/404 positions; 13 reports; global field domain remains unproved.')
    return result


if __name__ == '__main__':
    inspect()
