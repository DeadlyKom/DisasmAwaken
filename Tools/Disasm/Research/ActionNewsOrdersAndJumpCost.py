"""Проверка исходных блоков NEWS/ORDER и отдельного байта стоимости гиперперехода."""
from PreviewSceneTables import parse as parse_records, render as render_records


NEWS_FIELDS = (
    ('MessageIndex', 1, 'сохраняемый селектор расшифровки, копируется из MissionOffer.MessageIndex и возвращается станции'),
    ('EndHour', 1, 'копия FStationNewsTransfer.EndHour, при SeedIndex>=24 разряды 31..24 Component1 вектора 23, применение в NEWS неизвестно'),
    ('SystemWord0', 2, 'копия FStationNewsTransfer.SystemWord0, при SeedIndex>=24 разряды 15..0 Component2 вектора 23, применение в NEWS неизвестно'),
    ('SystemWord1', 2, 'копия FStationNewsTransfer.SystemWord1, при SeedIndex>=24 разряды 31..16 Component2 вектора 23, применение в NEWS неизвестно'),
    ('PlanetIndex', 1, 'копия FStationNewsTransfer.PlanetIndex, при SeedIndex>=25 разряды 7..0 Component0 вектора 24, применение в NEWS неизвестно'),
)
ORDER_FIELDS = (('Marker', 1, 'исходное значение FF из записи ORDER, проверка маркера не найдена'),) + tuple(
    (f'Byte{offset:02d}', 1, f'байт тела по смещению {offset}, игровое назначение не доказано')
    for offset in range(1, 16)
)
COST_FIELDS = (('Cost', 1, 'базовая стоимость гиперперехода, маршрут Preferred удваивает её в слове'),)
TABLES = (
    (17, 0x6000, ('ActionNewsState', 'Source/Action/Data/NewsState.asm',
                  0x3C41, 0x3C48, 'FActionNewsState', NEWS_FIELDS, ('Initial',))),
    (17, 0x6000, ('ActionDeliveryOrders', 'Source/Action/Data/DeliveryOrders.asm',
                  0x3C48, 0x3C88, 'FActionOrderRecord', ORDER_FIELDS, ('Order0', 'Order1', 'Order2', 'Order3'))),
    (17, 0x6000, ('ActionHyperJumpCost', 'Source/Action/Data/HyperJumpCost.asm',
                  0x3C8A, 0x3C8B, 'FHyperJumpCost', COST_FIELDS, ('Value',))),
)
BINDINGS = ()
REQUIRED_REPORTS = ('ActionEquipmentNotesMapping', 'ActionHyperJumpVerification', 'ActionHyperReloadVerification')
DOCUMENT = 'ActionNewsOrdersAndJumpCost'
TAG = DOCUMENT


def validate_sources(sources):
    action = sources[17]
    notes = action[0x516F:0x6000]
    news_offset = notes.index(b'NEWS:')
    order_offset = notes.index(b'ORDER:', news_offset)
    news_tokens = notes[news_offset:order_offset].rstrip(b'\r').split(b'\r')
    assert news_tokens == [b'NEWS:\x06\x87\x05g\x06\x831,0', b'\x06\x8c\x05h\x06\x830,0', b'\x06\x8c\x05g\x06\x830']
    order_tokens = notes[order_offset:].split(b'\r')[1:9]
    assert order_tokens == [b'\x06\x8c\x05g\x06\x83#FF', b'\x06\x8c\x05i\x06\x8315'] * 4
    assert action[0x3C41:0x3C48] == bytes((1, 0, 0, 0, 0, 0, 0))
    assert action[0x3C48:0x3C88] == (bytes((255,)) + bytes(15)) * 4
    assert action[0x3C88:0x3C8C] == bytes.fromhex('64 64 00 00')
    # Два чтения в перенесённом ядре имеют одинаковый абсолютный операнд.
    for address in (0x7108, 0x7127):
        offset = address - 0x6000 + 0x23D
        assert action[offset:offset + 3] == bytes.fromhex('3a 8a 9c')
    return dict(note_backed_bytes=71, news_record_bytes=7, order_records=4, order_record_bytes=16,
                hyper_jump_cost_read_sites=[0x7108, 0x7127], initial_hyper_jump_cost=0,
                covered_by_hyper_reload_9BBD_9D9D=True, known_direct_cost_writer=False,
                all_game_consumers_and_writers_proved=False)


def transferred_order_comment(order, index):
    """Имя фактического источника после восстановления, не назначение дисковой записи ORDER."""
    assert 0 <= order < 3 and 0 <= index < 16
    field = ORDER_FIELDS[index][0]
    text = f'после переноса StationOrderSlots.Slot{order}.{field}, назначение исходного ORDER не установлено'
    if index in ((4, 9, 14), (3, 8, 13), (2, 7, 12))[order]:
        text += ', после возврата в станцию обратный поиск курсора останавливается при 00..7E'
    return text


