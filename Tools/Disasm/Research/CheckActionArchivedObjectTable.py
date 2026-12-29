"""Сверка ADRXX00 и всех слов таблицы объектов с авторскими 3DTABS.a и LABELS.a."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from ArchivedSourceInventory import load_sources
from CheckActionParameterActivation import flat_action
from CheckControlsArchivedHyperEffect import read_entry
from CheckMapCharacterTextIdentity import constant_HL_candidates
from CheckStationFlightCycle import DISK, ROOT, payload
from InspectActionRecordByte11Accesses import constant_pair_candidates
from InspectRenderHeaderAbsoluteAccesses import absolute_operand


WORD = b'\x06\x8c\x05h\x06\x83'
BYTE = b'\x06\x8c\x05g\x06\x83'
ALIGN = b'\x06\x8cADRXX00'


def read_table(source, labels):
    lines = source.split(b'\r')
    first, end = lines.index(ALIGN), next(i for i, line in enumerate(lines) if line.startswith(b'OBJBUF:'))
    assert b'\x05g\x06\x83#7F,#10' in lines[first - 7]
    assert lines[first + 5].startswith(b'L97:') and lines[first + 5].endswith(b'$.h')
    values = {}
    for line in labels.split(b'\r'):
        if match := re.fullmatch(rb'(\w+)\x06.\x04f(\d+)', line):
            values[match[1].decode('ascii').upper()] = int(match[2])
    assert values['L97'] == 0x9F
    rows = []
    for line in lines[first + 6:end]:
        if match := re.fullmatch(rb'(\w+):.*\$\.b', line):
            name = match[1].decode('ascii')
            offset, selector = 4 * len(rows), values[name.upper()]
            assert selector == offset & 255, (name, selector, offset)
            rows.append(dict(index=name, table_offset=offset, byte_selector=selector, targets=[]))
        elif line.startswith(WORD):
            for symbol in line[len(WORD):].decode('ascii').split(','):
                rows[-1]['targets'].append(dict(symbol=symbol, address=values[symbol.upper()]))
    assert len(rows) == 71 and all(len(row['targets']) == 2 for row in rows)
    return rows


def check_station_templates(disk, table_rows):
    _, generator, _ = read_entry(disk, b'OBJGENERa')
    _, entry, _ = read_entry(disk, b'SPACE   a')
    assert b'\x06\x8c\x05n"OBJGENER"\r' in entry
    lines = generator.split(b'\r')
    assert WORD.replace(b'\x05h', b'\x05 ') + b'\x03\x8b,STATTB' in lines
    start = lines.index(b'STATTB') + 1
    names = [re.fullmatch(re.escape(WORD) + rb'(ST(?:[1-9]|1[0-6])k)', line)[1]
             for line in lines[start:start + 16]]
    assert len(set(names)) == 16 and names[11] == b'ST16k'
    by_name = {row['index']: row for row in table_rows}
    memory = bytes(flat_action())
    template_rows = []
    for index, name in enumerate(names):
        offset = lines.index(name) + 1
        coordinates, model, end = lines[offset:offset + 3]
        assert coordinates == WORD + b'#0000,#0000,#0000' and end == WORD + b'#80FF'
        author_index, = re.fullmatch(re.escape(BYTE) + rb'(IST\d+),#00', model).groups()
        assert author_index == b'I' + name[:-1]
        author = by_name[author_index.decode('ascii')]
        selector = author['byte_selector']
        source_pointer = 0x7799 + index * 2
        pointer = int.from_bytes(memory[source_pointer:source_pointer + 2], 'little')
        assert pointer == 0x77B9 + 10 * (int(name[2:-1]) - 1)
        assert memory[pointer:pointer + 10] == bytes(6) + bytes((selector, 0, 255, 128))
        actual = table_rows[selector // 4]
        template_rows.append(dict(index=index, name=name.decode('ascii'), pointer=pointer,
                                  selector=selector, authored_pair=author['index'],
                                  selected_pair=actual['index'], authored_pair_offset=author['table_offset'],
                                  selected_targets=actual['targets']))
    mismatches = [(row['index'], row['authored_pair'], row['selected_pair'])
                  for row in template_rows if row['authored_pair'] != row['selected_pair']]
    assert mismatches == [(11, 'IST16', 'IPOL1')]
    return dict(source='awk1.trd:OBJGENER.a:STATTB', table_address=0x7799,
                matched_template_bytes=160, rows=template_rows, alias_indices=[11])


def check_tail_selectors(sources, table_rows):
    names = [row['index'] for row in table_rows[64:]]
    identifiers = b'|'.join(name.encode('ascii') for name in names)
    pattern = re.compile(rb'(?<![A-Z_0-9])(?:' + identifiers + rb')(?![A-Z_0-9])', re.I)
    references = {name: [] for name in names}
    for source in sources:
        for number, line in enumerate(source['content'].split(b'\r'), 1):
            for hit in pattern.finditer(line):
                name = hit[0].decode('ascii').upper()
                references[name].append(dict(image=source['member'], file=source['name'],
                                             line=number))

    for name in names:
        expected = ['3DTABS  a', 'LABELS  a']
        if name == 'IST16':
            expected.append('OBJGENERa')
        assert sorted(ref['file'] for ref in references[name]) == expected
        assert all(ref['image'] == 'awk1.trd' for ref in references[name])
    return dict(text_entries_searched=len(sources), references_by_selector=references)


def check_current_tail_literals():
    reports = ROOT / 'Tools/Disasm/Reports'
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    functions = json.loads((reports / 'Functions.json').read_bytes())
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(DISK).hexdigest() == manifest['sha256']
    entry_offsets = {entry['slot']: entry['offset'] for entry in manifest['entries']}
    addresses = set(range(0x9F00, 0x9F1C)) | set(range(0xDF00, 0xDF1C))
    word_literal = re.compile(r'#([0-9A-F]{4})\b')
    matches, absolute_targets, neighbors = [], [], []
    for group in flow:
        for instruction in group['instructions']:
            raw = bytes.fromhex(instruction['hex'])
            offset = entry_offsets[instruction['slot']] + instruction['offset']
            assert DISK[offset:offset + len(raw)] == raw
            values = word_literal.findall(instruction['operation'])
            site = dict(module=group['name'], address=instruction['address'], operation=instruction['operation'])
            if any(0x9F00 <= int(value, 16) < 0x9F1C for value in values):
                matches.append(site)
            operand = absolute_operand(raw)
            if operand is None:
                continue
            kind, target, width = operand
            touched = sorted(addresses.intersection(range(target, target + max(width, 1))))
            if touched:
                absolute_targets.append(dict(site, kind=kind, target=target, width=width,
                                             intersection=touched, bytes=instruction['hex']))
            if target in (0x9EFF, 0x9F1C, 0xDEFF, 0xDF1C):
                neighbors.append(site)
    assert matches == [dict(module='Station', address=0x9F14, operation='JR C,#9F18')]
    assert neighbors == [dict(module='Action', address=0xAAED, operation='LD DE,#9F1C')]
    assert [row['address'] for row in absolute_targets] == [
        0xE3B6, 0xE65F, 0xE668, 0xE66D, 0xE676, 0xE681, 0xE686, 0xE68D]
    assert all(row['module'] == 'Music' and row['kind'] == 'write' for row in absolute_targets)
    action_bytes = bytes(flat_action())
    assert action_bytes[0xAAED:0xAAF4] == bytes.fromhex('11 1C 9F ED A0 ED A0')
    constant_prefixes = dict(HL=constant_HL_candidates(flow, functions, addresses),
                             DE=constant_pair_candidates(flow, functions, addresses, 'DE'),
                             BC=constant_pair_candidates(flow, functions, addresses, 'BC'))
    assert all(not result['candidates'] for result in constant_prefixes.values())
    return dict(instructions_scanned=sum(len(group['instructions']) for group in flow),
                control_flow_sha256=sha256(flow_bytes).hexdigest(),
                target_range=[0x9F00, 0x9F1C], numeric_bank2_alias_range=[0xDF00, 0xDF1C],
                end_exclusive=True, numeric_matches=matches, absolute_targets=absolute_targets,
                music_bank=3, exact_constant_prefixes=constant_prefixes,
                adjacent_copy_destination=dict(neighbors[0], bytes=action_bytes[0xAAED:0xAAF4].hex()),
                computed_addresses_and_other_entries_excluded=False)


def check_spawn_model_rows(source_disk, table_rows, compiled):
    source = read_entry(source_disk, b'OBJGENERa')[1].split(b'\r')
    names = (b'TPIRAT', b'TTRADER', b'TARMY', b'TPOLICE', b'THUNTER', b'TUFO', b'TOTSHEL', b'KREYSERS')
    pointers = source.index(b'INDTABK') + 1
    expected_names = [names[index] for index in (0, 1, 2, 3, 4, 0, 5, 5, 6)]
    assert source[pointers:pointers + 9] == [WORD + name for name in expected_names]
    selectors = {row['index'].encode('ascii'): row['byte_selector'] for row in table_rows}
    memory = bytes(flat_action())
    compiled_origin = 0x6000
    shift = 0xA1
    reference = {}
    for name, address in zip(names, range(0x7AD8, 0x7B58, 16), strict=True):
        first = source.index(name) + 1
        authored = bytearray()
        for line in source[first:first + 8]:
            match = re.fullmatch(re.escape(BYTE) + rb'(\w+),(\d+)', line)
            assert match
            authored.extend((selectors[match[1]], int(match[2])))
        assert len(authored) == 16 and authored == memory[address:address + 16]
        old_offset = address + shift - compiled_origin
        old_data = compiled[old_offset:old_offset + 16]
        differences = [(offset, old_data[offset], authored[offset])
                       for offset in range(16) if old_data[offset] != authored[offset]]
        assert differences == ([(offset, 0xAC, 0xB0) for offset in (2, 6, 10, 14)]
                               if name == b'TOTSHEL' else [])
        reference[name] = dict(address=address, SP_C_data_address=address + shift,
                               original_bytes=authored.hex(), SP_C_differences=differences)
    current_pointers = [int.from_bytes(memory[pc:pc + 2], 'little') for pc in range(0x7AC6, 0x7AD8, 2)]
    old_pointers = [int.from_bytes(compiled[pc:pc + 2], 'little')
                    for pc in range(0x7AC6 + shift - compiled_origin, 0x7AD8 + shift - compiled_origin, 2)]
    assert current_pointers == [reference[name]['address'] for name in expected_names]
    assert old_pointers == [reference[name]['SP_C_data_address'] - 0x23D for name in expected_names]
    return dict(author_source='awk1.trd:OBJGENER.a', current_pointers=current_pointers,
                author_pointer_targets=[name.decode('ascii') for name in expected_names],
                SP_C_stored_pointers=old_pointers, SP_C_row_displacement_from_stored_pointer=0x23D,
                rows={name.decode('ascii'): row for name, row in reference.items()},
                detached_current_row='KREYSERS', current_bytes_matched=128)


def check_cruiser_row_references(sources, spawn_rows):
    pattern = re.compile(rb'(?<![A-Z_0-9])KREYSERS(?![A-Z_0-9])', re.I)
    symbolic_references = [(row['member'], row['name'], number, line)
                           for row in sources for number, line in enumerate(row['content'].split(b'\r'), 1)
                           if pattern.search(line)]
    assert symbolic_references == [('awk1.trd', 'OBJGENERa', 10, b'\xfeKREYSERS'),
                                   ('awk1.trd', 'OBJGENERa', 504, b'KREYSERS')]
    reports = ROOT / 'Tools/Disasm/Reports'
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    word_literal = re.compile(r'#([0-9A-F]{4})\b')
    matches = [(group['name'], row['address'], row['operation'])
               for group in json.loads(flow_bytes) for row in group['instructions']
               if any(0x7B47 <= int(value, 16) < 0x7B58 for value in word_literal.findall(row['operation']))]
    assert matches == [('Station', 0x6C21, 'LD DE,(#7B52)'), ('Station', 0x7AC9, 'LD HL,#7B51'),
                       ('Station', 0x7B46, 'JP #7B49'), ('Station', 0x7B49, 'LD HL,#7B50')]
    cruiser_row = bytes.fromhex(spawn_rows['rows']['KREYSERS']['original_bytes'])
    models = set(cruiser_row[::2])
    assert models == {0x78, 0x7C, 0x80, 0x84}
    memory = bytes(flat_action())
    assert memory[0x79D7:0x79E7] == bytes.fromhex('7DAC E61C F640 C600 DD7706 6F DD360F64')
    assert memory[0x79B7:0x79C9] == bytes.fromhex('ED5F 1F 3E20 3802 3E00 32DE79 3E06 3802 3E00')
    scheduled = {memory[address + offset] for address in spawn_rows['current_pointers'] for offset in range(0, 16, 2)}
    assert not scheduled & models
    alternate = {(0x40 | masked) + bias for masked in range(0, 0x20, 4) for bias in (0, 0x20)}
    assert alternate & models == {0x78, 0x7C}
    return dict(author_identifier_locations=[row[:3] for row in symbolic_references],
                current_registered_literal_matches=matches, raw_model_offsets=sorted(models),
                schedule_spawn_cruiser_offsets=[], spawn_alternate_cruiser_offsets=sorted(alternate & models),
                spawn_alternate_model_writer=0x79DF, spawn_alternate_record_byte_0F=0x64,
                range_end_exclusive=0x7B58, preceding_word_start_included=True)


def compare_sp_pointer_layout(sp, datas, current, rows):
    def words(data):
        return [int.from_bytes(data[index:index + 2], 'little') for index in range(0, len(data), 2)]

    old_words = words(sp[0x3F00:0x4000])
    current_words = words(current[0x3E00:0x3F1C])
    current_indices = {}
    for index, address in enumerate(current_words):
        current_indices.setdefault(address, []).append(index * 2)
    changed = []
    for index, (before, after) in enumerate(zip(old_words, current_words[:128], strict=True)):
        if before != after:
            changed.append(dict(byte_selector=index * 2, old_address=before, current_address=after,
                                current_pair=rows[index // 2]['index'],
                                old_address_found_at_current_offsets=current_indices.get(before, [])))
    assert [row['byte_selector'] for row in changed] == [0x70, 0x72, *range(0xB0, 0x100, 2)]
    assert len(set(old_words)) == 95
    assert sum(before in current_indices for before in old_words) == 93
    old_only = sorted(set(old_words) - current_indices.keys())
    assert len(old_only) == 18
    assert sum(bool(row['old_address_found_at_current_offsets']) for row in changed) == 7

    layout = []
    following = b'\xFF' * 10 + b'\xFE'
    for name, blob, origin, table_start, buffer in (
        ('awk5.trd:SP.C', sp, 0x6000, 0x9F00, 0xA000),
        ('awk1.trd:DATAS.C', datas, 0x8C00, 0x9F00, 0xA01C),
        ('Awakenv02.trd:ACTION', current, 0x6000, 0x9E00, 0x9F1C),
    ):
        offset = buffer - origin
        assert blob[offset:offset + 256] == bytes(256)
        assert blob[offset + 256:offset + 267] == following
        layout.append(dict(file=name, pointer_table=table_start, extra_words_before_buffer=(buffer - table_start - 256) // 2,
                           buffer=buffer, zero_buffer_bytes=256, following_list=buffer + 256,
                           following_list_hex=following.hex()))
    return dict(same_selector_words=128 - len(changed), changed_words=changed, sp_distinct_addresses=95,
                sp_words_with_address_present_in_current_table=93,
                sp_addresses_absent_from_current_pointer_table=old_only, layout=layout,
                sp_assets_restored_from_current_addresses=False)


def compare_shared_preview_packets(packets):
    """Проецирует исходные записи переключателя на два общих пакета."""
    from CheckPreviewFaceFill import QUADS, TRIANGLES
    from PreviewModelPrimitiveStreams import tables

    d3d = payload(6)
    switch = payload(4)[0x610:0x642]
    quads = b''.join(b'\x32' + address.to_bytes(2, 'little') for address in QUADS)
    triangles = b''.join(b'\x32' + address.to_bytes(2, 'little') for address in TRIANGLES)
    assert switch == bytes.fromhex('3A F0 F0 EE 60') + quads + bytes.fromhex('3A B7 F2 EE 60') + triangles + b'\xC9'
    records = {stream['name']: stream['records'] for stream in tables(d3d)}
    mutated = bytearray(d3d)
    snapshots = [d3d]
    for _ in range(2):
        quad_header = mutated[0x30F0] ^ 0x60
        triangle_header = mutated[0x32B7] ^ 0x60
        for addresses, header in ((QUADS, quad_header), (TRIANGLES, triangle_header)):
            for address in addresses:
                mutated[address - 0xC000] = header
        snapshots.append(bytes(mutated))
    compared = []
    for object_offset, preview_offset, name, changed in (
        (0x16E0, 0x3056, 'Orsan', 0x30F0), (0x17DF, 0x30F6, 'Memfis', 0x3144),
    ):
        packet_bytes = packets[object_offset]
        end = preview_offset + len(packet_bytes)
        assert d3d[preview_offset:end] == packet_bytes
        assert {address - 0xC000 for address in QUADS + TRIANGLES
                if preview_offset <= address - 0xC000 < end} == {changed}
        primitive = next(row for row in records[name] if row['offset'] == changed)
        assert primitive['size'] == 4 and primitive['header'] == 0x24 and not primitive['line']
        differences = [[preview_offset + index for index, pair in enumerate(
            zip(packet_bytes, state[preview_offset:end], strict=True)) if pair[0] != pair[1]]
            for state in snapshots]
        header_values = [state[changed] for state in snapshots]
        assert differences == [[], [changed], []] and header_values == [0x24, 0x44, 0x24]
        compared.append(dict(object_offset=object_offset, d3d_offset=preview_offset, preview=name,
                             bytes=len(packet_bytes), source_header=list(packet_bytes[:2]),
                             modified_primitive_offset=changed, primitive_count=primitive['size'],
                             modified_object_offset=object_offset + changed - preview_offset,
                             header_values=header_values, different_d3d_offsets=differences))
    return compared


def compare_archived_model_packets(objects, rows):
    """Ищет полные пакеты OBJECT3D, раздельно в секторах и распакованных данных."""
    from CheckActionObjectCopy import packet
    from CheckMissionOfferArchivePresence import find_all, iter_packed_streams

    symbols = {target['address'] - 0xC000: target['symbol']
               for row in rows for target in row['targets']}
    packets = {offset: packet(objects, offset)[0] for offset in sorted(symbols)}
    assert len(packets) == 102
    assert [(offset, len(data)) for offset, data in packets.items() if len(data) < 20] == [(0x18B2, 4)]
    packets.pop(0x18B2)
    assert len(set(packets.values())) == len(packets)

    matches = {}
    decoded = [0, 0, 0]

    def scan(member, data, parents=()):
        found = [dict(object_offset=offset, symbol=symbols[offset], bytes=len(raw), occurrences=hits)
                 for offset, raw in packets.items() if (hits := list(find_all(data, raw)))]
        if found:
            matches[member, parents] = dict(sha256=sha256(data).hexdigest(), packets=found)
        if len(parents) < len(decoded):
            for offset, _, stream in iter_packed_streams(data):
                decoded[len(parents)] += 1
                scan(member, stream, (*parents, offset))

    scan('original.trd', DISK)
    images = 1
    archive_dir = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    for path in sorted(archive_dir.glob('*.zip')):
        with ZipFile(path) as archive:
            for member in archive.namelist():
                if member.lower().endswith(('.scl', '.trd')):
                    images += 1
                    scan(member, archive.read(member))
    full = {'original.trd': 0x4E900, 'AWAK_SDC.SCL': 0x3C991, 'awk1.trd': 0x89F00}
    d3d_copies = {
        'original.trd': {0x16E0: 0x22E56, 0x17DF: 0x22EF6},
        'AWAK_SDC.SCL': {0x16E0: 0x10EE7, 0x17DF: 0x10F87},
    }
    for member, base in full.items():
        found = matches[member, ()]['packets']
        assert len(found) == 101
        for row in found:
            offset = row['object_offset']
            additional = d3d_copies.get(member, {}).get(offset)
            assert row['occurrences'] == ([base + offset] if additional is None else [additional, base + offset])

    primary = [0xA5, 0xCC, 0x140, 0x1E2, 0x251, 0x271, 0x1683, 0x16E0, 0x1780, 0x17DF, 0x1930, 0x1A1E]
    secondary = [0x16E0, 0x17DF]
    partial = {
        ('AWAKEN_D.SCL', (0x21236,)): secondary,
        ('AWAKEN_D.SCL', (0x24636,)): primary,
        ('CITY53.SCL', (0x324F1,)): secondary,
        ('CITY53.SCL', (0x358F1,)): primary,
        ('awk6.trd', ()): secondary,
        ('SPACE.SCL', ()): [offset for offset in primary if offset not in (0x251, 0x1930, 0x1A1E)],
    }
    assert set(matches) == {(member, ()) for member in full} | set(partial)
    for key, expected in partial.items():
        found = matches[key]['packets']
        assert [row['object_offset'] for row in found] == expected
        assert all(len(row['occurrences']) == 1 for row in found)
    for first, second in ((0x21236, 0x324F1), (0x24636, 0x358F1)):
        assert matches['AWAKEN_D.SCL', (first,)] == matches['CITY53.SCL', (second,)]
    assert (images, sum(decoded)) == (12, 169)
    return dict(images=images, streams_by_depth=decoded, excluded_short_packet=0x18B2,
                current_d3d_copies=compare_shared_preview_packets(packets),
                matches=[dict(member=member, stream_offsets=chain, **row)
                         for (member, chain), row in matches.items()],
                old_sp_object_bank_identified=False)


def check_alignment(archive_path):
    with ZipFile(archive_path) as archive:
        source_disk = archive.read('awk1.trd')
        compiled_disk = archive.read('awk5.trd')
    _, source, _ = read_entry(source_disk, b'3DTABS  a')
    _, labels, _ = read_entry(source_disk, b'LABELS  a')
    _, macros, _ = read_entry(source_disk, b'MACRO   a')
    assert b'ADRXX00\x06\x85\x03\xa2\r\x06\x8c\x05i\x06\x83(($-1).h).e-$+256\r' in macros
    rows = read_table(source, labels)
    words = b''.join(target['address'].to_bytes(2, 'little') for row in rows for target in row['targets'])
    assert len(words) == 284
    datas_origin, datas, _ = read_entry(source_disk, b'DATAS   C')
    sp_origin, sp, _ = read_entry(compiled_disk, b'SP      C')
    objects_origin, old_objects, _ = read_entry(source_disk, b'OBJECT3DC')
    assert (datas_origin, sp_origin, objects_origin) == (0x8C00, 0x6000, 0xC000)
    current = payload(17)
    assert old_objects == payload(24)
    assert current[0x3E00:0x3F1C] == datas[0x1300:0x141C] == words
    assert sp[0x3F00:0x3F70] == words[:112] and sp[0x3F70] != words[112]

    settings = current[0x3D4C:0x3D82]
    assert settings == datas[0x1212:0x1248] == sp[0x3E10:0x3E46]
    final_keys = bytes.fromhex('F7 01 BF 08 FB 01 FD 04 7F 10')
    assert datas[0x125A:0x1264] == sp[0x3E58:0x3E62] == current[0x3D94:0x3D9E] == final_keys
    assert current[0x3D9E:0x3DA0] == b'\0\0'
    ranges = []
    for name, blob, origin, start, table in (
        ('DATAS.C', datas, datas_origin, 0x9E64, 0x9F00),
        ('SP.C', sp, sp_origin, 0x9E62, 0x9F00),
        ('ACTION.C', current, 0x6000, 0x9DA0, 0x9E00),
    ):
        assert ((start - 1) & 0xFF00) + 256 == table
        assert blob[start - origin:table - origin] == bytes(table - start)
        ranges.append(dict(file=name, alignment_start=start, table_start=table, bytes=table - start))
    assert 0x9BBD + 512 == 0x9DBD and 0x9E00 - 0x9DBD == 67
    aliases = [dict(tail_index=row['index'], selector=row['byte_selector'],
                    selected_index=rows[row['byte_selector'] // 4]['index']) for row in rows[64:]]
    assert [row['selector'] for row in aliases] == list(range(0, 28, 4))
    sources, _, _ = load_sources(archive_path)
    spawn_rows = check_spawn_model_rows(source_disk, rows, sp)
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                archive_sha256=sha256(archive_path.read_bytes()).hexdigest(), macro='ADRXX00',
                source='awk1.trd:3DTABS.a', label_source='awk1.trd:LABELS.a',
                archive_model_file_match_bytes=len(old_objects), matching_table_bytes=len(words),
                alignment_ranges=ranges, published_ranges=[[0x3DBD, 0x3E00]],
                current_alignment_bytes_inside_state_transfer=29, current_alignment_bytes_after_state_transfer=67,
                sp_pointer_layout=compare_sp_pointer_layout(sp, datas, current, rows),
                archived_model_packets=compare_archived_model_packets(old_objects, rows),
                original_table_rows=rows, byte_selector_aliases=aliases,
                tail_selector_text_references=check_tail_selectors(sources, rows),
                current_tail_literal_scan=check_current_tail_literals(),
                spawn_model_rows=spawn_rows,
                cruiser_row_references=check_cruiser_row_references(sources, spawn_rows),
                station_templates=check_station_templates(source_disk, rows), assembly_executed=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    result = check_alignment(parser.parse_args().archive)
    (ROOT / 'Tools/Disasm/Reports/ActionArchivedObjectTableVerification.json').write_text(
        json.dumps(result, indent=2) + '\n', 'utf-8')
    print('Сверены ADRXX00, 142 указателя и 10580 байтов моделей OBJECT3D.')


if __name__ == '__main__':
    main()
