"""Сравнение чисел описаний D3D и пятибайтовых таблиц транспорта исходного образа.

Документация: ../../../Docs/StationTransportTradeTables.md#числа-в-описаниях-d3d-и-таблицах-сделки
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE, ARCHIVE_SHA256
from CheckControlsArchivedHyperEffect import read_entry
from CheckMissionOfferArchivePresence import iter_packed_streams
from MarketScriptTable import parse as parse_bytes
from PreviewDescriptionTables import TABLES as DESCRIPTIONS
from StationTransportTradeTables import TABLES as TRANSPORT, parse as parse_records

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def inspect_table_variants(original, tables):
    # Цены и конечные поля узнают таблицу при изменённых тоннажах и скоростях.
    patterns = {kind: re.compile(b''.join(
        b'.' + re.escape(table[offset + 1:offset + 3]) + b'.' + re.escape(table[offset + 4:offset + 5])
        for offset in range(0, len(table), 5)), re.S) for kind, table in tables.items()}

    def find(data):
        return [dict(table=kind, offset=match.start(), raw=match[0].hex(),
                     matches_current=match[0] == tables[kind])
                for kind, pattern in patterns.items() for match in pattern.finditer(data)]

    for kind, table in tables.items():
        changed = bytearray(table)
        changed[0] ^= 0xFF
        changed[3] ^= 0xFF
        assert find(changed) == [dict(table=kind, offset=0, raw=changed.hex(), matches_current=False)]
    images = [('original.trd', original)]
    for path in sorted(ARCHIVE.parent.glob('*.zip')):
        with ZipFile(path) as archive:
            images.extend((member, archive.read(member)) for member in archive.namelist()
                          if member.lower().endswith(('.scl', '.trd')))
    rows = []
    for name, data in images:
        streams = list(iter_packed_streams(data))
        packed = [dict(offset=offset, codec=codec, matches=matches)
                  for offset, codec, expanded in streams if (matches := find(expanded))]
        rows.append(dict(member=name, sha256=sha256(data).hexdigest(),
                         direct=find(data), packed=packed, decoded_streams=len(streams)))
    assert len(rows) == 12
    assert {(row['member'], hit['table'], hit['offset'], hit['matches_current'])
            for row in rows for hit in row['direct']} == {
        ('original.trd', 'ship', 0x18602, True), ('original.trd', 'skimmer', 0x18625, True),
        ('AWAK_SDC.SCL', 'ship', 0x6693, True), ('AWAK_SDC.SCL', 'skimmer', 0x66B6, True)}
    assert not any(row['packed'] for row in rows)
    return dict(images=rows, capacity_and_speed_bytes_ignored_in_search=True,
                changed_value_positive_controls=2)


def inspect_text_packaging(disk):
    origin, code, _ = read_entry(disk, b'PEREKOD a')
    lines = code.split(b'\r')
    assert lines[48] == b'\x06\x8c\x05m"help.t"'
    assert lines[49] == bytes.fromhex('06 8c 05 67 06 83 30')
    # Проверка ветвей выбора знака, записи и продвижения указателей.
    for number, body in {
        19: '068c05290682037e3a053503942c4d33',
        20: '068c052c0683233044',
        22: '068c05200683037e2c222022',
        23: '068c0520068303862c037e3a052f038b2c058c',
        26: '068c052c0683224022',
        28: '068c05200683037e2c4352',
        29: '068c0520068303862c037e3a052f038b2c038c2c058c',
        32: '068c052c0683222322',
        34: '068c05200683037e2c45543a052003862c037e3a052f038c2c038c2c038c2c058b',
        40: '068c05200683037e2c45543a052003862c037e3a052f058b',
    }.items():
        assert lines[number-1] == bytes.fromhex(body)

    files = []
    for stem in ('ship','skim','help'):
        key = stem.encode('ascii').ljust(8)
        _, text, _ = read_entry(disk, key+b't')
        _, compiled, _ = read_entry(disk, key+b'T')
        assert b'\0' not in text
        out = bytearray()
        counts = Counter()
        position = 0
        while position < len(text):
            value = text[position]
            if value == ord('@'):
                assert text[position+1:position+2] == b'\r'
                out.append(13)
                counts['paragraph_markers'] += 1
                position += 2
            elif value == ord('#'):
                assert text[position+1:position+3] == b'\r\r'
                out.append(10)
                counts['entry_markers'] += 1
                position += 3
            else:
                out.append(32 if value == 13 else value)
                counts['line_breaks' if value == 13 else 'unchanged_bytes'] += 1
                position += 1
        out.append(10)
        assert out == compiled and len(out) == sum(counts.values())+1
        files.append(dict(source=stem+'.t', compiled=stem+'.T', source_bytes=len(text),
            compiled_bytes=len(compiled), source_sha256=sha256(text).hexdigest(),
            compiled_sha256=sha256(compiled).hexdigest(), operations=dict(counts), exact_match=True))
    return dict(converter='awk6.trd:PEREKOD.a', catalog_parameter=origin,
        converter_sha256=sha256(code).hexdigest(),
        converter_declared_input='help.t', files=files, converter_executed=False)


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    assert sha256(ARCHIVE.read_bytes()).hexdigest() == ARCHIVE_SHA256
    with ZipFile(ARCHIVE) as archive:
        author_disk = archive.read('awk6.trd')
    archived, current, hashes, groups = [], [], {}, []
    for index, slot in enumerate((38, 39)):
        header = author_disk[slot * 16:(slot + 1) * 16]
        assert header[:9] == (b'ship    T' if index == 0 else b'skim    T')
        start = (header[15] * 16 + header[14]) * 256
        size = int.from_bytes(header[11:13], 'little')
        archived.append(author_disk[start:start + size])
        _, description_path, begin, end, names = DESCRIPTIONS[index]
        path = ROOT / description_path
        blob, labels = parse_bytes(path.read_text('utf-8'), 0xC000 + begin)
        assert len(blob) == end - begin
        original_start = entries[6]['offset'] + begin
        assert blob == disk[original_start:original_start + len(blob)]
        current.append(blob)
        hashes[description_path] = sha256(path.read_bytes()).hexdigest()
        slot_number, origin, definition = TRANSPORT[index]
        _, table_path, table_begin, table_end, _, _, _ = definition
        table, _ = parse_records((ROOT / table_path).read_text('utf-8'), origin, definition)
        assert len(table) == table_end - table_begin == 5 * len(names)
        table_disk = entries[slot_number]['offset'] + table_begin
        assert table == disk[table_disk:table_disk + len(table)]
        hashes[table_path] = sha256((ROOT / table_path).read_bytes()).hexdigest()
        texts = [part for part in blob.split(b'\n') if part]
        assert len(texts) == len(names)
        rows = []
        for number, text in enumerate(texts):
            lines = text.decode('cp866').split('\r')
            stats = {}
            for line in lines:
                match = re.fullmatch(r'(Скорость|Тоннаж|Вес) (\d+)\s*', line)
                if match:
                    assert match[1] not in stats
                    stats[match[1]] = int(match[2])
            assert set(stats) == ({'Скорость', 'Тоннаж', 'Вес'} if index == 0 else {'Скорость', 'Вес'})
            record = table[5 * number:5 * number + 5]
            rows.append(dict(index=number, source_label=names[number], name=lines[0].rstrip('.'),
                table_address=origin + table_begin + 5 * number,
                table_hex=record.hex(), table_capacity_byte=record[0], table_speed_byte=record[3],
                table_last_byte=record[4], description_stats=stats,
                speed_equal=record[3] == stats['Скорость'],
                capacity_equal=record[0] == stats['Тоннаж'] if index == 0 else None,
                skimmer_weight_equal=record[4] == stats['Вес'] if index == 1 else None))
        groups.append(dict(kind='ship' if index == 0 else 'skimmer', rows=rows,
            description_path=description_path, description_original_disk_offset=original_start,
            description_sha256=sha256(blob).hexdigest(), table_path=table_path,
            table_original_disk_offset=table_disk, table_sha256=sha256(table).hexdigest(),
            archive_file=dict(member='awk6.trd', slot=slot, header_hex=header.hex(),
                bytes=size, sha256=sha256(archived[-1]).hexdigest())))
    # Проверка общего потока, последний LF корабельного файла становится первым LF скиммеров.
    assert b''.join(current) == b'\n' + b''.join(archived)
    packaging = inspect_text_packaging(author_disk)
    _, archived_help, _ = read_entry(author_disk, b'help    T')
    help_entry = entries[8]
    start = help_entry['offset']+0x08E3
    assert start+len(archived_help) == help_entry['offset']+help_entry['length']
    assert disk[start:start+len(archived_help)] == archived_help
    packaging['original_help_t_suffix'] = dict(slot=8, file_offset=0x08E3,
        disk_offset=start, bytes=len(archived_help), sha256=sha256(archived_help).hexdigest())
    ships, skimmers = (group['rows'] for group in groups)
    assert [row['index'] for row in ships if not row['speed_equal']] == [1, 6]
    assert [row['index'] for row in ships if not row['capacity_equal']] == [1, 3, 4, 5]
    assert all(row['speed_equal'] and row['skimmer_weight_equal'] for row in skimmers)
    variants = inspect_table_variants(disk, {group['kind']: b''.join(
        bytes.fromhex(row['table_hex']) for row in group['rows']) for group in groups})
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], archive_sha256=ARCHIVE_SHA256,
        source_sha256=hashes, groups=groups,
        authored_text_packaging=packaging,
        current_description_bytes=2281, current_trade_table_bytes=55,
        exact_archive_identity='combined current descriptions = LF + archived ship.T + archived skim.T',
        comparison_is_by_equal_ordinal_index=True, current_UI_selection_not_executed=True,
        ship_speed_mismatch_indices=[1, 6], ship_capacity_mismatch_indices=[1, 3, 4, 5],
        all_four_skimmer_speeds_and_weights_match=True,
        table_variant_search=variants,
        gameplay_speed_consumer_units_or_preferred_value_not_proved=True,
        source_game_instructions_data_and_field_names_changed=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (REPORTS / 'TransportDescriptionStatsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Описания и таблицы: скорость кораблей расходится в строках 1 и 6, тоннаж в 1, 3, 4, 5.')
    return result


if __name__ == '__main__':
    inspect()
