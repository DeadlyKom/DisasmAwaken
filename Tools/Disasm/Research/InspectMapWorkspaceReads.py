"""Области чтений KARTA для двух рабочих байтов и конечных пар маркеров.

Документация: ../../../Docs/ArcWorkspace.md#обращения-ко-всей-рабочей-странице-карты
"""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from InspectZ80 import ROOT, decoder
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from StationLegacyReturnPublication import FUNCTIONS, digest, inspect_delta


REPORTS = ROOT / 'Tools/Disasm/Reports'
SEEN, QUADRANT = 0xDE39, 0xDFAD
TAILS = {base+i for base in range(0xCDC3, 0xD0C3, 16) for i in (14, 15)}
WATCHED = TAILS | {SEEN, QUADRANT}


def previous_sources(frontier, read, implicit, previous):
    # Проверка изменений с момента построения исходных областей без записи старых файлов.
    old_name, new_name = 'FindFilteredRecordOr26', 'FindFilteredRecordOrPlayer'
    assert previous['only_added_two_Station_RET_rows_and_analysis_roots']
    assert read['control_flow_sha256'] == previous['previous_control_flow_sha256']
    functions = json.loads((REPORTS / 'Functions.json').read_bytes())
    old = [r for r in functions if r not in FUNCTIONS]
    renamed, = [r for r in old if r['name'] == new_name]
    assert renamed['region'] == 'Action' and renamed['address'] == 0xE6E2
    renamed.update(name=old_name, path=renamed['path'].replace(new_name, old_name))
    assert digest(old) == frontier['functions_sha256']

    # Два обращения загрузчика, станционный сброс и переименование цели относятся к другим банкам.
    patches = json.loads((REPORTS / 'ModifiedCode.json').read_bytes())
    def windows_hash(records):
        text = json.dumps(records, ensure_ascii=False, indent=2)+'\n'
        return sha256(text.replace('\n', '\r\n').encode()).hexdigest()
    def omit(records, keys):
        removed = [p for p in records if (p['region'], p['writer'], p['target']) in keys]
        assert len(removed) == len(keys) and all(p['target_slot'] != 7 and p['writer_slot'] != 7 for p in removed)
        return [p for p in records if p not in removed]
    stage = omit(patches, {('ActionBoot', 0x434C, 0xAA9A), ('ActionBoot', 0x4351, 0xA8BC)})
    assert windows_hash(stage) == implicit['modified_code_sha256']
    stage = omit(stage, {('Station', 0x7E4A, 0xE146)})
    rename, = [p for p in stage if p['region'] == 'Action' and p['writer'] == 0xAC89 and p['target'] == 0xE6E7]
    rename['target_path'] = rename['target_path'].replace(new_name, old_name)
    assert windows_hash(stage) == read['clip_corner_flag_reads']['modified_code_sha256']

    # В новом сценарии отдельно добавлен поиск пар адресов в STATIONF и ACTION.
    source = Path(__file__).with_name('CheckMapMarkerReadDomain.py').read_text(encoding='utf-8')
    for first, stop in (('def inspect_station_and_action_tail_words(', 'def inspect_external_resource_literals('),
                        ("    source_map_raw = (reports/'SourceMap.json').read_bytes()", '    report=dict(passed=True'),
                        ('        station_and_action_raw_marker_tail_words=', '        fixed_action_qualification_scope=')):
        start = source.index(first)
        source = source[:start] + source[source.index(stop, start):]
    assert sha256(source.encode()).hexdigest() == read['source_script_sha256']


def bounds(lo, hi):
    assert 0 <= lo <= hi <= 65535
    return set(range(lo, hi+1))


