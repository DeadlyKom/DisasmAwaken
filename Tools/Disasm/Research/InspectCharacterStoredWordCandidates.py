"""Двухбайтовые числовые совпадения строк абонентов в физическом STATIONF.

Документация: ../../../Docs/AuxiliaryMapPoints.md#двухбайтовые-значения-в-исходном-stationf
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from VerifySources import structure_symbols

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 4)
    data = disk[entry['offset']:entry['offset'] + entry['length']]
    source_map_bytes = (reports / 'SourceMap.json').read_bytes()
    spans = [row for row in json.loads(source_map_bytes) if row['slot'] == 4]
    owners = [None] * len(data)
    for number, row in enumerate(spans):
        for offset in range(row['offset'], row['offset'] + row['length']):
            assert owners[offset] is None
            owners[offset] = number
    assert all(value is not None for value in owners)
    symbols = structure_symbols()
    assert symbols['FPOINTERRASTERROW'] == 4 and symbols['FSTATIONITEMINDEXPAIR'] == 2
    assert symbols['FINTERFACEITEM'] == 16 and symbols['FINTERFACEITEM.DRAWHANDLER'] == 12
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    instructions = [row for region in flow if region['name'] in ('Station', 'StationBoot')
                    for row in region['instructions'] if row['slot'] == 4]
    instruction_owners = {}
    for row in instructions:
        raw = bytes.fromhex(row['hex'])
        assert data[row['offset']:row['offset'] + len(raw)] == raw
        for offset in range(row['offset'], row['offset'] + len(raw)):
            assert offset not in instruction_owners
            instruction_owners[offset] = row
    hits, index_words = [], []
    # Поиск всех соседних байтов, выравнивание и принадлежность полю определяются только после совпадения.
    for offset in range(len(data) - 1):
        value = data[offset] + 256 * data[offset + 1]
        if not 0xE0E4 <= value < 0xE262:
            continue
        assert owners[offset] == owners[offset + 1]
        number = owners[offset]
        owner = spans[number]
        relative = offset - owner['offset']
        row = dict(file_offset=offset, value=value, source_span_index=number)
        if owner['kind'] == 'code':
            first, second = instruction_owners[offset], instruction_owners[offset + 1]
            if first is not second:
                row['layout'] = 'cross_instruction_bytes'
            elif len(bytes.fromhex(first['hex'])) >= 3 and offset == first['offset'] + len(bytes.fromhex(first['hex'])) - 2 and re.search(r'#' + f'{value:04X}' + r'(?![0-9A-F])', first['operation']):
                row['layout'] = 'decoded_16bit_literal'
            else:
                row['layout'] = 'instruction_non_address_bytes'
        elif owner['kind'] == 'binary_resource':
            row['layout'] = 'binary_resource_bytes_not_qualified_as_pointer'
        elif owner['path'].endswith('/PointerSprites.asm'):
            assert relative % 4 == 3
            row['layout'] = 'cross_pointer_raster_rows'
        elif owner['path'].endswith(('/MissionTexts.asm', '/MissionCancelMessage.asm', '/ContextMenuText.asm')):
            row['layout'] = 'declared_CP866_text_bytes'
        elif owner['path'].endswith('/InitialItemIndex.asm'):
            if relative % 2:
                row['layout'] = 'cross_index_pair_bytes'
            else:
                row.update(layout='stored_index_key', pair=relative // 2)
                index_words.append(dict(file_offset=offset, pair=relative // 2, value=value))
        elif owner['path'].endswith('/InterfaceItems.asm'):
            assert relative % 16 == 11
            row['layout'] = 'cross_interface_field_bytes'
        elif owner['path'].endswith('/DrawList.asm'):
            assert relative % 2 == 1
            row['layout'] = 'cross_draw_pointer_bytes'
        else:
            raise AssertionError(('unreviewed_typed_owner', owner['path'], offset))
        hits.append(row)
    assert len(hits) == 624
    assert Counter(spans[row['source_span_index']]['kind'] for row in hits) == {'code': 142, 'typed_data': 37, 'binary_resource': 445}
    assert [(row['pair'], row['value']) for row in index_words] == [(37, 0xE12D), (63, 0xE12D), (92, 0xE1C9)]
    # CPU-проверка условного преобразования двух различных ключей, адрес назначения не разыменовывается.
    from CheckMusic import Simulator, get_registers, PC, SP
    from skoolkit.simutils import H, L, B, C
    memory = bytearray(65536)
    memory[0x6000:] = data
    station = {row['address']: row for region in flow if region['name'] == 'Station' for row in region['instructions']}
    address_domains = []
    cases = 0
    for key in sorted({row['value'] for row in index_words}):
        addresses = []
        for field in range(256):
            memory[0x7FFE:0x8000] = bytes([255, 63])
            cpu = Simulator(memory)
            cpu.registers[:] = get_registers(dict(SP=0x7FFE, HL=key, BC=0x369C, AF=field * 256 + 0xFF), None, False)
            cpu.registers[PC] = 0x9EED
            steps = 0
            while cpu.registers[PC] != 0x3FFF:
                assert steps < 32
                row = station[cpu.registers[PC]]
                raw = bytes.fromhex(row['hex'])
                assert bytes(memory[row['address']:row['address'] + len(raw)]) == raw
                cpu.run()
                steps += 1
            r = cpu.registers
            actual = r[H] * 256 + r[L]
            assert actual == (16 * key + 0xF0FD + field) & 65535
            assert actual < 0x4000 and (r[B], r[C], r[SP]) == (0x36, 0x9C, 0x8000)
            addresses.append(actual)
            cases += 1
        address_domains.append(dict(index_key=key, field_values=256, minimum=min(addresses), maximum=max(addresses)))
    assert cases == 512
    identity_bytes = (reports / 'MapCharacterTextIdentityVerification.json').read_bytes()
    identity = json.loads(identity_bytes)
    assert identity['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    expected_operands = {row['instruction']['offset'] + len(bytes.fromhex(row['instruction']['hex'])) - 2
                         for row in identity['full_current_text_address_inventory']['station_sites']}
    assert {row['file_offset'] for row in hits if row['layout'] == 'decoded_16bit_literal'} == expected_operands
    # Сохранение только владельцев найденных совпадений, полная разметка уже хранится в SourceMap.
    used = sorted({row['source_span_index'] for row in hits})
    compact_indices = {old: new for new, old in enumerate(used)}
    for row in hits:
        row['source_span_index'] = compact_indices[row['source_span_index']]
    reported_spans = [spans[index] for index in used]
    # Сопоставление бинарных владельцев с уже установленными байтовыми форматами, это не вывод о всех потребителях.
    welcome_bytes = (reports / 'WelcomeTextLayout.json').read_bytes()
    welcome = json.loads(welcome_bytes)
    assert welcome['passed'] and len(welcome['model_records']) == 16
    workspace_bytes = (reports / 'StationInitialWorkspaceVerification.json').read_bytes()
    workspace = json.loads(workspace_bytes)
    assert workspace['passed'] and workspace['TR_DOS_read_substituted']
    binary_formats = []
    binary_owners = Counter(row['source_span_index'] for row in hits
                            if row['layout'] == 'binary_resource_bytes_not_qualified_as_pointer')
    workspace_formats = {'INITIAL_STATION_ROW_HIGH': 'row_high_tail', 'INITIAL_STATION_ROW_LOW': 'row_low',
                         'INITIAL_STATION_COLUMN_BYTE': 'column', 'INITIAL_STATION_CELL_OWNERS': 'cell_owners'}
    for number, count in sorted(binary_owners.items()):
        span = reported_spans[number]
        raw = (ROOT / span['path']).read_bytes()
        assert raw == data[span['offset']:span['offset'] + span['length']]
        assert sha256(raw).hexdigest() == span['sha256']
        format_name = span.get('format', '')
        extra = {}
        if format_name.startswith('CP866_'):
            group = 'declared_byte_text'
        elif span['path'].endswith('/WelcomeModelLabels.bin'):
            expected = bytes([10]) + b''.join(row['text'].encode('cp866') + bytes([10]) for row in welcome['model_records'])
            assert raw == expected and len(raw) == 143
            cursor = span['offset'] + 0x6001
            for row in welcome['model_records']:
                assert row['address'] == cursor and row['length'] == len(row['text'].encode('cp866')) + 1
                cursor += row['length']
            assert cursor == 0xCD82
            group, format_name = 'declared_byte_text', 'WELCOME_16_LF_MODEL_LABELS'
        elif span['path'].endswith('/WelcomeTemplate.bin'):
            assert len(raw) == welcome['template_size'] == 151 and welcome['template_address'] == 0xCD82
            assert raw.count(1) == 3 and raw[-1] == 10
            group, format_name = 'declared_byte_text', 'WELCOME_4_BYTE_TEMPLATE_PARTS'
        elif format_name in workspace_formats:
            group = 'initial_byte_workspace'
            initial = workspace['first_write_groups'][workspace_formats[format_name]]
            assert initial['bytes'] == span['length']
            extra['reused_first_write_group'] = initial
        elif format_name == 'FONT_256_GLYPHS_8_ROWS':
            assert len(raw) == 256 * 8
            group = 'font_bitmap_rows'
            extra['glyph_row_locations'] = [dict(file_offset=row['file_offset'],
                first_glyph=(row['file_offset'] - span['offset']) // 8,
                first_row=(row['file_offset'] - span['offset']) % 8,
                second_glyph=(row['file_offset'] - span['offset'] + 1) // 8,
                second_row=(row['file_offset'] - span['offset'] + 1) % 8)
                for row in hits if row['source_span_index'] == number]
        else:
            raise AssertionError(('unreviewed_binary_format', span['path'], format_name))
        binary_formats.append(dict(source_span_index=number, numeric_matches=count,
            declared_format=format_name, format_group=group, **extra))
    binary_groups = Counter()
    for row in binary_formats:
        binary_groups[row['format_group']] += row['numeric_matches']
    assert binary_groups == {'declared_byte_text': 435, 'initial_byte_workspace': 8, 'font_bitmap_rows': 2}
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], source_map_sha256=sha256(source_map_bytes).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        structures_sha256=sha256((ROOT / 'Includes/Structs/Include.inc').read_bytes()).hexdigest(),
        source_spans=reported_spans, hits=hits, numeric_matches=len(hits),
        binary_resource_format_groups=dict(binary_groups), binary_resource_formats=binary_formats,
        welcome_layout_sha256=sha256(welcome_bytes).hexdigest(),
        reused_workspace_model_sha256=sha256(workspace_bytes).hexdigest(),
        original_workspace_model_reexecuted=False,
        declared_byte_formats_do_not_exhaust_other_word_or_pointer_consumers=True,
        identity_report_sha256=sha256(identity_bytes).hexdigest(),
        decoded_word_operands_match_qualified_station_sites=True,
        layout_counts=dict(Counter(row['layout'] for row in hits)), stored_index_words=index_words,
        GetItemField_prepared_CPU_cases=cases, computed_address_domains=address_domains,
        all_byte_field_offsets_checked=True, computed_destination_dereferenced=False,
        actual_origin_of_runtime_getter_arguments_proved=False,
        binary_resource_consumers_runtime_writers_and_code_as_data_not_exhausted=True,
        character_binding_established=False, CPU_execution=True, IRQ_executed=False,
        assembly_executed=False, native_execution=False)
    (reports / 'CharacterStoredWordCandidatesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print('Numeric words:', len(hits), 'getter CPU cases:', cases, 'layouts:', result['layout_counts'])
    return result


if __name__ == '__main__':
    inspect()
