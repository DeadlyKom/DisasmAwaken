"""Текущая кодировка имён KARTA и система в строках абонентов.

Документация: ../../../Docs/AuxiliaryMapPoints.md#названия-систем-абонентов-и-текущая-karta
"""
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE, ARCHIVE_SHA256, load_sources
from CheckControlsArchivedHyperEffect import read_entry
from CheckDeletedArticleLoader import decode_hr21
from CheckMissionOfferArchivePresence import iter_packed_streams
from CheckRowHighlight import make_context
from CheckSystemName import Simulator, SliceableMemory, get_registers, PC, SP, D, E, put
from PackedResourceCodec import decode

ROOT = Path(__file__).resolve().parents[3]


def separator_paths(code):
    """Все собственные пути обычного возврата, дочерние CALL возвращаются по своим договорам."""
    body = {pc: row for pc, row in code.items() if 0xE6AB <= pc < 0xE6F6}
    stores = {}
    for pc, row in body.items():
        if row['operation'] in ('LD A,#2D', 'LD A,#2F'):
            following = pc + len(bytes.fromhex(row['hex']))
            assert body[following]['operation'] == 'LD (DE),A'
            stores[following] = (pc, row['operation'])
    assert len(stores) == 3
    bits = {pc: 1 << index for index, pc in enumerate(sorted(stores))}

    def walk(marked):
        pending, seen, exits = [(0xE6AB, 0)], set(), set()
        while pending:
            pc, mask = pending.pop()
            if (pc, mask) in seen:
                continue
            seen.add((pc, mask))
            row = body[pc]
            mask |= marked.get(pc, 0)
            operation = row['operation']
            following = pc + len(bytes.fromhex(row['hex']))
            if operation == 'RET':
                exits.add(mask)
            elif operation.startswith('JR NZ,#'):
                pending.extend(((int(operation.rsplit('#', 1)[1], 16), mask), (following, mask)))
            else:
                # Проверка отсутствия иных передач, которые могли бы обойти запись разделителя.
                assert not operation.startswith(('JP ', 'JR ', 'RET ', 'DJNZ ', 'RST '))
                if operation.startswith('CALL '):
                    assert operation in ('CALL #A390', 'CALL #E6F6')
                pending.append((following, mask))
        return exits, len(seen)

    exits, states = walk(bits)
    assert exits == {7}
    # Отрицательный контроль, пропуск любого обязательного события нарушает полную маску возврата.
    for omitted in bits:
        assert walk({pc: bit for pc, bit in bits.items() if pc != omitted})[0] != {7}
    return dict(separator_stores=[dict(PC=pc, value=0x2D if value[1] == 'LD A,#2D' else 0x2F)
                                  for pc, value in sorted(stores.items())], abstract_states=states,
        every_normal_return_executes_all_three_stores=True, omitted_store_controls_rejected=3,
        callee_normal_return_and_forward_only_decimal_output_required=True,
        IRQ_and_external_buffer_writers_excluded=True)


def compare_archived_name_format(current):
    """Сравнение архивного тела и таблицы префиксов, без исполнения старого CALL."""
    assert sha256(ARCHIVE.read_bytes()).hexdigest() == ARCHIVE_SHA256
    with ZipFile(ARCHIVE) as archive:
        origin, old, _ = read_entry(archive.read('awk6.trd'), b'KARTA   C')
    assert origin == 0xC000
    start, stop = 0xE6AB, 0xE779
    old_bytes = old[start - origin:stop - origin]
    new_bytes = current[start - origin:stop - origin]
    differences = [
        (start + index, before, after)
        for index, (before, after) in enumerate(zip(old_bytes, new_bytes))
        if before != after
    ]
    assert len(old_bytes) == len(new_bytes) == stop - start
    assert differences == [(0xE6B3, 0x88, 0x90), (0xE6B4, 0xA4, 0xA3)]
    assert old[0xE6B2 - origin] == new_bytes[0xE6B2 - start] == 0xCD
    return dict(member='awk6.trd', file='KARTA.C', address_range=[start, stop - 1],
                compared_bytes=len(old_bytes), differences=differences,
                prefix_bytes=87, decimal_formatter_bytes=44,
                archived_prefix_call_target=0xA488, current_prefix_call_target=0xA390)


