"""Сравнение чисел описаний D3D и пятибайтовых таблиц транспорта исходного образа.

Документация: ../../../Docs/StationTransportTradeTables.md#числа-в-описаниях-d3d-и-таблицах-сделки
"""
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE, ARCHIVE_SHA256
from MarketScriptTable import parse as parse_bytes
from PreviewDescriptionTables import TABLES as DESCRIPTIONS
from StationTransportTradeTables import TABLES as TRANSPORT, parse as parse_records

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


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
    ships, skimmers = (group['rows'] for group in groups)
    assert [row['index'] for row in ships if not row['speed_equal']] == [1, 6]
    assert [row['index'] for row in ships if not row['capacity_equal']] == [1, 3, 4, 5]
    assert all(row['speed_equal'] and row['skimmer_weight_equal'] for row in skimmers)
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], archive_sha256=ARCHIVE_SHA256,
        source_sha256=hashes, groups=groups,
        current_description_bytes=2281, current_trade_table_bytes=55,
        exact_archive_identity='combined current descriptions = LF + archived ship.T + archived skim.T',
        comparison_is_by_equal_ordinal_index=True, current_UI_selection_not_executed=True,
        ship_speed_mismatch_indices=[1, 6], ship_capacity_mismatch_indices=[1, 3, 4, 5],
        all_four_skimmer_speeds_and_weights_match=True,
        gameplay_speed_consumer_units_or_preferred_value_not_proved=True,
        source_game_instructions_data_and_field_names_changed=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (REPORTS / 'TransportDescriptionStatsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Описания и таблицы: скорость кораблей расходится в строках 1 и 6, тоннаж в 1, 3, 4, 5.')
    return result


if __name__ == '__main__':
    inspect()
