"""Повторное применение условных областей чтения D3D к рабочему Flags.

Документация: ../../../Docs/PreviewQueue.md#адресные-области-всех-косвенных-чтений
"""
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
TARGET = 0xCEFA


def inspect():
    inventory_path = REPORTS / 'PreviewReadSitesInspection.json'
    inventory_bytes = inventory_path.read_bytes()
    inventory = json.loads(inventory_bytes)
    assert inventory['passed']
    assert inventory['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewReadSites.py').read_bytes()).hexdigest()
    # Проверка текущего диска и реестров перед использованием сохранённых доказательств.
    assert inventory['original_disk_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest()
    for key, filename in (('control_flow_sha256', 'ControlFlow.json'),
                          ('functions_sha256', 'Functions.json'),
                          ('modified_code_sha256', 'ModifiedCode.json')):
        assert inventory[key] == sha256((REPORTS / filename).read_bytes()).hexdigest()
    proofs, hashes = {}, {}
    for key, path in inventory.items():
        if not key.endswith('_report'):
            continue
        raw = (ROOT / path).read_bytes()
        assert sha256(raw).hexdigest() == inventory[key + '_sha256']
        proofs[key] = json.loads(raw)
        assert proofs[key]['passed']
        hashes[path] = sha256(raw).hexdigest()
    domains = {}

    def add(pcs, low, high, source):
        assert 0 <= low <= high <= 65535
        for pc in pcs:
            domains.setdefault(pc, []).append(dict(low=low, high=high, source=source))

    def add_set(pcs, addresses, source):
        values = sorted(set(addresses))
        assert values and all(0 <= value <= 65535 for value in values)
        for pc in pcs:
            domains.setdefault(pc, []).append(dict(low=min(values), high=max(values), source=source,
                exact_addresses=values, target_excluded_by_exact_address_set=TARGET not in values))

    # Преобразование только явно названных адресных областей, без догадки по имени проверки C500.
    def explicit_domains(node, source):
        if isinstance(node, dict):
            pcs = node.get('read_PCs', node.get('indirect_read_PCs'))
            bounds = node.get('address_domain')
            if pcs is not None and bounds is not None:
                add(pcs, *bounds, source)
            for key, value in node.items():
                explicit_domains(value, source + '/' + key)
        elif isinstance(node, list):
            for index, value in enumerate(node):
                explicit_domains(value, source + '/' + str(index))

    for key, proof in proofs.items():
        explicit_domains(proof, key)
        # Для обычного стека достаточные входные SP уже сведены к абсолютной общей области.
        if 'conditional_absolute_read_bounds' in proof:
            add(proof['read_PCs'], *proof['conditional_absolute_read_bounds'], key)
    for row in proofs['HL_page_flow_report']['HL_read_sites']:
        if row['reached'] and row['H'] is not None:
            add([row['PC']], row['H'] * 256, row['H'] * 256 + 255, 'HL_page_flow_report')
    # Повторное построение коротких исходных последовательностей синусоиды, без исполнения CPU.
    from InspectPreviewRootReferences import sine_read_domains
    sine_producer = ROOT / 'Tools/Disasm/Research/InspectPreviewRootReferences.py'
    assert inventory['domain_producer_sha256'] == sha256(sine_producer.read_bytes()).hexdigest()
    for domain in sine_read_domains(json.loads((REPORTS / 'ControlFlow.json').read_bytes()))['domains']:
        add(domain['read_PCs'], 0xC400, 0xC4FF, 'sequential_sine_domain')
    object_proof = proofs['object_POP_report']
    for pc, addresses in object_proof['read_addresses'].items():
        add_set([int(pc, 16)], addresses, 'object_POP_report')
    model_proof = proofs['model_POP_report']
    addresses = {address for row in model_proof['selections']
                 for key in ('first_POP_addresses', 'second_POP_addresses') for address in row[key]}
    add_set(model_proof['stack_read_PCs'], addresses, 'model_POP_report')
    edge = proofs['edge_pointer_report']
    for pc, bounds in edge['fill_table_reads']['address_domains'].items():
        add([int(pc, 16)], *bounds, 'edge_pointer_report/fill_table_reads')
    for pc, addresses in proofs['face_stream_report']['address_sets'].items():
        add([int(pc, 16)], min(addresses), max(addresses), 'face_stream_report/address_sets')
    preserve = proofs['perspective_preservation_report']
    add([0xDBAF, 0xDBB1], min(preserve['read_addresses']), max(preserve['read_addresses']),
        'perspective_preservation_report')
    raster = proofs['edge_raster_read_report']
    add(raster['pixel_read_sites'], *raster['conservative_read_addresses_inclusive'],
        'edge_raster_read_report/pixels')
    for pc, bounds in raster['table_read_domains'].items():
        add([int(pc, 16)], *bounds, 'edge_raster_read_report/tables')
    polygon = proofs['polygon_read_report']
    add([int(pc, 16) for pc in polygon['pixel_read_to_store']],
        *polygon['pixel_read_address_domain_inclusive'], 'polygon_read_report')
    seen = inventory['conditional_seen_flag_read_domains']
    add(seen['indirect_read_PCs'], seen['target'], seen['target'], 'seen_flag_sequences')
    price = inventory['conditional_price_separator_read_domain']
    add(price['read_PCs'], min(price['address_set']), max(price['address_set']), 'price_separator')
    compose = inventory['conditional_Compose_IY_domain']
    add(compose['read_PCs'], compose['target'], compose['target'], 'Compose_IY')
    # Проверка каждого места отдельно, достаточно одной применимой области, исключающей цель.
    excluded, remaining = [], []
    for row in inventory['sites']:
        evidence = [domain for domain in domains.get(row['PC'], [])
                    if domain.get('target_excluded_by_exact_address_set',
                                  not domain['low'] <= TARGET <= domain['high'])]
        record = dict(PC=row['PC'], operation=row['operation'], kind=row['kind'], path=row['path'])
        if evidence:
            record['conditional_exclusions'] = evidence
            excluded.append(record)
        else:
            record['known_domains'] = domains.get(row['PC'], [])
            remaining.append(record)
    assert len(excluded) + len(remaining) == 383
    # Проверка точного остатка исключает молчаливую потерю нового потенциального потребителя.
    bit_tests = set(compose['read_PCs']) | {0xEF61}
    assert len(bit_tests) == 9
    assert {row['PC'] for row in remaining} == bit_tests | {0xED48}
    code = {row['address']: row for region in json.loads((REPORTS / 'ControlFlow.json').read_bytes())
            if region['name'] == 'D3D' for row in region['instructions']}
    for pc in bit_tests:
        assert code[pc]['operation'] in ('BIT 0,(IY+#00)', 'BIT 0,(HL)')
    assert [code[pc]['operation'] for pc in (0xED42, 0xED43, 0xED45, 0xED48, 0xED49)] == [
        'LD A,B', 'AND #80', 'LD HL,#CEFA', 'OR (HL)', 'LD (HL),A']
    assert code[0xEF5E]['operation'] == 'LD HL,#CEFA'
    # Полный байт сохраняется через OR, это не разрешение объявить остальные разряды отсутствующими.
    join = [[old, header, old | (header & 128)] for old in range(256) for header in (0, 128)]
    assert all((result & 127) == (old & 127) for old, header, result in join)
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=inventory['original_disk_sha256'], target=TARGET,
        inventory_sha256=sha256(inventory_bytes).hexdigest(), dependency_report_sha256=hashes,
        registered_read_positions=383, conditionally_excluded_positions=len(excluded),
        remaining_positions=len(remaining), excluded=excluded, remaining=remaining,
        remaining_bit0_tests=sorted(bit_tests), remaining_full_byte_OR=0xED48,
        full_byte_OR_preserves_bits_6_to_0=True, full_byte_OR_input_pairs_checked=len(join),
        parent_domain_preconditions_inherited=True, parent_proofs_reexecuted=False,
        all_actual_callers_stack_IRQ_and_domain_preconditions_proved=False,
        all_remaining_positions_proved_actual_Flags_readers=False,
        absolute_reads_instruction_fetches_and_other_regions_included=False,
        global_unused_bits_proved=False, CPU_execution=False,
        assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (REPORTS / 'PreviewFlagReadDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f"Flags CEFA: {result['conditionally_excluded_positions']} conditional exclusions, "
          f"{result['remaining_positions']} remaining read positions")
