"""Побайтовая фиксация архивной легенды флагов без назначения смысла биту 3.

Документация: ../../../Docs/ItemToggle.md#архивная-легенда-флагов-интерфейса
"""
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE, ARCHIVE_SHA256, load_sources
from ArchivedXasSources import xas_sources_from_disk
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


def inspect_single_bit_operations(sources):
    # Пары исходных строк и обычных экспортов подтверждают коды команд и вид числового операнда.
    controls = []
    examples = (('XCLP', 110, 111, '053f332c057d', 'BIT 3,(HL)'),
                ('XCLP', 112, 113, '0541332c057d', 'SET 3,(HL)'),
                ('S3D', 689, 689, '0540372c0577', 'RES 7,B'),
                ('XCLP', 54, 55, '0529234630', 'AND #F0'),
                ('XCLP', 58, 59, '052b057c', 'OR L'),
                ('S3D', 499, 499, '052a234630', 'XOR #F0'))
    for name, encoded_line, plain_line, token, printed in examples:
        encoded, plain = [next(row for row in sources if row['member'] == 'awk4.trd'
                               and row['name'] == name.ljust(8) + kind) for kind in ('a', 'C')]
        raw = encoded['content'].split(b'\r')[encoded_line - 1]
        text = plain['content'].split(b'\r')[plain_line - 1].strip()
        assert raw == bytes.fromhex('0688' + token) and text == printed.encode('ascii')
        controls.append(dict(source=name, encoded_line=encoded_line, plain_line=plain_line,
                             encoded_hex=raw.hex(), instruction=printed))

    value3 = rb'(?:0*3|#0*3|%0*11)'
    value8 = rb'(?:0*8|#0*8|%0*1000)'
    inverse8 = rb'(?:0*247|#0*[Ff]7|%0*11110111)'
    operations = {
        'BIT': rb'\x05\x3F' + value3 + rb'\s*,',
        'RES': rb'\x05\x40' + value3 + rb'\s*,',
        'SET': rb'\x05\x41' + value3 + rb'\s*,',
        'AND': rb'\x05\x29(?:' + value8 + b'|' + inverse8 + rb')(?![A-Za-z0-9_])',
        'XOR': rb'\x05\x2A' + value8 + rb'(?![A-Za-z0-9_])',
        'OR': rb'\x05\x2B' + value8 + rb'(?![A-Za-z0-9_])',
    }
    patterns = {name: re.compile(pattern) for name, pattern in operations.items()}
    assert patterns['BIT'].search(bytes.fromhex(controls[0]['encoded_hex']))
    assert patterns['SET'].search(bytes.fromhex(controls[1]['encoded_hex']))
    assert not patterns['RES'].search(bytes.fromhex(controls[2]['encoded_hex']))
    assert all(patterns[name].search(bytes.fromhex(opcode) + operand)
               for name, opcode, operand in (('RES', '0540', b'#03,(IX+4)'), ('AND', '0529', b'#F7'),
                                             ('AND', '0529', b'8'), ('XOR', '052A', b'%00001000'),
                                             ('OR', '052B', b'#08')))
    archive_rows, hits = [], []
    for source in sources:
        if not source['name'].endswith('a'):
            continue
        lines = source['content'].split(b'\r')
        archive_rows.append(dict(member=source['member'], slot=source['slot'], name=source['name'],
                                 encoded_lines=len(lines), sha256=source['sha256']))
        for number, line in enumerate(lines, 1):
            if line.startswith(b'\xFE'):
                continue
            code = line.partition(b';')[0]
            hits.extend(dict(member=source['member'], slot=source['slot'], name=source['name'],
                             line=number, mnemonic=name, operand_fragment_hex=match[0].hex(),
                             raw_hex=line.hex()) for name, pattern in patterns.items() for match in pattern.finditer(code))
    assert len(archive_rows) == 97 and sum(row['member'] == 'awk6.trd' for row in archive_rows) == 27
    assert len(hits) == 13, hits
    assert {(row['member'], row['name']) for row in hits} == {
        ('awk4.trd', 'XCLP    a'), ('awk4.trd', 'S3D     a'), ('awk4.trd', 'XR2     a')}
    return dict(paired_export_controls=controls, searched_sources=archive_rows, hits=hits,
                awk6_exact_literal_hits=0, computed_masks_and_multi_bit_literals_excluded=False,
                usage_of_current_interface_flag_proved=False)


