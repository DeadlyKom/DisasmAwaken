"""Различение одноимённых полей SPEED и проверка машинных ссылок на SPEED/DALNO.

Документация: ../../../Docs/ActionArchivedBodyContext.md#одноимённые-speed-в-архивных-исходниках
"""

from hashlib import sha256
import json
import re
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE, ARCHIVE_SHA256, load_sources
from CheckControlsArchivedHyperEffect import read_entry
from CheckMissionOfferArchivePresence import find_all
from CheckStationFlightCycle import ROOT, payload
from InspectUnresolvedAuthorSymbols import inspect as inspect_storm


BYTE_OPERANDS = ('32', '3A')
WORD_OPERANDS = ('22', '2A', 'DD22', 'DD2A', 'FD22', 'FD2A',
                 'ED43', 'ED4B', 'ED53', 'ED5B', 'ED63', 'ED6B', 'ED73', 'ED7B')


def source_lines(sources, member, name, expected):
    source = next(row for row in sources if row['member'] == member and row['name'] == name)
    lines = source['content'].split(b'\r')
    for number, content in expected.items():
        assert lines[number - 1].startswith(content), (name, number, lines[number - 1])
    return dict(member=member, name=name, source_sha256=source['sha256'],
                lines={number: lines[number - 1].hex() for number in expected})


def direct_operand_candidates(data, origin, first):
    hits = []
    for width, opcodes in ((1, BYTE_OPERANDS), (2, WORD_OPERANDS)):
        for opcode in opcodes:
            for address in range(first - width + 1, first + 4):
                signature = bytes.fromhex(opcode) + address.to_bytes(2, 'little')
                for position in find_all(data, signature):
                    overlap = list(range(max(first, address), min(first + 4, address + width)))
                    hits.append(dict(file_PC=origin + position, address=address, width=width,
                                     overlap=overlap, bytes=signature.hex()))
    return hits


def inspect():
    assert sha256(ARCHIVE.read_bytes()).hexdigest() == ARCHIVE_SHA256
    sources, _, _ = load_sources(ARCHIVE)
    assert len(sources) == 129
    explicit_speed_plus_one = []
    next_byte = rb'(?<![A-Z0-9_])SPEED\s*\+\s*1(?!\d)'
    for source in sources:
        for line, raw in enumerate(source['content'].split(b'\r'), 1):
            if re.search(next_byte, raw, re.I):
                explicit_speed_plus_one.append((source['member'], source['name'], line))
    assert explicit_speed_plus_one == [('awk6.trd', 'BODYOCURa', 130)]
    cursor = source_lines(sources, 'awk6.trd', 'BODYOCURa', {
        128: 'ШАГ КУРСОРА'.encode('cp866'),
        129: bytes.fromhex('068c05200683037e2c32'),
        130: bytes.fromhex('068c052006832853706565642b31292c057e'),
        828: bytes.fromhex('5370656564068705200683037a2c31'),
    })
    state = source_lines(sources, 'awk6.trd', 'DATA_M  a', {
        896: b'SPEED',
        897: 'СКОРОСТЬ КУПЛЕННОГО КОРАБЛЯ,СКИМЕРА'.encode('cp866'),
        898: bytes.fromhex('068c05670683302c30'),
        900: 'ДАЛЬНОСТЬ ПОСЛЕДНЕЙ ВЫБРАННОЙ ЗВЕЗДЫ'.encode('cp866'),
        901: bytes.fromhex('44414c4e4f06870568068330'),
    })
    player = source_lines(sources, 'awk4.trd', 'EQUS    C', {
        95: b'Olen    EQU #20', 96: b'A3D     EQU 40;', 106: b'VARS    EQU #6700',
        107: b'Carsb   EQU VARS', 108: b'PLAYER  EQU Carsb+Olen*(A3D-1)',
        112: b'ACTION  EQU PLAYER+12', 113: b'SPEED   EQU ACTION+3',
    })
    player['speed_address'] = 0x6700 + 0x20 * (40 - 1) + 12 + 3
    assert player['speed_address'] == 0x6BEF
    land = source_lines(sources, 'awk4.trd', 'LAND2   C', {405: b'        LD HL,(SPEED)'})
    s3d = source_lines(sources, 'awk4.trd', 'S3D     C', {
        293: b'Speed   DW 0', 310: b'        LD A,(SPEED)', 314: b'        LD (Speed),HL',
    })
    storm = inspect_storm({'SPEED', 'DALNO'})
    assert storm['source_entries'] == 31

    action = payload(17)
    machine_files = []
    with ZipFile(ARCHIVE) as archive:
        s3d_origin, s3d_code, _ = read_entry(archive.read('awk2.trd'), b'S3D.C   C')
        s3d_pc = 0xEA7A
        s3d_raw = bytes.fromhex('3AEF6B B7 2600 F284EA 25 6F 292929292929 22C9DC')
        assert s3d_code[s3d_pc - s3d_origin:s3d_pc - s3d_origin + len(s3d_raw)] == s3d_raw
        for member, key, speed in (('awk1.trd', b'DATAS   C', 0x9C86),
                                   ('awk5.trd', b'SP      C', 0x9C84)):
            origin, block, _ = read_entry(archive.read(member), key)
            assert block[speed - origin:speed - origin + 4] == action[0x3C88:0x3C8C]
            hits = direct_operand_candidates(block, origin, speed)
            if member == 'awk1.trd':
                assert not hits
            else:
                assert hits == [dict(file_PC=0x7278, address=0x9C86, width=2,
                                     overlap=[0x9C86, 0x9C87], bytes='2a869c')]
                hits[0]['PC_after_transfer'] = hits[0]['file_PC'] - 0x23D
            machine_files.append(dict(member=member, name=key.decode('ascii'), logical_bytes=len(block),
                                      block_sha256=sha256(block).hexdigest(), speed_and_dalno_address=speed,
                                      candidate_operands=hits))
    # Контроль слова, начинающегося до первого исследуемого байта.
    assert direct_operand_candidates(b'\x2A\x83\x9C', 0x7200, 0x9C84) == [
        dict(file_PC=0x7200, address=0x9C83, width=2, overlap=[0x9C84], bytes='2a839c')]
    return dict(passed=True, archive_sha256=ARCHIVE_SHA256, explicit_speed_plus_one=explicit_speed_plus_one,
                text_sources=len(sources), cursor_step=cursor, saved_state=state,
                legacy_player_action_speed=player, legacy_land_reader=land, separate_s3d_word=s3d,
                compiled_s3d=dict(member='awk2.trd', PC=s3d_pc, bytes=s3d_raw.hex(),
                                  input_address=0x6BEF, output_address=0xDCC9, scale=64),
                storm_source_entries=storm['source_entries'], storm_mentions=storm['mentions'],
                archived_machine_files=machine_files, adjacent_word_control=True,
                current_fields_semantics_proved=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/SavedSpeedSymbolOriginsInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Различены одноимённые SPEED, найдено архивное чтение полного DALNO')
