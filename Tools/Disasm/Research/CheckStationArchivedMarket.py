"""Сверяет SPECTO, TWRM и CENS2 с исходными байтами STATIONF."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from CheckControlsArchivedHyperEffect import read_entry
from CheckIntro import ROOT


def declarations(lines, label, following):
    start, end = lines.index(label), lines.index(following)
    rows = []
    for line in lines[start + 1:end]:
        match = re.search(rb'\x05g([0-9,]+)(?:;(.*))?$', line)
        if match:
            values = bytes(int(value) for value in match[1].split(b','))
            name = (match[2] or b'').decode('cp866')
            rows.append((values, name))
    return rows


def check_consumer_bounds(archive_disk, station):
    source = read_entry(archive_disk, b'DOPPROC a')[1].split(b'\r')
    constants = read_entry(archive_disk, b'EQUS    a')[1].split(b'\r')
    assert constants[30] == bytes.fromhex('544b4f4c0688056606823330')
    assert [row.hex() for row in source[1153:1159]] == [
        '068c05200683038c2c53504543544f', '068c054a', '068c05200683038d2c43454e5332',
        '068c05200683038c2c545752532b31', '068c0520068303772c544b4f4c2d33', '52544231']
    assert [row.hex() for row in source[1243:1246]] == [
        '068c053006820577', '068c0533068303932c52544231', '068c05300682058c']
    assert [source[index].hex() for index in (1247, 1250, 1253)] == [
        '068c05200683037e2c03832b3029', '068c05200683037e2c03832b3229', '068c05200683037e2c03832b3429']
    assert station[0x493F:0x494C] == bytes.fromhex('21DC94 D9 DD211895 215695 061B')
    assert station[0x49D2:0x49F3] == bytes.fromhex(
        'DD23 DD23 05 C24CA9 2B 3600 23 DD7E00 77 23 3600 23 DD7E02 77 23 3600 23 DD7E04 77 C9')
    flow_bytes = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    pattern = re.compile(r'#([0-9A-F]{4})\b')
    matches = [(group['name'], row['address'], row['operation'])
               for group in json.loads(flow_bytes) for row in group['instructions']
               if any(0x94F6 <= int(value, 16) <= 0x94FA or 0x9552 <= int(value, 16) <= 0x9555
                      for value in pattern.findall(row['operation']))]
    assert matches == [('Station', 0x70AE, 'LD HL,#9555'), ('Station', 0xA90D, 'LD HL,#9555'),
                       ('Text', 0xC27E, 'LD DE,#9555'), ('Text', 0xC5D0, 'LD DE,#9555'),
                       ('Text', 0xC877, 'LD HL,#94FA')]
    return dict(author_loop_source='awk6.trd:DOPPROC.a:RTB1', author_TKOL=30,
                author_ordinary_row_count=27, author_final_IX_offsets=[0, 2, 4],
                current_ordinary_row_count=27, current_final_base_price_addresses=[0x954E, 0x9550, 0x9552],
                current_registered_literal_matches=matches, current_only_neighbour_bases_and_last_price_in_literal_window=True,
                control_flow_sha256=sha256(flow_bytes).hexdigest(),
                other_indirect_consumers_excluded=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    args = parser.parse_args()
    digest = sha256(args.archive.read_bytes()).hexdigest()
    assert digest == 'd3a9efb3b7d4dbd9a2c44f5ed4d43801723a2a9f6393e7266c7ebb57c6c3647b'
    with ZipFile(args.archive) as archive:
        archive_disk = archive.read('awk6.trd')
        _, source, _ = read_entry(archive_disk, b'DATA_M  a')
    _, station, _ = read_entry((ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes(), b'STATIONFC')
    lines = source.split(b'\r')
    categories = declarations(lines, b'SPECTO', b'TWRM')
    weights = declarations(lines, b'TWRM', b'CENS2')
    rules = declarations(lines, b'CENS2', b'TWRS')
    assert [len(categories), len(weights), len(rules)] == [30, 30, 31]
    assert all(len(value) == 1 for value, _ in categories + weights)
    assert all(len(value) == 2 for value, _ in rules[:30])
    assert rules[30] == (b'\x00', '')
    assert [name for _, name in categories] == [name for _, name in weights] == [name for _, name in rules[:30]]
    assert '0-АГРО,1-КУЛЬТ,2-ТЕХ,3-ОБЩ'.encode('cp866') in source
    for rows, start, end in ((categories, 0x34DC, 0x34FA), (weights, 0x34FA, 0x3518),
                             (rules, 0x3518, 0x3555)):
        assert b''.join(value for value, _ in rows) == station[start:end]
    assert b'\x05iTKOL*2' in b'\r'.join(lines[lines.index(b'TWRS') + 1:lines.index(b'TWRS') + 6])
    assert station[0x3555:0x3592] == bytes(60) + b'\xff'
    report = dict(passed=True, archive_sha256=digest, source='awk6.trd:DATA_M.a',
                  categories_exact_bytes=30, weights_exact_bytes=30, rules_exact_bytes=60,
                  declared_trailing_zero_offset=0x3554, authored_market_rows=30,
                  goods=[name for _, name in categories],
                  final_categories=list(station[0x34F7:0x34FA]),
                  consumer_bounds=check_consumer_bounds(archive_disk, station),
                  assembly_executed=False, native_execution=False)
    path = ROOT / 'Tools/Disasm/Reports/StationArchivedMarketVerification.json'
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', 'utf-8')
    print('DATA_M.a: 30 категорий, 30 кодов веса, 30 правил и отдельный нулевой байт совпадают')


if __name__ == '__main__':
    main()
