"""Историческая связь индекса ABONS, строки NABONS и ключа PSTARS.

Документация: ../../../Docs/AuxiliaryMapPoints.md#историческая-связь-индекса-и-имени
"""
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE, ARCHIVE_SHA256, load_sources
from CheckControlsAuthorDemoHyperJump import unpack
from CheckMissionOfferArchivePresence import find_all, iter_packed_streams
from skoolkit.simulator import Simulator
from skoolkit.simutils import A, D, E, H, L, PC, SP, get_registers

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
DEMO_SUBSCRIBER_CODES = bytes.fromhex('02010103010102030201010101010101ff')
SUBSCRIBER_CODE_PATTERN = re.compile(
    rb'(?=(.[\x00\x01]{2}\x03[\x00\x01]{2}\x02\x03\x02[\x00\x01]{7}[\x00\x80-\xff]))', re.S)


def subscriber_text_matches(data, queries, lowercase):
    normalized = data.translate(lowercase)
    hits = []
    for index, surname, system in queries:
        for offset in find_all(normalized, surname):
            name_end = offset + len(surname)
            system_offset = normalized.find(system, name_end, name_end + 32)
            hits.append(dict(row=index, surname_offset=offset,
                             system_offset=system_offset if system_offset >= 0 else None,
                             separator_hex=data[name_end:system_offset].hex() if system_offset >= 0 else None))
    return sorted(hits, key=lambda hit: hit['surname_offset'])


def inspect_current_control_replacement(disk):
    descriptor = disk[23 * 16:24 * 16]
    origin = int.from_bytes(descriptor[9:11], 'little')
    start = (16 * descriptor[15] + descriptor[14]) * 256
    assert descriptor[:9] == b'CONTROL C' and origin == 0xDADE
    control = disk[start:start + int.from_bytes(descriptor[11:13], 'little')]

    # Старое относительное смещение C6 отсчитывается от начала родственного NDATA.
    current_ndata = 0xDC19
    first = current_ndata + 0xC6
    key, preparation = 0xDCDA, 0xDCE3
    assert first == 0xDCDF and preparation - first == 4
    assert control[key - origin:preparation - origin] == b'STATIONFC'
    prefix = bytes.fromhex('210058 110158 01FF02 75 EDB0 31')
    assert control[preparation - origin:first - origin + len(DEMO_SUBSCRIBER_CODES)] == prefix
    # Первая стадия переносит как ключ, так и этот префикс, но запускает вход по 4000.
    relocation = bytes.fromhex('21A9DC 110040 010001 EDB0 C30040')
    assert control[0xDC9B - origin:0xDCA9 - origin] == relocation
    return dict(slot=23, origin=origin, disk_offset=start + first - origin,
                current_range=[first, first + len(DEMO_SUBSCRIBER_CODES) - 1],
                key_suffix=control[first - origin:preparation - origin].decode('ascii'),
                preparation_prefix_hex=prefix.hex(),
                relocation_entry=0xDC9B, relocated_range=[0x4036, 0x4046],
                relocation_target=0x4000, archived_abons_vector_at_offset=False)