def scalar_domains(r, frontier):
    groups = defaultdict(set)
    for row in frontier['positions']:
        groups[row['classification']['group']].add(row['instruction']['address'])
    assigned = {}
    def group(name, addresses):
        assert addresses and name not in assigned
        assigned[name] = set(addresses)

    # Видимые точки принадлежат F6/F7. Данные начальной пустой ссылки проверены только на трёх ROM.
    for name, item in frontier['dependency_reports'].items():
        data = (ROOT / item['report']).read_bytes()
        assert sha256(data).hexdigest() == item['report_sha256']
        proof = json.loads(data)
        script = 'CheckNearestVisiblePoint.py' if name == 'visible' else 'CheckNearestMapVariant.py'
        assert proof['passed'] and proof['source_script_sha256'] == sha256(Path(__file__).with_name(script).read_bytes()).hexdigest()
        if name == 'visible':
            selection = proof['selection_history_domain']
            selected = set(selection['first_empty_call_ROM_reads']) | bounds(0xF600, 0xF7FF)
            for span in selection['source_word_read_intervals']:
                selected |= bounds(*span)
            group('visible_selection_history', selected)
        else:
            assert name == 'variant'
            group('variant_cursor_distance', bounds(*proof['original_cursor_domains']['coordinate_read_interval']))

    # Адреса обоих списков, вспомогательных кодов, курсора и цепочки.
    scene = r['scene_list_read_domains']
    cells = set(scene['cursor_read_address_superset']) | {scene['chain_entry_probe_address']}
    for record in scene['stored_lists']:
        cells.update(record['read_address_superset'])
    group('scene_lists_cursor_and_codes_under_preserved_boundaries',
          cells | set(scene['auxiliary_code_address_superset']) | set(scene['auxiliary_key_address_superset']))
    stored = r['stored_list_reads']
    group('stored_map_search_with_terminator', {address for row in stored['search_profiles'] for address in row['read_addresses']})
    group('secondary_forward_count_with_terminator', stored['forward_count_read_addresses'])
    group('secondary_backward_search_with_preserved_anchor', stored['backward_read_address_superset'])
    chain = r['point_chain_reads']
    group('point_chain_registered_scene_context', set().union(*(bounds(*chain[k]) for k in (
        'coordinate_read_bound', 'header_and_index_read_bound', 'indexed_record_read_bound',
        'clip_output_read_interval')), {chain['descriptor_address_at_D436']}))

    # Таблицы адресов и экран читаются при ограничениях соответствующих графических процедур.
    def area(name, section, singles, series=()):
        item = r[section]
        spans = [item[key] for key in singles.split()]
        for key in series:
            spans.extend(item[key])
        group(name, set().union(*(bounds(*span) for span in spans)))
    area('map_scene_sector_tables_and_raster', 'scene_sector_reads',
         'builder_input_read_interval scene_table_read_interval raster_address_superset')
    area('seven_row_marker_tables_and_raster', 'marker_raster_reads', 'table_read_interval', ['screen_read_superset_intervals'])
    area('animated_variant_inputs_and_raster', 'animated_variant_reads',
         'coordinate_bound_from_original_cursor_contract table_read_interval sprite_read_interval', ['screen_read_intervals'])
    area('selection_band_bitmap', 'selection_band_reads', 'read_address_interval')
    area('variant_resource_second_list', 'variant_selection_and_centre', 'selector_list_read_interval')
    area('variant_centre_tables_and_pixels', 'variant_selection_and_centre', 'centre_table_read_interval centre_pixel_bounds')
    area('raster_window_fixed_tables', 'window_and_outcode_reads', 'window_read_interval')
    area('outcode_work_page', 'window_and_outcode_reads', 'outcode_work_interval')
    area('line_masks_tables_and_bitmap_under_screen_contract', 'line_read_domains',
         'mask_address_interval table_address_interval raster_address_interval')
    area('arc_raster_set_with_conditional_row_contract', 'arc_read_domains', 'raster_read_interval_under_contract')
    area('seeded_root_fixed_pages', 'seed_and_dispatch_reads', '', ['root_read_intervals'])
    group('fixed_table_helper', set().union(*(bounds(*span) for helper in r['table_helper_reads']['helpers']
                                             for span in helper['address_intervals'])))
    group('system_name_next_prefix_byte', r['system_name_lookahead']['scalar_read_address_union'])
    assert r['resource_read_offsets'] == list(range(14))
    group('seven_row_marker_resource', bounds(0xCDC3, 0xD0C2)-TAILS)

    # При обмене первой внутренней точки с концом из 81 пары получается 73 индекса.
    zones = (0, 1, 2, 4, 5, 6, 8, 9, 10)
    indices = {a*16+b if a else b*16 for a in zones for b in zones}
    assert len(indices) == 73 and indices.isdisjoint({0x39, 0xAD})
    group('clip_dispatch_fixed_pages', {base+i for base in (0xDE00, 0xDF00) for i in indices})
    group('clip_corner_flag_byte', {r['clip_corner_flag_reads']['read_address']})
    assert groups.keys() == assigned.keys()
    hits = {key: sorted(addresses & WATCHED) for key, addresses in assigned.items() if addresses & WATCHED}
    assert hits == {'clip_corner_flag_byte': [SEEN]}
    return groups


