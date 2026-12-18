"""Распознанный формат не означает доказанного игрового потребителя, эти границы считаются отдельно."""
import hashlib,json
import re
from CheckIntro import ROOT
from AllocatedSectorSuffixResources import RANGES, TYPED_SUFFIX_PATHS


def model_name_provenance(sources):
    # Сверка имён по реальному авторскому исходнику и двум неизменённым наборам игровых байтов.
    from zipfile import ZipFile
    from ArchivedSourceInventory import ARCHIVE, ARCHIVE_SHA256
    from CheckActionArchivedObjectTable import read_table
    from CheckControlsArchivedHyperEffect import read_entry
    from ActionModelPhysicalData import model_name, model_path, AUTHORED_MODEL_NAMES
    assert hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() == ARCHIVE_SHA256
    with ZipFile(ARCHIVE) as archive:
        disk = archive.read('awk1.trd')
    _, text, _ = read_entry(disk, b'3DTABS  a')
    _, labels, _ = read_entry(disk, b'LABELS  a')
    _, models, _ = read_entry(disk, b'OBJECT3DC')
    rows = read_table(text, labels)
    words = [target['address'] for row in rows for target in row['targets']]
    assert len(words) == 142
    assert b''.join(word.to_bytes(2, 'little') for word in words) == sources[17][0x3E00:0x3F1C]
    assert len(models) == 10580 and models == sources[24][:len(models)]
    author_names = {}
    for row in rows:
        for target in row['targets']:
            offset = target['address'] - 0xC000
            assert model_name(offset).replace('_', '').casefold() == target['symbol'].replace('_', '').casefold()
            assert target['address'] not in author_names or author_names[target['address']] == target['symbol']
            author_names[target['address']] = target['symbol']
    assert len(author_names) == len(AUTHORED_MODEL_NAMES) == 102
    tail = [row for row in rows if row['table_offset'] >= 256]
    expected = (('St16', 0xE469), ('St_pirat', 0xE51F), ('Prison', 0xE5C1),
                ('St_u1', 0xE66B), ('St_u2', 0xE7AB), ('St_scince', 0xE707), ('Gip_pl', 0xE859))
    assert len(tail) == len(expected)
    for row, (name, address) in zip(tail, expected):
        assert row['targets'] == [dict(symbol=name, address=address)] * 2
        assert model_name(address - 0xC000).casefold() == name.replace('_', '').casefold()
    return dict(archive_sha256=ARCHIVE_SHA256, source_member='awk1.trd',
        table_source='3DTABS.a', label_source='LABELS.a', matching_model_bytes=len(models),
        matching_pointer_words=len(words), named_tail_models=[dict(name=name, address=address,
            source_label='ActionModels.' + model_name(address - 0xC000), source_path=model_path(address - 0xC000))
            for name, address in expected],
        named_models=[dict(name=name, address=address, source_label='ActionModels.' + model_name(address - 0xC000),
            source_path=model_path(address - 0xC000)) for address, name in sorted(author_names.items())],
        current_game_callers_proved=False)


def subscriber_base_words(disk, entries, source_map):
    hits = []
    for match in re.finditer(b'\xE4\xE0', disk):
        offset = match.start()
        entry = next(row for row in entries if row['offset'] <= offset < row['offset'] + row['allocated_length'])
        slot = entry['slot']
        file_offset = offset - entry['offset']
        owner = next((row['path'] for row in source_map if row['slot'] == slot
                      and row['offset'] <= file_offset < row['offset'] + row['length']), None)
        hits.append(dict(slot=slot, file_offset=file_offset, source_path=owner))
    assert [(row['slot'], row['file_offset']) for row in hits] == [
        (0, 0x8A31), (3, 0x1BA0), (4, 0x8254), (4, 0x8268), (4, 0x8295),
        (7, 0x1160), (9, 0x7B63), (23, 0x0602), (35, 0x28FC), (35, 0x2AFD),
    ]
    assert hits[5]['source_path'] == 'Source/Map/SetupMapRasterWindow.asm'
    assert hits[7]['source_path'] == 'Source/Controls/UpdateGlyphIndicators.asm'
    return hits