def inspect_machine_signatures(original, associations):
    # В BNABO сохраняем форму выбора ключа, оба адреса могут отличаться.
    selector_pattern = re.compile(
        rb'\x11(..)\xED\x52\x29\x29\x11(..)\x19\x5E\x23\x56\x23\x7E\x23\x66\x6F',
        re.S)
    # В WABON сохраняем начало счётчика, порядок чтения, перенос индекса в A и вызов.
    # Коды двух условных переходов и их операнды здесь намеренно не фиксируются.
    renderer_pattern = re.compile(
        rb'\x11(..)\x0E\xFF\x0C\x1A\x13[\xA7\xB7].{2,6}\x79\x21(..)\xCD(..)',
        re.S)
    demo_renderer_pattern = re.compile(
        rb'\x11(..)\x06\x00\xD9\x0E\xFF\xD9\x1A\x13\x04\xA7\xFA..'
        rb'\x28.\x3D\x28.\xC5\x21(..)\x3E\x23\x0E\xFF\xED\xB1\x10.\xD5\xCD(..)',
        re.S)
    demo_selector_pattern = re.compile(
        rb'\x32(..)\xDA(..)\x3C\x47\x11(..)\x13\x1A\xA7\x28.'
        rb'\x3D\x28.\x10.\x3C\xFE\x02\x20.\x21(..)\xCD(..)', re.S)
    demo_menu_pattern = re.compile(
        rb'\x21(..)\xCD(..)\x01\x03\x06\x11(..)\xCD(..)\x32(..)\xDA(..)'
        rb'\xA7\xCA(..)\x3D\xCA(..)', re.S)
    demo_mail_pattern = re.compile(
        rb'\x3A(..)\xA7\xFA(..)\x3A(..)\x3C\x5F\x21(..)\x01\x00\x00\x3E\x40'
        rb'\xED\xB1\x1D\x20.\xCD(..)', re.S)
    demo_news_pattern = re.compile(
        rb'\x3A(..)\x21(..)\x01\x00\x00\x3E\x40\xED\xB1\x1D\x20.\xCD(..)'
        rb'\xCD(..)\xCD(..)\x20.\xC3(..)', re.S)
    # Младший бит H переносится в A, адрес базы оставляем свободным.
    # Последовательность может быть концом более длинного масштабирования, поэтому сохраняем число сдвигов.
    photo_stride_pattern = re.compile(rb'\xAF((?:\xCB\x3C\x1F)+)\x6F\x11(..)\x19', re.S)

    def scan(data):
        hits = {}
        for name, pattern in (('key_selector', selector_pattern), ('name_renderer', renderer_pattern),
                              ('demo_name_renderer', demo_renderer_pattern),
                              ('demo_name_selector', demo_selector_pattern),
                              ('demo_menu', demo_menu_pattern), ('demo_mail', demo_mail_pattern),
                              ('demo_news', demo_news_pattern)):
            hits[name] = [dict(offset=match.start(), raw=match[0].hex(),
                               words=[int.from_bytes(word, 'little') for word in match.groups()])
                          for match in pattern.finditer(data)]
        hits['photo_stride'] = [dict(offset=match.start(),raw=match[0].hex(),
            shifts=len(match[1])//3,base=int.from_bytes(match[2],'little'),
            next_bytes=data[match.end():match.end()+6].hex())
            for match in photo_stride_pattern.finditer(data)]
        hits['subscriber_codes'] = [dict(offset=match.start(), raw=match[1].hex(),
                                        following=data[match.start() + 17:match.start() + 30].hex())
                                    for match in SUBSCRIBER_CODE_PATTERN.finditer(data)]
        return hits

    # Положительные контроли проверяют, что свободные адреса не требуют нынешних баз.
    selector = bytes.fromhex('11 41 9A ED 52 29 29 11 79 99 19 5E 23 56 23 7E 23 66 6F')
    renderer = bytes.fromhex('11 41 9A 0E FF 0C 1A 13 B7 F2 00 80 28 00 79 21 FC E0 CD 00 85')
    assert scan(selector)['key_selector'][0]['words'] == [0x9A41, 0x9979]
    assert scan(renderer)['name_renderer'][0]['words'] == [0x9A41, 0xE0FC, 0x8500]
    photograph_tail = bytes.fromhex('AF CB3C 1F 6F 11 00E7 19')
    assert scan(photograph_tail)['photo_stride'] == [dict(offset=0,raw=photograph_tail.hex(),
        shifts=1,base=0xE700,next_bytes='')]
    assert not scan(photograph_tail[1:])['photo_stride']
    changed_codes = bytearray(DEMO_SUBSCRIBER_CODES)
    changed_codes[0], changed_codes[1], changed_codes[-1] = 0, 0, 0x80
    assert scan(changed_codes)['subscriber_codes'] == [dict(offset=0, raw=changed_codes.hex(), following='')]
    changed_codes[3] = 1
    assert not scan(changed_codes)['subscriber_codes']
    chars = bytes(range(256)).decode('cp866')
    lowercase = chars.lower().encode('cp866')
    queries = [(row['archived_NABONS_text_row'],
                row['archived_name'].split()[-1].rstrip('\x60').lower().encode('cp866'),
                row['archived_system'].lower().encode('cp866')) for row in associations]
    assert len(queries) == 16 and len({surname for _, surname, _ in queries}) == 16
    _, surname, system = queries[2]
    example = surname.decode('cp866').upper().encode('cp866') + b'\x02' + system
    assert subscriber_text_matches(example, queries, lowercase) == [
        dict(row=2, surname_offset=0, system_offset=len(surname) + 1, separator_hex='02')]
    assert subscriber_text_matches(example[:-len(system)], queries, lowercase) == [
        dict(row=2, surname_offset=0, system_offset=None, separator_hex=None)]

    images = [('original.trd', original)]
    for path in sorted(ARCHIVE.parent.glob('*.zip')):
        with ZipFile(path) as archive:
            images.extend((member, archive.read(member)) for member in archive.namelist()
                          if member.lower().endswith(('.scl', '.trd')))
    rows = []
    text_copies = []
    nested_streams = []
    for member, data in images:
        streams = list(iter_packed_streams(data))
        packed = [dict(offset=offset, codec=codec, decoded_sha256=sha256(expanded).hexdigest(), matches=hits)
                  for offset, codec, expanded in streams if any((hits := scan(expanded)).values())]
        rows.append(dict(member=member, sha256=sha256(data).hexdigest(),
                         direct=scan(data), packed=packed, decoded_streams=len(streams)))
        for offset, codec, candidate in [(None, None, data), *streams]:
            hits = subscriber_text_matches(candidate, queries, lowercase)
            if hits:
                text_copies.append(dict(member=member, packed_offset=offset, codec=codec,
                                        data_sha256=sha256(candidate).hexdigest(), hits=hits))
        image_hash = sha256(data).hexdigest()
        pending = [([offset], [image_hash], candidate) for offset, _, candidate in streams]
        while pending:
            parent_offsets, ancestor_hashes, parent = pending.pop(0)
            parent_hash = sha256(parent).hexdigest()
            assert parent_hash not in ancestor_hashes
            for offset, codec, candidate in iter_packed_streams(parent):
                offsets = [*parent_offsets, offset]
                found = scan(candidate)
                navigation_hits = {name: hits for name, hits in found.items() if hits and name != 'photo_stride'}
                nested_streams.append(dict(member=member, offsets=offsets, codec=codec,
                                           decoded_bytes=len(candidate), decoded_sha256=sha256(candidate).hexdigest(),
                                           navigation_hits=navigation_hits,
                                           text_hits=subscriber_text_matches(candidate, queries, lowercase)))
                pending.append((offsets, [*ancestor_hashes, parent_hash], candidate))
    assert len(rows) == 12
    assert [(row['member'], hit['offset'], hit['words']) for row in rows
            for hit in row['direct']['key_selector']] == [
        ('original.trd', 0x16D8F, [0x99A3, 0x98B0]),
        ('AWAK_SDC.SCL', 0x4E20, [0x99A3, 0x98B0])]
    assert not any(row['direct']['name_renderer'] or row['direct']['demo_name_renderer']
                   or row['direct']['demo_name_selector'] for row in rows)
    assert [(row['member'], stream['offset'], hit['offset'], hit['words'])
            for row in rows for stream in row['packed'] for hit in stream['matches']['demo_name_renderer']] == [
                ('AWAKEN_D.SCL', 0x1C836, 0x334B, [0xBB15, 0xD309, 0xB58E])]
    assert [(row['member'], stream['offset'], hit['offset'], hit['words'])
            for row in rows for stream in row['packed'] for hit in stream['matches']['demo_name_selector']] == [
                ('AWAKEN_D.SCL', 0x1C836, 0x3381, [0x9D7B, 0x9CE3, 0xBB14, 0xCF62, 0x9CBA])]
    assert not any(stream['matches']['key_selector'] or stream['matches']['name_renderer']
                   for row in rows for stream in row['packed'])
    menu_signatures = {'demo_menu': 0x32E3, 'demo_mail': 0x3300, 'demo_news': 0x3327}
    for kind, expected_offset in menu_signatures.items():
        assert not any(row['direct'][kind] for row in rows)
        assert [(row['member'], stream['offset'], hit['offset'])
                for row in rows for stream in row['packed'] for hit in stream['matches'][kind]] == [
                    ('AWAKEN_D.SCL', 0x1C836, expected_offset)]
    all_names = list(range(16))
    assert [(copy['member'], copy['packed_offset'], [hit['row'] for hit in copy['hits']])
            for copy in text_copies] == [
                ('original.trd', None, all_names),
                ('AWAKEN_D.SCL', 0x1C836, all_names),
                ('AWAK_SDC.SCL', None, all_names),
                ('awk2.trd', None, [2, 3, 4]),
                ('awk6.trd', None, all_names)]
    assert all(hit['system_offset'] is not None for copy in text_copies for hit in copy['hits'])
    assert [(row['member'],hit['offset'],hit['shifts'],hit['base'],hit['next_bytes']) for row in rows
            for hit in row['direct']['photo_stride']] == [('SPACE.SCL',0x27E0,3,0xA100,'237efe80200d')]
    assert [(row['member'],stream['offset'],hit['offset'],hit['shifts'],hit['base'],hit['next_bytes']) for row in rows
            for stream in row['packed'] for hit in stream['matches']['photo_stride']] == [
                ('awk1.trd',0x74903,0x584,2,0,'78fec0d0e5cd')]
    code_copies = [(row['member'], None, hit['offset'], hit['raw']) for row in rows
                   for hit in row['direct']['subscriber_codes']]
    packed_copies = [(row['member'], stream['offset'], hit['offset'], hit['raw'])
                     for row in rows for stream in row['packed'] for hit in stream['matches']['subscriber_codes']]
    codes = DEMO_SUBSCRIBER_CODES.hex()
    assert code_copies == [('awk1.trd', None, 0x885FE, codes)]
    assert packed_copies == [
        ('AWAKEN_D.SCL', 0x10B36, 0x1AE, codes), ('AWAKEN_D.SCL', 0x1C836, 0x5115, codes),
        ('AWAKEN_D.SCL', 0x29533, 0x3377, codes), ('CITY53.SCL', 0x21DDB, 0x1AE, codes),
        ('CITY53.SCL', 0x3A7EE, 0x3377, codes)]
    copies_by_stream = {(row['member'], stream['offset']): stream['decoded_sha256']
                        for row in rows for stream in row['packed'] if stream['matches']['subscriber_codes']}
    for author, city in ((0x10B36, 0x21DDB), (0x29533, 0x3A7EE)):
        assert copies_by_stream['AWAKEN_D.SCL', author] == copies_by_stream['CITY53.SCL', city]
    bank3_copy = next(hit for row in rows if row['member'] == 'AWAKEN_D.SCL'
                      for stream in row['packed'] if stream['offset'] == 0x29533
                      for hit in stream['matches']['subscriber_codes'])
    assert bank3_copy['following'] == 'd921b1f2113092010002edb0d9'
    assert 0xC000 + bank3_copy['offset'] - 0xF2B1 == 0xC6 and 0x9230 + 0xC6 == 0x92F6
    awk = dict(images)['awk1.trd']
    descriptor = awk[61 * 16:62 * 16]
    origin = int.from_bytes(descriptor[9:11], 'little')
    start = (16 * descriptor[15] + descriptor[14]) * 256
    assert descriptor[:9] == b'CONTROL C' and origin == 0xE013
    assert start + (0xE211 - origin) == code_copies[0][2]
    after_codes = code_copies[0][2] + len(DEMO_SUBSCRIBER_CODES)
    assert awk[after_codes:after_codes + 13] == bytes.fromhex('D9 214BE1 11BD9B 010002 EDB0 D9')
    assert 0xE211 - 0xE14B == 0xC6 and 0x9BBD + 0xC6 == 0x9C83
    assert nested_streams and all(row['codec'] == 'HR' for row in nested_streams)
    assert not [row for row in nested_streams if row['navigation_hits'] or row['text_hits']], nested_streams
    original_nested = [(row['offsets'], row['decoded_bytes']) for row in nested_streams
                       if row['member'] == 'original.trd']
    assert original_nested == [
        ([0x1303, 0x17D], 34000),
        ([0x1303, 0x17D, 0x2811], 6912),
        ([0x1303, 0x17D, 0x2CD7], 6912),
    ], original_nested
    early_context_nested = [(row['offsets'], row['decoded_bytes']) for row in nested_streams
                            if row['member'] == 'AWAKEN_D.SCL' and row['offsets'][0] == 0x10B36]
    assert early_context_nested == [([0x10B36, 0x1BF], 3150), ([0x10B36, 0x7A2], 12105)], early_context_nested
    return dict(images=rows, synthetic_controls=4,
                nested_stream_search=dict(streams=nested_streams,
                    unique_contents=len({row['decoded_sha256'] for row in nested_streams}),
                    maximum_depth=max(len(row['offsets']) for row in nested_streams),
                    photo_stride_included=False),
                known_current_selector_copies=2, decoded_demo_variant_hits=2,
                earlier_communications_menu_signatures=menu_signatures,
                early_subscriber_code_vector=dict(direct=code_copies, unpacked=packed_copies,
                    copies_in_original_trd=0, positive_and_negative_controls_passed=True,
                    awk1_control_slot=61, awk1_control_address=0xE211,
                    address_after_awk1_control_copy=0x9C83,
                    bank3_control_address=0xF377, address_after_bank3_control_copy=0x92F6,
                    current_control_replacement=inspect_current_control_replacement(original),
                    matching_full_demo_streams_in_CITY53=2),
                archived_photo_stride_signature=dict(expected_shifts=1,bytes_per_portrait=128,
                    authored_base=0xE700,address_operand_wildcard=True,one_shift_machine_hits=0,
                    repeated_shift_numeric_matches=2,equivalent_machine_forms_exhausted=False),
                paired_subscriber_text_search=dict(system_search_bytes_after_surname=32,
                    decoded_streams=sum(row['decoded_streams'] for row in rows),
                    checked_rows=len(queries), copies=text_copies, casefolded_cp866=True,
                    matches_without_system_retained=True,
                    text_order_alone_proves_current_marker_identities=False),
                equivalent_machine_forms_not_exhausted=True)