def inspect_other_assembly_sources(sources, encoded_hits):
    """Поиск тех же операций в текстовых экспортах C и расшифрованных XAS."""
    integer=r'(?:#[0-9A-F]+|%[01]+|[0-9]+)'
    prefix=r'^\s*(?:[A-Za-z_]\w*:?\s+)?'
    bit=re.compile(prefix+rf'(BIT|SET|RES)\s+({integer})(?:\s*,\s*|\s+)(\S.*)$',re.I)
    mask=re.compile(prefix+rf'(AND|OR|XOR)\s+({integer})\s*$',re.I)

    def operation(line):
        instruction=line.partition(';')[0]
        match=bit.match(instruction)
        if match:
            mnemonic, literal, operand=match.groups()
        elif match:=mask.match(instruction):
            mnemonic,literal=match.groups()
            operand=''
        else:
            return None
        mnemonic=mnemonic.upper()
        value=int(literal[1:],16 if literal[0]=='#' else 2) if literal[0] in '#%' else int(literal)
        if (mnemonic in ('BIT','SET','RES') and value==3
                or mnemonic in ('AND','OR','XOR') and value==8
                or mnemonic=='AND' and value==0xF7):
            return mnemonic,value,operand.strip().upper()
        return None

    assert operation('Ld83f SET #03, C')==('SET',3,'C')
    assert operation(' BIT %11 A ') == ('BIT',3,'A')
    assert operation(' XOR 8 ; экран')==('XOR',8,'')
    assert all(operation(line) is None for line in ('; SET 3,E','AND 7','SET 13,E','BIT 0 A'))
    with ZipFile(ARCHIVE) as archive:
        xas,_,_=xas_sources_from_disk(archive.read('awk5.trd'))
    by_slot={row['slot']:row for row in xas}
    files=[]
    hits=[]
    lines_by_file={}
    for row in sources:
        format_name=row['recognition']
        if format_name=='plain_ASM_with_C_extension':
            raw_lines=row['content'].replace(b'\r\n',b'\r').replace(b'\n',b'\r').split(b'\r')
            lines=[(raw.hex(),raw.decode('cp866')) for raw in raw_lines]
        elif format_name=='XAS_9_07_tokenized':
            decoded=by_slot[row['slot']]
            assert row['member']=='awk5.trd' and row['sha256']==decoded['sha256']
            lines=[(line['original_hex'],line['expanded_tokens']) for line in decoded['lines']]
        else:
            continue
        path=(row['member'],row['name'])
        lines_by_file[path]=lines
        files.append(dict(member=path[0],name=path[1],slot=row['slot'],format=format_name,
                          sha256=row['sha256'],lines=len(lines)))
        for line,(raw,text) in enumerate(lines,1):
            match=operation(text)
            if match:
                mnemonic,value,operand=match
                hits.append(dict(member=path[0],name=path[1],line=line,raw_hex=raw,text=text.strip(),
                                 mnemonic=mnemonic,value=value,operand=operand))
    expected={'S3D     C':[490], 'XCLP    C':[111,113,397,398,407,408,428,429,433,435],
              'XR2     C':[739], 'XR22    C':[201], 'LAND2   C':[971], 'SHOW    X':[34,66,101]}
    assert len(files)==27 and len(hits)==17, [(row['name'],row['line'],row['text']) for row in hits]
    assert {name:[row['line'] for row in hits if row['name']==name] for name in expected}==expected
    for row in hits:
        name=row['name']
        if name=='LAND2   C':
            role='keyboard_KUP_to_direction_bit'
            mirror=None
            context=[text.strip() for _,text in lines_by_file[row['member'],name][965:972]]
            assert context==['LD HL,(KUP)','LD B,L','IN A,(C)','AND H','JR NZ,$+4','SET 3,E','LD HL,(KDOWN)']
        elif name=='SHOW    X':
            mirror=None
            lines=[' '.join(text.split()) for _,text in lines_by_file[row['member'],name]]
            if row['line']==34:
                role='alternate_screen_bit_in_port_7FFD_value'
                context=lines[30:35]
                assert context==['SCRS LD A #17','LD BC #7FFD','OUT A','XOR 8','LD (SCRS+1) A']
            elif row['line']==66:
                role='keyboard_selects_next_ink_for_second_screen'
                assert lines[35:37]==['LD A #FE','IN A #FE']
                assert lines[40]=='JR NZ M2' and lines[51:54]==['M2','BIT 2 A','JR NZ M3']
                context=lines[64:77]
                assert context==['M3','BIT 3 A','JR NZ M4','LD A (COL2+1)','LD C A','INC A',
                                 'AND 7','LD B A','LD A C','AND %11111000','OR B','LD (COL2+1) A','JP M11']
            else:
                assert row['line']==101
                role='keyboard_selects_next_bitmap_for_second_screen'
                assert lines[91:95]==['LD A #7E','IN A #FE','BIT 4 A','JR NZ M6']
                context=lines[99:106]
                assert context==['M6','BIT 3 A','JR NZ M7','LD DE (ASCR2+1)','CALL NXT',
                                 'LD (ASCR2+1) HL','JP M11']
        else:
            role='plain_export_of_previously_matched_encoded_operation'
            encoded_name='XR2     a' if name=='XR22    C' else name[:-1]+'a'
            encoded_line=row['line']-1 if name=='XCLP    C' else 1835 if name=='XR22    C' else row['line']
            mirror=next(item for item in encoded_hits if item['name']==encoded_name and item['line']==encoded_line)
            assert mirror['mnemonic']==row['mnemonic']
            context=None
        row.update(known_role=role,encoded_mirror=mirror,context=context)
    return dict(sources=files,hits=hits,preexisting_pair_matches=13,new_independent_matches=4,
                tokenized_and_plain_assembly_sources_checked=True,
                current_interface_bit3_role_established=False)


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
    flags_literals = []
    for index, line in enumerate(lines[31:-1], 31):
        literal = re.search(rb'\x05g\x06\x83%([01]{8})(?![01])', line)
        if literal is None:
            continue
        assert lines[index - 1].startswith(bytes.fromhex('068C05680683'))
        assert lines[index + 1].startswith(bytes.fromhex('068C05670683'))
        value = int(literal[1], 2)
        assert value & 8 == 0
        flags_literals.append(dict(line=index + 1, value=value, raw_hex=line.hex()))
    assert len(flags_literals) == 51
    literal_operations=inspect_single_bit_operations(sources)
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
        archived_binary_status_literals=flags_literals,
        archived_binary_status_literal_bit3_set_count=0,
        literal_operations_on_single_bit=literal_operations,
        literal_operations_in_other_assembly_sources=inspect_other_assembly_sources(sources,literal_operations['hits']),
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
