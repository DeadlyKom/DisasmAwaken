"""Поиск машинных таблиц шаблонов станции со свободным младшим байтом конца.

Документация: ../../../Docs/ActionSpawnPhysicalRows.md#машинные-копии-с-произвольным-младшим-байтом
"""
from hashlib import sha256
import json
import re
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE, ARCHIVE_SHA256, load_sources
from CheckControlsArchivedHyperEffect import read_entry
from CheckMissionOfferArchivePresence import iter_packed_streams
from CheckStationFlightCycle import DISK, ENTRIES, ROOT, payload


MODEL_OFFSETS = tuple(range(0xC8, 0xF5, 4))
CURRENT_TABLE_OFFSET = 0x77C3 - 0x6000 + 0x23D
ROW_WITH_END = 10
PATTERN = re.compile(b'(?=(' + b''.join(b'.{6}' + re.escape(bytes([model])) + b'..\x80'
                                      for model in MODEL_OFFSETS) + b'))', re.S)
PARTIAL_ROWS = 6
MODEL_CLASS = b'[' + re.escape(bytes(MODEL_OFFSETS)) + b']'
PARTIAL_PATTERN = re.compile(b'(?=(' + (b'.{6}' + MODEL_CLASS + b'..\x80') * PARTIAL_ROWS + b'))', re.S)
# Остаток цикла после создания, шаг IX и адрес повторного входа могут различаться.
LOOP_TAIL = re.compile(rb'\x01(..)\xdd\x09\xdd\x7e\x01\xfe\x80\xc1\xd1\xe1\xc8\xc3(..)', re.S)


def scan(data):
    results = []
    for match in PATTERN.finditer(data):
        body = match[1]
        rows = [body[offset:offset + ROW_WITH_END]
                for offset in range(0, len(body), ROW_WITH_END)]
        results.append(dict(offset=match.start(),
                            sha256=sha256(body).hexdigest(),
                            first_row=rows[0].hex(), last_row=rows[-1].hex(),
                            low_bytes=[row[8] for row in rows],
                            differing_rows=[list(row) for row in rows if row[:6] != bytes(6)
                                            or row[7] != 0 or row[8] != 0xFF]))
    return results


def scan_relaxed(data):
    windows = []
    for match in PARTIAL_PATTERN.finditer(data):
        rows = match[1]
        models = rows[6::ROW_WITH_END]
        if len(set(models)) != PARTIAL_ROWS:
            continue
        windows.append(dict(offset=match.start(), selectors=list(models),
                            low_bytes=list(rows[8::ROW_WITH_END])))
    tails = [dict(offset=match.start(), row_step=int.from_bytes(match[1], 'little'),
                  next_entry=int.from_bytes(match[2], 'little'))
             for match in LOOP_TAIL.finditer(data)]
    return dict(partial_windows=windows, loop_tails=tails)


def image_result(data):
    streams = list(iter_packed_streams(data))
    packed = []
    relaxed_packed = []
    for offset, codec, decoded in streams:
        results = scan(decoded)
        relaxed = scan_relaxed(decoded)
        if any(relaxed.values()):
            relaxed_packed.append(dict(stream_offset=offset, codec=codec, **relaxed))
        if results:
            packed.append(dict(stream_offset=offset, codec=codec, matches=results,
                               sha256=sha256(decoded).hexdigest()))
    return dict(sha256=sha256(data).hexdigest(), checked_streams=len(streams),
                direct=scan(data), decoded=packed,
                relaxed_direct=scan_relaxed(data), relaxed_decoded=relaxed_packed)