def archive_release_membership(sources):
    """Физическое происхождение ресурсов отделено от достижимости архивного режима.

    Документация: ../../../Docs/BankScreenStrips.md#происхождение-bank-и-граница-активного-запуска
    """
    from CheckArchiveFighterRelease import compare_release
    archive=ROOT/'Tools/Disasm/Research/References/AuthorArchives/ArchiveMortalKombatDemo02.zip'
    # Повторная побайтовая сверка опубликованных выделений с оригинальным TRD.
    release=compare_release(archive)
    assert release['passed'] and release['matching_allocated_bytes']==248832
    members={r['trd_slot']:r for r in release['files']}
    assert set(members)==set(range(30,48))
    manifest_slots=sorted(set(sources)&set(members))
    assert manifest_slots==list(range(30,44))
    for slot in manifest_slots:
        row=members[slot]
        assert len(sources[slot])==row['allocated_bytes']
        assert hashlib.sha256(sources[slot]).hexdigest()==row['physical_sha256']
    return members,dict(archive_sha256=release['archive_sha256'],
        scl_member=release['scl_member'],scl_sha256=release['scl_sha256'],
        original_disk_sha256=release['original_disk_sha256'],
        files_physically_matched=18,allocated_bytes_matched=248832,
        extracted_manifest_members_additionally_checked=manifest_slots,
        comparison_script='Tools/Disasm/Research/CheckArchiveFighterRelease.py',
        comparison_script_sha256=hashlib.sha256(
            (ROOT/'Tools/Disasm/Research/CheckArchiveFighterRelease.py').read_bytes()).hexdigest(),
        active_Awaken_entry_proved=False,native_execution=False)


