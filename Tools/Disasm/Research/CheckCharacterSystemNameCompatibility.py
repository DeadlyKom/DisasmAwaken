"""Текущая кодировка имён KARTA и система в строках абонентов.

Документация: ../../../Docs/AuxiliaryMapPoints.md#названия-систем-абонентов-и-текущая-karta
"""
from collections import defaultdict
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE, ARCHIVE_SHA256, load_sources
from CheckControlsArchivedHyperEffect import read_entry
from CheckControlsAuthorDemoHyperJump import unpack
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


def inspect_name_key_multiplicity(prefixes, generate_name):
    """Считает, сколько сырых ключей может дать одну LF-строку."""
    assert len(prefixes) == len(set(prefixes)) == 16
    assert all(b'-' not in prefix and b'/' not in prefix and b'\n' not in prefix for prefix in prefixes)

    def pack(prefix, first_number, second_number, letter, low):
        h = (second_number & 0xF0) | (first_number & 0x0F)
        d = (letter << 4) | (second_number & 0x0F)
        e = (first_number & 0xF0) | prefix
        return ((h << 8) | low, (d << 8) | e)

    digits_to_values = {}
    for number in range(256):
        generated, _ = generate_name(*pack(0, number, number, 0, 0))
        prefix, digits, ending = generated.split(b'-')
        left, right = digits.split(b'/')
        assert prefix == prefixes[0] and left == right and left.isdigit()
        assert ending == b'\x80\n'
        digits_to_values.setdefault(left, []).append(number)
    collisions = {digits.decode('ascii'): values for digits, values in digits_to_values.items() if len(values) > 1}
    assert collisions == {str(prefix + unit): [prefix + unit, prefix * 10 + unit]
                          for prefix in (10, 20) for unit in range(10)}
    singleton_digits, ambiguous_digits = len(digits_to_values) - len(collisions), len(collisions)
    letters = 16
    choices = len(prefixes) * letters
    distribution = {256: choices * singleton_digits ** 2,
                    512: choices * 2 * singleton_digits * ambiguous_digits,
                    1024: choices * ambiguous_digits ** 2}
    assert sum(count * keys for keys, count in distribution.items()) == 2 ** 32

    examples = []
    for label, prefix, first_number, second_number, letter, low in (
            ('initial', 6, 11, 64, 0, 0x39),
            ('same_name_compact_decimal', 6, 101, 64, 0, 0x39),
            ('same_name_low_byte', 6, 11, 64, 0, 0),
            ('two_ambiguous_numbers', 6, 105, 209, 0, 0x39)):
        key = pack(prefix, first_number, second_number, letter, low)
        generated, _ = generate_name(*key)
        examples.append(dict(label=label, key=key, name=generated[:-1].decode('cp866')))
    assert examples[0]['key'] == (0x4B39, 0x0006) and examples[1]['key'] == (0x4539, 0x0066)
    assert len({row['name'] for row in examples[:3]}) == 1
    assert examples[3]['name'] == 'Эта-15/29-А'
    return dict(distinct_decimal_outputs=len(digits_to_values), decimal_aliases=collisions,
                full_string_count=sum(distribution.values()), key_counts_per_string=distribution,
                model_examples=examples, generated_byte_pairs_checked=256,
                all_keys_counted_by_independent_fields=True, full_key_domain_executed=False,
                game_reachability_of_alternatives_proved=False)


