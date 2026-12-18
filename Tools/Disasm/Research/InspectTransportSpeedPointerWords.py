"""Полные little-endian совпадения адресов скоростей в исходных файлах TRD.

Документация: ../../../Docs/StationTransportTradeTables.md#словные-совпадения-в-полном-stationf
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT
from CheckShipCapacitySkimmerAlias import inspect_transport_literal_references
from BankScreenStrips import additional_tables, tables
from InspectRenderHeaderAbsoluteAccesses import absolute_operand


def scan(data, targets):
    return [(offset, int.from_bytes(data[offset:offset + 2], 'little'))
            for offset in range(len(data) - 1)
            if int.from_bytes(data[offset:offset + 2], 'little') in targets]


def inspect_other_files(disk, manifest, flow, source_map, targets):
    entries = [row for row in manifest['entries'] if not row['deleted'] and row['slot'] != 4]
    payloads = {row['slot']: disk[row['offset']:row['offset'] + row['length']] for row in entries}
    for row in entries:
        assert sha256(payloads[row['slot']]).hexdigest() == row['payload_sha256']
    strips = tables(payloads) + additional_tables(payloads)
    instructions = {(row['slot'], row['offset']): row for region in flow for row in region['instructions']}
    expected_code = {(7, 0x10F5): (0xDA98, 'LD (#DA98),A'),
                     (17, 0x4C68): (0xF798, 'LD (#F798),A')}
    hits = []
    for slot, data in payloads.items():
        for offset, value in scan(data, targets):
            owner, = [item for item in source_map if item['slot'] == slot
                      and item['offset'] <= offset and offset + 2 <= item['offset'] + item['length']]
            hit = dict(slot=slot, file_offset=offset, numeric_value=value, path=owner['path'])
            if owner['kind'] == 'code':
                target, operation = expected_code[slot, offset]
                row = instructions[slot, offset]
                raw = bytes.fromhex(row['hex'])
                assert raw == data[offset:offset + 3] == b'\x32' + target.to_bytes(2, 'little')
                assert row['operation'] == operation
                hit.update(role='opcode_and_low_address_byte', instruction=operation,
                           actual_address=target, instruction_PC=row['address'])
            elif slot in (9, 26, 27):
                assert owner['kind'] == 'resource' and owner['path'].startswith('Source/Screens/')
                hit['role'] = 'packed_screen_file_bytes'
            elif slot == 30:
                assert owner['path'].endswith('/PixelPairs.bin') and owner['kind'] == 'binary_resource'
                hit['role'] = 'scene_pixel_bytes'
            else:
                strip, = [row for table in strips if table['slot'] == slot and table['path'] == owner['path']
                          for row in table['rows'] if row['start'] + 3 <= offset and offset + 2 <= row['end']]
                hit.update(role='bank_strip_pixel_bytes', strip=strip['index'],
                           pixel_offset=offset - strip['start'] - 3)
            hits.append(hit)
    counts = {role: sum(row['role'] == role for row in hits) for role in {row['role'] for row in hits}}
    assert counts == {'opcode_and_low_address_byte': 2, 'packed_screen_file_bytes': 3,
                      'scene_pixel_bytes': 2, 'bank_strip_pixel_bytes': 22}
    return dict(logical_files_scanned=len(entries), logical_bytes_scanned=sum(map(len, payloads.values())),
                counts_by_role=dict(sorted(counts.items())), raw_word_matches=hits,
                complete_LE_word_speed_pointers_found=False)


def inspect_transport_window_alias(disk,manifest,flow,reports):
    """Фиксированная страница транспорта и числовые совпадения в верхнем окне."""
    entries={row['slot']:row for row in manifest['entries']}
    fixed=range(0x9802,0x9839)
    upper=range(0xD802,0xD839)
    code={(group['name'],row['address']):row for group in flow for row in group['instructions']}
    accesses=[]
    absolute_index_loads = 0
    index_base_candidates = []
    for (region,pc),row in code.items():
        raw=bytes.fromhex(row['hex'])
        offset=entries[row['slot']]['offset']+row['offset']
        assert disk[offset:offset+len(raw)]==raw
        if len(raw) == 4 and raw[0] in (0xDD, 0xFD) and raw[1] == 0x21:
            absolute_index_loads += 1
            base = int.from_bytes(raw[2:], 'little')
            register = 'IX' if raw[0] == 0xDD else 'IY'
            assert row['operation'] == f'LD {register},#{base:04X}'
            if any(window.start - 127 <= base < window.stop + 128 for window in (fixed, upper)):
                index_base_candidates.append(dict(region=region, PC=pc, register=register, base=base))
        decoded=absolute_operand(raw)
        if decoded is None or decoded[0]=='immediate_word':
            continue
        mode,address,width=decoded
        last=address+width-1
        if address in fixed or last in fixed:
            raise AssertionError(('Новый прямой доступ к таблицам транспорта',region,pc,decoded))
        if address in upper or last in upper:
            accesses.append((region,pc,mode,address,width))
    expected=[('Action',0xA99C,'write',0xD82D,1),('Controls',0xD802,'write',0xD80E,1)]
    assert accesses==expected
    assert absolute_index_loads == 95 and not index_base_candidates
    registry=json.loads((reports/'ModifiedCode.json').read_bytes())
    bank4=json.loads((reports/'ActionBank4DataWrites.json').read_bytes())
    cases=[]
    for region,pc,mode,address,width in accesses:
        rows=bank4 if region=='Action' else registry
        match,=[row for row in rows
                if (row['region'],row['writer'],row['target'],row['size'])==(region,pc,address,width)]
        bank,slot=(4,24) if region=='Action' else (1,22)
        assert (match['target_bank'],match['target_slot'])==(bank,slot)
        source=code[region,pc]
        assert (source['slot'],source['offset'])==(match['writer_slot'],match['writer_offset'])
        physical=entries[slot]['offset']+match['target_offset']
        assert address-0xC000==match['target_offset']
        cases.append(dict(region=region,PC=pc,operation=mode,CPU_address=address,
                          same_offset_in_bank2=address-0x4000,physical_target_bank=bank,
                          physical_target_slot=slot,physical_target_disk_offset=physical,
                          original_target_hex=disk[physical:physical+width].hex(),source=match['path']))
    assert code['Controls',0xD80D]['hex']=='18fe'
    assert cases[1]['original_target_hex']=='fe'
    # В этих трёх станционных префиксах D800 является базой экранных атрибутов.
    screens=[]
    for name,prefix,expected_bank,mode,access_PC in (
            ('PrepareFlightTransition',0x7E64,7,'write',0x7E75),
            ('RestoreBackground',0x9D25,3,'read_on_background_tile',0x9D78),
            ('ScrollWindowRows',0xA1DC,7,'write',0xA1EA)):
        screens.append(dict(function=name,prefix=prefix,expected_bank=expected_bank,
                            mode=mode, screen_access_PC=access_PC,
                            upper_screen_address_domain=[0xD800, 0xDB00],
                            numeric_overlap_range_end_exclusive=[upper.start, upper.stop]))
    prefixes={
        0x7E64:('LD A,#1F','LD BC,#7FFD','OUT (C),A','LD HL,#D800','LD DE,#D801',
                'LD BC,#02FF','LD (HL),L','LDIR'),
        0x9D25:('LD A,#13','CALL #6396','LD HL,#5800','LD DE,#D800','LD B,#85',
                'EXX','LD HL,#8600','LD DE,#4000','LD BC,#C000'),
        0x9D77:('EXX','LD A,(DE)','LD C,A','EXX',"EX AF,AF'",'INC E','JR NZ,#9D81',
                'ADD A,#08','LD D,A','INC HL','EXX','LD (HL),C','INC HL','INC DE',
                'EXX','LD A,H','CP #89','JP C,#9D3C'),
        0xA1DC:('LD A,#17','CALL #639F','LD HL,#5800','LD DE,#D800','LD BC,#0300','LDIR'),
    }
    for start, operations in prefixes.items():
        pc = start
        for expected_operation in operations:
            instruction=code['Station',pc]
            assert instruction['operation']==expected_operation
            pc+=len(bytes.fromhex(instruction['hex']))
    selectors=((0x6396,'PUSH BC|LD C,A|LD A,(#6306)|AND #F8|OR C|POP BC'),
               (0x639F,'PUSH BC|LD (#6306),A|LD BC,#7FFD|OUT (C),A|POP BC|RET'))
    for pc,operations in selectors:
        for expected_operation in operations.split('|'):
            instruction=code['Station',pc]
            assert instruction['operation']==expected_operation
            pc+=len(bytes.fromhex(instruction['hex']))
    return dict(instructions_verified=len(code),fixed_range_end_exclusive=[fixed.start,fixed.stop],
                upper_alias_range_end_exclusive=[upper.start,upper.stop],physical_transport_bank=2,
                direct_memory_accesses_to_transport=0,upper_window_numeric_matches=cases,
                literal_index_loads_checked=absolute_index_loads,
                signed_index_base_candidates=index_base_candidates,
                other_bank_screen_attribute_prefixes=screens,
                normal_bank_selection_and_original_code_required=True,
                computed_addresses_stack_block_and_ROM_proved=False)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 4)
    data = disk[entry['offset']:entry['offset'] + entry['allocated_length']]
    assert data == (ROOT / (entry['path'] + '.sectors.bin')).read_bytes()
    targets = {0x9805 + 5 * index for index in range(11)}
    assert len(targets) == 11
    # Положительный контроль включает все искомые значения, в том числе пару на самом конце блока.
    fixture = b''.join(b'\x00' + address.to_bytes(2, 'little') for address in sorted(targets))
    expected = [(3 * index + 1, address) for index, address in enumerate(sorted(targets))]
    assert scan(fixture, targets) == expected
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    literal = inspect_transport_literal_references(flow, disk, manifest)
    rows = [row for group in flow if group['name'] in ('Station', 'StationBoot')
            for row in group['instructions'] if row['slot'] == 4]
    # Проверка владельцев обоих байтов каждого полного числового совпадения.
    matches = []
    for offset, address in scan(data, targets):
        covering = [row for row in rows if row['offset'] <= offset
                    and offset + 2 <= row['offset'] + len(bytes.fromhex(row['hex']))]
        assert len(covering) == 1
        row = covering[0]
        assert (offset, address, row['address'], row['operation']) == (
            0x1AD8, 0x9819, 0x782B, 'LD HL,#9819')
        assert offset == row['offset'] + 1
        following = next(item for item in rows if item['address'] == row['address'] + 3)
        assert following['operation'] == 'LD (#6320),HL'
        raw = bytes.fromhex(following['hex'])
        assert data[following['offset']:following['offset'] + len(raw)] == raw
        matches.append(dict(file_offset=offset, numeric_value=address,
            instruction_PC=row['address'], instruction=row['operation'],
            following_PC=following['address'], following_operation=following['operation'],
            role='packed_text_cursor_X_25_Y_152', actual_pointer_to_speed_field=False))
    assert len(matches) == 1
    source_map_bytes = (reports / 'SourceMap.json').read_bytes()
    other_files = inspect_other_files(disk, manifest, flow, json.loads(source_map_bytes), targets)
    window_alias=inspect_transport_window_alias(disk,manifest,flow,reports)
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        literal_inspection_helper_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckShipCapacitySkimmerAlias.py').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), slot=4,
        disk_offset=entry['offset'], physical_bytes_scanned=len(data),
        source_allocation_sha256=sha256(data).hexdigest(), searched_addresses=sorted(targets),
        positive_control_pairs=11, final_pair_at_end_checked=True,
        raw_word_matches=matches, matches_outside_registered_instructions=0,
        other_active_logical_files=other_files, source_map_sha256=sha256(source_map_bytes).hexdigest(),
        bank2_window_alias=window_alias,
        complete_LE_word_speed_pointers_found=False,
        registered_literal_inventory=literal,
        split_byte_computed_compressed_or_other_image_pointers_exhausted=False,
        other_consumers_global_nonuse_or_speed_units_proved=False,
        field_names_or_original_bytes_changed=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'TransportSpeedPointerWordsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, physical_bytes_scanned=len(data), raw_matches=len(matches),
                         complete_LE_word_speed_pointers_found=False)))


if __name__ == '__main__':
    inspect()
