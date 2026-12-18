"""Заголовок вызова абонента и исходные привязки 46 элементов интерфейса.

Документация: ../../../Docs/AuxiliaryMapPoints.md#заголовок-абонента-и-исходная-таблица-интерфейса
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from ArchivedSourceInventory import ARCHIVE_SHA256, load_sources
from CheckActiveItem import inspect_dispatch_activation_keys
from CheckMissionOfferArchivePresence import iter_packed_streams
from InspectStationComputedIconEntries import inspect as inspect_handlers


ROOT = Path(__file__).resolve().parents[3]


def archived_subscriber_binding(records, station, help_file, sources, files):
    objects = files['OBJECT  a']
    word = b'\x06\x8c\x05h\x06\x83'
    byte = b'\x06\x8c\x05g\x06\x83'
    assert objects[54:60] == [word + b'0,0', byte + b'%01000000',
        byte + b'0;NUM MESAG \x051Buttxt', word + b'BABON',
        word + b'#130A,#0205', word + b'BABON_,0']
    assert objects[64:67] == [word + b'BNEWS', word + b'#130F,#0205', word + b'BNEWS_,0']
    assert objects[258:264] == [word + b'0,0', byte + b'%00000001',
        byte + b'1;NUM MESAG \x051Wintxt', word + b'WABON',
        word + b'#0000,#0C0F', word + b'WABON_,0']
    assert objects[543:546] == [word + b'LINE_', word + b'BABON_', word + b'BNEWS_']

    handler = files['OBR2    a']
    assert handler[129] == b'BABON'
    assert handler[136:140] == [b'\x06\x8c\x05 \x06\x83\x03\x8c,WFOTO_', b'\x06\x8c\x054 NEWOBJ',
        b'\x06\x8c\x05 \x06\x83\x03\x8c,WABON_', b'\x06\x8c\x053\x06\x83NEWOBJ']
    renderer = files['OBR     a']
    assert renderer[969] == b'WABON_'
    assert renderer[976:978] == [b'\x06\x8c\x05 \x06\x83\x03\x8c,TABON1', b'\x06\x8c\x054 Outtxt']
    assert renderer[989] == b'\x06\x8c\x05 \x06\x83\x03\x8c,NABONS:\x054LIST'
    text = files['DATAT   a']
    assert text[311] == b'TABON1' and text[315] == b'NABONS'
    assert 'Имя абонента:'.encode('cp866') in text[312]
    assert 'Система:'.encode('cp866') in text[313]

    saved_bounds = [bytes.fromhex(row['bytes_hex'])[8:12] for row in records]
    assert [index for index, bounds in enumerate(saved_bounds) if bounds == bytes((10, 19, 5, 2))] == [2]
    assert bytes((15, 19, 5, 2)) not in saved_bounds
    assert bytes((0, 0, 15, 12)) not in saved_bounds
    assert records[2]['event_function'] == 'InstallGalaxyNewsCallback'
    assert records[2]['draw_function'] == 'DrawGalaxyNewsButton'
    assert objects[268:271] == [word + b'WFOTO', word + b'#0016,#0606', word + b'WFOTO_,0']
    assert renderer[1050:1055] == [
        b'\x06\x8c\x05>\x06\x82\x03{:\x03I:\x05 \x03|,\x05~',
        b'\x06\x8c\x05 \x06\x83\x03\x8b,FOTOS', b'\x06\x8c\x05%\x06\x82\x03\x8c,\x05\x8b',
        b'\x06\x8cPAGES PGFOTOS', b'\x06\x8c\x054 INWIN']
    copy = files['DOPPROC a']
    assert copy[24] == b'INWIN'
    assert copy[35] == b'\x06\x8c\x05 \x06\x83\x03~,32'
    assert copy[39] == b'\x06\x8c\x03O:\x03O:\x03O:\x03O'
    assert copy[1234] == b'\x06\x8c\x03I' and station[0x49BF:0x49C2] == bytes.fromhex('1FE63F')
    early = next(row for row in sources if row['member'] == 'awk4.trd' and row['name'] == 'XR1     C')
    assert early['content'].split(b'\r')[319] == b'.2      SRL H:RR L'
    tokenized = next(row for row in sources if row['member'] == 'awk4.trd' and row['name'] == 'XR1     a')
    assert tokenized['content'].split(b'\r')[311] == b'\x06\x88\x05>\x03{:\x05:\x05|'
    assert files['EQUS    a'][12] == b'PGFOTOS\x06\x85\x05f\x06\x82#17'
    assert files['EQUS    a'][14] == b'FOTOS\x06\x87\x05f\x06\x82#E700'
    assert files['EQUS    a'][40] == b'PKOL\x06\x88\x05f\x06\x8250'
    photos_base, photo_size, count = 0xE700, 4 * 32, 50
    assert photos_base + count * photo_size == 0x10000
    assert (help_file['parameter'], help_file['length'], help_file['allocated_length']) == (0xDB00, 5921, 6144)
    help_logical_end = help_file['parameter'] + help_file['length']
    help_sector_end = help_file['parameter'] + help_file['allocated_length']
    logical_slots, logical_tail = divmod(help_logical_end - photos_base, photo_size)
    physical_slots, remaining = divmod(help_sector_end - photos_base, photo_size)
    assert (logical_slots, logical_tail, physical_slots, remaining) == (22, 33, 24, 0)
    return dict(archive_sha256=ARCHIVE_SHA256, archive_member='awk6.trd',
                archived_subscriber_button_bounds=[10, 19, 5, 2],
                archived_news_button_bounds=[15, 19, 5, 2],
                archived_subscriber_panel_bounds=[0, 0, 15, 12],
                archived_callback='BABON', registered_draw_handlers=['WFOTO_', 'WABON_'],
                renderer_caption_table='TABON1', renderer_row_table='NABONS',
                archived_photo_layout=dict(bank=7, base=photos_base, bytes_per_photo=photo_size,
                    scanlines=32, bytes_per_scanline=4, addressing_slots=count, end_exclusive=0x10000,
                    current_help_logical_end_exclusive=help_logical_end, current_help_sector_end_exclusive=help_sector_end,
                    current_help_complete_logical_slots=logical_slots, current_help_next_slot_logical_bytes=logical_tail,
                    current_help_complete_sector_slots=physical_slots),
                current_item_at_old_subscriber_button=2,
                current_old_news_button_geometry_present=False,
                current_old_subscriber_panel_geometry_present=False)


def archived_map_button_binding(records, station, owners, disk, help_file, files):
    declaration = files['OBJECT  a'][216:222]
    word = b'\x06\x8c\x05h\x06\x83'
    byte = b'\x06\x8c\x05g\x06\x83'
    assert declaration == [word + b'0,0', byte + b'%01100000', byte + b'20',
                           word + b'BNABO', word + b'#150B,#0205', word + b'BNABO_,0']
    archived_opener = files['OBR2    a'][214]
    assert archived_opener == b'\x06\x8c\x05 \x06\x83\x03\x8c,BNABO_:\x054NEWOBJ'
    archived_text = files['DATAT   a']
    assert archived_text[380] == b'Buttxt' and archived_text[383] == b' \x05gET'
    assert sum(line.endswith((b',ET', b'\x05gET')) for line in archived_text[383:469]) == 21
    archived_caption = archived_text[469:473]
    assert archived_caption[0] == b' \x05g"' + 'Абонент'.encode('cp866') + b'",CR'
    assert archived_caption[-1] == b' \x05g"' + 'доступного абонента.'.encode('cp866') + b'",ET'

    current = records[18]
    current_raw = bytes.fromhex(current['bytes_hex'])
    assert current_raw[:6] == bytes((0, 0, 0, 0, 0x60, 20))
    bounds = bytes((0x0B, 0x15, 5, 2))
    assert [row['index'] for row in records if bytes.fromhex(row['bytes_hex'])[8:12] == bounds] == [18]
    assert current['event_function'] == 'InstallContractMapCallback'
    assert current['draw_function'] == 'DrawContractButton'
    functions = {row['name']: row for row in owners.values()}
    target = functions['CenterContractMap']
    event_offset = functions[current['event_function']]['offset']
    event_code = station[event_offset:event_offset + 10]
    assert event_code == bytes.fromhex('C3 BF 7C 21 C6 7C CD 21 CC C9')
    assert target['address'] == int.from_bytes(event_code[4:6], 'little')
    draw_offset = functions[current['draw_function']]['offset']
    draw_code = station[draw_offset:draw_offset + 6]
    assert draw_code == bytes.fromhex('21 00 00 C3') + functions['DrawCenteredItem']['address'].to_bytes(2, 'little')
    opener = functions['OpenMapPanelGroup']
    registration = station[opener['offset'] + 11:opener['offset'] + 17]
    assert registration == bytes.fromhex('21 F8 7C CD A9 CB')
    assert int.from_bytes(registration[1:3], 'little') == current['DrawHandler']
    assert int.from_bytes(registration[4:6], 'little') == functions['RestoreItemBounds']['address']

    cursor = 0x84AA
    for _ in range(current['TextIndex'] + 1):
        cursor = station.index(10, cursor) + 1
    text = station[cursor:station.index(10, cursor)]
    assert cursor == 0x8958 and text.split(b'\r')[0].decode('cp866') == 'Контракт'
    help_text = 'АБОНЕНТ - переходит к следующей системе следующего абонента.'
    help_bytes = help_text.encode('cp866')
    help_offset = help_file['offset'] + 0x115B
    assert disk[help_offset:help_offset + len(help_bytes)] == help_bytes
    return dict(archived_declaration_lines=list(range(217, 223)),
                archived_declaration_hex=[line.hex() for line in declaration],
                archived_map_opener_line=215, archived_map_opener_hex=archived_opener.hex(),
                archived_EventHandler='BNABO', archived_DrawHandler='BNABO_',
                archived_text_table='Buttxt', archived_text_lines=list(range(470, 474)),
                archived_text_hex=[line.hex() for line in archived_caption],
                shared_saved_bounds=list(bounds), shared_Flags=0x60, shared_TextIndex=20,
                current_item=current, current_registration_address=opener['address'] + 11,
                current_registration_hex=registration.hex(), current_event_code_hex=event_code.hex(),
                current_draw_code_hex=draw_code.hex(), current_callback=target['name'],
                current_text=text.decode('cp866'), current_text_address=0x6000 + cursor,
                current_help_historic_button_text=help_text, current_help_file_offset=0x115B,
                current_help_disk_offset=help_offset, current_help_historic_button_text_hex=help_bytes.hex())


def compare_map_controls_with_help(records, station, owners, disk, help_file):
    """Сопоставляет полный исходный набор кнопок карты со списком в HELP."""
    functions = {row['name']: row for row in owners.values()}
    opener = functions['OpenMapPanelGroup']
    first = opener['offset']
    code = station[first:opener['end_offset']]
    assert code[:5] == bytes.fromhex('3E01 32D778') and len(code) == 71
    order = [21, 18, 19, 12, 13, 14, 15, 17, 16, 11, 20]
    target = functions['RestoreItemBounds']['address'].to_bytes(2, 'little')
    for position, item in enumerate(order):
        begin = 5 + 6 * position
        call = b'\xCD' if position < len(order) - 1 else b'\xC3'
        name = records[item]['DrawHandler'].to_bytes(2, 'little')
        assert code[begin:begin + 6] == b'\x21' + name + call + target

    caption_lines = {
        12: ('Память',), 13: ('Маршрут',), 14: ('Стереть', 'маршрут'),
        15: ('Листать', 'звезды'), 16: ('Позиция',), 17: ('Центр',),
        18: ('Контракт',), 21: ('Перелет',),
    }
    centered_tail = bytes.fromhex('210000C3') + functions['DrawCenteredItem']['address'].to_bytes(2, 'little')
    captions = []
    for item in order:
        if item not in caption_lines:
            continue
        record = records[item]
        draw_offset = owners[record['DrawHandler']]['offset']
        assert station[draw_offset:draw_offset + len(centered_tail)] == centered_tail
        offset = 0x84AA
        for _ in range(record['TextIndex'] + 1):
            offset = station.index(10, offset) + 1
        text = station[offset:station.index(10, offset)].decode('cp866').split('\r')
        lines = caption_lines[item]
        assert tuple(text[:len(lines)]) == lines
        captions.append(dict(item=item, TextIndex=record['TextIndex'], text_address=0x6000 + offset,
                             caption=list(lines), draw=record['draw_function'], event=record['event_function']))

    help_captions = 'Кнопки: центр, абонент, память, листать маршрут, стереть, позиция.'
    help_offset = help_file['offset'] + 0x08E2 + 0x051B
    phrase = help_captions.encode('cp866')
    assert disk[help_offset:help_offset + len(phrase)] == phrase
    return dict(help_buttons_text=help_captions, original_help_disk_offset=help_offset,
                original_map_item_order=order, current_centered_buttons=captions,
                current_three_other_items_have_separate_drawers=sorted(set(order) - set(caption_lines)),
                help_spelling_proves_current_handler_binding=False)


def centered_generic_routes(records, station, flow, disk, entries):
    """Границы исходных аргументов у трёх общих путей центрирования."""
    code = {}
    for region in flow:
        rows = region['instructions']
        for row in rows:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset+len(raw)] == raw
        code[region['name']] = {row['address']: row['operation'] for row in rows}

    original = code['Station']
    activate = inspect_dispatch_activation_keys(station, flow, disk, entries[4])
    by_key = {row['key']: row for row in activate['dispatcher_routes']}
    zero_indices = [record['index'] for record in records if record['TextIndex'] == 0]
    assert sorted(set(by_key) & set(zero_indices)) == []
    assert [pc for pc, op in original.items() if op == 'CALL #9EA5'] == [0x9E83, 0xCC9C]
    assert [original[pc] for pc in (0x9E7D, 0x9E80, 0xCC97, 0xCC9B)] == [
        'LD DE,#0000', 'CALL #BE38', 'LD (#9E7E),DE', 'HALT']
    assert [original[pc] for pc in (0x9EA7, 0x9EB7, 0x9EB8, 0x9EB9, 0x9EBA)] == [
        'PUSH DE', 'POP HL', 'PUSH HL', 'HALT', 'CALL #C2DF']

    boot = code['StationBoot']
    loader = [boot[pc] for pc in sorted(boot) if 0x4257 <= pc < 0x4278]
    assert loader == [
        'LD IX,#F0FD', 'LD C,#00', 'LD DE,#0010', 'LD A,(IX+#00)', 'CP #80', 'JR Z,#4278',
        'LD L,(IX+#0C)', 'LD H,(IX+#0D)', 'INC HL', 'LD (HL),C', 'INC HL', 'LD (HL),#00',
        'INC C', 'ADD IX,DE', 'JP #4260']
    assert all(record['bytes_hex'][:2] != '80' for record in records)
    assert station[0x90FD + 46 * 16] == 0x80

    switch = (
        (28, 0x7A24, 0x7A52, 29, 28),
        (28, 0x7A24, 0x7A7F, 28, 29),  # при отсутствии собственного транспорта
        (29, 0x7A64, 0x7A7F, 28, 29),
        (36, 0x7B34, 0x7B3D, 37, 36),
        (37, 0x7B1A, 0x7B22, 36, 37),
    )
    assert [pc for pc, op in original.items() if op == 'JP #A806'] == [
        0x7A52, 0x7A7F, 0x7B22, 0x7B3D]
    assert [original[pc] for pc in (0x7A45, 0x7A46, 0x7A4A, 0x7A51)] == [
        'EX DE,HL', 'LD DE,(#7A83)', 'JR Z,#7A78', 'EX DE,HL']
    assert [original[pc] for pc in (0x7A7C, 0x7B1F, 0x7B3A)] == [
        'LD HL,(#7A56)', 'LD HL,(#7B41)', 'LD HL,(#7B26)']
    operands = {key: records[key]['DrawHandler'] + 1 for key in (28, 29, 36, 37)}
    assert operands == {28: 0x7A56, 29: 0x7A83, 36: 0x7B41, 37: 0x7B26}
    assert all(original[address - 1] == 'LD HL,#0000' for address in operands.values())
    assert [original[pc] for pc in (0xA806, 0xA80E, 0xA80F, 0xA813, 0xA819, 0xA826)] == [
        'PUSH DE', 'LD H,D', 'LD L,E', 'CALL #C2DF', 'POP HL', 'CALL #C2DF']
    pairs = []
    for key, selected, tail, old, new in switch:
        assert any(step['operation'] == f'LD HL,#{selected:04X}' for step in by_key[key]['path'])
        indices = [records[index]['TextIndex'] for index in (old, new)]
        assert all(indices)
        pairs.append(dict(event_key=key, selected_action=selected, tail=tail,
                          draw_order=[old, new], TextIndex_in_order=indices))

    pattern = re.compile(r'#C2CB\b')
    matches = [(region, pc, op) for region, rows in code.items() for pc, op in rows.items()
               if pattern.search(op)]
    assert matches == [('Text', 0xC2C5, 'LD HL,#C2CB'),
                       ('Map', 0xC2BE, 'JP NZ,#C2CB'), ('Map', 0xC2C5, 'JR C,#C2CB')]
    assert original[0xC2CA] == 'RET' and original[0xC2CB] == 'PUSH HL'
    assert all(record[field] != 0xC2CB for record in records for field in ('EventHandler', 'DrawHandler'))
    return dict(toggle_direct_parents=[0x9E83, 0xCC9C], original_activation_keys=sorted(by_key),
                original_TextIndex_zero_indices=zero_indices, loaded_draw_index_words=operands,
                trade_switch_profiles=pairs, subscriber_paragraph_selected_on_these_paths=False,
                unregistered_draw_wrapper=dict(entry=0xC2CB, preceding_Station_RET=0xC2CA,
                    other_region_numeric_references=matches, original_event_or_draw_handler=False,
                    station_direct_call_or_jump=False, arbitrary_indirect_entry_excluded=False),
                limits=['Исходные таблицы и индексы после StartStation, без последующей подмены.',
                        'Обычные договоры DE, стековой рамки и возврата у вызванных функций.',
                        'Индекс прежнего активного элемента происходит из проверенных путей активации.',
                        'Поздние изменения TextIndex, входы через данные, другие писатели индекса и IRQ открыты.'])


def inspect():
    seed = inspect_handlers()
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocation = next(row for row in manifest['entries'] if row['slot'] == 4)
    station = disk[allocation['offset']:allocation['offset'] + allocation['length']]
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    owners = {row['address']: row for row in functions if row['region'] == 'Station'}
    caption = next(row for row in owners.values() if row['name'] == 'DrawCaptionItem')
    centered = next(row for row in owners.values() if row['name'] == 'DrawCenteredItem')
    records = []
    # Сверка исходных обработчиков с существующим побайтовым инспектором, событие и рисователь не смешиваются.
    fields = seed['original_item_handlers']['fields']
    for index in range(46):
        offset = 0x90FD + index * 16
        raw = station[offset:offset + 16]
        event = int.from_bytes(raw[6:8], 'little')
        draw = int.from_bytes(raw[12:14], 'little')
        assert fields['EventHandler'][index]['stored_word'] == event
        assert fields['DrawHandler'][index]['stored_word'] == draw
        assert event in owners and draw in owners
        records.append(dict(index=index, address=0xF0FD + index * 16, bytes_hex=raw.hex(),
                            TextIndex=raw[5], EventHandler=event, DrawHandler=draw,
                            event_function=owners[event]['name'], draw_function=owners[draw]['name']))
    source = ROOT / 'Source/Station/Resources/CaptionLabels.bin'
    resource = source.read_bytes()
    assert resource == station[0x839A:0x84AA] and station[0x8399] == 10
    labels = resource.decode('cp866').split('\n')
    assert labels[0] == '' and labels[1] == 'Вызов абонента'
    # Проверка базы общего рисователя и увеличения индекса перед поиском LF.
    caption_loads = [row for group in json.loads(flow_bytes) if group['name'] == 'Station'
                     for row in group['instructions'] if caption['offset'] <= row['offset'] < caption['end_offset']
                     and row['operation'] == 'LD HL,#E399']
    assert len(caption_loads) == 1
    row = caption_loads[0]
    assert station[row['offset']:row['offset'] + 3] == bytes.fromhex(row['hex']) == bytes.fromhex('2199E3')
    skip = next(row for row in owners.values() if row['name'] == 'SkipLfRecords')
    assert station[skip['offset']:skip['offset'] + 8] == bytes.fromhex('D5C53C5F06FF3E0A')
    selected = []
    for index in (0, 1):
        cursor = 0x8399
        for _ in range(index + 1):
            cursor = station.index(10, cursor) + 1
        end = station.index(10, cursor)
        text = station[cursor:end].decode('cp866')
        assert text == ('' if index == 0 else labels[1])
        selected.append(dict(TextIndex=index, address=0x6000 + cursor, text=text))
    assert [row['index'] for row in records if row['TextIndex'] == 1] == [2]
    # Проверка настоящего хвоста единственной обёртки с TextIndex=1, он выбирает другой печататель и ресурс.
    news = records[2]
    news_offset = owners[news['DrawHandler']]['offset']
    assert station[news_offset:news_offset + 6] == bytes.fromhex('210000C3') + centered['address'].to_bytes(2, 'little')
    flow = json.loads(flow_bytes)

    def direct_callers(target):
        callers = []
        operation = re.compile(r'(?:CALL|JP|JR) (?:(?:NZ|Z|NC|C|PO|PE|P|M),)?#' + f'{target:04X}')
        for region in flow:
            for row in region['instructions']:
                if not operation.fullmatch(row['operation']):
                    continue
                assert region['name'] == 'Station'
                raw = bytes.fromhex(row['hex'])
                assert station[row['offset']:row['offset'] + len(raw)] == raw
                owner = next(item for item in owners.values()
                             if item['offset'] <= row['offset'] < item['end_offset'])
                bindings = [record for record in records if record['DrawHandler'] == owner['address']]
                callers.append(dict(PC=row['address'], operation=row['operation'],
                                    owner=owner['name'], path=owner['path'],
                                    original_bound_item_indices=[record['index'] for record in bindings],
                                    original_bound_TextIndex=[record['TextIndex'] for record in bindings]))
        return callers

    callers = direct_callers(caption['address'])
    assert len(callers) == 22
    assert [row['owner'] for row in callers if not row['original_bound_item_indices']] == ['DrawSecondaryList']
    assert all(1 not in row['original_bound_TextIndex'] for row in callers)
    centered_resource = (ROOT / 'Source/Station/Resources/CenteredItemTexts.bin').read_bytes()
    assert centered_resource == station[0x84AA:0x8A3B]
    paragraph = 'Абонент\rВызов абонента с последующей интерактивной связью.'
    _, subscriber, news_text, *_ = centered_resource.split(b'\n')
    assert subscriber.decode('cp866') == paragraph and news_text.startswith('Новости\r'.encode('cp866'))
    centered_load = [row for region in flow if region['name'] == 'Station' for row in region['instructions']
                     if centered['offset'] <= row['offset'] < centered['end_offset']
                     and row['operation'] == 'LD HL,#E4AA']
    assert len(centered_load) == 1
    address = centered_load[0]['offset']
    assert station[address:address + 3] == bytes.fromhex('21AAE4')
    centered_callers = direct_callers(centered['address'])
    unbound = [(row['PC'], row['owner']) for row in centered_callers if not row['original_bound_item_indices']]
    assert len(centered_callers) == 27 and unbound == [
        (0x9EBA, 'ToggleItemFrame'), (0xA813, 'SwitchItemContour'),
        (0xA826, 'SwitchItemContour'), (0xC2D3, 'DrawCenteredWithoutOwner')]
    assert all(0 not in row['original_bound_TextIndex'] for row in centered_callers)
    assert [row['index'] for row in records if row['TextIndex'] == 0] == [0, 1, 40, 43, 44]
    legacy_lines = (
        'Вызов абонента', 'Имя и Фамилия', 'Звездная Система',
        'Абонент вне зоны досягаемости', 'Связь прервана', 'Вы арестованы спецслужбами',
    )
    disk_text = disk.decode('cp866').lower()
    line_hits = {line: [match.start() for match in re.finditer(re.escape(line.lower()), disk_text)]
                 for line in legacy_lines}
    assert line_hits[legacy_lines[0]] == [allocation['offset'] + offset for offset in (0x839B, 0x84B3)]
    assert not any(line_hits[line] for line in legacy_lines[1:])
    streams = list(iter_packed_streams(disk))
    for _, _, expanded in streams:
        expanded_text = expanded.decode('cp866').lower()
        assert all(line.lower() not in expanded_text for line in legacy_lines)
    assert len(streams) == 35
    help_file = next(row for row in manifest['entries'] if row['slot'] == 8)
    sources, _, _ = load_sources()
    files = {row['name']: row['content'].split(b'\r') for row in sources
             if row['member'] == 'awk6.trd'}
    entries = {entry['slot']: entry for entry in manifest['entries']}
    routes = centered_generic_routes(records, station, flow, disk, entries)
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
                  function_registry_sha256=sha256(functions_bytes).hexdigest(),
                  handler_inspector_sha256=sha256(Path(__file__).with_name('InspectStationComputedIconEntries.py').read_bytes()).hexdigest(),
                  caption_resource_sha256=sha256(resource).hexdigest(), caption_base=0xE399,
                  caption_selector_reference=selected,
                  subscriber_caption_TextIndex=1, subscriber_caption=labels[1],
                  records=records, direct_caption_callers=callers,
                  centered_subscriber_paragraph=dict(address=0xE4AB, TextIndex=0, text=paragraph,
                      source_sha256=sha256(centered_resource).hexdigest(),
                      news_button_selects_next_record=True, direct_callers=centered_callers,
                      original_bound_callers_selecting_zero=[], generic_unbound_callers_possible=True,
                      generic_route_argument_limits=routes),
                  demo_caption_text_scan=dict(encoding='CP866', case_insensitive=True,
                      disk_hits=line_hits, decoded_streams=len(streams), decoded_hits=0),
                  archived_subscriber_binding=archived_subscriber_binding(records, station, help_file, sources, files),
                  archived_map_button_binding=archived_map_button_binding(records, station, owners, disk, help_file, files),
                  full_map_group=compare_map_controls_with_help(records, station, owners, disk, help_file),
                  caption_index1_original_item=2,
                  caption_index1_item_original_draw_tail=station[news_offset:news_offset + 6].hex(),
                  caption_index1_item_uses_DrawCenteredItem=True,
                  original_caption_caller_bindings_selecting_index1=[],
                  DrawSecondaryList_not_bound_by_original_46_records=True,
                  runtime_mutations_and_arbitrary_caller_arguments_excluded=False,
                  current_character_window_global_unreachability_proved=False,
                  current_map_slot_to_named_character_association_proved=False,
                  CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'CharacterInterfaceBindingsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, original_items=46, direct_caption_callers=len(callers),
                          caption1_bound_caption_callers=0, unbound_caller='DrawSecondaryList')))
    return result


if __name__ == '__main__':
    inspect()