def invert_demo_system_names(rows):
    """Обратный поиск ключей генератора имён STAT.C по парам букв."""
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    with ZipFile(archives / 'ArchiveAwakenAuthor.zip') as archive:
        scl = archive.read('AWAKEN_D.SCL')
    origin = 0x6A00
    data = unpack(scl, 0x1C836)
    assert len(data) == 0x926B and scl[0x20CC0:0x20CCD] == b'STAT.C  C\x00\x6a\x6b\x92'
    bank = unpack(scl, 0x2C633)
    with ZipFile(archives / 'ArchiveCity53.zip') as archive:
        city = unpack(archive.read('CITY53.SCL'), 0x3D8EE)
    assert bank == city and len(bank) == 14662
    memory = bytearray(65536)
    memory[origin:origin + len(data)] = data
    memory[0x5FFE:0x6000] = b'\xff\x3f'
    bank_memory = bytearray(65536)
    bank_memory[0xC000:0xC000 + len(bank)] = bank
    bank_memory[0x5FFE:0x6000] = b'\xff\x3f'
    assert memory[0xE0C4:0xE0D8] == bytes.fromhex('7CAAABADD9E603C6024F21786ED97D834F7C8247')
    assert memory[0xE184:0xE187] == bytes.fromhex('3640C9')
    letters = bytes(memory[0x6EA1:0x6FA1])
    assert letters == bank_memory[0xC7A9:0xC8A9]
    body = bytes(memory[0xE0C4:0xE187])
    relocated = bytearray(body)
    operands = (11, 23, 65, 119, 173)
    for offset, before, after in ((operands[0], 0x6E78, 0xC780),
                                  *((offset, 0x6EA1, 0xC7A9) for offset in operands[1:])):
        assert relocated[offset:offset + 2] == before.to_bytes(2, 'little')
        relocated[offset:offset + 2] = after.to_bytes(2, 'little')
    assert relocated == bank_memory[0xD685:0xD685 + len(body)]
    pairs = []
    indices = defaultdict(list)
    for index in range(256):
        offset = (index & 0x7F) * 2
        pair = letters[offset:offset + 2]
        pairs.append(pair[::-1] if index & 0x80 else pair)
        indices[pairs[-1]].append(index)

    def name_for(high, low, d, e):
        prefix = pairs[(low + e) & 255] + pairs[(high + d) & 255]
        return (prefix + pairs[low] + pairs[high][:1])[:4 + ((high ^ low ^ d ^ e) & 3)]

    def accepted_sector(high, low):
        return (0x4A <= high < 0x4E and 0x36 <= low < 0x3A
                or 0x47 <= high < 0x4A and 0x34 <= low < 0x3B)

    editions = ((Simulator(memory), memory, 0xE0C4, 0x6E78),
                (Simulator(bank_memory), bank_memory, 0xD685, 0xC780))

    def check_cpu(first, second, expected):
        for cpu, ram, entry, buffer in editions:
            cpu.registers[:] = get_registers(dict(HL=first, DE=second, SP=0x5FFE), None, False)
            ram[buffer:buffer + 8] = b'\xCC' * 8
            cpu.run(start=entry, stop=0x3FFF)
            assert cpu.registers[SP] == 0x6000
            assert ram[buffer:buffer + 8] == (expected + b'\x40').ljust(8, b'\xCC')

    for index in range(256):
        check_cpu(0x4B38, index << 8 | index, name_for(0x4B, 0x38, index, index))
        first = (index << 8) | ((3 * index) & 255)
        second = (((5 * index) & 255) << 8) | ((7 * index) & 255)
        check_cpu(first, second, name_for(first >> 8, first & 255, second >> 8, second & 255))

    results, cpu_cases = [], 512
    all_keys = {}
    for row in rows:
        target = row['system'].upper().encode('cp866')
        assert 4 <= len(target) <= 7
        count, first_sample, inside = 0, [], []
        for sum_low, sum_high, high, low in product(indices[target[:2]], indices[target[2:4]], range(256), range(256)):
            d, e = (sum_high - high) & 255, (sum_low - low) & 255
            if name_for(high, low, d, e) != target:
                continue
            words = [high << 8 | low, d << 8 | e]
            packed_key = words[0] | words[1] << 16
            assert packed_key not in all_keys
            all_keys[packed_key] = row['text_row']
            count += 1
            if len(first_sample) < 8:
                first_sample.append(words)
            if accepted_sector(high, low):
                inside.append(words)
        examples = {tuple(words) for words in first_sample + inside}
        for first, second in sorted(examples):
            check_cpu(first, second, target)
            cpu_cases += 1
        results.append(dict(text_row=row['text_row'], system=row['system'], all_candidate_keys=count,
                            in_order_sector_domain=len(inside), candidate_sample=first_sample,
                            all_keys_in_order_sectors=inside, candidate_keys_checked_with_CPU=len(examples)))
    assert [row['all_candidate_keys'] for row in results] == [65536, 32768, 32768, 65536, 0, 128, 2048, 1280,
                                                              8, 128, 0, 0, 0, 256, 128, 128]
    assert [row['in_order_sector_domain'] for row in results] == [37, 18, 18, 37] + [0] * 12
    result = dict(archive='AWAKEN_D.SCL:STAT.C', original_program_sha256=sha256(data).hexdigest(),
                name_entry=0xE0C4, letter_table=0x6EA1, letter_table_sha256=sha256(letters).hexdigest(),
                CPU_profiles=cpu_cases, names=results, all_raw_four_byte_keys_covered_by_inversion=True,
                banked_name_entry=0xD685, banked_output_buffer=0xC780, banked_table=0xC7A9,
                same_banked_body_in_CITY53=True, banked_module_sha256=sha256(bank).hexdigest(),
                CPU_variant_executions=2 * cpu_cases,
                lexical_case_normalized=True, reachable_archive_keys_proved=False,
                current_slot_binding_proved=False, assembly_executed=False, native_execution=False)
    return result, body, operands, letters, all_keys


