"""Тридцать физических пар груза ACTION, авторские литералы и связь с сохраняемым блоком станции.

Документация: ../../../Docs/ActionOwnedCargoPhysicalData.md#авторское-пояснение-квадрата-в-рыночной-колонке
Прямые писатели: ../../../Docs/CargoField.md#прямые-абсолютные-записи-и-другой-образ-ram
"""
import argparse
import hashlib,json,re
from CheckIntro import ROOT
from PreviewSceneTables import render as render_records,parse as parse_records

FIELDS=(('QuantityAndMark',1,'код количества, станция читает биты 6..0 и пометку 7, выброс читает полный байт'),
    ('Price',1,'полный байт исходной цены покупки, нечётные смещения также попадают в байтовый поиск выброса'))
TABLES=((17,0x6000,('ActionOwnedCargoRows','Source/Action/Data/OwnedCargoRows.asm',0x3BD4,0x3C10,
    'FOwnedCargoRow',FIELDS,tuple('Row'+format(i,'02d') for i in range(30)))),)
BINDINGS=()
REQUIRED_REPORTS=('ActionEjectCommandsVerification','ActionPreparedClass19SpawnVerification','ActionClass19SpawnVerification')
DOCUMENT=TAG='ActionOwnedCargoPhysicalData'


def author_rows(source):
    notes=source[0x516F:0x6000];block=notes[notes.index(b'TWRI:'):notes.index(b'WKRBI:')];rows=[]
    for line in block.split(b'\r'):
        match=re.fullmatch(rb'\x06\x8c\x05g\x06\x83([0-9]+),([0-9]+);(.+)',line)
        if match:
            quantity,price=int(match[1]),int(match[2]);assert 0<=quantity<256 and 0<=price<256
            rows.append(dict(index=len(rows),quantity=quantity,price=price,author_name=match[3].decode('cp866')))
    assert len(rows)==30
    assert bytes(value for row in rows for value in (row['quantity'],row['price']))==source[0x3BD4:0x3C10]
    return rows


def validate_sources(sources):
    rows=author_rows(sources[17]);assert sum(row['quantity'] for row in rows)==25
    # Проверка одинакового смещения в сохраняемом 512-байтовом блоке, исходные загрузчики задают обе базы.
    assert 0x9852-0x983B==0x9BD4-0x9BBD==23
    return dict(cargo_rows=30,cargo_bytes=60,author_literal_bytes_matched=60,
        reused_existing_FOwnedCargoRow=True,eject_scan_bytes=30,eject_scan_includes_price_bytes=True,
        runtime_native_load_proved=False)


def render(source,origin,table):
    text,labels=render_records(source,table,origin)
    return text.replace('[подготовка и обход объектов](../../../Docs/PreviewQueueBuild.md)',
        '[физические пары груза и байтовый поиск](../../../Docs/'+DOCUMENT+'.md)'),labels


def parse(text,origin,table):return parse_records(text,table,origin)


def structures():return ''


