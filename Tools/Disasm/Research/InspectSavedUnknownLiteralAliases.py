"""Проверка непосредственных указателей к байтам SAVE и словам предложения миссии.

Документация: ../../../Docs/SavedStateLayout.md#абсолютные-обращения-к-неразмеченным-байтам
Документация: ../../../Docs/MissionOffer.md#физическое-состояние-и-неизвестные-поля
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from StationLegacyReturnPublication import inspect_delta
from InspectRenderHeaderAbsoluteAccesses import absolute_operand


ROOT = Path(__file__).resolve().parents[3]


def inspect_index_base_paths(map_code, base_sites, watched):
    """Сверяет смещения и возвраты трёх циклов с ближайшими прямыми базами IX."""
    marker = [row for pc, row in map_code.items() if 0xC231 <= pc < 0xC324]
    assert marker and map_code[0xC231]['operation'] == 'LD A,B'
    for row in marker:
        operation = row['operation']
        assert not re.search(r'\b(?:IX|IXH|IXL|CALL|RST)\b', operation)
        if operation.startswith(('JP ', 'JR ', 'DJNZ ')):
            assert re.fullmatch(r'(?:JP|JR|DJNZ) (?:[A-Z]+,)?#[0-9A-F]{4}', operation)
            assert 0xC231 <= int(operation[-4:], 16) < 0xC324
    profiles = (
        (0xC0F9, 0xC124, 0x997B, 0, 4,
         {0xC109: 0, 0xC10C: 1, 0xC10F: 2, 0xC112: 3},
         {0xC121: 0xC100}, 0xC11F),
        (0xC40F, 0xC44A, 0x9905, 5, 5,
         {0xC41C: 0, 0xC423: 2, 0xC426: 3, 0xC42F: 1, 0xC43B: 4},
         {0xC42C: 0xC41A, 0xC439: 0xC416, 0xC442: 0xC41A}, 0xC41A),
        (0xC7EA, 0xC827, 0x9938, 5, 5,
         {0xC7F7: 0, 0xC7FE: 2, 0xC801: 3, 0xC80A: 1, 0xC818: 4},
         {0xC807: 0xC7F5, 0xC814: 0xC7F1, 0xC81B: 0xC7F1}, 0xC7F5),
    )
    assert [(site['region'], site['row']['address'], site['row']['operation']) for site in base_sites] == [
        ('Map', start, f'LD IX,#{base:04X}') for start, _, base, *_ in profiles]
    result = []
    for start, end, base, initial_step, stride, expected_reads, expected_back_edges, increment in profiles:
        rows = [row for pc, row in sorted(map_code.items()) if start <= pc < end]
        reads, back_edges = {}, {}
        ix_writes = []
        pc = start
        for row in rows:
            assert row['address'] == pc, ('разрыв карты команд', pc)
            operation = row['operation']
            if match := re.search(r'\(IX\+#([0-9A-F]{2})\)', operation):
                assert re.fullmatch(r'(?:LD [A-Z],|CP )\(IX\+#[0-9A-F]{2}\)', operation)
                offset = int(match[1], 16)
                reads[pc] = offset if offset < 128 else offset - 256
            if match := re.fullmatch(r'(?:JP|JR) (?:[A-Z]+,)?#([0-9A-F]{4})', operation):
                target = int(match[1], 16)
                if target < pc:
                    back_edges[pc] = target
            if operation.startswith(('LD IX,', 'ADD IX,', 'INC IX', 'DEC IX', 'POP IX', 'EX (SP),IX')):
                ix_writes.append((pc, operation))
            pc += len(bytes.fromhex(row['hex']))
        assert pc == end and reads == expected_reads and back_edges == expected_back_edges, (start, reads, back_edges)
        assert ix_writes == [(start, f'LD IX,#{base:04X}'), (increment, 'ADD IX,BC')]
        assert [row['operation'] for row in rows if row['operation'].startswith(('CALL ', 'RST '))] == (
            ['CALL #C231'] if not initial_step else [])
        assert [(row['address'], row['operation']) for row in rows if row['operation'].startswith('LD BC,')] == [
            (0xC11C if not initial_step else start + 4, f'LD BC,#{stride:04X}')]
        first_record = base + initial_step
        assert first_record > 0x9909 and all(0 <= offset < stride for offset in reads.values())
        result.append(dict(entry=start, loop_end=end, base=base, add_ix=increment, stride=stride,
                           first_indexed_record=first_record, indexed_reads=reads, back_edges=back_edges,
                           watched_offsets_from_initial_base={
                               f'{address:04X}': address - base for address in sorted(watched)
                               if -128 <= address - base <= 127},
                           non_wrapping_walk_cannot_return_to_lower_station_fields=True))
    return dict(loops=result, marker_call_checks=dict(entry=0xC231, instructions=len(marker), preserves_IX=True))


def classify_flight_writes(reports, publication, flow, watched):
    """Сверяет адреса с областями записи пяти полётных модулей для заданного набора байтов."""
    from collections import Counter
    from InspectActionIndexedStoreInventory import destination
    from InspectInterfaceFlagAccessors import memory_store_kind

    hashes = {}
    def verified(name, producer, previous=False):
        data = (reports / (name + '.json')).read_bytes()
        hashes[name] = sha256(data).hexdigest()
        result = json.loads(data)
        assert result['passed'] and result['original_disk_sha256'] == publication['original_disk_sha256']
        assert sha256((reports.parent / 'Research' / producer).read_bytes()).hexdigest() == result['source_script_sha256']
        if 'control_flow_sha256' in result:
            prefix = 'previous_' if previous else ''
            assert result['control_flow_sha256'] == publication[prefix + 'control_flow_sha256']
            if 'functions_sha256' in result:
                assert result['functions_sha256'] == publication[prefix + 'functions_sha256']
        return result

    main = verified('ActionPointerStoresInspection', 'InspectActionPointerStores.py')
    other = verified('ReuseByteIndexedWritersInspection', 'InspectReuseByteWriters.py')
    block = verified('FlightBlockWritesInspection', 'InspectFlightBlockWrites.py', previous=True)
    assert publication['previous_full_registries_reconstructed_byte_identically']
    assert main['source_map_sha256'] == publication['source_map_sha256']
    assert other['ordinary_pointer_source_report_sha256'] == hashes['ActionPointerStoresInspection']
    for path, digest in other['input_report_sha256'].items():
        assert sha256((reports / path).read_bytes()).hexdigest() == digest

    phases = {'ActionBoot', 'Action', 'ThreeD', 'Controls', 'Voxel'}
    code = {(g['name'], row['address']): row for g in flow if g['name'] in phases for row in g['instructions']}
    assert len(code) == 25702
    classified = {}
    for key, item in code.items():
        raw = bytes.fromhex(item['hex'])
        kind = memory_store_kind(raw)
        if kind in ('indirect_data', 'block_data') and destination(raw) is None:
            classified[key] = kind
    assert Counter(classified.values()) == {'indirect_data': 703, 'block_data': 68}

    def overlaps(domain):
        if 'address' in domain:
            return watched.intersection({domain['address']})
        if 'addresses' in domain:
            return watched.intersection(domain['addresses'])
        if 'addresses_modulo_64' in domain:
            assert domain['record_base_alignment'] == 64
            return {a for a in watched if a % 64 in domain['addresses_modulo_64']}
        if 'ranges_end_exclusive' in domain:
            ranges = domain['ranges_end_exclusive']
        elif 'range_end_exclusive' in domain:
            ranges = [domain['range_end_exclusive']]
        else:
            ranges = [domain['virtual_range_end_exclusive']]
        return {a for a in watched if any(lo <= a < hi for lo, hi in ranges)}

    results = {}
    for kind, rows, field in (
            ('indirect_data', main['sites'] + other['remaining_three_phases_store_sites'], 'conditional_destination_domain'),
            ('block_data', block['sites'], 'ordinary_entry_destination_certificate')):
        assert len(rows) == len({(r['region'], r['PC']) for r in rows}) == Counter(classified.values())[kind]
        unresolved, candidates = [], []
        for row in rows:
            key = row['region'], row['PC']
            assert classified[key] == kind
            ins = code[key]
            assert (ins['hex'], ins['offset'], ins['slot']) == (row['original_hex'], row['file_offset'], row['slot'])
            site = dict(phase=row['region'], PC=row['PC'], source=row['source'])
            domain = row.get(field)
            if domain is None:
                unresolved.append(site)
            elif hits := overlaps(domain):
                candidates.append(dict(**site, numeric_addresses=sorted(hits)))
                if row['source'].endswith('/DrawLinearLine.asm'):
                    candidates[-1]['normal_profile_hits'] = sorted(overlaps(domain['normal_First_0_to_95_profile']))
        results[kind] = dict(total=len(rows), conditional_disjoint=len(rows)-len(unresolved)-len(candidates),
                             candidates=candidates, no_domain=unresolved)
    return results, hashes, code


def inspect_flight_writes(reports, publication, flow, watched):
    """Четыре смещения SAVE в пяти полётных фазах. Области назначения сохраняют исходные ограничения."""
    from collections import Counter

    results, hashes, code = classify_flight_writes(reports, publication, flow, watched)
    indirect, transfers = results['indirect_data'], results['block_data']
    for site in indirect['candidates']:
        if site['source'].endswith('/DrawLinearLine.asm'):
            assert site.pop('normal_profile_hits') == []
    assert {(r['phase'], r['PC']) for r in indirect['no_domain']} == {('Action', 0xD1C0), ('ThreeD', 0xD1C0)}
    assert len(transfers['no_domain']) == 6
    assert all(r['source'].endswith('/RunTemporaryModule.asm') for r in transfers['no_domain'])
    assert Counter(Path(r['source']).stem for r in indirect['candidates']) == {
        'DrawSixRowGauge': 18, 'DrawLinearLine': 16, 'XorBufferMarker': 9, 'UnpackResource': 5,
        'ApplyPendingRecordLink': 1, 'CreateLinkedMissileRecord': 1, 'RequestAimOrCollectTarget': 1}
    assert {(r['phase'], r['PC']) for r in transfers['candidates']} == {
        ('ActionBoot', 0x6015), ('Action', 0xAB3C), ('Action', 0xABC0), ('Action', 0xABD9),
        ('Action', 0x423E), ('Controls', 0x4229)}
    # Блочные возвраты восстанавливают именно те же четыре смещения из обоих буферов.
    restored = {}
    for phase, pc, base in (('Action', 0x423E, 0x9BBD), ('Controls', 0x4229, 0x983B)):
        assert [code[phase, pc+d]['operation'] for d in (-9, -6, -3, 0)] == [
            'LD HL,#4000', f'LD DE,#{base:04X}', 'LD BC,#01E1', 'LDIR']
        restored[phase] = [a-base for a in sorted(watched) if base <= a < base+0x1E1]
        assert restored[phase] == [0xC9, 0xCA, 0xCC, 0xCE]
    # Шесть штатных вызовов передают постоянный HL. Шкала меняет H только при переходе на строку.
    action = {pc: item['operation'] for (phase, pc), item in code.items() if phase == 'Action'}
    starts = {pc: int(action[pc-3].split('#')[1], 16) for pc, op in action.items() if op == 'CALL #6639'}
    assert starts == {0x6654: 0x49A1, 0x6667: 0x49E1, 0x6675: 0x5121, 0x6686: 0x5181, 0x6697: 0x51C1, 0x66CE: 0x49B9}
    assert all(action[pc-3] == f'LD HL,#{addr:04X}' for pc, addr in starts.items())
    assert action[0x6640] == 'CALL #E8FD'
    gauge_pages = {addr//256 + line for addr in starts.values() for line in range(6)}
    assert all(a//256 not in gauge_pages for a in watched)
    # Ветка груза сохраняет семибитовый вид. Два фиксированных вида тоже в этом интервале.
    assert [action[pc] for pc in (0x64BC, 0x64BE, 0x73BC, 0x73C0, 0x73D2, 0x73EC, 0x73EF, 0x73F0, 0x73F7)] == [
        'RES 7,B', 'LD (IY+#23),B', 'LD E,#0F', 'LD E,#1B', 'LD D,#00', 'LD HL,#9BD4',
        'ADD HL,DE', 'EX DE,HL', 'LD (DE),A']
    assert not watched.intersection(0x9BD4 + (kind & 127) for kind in range(256))
    assert not watched.intersection(0xA100 + 64*i + 11 for i in range(27))
    return dict(**results, input_sha256=hashes, restored_offsets=restored, gauge_calls=starts,
                gauge_pages=sorted(gauge_pages), intact_created_PickupKind_range=[0, 127],
                original_record_index_profile=[0, 26], conditions_proved_for_every_caller=False,
                indexed_stack_and_generated_stores_covered=False, all_other_aliases_excluded=False)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_raw = (reports / 'ControlFlow.json').read_bytes()
    publication = inspect_delta()
    assert publication['control_flow_sha256'] == sha256(flow_raw).hexdigest()
    flow = json.loads(flow_raw)
    canonical = [0x9904, 0x9905, 0x9907, 0x9909, 0x9C86, 0x9C87, 0x9C89, 0x9C8B]
    watched = set(canonical) | {address + 0x4000 for address in canonical}
    pointers_to_check = watched | {address - 1 for address in watched}
    pair = r'(?:HL|DE|BC|SP|IX|IY)'
    memory_sites, pointer_sites, branch_sites, adjacent_byte_sites = [], [], [], []
    adjacent_known = {0x9906, 0x9908, 0x9C88, 0x9C8A}
    adjacent_known |= {address + 0x4000 for address in adjacent_known}
    checked = 0
    index_base_sites = []
    offer_words = set(range(0x98B4, 0x98BC))
    offer_windows = offer_words | {address + 0x4000 for address in offer_words}
    offer_fixed_accesses = []
    offer_index_bases = []
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            checked += 1
            operation = row['operation']
            site = dict(region=group['name'], row=row)
            operand = absolute_operand(raw)
            if operand and operand[0] in ('read', 'write'):
                _, address, width = operand
                if any((address + offset) & 0xFFFF in offer_windows for offset in range(width)):
                    offer_fixed_accesses.append(site)
            # Проверка адреса RAM отдельно от портов и целей переходов.
            if not operation.startswith(('IN ', 'OUT ')):
                for match in re.finditer(r'\(#([0-9A-F]{4})\)', operation):
                    address = int(match[1], 16)
                    word = re.fullmatch(r'LD ' + pair + r',\(#[0-9A-F]{4}\)|LD \(#[0-9A-F]{4}\),' + pair, operation)
                    touched = watched.intersection(range(address, address + (2 if word else 1)))
                    if touched:
                        memory_sites.append(dict(**site, touched=sorted(touched)))
                    if address in adjacent_known and not word:
                        adjacent_byte_sites.append(dict(**site, width=1, target=address))
            match = re.fullmatch(r'LD ' + pair + r',#([0-9A-F]{4})', operation)
            if match and int(match[1], 16) in pointers_to_check:
                pointer_sites.append(site)
            indexed_base = re.fullmatch(r'LD (?:IX|IY),#([0-9A-F]{4})', operation)
            if indexed_base:
                base = int(indexed_base[1], 16)
                if any(-128 <= address - base <= 127 for address in watched):
                    index_base_sites.append(site)
                if any(-128 <= address - base <= 127 for address in offer_windows):
                    offer_index_bases.append(site)
            match = re.fullmatch(r'(?:CALL|JP|JR|DJNZ) (?:(?:[A-Z]+),)?#([0-9A-F]{4})', operation)
            if match and int(match[1], 16) in watched:
                branch_sites.append(site)
    assert checked == 50959 and not memory_sites
    assert not offer_fixed_accesses
    assert [(site['region'], site['row']['address']) for site in offer_index_bases] == [
        ('Map', 0xC40F), ('Map', 0xC7EA)]
    assert [(site['region'], site['row']['address'], site['target']) for site in adjacent_byte_sites] == [
        ('Station', 0x7E7E, 0x9906), ('Station', 0x7E83, 0x9906),
        ('Map', 0xE830, 0x9908), ('Action', 0x7108, 0x9C8A), ('Action', 0x7127, 0x9C8A)]
    assert [(site['region'], site['row']['address'], site['row']['operation']) for site in pointer_sites] == [
        ('Map', 0xC40F, 'LD IX,#9905')]
    map_code = {row['address']: row for group in flow if group['name'] == 'Map' for row in group['instructions']}
    prefix = []
    pc = 0xC40F
    for expected in ('LD IX,#9905', 'LD BC,#0005'):
        row = map_code[pc]
        assert row['operation'] == expected
        prefix.append(row)
        pc += len(bytes.fromhex(row['hex']))
    row = map_code[pc]
    assert re.fullmatch(r'LD DE,\(#[0-9A-F]{4}\)', row['operation'])
    prefix.append(row)
    pc += len(bytes.fromhex(row['hex']))
    for expected in ('ADD IX,BC', 'LD A,(IX+#00)'):
        row = map_code[pc]
        assert row['operation'] == expected
        prefix.append(row)
        pc += len(bytes.fromhex(row['hex']))
    map_paths = inspect_index_base_paths(map_code, index_base_sites, watched)
    offer_paths = [loop for loop in map_paths['loops'] if loop['entry'] in (0xC40F, 0xC7EA)]
    assert all(loop['first_indexed_record'] > max(offer_words) for loop in offer_paths)
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_raw).hexdigest(),
        legacy_return_publication=publication,
        original_instructions_checked=checked, canonical_addresses=canonical,
        canonical_and_upper_numeric_addresses=sorted(watched),
        flight_writes=inspect_flight_writes(reports, publication, flow, watched),
        absolute_memory_sites=memory_sites, immediate_pointer_sites=pointer_sites,
        byte_accesses_to_adjacent_known_values=adjacent_byte_sites,
        direct_control_targets_not_data_access=branch_sites,
        Map_initial_pointer_prefix=prefix, Map_first_indexed_read_address=0x990A,
        Map_first_read_is_not_unknown_SAVE_byte=True,
        signed_index_base_sites=index_base_sites,
        signed_index_base_paths=map_paths,
        mission_offer_unknown_words=dict(
            canonical_addresses=sorted(offer_words), canonical_and_upper_numeric_addresses=sorted(offer_windows),
            absolute_memory_sites=offer_fixed_accesses, signed_index_base_sites=offer_index_bases,
            first_record_higher_than_offer=offer_paths,
            computed_uses_or_independent_field_roles_resolved=False),
        all_indirect_or_block_accesses_excluded=False,
        pointer_loop_wrap_or_arbitrary_indirect_entry_excluded=False,
        numeric_upper_aliases_do_not_prove_runtime_bank=True,
        unknown_byte_roles_or_global_nonuse_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'SavedUnknownLiteralAliasesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Сверено', checked, 'инструкций, абсолютных обращений нет, один указатель до первой записи карты.')
    return result


if __name__ == '__main__':
    inspect()
