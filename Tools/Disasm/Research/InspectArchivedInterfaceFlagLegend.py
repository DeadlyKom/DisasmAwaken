"""Побайтовая фиксация архивной легенды флагов без назначения смысла биту 3.

Документация: ../../../Docs/ItemToggle.md#архивная-легенда-флагов-интерфейса
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from ArchivedSourceInventory import ARCHIVE_SHA256, load_sources
from CheckIntro import ROOT
from VerifySources import structure_symbols


def visible(raw):
    """Обратимое представление, управляющие байты не выдаются за буквы."""
    return ''.join(f'\\x{byte:02X}' if byte < 32 or byte == 127
                   else bytes((byte,)).decode('cp866') for byte in raw)


def inspect_m_exports(sources):
    """Сопоставление отдельного обозначения с двумя обычными текстовыми экспортами."""
    pairs = []
    expected_counts = {'XR1': 12, 'XCLP': 38}
    for name, expected in expected_counts.items():
        encoded = next(row for row in sources if row['member'] == 'awk4.trd'
                       and row['name'] == name.ljust(8) + 'a')
        plain = next(row for row in sources if row['member'] == 'awk4.trd'
                     and row['name'] == name.ljust(8) + 'C')
        encoded_rows, plain_rows = [], []
        # Поиск переходов до комментария, строки с выключенным кодом не используются.
        for number, raw in enumerate(encoded['content'].split(b'\r'), 1):
            match = re.search(rb'\x053\x03\x9a,([A-Za-z_0-9]+)', raw.partition(b';')[0])
            if match:
                encoded_rows.append(dict(line=number, target=match[1].decode('ascii'),
                                         raw_hex=raw.hex()))
        for number, raw in enumerate(plain['content'].split(b'\r'), 1):
            match = re.search(rb'\bJP\s+M,([A-Za-z_0-9]+)', raw.partition(b';')[0])
            if match:
                plain_rows.append(dict(line=number, target=match[1].decode('ascii'),
                                       raw_hex=raw.hex(), text=raw.decode('cp866')))
        # Проверка количества и полного порядка целей, совпадение одного имени недостаточно.
        assert len(encoded_rows) == len(plain_rows) == expected
        assert [row['target'] for row in encoded_rows] == [row['target'] for row in plain_rows]
        pairs.append(dict(name=name,
            encoded_source={key: encoded[key] for key in ('member', 'slot', 'name', 'bytes', 'sha256')},
            plain_source={key: plain[key] for key in ('member', 'slot', 'name', 'bytes', 'sha256')},
            matched_branches=expected,
            rows=[dict(encoded=a, plain=c) for a, c in zip(encoded_rows, plain_rows)]))
    assert sum(pair['matched_branches'] for pair in pairs) == 50
    return dict(encoded_hex='039a', corresponding_text='M',
                matched_noncomment_branches=50, pairs=pairs,
                whole_editor_format_decoded=False, editor_or_assembler_executed=False)


def inspect():
    sources, _, _ = load_sources()
    source = next(row for row in sources
                  if row['member'] == 'awk6.trd' and row['name'] == 'OBJECT  a')
    assert source['slot'] == 53 and source['disk_offset'] == 421632
    assert source['sha256'] == '18080d1d06ba52061082bcb6e13112a8d39b2d01b8a94671a76a57beb36ac25c'
    lines = source['content'].split(b'\r')
    # Проверка исходной схемы и границы следующего блока описания записи.
    assert lines[4] == b'\xFE%OOYFXMSN'
    assert lines[3] == 'СТАТУС БАЙТ ОБЪЕКТА'.encode('cp866')
    assert lines[21] == b''
    assert lines[19] == b'\xFE\x03\x9A-' + 'ОКНО, КНОПКА'.encode('cp866')
    assert lines[20] == b'\xFE\x06\x82' + '1-НЕ МОЖЕТ ДВИГАТЬСЯ'.encode('cp866')
    # Поиск только явных ASCII-заголовков, закодированные обозначения не исключаются.
    headings = []
    for number, raw in enumerate(lines[5:21], 6):
        prefix = raw[1:].partition(b'-')[0] if raw.startswith(b'\xFE') else b''
        if prefix and all(65 <= byte <= 90 for byte in prefix):
            headings.append(dict(line=number, literal=prefix.decode('ascii')))
    assert [row['literal'] for row in headings] == ['OO', 'N', 'N', 'Y', 'Y', 'F', 'S']
    m_exports = inspect_m_exports(sources)
    # Проверка только физического текущего формата, архивные буквы не заменяют его поля.
    symbols = structure_symbols()
    assert symbols['FINTERFACEITEM'] == 16
    assert symbols['FINTERFACEITEM.FLAGS'] == 4
    assert symbols['FINTERFACEITEM.EVENTHANDLER'] == 6
    assert symbols['FINTERFACEITEM.DRAWHANDLER'] == 12
    assert symbols['FINTERFACEITEM.RESERVED'] == 14
    diagram = lines[4][2:].decode('ascii')
    assert len(diagram) == 8 and diagram[7 - 3] == 'X'
    return dict(passed=True, archive_sha256=ARCHIVE_SHA256,
        source={key: source[key] for key in ('member', 'slot', 'name', 'bytes', 'disk_offset', 'sha256')},
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        current_structure_sha256=sha256((ROOT / 'Includes/Structs/Include.inc').read_bytes()).hexdigest(),
        legend_rows=[dict(line=number, raw_hex=raw.hex(), escaped_cp866=visible(raw))
                     for number, raw in enumerate(lines[1:30], 2)],
        literal_bit_positions=[dict(bit=7-index, archive_letter=letter)
                               for index, letter in enumerate(diagram)],
        explicit_ASCII_description_headings=headings,
        explicit_ASCII_X_heading_present=False,
        encoded_heading_line=20, encoded_heading_hex='039a',
        encoded_heading_decoded=True, encoded_heading_text='M',
        encoded_heading_export_correspondence=m_exports,
        legend_description_heading_sequence=['OO', 'N', 'N', 'Y', 'Y', 'F', 'S', 'M'],
        X_description_heading_in_lines_6_to_21=False,
        absence_of_X_explanation_elsewhere_proved=False,
        archive_letter_X_is_current_game_bit3_name_proved=False,
        current_record_bytes=16, current_flags_offset=4,
        current_bit3_purpose_proved=False, current_bit3_unused_proved=False,
        archived_legend_is_current_binary_specification=False,
        game_instructions_or_resources_modified=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


def main():
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ArchivedInterfaceFlagLegendInspection.json'
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', 'utf-8')
    print(json.dumps({key: result[key] for key in
        ('passed', 'explicit_ASCII_X_heading_present', 'encoded_heading_decoded',
         'current_bit3_purpose_proved', 'assembly_executed')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
