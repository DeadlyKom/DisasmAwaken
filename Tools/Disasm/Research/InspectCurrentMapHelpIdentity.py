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


def trace_printed_caption(phrase, file_offset):
    """Исполняет выбор, индексацию и печать исходной фразы в банке 7."""
    from CheckHelpLineIndex import expected
    from ProbeShipPreviewCallbacks import Fixture, make_context, payload, put
    from skoolkit.simutils import PC, SP

    raw = payload(8)
    assert raw[file_offset:file_offset + len(phrase)] == phrase
    text_offset = 0x8E2
    selector = raw[text_offset:file_offset].count(10) - 1
    assert selector == 1
    _, _, banks = make_context()
    banks[7][0x1B00:0x1B00 + len(raw)] = list(raw)
    fixture = Fixture(banks)
    memory, cpu = fixture.memory, fixture.sim
    memory.out7ffd(0x17)
    memory[0x6306] = 0x17
    width, height = 168, 192
    for address, value in ((0xAEAB, height), (0xAEB3, width), (0xAEBB, 0), (0xAEBF, 0),
                           (0xAEC7, 0), (0xAECB, 0), (0xBD26, 1), (0xBD4F, 0xC3)):
        memory[address] = value
    put(memory, 0x4000, bytes(6912))
    put(memory, 0xAED5, (0x68, 0x48, 0x26))

    def prepare_return():
        put(memory, 0x7FFE, (255, 63))
        cpu.registers[:] = fixture.initial

    prepare_return()
    cpu.registers[0] = selector
    cpu.run(start=0xDB57, stop=0x3FFF)
    assert memory[0xDB01] == selector
    prepare_return()
    cpu.run(start=0xDB00, stop=0x3FFF)
    assert cpu.registers[SP] == 0x8000 and memory.o7ffd == 0x17
    start_bc = int.from_bytes(bytes(fixture.initial[2:4]), 'big')
    lines, *_ = expected(list(raw[text_offset:]), selector, width, height,
                         list(memory[0x8900:0x8A00]), start_bc)
    cache = b''.join(pointer.to_bytes(2, 'little') for pointer in lines)
    assert bytes(memory[0xDB7C:0xDB7C + len(cache)]) == cache

    first = 0xDB00 + file_offset
    last = first + len(phrase)
    rows = [index for index, pointer in enumerate(lines)
            if pointer < last and (index == len(lines) - 1 or lines[index + 1] > first)]
    assert rows == [15, 16, 17]
    glyphs = bytearray()
    for row in rows:
        prepare_return()
        cpu.registers[6:8] = list(row.to_bytes(2, 'big'))
        cpu.registers[PC] = 0xDB42
        for _ in range(500000):
            pc = cpu.registers[PC]
            if pc == 0x3FFF:
                break
            if pc == 0xAE8D:
                glyphs.append(cpu.registers[0])
            cpu.run()
        else:
            raise AssertionError(('Нет возврата после печати строки', row))
        assert cpu.registers[SP] == 0x8000 and memory.o7ffd == 0x17
    assert phrase.replace(b' ', b'') in glyphs.replace(b' ', b'')
    assert any(memory.banks[5][:0x1800])
    return dict(selector=selector, bank=7, select_PC=0xDB57, index_PC=0xDB00, print_PC=0xDB42,
                glyph_PC=0xAE8D, width=width, height=height, indexed_lines=len(lines),
                caption_lines=rows, caption_line_starts=[lines[row] for row in rows],
                caption_start_address=first, caption_end_exclusive=last,
                original_caption_matched_glyph_calls=True, physical_bitmap_written=True,
                selected_in_prepared_context=True, loader_and_mouse_executed=False)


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
    rendered = trace_printed_caption(raw_phrase, resource['offset'] + current_offset)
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
        runtime_manual_selection_and_display_executed=True, rendered_caption=rendered,
        current_help_load_address_and_bank_not_reproved_by_this_comparison=True,
        field_names_and_bytes_changed=False, CPU_execution=True,
        assembly_executed=False, native_execution=False)
    (REPORTS / 'CurrentMapHelpIdentityInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Текущий HELP: все 3646 архивных байтов сохранены после LF, описание маркеров абонентов найдено.')
    return result


if __name__ == '__main__':
    inspect()