def literal_subscriber_search(identity_rows):
    queries = []
    codecs = ('cp866', 'cp1251', 'koi8-r', 'cp855', 'utf-8', 'utf-16-le', 'utf-16-be')
    for row in identity_rows[2:10]:
        surname = row['name'].split()[-1].lower()
        if surname in ('покровский', 'опорский'):
            surname = surname[:-2]
        queries.extend(((row['text_row'], 'surname', surname),
                        (row['text_row'], 'system', row['system'].lower())))
    assert len({query[2] for query in queries}) == 16
    patterns = {}
    for codec in codecs:
        alternatives = []
        for index, (_, _, value) in enumerate(queries):
            pattern = b''.join(b'(?:' + re.escape(letter.encode(codec)) + b'|'
                               + re.escape(letter.upper().encode(codec)) + b')' for letter in value)
            alternatives.append(f'(?P<q{index}>'.encode('ascii') + pattern + b')')
        patterns[codec] = re.compile(b'|'.join(alternatives))

    def scan(data):
        hits = []
        for codec, pattern in patterns.items():
            for match in pattern.finditer(data):
                row, field, value = queries[int(match.lastgroup[1:])]
                assert match[0].decode(codec).lower() == value
                hits.append(dict(codec=codec, row=row, field=field, offset=match.start(), length=len(match[0])))
        return hits

    # Проверяем смешанный регистр и позицию первого байта для каждой кодировки.
    for codec in codecs:
        for row, field, value in queries:
            probe = ''.join(letter.upper() if i % 2 else letter for i, letter in enumerate(value)).encode(codec)
            hits = [hit for hit in scan(b'\xFD' + probe + b'\xFD') if hit['codec'] == codec]
            assert hits == [dict(codec=codec, row=row, field=field, offset=1, length=len(probe))]
    return scan, codecs


