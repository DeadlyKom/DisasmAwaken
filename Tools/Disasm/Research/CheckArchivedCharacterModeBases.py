"""Архивный T_PERS и действующие базы унарных режимов LANG.

Документация: ../../../Docs/StationScriptFields.md#архивный-t_pers-и-текущая-база-p
"""
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE, ARCHIVE_SHA256, load_sources
from CheckControlsArchivedHyperEffect import read_entry
from InspectMarketScriptCommandWrites import inspect_other_commands


ROOT = Path(__file__).resolve().parents[3]


def inspect_split_pair_links(disk, manifest):
    """Составляемые в DE/BC адреса имён и восьми спорных маркеров."""
    from InspectActionRecordByte11Accesses import constant_pair_candidates
    reports = ROOT/'Tools/Disasm/Reports'
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    functions_bytes = (reports/'Functions.json').read_bytes()
    source_map_bytes = (reports/'SourceMap.json').read_bytes()
    flow, functions, source_map = map(json.loads,(flow_bytes,functions_bytes,source_map_bytes))
    # Контрольный отчёт относится к точной используемой реализации перестановки.
    controls_bytes = (reports/'ActionRecordByte11AccessesInspection.json').read_bytes()
    controls = json.loads(controls_bytes)
    adapter = Path(__file__).parent/'InspectActionRecordByte11Accesses.py'
    assert controls['passed'] and controls['producer_sha256']==sha256(adapter.read_bytes()).hexdigest()
    assert controls['control_flow_sha256']==sha256(flow_bytes).hexdigest()
    assert len(controls['absolute_and_constant_field_address_inspection']['original_CPU_pair_controls'])==19
    for name,digest in controls['absolute_and_constant_field_address_inspection']['classifier_sha256'].items():
        assert sha256((Path(__file__).parent/name).read_bytes()).hexdigest()==digest
    # Числовой диапазон строк проверяется по текущему ресурсу, без переноса архивных индексов.
    text = next(row for row in source_map if row['path']=='Source/Station/Resources/SubscriberSystemRows.bin')
    assert (text['slot'],text['origin'],text['length'])==(4,0xE0E4,382)
    station = next(row for row in manifest['entries'] if row['slot']==4)
    start = station['offset']+text['offset']
    assert sha256(disk[start:start+382]).hexdigest()==text['sha256']
    assert disk[station['offset']+0x3983:station['offset']+0x39A3]==bytes(32)
    assert disk[station['offset']+0x39A5:station['offset']+0x39AD]==bytes([1])*8
    targets = dict(marker_keys_and_codes=set(range(0x9983,0x99A3))|set(range(0x99A5,0x99AD)),
                   p_handler_entry={0xC177},
                   character_text=set(range(0xE0E4,0xE262)))
    code = {(group['name'],row['address']):row for group in flow for row in group['instructions']}
    entries = {row['slot']:row for row in manifest['entries']}
    results, qualified = {},[]
    for name,addresses in targets.items():
        results[name] = {}
        for pair in ('DE','BC'):
            result = constant_pair_candidates(flow,functions,addresses,pair)
            results[name][pair] = result
            for hit in result['candidates']:
                prefix = hit['instruction_prefix']
                # Все найденные совпадения оказались обычными непосредственными загрузками.
                assert len(prefix)==1
                row = code[hit['region'],prefix[0]['address']]
                assert row['operation']==f"LD {pair},#{hit['value']:04X}"
                raw = bytes.fromhex(row['hex'])
                physical = entries[row['slot']]['offset']+row['offset']
                assert disk[physical:physical+len(raw)]==raw
                owner = next(item for item in functions if item['region']==hit['region']
                    and item['offset']<=row['offset']<item['end_offset'])
                target = next(item for item in source_map if item['slot']==row['slot']
                    and item.get('origin') is not None
                    and item['origin']<=hit['value']<item['origin']+item['length'])
                expected = ('Source/Controls/Data/ThreeRowGlyphs.asm' if hit['region']=='Controls'
                            else 'Source/D3D/ClipPreviewPolygon.asm')
                assert target['path']==expected and target['slot']!=4
                qualified.append(dict(region=hit['region'],PC=row['address'],pair=pair,
                    value=hit['value'],owner_source=owner['path'],target_source=target['path'],
                    original_slot=row['slot'],station_character_text_reference=False))
    assert all(not result['candidates'] for result in results['marker_keys_and_codes'].values())
    assert all(not result['candidates'] for result in results['p_handler_entry'].values())
    assert len(qualified)==7 and sum(row['region']=='Controls' for row in qualified)==6
    return dict(method='constant_DE_BC_prefixes_with_original_context_qualification',
        control_flow_sha256=sha256(flow_bytes).hexdigest(),functions_sha256=sha256(functions_bytes).hexdigest(),
        source_map_sha256=sha256(source_map_bytes).hexdigest(),results=results,
        qualified_numeric_matches=qualified,adapter_sha256=sha256(adapter.read_bytes()).hexdigest(),
        CPU_controls_report_sha256=sha256(controls_bytes).hexdigest(),CPU_controls_reexecuted_here=False,
        marker_identity_link_found=False,all_computed_or_runtime_modified_pointers_exhausted=False,
        CPU_execution=False)