def lower_domains(load, hashes, flow, code, disk, read):
    from InspectMapArcStackDomain import walk
    proof = load('MapLowerHelperWriteDomainInspection', 'InspectMapLowerHelperWriteDomain')
    functions = load('Functions')
    assert hashes['Functions'] == proof['functions_sha256']
    assert proof['glyph_producer_sha256'] == sha256(Path(__file__).with_name('InspectGlyphPixelWriteDomain.py').read_bytes()).hexdigest()
    for key, name in (('glyph_pixel', 'GlyphPixel'), ('glyph_setup', 'GlyphSetup')):
        data = load(name+'WriteDomainInspection')
        assert hashes[name+'WriteDomainInspection'] == proof[key+'_report_sha256']
        assert data['passed'] and data['control_flow_sha256'] == hashes['ControlFlow']
        assert data['original_disk_sha256'] == proof['original_disk_sha256']
        if key == 'glyph_pixel':
            assert data['origin_cases'] == 47360 and data['pixel_write_domain_inclusive'] == [0x4000, 0x57FF]
        else:
            assert data['setup_cases'] == 47360 and data['screen_address_and_route_formula_verified']

    # Загрузка только видимой части STATIONF, выше #BFFF находится KARTA.
    header = disk[64:80]
    start = (16*header[15]+header[14])*256
    assert header[:8] == b'STATIONF'
    image = bytearray(65536)
    image[0x6000:0xC000] = disk[start:start+0x6000]
    decode = decoder(image)
    station = {r['address']: r for g in flow if g['name'] == 'Station'
               for r in g['instructions'] if r['address'] < 0xC000}
    kernels = [f for f in functions if f['region'] == 'Station' and
               f['name'].startswith(('DrawGlyphShift', 'SplitGlyphShift', 'DrawGlyphEdge', 'SplitGlyphEdge'))]
    body = {pc: r['operation'] for pc, r in station.items()
            if any(f['offset'] <= r['offset'] < f['end_offset'] for f in kernels)}
    assert len(kernels) == 30 and len(body) == 2722
    # Все обращения XOR предшествуют записи по тому же HL. Строки читаются при неизменной странице D.
    assert Counter(op for op in body.values() if '(' in op) == {
        'LD A,(DE)': 225, 'XOR (HL)': 330, 'LD (HL),A': 330}
    for pc, op in body.items():
        assert not op.startswith(('PUSH ', 'POP ', 'CALL ', 'RET', 'RST ')) and 'SP' not in op
        if op == 'XOR (HL)':
            assert body[pc+1] == 'LD (HL),A'
        assert not op.startswith(('LD D,', 'LD DE,', 'INC D', 'DEC D', 'EX DE,'))
    assert [station[p]['operation'] for p in sorted(station) if 0xAE97 <= p <= 0xAEA4] == [
        'LD L,A', 'LD E,A', 'LD D,#89', 'LD H,#00', 'ADD HL,HL', 'ADD HL,HL', 'ADD HL,HL',
        'LD BC,#8A00', 'ADD HL,BC', 'EX DE,HL']

    # Подстановка только в модели SP. Ветви таблицы возвращаются в ReturnGlyph без команд стека.
    class Trace(dict):
        def __getitem__(self, key):
            visited.add(key)
            return super().__getitem__(key)
    assert station[0xAF09]['operation'] == 'JP #0000'
    assert load('Symbols')['Station.ReturnGlyph.Entry'] == 0xB514
    combined = Trace(station | code)
    combined[0xAF09] = dict(station[0xAF09], operation='JP #B514')
    edges = {e['PC']: e['operation'] for e in proof['direct_Map_external_edges']}
    assert len(edges) == 7 and all(code[pc]['operation'] == op for pc, op in edges.items())
    covered, profiles = set(), []
    for root, depth in ((0xC8C9, 28), (0xC9B9, 8), (0xE6AB, 6)):
        visited = set()
        profile = walk(combined, root)
        assert profile['stack_write_offset_interval'] == [-depth, -1]
        assert profile['return_SP_offsets'] == [2] and profile['SP_offset_interval'] == [-depth, 2]
        covered.update(visited)
        profiles.append(dict(root=root, external_transfers=sorted(visited.intersection(edges)),
                             bytes_below_SP=depth, states=profile['states']))
    fixed = covered.intersection(station)
    assert len(fixed) == 305 and edges.keys() <= covered and not fixed.intersection(body)
    for pc in fixed | body.keys():
        row = station[pc]
        assert row['slot'] == 4 and row['offset'] == pc-0x6000
        item, = decode.disassemble(pc, pc+1, 'h')
        assert item.bytes == bytes.fromhex(row['hex']) and item.operation == row['operation']

    # Поиск разделителя читает только начало таблицы и записи, предшествующие выбранной.
    prefix = read['system_name_lookahead']
    assert [code[p]['operation'] for p in sorted(code) if 0xE6AB <= p <= 0xE6B2] == [
        'LD A,E', 'AND #0F', 'EXX', 'LD HL,#E721', 'CALL #A390']
    assert prefix['prefix_and_input_C_combinations_checked'] == 4096
    assert prefix['CPIR_source_union'] == list(range(0xE721, 0xE775))
    accessed = {pc: station[pc]['operation'] for pc in fixed}
    assert {pc: op for pc, op in accessed.items() if '(' in op and not op.startswith('LD (')} == {
        0xA9F4: 'LD HL,(#631C)', 0xA9F7: 'LD DE,(#631E)', 0xAEA5: 'LD BC,(#6320)',
        0xAEAE: 'LD A,(HL)', 0xAED9: 'LD B,(HL)', 0xAEDB: 'LD A,(HL)',
        0xAEE0: 'OR (HL)', 0xAEFF: 'LD C,(HL)', 0xAF01: 'LD B,(HL)'}
    assert {pc: op for pc, op in accessed.items() if op.split()[0] in (
        'CPIR', 'CPI', 'CPDR', 'CPD', 'LDI', 'LDD', 'LDIR', 'LDDR', 'OUTI', 'OTIR', 'OUTD', 'OTDR')
    } == {0xA398: 'CPIR'}
    domains = dict(key_and_cursor=[0x631C, 0x6321], widths=[0x8900, 0x89FF],
                   glyph_row_pages=[0x8A00, 0x91FF], address_tables=[0x8200, 0x84FF],
                   routes=[0x9200, 0x93FF], bitmap=[0x4000, 0x57FF], prefixes=[0xE721, 0xE774])
    assert all(bounds(*span).isdisjoint(WATCHED) for span in domains.values())
    return dict(profiles=profiles, station_instructions=len(fixed), kernel_instructions=len(body),
                data_read_bounds=domains, stack_safe_entry_SP=[0x401C, 0xBFFE],
                dispatch_summarized_only_for_SP=True, original_or_suppressed_glyph_kernels_required=True,
                CPIR_requires_original_prefixes_and_LF=True, other_indirect_transfers_included=False)