def check_demo_subscriber_selection(memory, rows):
    entry, menu, message_call = 0x9D81, 0x9CE3, 0x9D9E
    assert memory[0x9D77:entry] == bytes.fromhex('D9 0606 110000 0C CDC1AD')
    assert memory[entry:0x9D9B] == bytes.fromhex(
        '327B9D DAE39C 3C 47 1114BB 13 1A A7 28FB 3D 28F8 10F6 3C FE02 2011')
    assert memory[0x9D9B:0x9DAF] == bytes.fromhex(
        '2162CF CDBA9C CDDFB1 CDC4B4 20FB C3E39C C3E39C')
    assert memory[0x8093:0x809D] == bytes.fromhex('AF 32639B 32749C 327B9D')
    assert memory[0xCF62:memory.index(0x40, 0xCF62)].decode('cp866') == 'Абонент вне зоны досягаемости'
    visible = [row for row in rows if row['title_action_PC'] == 0x9D6D]
    original = memory[:]
    cpu = Simulator(memory)
    evidence = []
    for ordinal, row in enumerate(visible):
        for cancel in (False, True):
            memory[:] = original
            cpu.registers[:] = get_registers(dict(PC=entry, SP=0x5FFE,
                                                  AF=(ordinal << 8) | int(cancel)), None, False)
            for _ in range(120):
                if cpu.registers[PC] in (menu, message_call):
                    break
                cpu.run()
            else:
                raise AssertionError((ordinal, cancel))
            registers = cpu.registers
            target = message_call if not cancel and row['original_code'] == 2 else menu
            assert registers[PC] == target and registers[SP] == 0x5FFE
            assert memory[0x9D7B] == ordinal
            assert memory[:0x9D7B] == original[:0x9D7B] and memory[0x9D7C:] == original[0x9D7C:]
            if not cancel:
                assert (registers[D] << 8 | registers[E]) == row['code_address']
            if target == message_call:
                assert (registers[H] << 8 | registers[L]) == 0xCF62
            evidence.append(dict(visible_ordinal=ordinal, raw_index=row['index'], cancel=cancel,
                                 original_code=row['original_code'], next_PC=target))
    return dict(picker_return_prepared=True, picker_executed=False, text_display_executed=False,
                visible_count=len(visible), selected_ordinal_operand=0x9D7B, profiles=evidence)