def inspect_archived_mark_caption():
    """Авторское пояснение рыночного квадрата, без переноса смысла на грузовой байт другой версии."""
    from ArchivedSourceInventory import ARCHIVE,load_sources
    from InspectUnresolvedAuthorSymbols import inspect as inspect_storm
    digest=hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()
    assert digest=='d3a9efb3b7d4dbd9a2c44f5ed4d43801723a2a9f6393e7266c7ebb57c6c3647b'
    sources,_,_=load_sources(ARCHIVE)
    mentions=[]
    for source in sources:
        for number,line in enumerate(source['content'].split(b'\r'),1):
            if re.search(rb'(?<![A-Z0-9_])TWRI(?![A-Z0-9_])',line,re.I):
                mentions.append(dict(member=source['member'],slot=source['slot'],name=source['name'],
                                     line=number,raw_line_hex=line.hex()))
    assert len(sources)==129 and len(mentions)==14
    source=next(row for row in sources if row['member']=='awk6.trd' and row['slot']==52)
    lines=source['content'].split(b'\r')
    caption='КООРД. ПЕЧАТИ "■" КАК ЗАПР. ТОВАР'.encode('cp866')
    caption_index=lines.index(caption)
    assert caption_index==1314
    assert b'109' in lines[caption_index+1] and b'RST_\x06\x82"\xfe"' in lines[caption_index+4]
    assert b'134' in lines[1343] and b'RST_\x06\x82"\xfe"' in lines[1345]
    contexts=[]
    for name,start,end in (('market_marker',1312,1320),('owned_marker',1342,1346)):
        contexts.append(dict(kind=name,first_line=start,
            lines=[dict(line=index+1,raw_line_hex=lines[index].hex(),CP866=lines[index].decode('cp866'))
                   for index in range(start-1,end)]))
    storm=inspect_storm({'TWRI'})
    assert storm['source_entries']==31 and len(storm['mentions'])==1
    assert storm['mentions'][0]['kind']=='definition'
    report=dict(passed=True,archive_sha256=digest,text_sources_checked=len(sources),
        TWRI_text_occurrences=mentions,structured_STORM_inspection=storm,
        total_source_entries_checked=len(sources)+storm['source_entries'],
        archived_UI_source=dict(member=source['member'],slot=source['slot'],name=source['name'],
                               sha256=hashlib.sha256(source['content']).hexdigest()),
        marker_contexts=contexts,market_marker_caption=caption.decode('cp866'),
        archived_market_marker_X=109,archived_owned_marker_X=134,marker_code=254,
        archived_owned_marker_has_same_square_literal=True,
        owned_bit7_game_meaning_proved=False,current_binary_equivalence_proved=False,
        numeric_or_aliased_consumers_excluded=False,assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ArchivedCargoMarkCaptionInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('160 исходников, 15 упоминаний TWRI, пояснение квадрата относится к рыночной колонке.')
    return report


def inspect_absolute_writers():
    """Прямые LD (nn),r в виртуальные интервалы обеих копий груза, с физическим контекстом."""
    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert hashlib.sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    mapping = json.loads((reports/'SourceMap.json').read_bytes())
    flow = json.loads((reports/'ControlFlow.json').read_bytes())
    widths = dict(A=1, BC=2, DE=2, HL=2, SP=2, IX=2, IY=2)
    roles = {
        0x6F00: 'байтовое увеличение количества первой строки при принятии миссии',
        0x6F11: 'цена первой строки 0A при принятии миссии',
        0x6F70: 'младший байт полного вычитания при отмене миссии',
        0x6FA6: 'обнуление количества при полном заёме отмены миссии',
        0xAB1D: 'вычитание требуемого груза при завершении миссии',
        0x9AEB: 'сохранение SP в операнде станционного IRQ, другой образ RAM',
        0x9BC1: 'обновление сохранённого SP станционного IRQ, другой образ RAM',
    }
    rows = []
    checked = 0
    for region in flow:
        for instruction in region['instructions']:
            raw = bytes.fromhex(instruction['hex'])
            offset = entries[instruction['slot']]['offset']+instruction['offset']
            assert disk[offset:offset+len(raw)] == raw
            checked += 1
            match = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|BC|DE|HL|SP|IX|IY)', instruction['operation'])
            if not match:
                continue
            address, size = int(match[1], 16), widths[match[2]]
            for name, base in (('station', 0x9852), ('action', 0x9BD4)):
                overlap = sorted(set((address+index)&65535 for index in range(size)) & set(range(base, base+60)))
                if not overlap:
                    continue
                owners = [item for item in mapping if item['kind']=='code'
                          and item['slot']==instruction['slot']
                          and item['offset']<=instruction['offset']<item['offset']+item['length']]
                assert len(owners)==1 and region['name']=='Station' and instruction['slot']==4
                rows.append(dict(region=region['name'], pc=instruction['address'],
                                 slot=instruction['slot'], offset=instruction['offset'], path=owners[0]['path'],
                                 operation=instruction['operation'], target=address, size=size,
                                 numeric_range=name, touched_bytes=overlap, role=roles[instruction['address']],
                                 cargo_writer=name=='station'))
    assert len(rows)==7 and {row['pc'] for row in rows}==set(roles)
    assert sum(row['cargo_writer'] for row in rows)==5
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
                  original_instructions_checked=checked, absolute_LD_candidates=rows,
                  confirmed_station_cargo_store_sites=5, other_overlay_store_sites=2,
                  scope='registered_absolute_LD_nn_A_BC_DE_HL_SP_IX_IY_only',
                  computed_indexed_block_and_loader_writes_covered=False,
                  cargo_bit7_game_meaning_proved=False, writer_inventory_globally_complete=False,
                  assembly_executed=False, native_execution=False)
    (reports/'OwnedCargoAbsoluteWritersInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(f'Прямые LD: {checked} инструкций, пять писателей груза станции, два совпадения с IRQ другого образа.')


def inspect_initial_quantities():
    """Начальный старший бит количества в станции, шести SAVE и дисковом ACTION."""
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert hashlib.sha256(disk).hexdigest() == manifest['sha256']
    entries = {entry['slot']: entry for entry in manifest['entries']}
    rows = []
    # Проверка относительного смещения груза в обеих копиях сохраняемого блока.
    assert 0x9852 - 0x983B == 0x9BD4 - 0x9BBD == 23
    for slot in (4, 11, 12, 13, 14, 15, 16, 17):
        entry = entries[slot]
        payload = disk[entry['offset']:entry['offset'] + entry['length']]
        assert hashlib.sha256(payload).hexdigest() == entry['payload_sha256']
        offset = {4: 0x3852, 17: 0x3BD4}.get(slot, 23)
        cargo = payload[offset:offset + 60]
        assert len(cargo) == 60
        quantities = list(cargo[::2])
        # Проверка каждого физического количества, цены в нечётных байтах не подменяют количества.
        assert len(quantities) == 30 and not any(value & 0x80 for value in quantities)
        assert sum(quantities) == (25 if slot == 17 else 0)
        if slot not in (4, 17):
            assert entry['name'].startswith('SAVE') and len(payload) == 512
        rows.append(dict(slot=slot, name=entry['name'], file_offset=offset,
            disk_offset=entry['offset'] + offset,
            cargo_sha256=hashlib.sha256(cargo).hexdigest(), quantities=quantities,
            prices=list(cargo[1::2]), quantity_sum=sum(quantities),
            quantity_max=max(quantities), bit7_set_rows=[]))
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=hashlib.sha256(__import__('pathlib').Path(__file__).read_bytes()).hexdigest(),
        physical_arrays=rows, quantity_fields_checked=240,
        all_original_quantity_bit7_values_clear=True,
        initial_ACTION_payload_is_not_post_station_transfer_state=True,
        later_saves_disk_mutations_arithmetic_and_indirect_writers_exhausted=False,
        cargo_bit7_game_meaning_proved=False, CPU_execution=False,
        assembly_executed=False, native_execution=False)
    (ROOT/'Tools/Disasm/Reports/OwnedCargoInitialQuantitiesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, physical_arrays=8, quantities=240, original_bit7_set=0)))


def main():
    source=(ROOT/'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes());entry=next(e for e in manifest['entries'] if e['slot']==17)
    original=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes();assert source==original[entry['offset']:entry['offset']+len(source)]
    result=dict(passed=True,**validate_sources({17:source}),rows=author_rows(source),
        sha256=hashlib.sha256(source[0x3BD4:0x3C10]).hexdigest(),
        source_of_names='original_embedded_TWRI_literals',assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ActionCargoNotesMapping.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inspect-absolute-writers', action='store_true')
    parser.add_argument('--inspect-initial-quantities', action='store_true')
    args = parser.parse_args()
    if args.inspect_initial_quantities:
        inspect_initial_quantities()
    elif args.inspect_absolute_writers:
        inspect_absolute_writers()
    else:
        main()
