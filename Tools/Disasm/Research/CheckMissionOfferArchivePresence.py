"""Физические копии текущего предложения в сохранённых версиях Awaken.

Документация: ../../../Docs/MissionOffer.md
"""
from hashlib import sha256
from pathlib import Path
import json
import re
from zipfile import ZipFile

from CheckStationFlightCycle import ROOT, payload
from ArchivedSourceInventory import ARCHIVE, ARCHIVE_SHA256, load_sources
from CheckDeletedArticleLoader import decode_hr21
from PackedResourceCodec import decode


def find_all(data, needle):
    start = 0
    while (offset := data.find(needle, start)) >= 0:
        yield offset
        start = offset + 1


def iter_packed_streams(image):
    for marker in re.finditer(rb'HR|hr21', image):
        position = marker.start()
        legacy = marker[0] == b'hr21'
        field = position + len(marker[0])
        expanded = int.from_bytes(image[field:field + 2], 'little')
        packed = int.from_bytes(image[field + 2:field + 4], 'little')
        end = position + packed + (8 if legacy else 0)
        if not (7 <= expanded <= 65535 and packed >= 15 and end <= len(image)):
            continue
        try:
            if legacy:
                data = decode_hr21(image[position:end])
            else:
                data = decode(image[position:end], image[end:end + 2])['data']
        except (AssertionError, IndexError, ValueError):
            continue
        assert len(data) == expanded
        yield position, marker[0].decode('ascii'), data


def inspect_packed_copies(image, patterns):
    streams = []
    for position, codec, data in iter_packed_streams(image):
        hits = {name: list(find_all(data, pattern)) for name, pattern in patterns.items() if pattern in data}
        streams.append(dict(offset=position, codec=codec, bytes=len(data),
                            sha256=sha256(data).hexdigest(), matches=hits))
    return streams


def inspect_jlist_time(sources):
    jobs = next(row for row in sources if row['member'] == 'awk6.trd' and row['name'] == 'BLOCK2  a')
    clock = next(row for row in sources if row['member'] == 'awk6.trd' and row['name'] == 'DATA_M  a')
    lines = jobs['content'].split(b'\r')
    clock_lines = clock['content'].split(b'\r')
    assert clock_lines[741:743] == [
        b'TIME\x06\x88\x05h\x06\x83#0122;' + 'ДЕНЬ'.encode('cp866'),
        b'\x06\x8c\x05g\x06\x83#10,#10;' + 'ЧАСЫ,МИНУТЫ'.encode('cp866'),
    ]
    time_compare = (
        '068c05200683037c2c03832b3429', '068c05200683037b2c03832b3529',
        '068c05200683038b2c2854494d4529', '068c05290682057e', '068c05280682038c2c058b',
        '068c0533068303782c4e574a', '068c0535068303932c4e58544a',
        '068c05200683037c2c03832b3629', '068c05200683037b2c03832b3729',
        '068c05200683038b2c2854494d452b3229', '068c05290682057e', '068c05280682038c2c058b',
    )
    assert [row.hex() for row in lines[76:88]] == list(time_compare)
    created = (
        '068c05200683038c2c2854494d4529', '068c0520068303832b38292c057c',
        '068c0520068303832b39292c057b', '068c05200683037e2c2854494d452b3329',
        '068c0520068303832b3131292c057e', '068c0520068303832b3130292c233939',
    )
    assert [row.hex() for row in lines[392:398]] == list(created)
    deadline = (
        '068c05200683037e2c03832b313129', '068c05250682037e2c057c', '068c054b',
        '068c0520068303832b37292c057e', '068c05200683037e2c03832b3829',
        '068c05260682037e2c057b', '068c054b', '068c0520068303832b34292c057e',
        '068c05200683037e2c03832b3929', '068c05260682037e2c30', '068c054b',
        '068c0520068303832b35292c057e',
    )
    assert [row.hex() for row in lines[611:623]] == list(deadline)
    assert [index + 1 for index, row in enumerate(lines) if b'\x03\x83+6)' in row] == [84]
    shown = [int(value) for row in lines[135:172] for value in re.findall(rb'\x03\x83\+(\d+)\)', row)]
    assert shown == [5, 5, 4, 4, 7, 7]
    return dict(source=jobs['name'], source_sha256=jobs['sha256'], clock_source=clock['name'],
                clock_day_hour_minute=[0x22, 0x01, 0x10, 0x10],
                clock_offsets=dict(day=[0, 1], hour=2, minute=3),
                created_time_bytes=dict(low=0x99, high_from_clock_offset=3),
                expired_word_comparisons=[[4, 5, 0, 1], [6, 7, 2, 3]],
                explicit_deadline_writers=[dict(line=line, offset=offset) for line, offset in ((615, 7), (619, 4), (623, 5))],
                byte6_direct_store_found=False, displayed_deadline_offsets=shown,
                source_line_groups=[list(span) for span in ((77, 88), (136, 172), (393, 398), (612, 623))])