def measure_label(disk):
    from CheckRowHighlight import make_context
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import A, PC, SP, get_registers
    station, karta, banks = make_context()
    for slot, data in ((4, station), (7, karta)):
        header = disk[16*slot:16*slot+16]
        base = (16*header[15]+header[14])*256
        assert disk[base:base+len(data)] == data
    memory = bytearray(65536)
    memory[0x4000:0x8000] = bytes(banks[5])
    memory[0x8000:0xC000] = bytes(banks[2])
    memory[0xC000:0xC000+len(karta)] = karta
    machine = Simulator(memory)
    initial_sp = 0x5FF7
    counts = Counter()
    # Для каждой подписи исполняются настоящие десятичные процедуры и выбранные ядра глифа.
    for fold in range(8):
        first = 0x4B38
        second = 0x4A00 | (0x4B ^ 0x38 ^ 0x4A ^ fold)
        initial = get_registers({'SP': initial_sp, 'HL': first, 'DE': second}, None, False)
        for index in range(256):
            machine.registers[:] = initial
            regs = machine.registers
            regs[PC], regs[A] = 0xC8C9, index
            memory[initial_sp:initial_sp+2] = b'\xff\x3f'
            memory[0x6320:0x6322] = bytes((index & 7, (index >> 3) & 7))
            memory[0xAEAB], memory[0xAEB3] = 192, 255
            for p in (0xAEBB, 0xAEBF, 0xAEC7, 0xAECB):
                memory[p] = 0
            min_sp, digits = initial_sp, False
            for _ in range(30000):
                pc = regs[PC]
                if pc == 0x3FFF:
                    break
                if regs[SP] < min_sp:
                    min_sp = regs[SP]
                if pc == 0xBC01:
                    digits = True
                machine.opcodes[memory[pc]]()
            else:
                raise AssertionError((fold, index))
            assert digits == (fold >= 2) and regs[SP] == initial_sp+2
            assert initial_sp-min_sp == (28 if digits else 16)
            counts[initial_sp-min_sp] += 1
    assert counts == {16: 512, 28: 1536}
    return dict(cases=sum(counts.values()), cases_per_depth=dict(counts), SP=initial_sp,
                real_PrintWord_and_DrawGlyph=True, calls_stubbed=False, IRQ=False, all_keys=False)


