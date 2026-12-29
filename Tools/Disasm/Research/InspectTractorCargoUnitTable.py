"""Сверяет авторские единицы TNN и машинные потребители двух редакций."""

from hashlib import sha256
import json
import re
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE, load_sources
from ActionTractorCargoRules import UNITS
from CheckActionParameterActivation import flat_action
from CheckControlsArchivedHyperEffect import read_entry
from CheckStationFlightCycle import ROOT, payload


def inspect():
    sources, _, _ = load_sources()
    source, = (row for row in sources if row['member'] == 'awk1.trd' and row['name'] == 'SETCONTRa')
    lines = source['content'].split(b'\r')
    definition = lines.index(b'TNN')
    assert definition == 785
    assert lines[726].endswith(b',TNN') and lines[734].endswith(b'#C0')
    assert lines[730].endswith(b',(TONN)') and lines[739].endswith(b',(TONN+1)')
    assert lines[705].endswith(b'T_CARGO') and lines[707].endswith(b'T_CHIP')
    assert lines[709].endswith(b',15')
    assert lines[711].endswith(',27;АРТЕФАКТ'.encode('cp866'))
    assert lines[718].endswith(b',TOWR-TYPE') and lines[721].endswith(b',LZS-TOWR')
    equates, = (row for row in sources if row['member'] == 'awk1.trd' and row['name'] == 'EQUS    a')
    declarations = equates['content'].split(b'\r')
    assert declarations[340].endswith('#10■ОСКОЛОК'.encode('cp866'))
    assert declarations[343].endswith('#13■ГРУЗ'.encode('cp866'))
    assert declarations[402].startswith(b'TOWR') and declarations[402].endswith(b'35')
    units = []
    for index, line in enumerate(lines[definition + 1:definition + 29]):
        match = re.fullmatch(rb'\x06\x8c\x05g\x06\x83(0|#40|#80);(TN|KG|G|CHEL)', line)
        assert match, (index, line)
        literal, unit = match.groups()
        units.append(dict(index=index, source_line=definition + 2 + index, code=int(literal.strip(b'#'), 16),
                          source_unit=unit.decode('ascii')))
    recorded = bytes(row['code'] for row in units)
    assert recorded == bytes(17) + b'\x80' * 3 + bytes(3) + b'\x40' * 3 + b'\x80\x00'
    assert {row['source_unit'] for row in units if row['code'] == 0} == {'TN'}
    assert {row['source_unit'] for row in units if row['code'] == 0x80} == {'KG', 'G'}
    assert {row['source_unit'] for row in units if row['code'] == 0x40} == {'CHEL'}
    assert tuple(row['source_unit'] for row in units) == UNITS

    with ZipFile(ARCHIVE) as archive:
        origin, old, _ = read_entry(archive.read('awk5.trd'), b'SP      C')
    offset = old.index(recorded)
    assert origin == 0x6000 and offset == 0x14BE and old.count(recorded) == 1
    new = payload(17)
    new_offset = 0x165A
    assert new[new_offset:new_offset + len(recorded)] == recorded
    assert new[new_offset + len(recorded):new_offset + len(recorded) + 2] == b'\x3a\x5f'

    # Проверка непрерывного хвоста от адресации TNN до RET, различаются только операнды.
    length = 0x4B
    old_reader = old[offset - length:offset]
    new_reader = new[new_offset - length:new_offset]
    operands = (
        (3, '8172', '1d74'), (8, 'ce9b', 'd29b'), (21, 'cf9b', 'd39b'),
        (27, 'd09b', 'd49b'), (40, 'ce9b', 'd29b'), (57, 'a8', 'a7'),
        (61, '2c', '1b'), (64, 'ba', 'a9'), (68, 'd4fa', '6df3'),
    )
    relocated = bytearray(old_reader)
    for index, before, after in operands:
        before, after = bytes.fromhex(before), bytes.fromhex(after)
        assert len(before) == len(after)
        assert old_reader[index:index + len(before)] == before
        relocated[index:index + len(after)] = after
    assert bytes(relocated) == new_reader
    assert old_reader[13:16] == new_reader[13:16] == bytes.fromhex('e6c020')
    flat = bytes(flat_action())
    assert flat[0x741D:0x7439] == recorded and flat[0x73D2:0x741D] == new_reader
    kind_selection = bytes.fromhex('321b9b e5 7dc6126f7e fe13280f fe101e0f2802 1e1b ed5fe6073c1809 7dc6116f5ec6ee6f7e')
    assert old[0x144E:0x1473] == flat[0x73AD:0x73D2] == kind_selection
    mapped_rows = json.loads((ROOT / 'Tools/Disasm/Reports/ActionCargoNotesMapping.json').read_bytes())['rows']
    destinations = []
    for label, index in (('black_metal_fragment', 0x0F), ('artifact', 0x1B)):
        row, field = divmod(index, 2)
        assert field == 1 and mapped_rows[row]['index'] == row
        destinations.append(dict(source_label=label, index=index, row=row, field='Price',
                                 row_author_name=mapped_rows[row]['author_name'],
                                 archive_address=0x9BD0 + index, current_address=0x9BD4 + index))
    return dict(passed=True, source_member=source['member'], source_name=source['name'],
                source_sha256=source['sha256'], table_sha256=sha256(recorded).hexdigest(),
                archived_file='awk5.trd:SP.C', archived_file_offset=offset, archived_runtime_table=0x7281,
                current_file_offset=new_offset, current_runtime_table=0x741D, current_runtime_reader=0x73D2,
                file_to_relocated_delta=0x23D, compared_reader_bytes=length, changed_operands=operands,
                records=units, opcode_aliases_outside_TNN=[0x3A, 0x5F],
                kind_selection_bytes=len(kind_selection), fallback_destinations=destinations,
                assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/TractorCargoUnitTableInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Подтверждены 28 авторских единиц TNN и два машинных потребителя таблицы')