def inspect_archived_prefix_helper(disk, station_data, current_map, current_preview):
    references = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    archive_inventory = json.loads((references / 'Manifest.json').read_bytes())
    with ZipFile(ARCHIVE) as archive:
        awk6 = archive.read('awk6.trd')
    origin, old_map, _ = read_entry(awk6, b'KARTA   C')
    preview_origin, old_preview, _ = read_entry(awk6, b'D3D     C')
    assert origin == preview_origin == 0xC000

    calls = []
    for member, old, current, sites in (
            ('KARTA.C', old_map, current_map, (0xE6B2,)),
            ('D3D.C', old_preview, current_preview, (0xE135, 0xE166))):
        for pc in sites:
            offset = pc - origin
            assert old[offset:offset + 3] == bytes.fromhex('cd88a4')
            assert current[offset:offset + 3] == bytes.fromhex('cd90a3')
            calls.append(dict(member=member, PC=pc, archived=0xA488, current=0xA390))

    lines = next(row for row in load_sources()[0]
                 if row['member'] == 'awk6.trd' and row['name'] == 'DOPPROC a')['content'].split(b'\r')
    assert lines[586] == b'FLIST'
    assert lines[590] == b'RAZD\x06\x88\x05 \x06\x83\x03~,ET'
    assert lines[591] == b'\x06\x8c\x03T:\x050\x03z:\x053\x03\x93,$-3'

    helper = station_data[0x4390:0x43A1]
    assert helper == bytes.fromhex('d5c53c5f06ff3e0aedb11dc298a3c1d1c9')
    shape = re.compile(re.escape(helper[:12]) + b'(..)' + re.escape(helper[14:]), re.S)

    def find(data):
        # Вход вычисляется по цели JP NZ назад на CPIR, чей адрес на 8 байтов выше входа.
        return [dict(offset=match.start(), entry=int.from_bytes(match[1], 'little') - 8)
                for match in shape.finditer(data)]

    control = helper[:12] + bytes.fromhex('90a4') + helper[14:]
    assert find(control) == [dict(offset=0, entry=0xA488)] and not find(control[:-1])
    images = [('original.trd', disk)]
    for entry in archive_inventory['archives']:
        path = ROOT / entry['path']
        assert sha256(path.read_bytes()).hexdigest() == entry['sha256']
        with ZipFile(path) as archive:
            for member in entry['members']:
                name = member['name']
                if name.lower().endswith(('.trd', '.scl')):
                    data = archive.read(name)
                    assert sha256(data).hexdigest() == member['sha256']
                    images.append((name, data))
    scans = []
    for name, data in images:
        streams = list(iter_packed_streams(data))
        packed = [dict(stream_offset=offset, codec=codec, matches=found)
                  for offset, codec, expanded in streams if (found := find(expanded))]
        scans.append(dict(name=name, direct=find(data), packed=packed, decoded_streams=len(streams)))
    assert len(scans) == 12 and sum(row['decoded_streams'] for row in scans) == 144
    assert {row['name']: row['direct'] for row in scans if row['direct']} == {
        'original.trd': [dict(offset=0x19190, entry=0xA390)],
        'AWAK_SDC.SCL': [dict(offset=0x7221, entry=0xA390)],
    }
    assert all(not row['packed'] for row in scans)
    return dict(calls=calls, source_name='FLIST', source_file='awk6.trd:DOPPROC.a', source_lines=[587, 592],
                source_line_hex=[line.hex() for line in lines[586:592]], helper_shape=helper.hex(),
                wildcard_internal_branch_bytes=[12, 13], relocated_positive_control=True,
                scans=scans, historical_target_body_proved=False)


