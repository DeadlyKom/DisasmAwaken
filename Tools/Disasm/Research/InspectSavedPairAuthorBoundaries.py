"""Пара 50 FF текущего SAVE и граница архивных объявлений WSKMI.

Документация: ../../../Docs/SavedStateLayout.md#архивная-граница-wskmi-и-пара-50-ff
"""
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE, ARCHIVE_SHA256, load_sources
from CheckCity53AwakenVariant import check_scl
from CheckMissionOfferArchivePresence import find_all, iter_packed_streams


ROOT = Path(__file__).resolve().parents[3]


def inspect_machine_contexts(disk, entries, station_context):
    # Два байта рядом со счётчиком и расстоянием могут иметь иные инициализаторы.
    station_shape = re.compile(b'(?=(' + re.escape(station_context[:17]) + b'.'
                               + re.escape(station_context[18:19]) + b'.))', re.S)
    archived_shape = bytes(3) + b'\xFF' * 11 + b'\x80'

    def scan(data):
        return dict(station_context=[dict(offset=match.start(), bytes_hex=match[1].hex())
                                     for match in station_shape.finditer(data)],
                    archive_boundary=list(find_all(data, archived_shape)))

    edited = bytearray(station_context)
    edited[17], edited[19] = 0xAA, 0x55
    assert scan(edited)['station_context'] == [dict(offset=0, bytes_hex=edited.hex())]
    edited[18] = 0x77
    assert not scan(edited)['station_context']

    archive_dir = ARCHIVE.parent
    inventories = json.loads((archive_dir / 'Manifest.json').read_bytes())['archives']
    members = []
    sdc_entries = []
    for bundle in inventories:
        path = ROOT / bundle['path']
        assert sha256(path.read_bytes()).hexdigest() == bundle['sha256']
        with ZipFile(path) as archive:
            for member in bundle['members']:
                name = member['name']
                if not name.lower().endswith(('.scl', '.trd')):
                    continue
                image = archive.read(name)
                assert sha256(image).hexdigest() == member['sha256']
                streams = list(iter_packed_streams(image))
                decoded = []
                for offset, codec, data in streams:
                    hits = scan(data)
                    if any(hits.values()):
                        decoded.append(dict(offset=offset, codec=codec, **hits))
                members.append(dict(image=name, direct=scan(image), streams=len(streams), decoded=decoded))
                if name == 'AWAK_SDC.SCL':
                    directory, offset = check_scl(image)
                    for header in directory:
                        size = 256 * header[13]
                        length = int.from_bytes(header[11:13], 'little')
                        sdc_entries.append((header[:9], offset, image[offset:offset + length]))
                        offset += size

    original = scan(disk)
    original_streams = list(iter_packed_streams(disk))
    assert all(not any(scan(data).values()) for _, _, data in original_streams)
    # Для обеих редакций сопоставляется каталожный владелец каждого совпадения.
    matched_slots = (4, 11, 12, 13, 14, 16)
    assert [hit['offset'] for hit in original['station_context']] == [
        entries[slot]['offset'] + (0x38F6 if slot == 4 else 0xBB) for slot in matched_slots]
    sdc_offsets = []
    for slot in matched_slots:
        entry = entries[slot]
        start = entry['offset']
        descriptor = disk[16 * slot:16 * slot + 9]
        sdc_start, data = next((offset, data) for name, offset, data in sdc_entries if name == descriptor)
        assert data == disk[start:start + entry['length']]
        sdc_offsets.append(sdc_start + (0x38F6 if slot == 4 else 0xBB))
    assert [(row['image'], [hit['offset'] for hit in row['direct']['station_context']])
            for row in members if row['direct']['station_context']] == [('AWAK_SDC.SCL', sdc_offsets)]
    assert [(row['image'], row['direct']['archive_boundary'])
            for row in members if row['direct']['archive_boundary']] == [
        ('awk1.trd', [0x7F930]), ('awk5.trd', [0x7BE2E])]
    assert all(not row['decoded'] for row in members)
    total_streams = len(original_streams) + sum(row['streams'] for row in members)
    assert len(members) == 11 and total_streams == 144
    assert all(hit['bytes_hex'] == station_context.hex()
               for image in [original, *(row['direct'] for row in members)] for hit in image['station_context'])
    return dict(original=original, archives=members, matching_catalog_slots=matched_slots,
                original_streams=len(original_streams), total_streams=total_streams,
                station_wildcard_offsets=[17, 19], archived_boundary_hex=archived_shape.hex(),
                controls_passed=True, computed_or_differently_encoded_layouts_excluded=False)


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    source_map_path = ROOT / 'Tools/Disasm/Reports/SourceMap.json'
    source_map = json.loads(source_map_path.read_bytes())
    sources, _, _ = load_sources()
    declarations = []
    # Поиск именно самостоятельных объявлений, строки листинга меток не принимаются за исходный блок.
    for source in sources:
        lines = source['content'].split(b'\r')
        for index, line in enumerate(lines):
            if not re.fullmatch(rb'WSKMI:?', line):
                continue
            values = []
            rows = []
            for number in range(index + 1, len(lines)):
                raw = lines[number]
                if re.match(rb'NEWS(?:\x06|:|$)', raw):
                    break
                match = re.search(rb'(?:\x05g(?:\x06[\x80-\x8c])?|_DB\s+)'
                                  rb'(#[0-9A-Fa-f]+|[0-9]+)(?:;.*)?$', raw)
                if match:
                    token = match[1].decode('ascii')
                    value = int(token[1:], 16) if token.startswith('#') else int(token)
                    assert 0 <= value <= 255
                    values.append(value)
                    rows.append(dict(line=number + 1, original_line_hex=raw.hex(), value=value))
            # Проверка полного блока, а не отдельного совпадения последнего байта.
            assert len(values) == 15 and values[:3] == [0, 0, 0]
            assert values[3:14] == [255] * 11 and values[14] == 128
            declarations.append(dict(member=source['member'], slot=source['slot'],
                                     name=source['name'], source_sha256=sha256(source['content']).hexdigest(),
                                     label_line=index + 1, rows=rows,
                                     equipment_codes=values[:14], boundary_byte=values[14]))
    assert {(row['member'], row['slot']) for row in declarations} == {
        ('awk1.trd', 49), ('awk4.trd', 33), ('awk4.trd', 60), ('awk6.trd', 56)}
    # Поиск полного текущего окружения и короткого машинного суффикса в распакованных членах ZIP.
    station = entries[4]
    pattern = disk[station['offset'] + 0x38F6:station['offset'] + 0x390A]
    assert pattern == bytes.fromhex('ffffffffffffffffffffffffffff50ff64000000')
    archive_members = []
    with ZipFile(ARCHIVE) as archive:
        for member in sorted(archive.namelist()):
            if member.endswith('/'):
                continue
            raw = archive.read(member)
            matches = []
            for name, needle in (('current_20_byte_context', pattern),
                                 ('current_4_byte_suffix', bytes.fromhex('50ff6400'))):
                positions, start = [], 0
                while True:
                    position = raw.find(needle, start)
                    if position < 0:
                        break
                    positions.append(position)
                    start = position + 1
                matches.append(dict(pattern=name, offsets=positions))
            archive_members.append(dict(member=member, bytes=len(raw), sha256=sha256(raw).hexdigest(),
                                        matches=matches))
    assert archive_members and not any(item['offsets'] for member in archive_members for item in member['matches'])
    # Проверка физических экземпляров текущей пары и исходных ресурсов, SAVE5 отдельно сохраняет нулевое состояние.
    copies = []
    for slot, offset in [(4, 0x3904)] + [(slot, 0xC9) for slot in (11, 12, 13, 14, 15, 16)]:
        entry = entries[slot]
        position = entry['offset'] + offset
        pair = disk[position:position + 2]
        assert pair == (b'\0\0' if slot == 15 else b'\x50\xff')
        matching = [row for row in source_map if row['slot'] == slot
                    and row['offset'] == offset and row['length'] == 2]
        assert len(matching) == 1
        row = matching[0]
        assert (ROOT / row['path']).read_bytes() == pair
        copies.append(dict(slot=slot, file_offset=offset, disk_offset=position,
                           path=row['path'], bytes_hex=pair.hex(),
                           matches_archived_boundary_byte=pair[0] == 128))
    result = dict(passed=True, method='archived_explicit_DB_boundary_and_current_physical_pair_comparison',
                  producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  original_disk_sha256=manifest['sha256'], archive_sha256=ARCHIVE_SHA256,
                  source_map_sha256=sha256(source_map_path.read_bytes()).hexdigest(),
                  recognized_text_sources_checked=len(sources), declarations=declarations,
                  current_physical_copies=copies, nonzero_pair_copies=6,
                  archived_equipment_code_count=14, archived_boundary_byte=128,
                  raw_archive_context_search=dict(current_context_hex=pattern.hex(),
                      short_suffix_hex='50ff6400', members=archive_members,
                      whole_unzipped_members_including_free_sectors_scanned=True,
                      embedded_compressed_or_encoded_payloads_decoded=False,
                      machine_origin_of_current_pair_established=False),
                  relaxed_machine_context_search=inspect_machine_contexts(disk, entries, pattern),
                  current_50FF_pair_is_not_the_archived_80_initializer=True,
                  equality_of_current_and_archived_aggregate_layout_claimed=False,
                  alias_or_computed_current_consumers_excluded=False,
                  current_pair_role_or_unusedness_proved=False,
                  CPU_execution=False, assembly_executed=False, native_execution=False)
    target = ROOT / 'Tools/Disasm/Reports/SavedPairAuthorBoundariesInspection.json'
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, archived_declarations=len(declarations),
                          physical_pairs=len(copies), role_proved=False)))
    return result


if __name__ == '__main__':
    inspect()