def inspect_author_tail(action):
    sources, _, _ = load_sources()
    marker = re.compile(rb'(?<![A-Z0-9_])(?:#80FF|33023|%1000000011111111)(?![A-Z0-9_])', re.I)
    occurrences = []
    for source in sources:
        for number, line in enumerate(source['content'].split(b'\r'), 1):
            if marker.search(line):
                occurrences.append((source['member'], source['slot'], number, line))
    objgener = next(row for row in sources if row['member'] == 'awk1.trd' and row['slot'] == 32)
    lines = objgener['content'].split(b'\r')
    labels = [lines.index(f'ST{index}k'.encode('ascii')) + 1 for index in range(1, 17)]
    assert occurrences == [('awk1.trd', 32, line + 3, b'\x06\x8c\x05h\x06\x83#80FF') for line in labels]
    # Десятичный шаг 8, IX плюс BC, чтение второго байта и проверка #80.
    tail = lines[220:228]
    assert tail == [b'\x06\x8c\x05 \x06\x83\x03\x8a,8', b'\x06\x8c\x05%\x06\x82\x03\x8d,\x05\x8a',
                    b'\x06\x8c\x05 \x06\x83\x03~,\x03\x83+1)', b'\x06\x8c\x05,\x06\x83#80', b'NNN2',
                    b'\x06\x8c\x05.\x06\x82\x03\x8a,\x03\x8b,\x05\x8c', b'\x06\x8c\x05\xaa', b'\x06\x8c\x053\x06\x83GS99']
    current = action[0x7935 - 0x6000 + 0x23D:0x7946 - 0x6000 + 0x23D]
    assert current == bytes.fromhex('010800 dd09 dd7e01 fe80 c1d1e1 c8 c3a178')
    return dict(archive_sha256=ARCHIVE_SHA256, recognized_text_sources=len(sources),
                member=objgener['member'], slot=objgener['slot'], source_sha256=sha256(objgener['content']).hexdigest(),
                marker_lines=[row[2] for row in occurrences], tail_lines=[221, 228],
                tail_record_hex=[line.hex() for line in tail], current_tail=current.hex(),
                separate_low_byte_meaning_established=False)


def compare_selector_tables(action):
    with ZipFile(ARCHIVE) as archive:
        _, archived, _ = read_entry(archive.read('awk5.trd'), b'SP      C')

    def read_templates(data, table_address, file_bias, table_end):
        start = table_address + file_bias
        data_start = table_address + 32
        templates = []
        for index in range(16):
            address = int.from_bytes(data[start + 2 * index:start + 2 * index + 2], 'little')
            assert data_start <= address < table_end
            cursor = address + file_bias
            rows = []
            while cursor + ROW_WITH_END <= table_end + file_bias:
                row = data[cursor:cursor + 8]
                rows.append(row.hex())
                cursor += 8
                if data[cursor + 1] == 0x80:
                    templates.append(dict(address=address, rows=rows, end=data[cursor:cursor + 2].hex(),
                                          end_address=cursor - file_bias))
                    break
            else:
                raise AssertionError('Не найден ограничитель шаблона внутри физической таблицы')
        return templates

    old = read_templates(archived, 0x760A, 0x23D - 0x6000, 0x76BE)
    current = read_templates(action, 0x7799, 0x23D - 0x6000, 0x7859)
    assert len({row['address'] for row in old}) == 14
    assert len({row['address'] for row in current}) == 16
    assert all(row['end'] == 'ff80' for row in old + current)
    mappings = []
    for index, (before, after) in enumerate(zip(old, current, strict=True)):
        old_indices = [previous for previous, row in enumerate(old)
                       if (row['rows'], row['end']) == (after['rows'], after['end'])]
        mappings.append(dict(index=index, archived=before, current=after,
                             current_body_found_at_archived_indices=old_indices))
    same_index_matches = [row['index'] for row in mappings
                          if row['index'] in row['current_body_found_at_archived_indices']]
    unmatched = [row['index'] for row in mappings if not row['current_body_found_at_archived_indices']]
    assert not same_index_matches and unmatched == [1, 5, 11, 14]
    return dict(archived_file_sha256=sha256(archived).hexdigest(), mappings=mappings,
                same_index_matches=same_index_matches, unmatched_current_indices=unmatched,
                matched_current_bodies=len(mappings) - len(unmatched))


