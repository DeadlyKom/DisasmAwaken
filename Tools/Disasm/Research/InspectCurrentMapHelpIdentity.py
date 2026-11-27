"""Справка о маркерах абонентов, сохранённая в исходном HELP.C текущего образа.

Документация: ../../../Docs/AuxiliaryMapPoints.md#описание-маркеров-в-текущей-справке
"""
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE, ARCHIVE_SHA256

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    assert sha256(ARCHIVE.read_bytes()).hexdigest() == ARCHIVE_SHA256
    # Проверка владельца текстового файла по точному регистру расширения T.
    with ZipFile(ARCHIVE) as archive:
        author_disk = archive.read('awk6.trd')
    header = author_disk[24 * 16:25 * 16]
    assert header[:9] == b'help    T'
    start = (header[15] * 16 + header[14]) * 256
    size = int.from_bytes(header[11:13], 'little')
    assert size == 3646
    author_text = author_disk[start:start + size]
    source_map_bytes = (REPORTS / 'SourceMap.json').read_bytes()
    resource = next(row for row in json.loads(source_map_bytes)
                    if row['slot'] == 8 and row['path'] == 'Source/Resources/08_HELP/SectionTexts.bin')
    current = (ROOT / resource['path']).read_bytes()
    assert resource['offset'] == 2274 and resource['length'] == len(current) == 3647
    assert sha256(current).hexdigest() == resource['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 8)
    disk_start = entry['offset'] + resource['offset']
    assert disk[disk_start:disk_start + len(current)] == current
    # Сверка всего текста исключает назначение текущему образу фразы только из другой версии.
    assert current == b'\n' + author_text
    phrase = 'маркеры систем пребывания абонентов записной книжки инфосферсвязи'
    raw_phrase = phrase.encode('cp866')
    assert author_text.count(raw_phrase) == current.count(raw_phrase) == 1
    author_offset = author_text.index(raw_phrase)
    current_offset = current.index(raw_phrase)
    assert current_offset == author_offset + 1
    physical = disk_start + current_offset
    assert disk[physical:physical + len(raw_phrase)] == raw_phrase
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], archive_sha256=ARCHIVE_SHA256,
        archived_file=dict(member='awk6.trd', slot=24, name='help    T', logical_bytes=size,
            header_hex=header.hex(), sha256=sha256(author_text).hexdigest()),
        current_resource=dict(path=resource['path'], bytes=len(current), sha256=resource['sha256'],
            slot=8, file_offset=resource['offset'], original_disk_offset=disk_start),
        source_map_sha256=sha256(source_map_bytes).hexdigest(),
        exact_identity='current SectionTexts = LF followed by all 3646 archived help bytes',
        manual_subscriber_marker_phrase=phrase, original_phrase_hex=raw_phrase.hex(),
        phrase_offsets=dict(archived_file=author_offset, current_resource=current_offset,
            current_HELP_file=resource['offset'] + current_offset, original_disk=physical,
            CPU_if_HELP_loaded_at_DB00=0xDB00 + resource['offset'] + current_offset),
        manual_subscriber_marker_phrase_preserved_in_current_image=True,
        current_eight_slot_to_character_link_proved=False,
        manual_statement_does_not_identify_specific_eight_slots=True,
        runtime_manual_selection_and_display_executed=False,
        current_help_load_address_and_bank_not_reproved_by_this_comparison=True,
        field_names_and_bytes_changed=False, CPU_execution=False,
        assembly_executed=False, native_execution=False)
    (REPORTS / 'CurrentMapHelpIdentityInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Текущий HELP: все 3646 архивных байтов сохранены после LF, описание маркеров абонентов найдено.')
    return result


if __name__ == '__main__':
    inspect()
