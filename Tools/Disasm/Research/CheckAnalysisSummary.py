"""Сверка актуального остатка по физическим смещениям и именам полей без записи файлов.

Документация: ../../../Docs/ConformancePlan.md#основа-для-оценки-оставшейся-работы
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT/'Tools/Disasm/Reports'


def inspect():
    def raw(name):
        return (REPORTS/(name+'.json')).read_bytes()

    def read(name):
        return json.loads(raw(name))

    def digest(name):
        return sha256(raw(name)).hexdigest()

    source_map = read('SourceMap')
    functions = read('Functions')
    verification = read('SourceVerification')
    audit = read('ConformanceAudit')
    inventory = read('Inventory')
    counts, lengths = Counter(), Counter()
    for row in source_map:
        counts[row['kind']] += 1
        lengths[row['kind']] += row['length']
    assert counts == inventory['ranges_by_kind'] and lengths == inventory['physical_bytes_by_kind']
    # Сверяем также границы процедур, чтобы одинаковое число файлов не скрыло замену одного тела другим.
    mapped = Counter((r['slot'], r['path'], r['offset'], r['length']) for r in source_map if r['kind']=='code')
    described = Counter((r['slot'], r['path'], r['offset'], r['end_offset']-r['offset']) for r in functions)
    assert mapped == described and len(functions) == inventory['fragments'] == audit['registered_functions']
    assert Counter(f['semantic_status'] for f in functions) == Counter(
        described=inventory['described'], unknown=inventory['unknown'])
    instructions = sum(len(area['instructions']) for area in read('ControlFlow'))
    assert verification['passed'] and instructions == verification['instruction_count'] == inventory['instructions']
    assert verification['covered_bytes'] == lengths.total()
    assert not audit['findings']

    fields = read('OpenFieldReferencesInspection')
    field_names = {(f['structure'], f['field']) for f in fields['fields']}
    assert field_names == {(f['structure'], f['field']) for f in audit['structure_fields_with_unresolved_annotations']}
    assert len(field_names) == fields['open_fields'] == len(fields['fields'])
    by_type = Counter(name for name, _ in field_names)
    assert by_type == audit['structure_unresolved_annotation_counts']
    observed = read('OpenFieldCoverageInspection')
    assert observed['passed'] and observed['inputs']['OpenFieldReferencesInspection.json'] == digest('OpenFieldReferencesInspection')
    assert {e['field'] for e in observed['fields']} == {'.'.join(pair) for pair in field_names}
    groups = read('ResourceSemanticLimits')
    ranges = read('UnclassifiedRangeReferences')
    storage = fields['original_storage']
    for report in (groups, ranges, storage):
        assert report['source_map_sha256'] == digest('SourceMap')
    assert groups['passed'] and ranges['passed']
    # Объединяем адреса оригинального диска, включая семь физических копий одного смещения сохранения.
    def offsets(rows, base, size):
        physical = set()
        for row in rows:
            addresses = range(row[base], row[base]+row[size])
            assert physical.isdisjoint(addresses)
            physical.update(addresses)
        return physical

    assigned = offsets((r for group in groups['groups'] for r in group['original_disk_ranges']), 'disk_offset', 'bytes')
    pending = offsets(ranges['entries'], 'original_disk_offset', 'length')
    bound = {p for f in fields['fields'] for row in f['disk_instances']
             for p in range(row['disk_offset'], row['disk_offset']+row['width'])}
    assert pending.isdisjoint(assigned | bound)
    assert len(pending) == ranges['unclassified_bytes'] == lengths['unclassified']
    assert len(assigned) == groups['classified_format_or_extent_bytes_with_unproved_game_use']
    assert len(bound) == storage['unique_bound_disk_bytes']
    union = storage['open_storage_union']
    assert len(bound & assigned) == union['field_bytes_in_resources']
    assert len(pending | assigned | bound) == union['unique_disk_bytes']
    assert counts['unclassified'] == len(ranges['entries']) == ranges['ranges']
    assert len(groups['groups']) == groups['groups_with_unproved_game_use']
    per_slot = Counter()
    for row in ranges['entries']:
        per_slot[row['slot']] += row['length']
    routes = read('LoadFileRangeCoverageInspection')['open_storage_routes']
    for report, expected in routes['report_sha256'].items():
        assert digest(report) == expected
    assert sum(routes['all_unique_bytes'].values()) == union['unique_disk_bytes']

    def document(name):
        return re.sub(r'(\d)[ \u00a0\u202f](?=\d{3}\b)', r'\1', (ROOT/name).read_text('utf-8'))

    # Проверяем одну разметку для действующих профилей до и после переноса ядра.
    initial = read('UnclassifiedInitialAccessesCurrent')
    relocated = read('RelocatedUnclassifiedAccesses')
    for data in (initial, relocated):
        assert data['passed'] and data['source_map_sha256'] == digest('SourceMap')
    assert initial['original_disk_sha256'] == storage['original_sha256']
    assert relocated['real_core_relocations_verified']
    for name, key in (('CheckUnclassifiedInitialAccesses', 'producer_sha256'),
                      ('TraceFlight', 'trace_harness_sha256'), ('CheckInitialZeroTailAccesses', 'CPU_observer_sha256')):
        assert initial[key] == sha256(Path(__file__).with_name(name+'.py').read_bytes()).hexdigest()
    control = initial['cargo_scale_control']
    assert (control['first_address'], control['code_bank'], control['pc'], control['reads']) == (0x94FA, 6, 0xC88F, 30)
    assert Counter(bytes.fromhex(control['initial_codes'])) == Counter({0: 21, 1: 3, 2: 6})
    tables = document('Docs/UnclassifiedRanges.md')
    assert f"Число диапазонов {len(ranges['entries'])}, объём {len(pending)} " in tables
    section = tables.split('## Начальные обращения при текущей разметке', 1)[1].split('\n## ', 1)[0]
    assert digest('SourceMap') in section
    for slot, profile, caption in ((4, 'station', 'STATIONF, начало #6300'), (17, 'flight', 'ACTION, начало #6000')):
        rows = [item for item in ranges['entries'] if item['slot'] == slot]
        byte_count = sum(item['length'] for item in rows)
        start, end = initial['profiles'][profile], relocated['profiles'][profile]
        assert start['frame_entries'] == end['frame_entries']
        assert start['checked_bytes'] == end['watched_addresses'] == byte_count
        assert start['checked_ranges'] == len(rows) and not start['touched_ranges'] and not end['accesses']
        assert f"| {caption} | {start['frame_entries']} | {len(rows)} | {byte_count} | 0 |" in section
    assert set(per_slot) == {4, 17}
    assert f"все {len(ranges['entries'])} диапазона, {len(pending)} " in section
    # Проверка каждого из двух станционных байтов и шести дисковых копий по полному физическому адресу.
    copies = ranges['classified_equipment_copies']
    group, = (g for g in groups['groups'] if g['name'] == 'station_conditional_equipment_quantity')
    assert group['equipment_proof_sha256'] == digest('EquipmentSavedTailVerification')
    physical = {(c['slot'], c['file_offset'], c['disk_offset']) for c in group['original_disk_ranges']}
    assert copies['physical_ranges'] == len(physical) == 14
    assert {row['save_offset'] for row in copies['records']} == {0xCC, 0xCE}
    assert {(c['slot'], c['file_offset'], c['disk_offset']) for row in copies['records']
            for c in row['copies']} == physical
    assert {(c['slot'], c['offset'], c['disk_offset']) for c in read('EquipmentSavedTailVerification')['copies']} == physical

    # После изменения разметки повторяем сверку шести слотов и трёх операций переноса на каждый слот.
    layout = read('SavedStateLayoutVerification')
    transfer = read('SavedUnknownByteTransfersVerification')
    for evidence in (layout, transfer):
        assert evidence['passed'] and evidence['source_map_sha256'] == digest('SourceMap')
        assert evidence['original_disk_sha256'] == storage['original_sha256']
    assert layout['compared_published_sources'] and layout['unclassified_bytes_per_slot'] == 0
    assert layout['total_cases'] == transfer['SAVE_files_checked'] == 6
    assert transfer['ROM_transfers_executed'] == transfer['quantity_ranges_checked'] == 18
    assert transfer['quantity_physical_bytes_checked'] == 24 and transfer['original_disk_file_unchanged']
    assert transfer['producer_sha256'] == sha256(Path(__file__).with_name('CheckSavedUnknownByteTransfers.py').read_bytes()).hexdigest()
    for helper, checksum in transfer['helper_sha256'].items():
        assert sha256(Path(__file__).with_name(helper).read_bytes()).hexdigest() == checksum
    assert {s['slot'] for s in layout['slots']} == {s['slot'] for s in transfer['profiles']} == set(range(11, 17))
    for slot in transfer['profiles']:
        assert slot['full_512_byte_block_verified']
        assert [f['file_offset'] for f in slot['quantity_alias_bytes']] == [0xC9, 0xCA, 0xCC, 0xCE]
        assert all(f['original'] == f['loaded'] and f['stored'] == f['reloaded'] for f in slot['quantity_alias_bytes'])

    # Сверяем временную модель с тем же набором сделок, без переноса условного IRQ в обычные кадры.
    timing = read('EquipmentHoverTimingVerification')
    assert timing['passed'] and timing['original_disk_sha256'] == storage['original_sha256']
    assert timing['comparison_profiles_sha256'] == group['equipment_proof_sha256']
    assert timing['producer_sha256'] == sha256(Path(__file__).with_name('CheckEquipmentHoverTiming.py').read_bytes()).hexdigest()
    assert not timing['forced_interrupts_during_measurement'] and not timing['watched_offer_and_tail_accesses']
    assert len(timing['samples']) == 11 and timing['additional_frames'] == 106
    assert all(row['first_T'] < row['previous_row_T'] < row['second_T'] and
               row['second_T'] - row['first_T'] == 7084 and row['pointer_Y'] == [28, 28] and
               row['next_pointer_Y'] == 26 and row['selected'] == 0 for row in timing['samples'])

    # В план входят исторические строки. Сверяем только последнюю строку сравнительной таблицы.
    plan = document('Docs/ConformancePlan.md')
    # В таблице каждой структуре должна соответствовать ровно одна строка с фактическим числом полей.
    current = plan.split('## Текущие открытые группы полей', 1)[1].split('Всего ', 1)[0]
    rows = re.findall(r'^\| (F\w+) \| (\d+) \|', current, re.M)
    assert len(rows) == len(by_type) and {k:int(n) for k,n in rows} == by_type
    number = len(field_names)
    noun = 'полей'
    if number % 100 not in (11, 12, 13, 14):
        if number % 10 == 1:
            noun = 'поле'
        elif number % 10 in (2, 3, 4):
            noun = 'поля'
    assert f"Всего {number} {noun} в {len(by_type)} структурах." in plan
    assert re.search(rf"для {len(field_names)} полей сохранен[аоы] {storage['bound_disk_instances']} ", plan)
    assert f"Найдено {fields['named_instruction_references']} именованных упоминаний" in plan
    last = plan.split('### Основа для оценки оставшейся работы', 1)[1].split('Из исходных', 1)[0]
    latest = [s for s in last.splitlines() if s.startswith('| ')][-1]
    assert [int(v) for v in re.findall(r'\d+', latest.split('|', 2)[2])] == [
        len(field_names), counts['unclassified'], len(pending), len(groups['groups']), len(assigned)]
    summary = document('README.md').split('## Текущее состояние', 1)[1].split('## ', 1)[0]
    assert f'В {len(field_names)} полях из {len(by_type)} структур' in summary
    assert f"В {counts['unclassified']} неразмеченных диапазонах остаётся {len(pending)} " in summary
    assert f"перечисляет {len(groups['groups'])} группы" in summary
    assert list(map(int, re.findall(r'\d+', summary.split('В их числе ', 1)[1].split('.', 1)[0]))) == [
        per_slot[17], per_slot[4]]
    validation = document('Docs/Validation.md').split('## Наблюдение открытых полей', 1)[0]
    for key in (instructions, len(functions), lengths.total(), len(pending), len(assigned),
                audit['comment_case_checked'], audit['right_comment_columns_checked']):
        assert re.search(rf'\b{key}\b', validation), key
    assert f"в текущем аудите {number} {noun}" in validation
    # В основной статистике наблюдений нет контрольных чтений уже разобранных полей.
    for key, profile in observed['profiles'].items():
        if key == 'Save':
            continue
        data = [profile[k] for k in ('fields','bindings','original_bytes','watched_bytes','reads','writes')]
        assert f"CheckOpenField{key}.py) | " + ' | '.join(map(str, data)) + ' |' in plan
    table = document('Docs/ResourceSemanticLimits.md')
    assert f"| Всего | {len(assigned)} | {len(bound)} | {len(pending)} | {len(bound & assigned)} | {union['unique_disk_bytes']} |" in table
    return dict(functions=len(functions), instructions=instructions, fields=len(field_names), structures=len(by_type),
                ranges=ranges['ranges'], unclassified_bytes=len(pending), groups=len(groups['groups']),
                grouped_bytes=len(assigned), unique_bytes=union['unique_disk_bytes'])


if __name__ == '__main__':
    print(inspect())
