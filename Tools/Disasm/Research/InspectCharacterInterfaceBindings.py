"""Заголовок вызова абонента и исходные привязки 46 элементов интерфейса.

Документация: ../../../Docs/AuxiliaryMapPoints.md#заголовок-абонента-и-исходная-таблица-интерфейса
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectStationComputedIconEntries import inspect as inspect_handlers


ROOT = Path(__file__).resolve().parents[3]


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
    callers = []
    for region in json.loads(flow_bytes):
        for row in region['instructions']:
            if not re.fullmatch(r'(?:CALL|JP|JR) (?:(?:NZ|Z|NC|C|PO|PE|P|M),)?#'
                                + f"{caption['address']:04X}", row['operation']):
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
    assert len(callers) == 22
    assert [row['owner'] for row in callers if not row['original_bound_item_indices']] == ['DrawSecondaryList']
    assert all(1 not in row['original_bound_TextIndex'] for row in callers)
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
                  function_registry_sha256=sha256(functions_bytes).hexdigest(),
                  handler_inspector_sha256=sha256(Path(__file__).with_name('InspectStationComputedIconEntries.py').read_bytes()).hexdigest(),
                  caption_resource_sha256=sha256(resource).hexdigest(), caption_base=0xE399,
                  caption_selector_reference=selected,
                  subscriber_caption_TextIndex=1, subscriber_caption=labels[1],
                  records=records, direct_caption_callers=callers,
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