def render(source, origin, table):
    text, labels = render_records(source, table, origin)
    text = text.replace('assert $ == #9C48\n', 'assert $ == #9C48\n'
                        '                ; [Условные чтения девяти полей после возврата в станцию](../../../Docs/StationOrderCompatibleSlots.md#обратный-поиск-курсора-в-полях-трёх-записей).\n')
    text = text.replace('[подготовка и обход объектов](../../../Docs/PreviewQueueBuild.md)',
                        '[исходные записи и стоимость гиперперехода](../../../Docs/' + DOCUMENT + '.md)')
    text = text.replace('assert $ == #9C41\n', 'assert $ == #9C41\n'
                        '                ; При вылете первый байт получает MissionOffer.MessageIndex, шесть следующих приходят из #98C0..#98C5.\n'
                        '                ; SeedIndex и номера векторов в комментариях десятичные, номера векторов отсчитываются с нуля.\n'
                        '                ; При подставленном SeedIndex от 24 широкий обход пишет 9C41..9C46, от 25 также PlanetIndex по 9C47.\n'
                        '                ; [Условные записи UpdateBodyMotion и границы модели](../../../Docs/StationNewsTransfer.md#условные-записи-широкого-обхода)\n')
    text = text.replace('исходная физическая запись Order3\n', 'исходная физическая запись Order3\n'
                        '                ; При вылете этот интервал заполняют количества вторичного оснащения и два соседних байта станции.\n'
                        '                ; Соответствие [полей при обратном переносе](../../../Docs/StationOrderCompatibleSlots.md#четвёртая-запись-и-обратный-перенос).\n')
    if table[0]=='ActionDeliveryOrders':
        before,separator,tail=text.partition('Order3:')
        assert separator
        # Сохранение соответствия первых трёх записей станционным источникам по каждому полю.
        for order in range(3):
            marker = f'Order{order}:'
            start = before.index(marker)
            end = before.index('                }', start)
            record = before[start:end]
            for index, (_, _, meaning) in enumerate(ORDER_FIELDS):
                assert meaning in record
                record = record.replace(meaning, transferred_order_comment(order, index), 1)
            before = before[:start] + record + before[end:]
        for index,(_,_,meaning) in enumerate(ORDER_FIELDS):
            replacement=(f'дисковое значение, после переноса StationSecondaryQuantities.Item{index:02X}.Code'
                         if index<14 else f'дисковый ноль, после переноса байт #{0x98F6+index:04X} станции, назначение не установлено')
            assert meaning in tail
            tail=tail.replace(meaning,replacement,1)
        text=before+separator+tail
    return text, labels


def parse(text, origin, table):
    return parse_records(text, table, origin)


def structures():
    lines = []
    for name, fields in (('FActionNewsState', NEWS_FIELDS), ('FActionOrderRecord', ORDER_FIELDS), ('FHyperJumpCost', COST_FIELDS)):
        lines.append('                struct ' + name)
        offset = 0
        assertions = []
        for field, width, note in fields:
            declaration = 'db #00' if width == 1 else 'dw #0000'
            lines.append((field.ljust(16) + declaration).ljust(80) + '; ' + note)
            assertions.append(f'                assert {name}.{field} == {offset}')
            offset += width
        lines.extend(('                ends', f'                assert {name} == {offset}', *assertions, ''))
    return '\n'.join(lines) + '\n'


def inspect_runtime_overlays():
    """Совпадающие CPU-адреса NEWS/ORDER и станционного кода, без смешения загрузок."""
    from hashlib import sha256
    import json
    import re
    from CheckIntro import ROOT
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    flow=json.loads((reports/'ControlFlow.json').read_bytes())
    references=[];checked=0
    for region in flow:
        for row in region['instructions']:
            raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)]==raw;checked+=1
            values=[int(value,16) for value in re.findall(r'#([0-9A-F]{4})',row['operation'])]
            if not any(0x9C40<=value<0x9C88 for value in values):continue
            assert region['name']=='Station' and row['slot']==4
            stack=row['operation']=='LD SP,#9C43'
            assert stack or re.fullmatch(r'(?:CALL|JP) (?:(?:Z|NZ),)?#9C(?:43|59|68|77)',row['operation'])
            references.append(dict(region=region['name'],pc=row['address'],slot=row['slot'],
                offset=row['offset'],operation=row['operation'],
                role='station_ISR_stack_top' if stack else 'station_control_transfer'))
    assert len(references)==14
    assert sum(row['role']=='station_ISR_stack_top' for row in references)==1
    layout=json.loads((reports/'SourceMap.json').read_bytes());overlays=[]
    covered=set()
    for row in layout:
        origin=row.get('origin')
        if row['slot']!=4 or origin is None:continue
        begin=max(origin,0x9C41);end=min(origin+row['length'],0x9C88)
        if begin>=end:continue
        raw=disk[entries[4]['offset']+row['offset']:entries[4]['offset']+row['offset']+row['length']]
        assert sha256(raw).hexdigest()==row['sha256']
        overlap=set(range(begin,end));assert not covered&overlap;covered.update(overlap)
        overlays.append(dict(source=row['path'],origin=origin,bytes=row['length'],
            overlapped_start=begin,overlapped_end_exclusive=end,overlapped_bytes=len(overlap)))
    assert covered==set(range(0x9C41,0x9C88))
    assert {row['source'] for row in overlays}=={
        'Source/Station/Data/InterruptStack.asm','Source/Station/MergeActionInputs.asm',
        'Source/Station/DisableDrawList.asm','Source/Station/EnableDrawList.asm',
        'Source/Station/RebuildInterface.asm'}
    stack=next(row for row in overlays if row['source'].endswith('/InterruptStack.asm'))
    assert stack['origin']==0x9C13 and stack['bytes']==48
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],original_instructions_checked=checked,
        target_start=0x9C41,target_end_exclusive=0x9C88,numeric_references=references,
        station_physical_owners=overlays,station_overlay_bytes=71,
        direct_numeric_reference_in_other_registered_regions_found=False,
        station_stack_top=0x9C43,station_stack_last_word_at_Action_NEWS_start=True,
        CPU_address_does_not_imply_same_loaded_owner=True,
        indirect_accesses_block_copies_and_IRQ_routes_exhausted=False,
        full_action_NEWS_or_ORDER_usage_proved=False,CPU_executed=False,
        assembly_executed=False,native_execution=False)
    (reports/'NewsOrderRuntimeOverlaysInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('NEWS/ORDER: 71 адрес перекрыт станционными владельцами, 14 числовых ссылок относятся к станции.')


if __name__=='__main__':inspect_runtime_overlays()