def inspect():
    action = payload(17)
    span = ROW_WITH_END * len(MODEL_OFFSETS)
    current = action[CURRENT_TABLE_OFFSET:CURRENT_TABLE_OFFSET + span]
    original_rows = scan(current)
    assert len(original_rows) == 1 and not original_rows[0]['differing_rows']
    modified = bytearray(current)
    for index in range(len(MODEL_OFFSETS)):
        base = index * ROW_WITH_END
        modified[base] = 0x9A
        modified[base + 7] = 0xFE
        modified[base + 8] = index
    test = scan(modified)
    assert len(test) == 1 and test[0]['low_bytes'] == list(range(len(MODEL_OFFSETS)))
    assert len(test[0]['differing_rows']) == len(MODEL_OFFSETS)
    modified[-1] = 0x81
    assert not scan(modified)

    reordered = b''.join(bytes(modified[index * ROW_WITH_END:(index + 1) * ROW_WITH_END])
                         for index in reversed(range(PARTIAL_ROWS)))
    assert not scan(reordered)
    assert scan_relaxed(reordered)['partial_windows'] == [
        dict(offset=0, selectors=list(reversed(MODEL_OFFSETS[:PARTIAL_ROWS])),
             low_bytes=list(reversed(range(PARTIAL_ROWS))))]
    assert not scan_relaxed(reordered[:ROW_WITH_END] * PARTIAL_ROWS)['partial_windows']
    tail_control = bytes.fromhex('010C00 DD09 DD7E01 FE80 C1D1E1 C8 C31234')
    assert scan_relaxed(tail_control)['loop_tails'] == [dict(offset=0, row_step=12, next_entry=0x3412)]

    original = image_result(DISK)
    assert [row['offset'] for row in original['direct']] == [ENTRIES[17]['offset'] + CURRENT_TABLE_OFFSET]
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    manifest = json.loads((archives / 'Manifest.json').read_bytes())
    members = []
    for entry in manifest['archives']:
        archive_path = ROOT / entry['path']
        assert sha256(archive_path.read_bytes()).hexdigest() == entry['sha256']
        with ZipFile(archive_path) as bundle:
            for member in entry['members']:
                name = member['name']
                if name.lower().endswith(('.scl', '.trd')):
                    result = image_result(bundle.read(name))
                    assert result['sha256'] == member['sha256']
                    members.append(dict(archive=archive_path.name, member=name, **result))
    assert len(members) == 11
    assert {row['member']: len(row['direct']) for row in members if row['direct']} == {
        'AWAK_SDC.SCL': 1, 'awk5.trd': 1}
    for image in (original, *members):
        assert not image['decoded']
        assert all(row['sha256'] == sha256(current).hexdigest() for row in image['direct'])
        assert not image['relaxed_decoded']
        expected_windows = [row['offset'] + offset * ROW_WITH_END for row in image['direct']
                            for offset in range(len(MODEL_OFFSETS) - PARTIAL_ROWS + 1)]
        assert [window['offset'] for window in image['relaxed_direct']['partial_windows']] == expected_windows
        assert all(window['low_bytes'] == [0xFF] * PARTIAL_ROWS
                   for window in image['relaxed_direct']['partial_windows'])
        assert len(image['relaxed_direct']['loop_tails']) == len(image['direct'])
        for tail in image['relaxed_direct']['loop_tails']:
            archived_sp = image.get('member') == 'awk5.trd'
            assert tail['row_step'] == 8 and tail['next_entry'] == (0x7705 if archived_sp else 0x78A1)
            assert tail['offset'] - image['direct'][0]['offset'] == (0x153 if archived_sp else 0x172)
    return dict(passed=True, current_file_offset=CURRENT_TABLE_OFFSET, original=original,
                author_tail=inspect_author_tail(action),
                selector_table_changes=compare_selector_tables(action),
                members=members, models=list(MODEL_OFFSETS), row_bytes=ROW_WITH_END,
                compared_layout='six delta bytes, model selector, parameter, low byte, end 80',
                positive_control_changed_deltas_parameters_and_low_bytes=True,
                negative_control_changed_high_end_code_rejected=True,
                unordered_distinct_selectors_in_partial_window=PARTIAL_ROWS,
                positive_control_reordered_partial_window_and_relocated_tail=True,
                negative_control_repeated_selector_rejected=True,
                modified_layouts_excluded=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/SpawnTemplateVersionVariantsInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    images = [result['original'], *result['members']]
    print(f"{sum(len(image['direct']) for image in images)} прямых совпадений, "
          f"{sum(image['checked_streams'] for image in images)} распакованных потоков, "
          f"{sum(len(image['decoded']) for image in images)} потоков с совпадениями")
