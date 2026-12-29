"""Приоритеты оставшихся физических диапазонов, числовое совпадение не является доказательством обращения."""
from bisect import bisect_left
from collections import defaultdict
import argparse,hashlib,json,os,re,tempfile
from pathlib import Path
from CheckIntro import ROOT


FIXED_WINDOW_COMPANIONS = {
    4: ('Text', 'Map', 'Help', 'D3D', 'StationBoot', 'StationExit'),
    17: ('Controls', 'Voxel', 'ThreeD', 'ActionBoot'),
}


LITERAL_GROUPS = (
    ('Station', 'd3d_bank4',
     ((0x636F, 'LD (#F4C4),A'), (0x6383, 'LD (#F544),A'), (0x6386, 'LD (#F548),A'))),
    ('Station', 'io_port',
     ((0x65C1, 'LD BC,#FADF'), (0x65DF, 'LD BC,#FBDF'), (0x9B2E, 'LD BC,#FFFD'), (0x9B68, 'LD BC,#FFFD'))),
    ('Station', 'numeric_value',
     ((0xAB57, 'LD HL,#FDE8'), (0x6863, 'LD HL,#FFE0'), (0x9DBE, 'LD HL,#FFF0'),
      (0x9E30, 'LD HL,#FFF0'), (0x7C44, 'LD BC,#FFFB'), (0x646B, 'LD DE,#FFFC'), (0xC21F, 'LD DE,#FFFF'))),
    ('Action', 'object_array_before_first',
     tuple((pc, 'LD IY,#A0C0') for pc in (0xE66D, 0xE6ED, 0xE70D, 0xE729, 0xE745, 0xE98D, 0xE9A1))
     + ((0xF729, 'LD IX,#A0C0'),)
     + tuple((pc, 'LD HL,#A0C1') for pc in (0x62D1, 0x7246, 0x74AE, 0xEA77, 0xF4A9))),
    ('Action', 'voxel_bank3', ((0x6E1E, 'CALL #FA3A'),)),
    ('Action', 'numeric_value',
     ((0xD520, 'LD DE,#FF00'), (0x6C7E, 'LD DE,#FFAA'), (0xE7B2, 'LD HL,#FFB0'),
      (0x734C, 'LD BC,#FFCE'), (0x736A, 'LD BC,#FFCE'), (0x7388, 'LD BC,#FFCE'),
      (0x6768, 'LD BC,#FFD0'), (0xEAD6, 'LD BC,#FFEB'), (0x72B1, 'LD DE,#FFFF'),
      (0xB121, 'LD BC,#FFFF'), (0xD111, 'LD HL,#FFFF'), (0xE7B8, 'LD DE,#FFFF'))),
    ('Action', 'stack_top_before_push', ((0xD5C3, 'LD SP,#FFE0'),)),
    ('Action', 'io_port', ((0xECAF, 'LD BC,#FFFD'), (0xECFC, 'LD BC,#FFFD'))),
    ('Action', 'candidate_list_before_first',
     tuple((pc, 'LD HL,#A01B') for pc in (0x64C5, 0xE9C7, 0xEA1C))),
    ('Action', 'controls_bank1', ((0x6B0D, 'CALL #CEFA'), (0x6C86, 'CALL #CEFA'))),
    ('Action', 'object3d_bank4', ((0xA9AE, 'LD (#D1BA),A'),)),
    ('Controls', 'object_array_before_first',
     ((0xDDAF, 'LD IY,#A0C0'), (0xE291, 'LD IX,#A0C0'), (0xEA04, 'LD IX,#A0C0'))),
    ('Map', 'stored_map_points_before_first', ((0xC40F, 'LD IX,#9905'),)),
)


def add_literal_contexts(result):
    known = {(region, address, operation): kind
             for region, kind, sites in LITERAL_GROUPS for address, operation in sites}
    counts = defaultdict(int)
    for row in result['entries']:
        for ref in row['candidate_literal_references']:
            key = ref['region'], ref['address'], ref['operation']
            ref['use_context'] = known.get(key, 'unresolved')
            counts[ref['use_context']] += 1
    result['literal_use_contexts'] = dict(counts)
    result['unresolved_literal_candidates'] = counts['unresolved']


def inspect_saved_range_copies(ranges, disk, disk_entries):
    station, save_slots = disk_entries[4], range(11, 17)
    assert station['name'] == 'STATIONF'
    station_base = 0x383B
    saved_size = 512
    counterparts = {(row['slot'], row['offset']): row for row in ranges}
    records = []
    for save_offset in (0xCC, 0xCE):
        copies = []
        for slot, offset in [(4, station_base + save_offset), *((slot, save_offset) for slot in save_slots)]:
            row = counterparts[slot, offset]
            entry = disk_entries[slot]
            assert row['length'] == 1 and row['original_disk_offset'] == entry['offset'] + offset
            assert disk[row['original_disk_offset']] == 0
            copies.append(dict(slot=slot, file=entry['name'], file_offset=offset,
                               disk_offset=row['original_disk_offset']))
        records.append(dict(save_offset=save_offset, station_address=0x6000 + station_base + save_offset,
                            original_byte=0, copies=copies))
    station_state = disk[station['offset'] + station_base:station['offset'] + station_base + saved_size]
    for slot in save_slots:
        entry = disk_entries[slot]
        assert entry['length'] == saved_size
        data = disk[entry['offset']:entry['offset'] + saved_size]
        if entry['name'] == 'SAVE5':
            assert data == bytes(saved_size)
        else:
            assert [index for index, (left, right) in enumerate(zip(station_state, data, strict=True))
                    if left != right] == [3]
    return dict(records=records, physical_ranges=sum(len(row['copies']) for row in records),
                station_save_layout_offset=station_base, original_field_consumers_proved=False)