def inspect():
    hashes = {}
    def load(name, producer=None):
        raw = (REPORTS / (name+'.json')).read_bytes()
        hashes[name] = sha256(raw).hexdigest()
        result = json.loads(raw)
        if producer:
            assert result['passed'] and result['original_disk_sha256'] == sha256(disk).hexdigest()
            assert result['control_flow_sha256'] == hashes['ControlFlow']
            assert result['producer_sha256'] == sha256(Path(__file__).with_name(producer+'.py').read_bytes()).hexdigest()
        return result

    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    flow = load('ControlFlow')
    patches = load('ModifiedCode')
    read = load('MapMarkerReadDomainVerification')
    frontier = read['explicit_indirect_read_frontier']
    implicit = load('MapImplicitReadFrontierInspection', 'InspectMapImplicitReadFrontier')
    stack = load('MapStackReadDomainsInspection', 'InspectMapStackReadDomains')
    arc = load('MapArcQuadrantFlowInspection', 'InspectMapArcQuadrantFlow')
    flags = load('MapSeenFlagsWriteDomainInspection', 'InspectMapSeenFlagsWriteDomain')
    assert read['passed'] and read['original_disk_sha256'] == sha256(disk).hexdigest()
    assert arc['modified_code_sha256'] == hashes['ModifiedCode']
    previous_sources(frontier, read, implicit, inspect_delta())
    for helper, checksum in stack['helper_sha256'].items():
        assert sha256(Path(__file__).with_name(helper).read_bytes()).hexdigest() == checksum
    for path, checksum in stack['callee_contract_source_sha256'].items():
        assert sha256((ROOT / path).read_bytes()).hexdigest() == checksum

    # Независимое декодирование слота 7, включая блок переноса префикса имени.
    header = disk[112:128]
    start, length = (16*header[15]+header[14])*256, int.from_bytes(header[11:13], 'little')
    assert header[:5] == b'KARTA' and length <= 16384
    image = bytearray(65536)
    image[0xC000:0xC000+length] = disk[start:start+length]
    assert image[QUADRANT] == 0x0F and image[SEEN] == 0
    decode = decoder(image)
    code = {r['address']: r for g in flow if g['name'] == 'Map' for r in g['instructions']}
    absolute, scalar, frames, block = {}, {}, set(), {}
    for pc, row in code.items():
        assert row['slot'] == 7 and row['offset'] == pc-0xC000
        raw = bytes.fromhex(row['hex'])
        item, = decode.disassemble(pc, pc+1, 'h')
        assert row['offset']+len(raw) <= length and item.bytes == raw and item.operation == row['operation']
        op = item.operation
        if operand := absolute_operand(raw):
            access, address, width = operand
            if access == 'read':
                absolute[pc] = [(address+i) & 65535 for i in range(width)]
        if op.startswith(('POP ', 'RET', 'EX (SP)')):
            frames.add(pc)
        elif op.split()[0] in ('LDI', 'LDIR', 'LDD', 'LDDR', 'CPI', 'CPIR', 'CPD', 'CPDR',
                              'OUTI', 'OTIR', 'OUTD', 'OTDR'):
            block[pc] = op
        elif '(' in op and '(#' not in op and not op.startswith(('LD (', 'JP (', 'OUT (')):
            scalar[pc] = row
    assert len(code) == 4636
    assert len(absolute) == 244 and absolute == {d['PC']: d['source_addresses'] for d in implicit['fixed_absolute_reads']}
    direct_hits = {pc: sorted(set(cells) & WATCHED) for pc, cells in absolute.items() if WATCHED.intersection(cells)}
    assert len(direct_hits) == 13 and not implicit['registered_mutations_intersecting_absolute_read_instructions']
    assert direct_hits == {pc: [QUADRANT] for pc in arc['direct_read_PCs']}
    assert len(scalar) == 281 and scalar == {d['instruction']['address']: d['instruction'] for d in frontier['positions']}
    groups = scalar_domains(read, frontier)
    seen_sites = groups['clip_corner_flag_byte']
    assert Counter(code[pc]['operation'] for pc in seen_sites) == {
        f'{op} {bit},(HL)': 5 for op in ('BIT', 'SET') for bit in range(4)}
    assert flags['target'] == SEEN and flags['conditional_initial_zero_upper_nibble_remains_zero']
    assert block == {0xE6B8: 'LDI'} and code[0xE6AF]['operation'] == 'LD HL,#E721'
    sources = set(read['system_name_lookahead']['LDI_source_union'])
    assert (min(sources), max(sources), len(sources)) == (0xE722, 0xE777, 71) and sources.isdisjoint(WATCHED)
    # Непосредственные адреса и цикл LDI сверяются также со списком изменяемых байтов слота.
    protected = bounds(0xE6AF, 0xE6BE)
    for pc in absolute:
        protected.update(range(pc, pc+len(bytes.fromhex(code[pc]['hex']))))
    for patch in patches:
        if patch['target_slot'] == 7:
            start = 0xC000+patch['target_offset']
            assert protected.isdisjoint(range(start, start+patch['size']))

    # Для каждого профиля S обозначает SP при его входе. Границы слова включают старший байт.
    relative, offsets = set(), set()
    for profile in stack['symbolic_profiles']:
        for site in profile['read_sites']:
            relative.add(site['PC'])
            for offset in site['word_offsets']:
                offsets.update((offset, offset+1))
    for restored in stack['restored_return_profiles']:
        assert restored['word_offsets'] == [0]
        relative.add(restored['RET'])
    sector = set()
    for profile in stack['borrowed_stack_profiles']:
        assert bounds(*profile['read_interval']) <= bounds(0xF1FE, 0xF5FF)
        sector.update(site['PC'] for site in profile['POP_sites'])
    assert min(offsets) == -24 and max(offsets) == 1 and bounds(0x4000, 0xBFFF).isdisjoint(WATCHED)
    assert len(frames) == 261 and relative.isdisjoint(sector) and relative | sector == frames
    assert set(absolute).isdisjoint(scalar) and len(frames | block.keys() | scalar.keys() | absolute.keys()) == 787
    lower = lower_domains(load, hashes, flow, code, disk, read)
    label = measure_label(disk)
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                original_disk_sha256=sha256(disk).hexdigest(), inputs_sha256=hashes,
                original_KARTA_commands=len(code), read_positions=787, absolute=len(absolute),
                indirect=len(scalar), scalar_groups={name: len(addresses) for name, addresses in groups.items()},
                stack=len(frames), sector_POPs=len(sector), ordinary_stack_sufficient_entry_SP=[0x4018, 0xBFFE],
                block_read_PC=0xE6B8, block_source_bounds=[min(sources), max(sources)], block_source_count=len(sources),
                direct_QuadrantCode_reads=sorted(direct_hits), indirect_SeenFlags_reads=sorted(seen_sites),
                phase_tail_addresses=len(TAILS), phase_tail_reads_under_contracts=[],
                normal_clip_pairs=81, distinct_clip_indices=73,
                ordinary_roots_valid_tables_and_pointer_histories_required=True,
                all_callees_external_phases_and_IRQ_included=False,
                direct_station_helpers=lower, label_stack_CPU=label, instruction_fetches_included=False,
                CPU_execution='PrintVariantLabel and station table setup only', assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (REPORTS / 'MapWorkspaceReadsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('KARTA, 787 мест чтения данных, 13 чтений QuadrantCode, 40 обращений к SeenFlags, 2048 подписей')