def inspect_jlist_candidate():
    """Старое описание JLIST, сходство размеров не доказывает общность полей."""
    assert sha256(ARCHIVE.read_bytes()).hexdigest() == ARCHIVE_SHA256
    sources, _, _ = load_sources(ARCHIVE)
    data = next(row for row in sources if row['member'] == 'awk6.trd'
                and row['name'] == 'DATA_M  a')
    lines = data['content'].split(b'\r')
    expected = ('JLIST', 'СПИСОК МИССИЙ', 'ДАННЫЕ КУДА ДОСТАВИТЬ(2W)',
        'ДАННЫЕ ВРЕМЕНИ (2W) К СКОЛЬКИ ДОСТАВИТЬ',
        'ДАННЫЕ ВРЕМ. (2W) ВО СКОЛЬКО СГЕНЕРИЛИ', 'ДЕНЬГИ (W)',
        'ВЕС (B)', 'НОМЕР ПЛАНЕТЫ (B)')
    assert tuple(line.decode('cp866') for line in lines[676:684]) == expected
    assert lines[685] == b' \x05i160'
    generator = ROOT/'Source/Station/GenerateMissionOffer.asm'
    source = generator.read_text(encoding='utf-8')
    assert 'LD (@MissionOffer.Entry.MessageIndex), A' in source
    flow = json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    functions = json.loads((ROOT/'Tools/Disasm/Reports/Functions.json').read_bytes())
    instructions = next(region['instructions'] for region in flow if region['name'] == 'Station')
    station = payload(4)
    writes = []
    # Проверка обоих текущих писателей отделяет описание старого последнего
    # байта от фактической установки селектора 0/1 в оригинальном STATIONF.
    for index, instruction in enumerate(instructions):
        if instruction['operation'] != 'LD (#98BF),A':
            continue
        previous = instructions[index-1]
        assert previous['address'] + len(bytes.fromhex(previous['hex'])) == instruction['address']
        for row in (previous, instruction):
            raw = bytes.fromhex(row['hex'])
            assert row['slot'] == 4 and station[row['offset']:row['offset']+len(raw)] == raw
        owner = next(row for row in functions if row['slot'] == instruction['slot']
            and row['offset'] <= instruction['offset'] < row['end_offset'])
        writes.append(dict(PC=instruction['address'], source=owner['path'],
            previous=previous, write=instruction))
    assert [(row['PC'], row['previous']['operation']) for row in writes] == [
        (0x7CC8, 'LD A,#01'), (0xAC29, 'XOR A')]
    rows = []
    offset = 0
    for description, width in zip(expected[2:], (4, 4, 4, 2, 1, 1)):
        rows.append(dict(offset=offset, bytes=width, author_description=description))
        offset += width
    assert offset == 16
    return dict(archive_sha256=ARCHIVE_SHA256, member=data['member'], source=data['name'],
        source_sha256=sha256(data['content']).hexdigest(),
        source_lines=[dict(line=677+index, raw_hex=raw.hex(), text=raw.decode('cp866'))
            for index, raw in enumerate(lines[676:684])],
        allocation_line=dict(line=686, raw_hex=lines[685].hex()),
        archived_record_layout=rows, archived_table_bytes=160,
        archived_last_byte_description=expected[-1],
        current_last_byte_field='FMissionOfferState.MessageIndex',
        current_last_byte_original_writers=writes,
        current_generator_source_sha256=sha256(generator.read_bytes()).hexdigest(),
        archived_time_detail=inspect_jlist_time(sources),
        equal_record_size_does_not_prove_equal_semantics=True,
        archived_time_names_transferred_to_current_unknown_words=False,
        current_unknown_words_purpose_established=False)