def document_text(result):
    lines=['# Оставшиеся физические диапазоны','',
        'Это список текущих неизвестных, не результат их смысловой классификации. Числовое совпадение внутри той же зарегистрированной области даёт только кандидата обращения. Константа может не быть адресом, возможны другие банки и косвенные обращения. Отсутствие кандидатов не означает неиспользуемость.','',
        '[Проверка](../Tools/Disasm/Research/InspectUnclassifiedRangeReferences.py), [полный реестр кандидатов](../Tools/Disasm/Reports/UnclassifiedRangeReferences.json). Адресные контексты взяты из зарегистрированных блоков переноса, параметр каталога не используется вместо пути загрузки.','',
        f"Число диапазонов {result['ranges']}, объём {result['unclassified_bytes']} байт. Список привязан к SHA256 SourceMap `{result['source_map_sha256']}` и требует пересчёта после изменения разметки.",'',
        '| Слот | Смещение файла | Байтов | Числовых кандидатов | Ресурс |','|---|---|---|---|---|']
    for row in result['entries']:
        path=row['path'];lines.append(f"| {row['slot']} | {row['offset']:04X} | {row['length']} | {row['candidate_reference_count']} | [{path.rsplit('/',1)[-1]}](../{path}) |")
    if 'byte_contents' in result:
        contents = result['byte_contents']
        lines.extend(('', '## Фактическое заполнение неизвестных диапазонов', '',
            (f"Во всех {contents['all_zero_ranges']} диапазонах исходные байты нулевые. Общий размер в байтах {contents['all_zero_range_bytes']}."
             if not contents['ranges_containing_nonzero_bytes'] else
             f"Полностью нулевых диапазонов {contents['all_zero_ranges']}, объём в байтах {contents['all_zero_range_bytes']}. "
             f"Диапазонов с ненулевыми байтами {contents['ranges_containing_nonzero_bytes']}, "
             f"ненулевых байтов {contents['nonzero_bytes']}, нулевых {contents['zero_bytes_in_nonzero_ranges']}."), '',
            'Каждый ресурс сверяется не только с SHA256 разметки, но и непосредственно с оригинальным TRD по физическому смещению записи каталога. '
            'Поле nonzero_file_bytes реестра перечисляет файловое смещение и значение каждого ненулевого байта. '
            'Условные количества в STATIONF и SAVE проверяются отдельно в [разборе оснащения](EquipmentTrade.md#чтение-за-границей-оснащения).', '',
            'Нулевое заполнение не доказывает резерв, выравнивание, отсутствие чтений либо возможность удаления. '
            'Классификация всех перечисленных диапазонов остаётся неизвестной. '
            'Кроме них сохраняются открытые игровые связи уже распознанных форматов, '
            'перечисленные в [границах разбора ресурсов](ResourceSemanticLimits.md).'))
    if 'literal_use_contexts' in result:
        lines.extend(('', '## Что означают числовые совпадения', '',
            f"Из {sum(result['literal_use_contexts'].values())} совпадений без установленного контекста осталось {result['unresolved_literal_candidates']}.",
            'Записи по F4C4, F544 и F548 относятся к [предпросмотру D3D в банке 4](PreviewFaceFill.md).',
            'Вызовы FA3A и CEFA выбирают [VOXAL в банке 3](ActionVisualEffectWalk.md) и [CONTROL0 в банке 1](ProjectedBodyEntry.md).',
            'Запись по D1BA относится к [OBJECT3D в банке 4](ActionBank4Writes.md).',
            'Загрузки A0C0/A0C1 и A01B задают адреса перед [записями объектов](ActionRecordIterator.md) и [списком кандидатов](ActionCandidateList.md), чтение начинается после прибавления шага.',
            *(('Для фиксированных окон STATIONF и ACTION дополнительно проверены связанные модули. MAP загружает 9905 перед первой [точкой карты](StoredMapPoints.md), CONTROL начинает обход записей перед A100.',)
              if result.get('fixed_window_companions_checked') else ()),
            'FFE0 в SP является верхней границей [временного стека заливки](ActionPolygonFill.md), PUSH записывает байты по FFDE и FFDF.',
            'Остальные операнды задают порты ввода-вывода, числовые пределы, маски и арифметические поправки.', '',
            'Эта сверка относится к указанным инструкциям. Она оставляет открытыми косвенные обращения и другие банки. Например, принудительный нечётный индекс копировщика может читать байты после списка кандидатов в снимке ACTION. [Условия модели](ActionObjectStreamStorage.md)', '',
            'В LANG подтверждены [вычисляемые чтения четырёх байтов после станционной таблицы количеств](SecondaryContextAliases.md) с заданными индексами и состоянием. Их штатное использование и исходное назначение полей остаются открытыми.', '',
            'Для нулевых хвостов ACTION и STATIONF [сверены архивные границы и запись в банк 0](ActionArchivedFileEnd.md). Результат относится к загрузке, назначение отдельных диапазонов в игре остаётся открытым.', '',
            'Для 41 байта после упакованного экрана AWAKEN подтверждены перенос, первые перезаписи исходного окна и совпадающая копия в дистрибутивном SCL. [Жизненный цикл хвоста](IntroScreenResources.md#исходное-окно-после-переноса)', '',
            'Четыре остаточных диапазона FINALF проверены при всех фазах первого IRQ и задержках второго вывода для двух периодов модели. Обращений к ним не было. [Трасса фаз](FinalCycle.md#все-фазы-входного-прерывания)'))
    if result.get('object_table_alignment_classified'):
        lines.extend(('', 'По `#9DBD..#9DFF` ACTION подтверждены 67 байтов выравнивания перед таблицей указателей. [Сверка с авторским макросом](ActionObjectPointers.md#выравнивание-таблицы)'))
    return '\n'.join(lines)+'\n'



def verify_document_blocks(result, actual):
    """Сверка рассчитанных блоков по порядку, ручные вставки между ними разрешены."""
    generated = document_text(result)
    def blocks(text):
        normalized = text.replace('\r\n', '\n').strip('\n')
        return [part for part in re.split(r'\n[ \t]*\n', normalized) if part.strip()]
    expected = blocks(generated)
    present = blocks(actual)
    # Проверка основной таблицы целиком, другая копия ниже не скрывает испорченную первую таблицу.
    table_header = '| Слот | Смещение файла | Байтов | Числовых кандидатов | Ресурс |'
    expected_table, = (part for part in expected if part.startswith(table_header+'\n'))
    tables = [part for part in present if part.startswith(table_header+'\n')]
    assert len(tables) == 1 and tables[0] == expected_table, 'Таблица диапазонов не совпадает с реестром'
    # Поиск каждого полного рассчитанного блока после предыдущего, без проверки смысла ручных разделов.
    matched = set()
    position = 0
    for block in expected:
        while position < len(present) and present[position] != block:
            position += 1
        assert position < len(present), 'Рассчитанный блок отсутствует либо изменён: '+block.splitlines()[0]
        matched.add(position)
        position += 1
    manual = [part for index,part in enumerate(present) if index not in matched]
    return dict(generated_document_blocks_verified=True,generated_document_blocks=len(expected),
                generated_range_table_verified=True,manual_document_blocks=len(manual),
                manual_block_content_utf8_bytes=sum(len(part.encode('utf-8')) for part in manual),
                manual_document_sections_semantics_revalidated=False)