def inspect_demo_communications_menu(original):
    instructions = {
        0x9CE3: '21DBCE CDCA9C 010306 110000 CDC1AD 32ED9C DA619C A7 CA459D 3D CA279D',
        0x9D00: '3AC9BA A7 FA619C 3AC9BA 3C 5F 2133D2 010000 3E40 EDB1 1D 20FB',
        0x9D27: '3ACBBA 21A4D2 010000 3E40 EDB1 1D 20FB',
        0xAE51: '79 5F C9',
    }
    for pc, hex_code in instructions.items():
        expected = bytes.fromhex(hex_code)
        assert original[pc:pc + len(expected)] == expected

    def rows(start, stop):
        return [row.decode('cp866') for row in original[start:stop].strip(b'@').split(b'@')]

    menu_text = original[0xCEDB:0xCF2C].strip(b'#@').decode('cp866')
    menu = [row for row in menu_text.split('#') if row]
    assert menu == ['Интерактивная связь', 'Вызов Абонента', 'Галактические Новости', 'Персональная Почта']
    mail, news = rows(0xD233, 0xD2A4), rows(0xD2A4, 0xD309)
    assert mail == ['Вся почта в следующей версии', *[f'СООБЩЕНИЕ {index}' for index in range(2, 9)]]
    assert news == ['Все новости в следующей версии', *[f'НОВОСТЬ {index}' for index in range(2, 9)]]
    assert original[0xBAC9] == original[0xBACB] == 0
    memory = bytearray(original)
    cpu = Simulator(memory)

    def dispatch(choice, *, cancel=False, mailbox=0, news_state=0):
        memory[0xBAC9], memory[0xBACB] = mailbox, news_state
        # Возврат выбора переносит C в A и E, см. #AE51.
        cpu.registers[:] = get_registers(dict(PC=0x9CF2, SP=0x5FFE, DE=choice,
                                              AF=(choice << 8) | int(cancel)), None, False)
        for _ in range(1000):
            registers = cpu.registers
            if registers[PC] in (0x9C61, 0x9D45, 0x9D19, 0x9D37):
                assert registers[SP] == 0x5FFE and memory[0x9CED] == choice
                return registers[PC], (registers[H] << 8) | registers[L]
            cpu.run()
        raise AssertionError((choice, cancel, mailbox))

    for choice in range(3):
        assert dispatch(choice, cancel=True)[0] == 0x9C61
    assert dispatch(0)[0] == 0x9D45
    assert all(dispatch(1, news_state=state) == (0x9D37, 0xD2A5) for state in range(256))
    for index, row in enumerate(mail):
        target, text = dispatch(2, mailbox=index)
        assert target == 0x9D19
        assert text == 0xD234 + sum(len(previous.encode('cp866')) + 1 for previous in mail[:index])
        assert memory[text:text + len(row.encode('cp866'))] == row.encode('cp866')
    assert all(dispatch(2, mailbox=value)[0] == 0x9C61 for value in (0x80, 0xFF))
    return dict(menu_address=0xCEDB, menu_labels=menu, rows_mail=mail, rows_news=news,
                original_choice_target=[0x9D45, 0x9D37, 0x9D19],
                first_news_text_address=0xD2A5, first_mail_text_address=0xD234,
                news_state_values_checked=256, mail_rows_checked=8, negative_mail_gate_cases=2,
                cancelled_entries_checked=3, text_renderer_executed=False,
                original_dispatch_executed=True, current_marker_association_proved=False)


