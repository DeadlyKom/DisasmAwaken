"""Сверяет объявления NEWS и дисковые копии с произвольными полями тела.

Документация: ../../../Docs/StationNewsTransfer.md#инициализаторы-news-в-авторских-редакциях
"""
from hashlib import sha256
import json
import re
from zipfile import ZipFile

from ArchivedStormSources import instruction_head, load_storm_sources, storm_reference_blocks
from CheckMissionOfferArchivePresence import iter_packed_streams
from CheckStationFlightCycle import DISK, ENTRIES, ROOT, payload


def archived_storm_declaration():
    source = next(row for row in load_storm_sources() if row['member'] == 'awk2.trd' and row['slot'] == 48)
    program = storm_reference_blocks()[1]['data']
    table_raw = program[0xB5CD - 0x6F19:0xB7B9 - 0x6F19]
    table = [table_raw[i:i + 4].decode('ascii').strip() for i in range(0, len(table_raw), 4)]
    records = source['records'][130:133]
    assert records[0]['definition'] == 'NEWS'
    initializer = bytearray()
    declaration = []
    for row, name, size, operands in zip(records, ('DB', 'DW', 'DB'), (1, 2, 1), ((1, 0), (0, 0), (0,)), strict=True):
        head = instruction_head(row['data'], table)
        values = tuple(token - 0xDD for token in row['data'][head['token_offset'] + 1:])
        assert head['mnemonic'] == name and values == operands
        for value in values:
            initializer.extend(value.to_bytes(size, 'little'))
        declaration.append(dict(line=row['line'], raw=row['data'].hex(), directive=name, values=values))
    comments = [row['comment'] for row in source['records'][124:128]]
    assert comments[1].startswith(';ВРЕМЯ (ЧАС)')
    assert comments[2] == ';ДАННЫЕ О СИСТЕМЕ И НОМЕР ПЛАНЕТЫ'
    assert initializer == bytes.fromhex('01 00 00 00 00 00 00')
    return dict(member=source['member'], slot=source['slot'], sha256=source['sha256'],
                declaration=declaration, comments=comments, initializer=initializer.hex())


def direct_matches(data, patterns):
    return [dict(kind=kind, offset=match.start(1), news=match[1].hex())
            for kind, pattern in patterns.items() for match in pattern.finditer(data)]


def inspect_image(data, patterns):
    compressed = list(iter_packed_streams(data))
    packed_matches = []
    for offset, codec, raw in compressed:
        hits = direct_matches(raw, patterns)
        if hits:
            packed_matches.append(dict(offset=offset, codec=codec, matches=hits))
    return dict(sha256=sha256(data).hexdigest(), copies=direct_matches(data, patterns),
                decoded_streams=len(compressed), packed_matches=packed_matches)


def inspect():
    station, action = payload(4), payload(17)
    station_left, station_right = station[0x3893:0x38B0], station[0x390A:0x3940]
    flight_right = action[0x3C8C:0x3CA0]
    assert station_right == b'\xFF' * 50 + b'\x80' + b'\xFF' * 3 and flight_right == b'\xFF' * 20
    flight_left = rb'\x80.{3}[\xFE\xFF]{11}\x80'
    patterns = {
        'station': re.compile(re.escape(station_left) + b'(?=.{15}(.{7}).{68}' + re.escape(station_right) + b')', re.S),
        'flight': re.compile(flight_left + b'(?=(.{7})(?:.{68}|.{72})' + re.escape(flight_right) + b')', re.S),
    }
    sample = bytes.fromhex('02 13 38 4B FA 44 02')
    for kind, prefix, suffix in (('station', station_left + b'\x17' * 15, station_right),
                                 ('flight', bytes.fromhex('80010203') + b'\xFE' * 11 + b'\x80', flight_right)):
        data = prefix + sample + b'\xF9' * 68 + suffix
        assert direct_matches(data, {kind: patterns[kind]}) == [dict(kind=kind, offset=len(prefix), news=sample.hex())]
        assert not direct_matches(data[:-1], {kind: patterns[kind]})
    original = inspect_image(DISK, patterns)
    expected_offsets = {ENTRIES[4]['offset'] + 0x38BF, ENTRIES[17]['offset'] + 0x3C41,
                        ENTRIES[18]['offset'] + 0x1041}
    expected_offsets.update(ENTRIES[slot]['offset'] + 0x84 for slot in (11, 12, 13, 14, 16))
    assert {row['offset'] for row in original['copies']} == expected_offsets
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    manifest = json.loads((archives / 'Manifest.json').read_bytes())
    archived = {}
    for entry in manifest['archives']:
        archive_path = ROOT / entry['path']
        assert sha256(archive_path.read_bytes()).hexdigest() == entry['sha256']
        with ZipFile(archive_path) as bundle:
            for member in entry['members']:
                name = member['name']
                if name.lower().endswith(('.scl', '.trd')):
                    result = inspect_image(bundle.read(name), patterns)
                    assert result['sha256'] == member['sha256'] and name not in archived
                    archived[name] = result
    assert len(archived) == 11
    expected_counts = {'original': (6, 2), 'AWAK_SDC.SCL': (6, 2), 'awk1.trd': (0, 1), 'awk5.trd': (0, 1)}
    for name, result in {'original': original, **archived}.items():
        station_count, flight_count = expected_counts.get(name, (0, 0))
        assert [row['news'] for row in result['copies'] if row['kind'] == 'station'] == ['01000000000001'] * station_count
        assert [row['news'] for row in result['copies'] if row['kind'] == 'flight'] == ['01000000000000'] * flight_count
        assert not result['packed_matches']
    assert payload(15)[0x84:0x8B] == bytes(7)
    return dict(passed=True, original=original, archives=archived, structured_source=archived_storm_declaration(),
                fixed_anchor_lengths=dict(station_before=len(station_left), station_after=len(station_right),
                                          flight_after=len(flight_right)),
                original_empty_save5_news_hex=payload(15)[0x84:0x8B].hex(),
                controls_accept_nonzero_body_and_reject_truncated_anchor=True,
                current_gameplay_role_proved=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ArchivedNewsInitializersInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Сверены исходное объявление STORM и 18 копий NEWS в двух раскладках')
