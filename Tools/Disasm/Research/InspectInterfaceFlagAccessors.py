"""Прямые вызовы аксессоров полей интерфейса и сохранение бита 3 Flags.

Документация: ../../../Docs/ItemToggle.md
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckIntro import ROOT


def memory_store_kind(raw):
    """Потенциальные записи стандартных Z80-опкодов, условные CALL включены до проверки условия."""
    opcode = raw[0]
    indexed = opcode in (0xDD, 0xFD)
    if indexed:
        assert len(raw) >= 2
        opcode = raw[1]
        if opcode == 0xCB:
            assert len(raw) == 4
            return 'indirect_data' if raw[3] & 0xC0 != 0x40 else None
    elif opcode == 0xCB:
        assert len(raw) == 2
        return 'indirect_data' if raw[1] & 7 == 6 and raw[1] & 0xC0 != 0x40 else None
    if not indexed and opcode == 0xED:
        assert len(raw) >= 2
        extension = raw[1]
        if extension in (0x43, 0x53, 0x63, 0x73):
            return 'absolute_data'
        if extension in (0x67, 0x6F):
            return 'indirect_data'
        if extension in (0xA0, 0xA8, 0xB0, 0xB8):
            return 'block_data'
        if extension in (0xA2, 0xAA, 0xB2, 0xBA):
            return 'block_port_input'
        return None
    if opcode in (0x02, 0x12, 0x34, 0x35, 0x36) or 0x70 <= opcode <= 0x77 and opcode != 0x76:
        return 'indirect_data'
    if opcode in (0x22, 0x32):
        return 'absolute_data'
    if opcode == 0xE3:
        return 'stack_exchange'
    if opcode in (0xC5, 0xD5, 0xE5, 0xF5, 0xCD) or opcode & 0xC7 in (0xC4, 0xC7):
        return 'implicit_stack'
    return None


def station_store_census(flow, functions):
    """Полный перечень позиций записи для двух станционных фаз, адресные домены здесь не доказываются."""
    controls = {
        '70': 'indirect_data', '77': 'indirect_data', '76': None, '7e': None,
        '36ff': 'indirect_data', '02': 'indirect_data', '12': 'indirect_data',
        '34': 'indirect_data', '35': 'indirect_data', 'cb06': 'indirect_data',
        'cb46': None, 'cb86': 'indirect_data', 'cb87': None, 'cbc6': 'indirect_data',
        'dd360001': 'indirect_data', 'fd7700': 'indirect_data',
        'ddcb0000': 'indirect_data', 'fdcb0046': None, 'ddcb0080': 'indirect_data',
        'ed67': 'indirect_data', 'ed6f': 'indirect_data', 'e3': 'stack_exchange',
        'dde3': 'stack_exchange', 'cd0000': 'implicit_stack', 'c40000': 'implicit_stack',
        'c9': None, 'c0': None, 'c5': 'implicit_stack', 'dde5': 'implicit_stack',
        'ff': 'implicit_stack', '32ffff': 'absolute_data', 'dd22ffff': 'absolute_data',
        'ed63ffff': 'absolute_data', 'eda0': 'block_data', 'edb8': 'block_data',
        'eda2': 'block_port_input', 'edba': 'block_port_input', 'eda3': None,
    }
    for encoded, expected in controls.items():
        assert memory_store_kind(bytes.fromhex(encoded)) == expected, encoded
    grouped = {}
    counts = Counter()
    checked = 0
    flag_stores = {0x7E38, 0x7E42, 0x9EB3, 0xA80C, 0xA81F}
    found_flag_stores = set()
    for region in flow:
        if region['name'] not in ('Station', 'StationBoot'):
            continue
        owners = [row for row in functions if row['region'] == region['name']]
        for row in region['instructions']:
            checked += 1
            kind = memory_store_kind(bytes.fromhex(row['hex']))
            # Независимая сверка с формой мнемоники не даёт молча пропустить запись при декодировании опкода.
            operation = row['operation']
            text_write = bool(re.match(r'LD \([^)]*\),|(?:INC|DEC) \(|(?:SET|RES) [0-7],\(|'
                r'(?:RLC|RRC|RL|RR|SLA|SRA|SRL|SLL) \(|EX \(SP\),|CALL |PUSH |RST ', operation)
                or operation in ('RLD', 'RRD', 'LDI', 'LDIR', 'LDD', 'LDDR', 'INI', 'INIR', 'IND', 'INDR'))
            assert (kind is not None) == text_write, (region['name'], row['address'], row['hex'], operation)
            if kind is None:
                continue
            owned = [owner for owner in owners if owner['slot'] == row['slot']
                     and owner['offset'] <= row['offset'] < owner['end_offset']]
            assert len(owned) == 1
            path = owned[0]['path']
            key = (region['name'], path, kind)
            group = grouped.setdefault(key, dict(region=region['name'], slot=row['slot'], path=path, kind=kind, sites=[]))
            assert group['slot'] == row['slot']
            group['sites'].append(dict(PC=row['address'], file_offset=row['offset'], operation=row['operation']))
            counts[kind] += 1
            if region['name'] == 'Station' and row['address'] in flag_stores:
                assert kind == 'indirect_data'
                found_flag_stores.add(row['address'])
    assert found_flag_stores == flag_stores and counts['block_data'] == 296
    return dict(instruction_positions_decoded=checked, opcode_classification_controls=len(controls),
        independent_mnemonic_write_form_crosscheck_for_every_position=True,
        potential_store_site_counts=dict(sorted(counts.items())),
        groups=[grouped[key] for key in sorted(grouped)],
        known_own_Flags_store_sites=sorted(found_flag_stores),
        indirect_data_sites_without_destination_proof_in_this_census=counts['indirect_data'] - 5,
        conditional_CALL_sites_included_before_condition_evaluation=True,
        RLD_RRD_and_indexed_CB_memory_writes_included=True,
        PUSH_CALL_RST_and_EX_SP_counted_separately=True,
        IRQ_NMI_delivery_stack_writes_are_not_instruction_sites_and_are_excluded=True,
        banking_context_and_destination_bounds_not_proved=True,
        index_and_pointer_validity_not_proved=True,
        absence_of_store_to_Flags_not_claimed=True)


def input_scalar_store_domains(code, functions, census, source_map, disk, entries, flag_addresses):
    """Собственные косвенные записи шести входных процедур при исходном указателе мыши."""
    from VerifySources import structure_symbols
    symbols = structure_symbols()
    assert symbols['FMOUSEINPUT'] == 9 and symbols['FINPUTFLAGS'] == 6
    assert [symbols['FMOUSEINPUT.' + name] for name in
            ('ACTION2', 'UP', 'DOWN', 'RIGHT', 'LEFT', 'ACTION1', 'EXTRABUTTON')] == list(range(7))
    data = []
    for path, base, size in (('Source/Station/Data/MouseInput.asm', 0x6585, 9),
                             ('Source/Station/Data/InputFlags.asm', 0x66E8, 6)):
        span = next(row for row in source_map if row['slot'] == 4 and row['path'] == path)
        assert span['origin'] == base and span['length'] == size and span['kind'] == 'typed_data'
        offset = entries[4]['offset'] + span['offset']
        raw = disk[offset:offset + size]
        assert raw == bytes(size) and sha256(raw).hexdigest() == span['sha256']
        data.append(dict(path=path, base=base, size=size, physical_file_offset=span['offset'],
                         sha256=span['sha256']))

    def own_rows(name):
        owner = next(row for row in functions if row['region'] == 'Station' and row['name'] == name)
        return sorted((row for row in code.values() if row['slot'] == owner['slot']
                       and owner['offset'] <= row['offset'] < owner['end_offset']), key=lambda row: row['address'])

    proven, prefixes = [], []
    unchanged_HL = {'XOR A', 'LD D,A', 'RRC E', 'ADC A,A', 'OR (HL)'}
    for name, base, count in (('ApplyPointerInput', 0x66E8, 6),
                               ('ClearInputFlags', 0x66E8, 6), ('PollMouse', 0x6585, 7)):
        rows = own_rows(name)
        first = next(row['address'] for row in rows if row['operation'] == f'LD HL,#{base:04X}')
        last = max(row['address'] for row in rows if row['operation'] == 'LD (HL),A')
        prefix = [row for row in rows if first <= row['address'] <= last]
        hl, ix, saved_hl = None, None, None
        writes = []
        for ordinal, row in enumerate(prefix):
            if ordinal:
                previous = prefix[ordinal - 1]
                assert row['address'] == previous['address'] + len(bytes.fromhex(previous['hex']))
            operation = row['operation']
            if operation == f'LD HL,#{base:04X}':
                assert ordinal == 0
                hl = base
            elif operation == 'INC HL':
                assert hl is not None
                hl += 1
            elif operation == 'LD (HL),A':
                assert hl is not None
                writes.append(hl)
                proven.append(dict(PC=row['address'], owner=name, destinations=[hl]))
            elif operation == 'PUSH HL':
                assert saved_hl is None
                saved_hl = hl
            elif operation == 'POP IX':
                assert saved_hl is not None
                ix, saved_hl = saved_hl, None
            else:
                assert operation in unchanged_HL, (name, operation)
        assert writes == list(range(base, base + count)) and saved_hl is None
        if name == 'PollMouse':
            assert ix == 0x6585
        prefixes.append(dict(owner=name, original_instructions=prefix, destinations=writes,
                             PollMouse_IX_after_push_pop=ix))
    # Индексные записи остаются ниже #8000 даже при любом одном байте смещения.
    all_displacements = sorted((0x6585 + (value if value < 128 else value - 256)) & 65535
                               for value in range(256))
    assert all_displacements == list(range(0x6505, 0x6605))
    for name in ('DecodeMouseButtons', 'DecodeThirdButton', 'ReadMouseMotion'):
        rows = own_rows(name)
        own_addresses = {row['address'] for row in rows}
        stores = [row for row in rows if memory_store_kind(bytes.fromhex(row['hex'])) == 'indirect_data']
        assert len(stores) == {'DecodeMouseButtons': 2, 'DecodeThirdButton': 1, 'ReadMouseMotion': 4}[name]
        for row in rows:
            assert not row['operation'].startswith(('CALL ', 'RST '))
            if row['operation'].startswith(('JP ', 'JR ')):
                target = re.search(r'#([0-9A-F]{4})$', row['operation'])
                assert target and int(target[1], 16) in own_addresses
            if 'IX' in row['operation']:
                assert row in stores or row['operation'] == 'POP IX'
        if name == 'ReadMouseMotion':
            restore = next(row['address'] for row in rows if row['operation'] == 'POP IX')
            assert all(row['address'] < restore for row in stores)
        for row in stores:
            raw = bytes.fromhex(row['hex'])
            assert len(raw) == 4 and raw[0] == 0xDD and raw[1] in (0xCB, 0x36)
            displacement = raw[2] if raw[2] < 128 else raw[2] - 256
            proven.append(dict(PC=row['address'], owner=name,
                destinations_for_original_displacement=[0x6585 + displacement],
                destination_interval_for_any_displacement=[0x6505, 0x6604]))
    selected_names = {row['owner'] for row in proven}
    selected_paths = {row['path'] for row in functions if row['region'] == 'Station' and row['name'] in selected_names}
    inventory = {site['PC'] for group in census['groups'] if group['region'] == 'Station'
                 and group['kind'] == 'indirect_data' and group['path'] in selected_paths for site in group['sites']}
    assert len(proven) == 26 and {row['PC'] for row in proven} == inventory
    assert len({row['PC'] for row in proven}) == 26
    assert not inventory.intersection(census['known_own_Flags_store_sites'])
    remaining = census['potential_store_site_counts']['indirect_data'] - len(census['known_own_Flags_store_sites']) - len(proven)
    assert remaining == 702
    assert not set(all_displacements).intersection(flag_addresses)
    assert not set(range(0x66E8, 0x66EE)).intersection(flag_addresses)
    return dict(covered_sites=proven, covered_site_count=26, verified_data=data,
        straight_prefix_proofs=prefixes, scalar_sites_partition_matches_store_census=True,
        signed_displacement_values_checked=256, mouse_index_base=0x6585,
        mouse_any_displacement_interval=[0x6505, 0x6604], input_flags_interval=[0x66E8, 0x66ED],
        intervals_are_fixed_bank_5_and_do_not_overlap_bank_0_interface_flags=True,
        remaining_indirect_sites_after_five_known_Flags_stores_and_this_proof=remaining,
        assumptions=['normal entry and original opcodes/constants in the verified straight prefixes',
            'mouse children inherit IX=6585 from PollMouse and do not enter after restoring IX',
            'IRQ or external code does not corrupt live HL/IX or the PUSH HL,POP IX stack word'],
        own_implicit_stack_and_absolute_writes_not_in_this_exclusion=True,
        global_Flags_invariant_or_bit3_role_proved=False, CPU_execution=False)


def glyph_scalar_store_domains(functions, census, disk_digest, flow_digest, flag_addresses):
    """Связь полного существующего адресного доказательства глифа с перечнем собственных LD (HL),A."""
    import InspectGlyphPixelWriteDomain as glyph
    report_path = ROOT / 'Tools/Disasm/Reports/GlyphPixelWriteDomainInspection.json'
    evidence_bytes = report_path.read_bytes()
    evidence = json.loads(evidence_bytes)
    # Повторяется текущий производитель доказательства, прежний отчёт не перезаписывается.
    recomputed = glyph.inspect()
    assert recomputed == evidence and report_path.read_bytes() == evidence_bytes
    assert evidence['passed'] and evidence['original_disk_sha256'] == disk_digest
    assert evidence['control_flow_sha256'] == flow_digest
    assert evidence['kernel_functions'] == 30 and evidence['kernel_instructions_checked'] == 2722
    assert evidence['physical_routes'] == 128 and evidence['origin_cases'] == 47360
    assert evidence['pixel_store_events'] == 700040
    assert evidence['pixel_write_domain_inclusive'] == [0x4000, 0x57FF]
    assert evidence['arbitrary_pixel_values_cannot_change_address_projection']
    assert not any(0x4000 <= address <= 0x57FF for address in flag_addresses)
    kernels = [row for row in functions if row['region'] == 'Station'
               and re.fullmatch(r'(?:Draw|Split)Glyph(?:Shift|Edge)[0-7]', row['name'])]
    paths = {row['path'] for row in kernels}
    assert len(paths) == len(kernels) == 30
    groups = [group for group in census['groups'] if group['region'] == 'Station' and group['path'] in paths]
    assert all(group['kind'] == 'indirect_data' for group in groups)
    sites = [dict(PC=site['PC'], path=group['path'], slot=group['slot']) for group in groups for site in group['sites']]
    assert len(sites) == len({row['PC'] for row in sites}) == 330
    assert all(site['operation'] == 'LD (HL),A' for group in groups for site in group['sites'])
    assert not {row['PC'] for row in sites}.intersection(census['known_own_Flags_store_sites'])
    return dict(covered_sites=sites, covered_site_count=330, kernel_functions=30,
        producer_report='Tools/Disasm/Reports/GlyphPixelWriteDomainInspection.json',
        producer_report_sha256=sha256(evidence_bytes).hexdigest(),
        producer_source_sha256=sha256(Path(glyph.__file__).read_bytes()).hexdigest(),
        producer_symbols_sha256=sha256((ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes()).hexdigest(),
        current_producer_recomputed_and_matched_saved_report=True,
        physical_origins=47360, physical_routes=128, pixel_write_events=700040,
        destination_interval_inclusive=[0x4000, 0x57FF],
        assumptions=evidence['assumptions'],
        only_own_pixel_writes_covered=True, IRQ_NMI_and_callers_not_added_to_scope=True,
        global_Flags_invariant_or_bit3_role_proved=False, CPU_execution=False)


def geometry_store_residue_domains(code, functions, census, flag_addresses):
    """Байтовые поля геометрии не совпадают с Flags при шестнадцатибайтовом выравнивании записи."""
    from VerifySources import structure_symbols
    symbols = structure_symbols()
    assert symbols['FINTERFACEITEM'] == 16 and symbols['FINTERFACEITEM.FLAGS'] == 4
    expected_offsets = {'RememberItemBounds': [8, 9, 10, 11],
        'RestoreAllBounds': [0, 1, 2, 3], 'RestoreItemBounds': [0, 1, 2, 3],
        'ToggleItemBounds': [0, 1, 2, 3, 0, 1, 2, 3]}
    selected = []
    for name, offsets in expected_offsets.items():
        owner = next(row for row in functions if row['region'] == 'Station' and row['name'] == name)
        rows = sorted((row for row in code.values() if row['slot'] == owner['slot']
            and owner['offset'] <= row['offset'] < owner['end_offset']), key=lambda row: row['address'])
        stores = [row for row in rows if memory_store_kind(bytes.fromhex(row['hex'])) == 'indirect_data']
        actual = []
        for row in stores:
            raw = bytes.fromhex(row['hex'])
            assert raw[0] == 0xDD and raw[1] in (0x77, 0x36)
            actual.append(raw[2])
            selected.append(dict(PC=row['address'], path=owner['path'], field_offset=raw[2]))
        assert actual == offsets
    # Проверка исходных установок базы и шага двух проходов по таблице.
    for first, step, advance in ((0xA7B7, 0xA7BB, 0xA7DC), (0xCB7F, 0xCB83, 0xCBA4)):
        assert code[first]['operation'] == 'LD IX,#F0FD'
        assert code[step]['operation'] == 'LD DE,#0010'
        assert code[advance]['operation'] == 'ADD IX,DE'
    # RestoreItemBounds получает нулевое смещение от уже проверенного GetItemField и переносит HL в IX.
    expected = {0xCBBC:'XOR A', 0xCBBD:'CALL #9EED', 0xCBC0:'PUSH HL', 0xCBC1:'POP IX',
        0xCC39:'POP HL', 0xCC3A:'ADD HL,HL', 0xCC3B:'ADD HL,HL', 0xCC3C:'ADD HL,HL',
        0xCC3D:'ADD HL,HL', 0xCC3E:'EX DE,HL', 0xCC3F:'LD IX,#F0FD', 0xCC43:'ADD IX,DE'}
    for pc, operation in expected.items():
        assert code[pc]['operation'] == operation
    field_offsets = sorted({row['field_offset'] for row in selected})
    residues = {(0xF0FD + offset) & 15 for offset in field_offsets}
    assert residues == {0, 5, 6, 7, 8, 13, 14, 15}
    assert {address & 15 for address in flag_addresses} == {1} and 1 not in residues
    # Полное слово индекса и оборачивание адреса не меняют младшую тетраду назначения.
    for index in range(65536):
        for offset in field_offsets:
            assert ((0xF0FD + 16 * index + offset) & 65535) & 15 in residues
    inventory = {site['PC'] for group in census['groups'] if group['region'] == 'Station'
        and group['kind'] == 'indirect_data' and group['path'] in {row['path'] for row in selected}
        for site in group['sites']}
    assert len(selected) == 20 and inventory == {row['PC'] for row in selected}
    return dict(covered_sites=selected, covered_site_count=20, field_offsets=field_offsets,
        destination_low_nibbles=sorted(residues), Flags_low_nibble=1,
        word_indices_checked=65536, address_cases_checked=524288,
        base_setup_instructions=[code[pc] for pc in sorted(expected)],
        assumptions=['original opcodes and field offsets, table base F0FD and record size 16',
            'live IX remains congruent to F0FD modulo 16 at the listed stores',
            'loop DE remains 16, GetItemField contract and temporary stack word are preserved',
            'no intervening IRQ or external writer corrupts live registers or code'],
        own_indirect_geometry_stores_only=True, stack_and_children_not_covered=True,
        global_Flags_invariant_or_bit3_role_proved=False, CPU_execution=False)


def registration_scalar_domains(code, functions, census, flag_addresses):
    """Собственные записи регистрации при свободной паре и непустом видимом прямоугольнике."""
    owner = next(row for row in functions if row['region'] == 'Station' and row['name'] == 'RegisterItemCells')
    rows = sorted((row for row in code.values() if row['slot'] == owner['slot']
        and owner['offset'] <= row['offset'] < owner['end_offset']), key=lambda row: row['address'])
    stores = [row for row in rows if memory_store_kind(bytes.fromhex(row['hex'])) == 'indirect_data']
    assert len(stores) == 34
    assert [row['operation'] for row in stores[:2]] == ['LD (HL),D', 'LD (HL),E']
    assert all(row['operation'] == 'LD (HL),A' for row in stores[2:])
    body = [row for row in rows if stores[2]['address'] <= row['address'] <= stores[-1]['address']]
    assert [row['operation'] for row in body] == ['LD (HL),A', 'INC L'] * 31 + ['LD (HL),A']
    tail = rows[rows.index(stores[-1]) + 1:]
    assert tail[0]['operation'] == 'ADD HL,DE' and tail[1]['operation'].startswith('DJNZ ')
    assert any(row['operation'] == 'LD HL,#84FF' for row in rows)
    # Геометрическое условие проверяется независимо от наличия кода владельца в ячейках.
    rectangles = 0
    for y in range(24):
        for x in range(32):
            for height in range(1, 25 - y):
                for width in range(1, 33 - x):
                    first = 0x8600 + 32 * y + x
                    last = first + 32 * (height - 1) + width - 1
                    assert 0x8600 <= first <= last <= 0x88FF
                    assert (first & 255) + width - 1 <= 255
                    assert width - 1 + (33 - width) == 32
                    rectangles += 1
    assert rectangles == 158400
    assert not any(0x8500 <= address <= 0x88FF for address in flag_addresses)
    inventory = {site['PC'] for group in census['groups'] if group['region'] == 'Station'
        and group['path'] == owner['path'] and group['kind'] == 'indirect_data' for site in group['sites']}
    assert inventory == {row['address'] for row in stores}
    return dict(covered_sites=[dict(PC=row['address'], operation=row['operation']) for row in stores],
        covered_site_count=34, pair_destination_interval=[0x8500, 0x85FF],
        cell_destination_interval=[0x8600, 0x88FF], nonempty_visible_rectangles_checked=rectangles,
        original_unrolled_body=body, original_row_tail=tail[:2],
        assumptions=['first free index pair exists within 8500..85FF after InvalidateItemIndex',
            'clipped X=0..31,Y=0..23,width=1..32-X,height=1..24-Y',
            'GetCellOwner returns 8600+32*Y+X, row setup sets B=height,DE=33-width',
            'JR skip is 2*(32-width), original code and live registers remain intact'],
        clipping_and_free_slot_existence_not_proved=True, stack_and_children_not_covered=True,
        global_Flags_invariant_or_bit3_role_proved=False, CPU_execution=False)


def low_byte_span_store_domains(code, functions, census, flag_addresses):
    """Развёртки, меняющие только младший байт указателя до последней записи."""
    covered, prefixes = [], []
    for name, count, pointer in (('FillBodyRow', 30, 'DE'), ('DrawSpanRow', 32, 'HL'),
                                  ('XorOutlineRow', 32, 'HL')):
        owner = next(row for row in functions if row['region'] == 'Station' and row['name'] == name)
        rows = sorted((row for row in code.values() if row['slot'] == owner['slot']
            and owner['offset'] <= row['offset'] < owner['end_offset']), key=lambda row: row['address'])
        stores = [row for row in rows if memory_store_kind(bytes.fromhex(row['hex'])) == 'indirect_data']
        assert len(stores) == count
        part = [row for row in rows if stores[0]['address'] <= row['address'] <= stores[-1]['address']]
        addresses = {row['address'] for row in part}
        allowed = ({'LD (DE),A', 'INC E'} if pointer == 'DE' else
                   {'LD (HL),D', 'LD (HL),E', 'LD (HL),C', 'LD (HL),A', 'INC L', 'LD A,(HL)', 'CPL'})
        for index, row in enumerate(part):
            if index:
                previous = part[index - 1]
                assert row['address'] == previous['address'] + len(bytes.fromhex(previous['hex']))
            if row['operation'].startswith('JR '):
                target = re.fullmatch(r'JR #([0-9A-F]{4})', row['operation'])
                assert name == 'DrawSpanRow' and target and int(target[1], 16) in addresses
            else:
                assert row['operation'] in allowed, (name, row['operation'])
        for row in stores:
            assert row['operation'].startswith(f'LD ({pointer}),')
            covered.append(dict(PC=row['address'], path=owner['path'], pointer=pointer))
        prefixes.append(dict(owner=name, original_write_section=part,
            high_byte_unchanged_until_last_store=True))
    # Переполнение INC L либо INC E не переносится в старший байт.
    destinations = set()
    for high in range(0x40, 0x58):
        for low in range(256):
            for step in range(32):
                destinations.add(256 * high + ((low + step) & 255))
    assert destinations == set(range(0x4000, 0x5800))
    assert not destinations.intersection(flag_addresses)
    paths = {row['path'] for row in covered}
    inventory = {site['PC'] for group in census['groups'] if group['region'] == 'Station'
        and group['kind'] == 'indirect_data' and group['path'] in paths for site in group['sites']}
    assert len(covered) == 94 and inventory == {row['PC'] for row in covered}
    return dict(covered_sites=covered, covered_site_count=94, write_sections=prefixes,
        destination_interval_inclusive=[0x4000, 0x57FF], initial_high_bytes=[0x40, 0x57],
        initial_low_bytes_checked=256, low_byte_steps_checked=32,
        assumptions=['H for HL writers or D for DE writer is 40..57 at the selected write-section entry',
            'original listed instructions, only valid forward span skips within the unrolled body',
            'external code and interrupts do not corrupt live pointers or executable bytes'],
        correct_screen_geometry_and_caller_entry_not_proved=True,
        post_store_tail_stack_and_callers_excluded=True,
        global_Flags_invariant_or_bit3_role_proved=False, CPU_execution=False)


def rectangle_scalar_store_domains(code, functions, census, flag_addresses):
    """Полная заливка непустого прямоугольника, помещающегося в bitmap."""
    owner = next(row for row in functions if row['region'] == 'Station' and row['name'] == 'FillRectangle')
    rows = sorted((row for row in code.values() if row['slot'] == owner['slot']
        and owner['offset'] <= row['offset'] < owner['end_offset']), key=lambda row: row['address'])
    stores = [row for row in rows if memory_store_kind(bytes.fromhex(row['hex'])) == 'indirect_data']
    assert len(stores) == 32 and all(row['operation'] == 'LD (HL),A' for row in stores)
    body = [row for row in rows if stores[0]['address'] <= row['address'] <= stores[-1]['address']]
    assert [row['operation'] for row in body] == ['LD (HL),A', 'INC L'] * 31 + ['LD (HL),A']
    pixel = next(row['address'] for row in rows if row['operation'] == 'LD B,L')
    char = next(row['address'] for row in rows if row['operation'] == 'LD C,#08')
    tail = rows[rows.index(stores[-1]) + 1:]
    target = next(row['address'] for row in tail if row['operation'] == 'DEC D')
    assert [row['operation'] for row in tail] == ['INC L', 'LD L,B', 'INC H', 'DEC C',
        f'JP NZ,#{pixel:04X}', 'LD A,L', 'ADD A,#20', 'LD L,A', f'JR C,#{target:04X}',
        'LD A,H', 'SUB #08', 'LD H,A', 'DEC D', f'JP NZ,#{char:04X}', 'POP BC', 'POP HL', 'RET']
    def ula(y, x):
        return 0x4000 + 2048 * (y // 64) + 256 * (y & 7) + 32 * ((y // 8) & 7) + x
    # Один полный восьмистрочный шаг исходного алгоритма сопоставляется с независимой формулой.
    for y in range(24):
        for x in range(32):
            address = ula(8 * y, x)
            high, low = divmod(address, 256)
            for pixel_row in range(8):
                assert 256 * high + low == ula(8 * y + pixel_row, x)
                high += 1
            total = low + 32
            low = total & 255
            if total < 256:
                high -= 8
            assert high * 256 + low == ula(8 * (y + 1), x)
    rectangles = 0
    for y in range(24):
        for x in range(32):
            for height in range(1, 25 - y):
                for width in range(1, 33 - x):
                    assert x + width <= 32 and y + height <= 24
                    for phase in range(8):
                        assert 0x4000 <= ula(8 * y + phase, x) <= 0x57FF
                        assert 0x4000 <= ula(8 * (y + height - 1) + phase, x + width - 1) <= 0x57FF
                    rectangles += 1
    assert rectangles == 158400 and not any(0x4000 <= address <= 0x57FF for address in flag_addresses)
    inventory = {site['PC'] for group in census['groups'] if group['region'] == 'Station'
        and group['path'] == owner['path'] and group['kind'] == 'indirect_data' for site in group['sites']}
    assert inventory == {row['address'] for row in stores}
    return dict(covered_sites=[dict(PC=row['address']) for row in stores], covered_site_count=32,
        original_body=body, original_tail=tail, char_steps_checked=768, rectangles_checked=rectangles,
        destination_interval_inclusive=[0x4000, 0x57FF],
        assumptions=['X=0..31,Y=0..23,width=1..32-X,height=1..24-Y',
            'original ULA tables, initial HL=ULA(8*Y,X), skip=2*(32-width)',
            'original code, counters C=8 and D=height, live registers remain intact'],
        caller_geometry_and_initial_table_setup_not_proved=True,
        stack_and_absolute_setup_stores_excluded=True, CPU_execution=False,
        global_Flags_invariant_or_bit3_role_proved=False)


def scroll_clear_scalar_domains(code, functions, census, flag_addresses):
    """Адресная проекция трёх циклов, включая до 256 строк, при неизменных командах."""
    owner = next(row for row in functions if row['region'] == 'Station' and row['name'] == 'ClearScrollWindowBody')
    rows = sorted((row for row in code.values() if row['slot'] == owner['slot']
        and owner['offset'] <= row['offset'] < owner['end_offset']), key=lambda row: row['address'])
    assert any(row['operation'] == 'LD E,#07' for row in rows)
    covered, loops = [], []
    for start, end in ((0xC74D, 0xC7AB), (0xC7AB, 0xC804), (0xC804, 0xC85E)):
        part = [row for row in rows if start <= row['address'] < end]
        split = next(i for i, row in enumerate(part) if row['operation'] == 'LD L,C')
        body, tail = part[:split], part[split:]
        assert body[0]['operation'] == 'LD C,L'
        for row in body:
            if row['operation'].startswith('JR '):
                target = re.fullmatch(r'JR #([0-9A-F]{4})', row['operation'])
                assert target and int(target[1], 16) in {r['address'] for r in body}
            else:
                assert row['operation'] in {'LD C,L','LD A,(HL)','AND B','AND #07','LD (HL),A','INC L','XOR A'}
        next_row = next(row['address'] for row in tail if row['operation'] == 'DEC D')
        assert [r['operation'] for r in tail] == ['LD L,C','INC H','LD A,H','AND E',
            f'JP NZ,#{next_row:04X}','LD A,L','ADD A,#20','LD L,A',f'JR C,#{next_row:04X}',
            'LD A,H','SUB #08','LD H,A','DEC D',f'JP NZ,#{start:04X}','RET']
        stores = [row for row in body if row['operation'] == 'LD (HL),A']
        covered.extend(dict(PC=row['address']) for row in stores)
        loops.append(dict(start=start, stores=len(stores), original_body=body, original_tail=tail))
    assert [row['stores'] for row in loops] == [32,31,31]
    # Байт D=0 задаёт 256 проходов, любой другой задаёт не больше этого числа.
    high_bytes = set()
    for y in range(192):
        for column in range(32):
            address = 0x4000 + 2048*(y//64) + 256*(y&7) + 32*((y//8)&7) + column
            high, low = divmod(address,256)
            for step in range(256):
                expected_y = y + step
                expected = 0x4000 + 2048*(expected_y//64) + 256*(expected_y&7) + 32*((expected_y//8)&7) + column
                assert 256*high+low == expected
                high_bytes.add(high)
                high += 1
                if high & 7 == 0:
                    total = low+32
                    low = total & 255
                    if total < 256:
                        high -= 8
    assert min(high_bytes)==0x40 and max(high_bytes)==0x77
    assert not any(address >> 8 in high_bytes for address in flag_addresses)
    inventory = {site['PC'] for group in census['groups'] if group['region']=='Station'
        and group['path']==owner['path'] and group['kind']=='indirect_data' for site in group['sites']}
    assert len(covered)==94 and inventory=={row['PC'] for row in covered}
    return dict(covered_sites=covered,covered_site_count=94,loops=loops,
        starting_pixel_rows=192,starting_columns=32,maximum_row_iterations=256,
        destination_envelope_inclusive=[0x4000,0x77FF],bitmap_limit_not_claimed=True,
        assumptions=['initial HL is an original ULA address for pixel Y=0..191,column=0..31',
            'E=7 and live row counter/pointers remain intact, valid skips inside each body',
            'all executable instructions remain unchanged even if destination overlaps code'],
        execution_after_corruption_of_code_not_proved=True, setup_stack_and_IRQ_excluded=True,
        global_Flags_invariant_or_bit3_role_proved=False,CPU_execution=False)


def fixed_fill_seed_domains(code, functions, census, flag_addresses):
    """Первые байты трёх фиксированных заполнений, отдельно от уже учтённых LDIR."""
    selected = []
    for name, base, count, store, saved in (
            ('ClearWorkspace', 0x8600, 768, 'LD (HL),L', True),
            ('ResetIndexTable', 0x8500, 128, 'LD (HL),#FF', True),
            ('ClearMarketRows', 0x9555, 60, 'LD (HL),#00', False)):
        owner = next(row for row in functions if row['region']=='Station' and row['name']==name)
        rows = sorted((row for row in code.values() if row['slot']==owner['slot']
            and owner['offset']<=row['offset']<owner['end_offset']),key=lambda row:row['address'])
        expected = (['PUSH HL','PUSH DE','PUSH BC'] if saved else []) + [
            f'LD HL,#{base:04X}', f'LD DE,#{base+1:04X}', f'LD BC,#{count-1:04X}', store, 'LDIR'] + (
            ['POP BC','POP DE','POP HL'] if saved else []) + ['RET']
        assert [row['operation'] for row in rows] == expected
        sites = [row for row in rows if memory_store_kind(bytes.fromhex(row['hex']))=='indirect_data']
        assert len(sites)==1 and base not in flag_addresses
        selected.append(dict(PC=sites[0]['address'],path=owner['path'],destination=base,
                             original_instructions=rows,following_LDIR_count=count-1))
    inventory = {site['PC'] for group in census['groups'] if group['region']=='Station'
        and group['kind']=='indirect_data' and group['path'] in {row['path'] for row in selected}
        for site in group['sites']}
    assert inventory=={row['PC'] for row in selected}
    return dict(covered_sites=selected,covered_site_count=3,
        normal_entry_and_unchanged_instructions_required=True,
        only_first_scalar_byte_covered=True,block_and_stack_writes_not_counted_again=True,
        global_Flags_invariant_or_bit3_role_proved=False,CPU_execution=False)


def vertical_outline_store_domains(code, functions, census, flag_addresses):
    """Восемь XOR-записей вертикальной грани при положительной экранной высоте."""
    owner = next(row for row in functions if row['region']=='Station' and row['name']=='XorOutlineColumn')
    rows = sorted((row for row in code.values() if row['slot']==owner['slot']
        and owner['offset']<=row['offset']<owner['end_offset']),key=lambda row:row['address'])
    expected = ['PUSH HL','LD C,D','LD B,#80'] + ['LD A,B','XOR (HL)','LD (HL),A','INC H']*8 + [
        'LD A,L','ADD A,#20','LD L,A','JR C,#C620','LD A,H','SUB #08','LD H,A',
        'DEC C','JP NZ,#C5F6','POP HL','RET']
    assert [row['operation'] for row in rows] == expected
    stores = [row for row in rows if row['operation']=='LD (HL),A']
    assert len(stores)==8
    def ula(y,x):
        return 0x4000+2048*(y//64)+256*(y&7)+32*((y//8)&7)+x
    cases, destinations = 0,set()
    # Высота задаётся до нижней границы, ноль не подменяется пустым прямоугольником.
    for y in range(24):
        for x in range(32):
            for height in range(1,25-y):
                high,low = divmod(ula(8*y,x),256)
                for cell in range(height):
                    for pixel in range(8):
                        address = high*256+low
                        assert address==ula(8*(y+cell)+pixel,x)
                        destinations.add(address)
                        high+=1
                    total=low+32
                    low=total&255
                    if total<256:
                        high-=8
                assert high*256+low==ula(8*(y+height),x)
                cases+=1
    assert cases==9600 and destinations==set(range(0x4000,0x5800))
    assert not destinations.intersection(flag_addresses)
    inventory={site['PC'] for group in census['groups'] if group['region']=='Station'
        and group['path']==owner['path'] and group['kind']=='indirect_data' for site in group['sites']}
    assert inventory=={row['address'] for row in stores}
    return dict(covered_sites=[dict(PC=row['address']) for row in stores],covered_site_count=8,
        original_instructions=rows,valid_column_height_cases=cases,
        destination_interval_inclusive=[0x4000,0x57FF],mask_value_does_not_choose_addresses=True,
        assumptions=['HL=ULA(8*Y,X),X=0..31,Y=0..23,height D=1..24-Y',
            'original code and branch targets, mask byte may vary independently',
            'no intervention corrupts live registers, saved HL or code'],
        zero_height_and_out_of_screen_geometry_excluded=True,
        own_stack_writes_and_callers_excluded=True,CPU_execution=False,
        global_Flags_invariant_or_bit3_role_proved=False)


def background_scalar_store_domains(code, functions, census, flag_addresses):
    """Собственные пиксельные и атрибутная записи при сохранном протоколе обхода 768 ячеек."""
    owner = next(row for row in functions if row['region']=='Station' and row['name']=='RestoreBackground')
    rows = sorted((row for row in code.values() if row['slot']==owner['slot']
        and owner['offset']<=row['offset']<owner['end_offset']),key=lambda row:row['address'])
    stores=[row for row in rows if memory_store_kind(bytes.fromhex(row['hex']))=='indirect_data']
    assert len(stores)==9
    assert [row['operation'] for row in stores]==['LD (DE),A']*8+['LD (HL),C']
    tile=[row for row in rows if stores[0]['address']-2<=row['address']<=stores[7]['address']]
    expected=[]
    for pixel in range(8):
        expected+=['LD A,(BC)','INC C' if pixel<7 else 'INC BC','LD (DE),A']
        if pixel<7:expected+=['INC D']
    assert [row['operation'] for row in tile]==expected
    attribute_index=rows.index(stores[8])
    assert rows[attribute_index-1]['operation']=='EXX'
    assert [row['operation'] for row in rows[attribute_index+1:attribute_index+4]]==['INC HL','INC DE','EXX']
    assert any(row['operation']=='LD HL,#5800' for row in rows)
    assert any(row['operation']=='LD DE,#4000' for row in rows)
    pixels,attributes=set(),set()
    for cell in range(768):
        y,column=divmod(cell,32)
        first=0x4000+2048*(y//8)+32*(y&7)+column
        high,low=divmod(first,256)
        for pixel in range(8):
            address=high*256+low
            expected=0x4000+2048*((8*y+pixel)//64)+256*((8*y+pixel)&7)+32*(((8*y+pixel)//8)&7)+column
            assert address==expected
            pixels.add(address);high+=1
        attributes.add(0x5800+cell)
    assert pixels==set(range(0x4000,0x5800)) and attributes==set(range(0x5800,0x5B00))
    assert not (pixels|attributes).intersection(flag_addresses)
    inventory={site['PC'] for group in census['groups'] if group['region']=='Station'
        and group['path']==owner['path'] and group['kind']=='indirect_data' for site in group['sites']}
    assert inventory=={row['address'] for row in stores}
    return dict(covered_sites=[dict(PC=row['address'],operation=row['operation']) for row in stores],
        covered_site_count=9,cells_checked=768,pixel_interval=[0x4000,0x57FF],attribute_interval=[0x5800,0x5AFF],
        original_copy_tile_instructions=tile,skipped_tiles_cannot_add_pixel_stores=True,
        assumptions=['copy branch receives DE=ULA(8*(cell//32),cell%32),cell=0..767',
            'attribute store receives alternative HL=5800+cell through EXX',
            'original pointer advance protocol, code and registers remain intact'],
        full_loop_protocol_and_children_not_reproved=True,stack_and_IRQ_excluded=True,
        global_Flags_invariant_or_bit3_role_proved=False,CPU_execution=False)


def geometry_commit_store_domains(code, functions, census):
    """Четыре записи геометрии через восстановленный из кадра указатель Record."""
    sites=[]
    prefixes=[]
    for name,start,expected,offsets in (
        ('TrackItemGeometry',0xC9C3,['POP HL','EX (SP),HL','POP HL','EX (SP),HL',
            'LD (HL),C','INC HL','LD (HL),B'],[0,1]),
        ('ResizeGeometry',0xCAE3,['POP HL','EX (SP),HL','POP HL','EX (SP),HL',
            'INC HL','INC HL','LD A,(HL)','LD (HL),E','INC HL','LD (HL),D'],[2,3])):
        prefix=[];pc=start
        for operation in expected:
            row=code[pc];assert row['operation']==operation
            prefix.append(row);pc+=len(bytes.fromhex(row['hex']))
        stores=[row for row in prefix if row['operation'].startswith('LD (HL),')]
        assert len(stores)==2
        for row,offset in zip(stores,offsets):
            assert ((0xF0FD+offset)&15)!=1
            sites.append(dict(PC=row['address'],owner=name,field_offset=offset))
        prefixes.append(dict(owner=name,original_commit_instructions=prefix))
    paths={row['path'] for row in functions if row['region']=='Station'
        and row['name'] in ('TrackItemGeometry','ResizeGeometry')}
    inventory={site['PC'] for group in census['groups'] if group['region']=='Station'
        and group['path'] in paths and group['kind']=='indirect_data' for site in group['sites']}
    assert inventory=={row['PC'] for row in sites}
    return dict(covered_sites=sites,covered_site_count=4,commit_prefixes=prefixes,
        reused_residue_formula='(F0FD+16*index+field_offset) modulo 65536, offsets 0..3 exclude Flags +4',
        assumptions=['Record frame word is F0FD+16*index modulo 65536',
            'documented frame layout and POP/EX sequence are intact, live HL is not externally corrupted'],
        frame_origin_and_stack_exchange_destinations_not_proved=True,
        CPU_execution=False,global_Flags_invariant_or_bit3_role_proved=False)


def save_name_scalar_store_domains(code, functions, census, flag_addresses):
    """Фиксированный адрес символа имени не зависит от полного байта номера слота."""
    selected=[]
    for name,start in (('HandleSaveSlotAction',0x7446),('HandleLoadSlotAction',0x74BA)):
        pc=start;prefix=[]
        for operation in ('ADD A,#30','LD HL,#7534','LD (HL),A'):
            row=code[pc];assert row['operation']==operation
            prefix.append(row);pc+=len(bytes.fromhex(row['hex']))
        owner=next(row for row in functions if row['region']=='Station' and row['name']==name)
        inventory=[site for group in census['groups'] if group['region']=='Station'
            and group['path']==owner['path'] and group['kind']=='indirect_data' for site in group['sites']]
        assert len(inventory)==1 and inventory[0]['PC']==prefix[-1]['address']
        selected.append(dict(PC=prefix[-1]['address'],path=owner['path'],destination=0x7534,
            original_prefix=prefix))
    assert 0x7534 not in flag_addresses
    outputs=[(value+0x30)&255 for value in range(256)]
    assert len(set(outputs))==256 and outputs[255]==0x2F
    return dict(covered_sites=selected,covered_site_count=2,destination=0x7534,
        full_slot_byte_values_checked=256,byte_formula='(slot+30hex) modulo 256',
        invalid_slot_does_not_change_destination=True,
        assumptions=['original ADD/LD/LD instructions, no intervention corrupts HL before the store'],
        branch_reachability_and_valid_slot_range_not_proved=True,
        remaining_save_load_DOS_and_stack_effects_excluded=True,CPU_execution=False,
        global_Flags_invariant_or_bit3_role_proved=False)


def secondary_map_edit_store_domains(census, evidence, digest, flag_addresses):
    """Семь скалярных записей из существующего условного доказательства границ списка B."""
    assert evidence['passed'] and evidence['base']==0x993D and evidence['physical_end']==0x996F
    assert evidence['maximum_own_list_write_address']==0x996E
    assert evidence['own_edit_body_writes_preserve_physical_end_under_preconditions']
    paths={body['path'] for body in evidence['bodies']}
    for body in evidence['bodies']:
        assert sha256((ROOT/body['path']).read_bytes()).hexdigest()==body['source_sha256']
    selected=[dict(PC=site['PC'],path=group['path'],operation=site['operation'])
        for group in census['groups'] if group['region']=='Station'
        and group['path'] in paths and group['kind']=='indirect_data' for site in group['sites']]
    assert len(selected)==7 and len({row['PC'] for row in selected})==7
    assert Counter(row['operation'] for row in selected)=={
        'LD (HL),E':2,'LD (HL),D':2,'LD (HL),A':1,'LD (HL),#FF':2}
    assert not any(0x993D<=address<=0x996E for address in flag_addresses)
    return dict(covered_sites=selected,covered_site_count=7,destination_interval=[0x993D,0x996E],
        producer_report='Tools/Disasm/Reports/SecondaryPointEditBoundsInspection.json',
        producer_report_sha256=digest,producer_source_sha256=evidence['source_script_sha256'],
        assumptions=evidence['preconditions'],
        initial_SAVE5_zero_marker_not_covered=True,
        block_transfers_not_counted_again=True,full_game_cursor_and_end_invariant_not_proved=True,
        CPU_execution=False,global_Flags_invariant_or_bit3_role_proved=False)


def primary_map_edit_store_domains(code, functions, census, flag_addresses):
    """Вставка и удаление в десяти физических слотах первого списка при сохранном конце."""
    selected=[];proofs=[]
    for name in ('ToggleStoredMapPoint','RemoveFoundStoredPoint'):
        owner=next(row for row in functions if row['region']=='Station' and row['name']==name)
        rows=sorted((row for row in code.values() if row['slot']==owner['slot']
            and owner['offset']<=row['offset']<owner['end_offset']),key=lambda row:row['address'])
        stores=[row for row in rows if memory_store_kind(bytes.fromhex(row['hex']))=='indirect_data']
        if name=='ToggleStoredMapPoint':
            assert [row['operation'] for row in stores]==['LD (HL),E','LD (HL),D','LD (HL),E','LD (HL),D','LD (HL),A']
            first=rows.index(stores[0])-1
            part=rows[first:]
            assert [row['operation'] for row in part]==['LD DE,(#9844)','LD (HL),E','INC HL',
                'LD (HL),D','INC HL','LD DE,(#9846)','LD (HL),E','INC HL','LD (HL),D',
                'INC HL','LD A,(#9848)','LD (HL),A']
            assert any(row['operation']=='LD HL,#990A' for row in rows)
            assert any(row['operation']=='LD BC,#0005' for row in rows)
        else:
            assert len(stores)==1
            part=rows
            assert [row['operation'] for row in rows[:-1]]==['DEC DE','DEC DE','DEC DE','LD A,#FF','LD (DE),A']
            assert rows[-1]['operation'].startswith('JR ')
        proofs.append(dict(owner=name,original_store_section=part))
        selected.extend(dict(PC=row['address'],path=owner['path']) for row in stores)
    bounds=[]
    for index in range(10):
        start=0x990A+5*index
        assert start+4<0x993C
        assert (start+3)-3==start
        assert not set(range(start,start+5)).intersection(flag_addresses)
        bounds.append(dict(slot=index,first=start,last=start+4,found_DE=start+3))
    paths={row['path'] for row in selected}
    inventory={site['PC'] for group in census['groups'] if group['region']=='Station'
        and group['path'] in paths and group['kind']=='indirect_data' for site in group['sites']}
    assert len(selected)==6 and inventory=={row['PC'] for row in selected}
    return dict(covered_sites=selected,covered_site_count=6,physical_slot_bounds=bounds,
        original_store_sections=proofs,destination_interval=[0x990A,0x993B],
        assumptions=['negative non-FF end remains at or before 993C on the five-byte search stride',
            'insertion uses a genuine FF slot before that end, deletion receives DE=slot+3',
            'original instructions and live pointers remain intact'],
        actual_game_end_marker_and_search_result_provenance_not_proved=True,
        initial_SAVE5_zero_end_not_covered=True,children_refresh_and_stack_excluded=True,
        CPU_execution=False,global_Flags_invariant_or_bit3_role_proved=False)


def random_state_store_domains(code, functions, census, flow, flag_addresses):
    """Три записи генератора при входе через семь исходных фиксированных обёрток."""
    wrappers={0xA87F:0xA8AF,0xA886:0xA8AC,0xA88D:0xA8B8,0xA894:0xA8BB,
              0xA89B:0xA8BE,0xA8A2:0xA8B2,0xA8A9:0xA8B5}
    references=[]
    for region in flow:
        for row in region['instructions']:
            if re.fullmatch(r'(?:CALL|JP) (?:[A-Z]+,)?#A8C1',row['operation']):
                references.append((region['name'],row['address']))
    assert set(references)=={('Station',pc) for pc in wrappers} and len(references)==7
    for pc,base in wrappers.items():
        assert code[pc-4]['operation']=='EXX'
        assert code[pc-3]['operation']==f'LD HL,#{base:04X}'
        assert code[pc]['operation']=='JP #A8C1'
        assert not set(range(base,base+3)).intersection(flag_addresses)
    owner=next(row for row in functions if row['region']=='Station' and row['name']=='StepRandomState')
    rows=sorted((row for row in code.values() if row['slot']==owner['slot']
        and owner['offset']<=row['offset']<owner['end_offset']),key=lambda row:row['address'])
    ops=[row['operation'] for row in rows]
    assert ops[:6]==['LD C,(HL)','INC HL','LD B,(HL)','INC HL','LD A,(HL)','PUSH HL']
    first=ops.index('POP HL')
    assert not any(op.startswith(('PUSH ','POP ','CALL ','JP ','JR ','RST ','EX (SP)',
        'LD SP,','INC SP','DEC SP')) for op in ops[6:first])
    assert ops[first:]==['POP HL','LD (HL),A','DEC HL','LD (HL),D','DEC HL',
        'LD (HL),E','PUSH DE','EXX','POP HL','RET']
    stores=[row for row in rows if memory_store_kind(bytes.fromhex(row['hex']))=='indirect_data']
    assert len(stores)==3
    paths={owner['path']}
    inventory={site['PC'] for group in census['groups'] if group['region']=='Station'
        and group['path'] in paths and group['kind']=='indirect_data' for site in group['sites']}
    assert inventory=={row['address'] for row in stores}
    return dict(covered_sites=[dict(PC=row['address']) for row in stores],covered_site_count=3,
        wrapper_bases=[dict(JP=pc,HL=base) for pc,base in wrappers.items()],
        destination_interval=[0xA8AC,0xA8C0],original_generator_instructions=rows,
        assumptions=['entry through one of the seven verified wrappers with original constants',
            'saved base+2 word survives PUSH HL,POP HL and executable code remains intact'],
        arbitrary_direct_HL_and_computed_calls_not_excluded=True,
        own_stack_writes_not_covered=True,CPU_execution=False,
        global_Flags_invariant_or_bit3_role_proved=False)


def draw_list_opcode_store_domains(code, functions, census, disk, entries, flag_addresses, flow):
    """Два писателя опкода при списке из исходных 46 адресов DrawHandler."""
    table=disk[entries[4]['offset']+0x90FD:entries[4]['offset']+0x90FD+46*16+1]
    assert len(table)==737 and table[-1]==0x80
    # Фактический загрузчик читает DrawHandler по +12/+13, по +6/+7 находится EventHandler.
    boot={row['address']:row for phase in flow if phase['name']=='StationBoot'
        for row in phase['instructions']}
    assert boot[0x4267]['operation']=='LD L,(IX+#0C)'
    assert boot[0x426A]['operation']=='LD H,(IX+#0D)'
    handlers=[int.from_bytes(table[16*index+12:16*index+14],'little') for index in range(46)]
    assert len(set(handlers))==46 and all(0x4000<=target<0xC000 for target in handlers)
    assert all(code[target]['operation']=='LD HL,#0000' for target in handlers)
    assert not set(handlers).intersection(flag_addresses)
    selected=[];bodies=[]
    for name,byte in (('DisableDrawList',0xC9),('EnableDrawList',0x21)):
        owner=next(row for row in functions if row['region']=='Station' and row['name']==name)
        rows=sorted((row for row in code.values() if row['slot']==owner['slot']
            and owner['offset']<=row['offset']<owner['end_offset']),key=lambda row:row['address'])
        assert [row['operation'] for row in rows]==['LD A,(HL)','LD E,A','INC HL','LD A,(HL)',
            'DEC A','RET Z','INC A','INC HL','LD D,A',f'LD A,#{byte:02X}',
            'LD (DE),A',f"JP #{owner['address']:04X}"]
        store=next(row for row in rows if row['operation']=='LD (DE),A')
        selected.append(dict(PC=store['address'],path=owner['path'],written_opcode=byte))
        bodies.append(dict(owner=name,original_instructions=rows))
    paths={row['path'] for row in selected}
    inventory={site['PC'] for group in census['groups'] if group['region']=='Station'
        and group['path'] in paths and group['kind']=='indirect_data' for site in group['sites']}
    assert inventory=={row['PC'] for row in selected}
    return dict(covered_sites=selected,covered_site_count=2,handler_values=handlers,
        draw_handler_field_offset=12,event_handler_field_offset=6,
        loader_field_reads=[boot[0x4267],boot[0x426A]],
        original_handler_entries=[code[target] for target in handlers],
        original_interface_table_sha256=sha256(table).hexdigest(),original_bodies=bodies,
        assumptions=['all list pointers before high-byte-01 terminator belong to the original 46 DrawHandler values',
            'original loop code, list bytes and live registers remain intact'],
        runtime_handler_binding_and_termination_invariant_not_proved=True,
        arbitrary_list_pointer_can_target_Flags=True,CPU_execution=False,
        global_Flags_invariant_or_bit3_role_proved=False)


def sprite_line_table_store_domains(code, census, flag_addresses):
    """Проекция адресного HL трёх записей построителя, без исполнения CPU."""
    rows=sorted((row for pc,row in code.items() if 0x6322<=pc<0x6364),
        key=lambda row:row['address'])
    expected=bytes.fromhex(
        '7bc6085f7ac6106f268256247e246b865fe61f087be6e05f2100c9'
        '72247325147ae607c252637bc6205f38047ad608572c20e8242408'
        '0608772c10fc3c2c2d20f5c9')
    assert b''.join(bytes.fromhex(row['hex']) for row in rows)==expected
    selected=[dict(PC=pc,path='Source/Station/BuildSpriteLineTable.asm')
        for pc in (0x633D,0x633F,0x635A)]
    inventory={site['PC'] for group in census['groups']
        if group['region']=='Station' and group['path']==selected[0]['path']
        and group['kind']=='indirect_data' for site in group['sites']}
    assert inventory=={row['PC'] for row in selected}
    # Проекция сохраняет только H и L, ни одна ветвь продвижения DE их не меняет.
    high,low=0xC9,0
    destinations={pc:[] for pc in inventory}
    for _ in range(256):
        destinations[0x633D].append(high*256+low)
        high=(high+1)&255
        destinations[0x633F].append(high*256+low)
        high=(high-1)&255
        low=(low+1)&255
    assert (high,low)==(0xC9,0)
    high=(high+2)&255
    for _ in range(32):
        for _ in range(8):
            destinations[0x635A].append(high*256+low)
            low=(low+1)&255
        low=(low+1)&255
        low=(low-1)&255
    assert (high,low)==(0xCB,0)
    for pc,start in ((0x633D,0xC900),(0x633F,0xCA00),(0x635A,0xCB00)):
        assert destinations[pc]==list(range(start,start+256))
        assert not set(destinations[pc]).intersection(flag_addresses)
    return dict(covered_sites=selected,covered_site_count=3,
        original_body_sha256=sha256(expected).hexdigest(),
        address_projection={f'{pc:04X}':values for pc,values in sorted(destinations.items())},
        independent_of_initial_DE_and_table_contents=True,
        assumptions=['normal entry at 6322, original instructions remain intact',
            'no IRQ/NMI or external register modification during the routine'],
        CPU_execution=False,stack_destination_domain_proved=False,
        global_Flags_invariant_or_bit3_role_proved=False)


def invalidate_index_store_domain(code, census, flag_addresses):
    """Адрес записи при любом первом совпадении или отсутствии индексной пары."""
    rows=sorted((row for pc,row in code.items() if 0xBE91<=pc<0xBEAE),
        key=lambda row:row['address'])
    expected=bytes.fromhex('e52100857e2cbb28062cc295bee1c97eba28062cc295bee1c936ffe1c9')
    assert b''.join(bytes.fromhex(row['hex']) for row in rows)==expected
    path='Source/Station/InvalidateItemIndex.asm'
    inventory={site['PC'] for group in census['groups']
        if group['region']=='Station' and group['path']==path
        and group['kind']=='indirect_data' for site in group['sites']}
    assert inventory=={0xBEAA}
    # Обе ветви несовпадения делают два INC L от начала пары, H не изменяется.
    pair_start=0
    destinations=[]
    transitions=[]
    for index in range(128):
        assert pair_start==2*index
        high_offset=(pair_start+1)&255
        destinations.append(0x8500+high_offset)
        next_low=(high_offset+1)&255
        transitions.append(dict(pair=index,low_mismatch_next_L=next_low,
            high_mismatch_next_L=next_low,continue_search=next_low!=0))
        pair_start=next_low
    assert pair_start==0
    assert destinations==list(range(0x8501,0x8600,2))
    assert not set(destinations).intersection(flag_addresses)
    return dict(covered_sites=[dict(PC=0xBEAA,path=path)],covered_site_count=1,
        original_body_sha256=sha256(expected).hexdigest(),
        possible_store_addresses=destinations,mismatch_transitions=transitions,
        no_match_path_has_no_scalar_store=True,
        independent_of_table_contents_and_input_DE=True,
        assumptions=['normal entry at BE91, original instructions remain intact',
            'no IRQ/NMI or external register modification during the search'],
        CPU_execution=False,stack_destination_domain_proved=False,
        first_half_only_initialization_explained=False,
        global_Flags_invariant_or_bit3_role_proved=False)


def settings_label_store_domains(code, census, flow, disk, entries, flag_addresses):
    """Четыре места записи при двух исходных подписях и их прямых входах."""
    bodies=[]
    for lo,hi,hex_body in (
        (0xA163,0xA191,'e50aa72827c51afe7f3004c6301816fe803e4e28101afe813e5928091a47131a4f1bcd4aa11313c1020318d5e1c9'),
        (0xA191,0xA1CD,'e50aa72835d61d87c6ac6f3e96ce00671afe7f38142819fe8230150afe593e81280a0afe4e3e8028030ad630121318067e1213237e12130318c7e1c9')):
        rows=sorted((row for pc,row in code.items() if lo<=pc<hi),key=lambda row:row['address'])
        assert b''.join(bytes.fromhex(row['hex']) for row in rows)==bytes.fromhex(hex_body)
        bodies.append(dict(entry=lo,sha256=sha256(bytes.fromhex(hex_body)).hexdigest()))
    references=[]
    expected_refs={('StationBoot',0x4248):(0x9728,0x99AE,'CALL #A163'),
        ('StationBoot',0x4251):(0x9736,0x99C8,'CALL #A163'),
        ('Station',0x6AFF):(0x9728,0x99AE,'JP #A191'),
        ('Station',0x75AF):(0x9736,0x99C8,'JP #A191')}
    for phase in flow:
        rows={row['address']:row for row in phase['instructions']}
        for pc,row in rows.items():
            if row['operation'] not in ('CALL #A163','JP #A163','CALL #A191','JP #A191'):
                continue
            bc,de,operation=expected_refs[(phase['name'],pc)]
            assert row['operation']==operation
            assert rows[pc-6]['operation']==f'LD BC,#{bc:04X}'
            assert rows[pc-3]['operation']==f'LD DE,#{de:04X}'
            references.append(dict(region=phase['name'],PC=pc,BC=bc,DE=de,operation=operation))
    assert len(references)==4
    # LookupMatrixKey не меняет DE, BC вызывающего обхода защищён PUSH/POP.
    lookup=[row for pc,row in sorted(code.items()) if 0xA14A<=pc<0xA163]
    assert [row['operation'] for row in lookup]==['LD HL,#96AA','INC HL','INC HL',
        'LD A,(HL)','CP B','JR NZ,#A14D','INC HL','LD A,(HL)','DEC HL',
        'CP C','JR NZ,#A14D','LD BC,#6954','ADD HL,BC','LD A,L','SRL A','ADD A,#1D','RET']
    profiles=[]
    for text,settings,length in ((0x9728,0x99AE,13),(0x9736,0x99C8,43)):
        start=entries[4]['offset']+text-0x6000
        original=disk[start:start+length+1]
        assert len(original)==length+1 and original[-1]==0 and 0 not in original[:-1]
        format_dest=list(range(text,text+length))
        value_dest=list(range(settings,settings+2*length,2))
        mask_dest=[address+1 for address in value_dest]
        for addresses in (format_dest,value_dest,mask_dest):
            assert not set(addresses).intersection(flag_addresses)
        profiles.append(dict(text=text,settings=settings,maximum_characters=length,
            original_text_sha256=sha256(original).hexdigest(),
            format_destinations=format_dest,parse_value_destinations=value_dest,
            parse_key_mask_destinations=mask_dest))
    selected=[]
    for group in census['groups']:
        if group['region']=='Station' and group['kind']=='indirect_data' and group['path'] in (
            'Source/Station/FormatSettingsLabel.asm','Source/Station/ParseSettingsLabel.asm'):
            selected.extend(dict(PC=site['PC'],path=group['path']) for site in group['sites'])
    assert {row['PC'] for row in selected}=={0xA18B,0xA1BD,0xA1C2,0xA1C6}
    return dict(covered_sites=selected,covered_site_count=4,original_bodies=bodies,
        direct_entry_references=references,profiles=profiles,
        assumptions=['entry through one of the four verified literal references',
            'text still has a zero terminator no later than its original terminator',
            'original code and saved BC/HL stack frames remain intact, no IRQ/NMI interference',
            'source text, settings array and active stack do not overlap'],
        lookup_may_fail_to_return=True,arbitrary_BC_DE_can_target_Flags=True,
        computed_entries_and_global_text_termination_invariant_proved=False,
        CPU_execution=False,global_Flags_invariant_or_bit3_role_proved=False)


def move_draw_item_scalar_domains(code, census, flag_addresses):
    """Восемь записей списка при фиксированной базе и длине до 64 указателей."""
    rows=sorted((row for pc,row in code.items() if 0xBE38<=pc<0xBE91),
        key=lambda row:row['address'])
    expected=bytes.fromhex('d5c5e52aa69c4e234605283b0423030abbc23ebe030abac23ebe0b0be5d5c5545d1b1b018000edb0c1d1e12b2baf235e233c1dc266be3d36012336012b2b702b716069c1c1d1c9c1702b71232336012336016069c1d1af3cc9')
    assert b''.join(bytes.fromhex(row['hex']) for row in rows)==expected
    path='Source/Station/MoveItemToTail.asm'
    pcs={0xBE6F,0xBE72,0xBE76,0xBE78,0xBE80,0xBE82,0xBE85,0xBE88}
    inventory={site['PC'] for group in census['groups']
        if group['region']=='Station' and group['path']==path
        and group['kind']=='indirect_data' for site in group['sites']}
    assert inventory==pcs
    base=0xF3DE
    destinations={pc:set() for pc in pcs}
    found_cases=0
    for length in range(65):
        # Append получает HL старшего байта прежнего ограничителя.
        high=base+2*length+1
        for pc,address in ((0xBE80,high),(0xBE82,high-1),
            (0xBE85,high+1),(0xBE88,high+2)):
            destinations[pc].add(address)
        for found in range(length):
            # Старший байт конца переносится, когда после совпадения не больше 63 записей.
            remaining=length-found-1
            assert 0<=remaining<=63
            source=2*(found+1)
            terminator_high=2*length+1
            assert source<=terminator_high<source+128
            shifted_high=terminator_high-2
            # FindEnd читает старшие байты с шагом два и останавливается после перенесённого конца.
            inspected=list(range(2*found+1,shifted_high+1,2))
            assert len(inspected)==remaining+1 and inspected[-1]==shifted_high
            next_entry=base+shifted_high+1
            for pc,address in ((0xBE6F,next_entry),(0xBE72,next_entry+1),
                (0xBE76,next_entry-1),(0xBE78,next_entry-2)):
                destinations[pc].add(address)
            found_cases+=1
    assert found_cases==2080
    for values in destinations.values():
        assert values and not values.intersection(flag_addresses)
        assert min(values)>=base and max(values)<=0xF461
    return dict(covered_sites=[dict(PC=pc,path=path) for pc in sorted(pcs)],
        covered_site_count=8,original_body_sha256=sha256(expected).hexdigest(),
        possible_store_addresses={f'{pc:04X}':sorted(values) for pc,values in sorted(destinations.items())},
        lengths_checked=list(range(65)),found_positions_checked=found_cases,append_positions_checked=65,
        assumptions=['HeadOperand points to F3DE, list has at most 64 pointers before high-byte-01 terminator',
            'no earlier pointer high byte is 01, each searched handler index is readable',
            'original code and saved stack frames remain intact, shift destination does not overlap them',
            'no IRQ/NMI or external list/register modification during the routine'],
        longer_lists_and_global_length_invariant_proved=False,
        arbitrary_HeadOperand_can_target_Flags=True,
        block_and_stack_store_domains_not_counted_again=True,
        CPU_execution=False,global_Flags_invariant_or_bit3_role_proved=False)


def rebuild_head_scalar_domains(code, census, flag_addresses):
    """Две записи головы после повторного чтения изменяемой базы списка."""
    assert code[0x9CA5]['operation']=='LD HL,#F3DE'
    expected={0x9D04:'LD HL,(#9CA6)',0x9D07:'POP BC',0x9D08:'LD (HL),C',
        0x9D09:'INC HL',0x9D0A:'LD (HL),B'}
    for pc,operation in expected.items():
        assert code[pc]['operation']==operation
    path='Source/Station/RebuildInterface.asm'
    inventory={site['PC'] for group in census['groups']
        if group['region']=='Station' and group['path']==path
        and group['kind']=='indirect_data' for site in group['sites']}
    assert inventory=={0x9D08,0x9D0A}
    selected=[dict(PC=pc,path=path,destination=address)
        for pc,address in ((0x9D08,0xF3DE),(0x9D0A,0xF3DF))]
    assert not {row['destination'] for row in selected}.intersection(flag_addresses)
    return dict(covered_sites=selected,covered_site_count=2,
        checked_instruction_rows=[code[0x9CA5]]+[code[pc] for pc in sorted(expected)],
        assumptions=['HeadOperand at 9CA6 still contains F3DE at the load at 9D04',
            'original instructions and ordinary POP BC semantics remain intact',
            'no IRQ/NMI or external register modification between load and stores'],
        global_HeadOperand_invariant_proved=False,arbitrary_HeadOperand_can_target_Flags=True,
        list_length_and_pointer_values_do_not_change_these_two_destinations=True,
        block_and_stack_store_domains_not_counted_again=True,
        CPU_execution=False,global_Flags_invariant_or_bit3_role_proved=False)


def market_generation_scalar_domains(code, census, flag_addresses):
    """Девять скалярных мест генератора, при сохранном адресе цены и счётчике."""
    rows=sorted((row for pc,row in code.items() if 0xA91B<=pc<0xA9F3),
        key=lambda row:row['address'])
    expected=bytes.fromhex(
        'cd64a428ed7cfe0428e83299a97b3267a92a419822afa83a3d98e6fc4f3a4398a932b1a8'
        '21dc94d9dd211895215695061be5d9e5d9cd7ba8d9e1d97de607cb7d2802ed44dd86005ce157'
        'd93e00be231e0020021e08d97ad993d9280230023e05772bdd7e01a7163f281e3d200b7be6c0'
        '16bf2814163f18103d16bf280b3e00a72006cbfbcbabcba37ba24fcbb9e6805779d983d60a30'
        '01afd9b2573aa9a9ee80a6b277231fe63ffe0838023e089638023efbed44772323dd23dd2305'
        'c24ca92b360023dd7e007723360023dd7e027723360023dd7e0477c9')
    assert b''.join(bytes.fromhex(row['hex']) for row in rows)==expected
    path='Source/Station/GenerateMarket.asm'
    pcs={0xA97B,0xA9BD,0xA9CF,0xA9DB,0xA9E1,0xA9E3,0xA9E9,0xA9EB,0xA9F1}
    inventory={site['PC'] for group in census['groups']
        if group['region']=='Station' and group['path']==path
        and group['kind']=='indirect_data' for site in group['sites']}
    assert inventory==pcs
    destinations={pc:[] for pc in pcs}
    price=0x9556
    for remaining in range(27,0,-1):
        # POP HL возвращает адрес цены, DEC/INC HL переключают два поля строки.
        destinations[0xA97B].append(price)
        destinations[0xA9BD].append(price-1)
        destinations[0xA9CF].append(price)
        price+=2
    assert price==0x958C
    for pc,address in zip((0xA9DB,0xA9E1,0xA9E3,0xA9E9,0xA9EB,0xA9F1),range(price-1,price+5)):
        destinations[pc].append(address)
    union=set().union(*(set(values) for values in destinations.values()))
    assert union==set(range(0x9555,0x9591)) and not union.intersection(flag_addresses)
    return dict(covered_sites=[dict(PC=pc,path=path) for pc in sorted(pcs)],
        covered_site_count=9,original_body_sha256=sha256(expected).hexdigest(),
        possible_store_addresses={f'{pc:04X}':values for pc,values in sorted(destinations.items())},
        generation_scalar_write_events=sum(map(len,destinations.values())),
        market_end_marker_9591_not_written=True,
        assumptions=['normal entry, original control flow and live instruction bytes remain intact',
            'NextRandom1 preserves main BC and returns with its stack balanced as its contract requires',
            'saved main/alternate HL frames are intact and restored by the original EXX/POP sequence',
            'no IRQ/NMI, reentry or external register/stack modification during generation'],
        table_values_and_price_stock_arithmetic_not_reverified=True,
        early_clear_branch_is_separate_function=True,
        absolute_seed_operand_and_stack_stores_not_counted_again=True,
        CPU_execution=False,global_Flags_invariant_or_bit3_role_proved=False)


def settings_action_scalar_domains(code, census, flag_addresses):
    """Шесть записей символов по полному байтовому индексу двух редакторов."""
    profiles=[];selected=[]
    for name,lo,hi,base,toggles,pcs,hex_body in (
        ('HandleEnvironmentAction',0x6B2C,0x6B8E,0x9728,4,(0x6B4C,0x6B50,0x6B83),
         '3a236b3cc83d4f3a956b814f06002128970979fe04300c7efe593e4e28023e597718357e365fcd9fa4e5c5cd9e6bcd96a4c1cd16a1fe1d28f95f79fe0a3817fe0c7b300afe3038eafe3830e61808fe3038e0fe3230dce173cd9fa4cd9e6bcd96a4c9'),
        ('HandleGameSettingsAction',0x75DC,0x7620,0x9736,1,(0x75FB,0x75FF,0x7615),
         '3ad3753cc83d4f3a2776814f06002136970979a7200c7efe593e4e28023e597718187e365fcd9fa4e5c5cd3776cd96a4c1cd16a1fe1d28f9e177cd9fa4cd3076cd96a4c9')):
        rows=sorted((row for pc,row in code.items() if lo<=pc<hi),key=lambda row:row['address'])
        expected=bytes.fromhex(hex_body)
        assert b''.join(bytes.fromhex(row['hex']) for row in rows)==expected
        path=f'Source/Station/{name}.asm'
        inventory={site['PC'] for group in census['groups']
            if group['region']=='Station' and group['path']==path
            and group['kind']=='indirect_data' for site in group['sites']}
        assert inventory==set(pcs)
        # TopRow.L=FF возвращается до расчёта, все прочие суммы оборачиваются в байте.
        indices={(top+hover)&255 for top in range(255) for hover in range(256)}
        assert indices==set(range(256))
        toggle_dest=[base+i for i in sorted(indices) if i<toggles]
        key_dest=[base+i for i in sorted(indices) if i>=toggles]
        for pc,addresses in zip(pcs,(toggle_dest,key_dest,key_dest)):
            assert not set(addresses).intersection(flag_addresses)
            selected.append(dict(PC=pc,path=path,possible_destinations=addresses))
        profiles.append(dict(owner=name,original_body_sha256=sha256(expected).hexdigest(),
            text_base=base,toggle_count=toggles,input_sums_checked=255*256,
            address_minimum=base,address_maximum=base+255))
    return dict(covered_sites=selected,covered_site_count=6,profiles=profiles,
        assumptions=['normal entry to SelectValue, original instructions remain intact',
            'BeginScreenUpdate preserves HL before PUSH HL according to its contract',
            'helpers return with balanced stack, saved ValuePointer is not overwritten',
            'no external register modification or IRQ violating helper contracts'],
        original_label_length_not_assumed=True,out_of_label_indices_included=True,
        helper_and_stack_stores_not_counted_again=True,
        actual_UI_index_bounds_or_key_input_completion_proved=False,
        CPU_execution=False,global_Flags_invariant_or_bit3_role_proved=False)


def station_boot_scalar_domains(flow, census, opcode_domains, flag_addresses):
    """Одиннадцать скалярных мест загрузчика, отдельно от работающей станции."""
    code={row['address']:row for phase in flow if phase['name']=='StationBoot'
        for row in phase['instructions']}
    windows=[]
    for lo,hi,hex_body in (
        (0x6300,0x630C,'21005811015801ff0275edb0'),
        (0x4017,0x4023,'2100c01101c001ff1a75edb0'),
        (0x4196,0x41E3,'2100807ced471101800100013681edb021818136c32c36ea2c369a21def322a69c21008211004072247325147ae607c2d2417bc6205f38047ad608572c20e82424af0608772c10fc3cfe2038f5'),
        (0x4257,0x4278,'dd21fdf00e00111000dd7e00fe802811dd6e0cdd660d23712336000cdd19c36042')):
        rows=sorted((row for pc,row in code.items() if lo<=pc<hi),key=lambda row:row['address'])
        raw=bytes.fromhex(hex_body)
        assert b''.join(bytes.fromhex(row['hex']) for row in rows)==raw
        windows.append(dict(start=lo,end=hi,sha256=sha256(raw).hexdigest()))
    destinations={0x6309:[0x5800],0x4020:[0xC000],0x41A2:[0x8000],
        0x41A9:[0x8181],0x41AC:[0x8182],0x41AF:[0x8183],
        0x41BD:[],0x41BF:[],0x41DA:[],0x426E:[],0x4270:[]}
    # Первый цикл переключает H между 82 и 83, L оборачивается после 256 строк.
    high,low=0x82,0
    for _ in range(256):
        destinations[0x41BD].append(high*256+low)
        high+=1
        destinations[0x41BF].append(high*256+low)
        high-=1
        low=(low+1)&255
    assert (high,low)==(0x82,0)
    high+=2
    for group in range(32):
        for _ in range(8):
            destinations[0x41DA].append(high*256+low)
            low=(low+1)&255
    assert (high,low)==(0x84,0)
    assert opcode_domains['draw_handler_field_offset']==12
    assert len(opcode_domains['handler_values'])==46
    for handler in opcode_domains['handler_values']:
        destinations[0x426E].append(handler+1)
        destinations[0x4270].append(handler+2)
    inventory={site['PC'] for group in census['groups'] if group['region']=='StationBoot'
        and group['kind']=='indirect_data' for site in group['sites']}
    assert inventory==set(destinations)
    for values in destinations.values():
        assert not set(values).intersection(flag_addresses)
    return dict(covered_sites=[dict(PC=pc,path=next(group['path'] for group in census['groups']
            if group['region']=='StationBoot' and group['kind']=='indirect_data'
            and any(site['PC']==pc for site in group['sites']))) for pc in sorted(destinations)],
        covered_site_count=11,original_windows=windows,
        possible_store_addresses={f'{pc:04X}':values for pc,values in sorted(destinations.items())},
        draw_handler_field_offset=12,
        assumptions=['normal entry to each original initialization sequence, instructions remain intact',
            'at binding, interface still has the 46 original DrawHandler values and its restored X terminator',
            'no IRQ/NMI or external register/table modification during these loops'],
        station_boot_phase_only=True,global_interface_preservation_until_binding_proved=False,
        block_absolute_and_stack_store_domains_not_counted_again=True,
        CPU_execution=False,global_Flags_invariant_or_bit3_role_proved=False)


def flight_transition_seed_domains(code, census, flag_addresses):
    """Два начальных нулевых байта очистки атрибутов перед сменой фазы."""
    path='Source/Station/PrepareFlightTransition.asm'
    selected=[];windows=[]
    for pc,base in ((0x7E74,0xD800),(0x7E8F,0x5800)):
        expected={pc-9:f'LD HL,#{base:04X}',pc-6:f'LD DE,#{base+1:04X}',
            pc-3:'LD BC,#02FF',pc:'LD (HL),L',pc+1:'LDIR'}
        for address,operation in expected.items():
            assert code[address]['operation']==operation
        assert base not in flag_addresses
        selected.append(dict(PC=pc,path=path,destination=base,written_byte=base&255))
        windows.append([code[address] for address in sorted(expected)])
    inventory={site['PC'] for group in census['groups']
        if group['region']=='Station' and group['path']==path
        and group['kind']=='indirect_data' for site in group['sites']}
    assert inventory=={row['PC'] for row in selected}
    return dict(covered_sites=selected,covered_site_count=2,original_windows=windows,
        assumptions=['normal entry to the original clear sequences, instructions remain intact',
            'no NMI or external register modification between constant loads and stores'],
        conditional_transition_reachability_and_paging_not_proved=True,
        only_seed_bytes_covered=True,block_absolute_and_stack_stores_not_counted_again=True,
        CPU_execution=False,global_Flags_invariant_or_bit3_role_proved=False)


def pointer_scalar_store_domains(code, census, pointer_domains, flag_addresses):
    """Три рисующие записи указателя при штатных экранных координатах."""
    rows=sorted((row for pc,row in code.items() if 0x64F7<=pc<0x6547),
        key=lambda row:row['address'])
    expected=bytes.fromhex('ed5b5065e1af32486506083a0763fef8381c1aa62cae2c2c2c12147ae607c222657bc6205f38047ad6085710e5c91aa62cae2c121c1aa62cae2c121d147ae607c244657bc6205f38047ad6085710dfc9')
    assert b''.join(bytes.fromhex(row['hex']) for row in rows)==expected
    path='Source/Station/DrawPointer.asm'
    pcs={0x6510,0x652A,0x6531}
    inventory={site['PC'] for group in census['groups']
        if group['region']=='Station' and group['path']==path
        and group['kind']=='indirect_data' for site in group['sites']}
    assert inventory==pcs
    assert pointer_domains['coordinate_cases']==49152
    destinations={pc:set() for pc in pcs};events=Counter()
    def ula(x,y):
        return 0x4000|((y&0xC0)<<5)|((y&7)<<8)|((y&0x38)<<2)|(x>>3)
    for y in range(192):
        for x in range(256):
            address=ula(x,y)
            for line in range(min(8,192-y)):
                assert address==ula(x,y+line)
                if x>=248:
                    destinations[0x6510].add(address);events[0x6510]+=1
                else:
                    # INC E не переносит в D, при X<248 младшая колонка не выше 30.
                    right=(address&0xFF00)|((address+1)&255)
                    assert right==address+1
                    destinations[0x652A].add(address);events[0x652A]+=1
                    destinations[0x6531].add(right);events[0x6531]+=1
                high,low=((address>>8)+1)&255,address&255
                if high&7==0:
                    total=low+32;low=total&255
                    if total<256:
                        high=(high-8)&255
                address=high*256+low
    union=set().union(*destinations.values())
    assert union==set(range(0x4000,0x5800))
    assert sum(events.values())==760032
    assert all(not values.intersection(flag_addresses) for values in destinations.values())
    return dict(covered_sites=[dict(PC=pc,path=path) for pc in sorted(pcs)],covered_site_count=3,
        original_body_sha256=sha256(expected).hexdigest(),coordinate_cases=49152,
        scalar_write_events=sum(events.values()),
        per_site={f'{pc:04X}':dict(events=events[pc],address_min=min(values),
            address_max=max(values),distinct_addresses=len(values)) for pc,values in sorted(destinations.items())},
        combined_destination_interval=[0x4000,0x57FF],
        assumptions=pointer_domains['assumptions']+[
            'BackgroundAddr and patched VisibleRows retain the values just produced by the save prefix'],
        background_pair_copy_domains_are_separate=True,
        full_owner_shape_selection_and_global_coordinate_invariant_proved=False,
        CPU_execution=False,global_Flags_invariant_or_bit3_role_proved=False)


def backdrop_unpack_scalar_domains(census, evidence, digest, flag_addresses):
    """Пять скалярных выходных мест в 16 проверенных исходных фоновых потоках."""
    pcs={0x9F3B,0x9FBC,0x9FE7,0x9FE9,0xA00E}
    path='Source/Station/UnpackResource.asm'
    inventory={site['PC'] for group in census['groups']
        if group['region']=='Station' and group['path']==path
        and group['kind']=='indirect_data' for site in group['sites']}
    assert inventory==pcs==set(evidence['newly_covered_scalar_sites'])
    assert evidence['source_and_output_C000_required'] and evidence['original_16_backdrop_streams_only']
    assert evidence['CPU_upper_bank']==3 and evidence['scalar_all_46_interface_Flags_avoided']
    assert len(evidence['profiles'])==16
    for pc in pcs:
        domain=evidence['scalar_destination_domains'][f'{pc:04X}']
        assert 0xC000<=domain['minimum']<=domain['maximum']<=0xDAFF
        assert not set(range(domain['minimum'],domain['maximum']+1)).intersection(flag_addresses)
        assert evidence['scalar_writes_by_PC'][f'{pc:04X}']>0
    assert evidence['scalar_tail_restore_addresses']==list(range(0xDAFA,0xDB00))
    return dict(covered_sites=[dict(PC=pc,path=path) for pc in sorted(pcs)],covered_site_count=5,
        evidence_report='Tools/Disasm/Reports/BackdropUnpackBoundIndicesVerification.json',
        evidence_report_sha256=digest,original_backdrop_profiles=16,
        per_site=evidence['scalar_destination_domains'],write_counts=evidence['scalar_writes_by_PC'],
        assumptions=['only the 16 original backdrop streams, HL=DE=C000, CPU upper bank 3',
            'original call prefix and resource bytes, substituted disk read, no IRQ in verified profiles',
            'binding prepared before unpack only to observe preservation, not the native boot order'],
        CPU_execution=True,CPU_execution_in_reused_report=True,
        arbitrary_streams_destinations_indirect_entries_and_native_boot_proved=False,
        global_Flags_invariant_or_bit3_role_proved=False)


def centered_frame_flag_frontier(code):
    """Стирание переданного бита 3 до основной настройки обоих контуров."""
    expected={0xC2FC:'LD A,(HL)',0xC2FD:'AND #1F',0xC300:'CALL #C39E',
        0xC39E:'PUSH HL',0xC39F:'CALL #C3A4',0xC3A4:'RRA',0xC3A5:'JP NC,#C436',
        0xC3A8:'DEC E',0xC3A9:'DEC E',0xC3AA:'DEC D',0xC3AB:'CALL #BF4E',
        0xC436:'DEC E',0xC437:'DEC E',0xC438:'DEC D',0xC439:'CALL #BF4E',
        0xBF4E:'LD HL,#2C72',0xBF51:'LD (#C17C),HL',0xBF54:'LD A,#71'}
    for pc,operation in expected.items():
        assert code[pc]['operation']==operation
    def and_flags(value):
        return 0x10|(value&0xA8)|(0x40 if value==0 else 0)|(4 if value.bit_count()%2==0 else 0)
    def rra(value,flags):
        result=(value>>1)|((flags&1)<<7)
        return result,(flags&0xC4)|(result&0x28)|(value&1)
    def dec_flags(value,flags):
        result=(value-1)&255
        return (flags&1)|2|(result&0xA8)|(0x40 if result==0 else 0)|(
            0x10 if value&15==0 else 0)|(4 if value==0x80 else 0)
    pairs=0
    for value in range(32):
        other=value^8
        a,f=rra(value,and_flags(value))
        a2,f2=rra(other,and_flags(other))
        assert f&1==f2&1==value&1
        assert a^a2==4
        for width in range(256):
            assert dec_flags(width,f)==dec_flags(width,f2)
            pairs+=1
    assert pairs==8192
    return dict(original_instruction_rows=[code[pc] for pc in sorted(expected)],
        masked_A_values_checked=32,DEC_E_flag_convergence_cases=pairs,
        contour_selection_only_uses_original_bit0=True,
        flag_dependency_erased_at_first_DEC_E=[0xC3A8,0xC436],
        remaining_A_dependency_erased_at=0xBF54,
        RAM_write_before_A_erasure=dict(PC=0xBF51,destination=0xC17C,word=0x2C72),
        no_AF_push_exchange_or_A_dependent_write_before_erasure=True,
        register_dependency_from_handoff_erased=True,
        original_source_Flags_byte_is_not_erased=True,
        assumptions=['normal centered-item handoff and original uninterrupted instruction paths',
            'same registers, stack and memory except the source Flags.bit3',
            'stack and source record do not overwrite executing instructions'],
        CPU_execution=False,full_frame_rasterization_or_global_bit3_unused_proved=False)


def indexed_offset4_contexts(flow, code, input_domains):
    """Все IX/IY+4 в двух станционных фазах с разделением типов указателя."""
    references=[dict(region=phase['name'],instruction=row) for phase in flow
        if phase['name'] in ('Station','StationBoot') for row in phase['instructions']
        if re.search(r'\((?:IX|IY)\+#04\)',row['operation'])]
    assert {(row['region'],row['instruction']['address']) for row in references}=={
        ('Station',0x647E),('Station',0x65ED),('Station',0xA9EE)}
    expected={0x6469:'POP IX',0x646B:'LD DE,#FFFC',0x646E:'ADD IX,DE',
        0x6470:'CALL #CB52',0x6473:'LD E,(IX+#0C)',0x6476:'LD D,(IX+#0D)',
        0x6479:'OR A',0x647A:'SBC HL,DE',0x647C:'JR NZ,#6492',
        0x647E:'LD A,(IX+#04)',0x6481:'AND #C0',0x6483:'JR NZ,#6492',
        0x65ED:'LD (IX+#04),#01',0xA9EE:'LD A,(IX+#04)'}
    for pc,operation in expected.items():
        assert code[pc]['operation']==operation
    assert input_domains['mouse_index_base']==0x6585
    assert 0x65ED in {row['PC'] for row in input_domains['covered_sites']}
    last_draw=[row for pc,row in sorted(code.items()) if 0xCB52<=pc<0xCB64]
    assert [row['operation'] for row in last_draw]==['LD HL,(#9CA6)','INC HL','LD A,(HL)',
        'INC HL','DEC A','JP NZ,#CB55','DEC HL','DEC HL','DEC HL','LD A,(HL)',
        'DEC HL','LD L,(HL)','LD H,A','RET']
    pairs=0
    for value in range(256):
        left,right=value&0xC0,(value^8)&0xC0
        assert left==right
        left_f=0x10|(left&0xA8)|(0x40 if left==0 else 0)|(4 if left.bit_count()%2==0 else 0)
        right_f=0x10|(right&0xA8)|(0x40 if right==0 else 0)|(4 if right.bit_count()%2==0 else 0)
        assert left_f==right_f
        pairs+=1
    return dict(references=references,offset4_reference_count=3,
        interface_Flags_reader=dict(PC=0x647E,required_IX='valid FInterfaceItem base restored from Flags pointer minus four',
            mask_PC=0x6481,mask=0xC0,bit3_dependency_erased_in_A_and_F=True),
        unrelated_mouse_store=dict(PC=0x65ED,required_IX=0x6585,address=0x6589),
        unrelated_market_read=dict(PC=0xA9EE,required_IX=0x954E,address=0x9552,
            meaning='BasePrice of rule 29, four bytes after rule 27'),
        paired_AF_cases=pairs,original_instruction_rows=[code[pc] for pc in sorted(expected)],
        GetLastDraw_original_body=last_draw,GetLastDraw_has_no_IX_access=True,
        assumptions=['normal pointer path has a valid saved Flags pointer and balanced POP IX',
            'GetLastDraw reaches its original RET, original opcodes and live registers remain intact',
            'mouse and market use their verified normal input and loop contracts'],
        other_index_displacements_or_computed_aliases_exhausted=False,
        CPU_execution=False,global_bit3_unused_proved=False)


def direct_Flags_literal_references(flow, code, flag_addresses):
    """Все прямые 16-битные числовые ссылки на Flags или предшествующий байт."""
    references=[];examined=0
    for phase in flow:
        if phase['name'] not in ('Station','StationBoot'):
            continue
        for row in phase['instructions']:
            for literal in re.findall(r'#([0-9A-F]{4})',row['operation']):
                value=int(literal,16);examined+=1
                if value in flag_addresses or ((value+1)&65535) in flag_addresses:
                    references.append(dict(region=phase['name'],instruction=row,value=value))
    assert len(references)==1
    assert references[0]['region']=='Station'
    assert references[0]['instruction']['address']==0x9CB4
    assert references[0]['instruction']['operation']=='LD BC,#F101'
    expected={0x9CD0:'ADD HL,HL',0x9CD1:'ADD HL,HL',0x9CD2:'ADD HL,HL',
        0x9CD3:'ADD HL,HL',0x9CD4:'ADD HL,BC',0x9CD5:'LD A,(HL)',
        0x9CD6:'AND #E0',0x9CD8:'CP #40',0x9D0B:'POP BC',0x9D0C:'JP #9CBE'}
    for pc,operation in expected.items():
        assert code[pc]['operation']==operation
    for value in range(256):
        assert value&0xE0==(value^8)&0xE0
    return dict(references=references,examined_literal_operands=examined,
        preceding_byte_checked_for_two_byte_access=True,
        absolute_direct_accesses=[],
        literal_base_reader=dict(base=0xF101,index_stride=16,read_PC=0x9CD5,
            mask_PC=0x9CD6,mask=0xE0,comparison=0x40),
        original_reader_rows=[code[pc] for pc in sorted(expected)],
        assumptions=['normal grouping path preserves BC=F101 through the saved stack word',
            'original code and registers remain intact, no interfering IRQ or writer'],
        computed_addresses_table_pointers_and_other_phases_exhausted=False,
        CPU_execution=False,global_bit3_unused_proved=False)


def pointer_destination_domains(code):
    """Диапазоны четырёх LDI после выбора формы, при сохранных таблицах и согласованном фоне."""
    expected = {
        0x649F: 'LD BC,(#6307)', 0x64A3: 'LD A,C', 0x64A4: 'AND #07',
        0x64A6: 'LD L,#00', 0x64A8: 'RRA', 0x64A9: 'RR L', 0x64AB: 'RRA',
        0x64AC: 'RR L', 0x64AE: 'RRA', 0x64AF: 'RR L', 0x64B1: 'LD H,A',
        0x64B2: 'LD DE,#0000', 0x64B5: 'ADD HL,DE', 0x64B6: 'EX DE,HL',
        0x64B7: 'LD H,#82', 0x64B9: 'LD L,B',
        0x64BA: 'LD B,(HL)', 0x64BB: 'INC H', 0x64BC: 'LD A,(HL)',
        0x64BD: 'INC H', 0x64BE: 'LD L,C', 0x64BF: 'OR (HL)', 0x64C0: 'LD L,A',
        0x64C1: 'LD H,B', 0x64C2: 'LD (#6550),HL', 0x64C5: 'PUSH DE',
        0x64C6: 'LD DE,#6575', 0x64C9: 'LD A,(#6308)', 0x64CC: 'LD B,A',
        0x64CD: 'LD A,#BF', 0x64CF: 'LD C,A', 0x64D0: 'SUB B', 0x64D1: 'LD B,A',
        0x64D2: 'CP #07', 0x64D4: 'LD A,#08', 0x64D6: 'JR NC,#64DA',
        0x64D8: 'LD A,B', 0x64D9: 'INC A', 0x64DA: 'LD (#6501),A', 0x64DD: 'LD B,A',
        0x64DE: 'LDI', 0x64E0: 'LDI', 0x64E2: 'DEC HL', 0x64E3: 'DEC HL',
        0x64E4: 'INC H', 0x64E5: 'LD A,H', 0x64E6: 'AND #07',
        0x64E8: 'JP NZ,#64F5', 0x64EB: 'LD A,L', 0x64EC: 'ADD A,#20',
        0x64EE: 'LD L,A', 0x64EF: 'JR C,#64F5', 0x64F1: 'LD A,H',
        0x64F2: 'SUB #08', 0x64F4: 'LD H,A', 0x64F5: 'DJNZ #64DE',
        0x654F: 'LD DE,#0000', 0x6552: 'LD HL,#6575', 0x6555: 'LD C,#FF',
        0x6557: 'LD A,(#6501)', 0x655A: 'LD B,A', 0x655B: 'LDI', 0x655D: 'LDI',
        0x655F: 'DEC DE', 0x6560: 'DEC DE', 0x6561: 'INC D', 0x6562: 'LD A,D',
        0x6563: 'AND #07', 0x6565: 'JP NZ,#6572', 0x6568: 'LD A,E',
        0x6569: 'ADD A,#20', 0x656B: 'LD E,A', 0x656C: 'JR C,#6572',
        0x656E: 'LD A,D', 0x656F: 'SUB #08', 0x6571: 'LD D,A', 0x6572: 'DJNZ #655B',
    }
    for pc, operation in expected.items():
        assert code[pc]['operation'] == operation

    def screen(x, y):
        return 0x4000 | ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)

    def next_row(address):
        high, low = ((address >> 8) + 1) & 255, address & 255
        if high & 7 == 0:
            total = low + 0x20
            low = total & 255
            if total < 256:
                high = (high - 8) & 255
        return high * 256 + low

    saved, restored, transfers = set(), set(), 0
    for y in range(192):
        rows = 8 if 191 - y >= 7 else 192 - y
        assert 1 <= rows <= 8
        for x in range(256):
            address = screen(x, y)
            save_bc, restore_bc = rows * 256 + 0xBF, rows * 256 + 0xFF
            for row in range(rows):
                assert address == screen(x, y + row)
                for byte in range(2):
                    saved.add(0x6575 + 2 * row + byte)
                    restored.add(address + byte)
                    save_bc -= 1
                    restore_bc -= 1
                    transfers += 1
                assert save_bc >> 8 == restore_bc >> 8 == rows - row
                save_bc -= 256
                restore_bc -= 256
                assert (save_bc >> 8 != 0) == (row + 1 < rows)
                assert (restore_bc >> 8 != 0) == (row + 1 < rows)
                address = next_row(address)
    assert saved == set(range(0x6575, 0x6585))
    assert restored == set(range(0x4000, 0x5801)) and transfers == 772096
    return dict(own_instructions_checked=len(expected), original_instructions=[code[pc] for pc in sorted(expected)],
        coordinate_cases=49152, paired_byte_transfers_per_direction=transfers,
        saved_destination_interval=[0x6575, 0x6584], restored_destination_interval=[0x4000, 0x5800],
        LDI_C_decrements_cannot_borrow_from_B=True, count_B_1_to_8_exits_by_DJNZ=True,
        selected_mask_pointer_saved_before_background_destination_setup=True,
        mask_address_prefix_preserves_coordinate_BC=True,
        owner_and_shape_values_not_used_in_background_copy_destination=True,
        assumptions=['verified opcode layout and constants, selected mask base and saved background operands remain parameters',
            'original row and column lookup tables, X=0..255 and Y=0..191',
            'coordinates remain stable during preparation, IRQ and external writers excluded',
            'normal function entry and valid owner/list contracts if the prefix is executed',
            'saved BackgroundAddr and VisibleRows correspond to a completed prior draw, no intervening corruption'],
        full_shape_selection_or_bitmap_or_prefix_execution_proved=False)


def icon_destination_domains(code):
    """Назначения четырёх LDI иконки без ограничения входных BC и адреса рисунка."""
    operations = ['PUSH HL', 'LD A,(#AEC7)', 'ADD A,#05', 'LD L,A', 'LD A,(#AEBB)',
        'ADD A,#05', 'LD E,A', 'LD H,#82', 'LD D,(HL)', 'INC H', 'LD A,(HL)',
        'INC H', 'LD L,E', 'ADD A,(HL)', 'LD E,A', 'POP HL', 'LD A,#20', "EX AF,AF'",
        'LD A,E', 'LDI', 'LDI', 'LDI', 'LDI', 'LD E,A', 'INC D', 'LD A,D',
        'AND #07', 'JP NZ,#A055', 'LD A,E', 'ADD A,#20', 'LD E,A', 'JR C,#A055',
        'LD A,D', 'SUB #08', 'LD D,A', "EX AF,AF'", 'DEC A', 'JP NZ,#A039', 'RET']
    pc, instructions = 0xA020, []
    for operation in operations:
        assert code[pc]['operation'] == operation
        instructions.append(code[pc])
        pc += len(bytes.fromhex(code[pc]['hex']))
    assert pc == 0xA05B
    destinations, overflows, outside_attributes = set(), [], []
    writes = 0
    for y in range(20):
        for x in range(28):
            row_y, column = 8 * (y + 1), x + 1
            address = 0x4000 | ((row_y & 0xC0) << 5) | ((row_y & 7) << 8) | ((row_y & 0x38) << 2) | column
            profile, overflow = [], False
            for row in range(32):
                profile.extend(address + byte for byte in range(4))
                after = (address + 4) & 65535
                overflow |= after >> 8 != address >> 8
                high, low = ((after >> 8) + 1) & 255, address & 255
                if high & 7 == 0:
                    total = low + 32
                    low = total & 255
                    if total < 256:
                        high = (high - 8) & 255
                address = high * 256 + low
            assert len(profile) == 128
            writes += len(profile)
            destinations.update(profile)
            if overflow:
                overflows.append([x, y])
            outside = sorted({value for value in profile if value > 0x5AFF})
            if outside:
                outside_attributes.append(dict(X=x, Y=y, addresses=outside))
    assert writes == 71680 and (min(destinations), max(destinations)) == (0x4021, 0x5B1F)
    assert len(overflows) == 9
    assert outside_attributes == [dict(X=27, Y=19, addresses=list(range(0x5B1C, 0x5B20)))]
    return dict(original_instructions=instructions, positions=560, byte_destinations_enumerated=writes,
        destination_interval=[0x4021, 0x5B1F], interval_inclusive=True,
        low_byte_overflow_positions=overflows, beyond_attribute_positions=outside_attributes,
        row_count_32_held_in_alternative_AF=True,
        incoming_BC_and_source_HL_not_used_to_choose_destinations=True,
        LDI_data_dependent_flags_do_not_select_address_or_row_count_branches=True,
        assumptions=['verified opcode layout and immediate constants remain unchanged',
            'original lookup tables and TextWindow origin=(8*X+3,8*Y+3), X=0..27, Y=0..19',
            'normal function entry, stack does not overlap executed code, lookup tables or TextWindow state',
            'no interfering IRQ or external writer, source is readable in the standard memory model'],
        full_bitmap_or_all_register_outputs_for_arbitrary_source_proved=False)


def icon_entry_references(flow, disk, entry, source_map):
    """Прямые ссылки и физические совпадения адреса, без вывода о глобальной недостижимости."""
    references = []
    # Поиск всех четырёхзначных операндов, направленных в тело иконки, во всех зарегистрированных фазах.
    for group in flow:
        for row in group['instructions']:
            targets = [int(value, 16) for value in re.findall(r'#([0-9A-F]{4})', row['operation'])]
            for target in targets:
                if 0xA020 <= target < 0xA05B:
                    references.append(dict(region=group['name'], PC=row['address'],
                        operation=row['operation'], target=target))
    assert [(row['region'], row['PC'], row['target']) for row in references] == [
        ('Station', 0xA048, 0xA055), ('Station', 0xA04F, 0xA055), ('Station', 0xA057, 0xA039)]
    station = {row['address']: row for group in flow if group['name'] == 'Station'
               for row in group['instructions']}
    assert station[0xA01F]['hex'] == 'c9' and station[0xA01F]['operation'] == 'RET'
    payload = disk[entry['offset']:entry['offset'] + entry['allocated_length']]
    matches = []
    # Поиск слова входа на каждом байтовом смещении, включая нечётные и границы фрагментов.
    for offset in range(len(payload) - 1):
        if payload[offset:offset + 2] != b'\x20\xa0':
            continue
        owners = []
        for byte_offset in (offset, offset + 1):
            spans = [span for span in source_map if span['slot'] == 4
                     and span['offset'] <= byte_offset < span['offset'] + span['length']]
            assert len(spans) == 1
            span = spans[0]
            physical = payload[span['offset']:span['offset'] + span['length']]
            assert sha256(physical).hexdigest() == span['sha256']
            owners.append(span['path'])
        assert owners[0] == owners[1]
        resource = ROOT / owners[0]
        assert resource.suffix == '.bin' and resource.read_bytes() == physical
        matches.append(dict(offset=offset, value=0xA020, source_path=owners[0]))
    assert len(matches) == 16
    assert Counter(row['source_path'].rsplit('/', 1)[-1] for row in matches) == {
        'FontGlyphs.bin': 1, 'EquipmentDescriptions.bin': 10, 'SubscriberSystemRows.bin': 1,
        'CaptionLabels.bin': 1, 'CenteredItemTexts.bin': 2, 'EquipmentNames.bin': 1}
    return dict(all_registered_literal_body_references=references,
        direct_entry_literal_references=[], preceding_instruction=station[0xA01F],
        preceding_unconditional_RET_excludes_sequential_entry=True,
        station_payload_bytes_scanned=len(payload), raw_entry_word_matches=matches,
        raw_matches_are_existing_font_and_text_resources=True,
        computed_entries_generated_code_other_phase_data_and_runtime_writes_exhausted=False,
        actual_caller_coordinate_bounds_proved=False, globally_unused_proved=False)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    source_map_bytes = (reports / 'SourceMap.json').read_bytes()
    icon_references = icon_entry_references(flow, disk, entries[4], json.loads(source_map_bytes))
    calls, checked, station = [], 0, {}
    absolute_hits, absolute_count = [], 0
    cache_references = []
    codes = {}
    flag_addresses = {0xF101 + 16 * index: index for index in range(46)}
    absolute_pattern = re.compile(r'LD \(#([0-9A-F]{4})\),(A|BC|DE|HL|SP|IX|IY)$')
    for group in flow:
        rows = group['instructions']
        codes[group['name']] = {row['address']: row for row in rows}
        for index, row in enumerate(rows):
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked += 1
            if group['name'] == 'Station':
                station[row['address']] = row
            if absolute := absolute_pattern.fullmatch(row['operation']):
                address, register = int(absolute[1], 16), absolute[2]
                prefixes = {'A': '32', 'HL': '22', 'BC': 'ed43', 'DE': 'ed53',
                            'SP': 'ed73', 'IX': 'dd22', 'IY': 'fd22'}
                allowed = [bytes.fromhex(prefixes[register]) + address.to_bytes(2, 'little')]
                if register == 'HL':
                    allowed.append(bytes.fromhex('ed63') + address.to_bytes(2, 'little'))
                assert raw in allowed
                width = 1 if register == 'A' else 2
                absolute_count += 1
                hits = [dict(address=(address + i) & 65535, item_index=flag_addresses[(address + i) & 65535],
                             source_byte=i) for i in range(width) if (address + i) & 65535 in flag_addresses]
                if hits:
                    absolute_hits.append(dict(region=group['name'], PC=row['address'], target=address,
                        width=width, operation=row['operation'], touched_flags=hits))
            values = [int(value, 16) for value in re.findall(r'#([0-9A-F]{4})', row['operation'])]
            if 0xCA20 in values:
                cache_references.append(dict(region=group['name'], PC=row['address'], operation=row['operation']))
            if not any(value in (0x9EEB, 0x9EED) for value in values):
                continue
            assert row['operation'] in ('CALL #9EEB', 'CALL #9EED'), row
            field = 4
            prefix = []
            if row['operation'] == 'CALL #9EED':
                cursor = index - 1
                following = row['address']
                while True:
                    previous = rows[cursor]
                    assert previous['address'] + len(bytes.fromhex(previous['hex'])) == following
                    prefix.append(previous['address'])
                    if previous['operation'] == 'XOR A':
                        field = 0
                        break
                    if value := re.fullmatch(r'LD A,#([0-9A-F]{2})', previous['operation']):
                        field = int(value.group(1), 16)
                        break
                    assert re.fullmatch(r'LD HL,\(#[0-9A-F]{4}\)', previous['operation']), previous
                    following, cursor = previous['address'], cursor - 1
            calls.append(dict(region=group['name'], PC=row['address'], slot=row['slot'], file_offset=row['offset'],
                operation=row['operation'], field_offset=field, constant_argument_prefix=sorted(prefix)))
    # Проверка двух ранее опубликованных RET, остальные инструкции прежнего реестра должны совпадать.
    from StationLegacyReturnPublication import inspect_delta
    publication = inspect_delta()
    assert checked == 50959 and len(calls) == 21
    assert Counter(row['field_offset'] for row in calls) == {0: 10, 4: 9, 10: 1, 12: 1}
    assert station[0x9EEB]['hex'] == '3e04'
    # Проверка вычисления адреса поля до анализа младших разрядов, переполнение индекса сохраняется.
    field_ops = ['PUSH BC', 'ADD HL,HL', 'ADD HL,HL', 'ADD HL,HL', 'ADD HL,HL',
        'LD C,#FD', 'ADD A,C', 'LD C,A', 'LD A,#F0', 'ADC A,#00', 'LD B,A', 'ADD HL,BC',
        'OR A', 'POP BC', 'RET']
    pc = 0x9EED
    for operation in field_ops:
        assert station[pc]['operation'] == operation
        pc += len(bytes.fromhex(station[pc]['hex']))
    for index in range(65536):
        for field in (0, 4, 10, 12):
            address = (16 * index + 0xF0FD + field) & 65535
            assert (address & 15 == 1) == (field == 4)
    stores = {0x7E38: 'SET 0,(HL)', 0x7E42: 'RES 0,(HL)', 0x9EB3: 'LD (HL),A',
              0xA80C: 'RES 0,(HL)', 0xA81F: 'SET 0,(HL)'}
    for pc, operation in stores.items():
        assert station[pc]['operation'] == operation
    assert [station[pc]['operation'] for pc in (0x9EAC, 0x9EAD, 0x9EAF, 0x9EB1, 0x9EB3)] == [
        'LD A,(HL)', 'BIT 4,A', 'JR NZ,#9EC0', 'XOR #01', 'LD (HL),A']
    for flags in range(256):
        for changed in (flags | 1, flags & 254, flags ^ 1):
            assert changed & 8 == flags & 8
    assert absolute_count == 2514 and absolute_hits == [dict(region='Action', PC=0xE787,
        target=0xF1F0, width=2, operation='LD (#F1F0),HL',
        touched_flags=[dict(address=0xF1F1, item_index=15, source_byte=1)])]
    assert codes['Action'][0xF1EF]['operation'] == 'LD BC,#0000'
    # Проверка условных фиксированных назначений по ранее полученному доказательству, без запуска его CPU-моделей.
    fixed_path = reports / 'StationFixedBlockIndexWritesInspection.json'
    fixed_bytes = fixed_path.read_bytes()
    fixed = json.loads(fixed_bytes)
    assert fixed['passed'] and fixed['original_disk_sha256'] == manifest['sha256']
    assert fixed['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert fixed['source_script_sha256'] == sha256((Path(__file__).parent / 'InspectStationFixedBlockIndexWrites.py').read_bytes()).hexdigest()
    for name, key in (('Functions.json', 'functions_sha256'), ('ModifiedCode.json', 'modified_code_sha256')):
        assert fixed[key] == sha256((reports / name).read_bytes()).hexdigest()
    assert len(fixed['fixed_LDIR_sites']) == 23
    for row in fixed['fixed_LDIR_sites']:
        code = codes[row['region']]
        assert code[row['PC']]['operation'] == 'LDIR'
        assert code[row['DE_setup']]['operation'] == f"LD DE,#{row['destination']:04X}"
        assert code[row['BC_setup']]['operation'] == f"LD BC,#{row['length']:04X}"
        assert row['end_exclusive'] == row['destination'] + row['length'] <= 65536
        assert not any(row['destination'] <= address < row['end_exclusive'] for address in flag_addresses)
    # Проверка всего развёрнутого экранного переноса, включая точный критерий продолжения по BC.
    for pc, operation in ((0xA4AC, 'LD HL,#4000'), (0xA4AF, 'LD DE,#C000'),
                          (0xA4B2, 'LD BC,#1B00'), (0xA6B5, 'JP PE,#A4B5')):
        assert station[pc]['operation'] == operation
    screen_sites = list(range(0xA4B5, 0xA6B5, 2))
    assert len(screen_sites) == 256
    assert all(station[pc]['hex'] == 'eda0' and station[pc]['operation'] == 'LDI' for pc in screen_sites)
    modified = json.loads((reports / 'ModifiedCode.json').read_bytes())
    assert not [row for row in modified if row.get('target_region', row['region']) == 'Station'
                and row['target'] < 0xA6B8 and row['target'] + row['size'] > 0xA4AC]
    source, destination, remaining = 0x4000, 0xC000, 0x1B00
    screen_addresses = []
    rounds = 0
    while remaining:
        # LDI сохраняет P/V как признак ненулевого оставшегося BC, JP PE следует только после всех 256 команд.
        for pc in screen_sites:
            assert remaining > 0
            screen_addresses.append(destination)
            source, destination, remaining = source + 1, destination + 1, remaining - 1
        rounds += 1
    assert rounds == 27 and screen_addresses == list(range(0xC000, 0xDB00))
    assert not set(screen_addresses).intersection(flag_addresses)
    fixed_sites = {(row['region'], row['PC']) for row in fixed['fixed_LDIR_sites']}
    screen_keys = {('Station', pc) for pc in screen_sites}
    universe = {(row['region'], row['PC']) for row in fixed['block_inventory']}
    assert not fixed_sites.intersection(screen_keys) and fixed_sites.union(screen_keys) <= universe
    pending_blocks = [row for row in fixed['block_inventory']
                      if (row['region'], row['PC']) not in fixed_sites.union(screen_keys)]
    assert len(universe) == 296 and len(fixed_sites.union(screen_keys)) == 279 and len(pending_blocks) == 17
    domain_evidence = []
    additional_sites = set()

    def domain_report(name, script, scalar_inputs=None):
        data_bytes = (reports / name).read_bytes()
        data = json.loads(data_bytes)
        assert data['passed'] and data['original_disk_sha256'] == manifest['sha256'], name
        assert data['source_script_sha256'] == sha256((Path(__file__).parent / script).read_bytes()).hexdigest(), name
        if 'control_flow_sha256' in data:
            assert data['control_flow_sha256'] == sha256(flow_bytes).hexdigest(), name
        for child, digest in data.get('input_report_sha256', {}).items():
            assert sha256((reports / child).read_bytes()).hexdigest() == digest, (name, child)
        for key, child in (scalar_inputs or {}).items():
            assert sha256((reports / child).read_bytes()).hexdigest() == data[key], (name, key)
        return data, sha256(data_bytes).hexdigest()

    def add_domain(name, digest, sites, intervals, conditions):
        keys = {('Station', pc) for pc in sites}
        assert keys and keys <= universe and not keys.intersection(fixed_sites.union(screen_keys, additional_sites))
        for low, high in intervals:
            assert 0x4000 <= low <= high <= 0xFFFF
            assert not any(low <= address <= high for address in flag_addresses)
        additional_sites.update(keys)
        domain_evidence.append(dict(report=name, report_sha256=digest, sites=sorted(sites),
            destination_intervals_inclusive=intervals, retained_conditions=conditions,
            flags_destination_overlap=False))

    name = 'SecondaryBlockIndexWritesInspection.json'
    data, digest = domain_report(name, 'InspectSecondaryBlockIndexWrites.py')
    add_domain(name, digest, data['newly_covered_block_sites'], [data['list_destination_envelope']], data['preconditions'])
    name = 'RebuildBlockIndexWritesInspection.json'
    data, digest = domain_report(name, 'InspectRebuildBlockIndexWrites.py')
    add_domain(name, digest, data['newly_covered_block_sites'],
        [[data['required_head_operand'], data['LDIR_maximum_destination']]], data['preconditions'])
    name = 'ListShiftBoundIndicesInspection.json'
    data, digest = domain_report(name, 'InspectListShiftBoundIndices.py')
    add_domain(name, digest, data['newly_covered_block_sites'], [data['destination_envelope']], data['preconditions'])
    name = 'PointerBlockIndexWritesVerification.json'
    data, digest = domain_report(name, 'CheckPointerBlockIndexWrites.py', dict(
        boot_binding_report_sha256='StationBootBoundItemIndicesVerification.json',
        screen_copy_report_sha256='ScreenCopyBoundIndicesVerification.json'))
    assert data['valid_X_0_255_Y_0_191_and_saved_state_required'] and data['normal_shape_and_zero_owner_fixture']
    pointer_domains = pointer_destination_domains(station)
    assert data['saved_destination_range'] == pointer_domains['saved_destination_interval']
    assert data['restore_destination_range'] == pointer_domains['restored_destination_interval']
    add_domain(name, digest, data['save_LDI_sites'] + data['restore_LDI_sites'],
        [data['saved_destination_range'], data['restore_destination_range']],
        pointer_domains['assumptions'])
    name = 'WindowIconBoundIndicesVerification.json'
    data, digest = domain_report(name, 'CheckWindowIconBoundIndices.py', dict(
        binding_report_sha256='StationBootBoundItemIndicesVerification.json',
        previous_block_report_sha256='SecondaryBlockIndexWritesInspection.json'))
    assert data['X_0_27_Y_0_19_required'] and data['BC_zero_and_source_9000_fixture']
    icon_domains = icon_destination_domains(station)
    assert data['destination_envelope'] == icon_domains['destination_interval']
    add_domain(name, digest, data['newly_covered_block_sites'], [data['destination_envelope']],
        icon_domains['assumptions'])
    name = 'BackdropUnpackBoundIndicesVerification.json'
    data, digest = domain_report(name, 'CheckBackdropUnpackBoundIndices.py', dict(
        screens_report_sha256='Screens.json', binding_report_sha256='StationBootBoundItemIndicesVerification.json',
        previous_block_report_sha256='ListShiftBoundIndicesInspection.json'))
    assert data['source_and_output_C000_required'] and data['original_16_backdrop_streams_only']
    unpack_evidence,unpack_digest=data,digest
    add_domain(name, digest, data['newly_covered_block_sites'], [data['block_destination_envelope']],
        ['only 16 original backdrop streams, source and output begin at C000',
         'original call prefix, substituted disk read, no IRQ in reused profiles',
         'arbitrary streams, destinations and indirect contexts not exhausted'])
    assert len(additional_sites) == 17 and fixed_sites.union(screen_keys, additional_sites) == universe
    # Проверка двух форм чтения одного кэша, непосредственного операнда и адресной загрузки.
    assert cache_references == [dict(region='Station', PC=0x9DF8, operation='LD (#CA20),A'),
                                dict(region='Station', PC=0xC918, operation='LD A,(#CA20)')]
    cache_readers = []
    for entry, mask, operations in (
            (0xCA1F, 2, ['LD A,#00', 'AND #02', 'JR NZ,#CA15']),
            (0xC918, 4, ['LD A,(#CA20)', 'AND #04', 'JP NZ,#CA15'])):
        pc, instructions = entry, []
        for operation in operations:
            assert station[pc]['operation'] == operation
            instructions.append(station[pc])
            pc += len(bytes.fromhex(station[pc]['hex']))
        outcomes = set()
        for flags in range(256):
            pair = []
            for value in (flags, flags ^ 8):
                result_a = value & mask
                result_f = (0x10 | (result_a & 0xA8) | (0x40 if not result_a else 0) |
                            (4 if result_a.bit_count() % 2 == 0 else 0))
                pair.append((result_a << 8) | result_f)
            assert pair[0] == pair[1]
            outcomes.add(pair[0])
        assert outcomes == ({0x0054, 0x0210} if mask == 2 else {0x0054, 0x0410})
        cache_readers.append(dict(entry=entry, mask=mask, original_instructions=instructions,
            paired_bit3_inputs=256, AF_after_AND_values=sorted(outcomes),
            bit3_changes_result_AF_or_following_branch=False))
    # Проверка первого смыслового использования всех девяти адресов Flags, полученных прямыми вызовами.
    # Сохранение значения и его отбрасывание маской фиксируются раздельно, глобальный инвариант не выводится.
    reader_frontiers = []
    frontier_specs = (
        (0x642C, 'DrawPointer', 'shape_selection',
         {0x6430: 'LD A,(HL)', 0x6431: 'AND #C0', 0x6435: 'LD A,(HL)',
          0x6436: "EX AF,AF'", 0x6449: "EX AF,AF'", 0x644A: 'AND #04',
          0x6450: "EX AF,AF'", 0x6451: 'AND #02'}, [0xC0, 4, 2], False),
        (0x7E35, 'ResetShipPanelSelection', 'set_frame_bit', {0x7E38: 'SET 0,(HL)'}, [], True),
        (0x7E3F, 'ResetShipPanelSelection', 'clear_frame_bit', {0x7E42: 'RES 0,(HL)'}, [], True),
        (0x9E3A, 'RemoveOtherPopups', 'popup_group',
         {0x9E3D: 'LD A,(HL)', 0x9E3E: 'AND #E0', 0x9E40: 'CP #20'}, [0xE0], False),
        (0x9E9B, 'GetItemFrameBit', 'frame_bit_result',
         {0x9E9E: 'LD A,(HL)', 0x9E9F: 'POP BC', 0x9EA0: 'POP DE',
          0x9EA1: 'POP HL', 0x9EA2: 'AND #01', 0x9EA4: 'RET'}, [1], False),
        (0x9EA9, 'ToggleItemFrame', 'toggle_gate_and_store',
         {0x9EAC: 'LD A,(HL)', 0x9EAD: 'BIT 4,A', 0x9EAF: 'JR NZ,#9EC0',
          0x9EB1: 'XOR #01', 0x9EB3: 'LD (HL),A'}, [0x10], True),
        (0xA79A, 'CloseAllItems', 'close_group',
         {0xA79D: 'LD A,(HL)', 0xA79E: 'AND #C0', 0xA7A5: 'JR Z,#A7AD',
          0xA7A7: 'LD A,(HL)', 0xA7A8: 'CPL', 0xA7A9: 'AND #60',
          0xA7AB: 'JR NZ,#A78B'}, [0xC0, 0x60], False),
        (0xA809, 'SwitchItemContour', 'clear_frame_bit', {0xA80C: 'RES 0,(HL)'}, [], True),
        (0xA81C, 'SwitchItemContour', 'set_frame_bit', {0xA81F: 'SET 0,(HL)'}, [], True),
    )
    assert {entry for entry, *_ in frontier_specs} == {
        row['PC'] for row in calls if row['field_offset'] == 4}
    for entry, owner, purpose, expected, masks, preserves in frontier_specs:
        for pc, operation in expected.items():
            assert station[pc]['operation'] == operation, (hex(pc), station[pc]['operation'])
        assert all(mask & 8 == 0 for mask in masks)
        reader_frontiers.append(dict(accessor_call_PC=entry, owner=owner, use=purpose,
            original_instructions=[station[pc] for pc in sorted(expected)], logical_test_masks=masks,
            logical_masks_do_not_select_bit3=True,
            own_field_store_preserves_bit3=True if preserves else None,
            blocked_toggle_raw_AF_dependency=entry == 0x9EA9,
            not_a_complete_register_or_memory_taint_proof=True))
    # Младшие пять битов рисователя сохраняют бит 3, одной этой маски для исключения зависимости недостаточно.
    assert station[0xC2FC]['operation'] == 'LD A,(HL)'
    assert station[0xC2FD]['operation'] == 'AND #1F'
    assert station[0xC300]['operation'] == 'CALL #C39E'
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    store_census = station_store_census(flow, functions)
    input_store_domains = input_scalar_store_domains(station, functions, store_census,
        json.loads(source_map_bytes), disk, entries, flag_addresses)
    glyph_store_domains = glyph_scalar_store_domains(functions, store_census, manifest['sha256'],
        sha256(flow_bytes).hexdigest(), flag_addresses)
    input_pcs = {row['PC'] for row in input_store_domains['covered_sites']}
    glyph_pcs = {row['PC'] for row in glyph_store_domains['covered_sites']}
    assert not input_pcs.intersection(glyph_pcs)
    remaining_indirect = store_census['potential_store_site_counts']['indirect_data'] - 5 - len(input_pcs | glyph_pcs)
    assert remaining_indirect == 372
    geometry_domains = geometry_store_residue_domains(station, functions, store_census, flag_addresses)
    geometry_pcs = {row['PC'] for row in geometry_domains['covered_sites']}
    assert not geometry_pcs.intersection(input_pcs | glyph_pcs | set(store_census['known_own_Flags_store_sites']))
    registration_domains = registration_scalar_domains(station, functions, store_census, flag_addresses)
    registration_pcs = {row['PC'] for row in registration_domains['covered_sites']}
    assert not registration_pcs.intersection(input_pcs | glyph_pcs | geometry_pcs | set(store_census['known_own_Flags_store_sites']))
    span_domains = low_byte_span_store_domains(station, functions, store_census, flag_addresses)
    span_pcs = {row['PC'] for row in span_domains['covered_sites']}
    assert not span_pcs.intersection(input_pcs | glyph_pcs | geometry_pcs | registration_pcs | set(store_census['known_own_Flags_store_sites']))
    rectangle_domains = rectangle_scalar_store_domains(station, functions, store_census, flag_addresses)
    rectangle_pcs = {row['PC'] for row in rectangle_domains['covered_sites']}
    assert not rectangle_pcs.intersection(input_pcs | glyph_pcs | geometry_pcs | registration_pcs | span_pcs | set(store_census['known_own_Flags_store_sites']))
    scroll_domains = scroll_clear_scalar_domains(station, functions, store_census, flag_addresses)
    scroll_pcs = {row['PC'] for row in scroll_domains['covered_sites']}
    assert not scroll_pcs.intersection(input_pcs | glyph_pcs | geometry_pcs | registration_pcs | span_pcs | rectangle_pcs | set(store_census['known_own_Flags_store_sites']))
    seed_domains = fixed_fill_seed_domains(station, functions, store_census, flag_addresses)
    seed_pcs = {row['PC'] for row in seed_domains['covered_sites']}
    assert not seed_pcs.intersection(input_pcs | glyph_pcs | geometry_pcs | registration_pcs | span_pcs | rectangle_pcs | scroll_pcs | set(store_census['known_own_Flags_store_sites']))
    vertical_domains = vertical_outline_store_domains(station, functions, store_census, flag_addresses)
    vertical_pcs = {row['PC'] for row in vertical_domains['covered_sites']}
    assert not vertical_pcs.intersection(input_pcs | glyph_pcs | geometry_pcs | registration_pcs | span_pcs | rectangle_pcs | scroll_pcs | seed_pcs | set(store_census['known_own_Flags_store_sites']))
    background_domains = background_scalar_store_domains(station, functions, store_census, flag_addresses)
    background_pcs = {row['PC'] for row in background_domains['covered_sites']}
    assert not background_pcs.intersection(input_pcs | glyph_pcs | geometry_pcs | registration_pcs | span_pcs | rectangle_pcs | scroll_pcs | seed_pcs | vertical_pcs | set(store_census['known_own_Flags_store_sites']))
    commit_domains = geometry_commit_store_domains(station, functions, store_census)
    commit_pcs = {row['PC'] for row in commit_domains['covered_sites']}
    assert not commit_pcs.intersection(input_pcs | glyph_pcs | geometry_pcs | registration_pcs | span_pcs | rectangle_pcs | scroll_pcs | seed_pcs | vertical_pcs | background_pcs | set(store_census['known_own_Flags_store_sites']))
    save_name_domains = save_name_scalar_store_domains(station, functions, store_census, flag_addresses)
    save_name_pcs = {row['PC'] for row in save_name_domains['covered_sites']}
    assert not save_name_pcs.intersection(input_pcs | glyph_pcs | geometry_pcs | registration_pcs | span_pcs | rectangle_pcs | scroll_pcs | seed_pcs | vertical_pcs | background_pcs | commit_pcs | set(store_census['known_own_Flags_store_sites']))
    secondary_evidence, secondary_digest = domain_report('SecondaryPointEditBoundsInspection.json', 'InspectSecondaryPointEditBounds.py')
    secondary_domains = secondary_map_edit_store_domains(store_census, secondary_evidence, secondary_digest, flag_addresses)
    secondary_pcs = {row['PC'] for row in secondary_domains['covered_sites']}
    assert not secondary_pcs.intersection(input_pcs | glyph_pcs | geometry_pcs | registration_pcs | span_pcs | rectangle_pcs | scroll_pcs | seed_pcs | vertical_pcs | background_pcs | commit_pcs | save_name_pcs | set(store_census['known_own_Flags_store_sites']))
    primary_domains=primary_map_edit_store_domains(station,functions,store_census,flag_addresses)
    primary_pcs={row['PC'] for row in primary_domains['covered_sites']}
    assert not primary_pcs.intersection(input_pcs | glyph_pcs | geometry_pcs | registration_pcs | span_pcs | rectangle_pcs | scroll_pcs | seed_pcs | vertical_pcs | background_pcs | commit_pcs | save_name_pcs | secondary_pcs | set(store_census['known_own_Flags_store_sites']))
    random_domains=random_state_store_domains(station,functions,store_census,flow,flag_addresses)
    random_pcs={row['PC'] for row in random_domains['covered_sites']}
    assert not random_pcs.intersection(input_pcs | glyph_pcs | geometry_pcs | registration_pcs | span_pcs | rectangle_pcs | scroll_pcs | seed_pcs | vertical_pcs | background_pcs | commit_pcs | save_name_pcs | secondary_pcs | primary_pcs | set(store_census['known_own_Flags_store_sites']))
    opcode_domains=draw_list_opcode_store_domains(station,functions,store_census,disk,entries,flag_addresses,flow)
    opcode_pcs={row['PC'] for row in opcode_domains['covered_sites']}
    assert not opcode_pcs.intersection(input_pcs | glyph_pcs | geometry_pcs | registration_pcs | span_pcs | rectangle_pcs | scroll_pcs | seed_pcs | vertical_pcs | background_pcs | commit_pcs | save_name_pcs | secondary_pcs | primary_pcs | random_pcs | set(store_census['known_own_Flags_store_sites']))
    sprite_domains=sprite_line_table_store_domains(station,store_census,flag_addresses)
    sprite_pcs={row['PC'] for row in sprite_domains['covered_sites']}
    previous_scalar_pcs=(input_pcs | glyph_pcs | geometry_pcs | registration_pcs | span_pcs
        | rectangle_pcs | scroll_pcs | seed_pcs | vertical_pcs | background_pcs | commit_pcs
        | save_name_pcs | secondary_pcs | primary_pcs | random_pcs | opcode_pcs
        | set(store_census['known_own_Flags_store_sites']))
    assert not sprite_pcs.intersection(previous_scalar_pcs)
    invalidation_domain=invalidate_index_store_domain(station,store_census,flag_addresses)
    invalidation_pcs={row['PC'] for row in invalidation_domain['covered_sites']}
    assert not invalidation_pcs.intersection(previous_scalar_pcs | sprite_pcs)
    settings_domains=settings_label_store_domains(station,store_census,flow,disk,entries,flag_addresses)
    settings_pcs={row['PC'] for row in settings_domains['covered_sites']}
    assert not settings_pcs.intersection(previous_scalar_pcs | sprite_pcs | invalidation_pcs)
    move_domains=move_draw_item_scalar_domains(station,store_census,flag_addresses)
    move_pcs={row['PC'] for row in move_domains['covered_sites']}
    assert not move_pcs.intersection(previous_scalar_pcs | sprite_pcs | invalidation_pcs | settings_pcs)
    rebuild_domains=rebuild_head_scalar_domains(station,store_census,flag_addresses)
    rebuild_pcs={row['PC'] for row in rebuild_domains['covered_sites']}
    assert not rebuild_pcs.intersection(previous_scalar_pcs | sprite_pcs | invalidation_pcs | settings_pcs | move_pcs)
    market_domains=market_generation_scalar_domains(station,store_census,flag_addresses)
    market_pcs={row['PC'] for row in market_domains['covered_sites']}
    assert not market_pcs.intersection(previous_scalar_pcs | sprite_pcs | invalidation_pcs | settings_pcs | move_pcs | rebuild_pcs)
    settings_action_domains=settings_action_scalar_domains(station,store_census,flag_addresses)
    settings_action_pcs={row['PC'] for row in settings_action_domains['covered_sites']}
    assert not settings_action_pcs.intersection(previous_scalar_pcs | sprite_pcs | invalidation_pcs | settings_pcs | move_pcs | rebuild_pcs | market_pcs)
    boot_domains=station_boot_scalar_domains(flow,store_census,opcode_domains,flag_addresses)
    transition_domains=flight_transition_seed_domains(station,store_census,flag_addresses)
    transition_pcs={row['PC'] for row in transition_domains['covered_sites']}
    assert not transition_pcs.intersection(previous_scalar_pcs | sprite_pcs | invalidation_pcs | settings_pcs | move_pcs | rebuild_pcs | market_pcs | settings_action_pcs)
    pointer_scalar_domains=pointer_scalar_store_domains(station,store_census,pointer_domains,flag_addresses)
    pointer_scalar_pcs={row['PC'] for row in pointer_scalar_domains['covered_sites']}
    assert not pointer_scalar_pcs.intersection(previous_scalar_pcs | sprite_pcs | invalidation_pcs | settings_pcs | move_pcs | rebuild_pcs | market_pcs | settings_action_pcs | transition_pcs)
    unpack_domains=backdrop_unpack_scalar_domains(store_census,unpack_evidence,unpack_digest,flag_addresses)
    scalar_partition={}
    scalar_groups=(input_store_domains,glyph_store_domains,geometry_domains,registration_domains,
        span_domains,rectangle_domains,scroll_domains,seed_domains,vertical_domains,
        background_domains,commit_domains,save_name_domains,secondary_domains,primary_domains,
        random_domains,opcode_domains,sprite_domains,invalidation_domain,settings_domains,
        move_domains,rebuild_domains,market_domains,settings_action_domains,transition_domains,
        pointer_scalar_domains,unpack_domains)
    for number,domain in enumerate(scalar_groups):
        for row in domain['covered_sites']:
            key=('Station',row['PC'])
            assert key not in scalar_partition,key
            scalar_partition[key]=number
    for pc in store_census['known_own_Flags_store_sites']:
        key=('Station',pc)
        assert key not in scalar_partition,key
        scalar_partition[key]='known_Flags_writer'
    for row in boot_domains['covered_sites']:
        key=('StationBoot',row['PC'])
        assert key not in scalar_partition,key
        scalar_partition[key]='StationBoot'
    scalar_universe={(group['region'],site['PC']) for group in store_census['groups']
        if group['kind']=='indirect_data' for site in group['sites']}
    assert set(scalar_partition)==scalar_universe and len(scalar_universe)==733
    frame_frontier=centered_frame_flag_frontier(station)
    offset4_contexts=indexed_offset4_contexts(flow,station,input_store_domains)
    flag_literals=direct_Flags_literal_references(flow,station,flag_addresses)
    result = dict(passed=True, source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        centered_frame_bit3_dependency_frontier=frame_frontier,
        indexed_offset4_access_contexts=offset4_contexts,
        direct_Flags_literal_reference_census=flag_literals,
        backdrop_unpack_scalar_store_domains=unpack_domains,
        indirect_scalar_partition=dict(covered_positions=len(scalar_partition),
            known_Flags_writer_positions=5,remaining_positions=[],phase_and_PC_keys_checked=True,
            pairwise_disjoint_groups=True,all_destination_claims_retain_their_preconditions=True,
            global_Flags_invariant_or_bit3_role_proved=False),
        functions_sha256=sha256(functions_bytes).hexdigest(),
        station_potential_store_census=store_census,
        fixed_input_scalar_store_domains=input_store_domains,
        glyph_scalar_store_domains=glyph_store_domains,
        remaining_indirect_data_sites_after_known_Flags_input_and_glyph_groups=remaining_indirect,
        geometry_scalar_store_domains=geometry_domains,
        remaining_indirect_data_sites_after_geometry_group=remaining_indirect - len(geometry_pcs),
        registration_scalar_store_domains=registration_domains,
        remaining_indirect_data_sites_after_registration_group=remaining_indirect - len(geometry_pcs | registration_pcs),
        low_byte_span_scalar_store_domains=span_domains,
        remaining_indirect_data_sites_after_low_byte_span_group=remaining_indirect - len(geometry_pcs | registration_pcs | span_pcs),
        rectangle_scalar_store_domains=rectangle_domains,
        remaining_indirect_data_sites_after_rectangle_group=remaining_indirect - len(geometry_pcs | registration_pcs | span_pcs | rectangle_pcs),
        scroll_clear_scalar_store_domains=scroll_domains,
        remaining_indirect_data_sites_after_scroll_clear_group=remaining_indirect - len(geometry_pcs | registration_pcs | span_pcs | rectangle_pcs | scroll_pcs),
        fixed_fill_seed_store_domains=seed_domains,
        remaining_indirect_data_sites_after_fixed_fill_seeds=remaining_indirect - len(geometry_pcs | registration_pcs | span_pcs | rectangle_pcs | scroll_pcs | seed_pcs),
        vertical_outline_scalar_store_domains=vertical_domains,
        remaining_indirect_data_sites_after_vertical_outline=remaining_indirect - len(geometry_pcs | registration_pcs | span_pcs | rectangle_pcs | scroll_pcs | seed_pcs | vertical_pcs),
        background_scalar_store_domains=background_domains,
        remaining_indirect_data_sites_after_background=remaining_indirect - len(geometry_pcs | registration_pcs | span_pcs | rectangle_pcs | scroll_pcs | seed_pcs | vertical_pcs | background_pcs),
        geometry_commit_scalar_store_domains=commit_domains,
        remaining_indirect_data_sites_after_geometry_commit=remaining_indirect - len(geometry_pcs | registration_pcs | span_pcs | rectangle_pcs | scroll_pcs | seed_pcs | vertical_pcs | background_pcs | commit_pcs),
        save_name_scalar_store_domains=save_name_domains,
        remaining_indirect_data_sites_after_save_name=remaining_indirect - len(geometry_pcs | registration_pcs | span_pcs | rectangle_pcs | scroll_pcs | seed_pcs | vertical_pcs | background_pcs | commit_pcs | save_name_pcs),
        secondary_map_edit_scalar_store_domains=secondary_domains,
        remaining_indirect_data_sites_after_secondary_map_edits=remaining_indirect - len(geometry_pcs | registration_pcs | span_pcs | rectangle_pcs | scroll_pcs | seed_pcs | vertical_pcs | background_pcs | commit_pcs | save_name_pcs | secondary_pcs),
        primary_map_edit_scalar_store_domains=primary_domains,
        remaining_indirect_data_sites_after_primary_map_edits=remaining_indirect - len(geometry_pcs | registration_pcs | span_pcs | rectangle_pcs | scroll_pcs | seed_pcs | vertical_pcs | background_pcs | commit_pcs | save_name_pcs | secondary_pcs | primary_pcs),
        random_state_scalar_store_domains=random_domains,
        remaining_indirect_data_sites_after_random_state=remaining_indirect - len(geometry_pcs | registration_pcs | span_pcs | rectangle_pcs | scroll_pcs | seed_pcs | vertical_pcs | background_pcs | commit_pcs | save_name_pcs | secondary_pcs | primary_pcs | random_pcs),
        pointer_drawing_scalar_store_domains=pointer_scalar_domains,
        remaining_indirect_data_sites_after_pointer_drawing=(
            store_census['potential_store_site_counts']['indirect_data']
            -len(previous_scalar_pcs | sprite_pcs | invalidation_pcs | settings_pcs | move_pcs | rebuild_pcs | market_pcs | settings_action_pcs | transition_pcs | pointer_scalar_pcs)
            -boot_domains['covered_site_count']),
        flight_transition_seed_scalar_store_domains=transition_domains,
        remaining_indirect_data_sites_after_flight_transition=(
            store_census['potential_store_site_counts']['indirect_data']
            -len(previous_scalar_pcs | sprite_pcs | invalidation_pcs | settings_pcs | move_pcs | rebuild_pcs | market_pcs | settings_action_pcs | transition_pcs)
            -boot_domains['covered_site_count']),
        station_boot_scalar_store_domains=boot_domains,
        remaining_indirect_data_sites_after_station_boot=(
            store_census['potential_store_site_counts']['indirect_data']
            -len(previous_scalar_pcs | sprite_pcs | invalidation_pcs | settings_pcs | move_pcs | rebuild_pcs | market_pcs | settings_action_pcs)
            -boot_domains['covered_site_count']),
        settings_action_scalar_store_domains=settings_action_domains,
        remaining_indirect_data_sites_after_settings_actions=(
            store_census['potential_store_site_counts']['indirect_data']
            -len(previous_scalar_pcs | sprite_pcs | invalidation_pcs | settings_pcs | move_pcs | rebuild_pcs | market_pcs | settings_action_pcs)),
        market_generation_scalar_store_domains=market_domains,
        remaining_indirect_data_sites_after_market_generation=(
            store_census['potential_store_site_counts']['indirect_data']
            -len(previous_scalar_pcs | sprite_pcs | invalidation_pcs | settings_pcs | move_pcs | rebuild_pcs | market_pcs)),
        rebuild_head_scalar_store_domains=rebuild_domains,
        remaining_indirect_data_sites_after_rebuild_head=(
            store_census['potential_store_site_counts']['indirect_data']
            -len(previous_scalar_pcs | sprite_pcs | invalidation_pcs | settings_pcs | move_pcs | rebuild_pcs)),
        move_draw_item_scalar_store_domains=move_domains,
        remaining_indirect_data_sites_after_move_draw_item=(
            store_census['potential_store_site_counts']['indirect_data']
            -len(previous_scalar_pcs | sprite_pcs | invalidation_pcs | settings_pcs | move_pcs)),
        settings_label_scalar_store_domains=settings_domains,
        remaining_indirect_data_sites_after_settings_labels=(
            store_census['potential_store_site_counts']['indirect_data']
            -len(previous_scalar_pcs | sprite_pcs | invalidation_pcs | settings_pcs)),
        invalidate_index_scalar_store_domain=invalidation_domain,
        remaining_indirect_data_sites_after_index_invalidation=(
            store_census['potential_store_site_counts']['indirect_data']
            -len(previous_scalar_pcs | sprite_pcs | invalidation_pcs)),
        sprite_line_table_scalar_store_domains=sprite_domains,
        remaining_indirect_data_sites_after_sprite_line_table=(
            store_census['potential_store_site_counts']['indirect_data']
            -len(previous_scalar_pcs | sprite_pcs)),
        draw_list_opcode_scalar_store_domains=opcode_domains,
        remaining_indirect_data_sites_after_draw_list_opcode=remaining_indirect - len(geometry_pcs | registration_pcs | span_pcs | rectangle_pcs | scroll_pcs | seed_pcs | vertical_pcs | background_pcs | commit_pcs | save_name_pcs | secondary_pcs | primary_pcs | random_pcs | opcode_pcs),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_instructions_physically_checked=checked, direct_accessor_calls=calls,
        call_field_offset_counts=dict(sorted(Counter(row['field_offset'] for row in calls).items())),
        direct_flag_accessor_use_frontiers=reader_frontiers,
        centered_item_frame_handoff=dict(read_PC=0xC2FC, mask_PC=0xC2FD, mask=0x1F,
            call_PC=0xC300, target=0xC39E, bit3_retained_at_handoff=True,
            outside_the_nine_direct_flags_accessor_calls=True),
        field_address_formula='(16*index + 0xF0FD + field_offset) & 65535',
        all_65536_indices_checked_for_four_original_field_offsets=True,
        flag_store_sites=[station[pc] for pc in sorted(stores)], bit3_preserved_by_three_store_transforms=True,
        absolute_store_count=absolute_count, absolute_numeric_flag_overlaps=absolute_hits,
        sole_absolute_overlap_is_Action_Component1_high_byte_in_separate_program_phase=True,
        fixed_block_report_sha256=sha256(fixed_bytes).hexdigest(),
        fixed_LDIR_sites_disjoint_from_flags_for_original_setups=fixed['fixed_LDIR_sites'],
        fixed_block_setup_conditions_including_fresh_boot_code_not_removed=True,
        screen_copy=dict(own_LDI_sites=screen_sites, rounds=27, copied_bytes=6912,
            source_interval=[0x4000, 0x5B00], destination_interval=[0xC000, 0xDB00],
            interval_endpoints_exclusive=True, condition='JP PE after 256 LDI, BC nonzero',
            original_commands_and_context_preserving_interrupts_required=True,
            flags_intersection=False),
        block_sites_before_reused_domain_proofs=pending_blocks,
        reused_conditional_block_domains=domain_evidence,
        pointer_background_static_domains=pointer_domains,
        parent_pointer_CPU_profile_retained_as_normal_shape_zero_owner_not_rerun=True,
        window_icon_static_domains=icon_domains,
        window_icon_entry_reference_census=icon_references,
        icon_entry_reference_source_map_sha256=sha256(source_map_bytes).hexdigest(),
        parent_window_icon_CPU_profile_retained_as_BC_zero_source_9000_not_rerun=True,
        block_sites_with_excluded_flags_destination=296,
        final_indirect_data_partition=dict(total_registered_sites=len(scalar_universe),
            conditionally_classified_sites=len(scalar_partition),
            unclassified_sites=len(scalar_universe-set(scalar_partition)),
            historical_remaining_counts_above_are_intermediate=True,
            caller_pointer_stack_and_opcode_conditions_not_globally_proved=True),
        legacy_return_publication=publication,
        remaining_block_sites_without_this_exclusion=[],
        all_registered_block_sites_conditionally_accounted_for=True,
        cached_flags_address=0xCA20, cached_flags_literal_references=cache_references,
        cached_flags_named_readers=cache_readers,
        cache_effect_scope='after verified AND, not interrupted prefix or arbitrary memory aliases',
        all_other_block_destinations_and_opcode_mutations_exhausted=False,
        indirect_entry_prefix_bypass_other_store_and_stack_writers_exhausted=False,
        flag_bit3_globally_unused_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'InterfaceFlagAccessorsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, direct_calls=21, flag_store_sites=5, checked_field_addresses=262144)))
    return result


if __name__ == '__main__':
    inspect()