def inspect_packed_names(disk, identity_rows, resource):
    stems = []
    for row in identity_rows[2:10]:
        surname = row['name'].split()[-1].lower()
        if surname in ('покровский', 'опорский'):
            surname = surname[:-2]
        stems.extend((surname, row['system'].lower()))
    needles = [value.encode('cp866') for value in stems]
    control = resource.decode('cp866').lower().encode('cp866')
    assert len(set(needles)) == 16 and all(control.count(needle) == 1 for needle in needles)
    with ZipFile(ARCHIVE) as archive:
        images = [('original.trd', disk), *((name, archive.read(name))
                   for name in sorted(archive.namelist()) if name.endswith('.trd'))]
    scans = []
    for name, image in images:
        streams, rejected = [], 0
        for marker in re.finditer(rb'HR|hr21', image):
            position = marker.start()
            old = marker[0] == b'hr21'
            field = position + (4 if old else 2)
            expanded = int.from_bytes(image[field:field + 2], 'little')
            packed = int.from_bytes(image[field + 2:field + 4], 'little')
            end = position + packed + (8 if old else 0)
            if not (7 <= expanded <= 65535 and packed >= 15 and end <= len(image)):
                rejected += 1
                continue
            try:
                data = decode_hr21(image[position:end]) if old else decode(image[position:end], image[end:end+2])['data']
            except (AssertionError, IndexError, ValueError):
                rejected += 1
                continue
            assert len(data) == expanded
            normalized = data.decode('cp866').lower().encode('cp866')
            matches = [stem for stem, needle in zip(stems, needles, strict=True) if needle in normalized]
            assert not matches, (name, position, matches)
            streams.append(dict(offset=position, codec=marker[0].decode('ascii'),
                                decoded_bytes=len(data), decoded_sha256=sha256(data).hexdigest()))
        scans.append(dict(image=name, streams=streams, rejected_header_candidates=rejected))
    assert [len(row['streams']) for row in scans] == [35, 5, 3, 0, 0, 19, 16]
    assert sum(stream['decoded_bytes'] for scan in scans for stream in scan['streams']) == 612935
    return dict(case_insensitive_CP866_fragments=stems, original_NABONS_positive_controls=len(needles),
                total_successful_streams=78, total_decoded_bytes=612935, matches=0, images=scans,
                other_formats_or_rendered_pixels_scanned=False)


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    _, source, banks = make_context()
    entry = entries[7]
    assert bytes(source) == disk[entry['offset']:entry['offset'] + len(source)]
    prefixes = bytes(source[0x2722:0x2779]).split(bytes([10]))
    assert prefixes[-1] == b'' and len(prefixes) == 17
    prefixes = prefixes[:-1]
    identity_bytes = (reports / 'MapCharacterTextIdentityVerification.json').read_bytes()
    identity = json.loads(identity_bytes)
    resource = (ROOT / identity['current_resource']).read_bytes()
    assert sha256(resource).hexdigest() == identity['current_resource_sha256']
    rows = []
    for row in identity['rows']:
        offset = row['original_disk_offset']
        raw = bytes.fromhex(row['bytes_hex'])
        assert disk[offset:offset + len(raw)] == raw
        name, system = raw.rstrip(bytes([13, 10])).split(bytes([2]))
        assert system.decode('cp866') == row['system']
        rows.append(dict(text_row=row['text_row'], system=system.decode('cp866'),
                         matches_current_prefix=system in prefixes,
                         contains_full_name_separators=b'-' in system and b'/' in system))
    assert len(rows) == 16
    assert not any(row['matches_current_prefix'] or row['contains_full_name_separators'] for row in rows)
    # Проверка исходного нулевого ключа, именно такие ключи сохранены в восьми дополнительных слотах.
    station = entries[4]
    keys = disk[station['offset'] + 0x397B:station['offset'] + 0x39A3]
    codes = disk[station['offset'] + 0x39A3:station['offset'] + 0x39AE]
    assert keys[8:] == bytes(32) and codes[2:10] == bytes([1]) * 8
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {row['address']: row for region in json.loads(flow_bytes) for row in region['instructions']
            if region['name'] == 'Map' and 0xE6AB <= row['address'] < 0xE722
            or region['name'] == 'Station' and 0xA390 <= row['address'] < 0xA3A1}

    def generate_name(first, second):
        memory = SliceableMemory(banks=[bytearray(bank) for bank in banks], out7ffd=0x11)
        cpu = Simulator(memory)
        cpu.registers[:] = get_registers(dict(SP=0x7FFE, HL=first, DE=second, BC=0,
                                              IX=0x2468, IY=0x5C3A), None, False)
        put(memory, 0x7FFE, [255, 63])
        cpu.registers[PC] = 0xE6AB
        instructions = 0
        while cpu.registers[PC] != 0x3FFF:
            assert instructions < 3000
            row = code[cpu.registers[PC]]
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw == bytes(memory[row['address']:row['address'] + len(raw)])
            cpu.run()
            instructions += 1
        assert cpu.registers[SP] == 0x8000
        end = cpu.registers[D] * 256 + cpu.registers[E]
        generated = bytes(memory[0x630B:end + 1])
        assert generated[-1:] == b'\n'
        return generated, instructions

    generated, instructions = generate_name(0, 0)
    assert generated.startswith(prefixes[0] + b'-') and generated[-1] == 10
    assert b'/' in generated
    assert generated[:-1].decode('cp866') == 'Алфа-0/0-А'
    assert all(row['system'] != generated[:-1].decode('cp866') for row in rows)

    # Для двух нынешних форматов читается первый четырёхбайтовый ключ каждой физической копии.
    source_map_bytes = (reports / 'SourceMap.json').read_bytes()
    first_key_sources = []
    names = {(0, 0): (generated, instructions)}
    for item in json.loads(source_map_bytes):
        if item['slot'] not in {4, *range(11, 17)}:
            continue
        kind = Path(item['path']).stem
        if kind not in ('MapAuxiliaryPoints', 'MissionOffer'):
            continue
        offset = entries[item['slot']]['offset'] + item['offset']
        raw = disk[offset:offset + 4]
        key = (int.from_bytes(raw[:2], 'little'), int.from_bytes(raw[2:], 'little'))
        if key not in names:
            names[key] = generate_name(*key)
        name, steps = names[key]
        first_key_sources.append(dict(slot=item['slot'], path=item['path'], kind=kind,
                                      disk_offset=offset, key=list(key), name=name[:-1].decode('cp866'),
                                      name_hex=name.hex(), CPU_instructions=steps))
    assert len(first_key_sources) == 14
    assert {(item['slot'], item['kind']) for item in first_key_sources} == {
        (slot, kind) for slot in (4, *range(11, 17)) for kind in ('MapAuxiliaryPoints', 'MissionOffer')}
    assert all(item['key'] == ([0, 0] if item['slot'] == 15 else [0x4B39, 0x0006])
               for item in first_key_sources)
    assert names[0x4B39, 0x0006][0][:-1].decode('cp866') == 'Эта-11/64-А'
    assert all(item['name'] not in {row['system'] for row in rows} for item in first_key_sources)
    # Проверка физических байтов всего собственного графа, а не только нулевого CPU-профиля.
    for pc, row in code.items():
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
    separators = separator_paths(code)
    assert all('/' not in row['system'] for row in rows)

    def original_file(slot):
        entry = entries[slot]
        return disk[entry['offset']:entry['offset'] + entry['length']]

    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], identity_report_sha256=sha256(identity_bytes).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), executed_instructions_physically_verified=True,
        full_name_separator_paths=separators,
        archived_name_format=compare_archived_name_format(bytes(source)),
        archived_prefix_helper=inspect_archived_prefix_helper(disk, original_file(4), bytes(source), original_file(6)),
        packed_character_name_scan=inspect_packed_names(disk, identity['rows'], resource),
        current_prefixes=[value.decode('cp866') for value in prefixes], subscriber_systems=rows,
        zero_key_slots=list(range(2, 10)), zero_key_name_hex=generated.hex(),
        zero_key_name=generated[:-1].decode('cp866'), CPU_instructions=instructions,
        initial_marker_and_offer_keys=first_key_sources, distinct_keys_executed=len(names),
        source_map_sha256=sha256(source_map_bytes).hexdigest(),
        name_format_is_not_a_character_slot_binding=True,
        alternative_naming_contexts_or_future_slot_writers_exhausted=False,
        gameplay_entities_established=False, CPU_execution=True, IRQ_executed=False,
        assembly_executed=False, native_execution=False)
    (reports / 'CharacterSystemNameCompatibilityVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(result['zero_key_name'], len(rows), 'subscriber systems compared')
    return result


if __name__ == '__main__':
    check()