def inspect_script_entry_calls(disk, manifest, current):
    """Прямые входы в начальный префикс LANG, с разделением совпавших PC."""
    flow_bytes = (ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    functions_bytes = (ROOT/'Tools/Disasm/Reports/Functions.json').read_bytes()
    flow, functions = json.loads(flow_bytes), json.loads(functions_bytes)
    entries = {row['slot']:row for row in manifest['entries']}
    code, candidates = {}, []
    checked = 0
    # Проверка всех исходных команд предшествует поиску совпадений адресов.
    for group in flow:
        code[group['name']] = {row['address']:row for row in group['instructions']}
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            position = entries[row['slot']]['offset']+row['offset']
            assert disk[position:position+len(raw)] == raw
            checked += 1
            match = re.fullmatch(r'(?:CALL|JP|JR) (?:(?:NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})',row['operation'])
            if group['name']=='Text' or not match or not 0xC000<=int(match[1],16)<=0xC00C:
                continue
            candidates.append(dict(region=group['name'],instruction=row))
    expected_station = {
        0x6F7D:(0x6F73,0x6F75,0x6396),0x704C:(0x7047,0x7049,0x6396),
        0x71FB:(0x71F6,0x71F8,0x6396),0x73C2:(0x73BD,0x73BF,0x6396),
        0x79F5:(0x79F0,0x79F2,0x6396),0x9A79:(0x9A6F,0x9A71,0x6396),
        0x9AAE:(0x9AA4,0x9AA6,0x6396),0xAB2A:(0xAB20,0xAB22,0x639F)}
    assert [(row['region'],row['instruction']['address']) for row in candidates] == [
        ('Station',0x6D98),*(('Station',pc) for pc in expected_station),
        ('Map',0xC008),('Action',0xDC0B),('ThreeD',0xDC0B)]
    station = code['Station']
    selectors = [station[pc] for pc in sorted(station) if 0x6396<=pc<0x63AA]
    assert [row['operation'] for row in selectors] == [
        'PUSH BC','LD C,A','LD A,(#6306)','AND #F8','OR C','POP BC',
        'PUSH BC','LD (#6306),A','LD BC,#7FFD','OUT (C),A','POP BC','RET']
    calls = []
    # Проверка каждого выбранного префикса и участка между селектором и входом LANG.
    for call,(load,select,target) in expected_station.items():
        assert station[load]['operation']=='LD A,#16'
        assert station[select]['operation']==f'CALL #{target:04X}'
        assert station[call]['operation']=='CALL #C000'
        middle = [station[pc] for pc in sorted(station) if select+3<=pc<call]
        assert [row['operation'] for row in middle] in ([],['LD A,#11','LD (#983A),A'],
            ['LD A,#0F','LD (#983A),A'],['LD A,#10','LD (#983A),A'])
        owner = [row for row in functions if row['region']=='Station'
                 and row['offset']<=station[call]['offset']<row['end_offset']]
        assert len(owner)==1
        calls.append(dict(call=station[call],page_argument=station[load],selector_call=station[select],
            intervening_instructions=middle,owner=owner[0],requested_physical_bank=6))
    assert current[:12]==bytes.fromhex('dd218fcaed731cc0af3228c0')
    # Проверка инструкции карты не назначает прочим совпадениям банковый контекст по одному адресу.
    assert station[0x6D98]['operation']=='CALL #C000'
    assert code['Map'][0xC008]['operation']=='JR NZ,#C00C'
    assert checked==50959
    return dict(control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(),original_instructions_checked=checked,
        initial_Text_prefix_hex=current[:12].hex(),initial_script_IX=0xCA8F,
        inspected_target_interval=[0xC000,0xC00C],direct_numeric_candidates=candidates,
        station_LANG_calls=calls,page_selector_instructions=selectors,
        all_eight_page_argument_values=0x16,all_eight_entries_select_same_original_script=True,
        original_LANG_in_bank_6_unlocked_paging_intact_selectors_and_normal_return_required=True,
        IRQ_NMI_or_external_paging_between_selection_and_call_excluded=True,
        non_LANG_numeric_candidates_not_assumed_to_be_Text_entries=True,
        all_middle_entries_indirect_transfers_and_modified_operands_exhausted=False,
        CPU_execution=False)


def inspect_p_handler_words(disk, manifest):
    """Физические совпадения слова C177 и исходные операнды команд."""
    reports = ROOT/'Tools/Disasm/Reports'
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    explicit = [dict(region=group['name'],instruction=row) for group in flow for row in group['instructions']
                if re.search(r'#C177(?![0-9A-F])',row['operation'])]
    assert not explicit
    from CheckMapCharacterTextIdentity import constant_HL_candidates
    functions_bytes = (reports/'Functions.json').read_bytes()
    prefixes = constant_HL_candidates(flow,json.loads(functions_bytes),{0xC177})
    assert not prefixes['candidates'] and prefixes['supported_instruction_positions']==16588
    positions, start = [], 0
    # Поиск охватывает весь TRD, включая свободные области, удалённые записи и хвосты секторов.
    while (position:=disk.find(bytes.fromhex('77c1'),start))>=0:
        positions.append(position)
        start = position+1
    assert positions == [0xA492,0xB092,0x1F856,0x2A762]
    entries = {row['slot']:row for row in manifest['entries']}
    assert entries[0]['deleted'] and entries[0]['offset']==0x1000
    assert all(entries[0]['offset']<=pc<entries[0]['offset']+entries[0]['allocated_length'] for pc in positions[:2])
    # Проверка двух архивных hr21 по собственным размерам, не по размеру выделенных секторов.
    from CheckDeletedArticleLoader import decode_hr21
    archive_matches = []
    for position, stream_start, sectors, packed_member in (
            (0xA492,0x9D00,12,True),(0xB092,0xA900,8,False)):
        raw = disk[stream_start:stream_start+sectors*256]
        assert raw[:4]==b'hr21'
        packed_end = stream_start+8+int.from_bytes(raw[6:8],'little')
        assert (stream_start+14<=position and position+2<=packed_end)==packed_member
        decoded_path = f'Tools/Disasm/Extracted/Deleted/00_Article_{stream_start:05X}.unpacked.bin'
        decoded = decode_hr21(raw)
        assert decoded == (ROOT/decoded_path).read_bytes()
        archive_matches.append(dict(disk_offset=position,deleted_slot=0,
            file_offset=position-entries[0]['offset'],archive_stream_start=stream_start,
            packed_end_exclusive=packed_end,allocated_end_exclusive=stream_start+sectors*256,
            membership='hr21_packed_input' if packed_member else 'allocated_sector_suffix_after_hr21',
            decoded_path=decoded_path,decoded_sha256=sha256(decoded).hexdigest(),
            decoded_bytes=len(decoded),qualified_as_current_LANG_pointer=False))
    # Проверка единственного исходного поля Handler и соответствующего ему символа p.
    binding = entries[5]['offset']+0xA55
    assert binding==0x1F855 and disk[binding:binding+3]==bytes.fromhex('7077c1')
    # Проверка положения совпадения экрана внутри HR-потока, а не его заголовка или хвоста.
    screens_bytes = (reports/'Screens.json').read_bytes()
    screen = next(row for row in json.loads(screens_bytes) if row['slot']==9 and row['index']==3)
    assert screen['offset']==0x2300 and screen['packed_size']==0xBF0
    screen_start = entries[9]['offset']+screen['offset']
    assert screen_start+12<=0x2A762 and 0x2A764<=screen_start+screen['packed_size']
    raw = disk[screen_start:screen_start+screen['packed_size']]
    assert raw[:6]==bytes.fromhex('4852001bf00b')
    from PackedResourceCodec import decode
    decoded = decode(raw,disk[screen_start+len(raw):screen_start+len(raw)+2])['data']
    decoded_screens_bytes = (reports/'DecodedScreens.json').read_bytes()
    screen_identity = next(row for row in json.loads(decoded_screens_bytes) if row['slot']==9 and row['index']==3)
    assert sha256(decoded).hexdigest()==screen_identity['sha256']
    return dict(control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(),constant_HL_prefixes=prefixes,
        prefix_classifier_sha256=sha256((Path(__file__).parent/'CheckMapCharacterTextIdentity.py').read_bytes()).hexdigest(),
        screens_registry_sha256=sha256(screens_bytes).hexdigest(),
        decoded_screens_registry_sha256=sha256(decoded_screens_bytes).hexdigest(),
        explicit_original_machine_operands_C177=explicit,whole_TRD_word_matches=positions,
        archived_matches=archive_matches,
        actual_p_binding=dict(disk_offset=binding,slot=5,file_offset=0xA55,
            bytes_hex='7077c1',symbol='p',handler=0xC177,
            source='Source/Text/Data/TokenBindings.asm'),
        packed_screen_match=dict(disk_offset=0x2A762,slot=9,screen_index=3,
            screen_file_offset=screen['offset'],within_screen_offset=0x2A762-screen_start,
            source=screen['path'],packed_sha256=sha256(raw).hexdigest(),
            unpacked_sha256=sha256(decoded).hexdigest(),membership='HR_packed_input',
            qualified_as_current_LANG_pointer=False),
        decoder_sha256={name:sha256((Path(__file__).parent/name).read_bytes()).hexdigest()
                       for name in ('CheckDeletedArticleLoader.py','PackedResourceCodec.py')},
        split_computed_relocated_modified_or_other_decoded_words_exhausted=False,
        current_character_entities_established=False,CPU_execution=False)


def check():
    sources, _, _ = load_sources()
    source = next(row for row in sources if row['member'] == 'awk6.trd' and row['slot'] == 48)
    lines = source['content'].split(b'\r')
    label = lines.index(b'T_PERS')
    # Проверка подписи и тела архивного обработчика отдельно от байтов машинного файла.
    assert lines[label + 1].decode('cp866') == 'ВКЛ. ПЕРСОНАЖЕЙ'
    assert lines[label + 2:label + 9] == [
        b'\x06\x8c\x054 TAKENUM', b'\x06\x8c\x05 \x06\x83\x03\x8b,t_PERS-1',
        b'$P31', b'\x06\x8c\x05%\x06\x82\x03\x8c,\x05\x8b', b'\x06\x8c\x05\xa9',
        b'\x06\x8c\x05 \x06\x83\x03\x7d,\x05\x7e', b'\x06\x8c\x05$']
    binding_line = b'\x06\x8c\x05g"p":\x05hT_PERS'
    assert lines.count(binding_line) == 1
    assert sha256(ARCHIVE.read_bytes()).hexdigest() == ARCHIVE_SHA256
    with ZipFile(ARCHIVE) as archive:
        origin, archived, _ = read_entry(archive.read('awk6.trd'), b'LANG    C')
    assert origin == 0xC000 and len(archived) == 4204
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 5)
    current = disk[entry['offset']:entry['offset'] + entry['length']]
    assert len(current) == 3864
    profiles = []
    # Сверка всех четырёх обёрток, разрешены только исходные двухбайтовые базы LD DE,nn.
    for address, end, old_base, new_base in (
            (0xC177, 0xC181, 0x9AE5, 0x9A1D),
            (0xC181, 0xC189, 0x9B17, 0x9A1E),
            (0xC189, 0xC191, 0x9B2B, 0x9A32),
            (0xC191, 0xC199, 0x9B3A, 0x9A41)):
        start, stop = address - 0xC000, end - 0xC000
        old, new = archived[start:stop], current[start:stop]
        assert old[:4] == new[:4] == bytes.fromhex('CDEAC611')
        assert int.from_bytes(old[4:6], 'little') == old_base
        assert int.from_bytes(new[4:6], 'little') == new_base
        assert old[6:] == new[6:]
        assert new[6:] == (bytes.fromhex('190877C9') if address == 0xC177 else
                           bytes((0x18, (0xC17D - end) & 255)))
        profiles.append(dict(entry=address, end_exclusive=end, archived_base=old_base,
                             current_base=new_base, archived_hex=old.hex(), current_hex=new.hex(),
                             unchanged_bytes=len(old) - 2))
    assert archived[0xA55:0xA58] == current[0xA55:0xA58] == bytes.fromhex('7077C1')
    # Сверка трёх связанных тел, изменяемые слова перечислены явно, остальные машинные байты обязаны совпасть.
    selector_profiles = []
    for start, end, words in (
            (0xC10E, 0xC177, ((0xC116, 0xD06C, 0xCF18),
                              (0xC12F, 0x9AE4, 0x9A1C), (0xC145, 0x9AE5, 0x9A1D),
                              (0xC169, 0x9AE4, 0x9A1C), (0xC16D, 0x9AE4, 0x9A1C))),
            (0xC355, 0xC362, ((0xC35A, 0x9AE4, 0x9A1C), (0xC35E, 0x9AE4, 0x9A1C))),
            (0xC849, 0xC86F, ((0xC851, 0x9B42, 0x9A49),))):
        old = archived[start - origin:end - origin]
        new = current[start - origin:end - origin]
        allowed = set()
        for address, old_value, new_value in words:
            offset = address - start
            assert old[offset:offset + 2] == old_value.to_bytes(2, 'little')
            assert new[offset:offset + 2] == new_value.to_bytes(2, 'little')
            allowed.update((offset, offset + 1))
        assert all(old[i] == new[i] for i in range(len(old)) if i not in allowed)
        selector_profiles.append(dict(entry=start, end_exclusive=end,
                                      archived_hex=old.hex(), current_hex=new.hex(),
                                      address_word_changes=[dict(operand=pc, archived_value=a, current_value=b)
                                                            for pc, a, b in words],
                                      unchanged_bytes_outside_address_words=len(old) - len(allowed)))
    assert 0xD06C == origin + len(archived) and 0xCF18 == origin + len(current)
    references = []
    for number, raw in enumerate(lines, 1):
        if b'(PERSONAJ)' in raw or b'(SCENA' in raw:
            references.append(dict(line=number, bytes_hex=raw.hex()))
    assert [row['line'] for row in references] == [317, 330, 355, 356, 666, 667]
    # Проверка выбора унарного p в неизменённом исходном сценарии, наличие обработчика само по себе недостаточно.
    source_map_bytes = (ROOT / 'Tools/Disasm/Reports/SourceMap.json').read_bytes()
    script_span = next(row for row in json.loads(source_map_bytes)
                       if row['path'] == 'Source/Text/Data/MarketScript.asm')
    assert (script_span['slot'], script_span['origin'], script_span['length']) == (5, 0xCA8F, 1161)
    assert script_span['offset'] == 0xA8F
    script = current[script_span['offset']:script_span['offset'] + script_span['length']]
    assert len(script) == 1161 and script[-1] == 0 and 0 not in script[:-1]
    command_proof = inspect_other_commands(script, current, disk, manifest)
    assert command_proof['selected_unary_symbols'] == ['K']
    assert not any(row['symbol'] == 'p' for row in command_proof['unary_literal_candidates'])
    assert command_proof['unchanged_literal_command_stream_and_original_entry_positions_required']
    assert command_proof['after_W_handoff_execution_excluded']
    # Проверка W на локальной границе, возврат без корабля завершает вызов сценария.
    flow = json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    w_code = {row['address']:row for group in flow if group['name']=='Text'
              for row in group['instructions']}
    station_code = {row['address']:row for group in flow if group['name']=='Station'
                    for row in group['instructions']}
    assert [w_code[pc]['operation'] for pc in (0xC103,0xC105,0xC108)]==[
        'LD A,#FF','LD (#9AB7),A','JP #7E5A']
    assert [station_code[pc]['operation'] for pc in (0x7E5A,0x7E5D,0x7E5F,0x7E62)]==[
        'LD A,(#9849)','CP #FF','JP NZ,#7E63','RET']
    active_p = dict(script_origin=script_span['origin'], script_length=len(script),
                    script_bytes_sha256=sha256(script).hexdigest(),
                    source_map_sha256=sha256(source_map_bytes).hexdigest(),
                    unary_p_literal_candidates=[],
                    literal_p_dispatch_from_original_MarketScript_excluded=True,
                    command_path_proof=command_proof,
                    W_local_exit=dict(Text_PCs=[0xC103,0xC105,0xC108],
                        Station_PCs=[0x7E5A,0x7E5D,0x7E5F,0x7E62],
                        no_ship_RET_uses_restored_script_caller_frame=True,
                        no_ship_branch_has_no_NextCommand_resume=True,
                        ordinary_dispatch_preserved_SavedSP_and_call_frame_required=True,
                        selected_ship_branch_loader_and_later_game_still_excluded=True),
                    direct_entry_other_streams_and_whole_game_excluded=False,
                    current_character_or_ABONS_slot_identity_proved=False)
    current_entries = inspect_script_entry_calls(disk,manifest,current)
    handler_words = inspect_p_handler_words(disk,manifest)
    split_pairs = inspect_split_pair_links(disk,manifest)
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  original_disk_sha256=manifest['sha256'], author_archive_sha256=ARCHIVE_SHA256,
                  archived_source='awk6.trd:LANG.a', archived_source_sha256=sha256(source['content']).hexdigest(),
                  archived_T_PERS_lines=[dict(line=i + 1, bytes_hex=lines[i].hex())
                                         for i in range(label, label + 9)],
                  archived_binding_line=lines.index(binding_line) + 1,
                  archived_binding_line_hex=binding_line.hex(),
                  archived_machine_sha256=sha256(archived).hexdigest(),
                  current_machine_sha256=sha256(current).hexdigest(), profiles=profiles,
                  selector_profiles=selector_profiles,
                  archived_PERSONAJ_and_SCENA_references=references,
                  archived_PERSONAJ_address=0x9AE4, archived_SCENA_address=0x9AE5,
                  current_GroupCount_address=0x9A1C, current_RecordCount_address=0x9A1D,
                  archived_text_search_start=0xD06C, current_text_search_start=0xCF18,
                  both_text_search_starts_equal_respective_logical_LANG_end=True,
                  current_allocated_suffix_bytes=entry['allocated_length'] - entry['length'],
                  current_allocated_suffix_not_assumed_empty_or_dialogue=True,
                  p_binding=dict(address=0xCA55, symbol=0x70, handler=0xC177, unchanged=True),
                  first_two_archived_bases_distance=50, first_two_current_bases_distance=1,
                  current_physical_array_length_inferred_from_distance=False,
                  current_character_or_ABONS_slot_identity_proved=False,
                  current_ABONS_base=0x99A3, current_p_write_base=0x9A1D,
                  current_p_base_is_not_ABONS=True,
                  original_MarketScript_p_dispatch=active_p,
                  current_initial_script_entry_calls=current_entries,
                  current_p_handler_literal_words=handler_words,
                  split_DE_BC_marker_and_character_text_links=split_pairs,
                  CPU_execution=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ArchivedCharacterModeBasesVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, wrappers=4, unchanged_instruction_bytes=26,
                          old_p_base=0x9AE5, current_p_base=0x9A1D,
                          current_character_identity_proved=False)))
    return result


if __name__ == '__main__':
    check()