def check_demo_subscriber_print(original, rows):
    print_entry, draw_character = 0xB58E, 0xAF0A
    bitmap_writers = (0xAF93, 0xAF97)
    cursor = 0xAF0C
    expected_text = {}
    for row in rows:
        pointer = row['print_pointer']
        end = original.index(0x23, pointer)
        name, system = original[pointer:end].split(b'\x60')
        assert system[0] == row['column_padding'] and 0 < system[0] < 42
        expected_text[pointer] = name + b' ' * system[0] + system[1:]

    def trace(entry, stop, pointer=0):
        memory = bytearray(original)
        cpu = Simulator(memory)
        cpu.registers[:] = get_registers(dict(PC=entry, HL=pointer, SP=0x5FFE), None, False)
        memory[0x5FFE:0x6000] = b'\xFF\x3F'
        memory[cursor:cursor + 2] = b'\x02\x02'
        printed = []
        raster_writes = 0
        for _ in range(100000):
            pc = cpu.registers[PC]
            if pc == stop:
                break
            if pc == print_entry:
                address = 256 * cpu.registers[H] + cpu.registers[L]
                if any(row['print_pointer'] == address for row in rows):
                    printed.append((address, []))
            elif pc == draw_character:
                printed[-1][1].append((cpu.registers[A], memory[cursor], memory[cursor + 1]))
            elif pc in bitmap_writers:
                address = 256 * cpu.registers[H] + cpu.registers[L]
                assert 0x4000 <= address < 0x5800
                raster_writes += 1
            cpu.run()
        else:
            raise AssertionError(('Не завершена печать абонентов', entry, pointer))
        assert raster_writes == 14 * sum(len(characters) for _, characters in printed)
        for line, (address, characters) in enumerate(printed):
            assert characters == [(char, 2 + column, 2 + line)
                                  for column, char in enumerate(expected_text[address])]
        assert list(memory[cursor:cursor + 2]) == [2, 2 + len(printed)]
        return dict(pointers=[address for address, _ in printed], selected_characters=[
                        len(characters) for _, characters in printed],
                    screen_writes=raster_writes, final_SP=cpu.registers[SP])

    isolated = [trace(print_entry, 0x3FFF, row['print_pointer']) for row in rows]
    assert all(item['final_SP'] == 0x6000 for item in isolated)
    assert [item['pointers'] for item in isolated] == [[row['print_pointer']] for row in rows]
    original_list = trace(0x9D4B, 0x9D77)
    visible = [0, 3, 6, 7, 8]
    assert original_list['pointers'] == [rows[index]['print_pointer'] for index in visible]
    assert original_list['final_SP'] == 0x5FFE
    return dict(print_entry=print_entry, draw_character=draw_character, cursor=cursor,
                separator=0x60, next_row=0x23, bitmap_writers=bitmap_writers, isolated_rows=isolated,
                original_list=original_list, original_visible_indices=visible,
                actual_padding_expanded_to_spaces=True, native_execution=False)


