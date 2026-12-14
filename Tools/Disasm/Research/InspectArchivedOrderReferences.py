"""Полные текстовые идентификаторы ORDER в действующих авторских исходниках шести TRD."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from CheckIntro import ROOT
from ArchivedSourceInventory import ARCHIVE, load_sources
from CheckControlsArchivedHyperEffect import read_entry
from InspectUnresolvedAuthorSymbols import inspect as inspect_storm_symbols


def inspect_machine_blocks(archive_path):
    """Поиск буквальных операндов, включая слово перед границей NEWS."""
    operand_opcodes = tuple(bytes.fromhex(value) for value in (
        '01', '11', '21', '22', '2A', '31', '32', '3A',
        'DD21', 'FD21', 'DD22', 'FD22', 'DD2A', 'FD2A',
        'ED43', 'ED4B', 'ED53', 'ED5B', 'ED63', 'ED6B', 'ED73', 'ED7B',
    ))
    expected = b'\x01' + bytes(6) + (b'\xFF' + bytes(15)) * 4
    results = []
    with ZipFile(archive_path) as archive:
        for member, name, first in (
            ('awk1.trd', b'DATAS   C', 0x9C3F),
            ('awk5.trd', b'SP      C', 0x9C3D),
        ):
            origin, block, _ = read_entry(archive.read(member), name)
            assert block[first - origin:first - origin + len(expected)] == expected
            matches = []
            for target in range(first - 1, first + len(expected)):
                for opcode in operand_opcodes:
                    pattern = opcode + target.to_bytes(2, 'little')
                    offset = block.find(pattern)
                    if offset != -1:
                        matches.append((origin + offset, pattern.hex()))
            assert not matches, (member, matches)
            raw_words = []
            for offset in range(len(block) - 1):
                value = int.from_bytes(block[offset:offset + 2], 'little')
                if first - 1 <= value < first + len(expected):
                    raw_words.append((origin + offset, value))
            control = None
            raw_overlap = None
            if name == b'SP      C':
                position = 0x7278
                assert block[position - origin:position - origin + 3] == bytes.fromhex('2A869C')
                control = dict(instruction_address=position, relocated_instruction_address=position - 0x23D,
                               operand_address=0x9C86, field='DALNO')
                assert raw_words == [(0x7B76, 0x9C79)]
                # Сверяем границы слов по исходному индексированному читателю INDTABK.
                reader, table, relocation = 0x7C7C, 0x7B67, 0x23D
                assert block[reader - origin:reader - origin + 15] == bytes.fromhex(
                    'DD7112 CB21 0600 212A79 09 7E 23 66 6F')
                assert table - relocation == 0x792A
                pointers = [int.from_bytes(block[site - origin:site - origin + 2], 'little')
                            for site in range(table, table + 18, 2)]
                assert pointers == [0x793C, 0x794C, 0x795C, 0x796C, 0x797C, 0x793C, 0x798C, 0x798C, 0x799C]
                raw_overlap = dict(file_address=0x7B76, relocated_address=0x7B76 - relocation,
                                   table_runtime_address=table - relocation,
                                   table_reader_runtime_address=reader - relocation,
                                   class_slots=[7, 8], aligned_words=pointers[7:9], raw_word=0x9C79)
            else:
                assert not raw_words
            results.append(dict(member=member, name=name.decode('ascii'), logical_bytes=len(block),
                                operand_range=[first - 1, first + len(expected) - 1],
                                matches=matches, nearby_positive_control=control,
                                raw_word_matches=raw_words, raw_word_overlap=raw_overlap))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_archive', type=Path, nargs='?', default=ARCHIVE)
    args = parser.parse_args()
    digest = sha256(args.source_archive.read_bytes()).hexdigest()
    assert digest == 'd3a9efb3b7d4dbd9a2c44f5ed4d43801723a2a9f6393e7266c7ebb57c6c3647b'
    hits = []
    sources, disks, _ = load_sources(args.source_archive)
    checked = len(sources)
    members = [row['member'] for row in disks]
    for source in sources:
        for line_number, line in enumerate(source['content'].split(b'\r'), 1):
            if not re.search(rb'(?<![A-Z0-9_])ORDER(?![A-Z0-9_])', line, re.I):
                continue
            if line in (b'ORDER', b'ORDER:'):
                kind = 'data_declaration'
            elif line == b'ORDER\x06\x8a\x04f40006':
                kind = 'symbol_listing'
            elif line == b';NUMBERS IN ORDER PRINT':
                kind = 'unrelated_English_comment'
            else:
                kind = 'unreviewed_text_occurrence'
            hits.append(dict(member=source['member'], slot=source['slot'], name=source['name'],
                             line=line_number, raw_line_hex=line.hex(), kind=kind))
    assert checked == 129
    assert {(x['member'], x['slot'], x['kind']) for x in hits} == {
        ('awk1.trd', 49, 'data_declaration'), ('awk1.trd', 63, 'symbol_listing'),
        ('awk4.trd', 33, 'data_declaration'), ('awk4.trd', 47, 'unrelated_English_comment'),
        ('awk4.trd', 60, 'data_declaration'), ('awk6.trd', 56, 'data_declaration')}
    assert len(hits) == 6
    # Проверка оставшихся 31 структурированных STORM, имена не ищутся как обычный CR-текст.
    storm = inspect_storm_symbols({"ORDER"})
    assert {(x["member"], x["slot"], x["kind"]) for x in storm["mentions"]} == {
        ("awk2.trd", 48, "definition"), ("awk2.trd", 64, "comment")}
    assert len(storm["mentions"]) == 2
    assert storm["mentions"][1]["text"] == ";NUMBERS IN ORDER PRINT"
    report = dict(passed=True, archive_sha256=digest, disk_members=members,
                  active_source_entries_checked=checked, total_text_and_storm_sources_checked=checked+storm['source_entries'],
                  structured_storm_inspection=storm, identifier='ORDER',
                  identifier_occurrences=hits, named_consumer_text_found=False,
                  machine_literal_operands=inspect_machine_blocks(args.source_archive),
                  numeric_or_aliased_references_excluded=False,
                  current_game_consumer_proved=False, assembly_executed=False,
                  native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ArchivedOrderReferences.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Проверены 129 текстов и 31 STORM, пять объявлений ORDER, листинг и два английских комментария. Именованный потребитель не найден.')


if __name__ == '__main__':
    main()