def write_preserving_candidate(result, target, document):
    """Отдельный кандидат, прежние файлы и ручное дополнение не заменяются."""
    before = {target:target.read_bytes(), document:document.read_bytes()}
    previous = json.loads(before[target])
    rendered = document_text(previous)
    old_lines = before[document].splitlines(keepends=True)
    prefix_count = len(rendered.splitlines(keepends=True))
    prefix = b''.join(old_lines[:prefix_count])
    assert prefix.decode('utf-8').replace('\r\n','\n') == rendered, 'Изменён основной текст, автоматическое выделение дополнения небезопасно'
    suffix = b''.join(old_lines[prefix_count:])
    newline = b'\r\n' if b'\r\n' in prefix else b'\n'
    proposed = document_text(result).replace('\n',newline.decode()).encode('utf-8')
    if suffix:
        # Пометка отделяет новый пересчёт от прежнего охвата моделей, сами ручные байты сохранены.
        note = ('\n> Раздел ниже сохранён из прежнего документа без изменений. Его модельные результаты относятся к SourceMap `'
                +previous['source_map_sha256']+'`. Этот пересчёт не переисполняет перечисленные модели и не обновляет их доказательства.\n')
        proposed += note.replace('\n',newline.decode()).encode('utf-8') + suffix
        assert proposed.endswith(suffix)
    root = ROOT/'Tools/Disasm/Research/Candidates/UnclassifiedRangeReferences'
    assert root.resolve().is_relative_to(ROOT.resolve())
    info = dict(passed=True,source_map_sha256=result['source_map_sha256'],
        old_report_sha256=hashlib.sha256(before[target]).hexdigest(),
        old_document_sha256=hashlib.sha256(before[document]).hexdigest(),
        manual_suffix_bytes=len(suffix),manual_suffix_sha256=hashlib.sha256(suffix).hexdigest(),
        manual_suffix_preserved_byte_for_byte=True,
        report_target=target.relative_to(ROOT).as_posix(),document_target=document.relative_to(ROOT).as_posix(),
        links_relative_to_eventual_project_target=True,
        working_report_and_document_replaced=False,source_map_changed=False,
        semantic_classification_performed=False,assembly_executed=False,native_execution=False)
    files = {root/target.relative_to(ROOT):(json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode('utf-8'),
        root/document.relative_to(ROOT):proposed,
        root/'Candidate.json':(json.dumps(info,ensure_ascii=False,indent=2)+'\n').encode('utf-8')}
    # Проверка всех существующих кандидатов до первой записи, чужие изменения не перезаписываются.
    for path,data in files.items():
        assert not path.exists() or path.read_bytes()==data, 'Существующий кандидат отличается, требуется отдельное решение'
    for path,data in files.items():
        if not path.exists():
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('xb') as output:
                output.write(data)
    assert all(path.read_bytes()==data for path,data in before.items())
    assert all(path.read_bytes()==data for path,data in files.items())
    return info


def check_station_tail_contexts(flow, source_map, disk, entries):
    """Проверка контекстов литералов хвоста станции, без вывода о косвенных адресах."""
    station = next(region['instructions'] for region in flow if region['name'] == 'Station')
    sequences = {
        0x6383: ('d3d_bank4_data', ['LD (#F544),A', 'LD (#F548),A']),
        0x6386: ('d3d_bank4_data', ['LD (#F548),A', 'LD (#F2B7),A']),
        0x65C1: ('io_port', ['LD BC,#FADF', 'IN A,(C)']),
        0x65DF: ('io_port', ['LD BC,#FBDF', 'IN A,(C)']),
        0xAB57: ('money_limit_65000', ['LD HL,#FDE8', 'LD (#984E),HL']),
        0x6863: ('signed_step_minus32', ['LD HL,#FFE0', 'CALL #E0B5']),
        0x9DBE: ('no_selected_index', ['LD HL,#FFF0', 'LD (#9E31),HL']),
        0x9E30: ('skipped_index_comparison', ['LD HL,#FFF0', 'XOR A', 'SBC HL,DE']),
        0x7C44: ('record_step_minus5', ['LD BC,#FFFB', 'ADD HL,BC', 'LD (HL),#FF']),
        0x646B: ('coordinate_step_minus4', ['LD DE,#FFFC', 'ADD IX,DE']),
        0x9B2E: ('io_port', ['LD BC,#FFFD', 'LD A,#07', 'OUT (C),A']),
        0x9B68: ('io_port', ['LD BC,#FFFD', 'LD A,#07', 'OUT (C),A']),
        0xC21F: ('solid_fill_pattern', ['LD DE,#FFFF', 'LD C,E', 'RET']),
    }
    candidates = [row for row in station if any(0xF4DE <= int(value, 16)
                  for value in re.findall(r'#([0-9A-F]{4})\b', row['operation']))]
    assert {row['address'] for row in candidates} == set(sequences)
    evidence = []
    for row in candidates:
        role, operations = sequences[row['address']]
        index = station.index(row)
        chain = station[index:index + len(operations)]
        assert [item['operation'] for item in chain] == operations
        for item in chain:
            raw = bytes.fromhex(item['hex'])
            start = entries[item['slot']]['offset'] + item['offset']
            assert disk[start:start + len(raw)] == raw
        evidence.append(dict(pc=row['address'], role=role, original_sequence=chain))
    # Проверка физического владельца двух настоящих адресов памяти в другом банке.
    owners = []
    for address in (0xF544, 0xF548):
        owner, = [row for row in source_map if row['slot'] == 6 and row.get('origin') is not None
                  and row['origin'] <= address < row['origin'] + row['length']]
        assert owner['path'] == 'Source/D3D/Data/ModelPrimitives/Fervest.asm'
        start = entries[6]['offset'] + owner['offset']
        raw = disk[start:start + owner['length']]
        assert hashlib.sha256(raw).hexdigest() == owner['sha256']
        owners.append(dict(address=address, slot=6, bank=4, source=owner['path'],
                           original_value=raw[address - owner['origin']]))
    callers = [(region['name'], row) for region in flow for row in region['instructions']
               if re.fullmatch(r'(?:CALL|JP|JR) (?:(?:[A-Z]+),)?#6364', row['operation'])]
    assert len(callers) == 1 and callers[0][0] == 'D3D'
    caller = callers[0][1]
    start = entries[caller['slot']]['offset'] + caller['offset']
    assert disk[start:start + len(bytes.fromhex(caller['hex']))] == bytes.fromhex(caller['hex'])
    report = dict(passed=True, original_disk_sha256=hashlib.sha256(disk).hexdigest(),
                  checked_literal_sites=len(evidence), sites=evidence,
                  d3d_physical_data_owners=owners, registered_direct_caller=caller,
                  D3D_bank4_entry_contract_required=True, registered_direct_callers_checked=True,
                  numeric_match_does_not_prove_station_bank0_tail_access=True,
                  arithmetic_results_and_indirect_addresses_exhausted=False,
                  all_reachable_page_states_proved=False, station_tail_unused_proved=False,
                  CPU_executed=False, assembly_executed=False, native_execution=False)
    (ROOT/'Tools/Disasm/Reports/StationTailLiteralContextsVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Хвост станции: 13 контекстов сверены, два адреса памяти принадлежат данным D3D банка 4.')


def action_bootstrap_copy_intervals(code, read_original):
    """Восстанавливает пятёрку LDIR с #6000 и указатель HL при входе в #4200."""
    cursor, active = 0x6000, 0
    registers = [{}, {}]
    transfers = []
    unchanged_pairs = {'XOR A','OUT (#FE),A','LD A,#17','LD A,#18','OUT (C),A',
                       'LD (HL),L','LD (HL),#38','LD (HL),#07','PUSH DE','RET'}
    while cursor < 0x6043:
        row = code['ActionBoot',cursor]
        raw = read_original(row)
        assert row['slot']==17 and row['offset']==cursor-0x6000
        operation = row['operation']
        state = registers[active]
        if operation=='EXX':
            assert raw==b'\xD9'
            active ^= 1
        elif match := re.fullmatch(r'LD (HL|DE|BC),#([0-9A-F]{4})',operation):
            assert len(raw)==3 and raw[0]=={'HL':0x21,'DE':0x11,'BC':0x01}[match[1]]
            state[match[1]] = int.from_bytes(raw[1:],'little')
            assert state[match[1]]==int(match[2],16)
        elif operation=='LDIR':
            assert raw==b'\xED\xB0'
            start, destination, length = (state[name] for name in ('HL','DE','BC'))
            source_end, destination_end = start+length, destination+length
            assert length>0 and max(source_end,destination_end)<=0x10000
            transfers.append(dict(PC=cursor,active_register_set=active,
                                  source_range_end_exclusive=[start,source_end],
                                  range_end_exclusive=[destination,destination_end]))
            state.update(HL=source_end,DE=destination_end,BC=0)
        else:
            assert operation in unchanged_pairs
        cursor += len(raw)
    assert cursor==0x6043 and len(transfers)==5 and active==0
    # В последней группе PUSH DE кладёт адрес #4200, LDIR продвигает DE, RET читает сохранённое слово.
    assert transfers[-1]['range_end_exclusive'][0]==0x4200
    assert read_original(code['ActionBoot',0x603C])==b'\xD5'
    assert read_original(code['ActionBoot',0x6042])==b'\xC9'
    return transfers,registers[active]['HL']


def action_tail_contiguous_copy_destinations(flow, disk, entries, ranges, certificate_bytes):
    """Проверяет адреса LDIR с константами либо доказанными входными указателями."""
    inventory = json.loads(certificate_bytes)
    assert inventory['passed'] and inventory['original_disk_sha256'] == hashlib.sha256(disk).hexdigest()
    code = {(group['name'], row['address']): row for group in flow for row in group['instructions']}
    watched = {0x6000+offset for row in ranges if row['slot']==17 and row['kind']=='unclassified'
               for offset in range(row['offset'],row['offset']+row['length'])}

    def read_original(row):
        raw = bytes.fromhex(row['hex'])
        at = entries[row['slot']]['offset']+row['offset']
        assert disk[at:at+len(raw)]==raw
        return raw

    bootstrap, initialize_hl = action_bootstrap_copy_intervals(code,read_original)
    neutral = {'LD A,R','LD L,A','LD (HL),L','PUSH DE'}
    sites = []
    for site in inventory['sites']:
        certificate = site['ordinary_entry_destination_certificate'] or {}
        prefix = certificate.get('original_contiguous_prefix')
        if not prefix:
            continue
        region, terminal = site['region'], site['PC']
        loaded = {}
        sequence = [*prefix,(terminal,'LDIR')]
        for index,(pc,operation) in enumerate(sequence):
            row = code[region,pc]
            raw = read_original(row)
            assert row['operation']==operation
            if pc==terminal:
                assert raw==bytes.fromhex('edb0') and site['original_hex']==row['hex']
                assert site['slot']==row['slot'] and site['file_offset']==row['offset']
                continue
            assert pc+len(raw)==sequence[index+1][0]
            if match := re.fullmatch(r'LD (DE|BC),#([0-9A-F]{4})',operation):
                opcode = 0x11 if match[1]=='DE' else 0x01
                assert raw[0]==opcode and len(raw)==3
                loaded[match[1]] = int.from_bytes(raw[1:],'little')
                assert loaded[match[1]]==int(match[2],16)
            else:
                assert operation in neutral or re.fullmatch(r'LD (?:HL|H),#[0-9A-F]{2,4}',operation)
        start, count = loaded['DE'], loaded['BC']
        end = start+count
        assert count>0 and end<=0x10000 and [start,end]==certificate['range_end_exclusive']
        assert not watched.intersection(range(start,end))
        source_ranges = []
        for pc,operation in prefix:
            if match := re.fullmatch(r'LD HL,#([0-9A-F]{4})',operation):
                raw = read_original(code[region,pc])
                address = int.from_bytes(raw[1:],'little')
                assert raw[0]==0x21 and len(raw)==3 and address==int(match[1],16)
                source_ranges = [[address,address+count]]
        if (region,terminal)==('ActionBoot',0x420A):
            assert initialize_hl==0x623D and read_original(code[region,0x4200])==bytes.fromhex('3100c0')
            assert read_original(code[region,0x4203])==b'\xE5' and prefix[0][0]==0x4204
            source_ranges = [[initialize_hl,initialize_hl+count]]
        elif (region,terminal)==('ActionBoot',0x42B1):
            assert {pc for (name,pc),row in code.items()
                    if name==region and row['operation']=='CALL #42AB'}=={0x4264,0x4273}
            for pc,address in ((0x4261,0x42EB),(0x4270,0x42E2)):
                assert read_original(code[region,pc])==b'\x21'+address.to_bytes(2,'little')
                assert read_original(code[region,pc+3])==bytes.fromhex('cdab42')
                source_ranges.append([address,address+count])
        elif (region,terminal)==('Action',0x6078):
            assert [item[1] for item in prefix]==['LD DE,#8000','LD A,R','LD L,A','LD H,#05','LD BC,#0C00']
            source_ranges = [[0x0500,0x05FF+count]]
        elif (region,terminal)==('Controls',0xDDAD):
            assert [read_original(code[region,pc]).hex() for pc in (0xDD9F,0xDDA2,0xDDA4)]==[
                '2191df','2803','21d9df']
            source_ranges = [[address,address+count] for address in (0xDF91,0xDFD9)]
        assert source_ranges and all(0<=first<last<=0x10000 for first,last in source_ranges)
        assert not any(watched.intersection(range(first,last)) for first,last in source_ranges)
        sites.append(dict(region=region,PC=terminal,slot=site['slot'],file_offset=site['file_offset'],
                          range_end_exclusive=[start,end],source_ranges_end_exclusive=source_ranges,prefix=prefix))
    assert len(sites)==21 and len(watched)==1777
    for transfer in bootstrap:
        for key in ('range_end_exclusive','source_range_end_exclusive'):
            assert not watched.intersection(range(*transfer[key]))
    return dict(sites_checked=len(sites), action_tail_bytes=len(watched), sites=sites,
                bootstrap_sites=bootstrap, initialize_flight_initial_HL=initialize_hl,
                unique_instruction_positions_checked=len(sites)+len(bootstrap),
                highest_destination=max(site['range_end_exclusive'][1]-1 for site in sites),
                original_certificate_report_sha256=hashlib.sha256(certificate_bytes).hexdigest(),
                original_contiguous_prefix_entry_required=True,
                preserved_code_and_no_external_interference_required=True,
                stack_and_other_accesses_checked=False)


def main():
    parser=argparse.ArgumentParser()
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--refresh',action='store_true')
    mode.add_argument('--check',action='store_true')
    mode.add_argument('--candidate',action='store_true')
    mode.add_argument('--inspect-json',action='store_true')
    mode.add_argument('--station-tail-contexts-only',action='store_true')
    args=parser.parse_args()
    reports=ROOT/'Tools/Disasm/Reports'
    source_map_bytes=(reports/'SourceMap.json').read_bytes();source_map=json.loads(source_map_bytes)
    inventory=json.loads((reports/'Inventory.json').read_text('utf-8'))
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    original=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert len(original)==manifest['size'] and hashlib.sha256(original).hexdigest()==manifest['sha256']
    disk_entries={entry['slot']:entry for entry in manifest['entries']}
    flow=json.loads((reports/'ControlFlow.json').read_text('utf-8'))
    if args.station_tail_contexts_only:
        check_station_tail_contexts(flow, source_map, original, disk_entries)
        return
    functions=json.loads((reports/'Functions.json').read_text('utf-8'))
    by_region={}
    for region in flow:
        values=defaultdict(list)
        for item in region['instructions']:
            for value in set(int(v,16) for v in re.findall(r'#([0-9A-F]{4})\b',item['operation'])):
                owners=[f for f in functions if f['region']==region['name'] and f['slot']==item['slot'] and f['offset']<=item['offset']<f['end_offset']]
                values[value].append(dict(address=item['address'],slot=item['slot'],offset=item['offset'],
                    operation=item['operation'],function_path=owners[0]['path'] if len(owners)==1 else None))
        by_region[region['name']]=(values,sorted(values))
    ranges=[]
    for resource in source_map:
        if resource['kind']!='unclassified':continue
        blob=(ROOT/resource['path']).read_bytes()
        assert len(blob)==resource['length'] and hashlib.sha256(blob).hexdigest()==resource['sha256']
        # Сверка физического ресурса с оригиналом, независимо от опубликованного SHA256 разметки.
        catalog=original[resource['slot']*16:(resource['slot']+1)*16]
        file_disk_offset=(catalog[15]*16+catalog[14])*256
        assert file_disk_offset==disk_entries[resource['slot']]['offset']
        logical_length=int.from_bytes(catalog[11:13],'little')
        assert logical_length==disk_entries[resource['slot']]['length']
        assert 0<=resource['offset'] and resource['offset']+len(blob)<=catalog[13]*256
        disk_offset=file_disk_offset+resource['offset']
        assert blob==original[disk_offset:disk_offset+len(blob)]
        logical_bytes=max(0,min(len(blob),logical_length-resource['offset']))
        first_sector=disk_offset//256
        last_sector=(disk_offset+len(blob)-1)//256
        sectors=[]
        for physical_sector in range(first_sector,last_sector+1):
            sector_start=physical_sector*256
            first=max(disk_offset,sector_start)
            end=min(disk_offset+len(blob),sector_start+256)
            sectors.append(dict(track=physical_sector//16,sector=physical_sector%16+1,
                                byte_offset=first-sector_start,length=end-first))
        assert sum(sector['length'] for sector in sectors)==len(blob)
        nonzero=[dict(file_offset=resource['offset']+index,value=value)
                 for index,value in enumerate(blob) if value]
        contexts=[];references=[]
        # Проверка только уже зарегистрированных переносов, параметр каталога не считается адресом загрузки.
        for region in flow:
            for block in region['blocks']:
                if block['slot']!=resource['slot']:continue
                first=max(resource['offset'],block['offset']);end=min(resource['offset']+resource['length'],block['offset']+block['length'])
                if first>=end:continue
                start_address=block['origin']+first-block['offset'];end_address=start_address+end-first
                contexts.append(dict(region=region['name'],file_offset=first,length=end-first,
                    start_address=start_address,end_exclusive=end_address,bank_context_not_added_by_this_check=True))
                consumers = [(region['name'], start_address, end_address)]
                fixed_start, fixed_end = max(start_address, 0x4000), min(end_address, 0xC000)
                if fixed_start < fixed_end:
                    consumers.extend((companion, fixed_start, fixed_end)
                                     for companion in FIXED_WINDOW_COMPANIONS.get(resource['slot'], ()))
                for name, low, high in consumers:
                    indexed,keys=by_region[name]
                    for literal in keys[bisect_left(keys,low):bisect_left(keys,high)]:
                        references.extend(dict(i,region=name,literal=literal,
                            candidate_target_offset=first+literal-start_address) for i in indexed[literal])
        ranges.append(dict(resource,runtime_contexts=contexts,candidate_literal_references=references,
            candidate_reference_count=len(references),semantic_purpose_proved=False,
            original_disk_offset=disk_offset,original_disk_bytes_matched=True,
            catalogue_logical_length=logical_length,logical_file_bytes=logical_bytes,
            allocated_suffix_bytes=len(blob)-logical_bytes,original_sector_slices=sectors,
            all_bytes_zero=not nonzero,nonzero_byte_count=len(nonzero),nonzero_file_bytes=nonzero))
    assert sum(r['length'] for r in ranges)==inventory['physical_bytes_by_kind']['unclassified']
    assert len(ranges)==inventory['ranges_by_kind']['unclassified']
    ranked=sorted(ranges,key=lambda r:(-bool(r['candidate_reference_count']),-r['candidate_reference_count'],-r['length'],r['slot'],r['offset']))
    result=dict(passed=True,method='physical_range_integrity_and_registered_region_and_fixed_window_literal_candidates',
        source_map_sha256=hashlib.sha256(source_map_bytes).hexdigest(),ranges=len(ranges),
        unclassified_bytes=sum(r['length'] for r in ranges),entries=ranked,
        literal_matches_are_not_memory_access_proof=True,cross_bank_reference_graph_complete=False,
        fixed_window_companions_checked=True,
        absence_of_candidates_does_not_prove_unused=True,source_map_changed=False,
        assembly_executed=False,native_execution=False)
    # Подсчёт заполнения сохраняет физические копии и не назначает им смысловой тип.
    zero_ranges=[row for row in ranges if row['all_bytes_zero']]
    nonzero_ranges=[row for row in ranges if not row['all_bytes_zero']]
    result['byte_contents']=dict(all_zero_ranges=len(zero_ranges),
        all_zero_range_bytes=sum(row['length'] for row in zero_ranges),
        ranges_containing_nonzero_bytes=len(nonzero_ranges),
        mixed_or_nonzero_range_bytes=sum(row['length'] for row in nonzero_ranges),
        nonzero_bytes=sum(row['nonzero_byte_count'] for row in nonzero_ranges),
        zero_bytes_in_nonzero_ranges=sum(row['length']-row['nonzero_byte_count'] for row in nonzero_ranges),
        original_disk_sha256=manifest['sha256'],original_disk_bytes_matched=True,
        zero_fill_does_not_prove_unused=True,semantic_classification_changed=False)
    result['object_table_alignment_classified'] = any(
        row.get('format') == 'ACTION_OBJECT_TABLE_ALIGNMENT' for row in source_map)
    result['catalogue_storage'] = dict(logical_file_bytes=sum(row['logical_file_bytes'] for row in ranges),
        allocated_suffix_bytes=sum(row['allocated_suffix_bytes'] for row in ranges),
        distinct_sectors=len({(sector['track'],sector['sector']) for row in ranges
                              for sector in row['original_sector_slices']}),
        reported_sector_numbers_one_based=True)
    result['action_tail_contiguous_copy_destinations'] = action_tail_contiguous_copy_destinations(
        flow,original,disk_entries,ranges,(reports/'FlightBlockWritesInspection.json').read_bytes())
    # Сверка копий с исходным образом остаётся обязательной и после переноса в условные количества.
    saved = [dict(row, original_disk_offset=disk_entries[row['slot']]['offset'] + row['offset'])
             for row in source_map if row.get('format') == 'STATION_CONDITIONAL_EQUIPMENT_QUANTITY']
    if saved:
        assert len(saved) == 14 and not any(row['slot'] in range(11, 17) for row in ranges)
        result['classified_equipment_copies'] = inspect_saved_range_copies(saved, original, disk_entries)
    else:
        result['saved_range_copies'] = inspect_saved_range_copies(ranges, original, disk_entries)
    add_literal_contexts(result)
    if args.inspect_json:
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return
    target=reports/'UnclassifiedRangeReferences.json';document=ROOT/'Docs/UnclassifiedRanges.md'
    after={target:(json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode('utf-8'),
           document:document_text(result).encode('utf-8')}
    if args.candidate:
        print(json.dumps(write_preserving_candidate(result,target,document),ensure_ascii=False,indent=2))
        return
    if args.check:
        assert json.loads(target.read_bytes()) == result, 'Реестр не совпадает с текущим исходным разбором'
        # Проверка всех рассчитанных частей, ручные разделы могут находиться и между ними.
        document_check = verify_document_blocks(result, document.read_text('utf-8'))
        print(json.dumps(dict(passed=True, ranges=len(ranges), bytes=result['unclassified_bytes'],
            unresolved_literal_candidates=result['unresolved_literal_candidates'],
            **document_check,
            assembly_executed=False), indent=2))
        return
    if args.refresh:
        # Проверка ручных правок, разрешено обновить только документ, совпадающий с прежним реестром.
        before={p:p.read_bytes() for p in after}
        previous=json.loads(before[target]);assert before[document].decode('utf-8').replace('\r\n','\n')==document_text(previous)
        tag=hashlib.sha256(after[target]).hexdigest()[:16]
        candidate=ROOT/('Tools/Disasm/Research/Candidates/RangeReferences'+tag)
        history=ROOT/('Tools/Disasm/Research/History/BeforeRangeReferences'+tag)
        assert not candidate.exists() and not history.exists()
        for p,data in after.items():
            q=candidate/p.relative_to(ROOT);q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(data)
        for p,data in before.items():assert p.read_bytes()==data
        for p,data in before.items():
            q=history/p.relative_to(ROOT);q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(data)
    else:
        assert all(not p.exists() for p in after)
    for path, data in after.items():
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix='range-references-', suffix='.tmp', delete=False) as out:
            temporary = Path(out.name)
            out.write(data)
        try:
            os.replace(temporary, path)
        finally:
            if temporary.exists():
                temporary.unlink()
    print(json.dumps(dict(passed=True,ranges=len(ranges),bytes=result['unclassified_bytes'],
        top_candidates=[{k:r[k] for k in ('slot','offset','length','candidate_reference_count','path')} for r in ranked[:8]],
        semantic_classification_performed=False,assembly_executed=False),indent=2))


def station_local_stack_contracts(operations):
    """Проверенные переходы SP, символический вход не подменяется константой."""
    expected={
        0x9AEA:'DI',0x9AEB:'LD (#9C0D),SP',0x9AEF:'LD SP,#9C43',
        0x9BBA:'LD HL,(#9C0D)',0x9BBD:'LD E,(HL)',0x9BBE:'INC HL',
        0x9BBF:'LD D,(HL)',0x9BC0:'INC HL',0x9BC1:'LD (#9C0D),HL',
        0x9BC4:'LD (#9C11),DE',0x9C0C:'LD SP,#0000',0x9C0F:'EI',0x9C10:'JP #0000',
        0xA09B:'LD (#A0C1),SP',0xA09F:'LD SP,#A104',
        0xA0C0:'LD SP,#0000',0xA0C3:'RET'}
    # Проверка обоих сохранений SP, извлечения аппаратного PC и соответствующих продолжений.
    for pc,operation in expected.items():
        assert operations[pc]==operation,(hex(pc),operations[pc],operation)
    return dict(station_explicit_sites=[0x9AEF,0x9C0C,0xA09F,0xA0C0],
        original_operations_checked=len(expected),
        Interrupt=dict(saved_operand=0x9C0D,temporary_stack_top=0x9C43,
            captured_value='SP_after_hardware_PC_push',
            resumed_SP='captured_SP_plus_2_mod_65536',
            hardware_PC_source='captured_SP_and_captured_SP_plus_1',
            continuation_operand=0x9C11,return_uses_JP_not_RET=True),
        FillWindowBody=dict(saved_operand=0xA0C1,temporary_stack_top=0xA104,
            restored_SP_before_final_RET='captured_entry_SP',
            SP_after_final_RET='captured_entry_SP_plus_2_mod_65536',
            eight_RET_source_interval=[0xA104,0xA114],
            eight_RET_chain_required=True),
        direct_temporary_stack_tops_outside_station_tail=True,
        every_callee_stack_depth_proved=False,
        saved_operands_and_return_words_intact_required=True,
        arbitrary_entry_SP_outside_tail_not_proved=True,
        all_implicit_stack_accesses_or_bank_contexts_closed=False)


def text_local_stack_contracts(operations):
    """Единый сохранённый SP трёх входов управления LANG."""
    expected={0xC000:'LD IX,#CA8F',0xC004:'LD (#C01C),SP',
        0xC008:'XOR A',0xC009:'LD (#C028),A',
        0xC00C:'LD SP,(#C01C)',0xC010:'LD A,(IX+#00)',0xC013:'OR A',
        0xC014:'RET Z',0xC01B:'LD SP,#0000',
        0xC027:'LD A,#00',0xC029:'OR A',0xC02A:'JR Z,#C010',0xC02C:'RET',
        0xC0E7:'LD SP,(#C01C)',0xC0EB:'RET'}
    # Проверка единственного сохранения входного SP и трёх способов его восстановления.
    for pc,operation in expected.items():
        assert operations[pc]==operation,(hex(pc),operations[pc],operation)
    return dict(Text_explicit_sites=[0xC00C,0xC01B,0xC0E7],
        original_operations_checked=len(expected),save_writer=0xC004,saved_operand=0xC01C,
        captured_value='RunMarketScript_entry_SP',
        NextCommand=dict(restored_SP='captured_entry_SP',NUL_return_PC_source='captured_entry_SP_word',
            SP_after_NUL_RET='captured_entry_SP_plus_2_mod_65536'),
        SkipLine=dict(restored_SP='captured_entry_SP',
            immediate_operand_is_same_bytes_as_saved_word=True,
            StopAtLine_nonzero_RET_SP='captured_entry_SP_plus_2_mod_65536'),
        FinishScript=dict(restored_SP='captured_entry_SP',
            SP_after_RET='captured_entry_SP_plus_2_mod_65536'),
        nested_RunMarketScript_overwrites_shared_saved_SP=True,
        saved_operand_and_original_return_word_intact_required=True,
        all_script_memory_writers_or_reentry_excluded=False,
        entry_SP_and_physical_bank_context_not_proved=True)


def map_local_stack_contracts(operations,disk_hash,flow_hash):
    """Связь десяти явных замен SP с сохранениями и существующими обходами."""
    restores=(0xE31B,0xE3C7,0xE3D3,0xE4DA,0xE5A6,0xE5D2)
    expected={0xC14C:'LD (#C22E),SP',0xC176:'LD SP,#F1FE',0xC22D:'LD SP,#0000',
        0xC4E6:'LD (#C5B6),SP',0xC513:'LD SP,#F200',0xC5B5:'LD SP,#0000',
        0xE2D7:'LD (#DFB4),SP',0xE387:'LD (#DFB4),SP',0xE498:'LD (#DFB4),SP'}
    expected.update({pc:'LD SP,(#DFB4)' for pc in restores})
    # Проверка исходных сохранений SP и всех десяти явных восстановлений или замен.
    for pc,operation in expected.items():
        assert operations[pc]==operation,(hex(pc),operations[pc],operation)
    dependencies={}
    loaded={}
    # Проверка происхождения прежних доказательств, их обходы здесь заново не исполняются.
    for name in ('MapArcStackDomain','MapSectorStackDomain'):
        path=ROOT/f'Tools/Disasm/Reports/{name}Inspection.json'
        raw=path.read_bytes()
        result=json.loads(raw)
        assert result['passed'] and result['original_disk_sha256']==disk_hash
        assert result['control_flow_sha256']==flow_hash
        script=ROOT/f'Tools/Disasm/Research/Inspect{name}.py'
        assert result['source_script_sha256']==hashlib.sha256(script.read_bytes()).hexdigest()
        dependencies[path.name]=hashlib.sha256(raw).hexdigest()
        loaded[name]=result
    arc=loaded['MapArcStackDomain']
    assert arc['direct_RasterStack_word_writers']==[0xE2D7,0xE387,0xE498]
    assert {s['PC'] for s in arc['dispatcher']['RasterStack_restores']}==set(restores)
    sector=loaded['MapSectorStackDomain']
    profiles={s['name']:s for s in sector['profiles']}
    assert profiles['DrawMapScene']['POP_read_interval']==[0xF1FE,0xF5FF]
    assert profiles['BuildVisibleMapPoints']['POP_read_interval']==[0xF200,0xF5FF]
    assert all(s['exit_SP']==[0xF600] for s in profiles.values())
    assert arc['sector_stack_report_sha256']==dependencies['MapSectorStackDomainInspection.json']
    return dict(Map_explicit_sites=[0xC176,0xC22D,0xC513,0xC5B5,*restores],
        original_operations_checked=len(expected),existing_proof_reports_sha256=dependencies,
        existing_abstract_walks_reexecuted=False,
        DrawMapScene=dict(save_writer=0xC14C,saved_operand=0xC22E,stack_top=0xF1FE,
            POP_read_interval=[0xF1FE,0xF5FF],SP_before_restore=0xF600),
        BuildVisibleMapPoints=dict(save_writer=0xC4E6,saved_operand=0xC5B6,stack_top=0xF200,
            POP_read_interval=[0xF200,0xF5FF],SP_before_restore=0xF600),
        RasterStack=dict(address=0xDFB4,writers=[0xE2D7,0xE387,0xE498],restore_sites=list(restores),
            saved_frame_and_return_words_intact_required=True),
        numeric_POP_overlap_with_station_tail=[0xF4DE,0xF5FF],numeric_overlap_bytes=290,
        KARTA_selected_page_1_required=True,station_tail_physical_page=0,
        numeric_overlap_is_not_physical_provenance=True,
        actual_caller_SP_and_all_physical_bank_switch_paths_proved=False)


def d3d_stack_sources(operations,functions,rows):
    """Группировка D3D и отделение арифметического SP от стековых обращений."""
    groups={
        'polygon':{0xD27D:'LD SP,#0000',0xD4D9:'LD SP,#FFE0'},
        'projection':{0xD90C:'LD SP,#C600',0xDA10:'LD SP,#0000',
            0xDBBD:'LD SP,HL',0xDBCC:'LD SP,HL',0xDBD6:'LD SP,HL'},
        'arithmetic':{pc:'LD SP,HL' for pc in (0xEB8B,0xEB9E,0xEBC2,0xEBD6,0xEBFB,0xEC0F)},
        'queue':{0xECB0:'LD SP,HL',0xED3E:'LD SP,HL',0xED40:'LD SP,HL',
            0xED62:'LD SP,(#EEEF)',0xEED3:'LD SP,HL',0xEEE2:'INC SP',0xEEEE:'LD SP,#0000'}}
    # Проверка всех двадцати явных команд, а не только постоянных вершин.
    for expected in groups.values():
        for pc,operation in expected.items():
            assert operations[pc]==operation,(hex(pc),operations[pc],operation)
    selected=[f for f in functions if f['region']=='D3D'
              and f['name'] in ('TransformPreviewCoords','MultiplyPreviewCoordinate')]
    assert len(selected)==2
    arithmetic_rows=[r for r in rows if any(f['slot']==r['slot']
                     and f['offset']<=r['offset']<f['end_offset'] for f in selected)]
    # Проверка отсутствия CPU-стековых обращений в преобразователе и его JP-умножителе.
    forbidden=[r for r in arithmetic_rows if re.match(
        r'(?:PUSH\b|POP\b|CALL\b|RET\b|RETI\b|RETN\b|RST\b|EX \(SP\))',r['operation'])]
    assert not forbidden
    assert {r['address'] for r in arithmetic_rows if r['operation'].startswith('LD SP,')}==set(groups['arithmetic'])
    assert operations[0xEC26]=='JP (IY)' and operations[0xEB7B]=='JP #0000'
    outputs=[dict(PC=r['address'],operation=r['operation']) for r in rows
             if re.match(r'(?:OUT\b|OUTI\b|OUTD\b|OTIR\b|OTDR\b)',r['operation'])]
    assert not outputs
    return dict(D3D_explicit_sites=sorted(pc for group in groups.values() for pc in group),
        groups={name:sorted(group) for name,group in groups.items()},
        arithmetic_procedure_instructions_checked=len(arithmetic_rows),
        arithmetic_procedure_CPU_stack_operations=[],
        arithmetic_SP_value_alone_does_not_imply_memory_access=True,
        arithmetic_hardware_IRQ_NMI_or_corrupted_control_flow_excluded=True,
        own_original_D3D_port_output_sites=outputs,
        projection_initial_C600_low_operand_is_mutable=True,
        original_D3D_physical_bank=4,station_tail_physical_bank=0,
        external_calls_IRQ_and_modified_code_bank_effects_exhausted=False,
        all_nonarithmetic_SP_values_and_memory_domains_proved=False)


def inspect_station_stack_sources():
    """Явные замены SP в станции и её модулях, не доказательство диапазонов стека.

    Документация: ../../../Docs/UnclassifiedRanges.md#явные-источники-sp-в-станционном-контексте
    """
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
    entries={r['slot']:r for r in manifest['entries']}
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    functions_bytes=(reports/'Functions.json').read_bytes()
    functions=json.loads(functions_bytes)
    regions={'Station','StationBoot','StationExit','Text','Map','Help','D3D'}
    sites=[]
    checked=0
    station_operations={}
    text_operations={}
    map_operations={}
    d3d_operations={}
    d3d_rows=[]
    exit_operations={}
    # Проверка машинных байтов всех команд выбранных регионов до поиска изменений SP.
    for region in json.loads(flow_bytes):
        if region['name'] not in regions:
            continue
        for row in region['instructions']:
            raw=bytes.fromhex(row['hex'])
            offset=entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)]==raw
            checked+=1
            operation=row['operation']
            if region['name']=='Station':
                station_operations[row['address']]=operation
            elif region['name']=='Text':
                text_operations[row['address']]=operation
            elif region['name']=='Map':
                map_operations[row['address']]=operation
            elif region['name']=='D3D':
                d3d_operations[row['address']]=operation
                d3d_rows.append(row)
            elif region['name']=='StationExit':
                exit_operations[row['address']]=operation
            if not re.fullmatch(r'LD SP,.*|INC SP|DEC SP|ADD SP,.*',operation):
                continue
            owners=[f for f in functions if f['region']==region['name']
                    and f['slot']==row['slot'] and f['offset']<=row['offset']<f['end_offset']]
            assert len(owners)==1
            immediate=re.fullmatch(r'LD SP,#([0-9A-F]{4})',operation)
            kind=('zero_immediate_operand' if immediate and int(immediate[1],16)==0 else
                  'nonzero_immediate' if immediate else
                  'memory_word' if operation.startswith('LD SP,(') else
                  'register' if operation=='LD SP,HL' else 'increment')
            sites.append(dict(region=region['name'],PC=row['address'],slot=row['slot'],
                operation=operation,function=owners[0]['name'],path=owners[0]['path'],
                source_kind=kind,
                immediate=int(immediate[1],16) if immediate else None))
    counts={name:sum(s['region']==name for s in sites) for name in sorted(regions)}
    assert counts==dict(D3D=20,Help=0,Map=10,Station=4,StationBoot=0,StationExit=1,Text=3)
    literals=[s for s in sites if s['source_kind']=='nonzero_immediate']
    assert {(s['region'],s['PC'],s['immediate']) for s in literals}=={
        ('Station',0x9AEF,0x9C43),('Station',0xA09F,0xA104),
        ('Map',0xC176,0xF1FE),('Map',0xC513,0xF200),
        ('StationExit',0x4242,0x6000),('D3D',0xD4D9,0xFFE0),('D3D',0xD90C,0xC600)}
    local_contracts=station_local_stack_contracts(station_operations)
    text_contracts=text_local_stack_contracts(text_operations)
    map_contracts=map_local_stack_contracts(map_operations,manifest['sha256'],hashlib.sha256(flow_bytes).hexdigest())
    d3d_sources=d3d_stack_sources(d3d_operations,functions,d3d_rows)
    # Проверка обнаружения CPU-стекового вызова вместо бесстекового выхода преобразования.
    changed_d3d_rows=[dict(r,operation='CALL #0000') if r['address']==0xEC26 else r for r in d3d_rows]
    try:
        d3d_stack_sources(d3d_operations,functions,changed_d3d_rows)
    except AssertionError:
        arithmetic_stack_call_rejected=True
    else:
        raise AssertionError('CPU-стековый вызов в арифметическом участке не обнаружен')
    # Проверка нового стека перед безвозвратной передачей из станции в ACTION.
    assert exit_operations[0x4242]=='LD SP,#6000'
    assert exit_operations[0x4245]=='JP #6000'
    startup=next(f for f in functions if f['region']=='Intro' and f['name']=='LoadStation')
    startup_rows=[r for g in json.loads(flow_bytes) if g['name']=='Intro'
                  for r in g['instructions'] if r['slot']==startup['slot']
                  and startup['offset']<=r['offset']<startup['end_offset']]
    # Проверка физических байтов исходного пути установки SP перед загрузкой STATIONF.
    for row in startup_rows:
        raw=bytes.fromhex(row['hex'])
        offset=entries[row['slot']]['offset']+row['offset']
        assert disk[offset:offset+len(raw)]==raw
    startup_operations={r['address']:r['operation'] for r in startup_rows}
    for pc,operation in {0x65D9:'LD SP,#5FFF',0x65FA:'CALL #3D13',0x6600:'CALL #3D13',
        0x6603:'LD HL,#6300',0x6606:'PUSH HL',0x6612:'JP #3D13'}.items():
        assert startup_operations[pc]==operation
    assert [(r['address'],r['operation']) for r in startup_rows
            if r['operation'].startswith('LD SP,')]==[(0x65D9,'LD SP,#5FFF')]
    coverage_groups=[set(local_contracts['station_explicit_sites']),set(text_contracts['Text_explicit_sites']),
        set(map_contracts['Map_explicit_sites']),set(d3d_sources['D3D_explicit_sites']),{0x4242}]
    # Проверка точного покрытия по региону, одинаковые числовые адреса разных банков не смешиваются.
    qualified=[(name,pc) for name,pcs in zip(('Station','Text','Map','D3D','StationExit'),coverage_groups) for pc in pcs]
    assert len(qualified)==len(set(qualified))==len(sites)==38
    assert set(qualified)=={(s['region'],s['PC']) for s in sites}
    # Проверка обнаружения несовпадения источника SP на отдельном выходе FinishScript.
    changed_text=dict(text_operations)
    changed_text[0xC0E7]='LD SP,(#C01E)'
    try:
        text_local_stack_contracts(changed_text)
    except AssertionError:
        changed_text_SP_source_rejected=True
    else:
        raise AssertionError('Неверный источник SP выхода LANG не обнаружен')
    # Проверка чувствительности к потере второго увеличения SP после чтения аппаратного PC.
    changed=dict(station_operations)
    changed[0x9BC0]='NOP'
    try:
        station_local_stack_contracts(changed)
    except AssertionError:
        missing_second_increment_rejected=True
    else:
        raise AssertionError('Потерянное увеличение сохранённого SP не обнаружено')
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=hashlib.sha256(flow_bytes).hexdigest(),
        functions_sha256=hashlib.sha256(functions_bytes).hexdigest(),
        original_instructions_checked=checked,regions=sorted(regions),counts=counts,
        explicit_SP_sites=len(sites),sites=sites,
        station_local_stack_contracts=local_contracts,
        Text_local_stack_contracts=text_contracts,
        Map_local_stack_contracts=map_contracts,
        D3D_stack_sources=d3d_sources,
        arithmetic_CPU_stack_call_negative_control_rejected=arithmetic_stack_call_rejected,
        StationExit_stack_transfer=dict(site=0x4242,SP=0x6000,tail_JP=0x4245,target=0x6000,
            previous_return_stack_discarded=True),
        Intro_station_stack_setup=dict(path=startup['path'],instructions_physically_checked=len(startup_rows),
            SP_set_at=0x65D9,SP_value=0x5FFF,station_target=0x6300,target_PUSH=0x6606,
            terminal_JP_TRDOS=0x6612,normal_balanced_DOS_return_required=True,
            whole_station_runtime_stack_invariant_proved=False),
        explicit_SP_source_coverage=dict(sites=38,covered=38,uncovered=[],duplicate_sites=[],
            groups=dict(Station=4,Text=3,Map=10,D3D=20,StationExit=1),
            complete_value_domains_or_memory_access_proof=False),
        changed_Text_SP_source_negative_control_rejected=changed_text_SP_source_rejected,
        missing_second_increment_negative_control_rejected=missing_second_increment_rejected,
        station_tail_cpu_interval=[0xF4DE,0x10000],station_tail_physical_bank=0,
        implicit_CALL_PUSH_RET_POP_RST_EX_SP_and_IRQ_sites_included=False,
        memory_register_and_patched_SP_values_proved=False,
        bank_context_at_each_stack_access_proved=False,
        station_tail_unusedness_proved=False,CPU_execution=False,
        assembly_executed=False,native_execution=False)
    (reports/'StationStackSourcesInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


def inspect_stored_map_predecessor():
    """Исходный вход поиска, начальный IX не является первым адресом чтения.

    Документация: ../../../Docs/SecondaryContextAliases.md#начальная-позиция-поиска-карты
    """
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
    entries={r['slot']:r for r in manifest['entries']}
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    rows=next({r['address']:r for r in g['instructions']}
        for g in json.loads(flow_bytes) if g['name']=='Map')
    prefix={0xC40F:'dd210599',0xC413:'010500',0xC416:'ed5b4698',
        0xC41A:'dd09',0xC41C:'dd7e00'}
    for pc,raw in prefix.items():
        row=rows[pc]
        assert row['hex']==raw
        start=entries[row['slot']]['offset']+row['offset']
        assert disk[start:start+len(bytes.fromhex(raw))]==bytes.fromhex(raw)
    source_map_bytes=(reports/'SourceMap.json').read_bytes()
    gap=next(r for r in json.loads(source_map_bytes) if r['slot']==4 and r['offset']==0x3904)
    assert gap['kind']=='unclassified' and gap['length']==2
    start=entries[4]['offset']+gap['offset']
    raw=disk[start:start+2]
    assert raw==bytes.fromhex('50ff') and hashlib.sha256(raw).hexdigest()==gap['sha256']
    assert (ROOT/gap['path']).read_bytes()==raw
    initial_IX=0x9905
    stride=5
    first_read=(initial_IX+stride)&65535
    assert first_read==0x990A
    report=dict(passed=True,source_script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=hashlib.sha256(flow_bytes).hexdigest(),
        source_map_sha256=hashlib.sha256(source_map_bytes).hexdigest(),
        physical_gap=dict(slot=4,offset=0x3904,length=2,bytes=raw.hex(),path=gap['path']),
        entry=0xC40F,initial_IX=initial_IX,record_stride=stride,first_record_read=first_read,
        first_record_read_PC=0xC41C,original_prefix_instructions_checked=len(prefix),
        initial_IX_is_predecessor_not_dereferenced_before_first_increment=True,
        alternate_entries_loop_wraparound_and_other_gap_consumers_exhausted=False,
        gap_semantic_role_proved=False,gap_globally_unused_proved=False,
        CPU_execution=False,assembly_executed=False,native_execution=False)
    (reports/'StoredMapPredecessorInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


def inspect_control_message_pointer_sources():
    """Прямые источники DE перед полётной обёрткой очереди, без экспорта исходников.

    Документация: ../../../Docs/ControlsFlightMessages.md#источники-строк-из-action
    """
    import ControlsFlightMessages as messages
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
    entries={r['slot']:r for r in manifest['entries']}
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    flow=json.loads(flow_bytes)
    code={g['name']:{r['address']:r for r in g['instructions']} for g in flow}
    checked=0
    for rows in code.values():
        for row in rows.values():
            raw=bytes.fromhex(row['hex'])
            start=entries[row['slot']]['offset']+row['offset']
            assert disk[start:start+len(raw)]==raw
            checked+=1
    assert checked==50959
    # Проверка сохранения DE до CALL производителя, OUT требует снятой блокировки страниц.
    action=code['Action']
    for pc,raw in {0x6040:'f5',0x6041:'c5',0x6042:'e5',0x6043:'3e11',0x6045:'cd1bab',
        0x6048:'cd59ec',0xAB1B:'c5',0xAB1C:'01fd7f',0xAB1F:'ed79',0xAB21:'c1',0xAB22:'c9'}.items():
        assert action[pc]['hex']==raw
    field_source_map=(reports/'SourceMap.json').read_bytes()
    diagnostic=next(r for r in json.loads(field_source_map)
        if r['path']=='Source/Action/Data/DiagnosticMessages.asm')
    assert diagnostic['slot']==17 and diagnostic['origin']==0xACD6 and diagnostic['length']==20
    start=entries[17]['offset']+diagnostic['offset']
    diagnostic_bytes=disk[start:start+diagnostic['length']]
    assert hashlib.sha256(diagnostic_bytes).hexdigest()==diagnostic['sha256']
    control_entry=entries[23]
    control=disk[control_entry['offset']:control_entry['offset']+control_entry['length']]
    strings={r['address']:r for r in messages.records(control)}
    assert len(strings)==29
    pattern=re.compile(r'(?:CALL|JP|JR)(?: (?:NZ|Z|NC|C|PO|PE|P|M),| )#6040')
    direct=[]
    other_contexts=[]
    flight_regions={'Action','ActionBoot','Controls','Voxel','ThreeD'}
    for region,rows in code.items():
        for pc,row in rows.items():
            if not pattern.fullmatch(row['operation']):
                continue
            if region not in flight_regions:
                other_contexts.append(dict(region=region,address=pc,operation=row['operation']))
                continue
            assert region=='Action' and row['hex']=='cd4060'
            load=rows[pc-3]
            raw=bytes.fromhex(load['hex'])
            assert len(raw)==3 and raw[0]==0x11
            pointer=int.from_bytes(raw[1:],'little')
            assert not 0xF428<=pointer<0xF4DE
            item=dict(region=region,call=pc,DE_load=pc-3,pointer=pointer)
            if pointer in strings:
                text=strings[pointer]
                assert text['raw'][-1]==10 and pointer+len(text['raw'])<=0xF428
                item.update(kind='CONTROL_message',name=text['name'],source_slot=23,
                    offset=text['offset'],length=len(text['raw']),physical_bank=1)
            else:
                assert pointer in (0xACD6,0xACDF,0xACE8)
                offset=pointer-diagnostic['origin']
                end=diagnostic_bytes.find(b'\n',offset)
                assert end>=offset
                item.update(kind='fixed_RAM_diagnostic',source_slot=17,
                    offset=diagnostic['offset']+offset,length=end-offset+1,physical_bank=2)
            direct.append(item)
    assert len(direct)==36 and sum(r['kind']=='CONTROL_message' for r in direct)==33
    # Проверка соседних байтов 40 60 во всех выделенных секторах полётных файлов.
    expected_words={(action[r['call']]['slot'],action[r['call']]['offset']+1):r['call'] for r in direct}
    assert len(expected_words)==36
    searched_files=[]
    physical_words=[]
    for slot in (17,20,21,22,23,24):
        entry=entries[slot]
        raw=disk[entry['offset']:entry['offset']+entry['allocated_length']]
        assert hashlib.sha256(raw).hexdigest()==entry['sectors_sha256']
        searched_files.append(dict(slot=slot,allocated_bytes=len(raw),
            allocated_bytes_sha256=hashlib.sha256(raw).hexdigest()))
        offset=raw.find(b'\x40\x60')
        while offset>=0:
            assert (slot,offset) in expected_words,(slot,offset)
            call=expected_words[(slot,offset)]
            assert raw[offset-1:offset+2]==bytes.fromhex('cd4060')
            physical_words.append(dict(slot=slot,offset=offset,disk_offset=entry['offset']+offset,
                registered_CALL=call,word_is_original_CALL_operand=True))
            offset=raw.find(b'\x40\x60',offset+1)
    assert {(r['slot'],r['offset']) for r in physical_words}==set(expected_words)
    non_transfer_immediates=[dict(region=region,address=row['address'],operation=row['operation'])
        for region,rows in code.items() if region in flight_regions for row in rows.values()
        if re.search(r'#6040(?![0-9A-F])',row['operation'])
        and not pattern.fullmatch(row['operation'])]
    assert not non_transfer_immediates
    report=dict(passed=True,source_script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=hashlib.sha256(flow_bytes).hexdigest(),
        source_map_sha256=hashlib.sha256(field_source_map).hexdigest(),original_instructions_checked=checked,
        direct_flight_queue_sources=direct,numeric_same_address_other_contexts=other_contexts,
        direct_calls_with_immediate_DE=36,CONTROL_message_sources=33,fixed_RAM_diagnostic_sources=3,
        adjacent_6040_word_search_files=searched_files,adjacent_6040_word_candidates=physical_words,
        adjacent_words_outside_registered_CALL_operands=0,
        word_search_includes_allocated_sector_tails=True,
        flight_non_transfer_immediate_6040_references=non_transfer_immediates,
        non_adjacent_address_tables_and_computed_sources_exhausted=False,
        direct_source_points_into_CONTROL_sector_tail=False,
        prepared_callers_valid_queue_unlocked_paging_and_original_bank1_required=True,
        indirect_entries_queue_writers_and_all_game_phases_exhausted=False,
        CONTROL_sector_tail_globally_unused_proved=False,CPU_execution=False,
        assembly_executed=False,native_execution=False)
    (reports/'ControlMessagePointerSourcesInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


if __name__=='__main__':main()