def inspect_demo_subscribers(associations):
    """Машинный выбор строки абонента из распакованного STAT.C."""
    archive_path = ARCHIVE.parent / 'ArchiveAwakenAuthor.zip'
    with ZipFile(archive_path) as archive:
        scl = archive.read('AWAKEN_D.SCL')
    packed, origin = 0x1C836, 0x6A00
    data = unpack(scl, packed)
    assert len(data) == 0x926B and scl[0x20CC0:0x20CCD] == b'STAT.C  C\x00\x6a\x6b\x92'
    memory = bytearray(0x10000)
    memory[origin:origin + len(data)] = data
    entry, print_call, end = 0x9D54, 0x9D6D, 0x9D77
    assert memory[0x9D4B:entry] == bytes.fromhex('11 15 BB 06 00 D9 0E FF D9')
    assert memory[entry:print_call + 3] == bytes.fromhex(
        '1A 13 04 A7 FA779D 28F7 3D 28F4 C5 2109D3 3E23 0EFF EDB1 10FA D5 CD8EB5')
    assert memory[print_call + 3:end] == bytes.fromhex('D1 C1 D9 0C D9 18DD')
    code_base, text = 0xBB15, 0xD309
    initial_codes = bytes(memory[code_base:code_base + 17])
    assert initial_codes == DEMO_SUBSCRIBER_CODES
    cpu = Simulator(memory)
    rows = []
    for index, association in enumerate(associations):
        assert memory[text] == 0x23
        next_text = memory.index(0x23, text + 1)
        name, system = memory[text + 1:next_text].split(bytes((0x60,)))
        assert name.decode('cp866') == association['archived_name'].rstrip('`')
        assert system[1:].decode('cp866') == association['archived_system']
        address = code_base + index
        outcomes = {}
        for value in (0, 1, 2, 3, 0x7F, 0x80, 0xFF):
            memory[address] = value
            cpu.registers[:] = get_registers(dict(PC=entry, SP=0x5FFE, DE=address, BC=index << 8), None, False)
            for _ in range(600):
                cpu.run()
                if cpu.registers[PC] in (entry, print_call, end):
                    break
            else:
                raise AssertionError((index, value))
            registers = cpu.registers
            target = end if value & 0x80 else entry if value < 2 else print_call
            assert registers[PC] == target and (registers[D] << 8 | registers[E]) == address + 1
            assert registers[SP] == (0x5FFA if target == print_call else 0x5FFE)
            if target == print_call:
                assert (registers[H] << 8 | registers[L]) == text + 1
            outcomes[value] = target
        memory[address] = initial_codes[index]
        rows.append(dict(index=index, code_address=address, original_code=initial_codes[index],
                         text_separator=text, print_pointer=text + 1, name=name.decode('cp866'),
                         system=system[1:].decode('cp866'), column_padding=system[0],
                         title_action_PC=outcomes[initial_codes[index]], tested_exit_PCs=outcomes))
        text = next_text
    assert text == 0xD46E
    assert [row['index'] for row in rows if row['title_action_PC'] == print_call] == [0, 3, 6, 7, 8]
    print_paths = check_demo_subscriber_print(memory, rows)
    return dict(packed_offset=packed, origin=origin, scl_sha256=sha256(scl).hexdigest(),
                decompressed_sha256=sha256(data).hexdigest(), code_base=code_base, text_base=0xD309,
                original_codes=initial_codes.hex(), rows=rows, cpu_cases=len(rows) * 7,
                printed_row_call=print_call, text_renderer_executed=True, text_renderer=print_paths,
                communications_menu=inspect_demo_communications_menu(memory),
                original_selection_dispatch=check_demo_subscriber_selection(memory, rows),
                initial_cursor_and_index_prepared=True, current_marker_association_proved=False)


def inspect_s3d_clip_pages(older, current):
    """Проверяет границу соседства списка с адресными страницами отсечения."""
    older_start, current_start = 0x1CCD, 0x2171
    length = 123
    relocated = bytearray(older[older_start:older_start + length])
    changes = []
    for offset, old, new in ((0x67, 0xDB, 0xCC), (0x6D, 0x3E, 0xE2), (0x6E, 0xDD, 0xE1)):
        assert relocated[offset] == old
        relocated[offset] = new
        changes.append(dict(older_address=0xC000 + older_start + offset,
                            current_address=0xC000 + current_start + offset, old=old, new=new))
    assert relocated == current[current_start:current_start + length]
    assert relocated[-1] == 0xC9
    assert older[0x1CB0:0x1CC0] == current[0x0DB0:0x0DC0]
    zones = (0, 1, 2, 4, 5, 6, 8, 9, 10)
    older_low, older_high = 0x1B00, 0x1C00
    current_low, current_high = 0x0C00, 0x0D00
    targets, relocation_counts = [], {}
    for first in zones:
        for second in zones:
            index = 16 * first + second
            old = older[older_low + index] | older[older_high + index] << 8
            new = current[current_low + index] | current[current_high + index] << 8
            assert 0xDD47 <= old <= 0xE3B7 and 0xE1EB <= new <= 0xE85D
            delta = new - old
            relocation_counts[delta] = relocation_counts.get(delta, 0) + 1
            targets.append(dict(index=index, older_target=old, current_target=new))
    assert relocation_counts == {0x4A4: 73, 0x4A5: 2, 0x4A6: 6}
    assert len({(row['older_target'], row['current_target']) for row in targets}) == 71
    assert len({row['older_target'] for row in targets}) == len({row['current_target'] for row in targets}) == 71
    last = targets[-1]['index']
    assert last == 0xAA and older_low + last + 1 == 0x1BAB
    assert older_high == 0x1C00
    return dict(older_dispatch_entry=0xC000 + older_start, current_dispatch_entry=0xC000 + current_start,
                dispatch_bytes=length, changed_operands=changes, target_pairs=targets,
                target_address_delta_counts=relocation_counts, last_index=last,
                text_first_address=0xC000 + older_low + last + 1,
                text_end_exclusive=0xC000 + older_high,
                older_high_page=0xDC, current_high_page=0xCD, same_pixel_mask_bytes=16,
                only_valid_zone_pairs_checked=True, current_marker_binding_proved=False)