def inspect_bank_direct_sector_domains():
    """Известные прямые секторные запросы не являются всем множеством загрузчиков.

    Документация: ../../../Docs/BankScreenStrips.md#известные-прямые-секторные-запросы
    """
    from pathlib import Path
    from CheckArchiveMenuHandoff import inspect_original_sector_domains
    reports=ROOT/'Tools/Disasm/Reports'
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
    previous_bytes=(reports/'ArchiveOriginalCatalogueLookupVerification.json').read_bytes()
    previous=json.loads(previous_bytes)
    assert previous['passed'] and previous['original_disk_sha256']==manifest['sha256']
    # Подготовка только ранее установленного слова системных переменных, ROM здесь не исполняется.
    sysvars=bytearray(256)
    sysvars[0xF4:0xF6]=bytes.fromhex('0212')
    domains=inspect_original_sector_domains(sysvars)
    assert domains==previous['original_direct_sector_domains']
    ranges=domains['ranges']
    assert len(ranges)==25
    banks=[]
    for index in range(6):
        entry=next(e for e in manifest['entries'] if e['name']==f'BANK{index}')
        assert entry['slot']==33+index and entry['sector_count']==64 and entry['length']==16384
        header=disk[16*entry['slot']:16*entry['slot']+16]
        assert (header[15]*16+header[14])*256==entry['offset'] and header[13]==64
        start=entry['offset']
        end=start+entry['sector_count']*256
        # Поиск пересечений полных выделенных файлов, правая граница интервала исключена.
        hits=[r for r in ranges if start<r['end_exclusive'] and r['start']<end]
        assert not hits
        banks.append(dict(slot=entry['slot'],name=entry['name'],start=start,end_exclusive=end,
            allocated_bytes=end-start,intersections=hits,range_comparisons=len(ranges)))
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        sector_domain_helper_sha256=hashlib.sha256(
            (ROOT/'Tools/Disasm/Research/CheckArchiveMenuHandoff.py').read_bytes()).hexdigest(),
        previous_catalogue_report_sha256=hashlib.sha256(previous_bytes).hexdigest(),
        original_catalogue_and_preparatory_sequences_rechecked=True,
        prepared_basic_system_word=0x1202,ROM_context_reexecuted=False,
        banks=banks,bank_count=6,allocated_bytes=98304,known_sector_ranges=ranges,
        range_count=25,pairwise_comparisons=150,all_listed_ranges_disjoint=True,
        named_loads_legacy_FDC_changed_catalogue_and_indirect_entries_exhausted=False,
        banks_globally_unused_proved=False,CPU_execution=False,assembly_executed=False,native_execution=False)
    (reports/'BankDirectSectorDomainsInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


def inspect_bank_known_load_routes():
    """Именованные подготовки и один условный FDC-запрос не замыкают все входы.

    Документация: ../../../Docs/BankScreenStrips.md#известные-именованные-и-остаточные-загрузки
    """
    from pathlib import Path
    from CheckArchiveMenuHandoff import inspect_registered_catalogue_indices,inspect_legacy_FDC_source_domain
    reports=ROOT/'Tools/Disasm/Reports'
    direct=inspect_bank_direct_sector_domains()
    inventory=inspect_registered_catalogue_indices()
    legacy=inspect_legacy_FDC_source_domain()
    named=inventory['direct_file_load_key_sources']+inventory['shared_file_load_caller_key_sources']
    assert len(named)==16 and inventory['original_instruction_sites_checked']==50957
    assert len(inventory['direct_dispatch_sites'])==28
    bank_slots={row['slot'] for row in direct['banks']}
    assert bank_slots==set(range(33,39))
    assert all(row['catalogue_slot'] not in bank_slots for row in named)
    # Проверка только зарегистрированного запроса CONTROL0, исходный вход с E=0 допустимым запросом не объявляется.
    start,end=legacy['conditional_CONTROL0_span']
    assert (start,end)==(0x4B400,0x4CF00)
    assert legacy['original_first_five_loader_bytes']=='1100000600'
    overlaps=[row['name'] for row in direct['banks'] if start<row['end_exclusive'] and row['start']<end]
    assert not overlaps
    report=dict(passed=True,original_disk_sha256=direct['original_disk_sha256'],
        source_script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        catalogue_helper_sha256=hashlib.sha256(
            (ROOT/'Tools/Disasm/Research/CheckArchiveMenuHandoff.py').read_bytes()).hexdigest(),
        direct_sector_report_sha256=hashlib.sha256(
            (reports/'BankDirectSectorDomainsInspection.json').read_bytes()).hexdigest(),
        original_instructions_checked=50957,registered_direct_TRDOS_dispatches=28,
        named_load_preparations=named,named_load_preparation_count=16,
        named_load_catalogue_slots=sorted({r['catalogue_slot'] for r in named}),
        bank_catalogue_slots=sorted(bank_slots),named_preparations_select_no_BANK=True,
        conditional_legacy_CONTROL0_span=[start,end],legacy_BANK_interval_comparisons=6,
        conditional_legacy_request_selects_no_BANK=True,
        malformed_initial_legacy_sector_zero_not_treated_as_valid_request=True,
        descriptor_preservation_and_successful_lookup_between_preparation_and_load_assumed=True,
        indirect_calls_generated_code_arbitrary_arguments_changed_catalogue_and_ROM_not_exhausted=True,
        banks_globally_unused_proved=False,CPU_execution=False,assembly_executed=False,native_execution=False)
    (reports/'BankKnownLoadRoutesInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


def basic_buffer_tail_release_provenance(sources,manifest):
    """Опубликованная копия подтверждает сохранность, но не прежний смысл буферных байтов."""
    from zipfile import ZipFile
    archive_path=ROOT/'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenSDC.zip'
    archive_hash=hashlib.sha256(archive_path.read_bytes()).hexdigest()
    assert archive_hash=='64b2ee1805282a7f8f5bbcd5d71b0df3a1c5f46448f424ccaceaa79f403b961c'
    with ZipFile(archive_path) as archive:
        scl=archive.read('AWAK_SDC.SCL')
    assert hashlib.sha256(scl).hexdigest()=='91fda10503122cf25004b396f5678201caae0050c59c3b026d8a744b5dd0810d'
    assert scl[:8]==b'SINCLAIR' and scl[8]==28
    assert int.from_bytes(scl[-4:],'little')==sum(scl[:-4])
    header=scl[9:23]
    assert header[:9]==b'_awaken_B'
    assert int.from_bytes(header[9:11],'little')==int.from_bytes(header[11:13],'little')==119
    allocation_start=9+14*scl[8]
    allocation_length=header[13]*256
    assert allocation_length==len(sources[3])==11520
    assert scl[allocation_start:allocation_start+allocation_length]==sources[3]
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
    entry=next(row for row in manifest['entries'] if row['slot']==3)
    assert disk[entry['offset']:entry['offset']+allocation_length]==sources[3]
    path=ROOT/'Source/Resources/03_AWAKEN/FirstSectorBufferTail.bin'
    tail=path.read_bytes()
    assert len(tail)==112 and tail==sources[3][0x90:0x100]
    assert tail==scl[allocation_start+0x90:allocation_start+0x100]
    return dict(archive=archive_path.relative_to(ROOT).as_posix(),archive_sha256=archive_hash,
        member='AWAK_SDC.SCL',member_sha256=hashlib.sha256(scl).hexdigest(),
        SCL_entry=0,published_file_key='_awaken_B',logical_bytes=119,
        physical_file_bytes_matched=allocation_length,physical_file_start=allocation_start,
        file_range=[0x90,0x100],SCL_range=[allocation_start+0x90,allocation_start+0x100],
        resource_path=path.relative_to(ROOT).as_posix(),resource_sha256=hashlib.sha256(tail).hexdigest(),
        published_copy_provenance_established=True,
        initial_buffer_contents_origin_proved=False,individual_byte_purpose_proved=False,
        later_game_consumers_excluded=False,assembly_executed=False)


def main():
    reports=ROOT/'Tools/Disasm/Reports';raw=(reports/'SourceMap.json').read_bytes();sm=json.loads(raw);groups=[]
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert len(disk) == manifest['size'] and hashlib.sha256(disk).hexdigest() == manifest['sha256']
    sectors_per_track = manifest['sectors_per_track']
    sector_size = manifest['sector_size']
    allocations = {}
    for entry in manifest['entries']:
        slot = entry['slot']
        header = disk[16 * slot:16 * (slot + 1)]
        offset = (header[15] * sectors_per_track + header[14]) * sector_size
        length = header[13] * sector_size
        assert header[14] < sectors_per_track and (offset, length) == (entry['offset'], entry['allocated_length'])
        assert slot not in allocations and 0 <= offset < offset + length <= len(disk)
        allocations[slot] = (offset, length)
    sources={e['slot']:(ROOT/(e['path']+'.sectors.bin')).read_bytes() for e in manifest['entries']}
    archive_members,archive_provenance=archive_release_membership(sources)
    model_names = model_name_provenance(sources)
    from BankScreenStrips import verify_published
    verify_published(sources,sm)
    from ClassifyControlsLegacyContextPrefix import compare_adjacent_header, verify_prefix
    verify_prefix(sources[23], sources[4])
    adjacent_control_header = compare_adjacent_header(sources[23], sources[4])
    basic_run=json.loads((reports/'AwakenBasicRunVerification.json').read_bytes())
    buffer_tail=basic_run['first_sector_tail']
    assert basic_run['passed'] and buffer_tail['file_offsets']==[0x7C,0x100]
    assert buffer_tail['overwritten_before_usr']==132 and buffer_tail['original_reads_until_usr']==0
    subscriber_words=subscriber_base_words(disk,manifest['entries'],sm)
    suffixes={TYPED_SUFFIX_PATHS.get(slot,path) for slot,start,end,path,declared in RANGES}
    definitions=(('bank_screen_strips',lambda r:r['slot'] in range(33,39) and r['kind']=='typed_data' and not r['path'].endswith(('/PartialStripCopy.asm','/ArchiveRouteCopies.asm')),
      'заголовки и растры доказаны, внекаталожный загрузчик и рисователь проверены, вход из активной игры неизвестен','Docs/BankScreenStrips.md'),
      ('bank_partial_strip_copies',lambda r:r['path'].endswith('/PartialStripCopy.asm'),
       'точные заголовки и неполные копии растров установлены, штатные потребители неизвестны','Docs/BankScreenStrips.md'),
      ('bank_archive_route_copies',lambda r:r['path'].endswith('/ArchiveRouteCopies.asm'),
       'формат маршрутов установлен по исходному архивному рисователю, чтение копий внутри BANK неизвестно','Docs/BankArchiveRouteCopies.md'),
      ('bank_strip_staging_tails',lambda r:r.get('format')=='BANK_STRIP_STAGING_TAIL',
       'исходный LDIR читает хвосты за растром, их подмена не меняет вывод, вход из активной игры неизвестен','Docs/BankStripArchiveConsumer.md'),
      ('bank_archive_tile_copies',lambda r:r.get('format')=='BANK_ARCHIVE_TILE_LAYER_COPY',
       'исходный растровый слой и его чтения подтверждены, использование копий внутри BANK не установлено','Docs/BankArchiveTileLayers.md'),
      ('scene1_pixel_planes',lambda r:r['path']=='Source/Resources/30_scene1po/PixelPairs.bin',
       'исходное ПЗУ загрузило сцену, архивный вывод и восстановление из двух расширенных страниц сверены, вход из активной игры неизвестен','Docs/Scene1PixelPairs.md'),
      ('embedded_author_notes',lambda r:r['path']=='Source/Resources/17_ACTION/EmbeddedAuthorNotes.bin',
       'установлена токенизированная редакция 3DTABS.a и её отличия от архива, причина размещения и игровой потребитель неизвестны','Docs/ActionEmbeddedNotes.md'),
      ('allocated_sector_suffixes',lambda r:r['path'] in suffixes,
       'физические границы доказаны, загрузка HELP, D3D и LANG проверена, дальнейшие обращения к суффиксам остаются открытыми','Docs/AllocatedSectorSuffixes.md'),
      ('news_and_order_records',lambda r:r['path'] in ('Source/Action/Data/NewsState.asm','Source/Action/Data/DeliveryOrders.asm'),
       'исходные блоки совпадают с описанием NEWS и ORDER, игровой доступ к отдельным полям не установлен','Docs/ActionNewsOrdersAndJumpCost.md'),
      ('station_news_transfer',lambda r:r['path'].endswith('/NewsTransfer.asm'),
       'семь копий тела NEWS в STATIONF и SAVE, перенос в ACTION доказан, отдельные потребители полей неизвестны','Docs/StationNewsTransfer.md'),
      ('station_detached_text',lambda r:r['path'] in ('Source/Station/Resources/SubscriberSystemRows.bin','Source/Station/Resources/FuelAndDeliveryLabels.bin'),
       'границы и столбцы доказаны, F066 читает второй печататель, его штатный вызов и потребитель списка абонентов неизвестны','Docs/StationDetachedText.md'),
      ('object3d_tail_packets',lambda r:r['slot']==24 and 0x2469<=r['offset']<0x2954 and r['kind']=='typed_data',
       'семь пакетов разобраны по физическому формату, авторские имена подтверждены совпадением OBJECT3D и таблицы указателей, штатные игровые потребители не установлены','Docs/ActionModelTail.md'),
      ('object3d_tail_pointer_pairs',lambda r:r['path']=='Source/Action/Data/TailModelPointers.asm',
       'четырнадцать слов указывают на семь дополнительных пакетов, игровой потребитель неизвестен','Docs/ActionModelTail.md'),
      ('preview_root_samples',lambda r:r['path']=='Source/D3D/Data/PreviewRootSamples.asm',
       'числовая форма и исходные отличия проверены, штатный потребитель неизвестен','Docs/PreviewRootSamples.md'),
      ('action_extra_polygon_pairs',lambda r:r['path'].startswith('Source/Action/Data/PolygonExtraMasks/') or
       r.get('format')=='POLYGON_LITERAL_OR_OPERAND',
       'чтения AND и OR подтверждены для принудительных индексов 5..7, их штатный выбор не установлен','Docs/ActionPolygonExtraMaskPairs.md'),
      ('bd2_mask_pixel_tail',lambda r:r['path']=='Source/Resources/42_BD2/UnindexedMaskPixelPairs.bin',
       'проверены исходные пары маски и пикселей, геометрия и игровой потребитель не установлены','Docs/FighterAssets.md'),
      ('action_transferred_context',lambda r:r['path'] in ('Source/Action/Data/ContextMapAndOptions.asm',
        'Source/Action/Resources/InitialTransferredContextTail.bin','Source/Action/Data/ContextControlPairs.asm'),
       'установлено назначение переноса состояния, отдельные потребители ACTION ещё требуют подтверждения','Docs/ActionContextTail.md'),
      ('action_transferred_player_fields',lambda r:r['path'] in ('Source/Action/Data/PlayerIndices.asm',
        'Source/Action/Data/PlayerMoney.asm'),
       'установлены поля станции и их перенос, самостоятельные потребители ACTION неизвестны','Docs/ActionTransferredPlayerFields.md'),
      ('station_save_transfer_trailers',lambda r:r.get('format')=='INITIAL_STATION_SAVE_TRANSFER_TRAILER',
       'подтверждены сохранение и границы двух переносов, значение отдельных байтов остаётся открытым','Docs/SavedStateLayout.md'),
      ('station_order_compatible_slots',lambda r:r['path'].endswith('/OrderCompatibleSlots.asm'),
       'три записи совпадают с ORDER после переноса, потребитель и отдельные поля неизвестны','Docs/StationOrderCompatibleSlots.md'),
      ('control_legacy_context_prefix',lambda r:r.get('format')=='CONTROL_LEGACY_CONTEXT_PREFIX',
       'совпадают физические байты двух частей префикса STATIONF, потребитель CONTROL и его рабочая разметка неизвестны','Docs/ControlsTemporaryModule.md'),
      ('control_archived_reset_context_tail',lambda r:r.get('format')=='CONTROL_LEGACY_RESET_CONTEXT_TAIL',
       '109 байтов совпадают с шаблоном NDATA архивного CONTROL, читатель в Awakenv02 не установлен','Docs/ControlsTemporaryModule.md'),
      ('control_archived_reset_revised_header',lambda r:r.get('format')=='CONTROL_LEGACY_RESET_REVISED_HEADER',
       'восемь байтов лежат в изменённом заголовке NDATA, назначение полей и потребитель Awakenv02 не установлены','Docs/ControlsTemporaryModule.md'),
      ('voxel_teleport_resource_tail',lambda r:r.get('format')=='VOXEL_TELEPORT_RESOURCE_TAIL',
       'исходный хвост HIPERJMP.van, два полных цикла эффектов его не читают, другие обращения не исключены','Docs/VoxelPhysicalResources.md'),
      ('d3d_authored_reserves',lambda r:r.get('format')=='D3D_AUTHORED_RESERVE',
       'авторские резервы рабочих страниц и записей объектов, обращения за пределами проверенных кадров открыты','Docs/PreviewRenderWorkspace.md'),
      ('object3d_authored_target_tail',lambda r:r.get('format')=='OBJECT3D_AUTHORED_TARGET_TAIL',
       'хвост исходного TARGET после двух ограничителей, отдельное чтение не установлено','Docs/ActionModelPackets.md'),
      ('control0_authored_dot_buffer_tail',lambda r:r.get('format')=='CONTROL0_AUTHORED_DOT_BUFFER_TAIL',
       'часть исходного DOTB после 35 известных пар, отдельное чтение не установлено','Docs/ControlsBufferPoints.md'),
      ('control0_authored_star_workspace',lambda r:r.get('format') in ('CONTROL0_AUTHORED_TXTR_PAIR','CONTROL0_AUTHORED_SMALL_MASK_TAIL'),
       'TXTR и резерв LA8FA объявлены в STARHSUN, обращения к двум парам и хвосту при штатных радиусах не установлены','Docs/ControlsSmallMasks.md'),
      ('action_authored_object_buffer_tail',lambda r:r.get('format')=='ACTION_AUTHORED_OBJECT_BUFFER_TAIL',
       'хвост OBJBUF с исходной границей из 3DTABS, условные обращения по нечётным индексам проверены отдельно','Docs/ActionObjectStreamStorage.md'),
      ('action_authored_render_page_tails',lambda r:r.get('format')=='ACTION_AUTHORED_RENDER_PAGE_TAIL',
       'исходные резервы L9C и L9D за доказанными записями, чтения за штатными пределами не установлены','Docs/ActionInitialStorage.md'),
      ('action_authored_eye_state',lambda r:r['path']=='Source/Action/Data/ArchivedEyeState.asm',
       'ширина и адреса EYE и STP совпадают с исходным 3DTABS, потребители не установлены','Docs/ActionInputContextData.md'),
      ('action_authored_spawn_chances',lambda r:r['path']=='Source/Action/Data/ArchivedSpawnChances.asm',
       'хвост PLANDICTAT и поля WERPO доказаны по исходному 3DTABS, потребители не установлены','Docs/ActionQueueParameterPhysicalData.md'),
      ('lang_authored_assignment_buffer_tail',lambda r:r.get('format')=='LANG_AUTHORED_ASSIGNMENT_BUFFER_TAIL',
       'хвост ARGD, чтения и записи доказаны при вложении от семи уровней, штатный путь с такой глубиной не установлен','Docs/ExpressionStack.md'),
      ('station_authored_job_list',lambda r:r['path']=='Source/Station/Data/ArchivedJobList.asm',
       'десять записей JLIST с полями из DATA_M и BLOCK2, отдельный потребитель в Awakenv02 не установлен','Docs/StationArchivedJobs.md'),
      ('station_authored_market_tables',lambda r:r['path'] in ('Source/Station/Data/MarketCategories.asm','Source/Station/Data/MarketRules.asm'),
       'исходные категории и правила совпадают с DATA_M, генератор пропускает три последние категории и отдельный нулевой байт','Docs/MarketGeneration.md'),
      ('detached_basic_number',lambda r:r['path']=='Source/Basic/Data/DetachedSectorNumber.asm',
       'равенство печатного и двоичного целого доказано, исходная команда и потребитель неизвестны','Docs/BasicProgram.md'),
      ('object_stream_extended_tail',lambda r:r.get('format')=='INITIAL_OBJECT_STREAM_EXTENDED_TAIL',
       'запись и чтение хвоста подтверждены с дополнительным пакетом E859, штатный путь его выбора не установлен','Docs/ActionObjectStreamStorage.md'),
      ('detached_spawn_model_pairs',lambda r:r['path']=='Source/Action/Data/DetachedSpawnModelChoices.asm',
       'запись полей подтверждена при подстановке указателя, выбор строки из активной игры не установлен','Docs/ActionSpawnPhysicalRows.md'),
      ('station_script_fields',lambda r:r['path']=='Source/Station/Data/ScriptFields.asm',
       'проверены байтовые режимы и поиск разделителей, игровые значения записей остаются открытыми','Docs/StationScriptFields.md'),
      ('detached_basic_line_suffix',lambda r:r['path']=='Source/Basic/Data/DetachedLineSuffix.asm',
       'токен LINE и цифры 20 подтверждены, начало команды и назначение соседнего байта неизвестны','Docs/BasicProgram.md'),
      ('basic_first_sector_buffer_tail',lambda r:r.get('format')=='BASIC_FIRST_SECTOR_BUFFER_TAIL',
       'при RUN хвост записан в буфер и вытеснен до входа USR, происхождение исходных байтов неизвестно','Docs/BasicProgram.md'),
      ('station_conditional_rebuild_shift_tail',lambda r:r.get('format')=='INITIAL_STATION_CONDITIONAL_REBUILD_SHIFT_TAIL',
       'физические обращения установлены для списка из 47..63 исходных указателей с повторами, штатная достижимость неизвестна','Docs/RebuildInterface.md'),
      ('action_noise_irq_aliases',lambda r:r.get('format')=='INITIAL_ACTION_NOISE_IRQ_ALIAS',
       'ROM читает и пишет эти байты банка 0 при смещённом IY, подтверждение всех сочетаний в нативной игре отсутствует','Docs/ActionNoiseExit.md'),
      ('action_archived_body_and_speed',lambda r:r.get('format') in ('ACTION_LEGACY_BODY_INDEX_LOAD','ACTION_ARCHIVED_SKIMMER_SPEED'),
       'подтверждены остаток архивного LD A,E и второй байт пары SPEED, штатное исполнение и потребитель текущего поля неизвестны','Docs/ActionArchivedBodyContext.md'),
      ('action_archived_player_panel',lambda r:r['path'] in ('Source/Action/Data/PlayerPanelWord.asm','Source/Action/Data/PlayerPanelType.asm'),
       'байты подтверждены объявлением PLAYER, читатели TypeCode в цепочке ракетного попадания установлены, слово после ACTION и два соседних байта остаются открытыми','Docs/ActionPanelPhysicalData.md'),
      ('intro_stack_sample_bytes',lambda r:r['path'] in ('Source/Intro/Data/StackSampleBefore.asm','Source/Intro/Data/StackSampleAfter.asm'),
       'физическая выборка и перезапись копии подтверждены, исходное назначение соседних нулей неизвестно','Docs/IntroStationTransition.md'),
      ('station_legacy_mission_return_pair',lambda r:r.get('format')=='STATION_LEGACY_MISSION_RETURN_PAIR',
       'два RET соответствуют раскладке WMISS2 перед пустым наведением, штатный вход в текущей версии не установлен','Docs/PassivePanelHovers.md'),
      ('station_conditional_popup_shift_tail',lambda r:r.get('format')=='INITIAL_STATION_CONDITIONAL_POPUP_SHIFT_TAIL',
       'чтение подтверждено при удалении последнего из 64 исходных указателей с повторами, штатная достижимость неизвестна','Docs/PopupItems.md'),
      ('station_conditional_long_draw_list_tail',lambda r:r.get('format')=='INITIAL_STATION_CONDITIONAL_LONG_DRAW_LIST_TAIL',
       '22 байта условного продолжения списка, исходные команды в сохранённой трассе записали все 22 и прочитали первые 20','Docs/UnclassifiedRanges.md'),
      ('station_saved_quantity_alias_pair',lambda r:r.get('format')=='STATION_SAVED_QUANTITY_ALIAS_PAIR',
       'условные чтения второго списка и запись #9904 исходной продажей при индексе 89, самостоятельное авторское назначение открыто','Docs/SavedStateLayout.md'),
      ('action_object_table_alignment',lambda r:r.get('format')=='ACTION_OBJECT_TABLE_ALIGNMENT',
       'выравнивание подтверждено макросом ADRXX00 и тремя машинными версиями, косвенные обращения в игре остаются открытыми','Docs/ActionObjectPointers.md'))
    covered = []
    for name,predicate,limit,doc in definitions:
        rows=[r for r in sm if predicate(r)];assert rows
        physical_ranges = []
        for r in rows:
            slot, begin, length = r['slot'], r['offset'], r['length']
            allocation_offset, allocation_length = allocations[slot]
            assert r['kind'] != 'unclassified' and 0 <= begin < begin + length <= allocation_length
            start = allocation_offset + begin
            end = start + length
            data = disk[start:end]
            assert sources[slot][begin:begin + length] == data
            assert len(data)==r['length'] and hashlib.sha256(data).hexdigest()==r['sha256']
            if r['kind']=='binary_resource':assert (ROOT/r['path']).read_bytes()==data
            covered.append((start, end))
            physical_ranges.append(dict(slot=slot, file_offset=begin, disk_offset=start, bytes=length, path=r['path']))
        groups.append(dict(name=name,physical_bytes=sum(r['length'] for r in rows),ranges=len(rows),
            original_disk_ranges=physical_ranges,
            source_paths=[r['path'] for r in rows],limit=limit,document=doc,all_game_consumers_and_writers_proved=False))
        # Привязка группы к совпавшим файлам релиза без объявления её достижимой из Awaken.
        slots=sorted({r['slot'] for r in rows})
        if all(slot in archive_members for slot in slots):
            groups[-1]['published_release_membership']=dict(scl_member='MKDEMO2.SCL',
                original_slots=slots,
                files=[dict(slot=slot,published_key=archive_members[slot]['published_key'],
                    physical_sha256=archive_members[slot]['physical_sha256']) for slot in slots],
                ranges_within_matched_physical_allocations=True,
                proves_active_Awaken_entry=False,
                proves_every_consumer_or_writer=False)
        if name=='basic_first_sector_buffer_tail':
            # Привязка 112 байтов ресурса к полному наблюдаемому диапазону исходного RUN, не только к числу записей.
            assert len(rows)==1 and rows[0]['slot']==3 and rows[0]['offset']==0x90 and rows[0]['length']==112
            assert 0x7C<=rows[0]['offset'] and rows[0]['offset']+rows[0]['length']==0x100
            assert buffer_tail['reads_before_autostart']==0 and buffer_tail['writes_before_autostart']==132
            groups[-1]['bootstrap_scope']=dict(
                report='Tools/Disasm/Reports/AwakenBasicRunVerification.json',
                report_sha256=hashlib.sha256((reports/'AwakenBasicRunVerification.json').read_bytes()).hexdigest(),
                resource_file_range=[0x90,0x100],observed_file_range=buffer_tail['file_offsets'],
                original_values_read_before_overwrite=False,
                all_resource_bytes_overwritten_before_USR=True,
                USR_entry=basic_run['actual_basic_usr_entry'],
                scope='original_tokenized_RUN_through_TRDOS_and_BASIC_to_first_USR',
                later_disk_sector_reads_excluded=False,source_bytes_provenance_established=False,
                whole_game_unusedness_proved=False,native_execution=False)
            groups[-1]['published_copy_provenance']=basic_buffer_tail_release_provenance(sources,manifest)
    assert [g['physical_bytes'] for g in groups]==[89046,408,1200,528,1524,18676,3729,2558,71,42,458,1259,28,256,175,720,252,4,203,336,13,109,8,832,305,4,186,24,5,60,9,10,10,160,91,12,13,16,29,9,112,34,41,2,5,2,2,2,22,14,67]
    unclassified = [row for row in sm if row['kind'] == 'unclassified']
    all_ranges = covered.copy()
    for row in unclassified:
        allocation_offset, allocation_length = allocations[row['slot']]
        begin, length = row['offset'], row['length']
        assert 0 <= begin < begin + length <= allocation_length
        start = allocation_offset + begin
        all_ranges.append((start, start + length))
    all_ranges.sort()
    assert all(previous_end <= start for (_, previous_end), (start, _) in zip(all_ranges, all_ranges[1:]))
    result=dict(passed=True,method='explicit_separation_of_format_proof_and_game_use_proof',
        source_map_sha256=hashlib.sha256(raw).hexdigest(),groups=groups,
        original_disk_sha256=manifest['sha256'], original_disjoint_ranges_checked=len(covered),
        groups_with_unproved_game_use=len(groups),
        archive_release_provenance=archive_provenance,
        classified_format_or_extent_bytes_with_unproved_game_use=sum(g['physical_bytes'] for g in groups),
        unclassified_ranges=len(unclassified),
        unclassified_bytes=sum(row['length'] for row in unclassified),
        classified_and_unclassified_ranges_physically_disjoint=True,
        adjacent_control_header=adjacent_control_header,
        model_name_provenance=model_names,
        subscriber_base_literal_matches=subscriber_words,
        complete_unknown_resource_graph_proved=False,full_semantic_analysis_complete=False,assembly_executed=False,native_execution=False)
    (reports/'ResourceSemanticLimits.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='groups'},indent=2))


if __name__=='__main__':main()