def main():
    directory = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    manifest = json.loads((directory / 'Manifest.json').read_bytes())
    expected = {row['path']: row for row in manifest['archives']}
    needle = payload(4)[0x38B0:0x38C0]
    assert needle == bytes.fromhex('394b06000000000000000000e8030f01')
    station = payload(4)
    generator = station[0x4C14:0x4C74]
    cursor = station[0x1F72:0x1FA4]
    patterns = dict(initial_record=needle, generator=generator, contract_cursor=cursor,
                    generator_tonnage_prefix=bytes.fromhex('D9 0A CB3F CB3F CB3F FE00'),
                    contract_rom_read_prefix=bytes.fromhex('23 3A0100 A7 F2'))
    assert patterns['generator_tonnage_prefix'] in generator and patterns['contract_rom_read_prefix'] in cursor
    archives, matches, counts = [], [], dict(trd_files=0, scl_files=0)
    code_matches = {name: [] for name in patterns if name != 'initial_record'}
    decoded = []
    identical_station_files = []
    for archive_path in sorted(directory.glob('ArchiveAwaken*.zip')):
        path = archive_path.relative_to(ROOT).as_posix()
        digest = sha256(archive_path.read_bytes()).hexdigest()
        assert digest == expected[path]['sha256']
        archives.append(dict(path=path, sha256=digest))
        with ZipFile(archive_path) as archive:
            for member in archive.namelist():
                image = archive.read(member)
                known = next(row for row in expected[path]['members'] if row['name'] == member)
                assert len(image) == known['bytes'] and sha256(image).hexdigest() == known['sha256']
                if member.lower().endswith('.trd'):
                    # Проверка действующих логических файлов, удалённые записи не входят в этот поиск.
                    entries = []
                    for slot in range(128):
                        header = image[slot * 16:(slot + 1) * 16]
                        if header[0] == 0:
                            break
                        if header[0] == 1:
                            continue
                        start = (16 * header[15] + header[14]) * 256
                        size = int.from_bytes(header[11:13], 'little')
                        entries.append((slot, header[:9], image[start:start + size]))
                    counts['trd_files'] += len(entries)
                elif member.lower().endswith('.scl'):
                    assert image[:8] == b'SINCLAIR'
                    entries = []
                    start = 9 + image[8] * 14
                    for slot in range(image[8]):
                        header = image[9 + slot * 14:9 + (slot + 1) * 14]
                        sector_size = header[13] * 256
                        size = int.from_bytes(header[11:13], 'little')
                        assert size <= sector_size and start + sector_size <= len(image)
                        entries.append((slot, header[:9], image[start:start + size]))
                        start += sector_size
                    counts['scl_files'] += len(entries)
                else:
                    continue
                streams = inspect_packed_copies(image, patterns)
                assert not any(stream['matches'] for stream in streams), member
                decoded.append(dict(archive=archive_path.name, member=member, streams=streams))
                for slot, name, data in entries:
                    if data == station:
                        identical_station_files.append(dict(archive=archive_path.name, member=member,
                            slot=slot, name=name.decode('cp866'), bytes=len(data),
                            sha256=sha256(data).hexdigest()))
                    for offset in find_all(data, needle):
                        matches.append(dict(archive=archive_path.name, member=member,
                            slot=slot, name=name.decode('cp866'), file_offset=offset))
                    for signature, hits in code_matches.items():
                        for offset in find_all(data, patterns[signature]):
                            hits.append(dict(archive=archive_path.name, member=member,
                                slot=slot, name=name.decode('cp866'), file_offset=offset))
    assert len(archives) == 4 and len(matches) == 6
    assert {(row['archive'], row['member']) for row in matches} == {
        ('ArchiveAwakenSDC.zip', 'AWAK_SDC.SCL')}
    assert [(row['name'], row['file_offset']) for row in matches] == [
        ('STATIONFC', 0x38B0), ('SAVE1   s', 0x75), ('SAVE2   s', 0x75),
        ('SAVE3   s', 0x75), ('SAVE4   s', 0x75), ('SAVE0   s', 0x75)]
    code_offsets = dict(generator=0x4C14, contract_cursor=0x1F72,
                        generator_tonnage_prefix=0x4C2C, contract_rom_read_prefix=0x1F7A)
    assert identical_station_files == [dict(archive='ArchiveAwakenSDC.zip',
        member='AWAK_SDC.SCL', slot=1, name='STATIONFC', bytes=40960,
        sha256=sha256(station).hexdigest())]
    for signature, offset in code_offsets.items():
        assert code_matches[signature] == [dict(archive='ArchiveAwakenSDC.zip',
            member='AWAK_SDC.SCL', slot=1, name='STATIONFC', file_offset=offset)]
    assert sum(len(row['streams']) for row in decoded) == 87
    report = dict(passed=True, original_record_hex=needle.hex(), record_bytes=16,
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        archived_JLIST_layout_candidate=inspect_jlist_candidate(),
        archives=archives, logical_files_checked=counts, matches=matches,
        logical_file_code_matches=code_matches,
        identical_station_files=identical_station_files,
        logical_file_matches_exclude_decoded_streams=True,
        packed_scan=dict(codec_headers=['HR', 'hr21'], successful_streams=87,
                         byte_patterns={name: pattern.hex() for name, pattern in patterns.items()},
                         sources=decoded, exact_matches=0),
        runtime_generated_copies_excluded=True,
        absence_of_exact_record_is_not_absence_of_code=True,
        unknown_words_purpose_proved=False, assembly_executed=False,
        native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/MissionOfferArchivePresenceVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, logical_files_checked=counts,
                         exact_record_copies=len(matches),
                         code_match_counts={name: len(hits) for name, hits in code_matches.items()}),
                     ensure_ascii=False))


if __name__ == '__main__':
    main()