def inspect_s3d_subscriber_fragment(disk, associations):
    with ZipFile(ARCHIVE) as archive:
        image = archive.read('awk2.trd')
    slot = 63
    entry = image[slot * 16:(slot + 1) * 16]
    assert entry[:9] == b'S3D.C   C'
    base = int.from_bytes(entry[9:11], 'little')
    size = int.from_bytes(entry[11:13], 'little')
    offset = 256 * (16 * entry[15] + entry[14])
    assert (base, size, offset) == (0xC000, 0x3F17, 0x41000)
    binary = image[offset:offset + size]

    # В ранней копии разделители #02 и #01,#00 отделяют систему и следующую строку.
    cursor = 0x1BAB
    fragments = []
    for index, name_start, length in ((1, 11, 10), (2, 0, 21), (3, 0, 20), (4, 0, 23), (5, 0, 11)):
        row = associations[index]
        name = row['archived_name']
        encoded = (name[name_start:] + '\x02' + row['archived_system']).encode('cp866') + b'\x01\x00'
        fragment = encoded[:length]
        assert binary[cursor:cursor + length] == fragment
        assert image.count(fragment) == 1
        address = base + cursor
        operand = address.to_bytes(2, 'little')
        occurrences = [index for index in range(len(binary) - 1) if binary.startswith(operand, index)]
        fragments.append(dict(archived_NABONS_text_row=index, file_offset=cursor, load_address=address,
            disk_offset=offset + cursor, bytes_hex=fragment.hex(),
            full_name_and_system=name_start == 0 and length == len(encoded),
            literal_address_word_file_offsets=occurrences))
        cursor += length
    assert cursor == 0x1C00 and binary[cursor] == 0xE3
    assert [row['literal_address_word_file_offsets'] for row in fragments] == [[], [], [], [0x48B], []]

    # Единственное совпадение адреса начинается в 256-байтной таблице синуса, а не в операнде.
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    action = next(row for row in manifest['entries'] if row['slot'] == 17)
    sine_disk = action['offset'] + 0x3900
    assert binary[0x400:0x500] == disk[sine_disk:sine_disk + 0x100]
    preview = next(row for row in manifest['entries'] if row['slot'] == 6)
    preview_start = preview['offset']
    clip_pages = inspect_s3d_clip_pages(binary, disk[preview_start:preview_start + 0x21EC])
    return dict(member='awk2.trd', member_sha256=sha256(image).hexdigest(),
        file='S3D.C', slot=slot, load_address=base, disk_offset=offset, fragments=fragments,
        divergent_byte_load_address=base + cursor, divergent_byte=binary[cursor],
        sole_literal_word_is_within_identical_sine_table=True, clip_table_boundary=clip_pages,
        current_marker_binding_proved=False)


