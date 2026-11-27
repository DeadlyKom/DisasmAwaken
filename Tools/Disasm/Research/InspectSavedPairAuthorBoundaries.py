"""Пара 50 FF текущего SAVE и граница архивных объявлений WSKMI.

Документация: ../../../Docs/SavedStateLayout.md#архивная-граница-wskmi-и-пара-50-ff
"""
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE, ARCHIVE_SHA256, load_sources


ROOT = Path(__file__).resolve().parents[3]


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