def scan_demo_system_candidates(disk, inversion, body, operands, letters, all_keys, identity_rows):
    """Поиск полного ключа с исходным порядком байтов STAT.C и PSTARS."""
    keys = {}
    for row in inversion['names']:
        candidates = row['all_keys_in_order_sectors']
        if row['system'] == 'Ювегацз':
            assert row['all_candidate_keys'] == len(row['candidate_sample']) == 8
            candidates = row['candidate_sample']
        for first, second in candidates:
            raw = first.to_bytes(2, 'little') + second.to_bytes(2, 'little')
            assert raw not in keys
            keys[raw] = row['system']
    assert len(keys) == 118
    pattern = re.compile(b'(?=(' + b'|'.join(map(re.escape, keys)) + b'))')
    control = b'\xde\xad\xbe\xef'.join(keys)
    assert [match.start() for match in pattern.finditer(control)] == list(range(0, len(control), 8))

    # Те же слова могут храниться по осям либо находиться в двух непосредственных LD.
    placement_patterns = {}
    for raw, system in keys.items():
        first, second = raw[:2], raw[2:]
        for layout, sequence in (
            ('by_axis_high_then_low', bytes((raw[0], raw[2], raw[1], raw[3]))),
            ('by_axis_low_then_high', bytes((raw[2], raw[0], raw[3], raw[1]))),
            ('LD_HL_then_DE', b'\x21' + first + b'\x11' + second),
            ('LD_DE_then_HL', b'\x11' + second + b'\x21' + first),
        ):
            if sequence == raw:
                continue
            placement_patterns.setdefault(sequence, []).append((layout, system, raw.hex()))
    placement_regex = {
        width: re.compile(b'(?=(' + b'|'.join(re.escape(sequence) for sequence in placement_patterns
                                             if len(sequence) == width) + b'))')
        for width in (4, 6)
    }

    def scan_placements(image):
        return [dict(offset=match.start(), bytes=match[1].hex(), layout=layout, system=system, key_hex=key)
                for expression in placement_regex.values() for match in expression.finditer(image)
                for layout, system, key in placement_patterns[match[1]]]

    placement_control = b'\xFF'.join(placement_patterns)
    observed_placements = {(hit['layout'], hit['system'], hit['key_hex']) for hit in scan_placements(placement_control)}
    assert observed_placements == {tuple(item) for alternatives in placement_patterns.values() for item in alternatives}

    def physical_name_matches(image):
        matches = {}
        for offset in range(len(image) - 3):
            key = int.from_bytes(image[offset:offset + 4], 'little')
            if key in all_keys:
                matches[offset] = all_keys[key]
        adjacent = [dict(offset=offset, text_rows=[row, matches[offset + 4]])
                    for offset, row in matches.items() if offset + 4 in matches]
        return matches, adjacent

    # Соседние записи сохраняют исходный порядок слов обеих пар.
    samples = [inversion['names'][row]['candidate_sample'][0] for row in (0, 1, 2, 3, 5, 6)]
    control_rows = b'\xA7' + b''.join(word.to_bytes(2, 'little') for pair in samples for word in pair)
    control_matches, control_pairs = physical_name_matches(control_rows)
    assert [control_matches[offset] for offset in range(1, len(control_rows), 4)] == [0, 1, 2, 3, 5, 6]
    assert len(control_pairs) >= 5
    assert not physical_name_matches(control_rows[:4])[0]

    references = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    inventory = json.loads((references / 'Manifest.json').read_bytes())
    scanned = []
    scan_literal_names, literal_codecs = literal_subscriber_search(identity_rows)
    variants = []
    relocatable = {index + byte for index in operands for byte in (0, 1)}
    signature = re.compile(b''.join(b'.' if i in relocatable else re.escape(bytes((b,)))
                                    for i, b in enumerate(body)), re.S)

    def scan(image, name, origin, chain=()):
        hits = [dict(system=keys[m[1]], offset=m.start(), key_hex=m[1].hex()) for m in pattern.finditer(image)]
        all_matches, adjacent = physical_name_matches(image)
        scanned.append(dict(member=name, archive=origin, stream_offsets=list(chain), bytes=len(image),
                            sha256=sha256(image).hexdigest(), hits=hits,
                            alternate_key_placements=scan_placements(image),
                            literal_subscriber_hits=scan_literal_names(image),
                            all_compatible_key_hits=[dict(offset=offset, key_hex=image[offset:offset + 4].hex(),
                                                          text_row=row) for offset, row in all_matches.items()],
                            adjacent_compatible_keys=adjacent))
        formatters = [match.start() for match in signature.finditer(image)]
        tables = [match.start() for match in re.finditer(re.escape(letters), image)]
        if formatters or tables:
            variants.append(dict(member=name, stream_offsets=list(chain), formatters=formatters, tables=tables))
        if len(chain) < 3:
            for offset, _, data in iter_packed_streams(image):
                scan(data, name, origin, (*chain, offset))

    scan(disk, 'original.trd', None)
    for entry in inventory['archives']:
        path = ROOT / entry['path']
        assert sha256(path.read_bytes()).hexdigest() == entry['sha256']
        with ZipFile(path) as archive:
            for member in entry['members']:
                name = member['name']
                if name.lower().endswith(('.trd', '.scl')):
                    data = archive.read(name)
                    assert sha256(data).hexdigest() == member['sha256']
                    scan(data, name, path.name)
    raw_count = sum(not row['stream_offsets'] for row in scanned)
    packed_count = sum(len(row['stream_offsets']) == 1 for row in scanned)
    nested_count = len(scanned) - raw_count - packed_count
    assert (raw_count, packed_count, nested_count) == (12, 144, 25)
    literal_totals = defaultdict(int)
    for item in scanned:
        for hit in item['literal_subscriber_hits']:
            literal_totals[item['member'], len(item['stream_offsets']), hit['codec']] += 1
    assert dict(literal_totals) == {
        ('original.trd', 0, 'cp866'): 16,
        ('AWAK_SDC.SCL', 0, 'cp866'): 16,
        ('AWAKEN_D.SCL', 1, 'cp866'): 16,
        ('awk2.trd', 0, 'cp866'): 6,
        ('awk5.trd', 0, 'cp1251'): 2,
        ('awk6.trd', 0, 'cp866'): 16,
    }
    alternate_hits = [hit for item in scanned for hit in item['literal_subscriber_hits'] if hit['codec'] != 'cp866']
    assert [(hit['row'], hit['field'], hit['offset']) for hit in alternate_hits] == [
        (3, 'system', 0x17C28), (3, 'system', 0x31A5C)]
    with ZipFile(ARCHIVE) as archive:
        older = archive.read('awk5.trd')
    for hit, slot, key in zip(alternate_hits, (6, 20), (b'LIMELIG C', b'EFECT2  C'), strict=True):
        header = older[slot * 16:(slot + 1) * 16]
        assert header[:9] == key
        start = (16 * header[15] + header[14]) * 256
        end = start + int.from_bytes(header[11:13], 'little')
        offset = hit['offset']
        assert start <= offset < offset + hit['length'] <= end
        hit['owner'] = dict(slot=slot, file_name=key[:8].rstrip().decode('ascii') + '.C', file_offset=offset - start)
        hit['surrounding_bytes_hex'] = older[offset - 8:offset + hit['length'] + 8].hex()
    assert not any(row['hits'] for row in scanned)
    assert variants == [dict(member=name, stream_offsets=[packed], formatters=[formatter], tables=[table])
                        for name, packed, formatter, table in (('AWAKEN_D.SCL', 0x1C836, 0x76C4, 0x4A1),
                                                               ('AWAKEN_D.SCL', 0x2C633, 0x1685, 0x7A9),
                                                               ('CITY53.SCL', 0x3D8EE, 0x1685, 0x7A9))]
    target = [(row['member'], hit) for row in scanned for hit in row['all_compatible_key_hits']
              if hit['text_row'] == 7]
    assert target == [
        ('original.trd', dict(offset=0x1A95B, key_hex='01ae77d9', text_row=7)),
        ('AWAK_SDC.SCL', dict(offset=0x89EC, key_hex='01ae77d9', text_row=7)),
    ]
    trd_header = disk[4 * 16:5 * 16]
    assert trd_header[:9] == b'STATIONFC'
    trd_station = 256 * (trd_header[15] * 16 + trd_header[14])
    with ZipFile(references / 'ArchiveAwakenSDC.zip') as archive:
        scl = archive.read('AWAK_SDC.SCL')
    assert scl[:8] == b'SINCLAIR' and sum(scl[:-4]) == int.from_bytes(scl[-4:], 'little')
    first_member = 9 + 14 * scl[8]
    assert scl[23:37] == trd_header[:14]
    scl_station = first_member + 256 * scl[22]
    file_offset = 0x5B5B
    instructions = bytes.fromhex('e601 ae 77 d9')
    for image, station_offset, (_, hit) in zip((disk, scl), (trd_station, scl_station), target):
        physical = station_offset + file_offset
        assert physical == hit['offset']
        assert image[physical - 1:physical + 4] == instructions
    flow = json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    glyph_tail = [row for region in flow if region['name'] == 'Station' for row in region['instructions']
                  if 0xBB5A <= row['address'] <= 0xBB5E]
    assert [(row['slot'], row['offset'], row['hex']) for row in glyph_tail] == [
        (4, file_offset - 1, 'e601'), (4, file_offset + 1, 'ae'),
        (4, file_offset + 2, '77'), (4, file_offset + 3, 'd9'),
    ]
    source_map = json.loads((ROOT / 'Tools/Disasm/Reports/SourceMap.json').read_bytes())
    owner, = [row for row in source_map if row['slot'] == 4 and row['offset'] <= file_offset - 1
              and file_offset + 4 <= row['offset'] + row['length']]
    assert owner['path'] == 'Source/Station/DrawGlyphEdge7.asm' and owner['kind'] == 'code'
    alternate_layout_hits = defaultdict(int)
    for layout, _, _ in observed_placements:
        alternate_layout_hits[layout] = 0
    for item in scanned:
        for hit in item['alternate_key_placements']:
            alternate_layout_hits[hit['layout']] += 1
    return dict(keys_checked=len(keys), all_order_sector_candidate_keys_checked=110,
                literal_subscriber_codecs=literal_codecs, literal_mixed_case_controls=16 * len(literal_codecs),
                literal_subscriber_totals=[dict(member=member, stream_depth=depth, codec=codec, hits=count)
                                           for (member, depth, codec), count in sorted(literal_totals.items())],
                all_yuvegatsz_candidate_keys_checked=8, raw_images=raw_count,
                decoded_streams=packed_count, nested_streams=nested_count, scans=scanned,
                alternate_key_layout_controls=len(observed_placements),
                alternate_key_layout_hits=dict(sorted(alternate_layout_hits.items())),
                all_compatible_keys_checked=len(all_keys),
                all_compatible_key_hit_count=sum(len(row['all_compatible_key_hits']) for row in scanned),
                adjacent_compatible_key_pair_count=sum(len(row['adjacent_compatible_keys']) for row in scanned),
                confirmed_executable_occurrence=dict(text_row=7, source=owner['path'], file_offset=file_offset,
                    hits=[dict(member=name, **hit) for name, hit in target], instructions=glyph_tail),
                exact_letter_table_and_address_normalized_formatter_matches=variants,
                formatter_signature_bytes=len(body), relocation_operand_offsets=operands,
                control_key_matches=len(keys), runtime_constructed_keys_exhausted=False,
                current_slot_binding_proved=False)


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

    inversion, demo_body, demo_operands, demo_letters, all_demo_keys = invert_demo_system_names(rows)
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], identity_report_sha256=sha256(identity_bytes).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), executed_instructions_physically_verified=True,
        full_name_separator_paths=separators,
        archived_name_format=compare_archived_name_format(bytes(source)),
        demo_system_name_inversion=inversion,
        demo_candidate_physical_scan=scan_demo_system_candidates(
            disk, inversion, demo_body, demo_operands, demo_letters, all_demo_keys, identity['rows']),
        archived_prefix_helper=inspect_archived_prefix_helper(disk, original_file(4), bytes(source), original_file(6)),
        packed_character_name_scan=inspect_packed_names(disk, identity['rows'], resource),
        current_prefixes=[value.decode('cp866') for value in prefixes], subscriber_systems=rows,
        zero_key_slots=list(range(2, 10)), zero_key_name_hex=generated.hex(),
        zero_key_name=generated[:-1].decode('cp866'), CPU_instructions=instructions,
        initial_marker_and_offer_keys=first_key_sources, distinct_keys_executed=len(names),
        name_key_multiplicity=inspect_name_key_multiplicity(prefixes, generate_name),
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