def current_selector(disk):
    """Физический селектор текущей версии, без переноса архивных имён."""
    manifest_bytes = (ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    assert sha256(disk).hexdigest() == manifest['sha256']
    station = next(row for row in manifest['entries'] if row['slot'] == 4)
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    flow = next(row for row in json.loads(flow_bytes) if row['name'] == 'Station')
    rows = [row for row in flow['instructions'] if 0x7CC6 <= row['address'] < 0x7CF8]
    expected = bytes.fromhex(
        '3e0132bf9821a399233a0100a7f2d97c21a39928f322cc7c3a0100a7c8'
        '11a399ed52292911b098195e2356237e23666f181c')
    # Проверка непрерывного тела исключает выбор только удобных отдельных операндов.
    assert len(rows) == 28
    address = 0x7CC6
    for row in rows:
        raw = bytes.fromhex(row['hex'])
        assert row['address'] == address and row['slot'] == 4
        offset = station['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        address += len(raw)
    assert address == 0x7CF8 and b''.join(bytes.fromhex(row['hex']) for row in rows) == expected
    # Проверка фактических баз, двух абсолютных чтений и последовательного извлечения ключа.
    by_address = {row['address']: row for row in rows}
    assert by_address[0x7CCF]['operation'] == by_address[0x7CDE]['operation'] == 'LD A,(#0001)'
    assert by_address[0x7CE3]['operation'] == 'LD DE,#99A3'
    assert by_address[0x7CEA]['operation'] == 'LD DE,#98B0'
    assert 0x98B0 != 0x997B
    # Расчёт выбранного диапазона при стабильном отрицательном ROM, без моделирования CPU.
    # Ненулевое отрицательное первое чтение заменяет любой входной курсор базой 99A3.
    selected_offset = (0x99A3 - 0x99A3) & 0xFFFF
    selected_key = (0x98B0 + 4 * selected_offset) & 0xFFFF
    assert selected_key == 0x98B0
    # Сопоставление всех возможных выровненных чтений с физическими ключами карты.
    code_base, marker_base, offer_base = 0x99A3, 0x997B, 0x98B0
    marker_starts = range(marker_base + 8, marker_base + 40, 4)
    marker_bytes = set(range(marker_starts.start, marker_starts.stop))
    selected_starts = {(offer_base + 4 * (cursor - code_base)) & 0xFFFF for cursor in range(0x10000)}
    assert selected_starts == set(range(0, 0x10000, 4))
    assert selected_starts.isdisjoint(marker_starts)
    natural_cursor_keys = [offer_base + 4 * index for index in range(11)]
    assert not any(marker_bytes.intersection(range(start, start + 4)) for start in natural_cursor_keys)
    windows = []
    for start in range(0x9980, 0x99A4, 4):
        covered = marker_bytes.intersection(range(start, start + 4))
        assert start in selected_starts and covered
        file_offset = station['offset'] + start - 0x6000
        windows.append(dict(address=start, key_bytes_in_window=sorted(covered),
                            original_hex=disk[file_offset:file_offset + 4].hex(),
                            first_cursor_from_base=code_base + (start - offer_base) // 4))
    assert set().union(*(row['key_bytes_in_window'] for row in windows)) == marker_bytes
    assert [len(row['key_bytes_in_window']) for row in windows] == [1, *([4] * 7), 3]
    return dict(control_flow_sha256=sha256(flow_bytes).hexdigest(),
        manifest_sha256=sha256(manifest_bytes).hexdigest(),
        instructions_checked=28, original_body_hex=expected.hex(),
        original_ROM_read_addresses=[0x7CCF, 0x7CDE], original_ROM_data_address=1,
        current_code_base=0x99A3, current_selected_key_base=0x98B0,
        current_marker_key_base=0x997B,
        current_selected_key_base_is_marker_key_base=False,
        stable_negative_ROM_case=dict(domain='128..255, unchanged between both reads',
            input_cursor_domain='all 65536 words', selected_cursor=0x99A3,
            selected_key_byte_addresses=list(range(selected_key, selected_key + 4))),
        auxiliary_key_alignment=dict(all_possible_read_start_count=len(selected_starts),
            auxiliary_key_start_residue_mod4=marker_base % 4, selected_key_start_residue_mod4=offer_base % 4,
            auxiliary_entity_key_starts=list(marker_starts), exact_entity_key_reads_possible=False,
            emitted_keys_for_cursor_inside_current_code_array=natural_cursor_keys,
            overlapping_read_windows=windows),
        archived_ABONS_PSTARS_link_not_preserved_by_this_handler=True,
        other_handlers_or_indirect_links_excluded=False,
        current_entities_established=False, CPU_execution=False)


def inspect():
    sources, _, _ = load_sources()
    evidence = []
    # Проверка точных архивных строк, а не перенос смысла по одному совпавшему имени процедуры.
    specifications = (
        ('OBR     a', 52, 983, (
            '068c05200683038b2c41424f4e53', '068c0520068303772c234646',
            '575f4e31', '068c052f068203773a0520037e2c03863a052f058b',
            '068c05300682037e3a05c2242d34', '068c05b60682575f4e32',
            '068c05200683037e2c0377', '068c05200683038c2c4e41424f4e533a05344c495354')),
        ('OBR2    a', 45, 565, (
            '068c05200683038b2c41424f4e533a0528038c2c058b',
            '068c414444484c484c2032', '068c05200683038b2c505354415253',
            '068c05250682038c2c058b')),
        ('DOPPROC a', 47, 575, (
            '4c495354', '20829b828e842092858a919280208f8e20888d84858a9193208220057e912030',
            'fe038c2d8285919c2092858a91922c20908087842e2030',
            '068c053420464c4953543a05334f7574747874')),
    )
    for name, slot, first_line, expected in specifications:
        source = next(row for row in sources if row['member'] == 'awk6.trd' and row['slot'] == slot)
        assert source['name'] == name
        lines = source['content'].split(b'\r')
        actual = lines[first_line - 1:first_line - 1 + len(expected)]
        assert [row.hex() for row in actual] == list(expected)
        evidence.append(dict(member=source['member'], slot=slot, name=name,
            source_sha256=sha256(source['content']).hexdigest(),
            lines=[dict(number=first_line + index, original_hex=row.hex())
                   for index, row in enumerate(actual)]))
    # Сверка исходных имён с архивом и дисковыми байтами нынешнего ресурса.
    identity_bytes = (REPORTS / 'MapCharacterTextIdentityVerification.json').read_bytes()
    identity = json.loads(identity_bytes)
    assert identity['passed'] and identity['author_archive_sha256'] == ARCHIVE_SHA256
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == identity['original_disk_sha256']
    datat = next(row for row in sources if row['member'] == 'awk6.trd' and row['slot'] == 57)
    # Проверка владельца по имени исключает случайную замену номера архивного слота.
    assert datat['name'] == 'DATAT   a'
    lines = datat['content'].split(b'\r')
    associations = []
    for index, row in enumerate(identity['rows']):
        assert row['text_row'] == index
        assert lines[row['archived_line'] - 1].hex() == row['archived_original_line_hex']
        raw = bytes.fromhex(row['bytes_hex'])
        start = row['original_disk_offset']
        assert disk[start:start + len(raw)] == raw
        associations.append(dict(archived_ABONS_index=index, archived_PSTARS_key_offset=4 * index,
            archived_NABONS_text_row=index, archived_name=row['name'], archived_system=row['system'],
            current_map_code_index_assigned=False))
    assert len(associations) == 16
    selector = current_selector(disk)
    result = dict(passed=True, author_archive_sha256=ARCHIVE_SHA256,
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        identity_report_sha256=sha256(identity_bytes).hexdigest(),
        original_disk_sha256=identity['original_disk_sha256'], source_evidence=evidence,
        historical_index_formula='NABONS row = ABONS offset = (PSTARS key address - PSTARS) / 4',
        historical_index_role='raw ABONS position, not ordinal among visible rows',
        historical_defined_text_rows=associations,
        current_selector_comparison=selector,
        machine_signature_search=inspect_machine_signatures(disk, associations),
        demo_machine_subscriber_index=inspect_demo_subscribers(associations),
        s3d_machine_subscriber_fragment=inspect_s3d_subscriber_fragment(disk, associations),
        historical_selected_pointer_within_ABONS_and_defined_NABONS_rows_required=True,
        current_ABONS_index_to_name_link_proved=False,
        current_eight_marker_entities_established=False,
        archived_source_not_assembled=True, CPU_execution=True,
        assembly_executed=False, native_execution=False)
    (REPORTS / 'CharacterArchivedIndexLinkInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Архивные ABONS/PSTARS/NABONS: индекс связан с 16 строками, связь текущих восьми слотов не доказана.')
    return result


if __name__ == '__main__':
    inspect()
