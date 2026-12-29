"""Упоминания ACTN в авторских исходниках и противоракетный писатель."""

from collections import Counter
from hashlib import sha256
import json
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE, load_sources
from ArchivedStormSources import instruction_head, OperandReader, storm_reference_blocks
from CheckControlsArchivedHyperEffect import read_entry
from CheckControlsAuthorDemoHyperJump import MAIN, unpack
from CheckStationFlightCycle import DISK, ROOT, payload
from InspectUnresolvedAuthorSymbols import inspect_all


def inspect():
    inventory = inspect_all(['ACTN'])
    text_sources = {(row['member'], row['name']): row['content'].split(b'\r') for row in load_sources()[0]}
    with ZipFile(ARCHIVE) as archive:
        origin, sp, _ = read_entry(archive.read('awk5.trd'), b'SP      C')
    archive_path = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenAuthor.zip'
    with ZipFile(archive_path) as archive:
        demo = unpack(archive.read('AWAKEN_D.SCL'), MAIN)
    assert origin == 0x6000
    current = payload(17)

    # Сверка декодирования команд STORM с его собственной таблицей команд.
    program = storm_reference_blocks()[1]['data']
    raw_mnemonics = program[0xB5CD - 0x6F19:0xB7B9 - 0x6F19]
    mnemonics = [raw_mnemonics[index:index + 4].decode('ascii').strip()
                 for index in range(0, len(raw_mnemonics), 4)]
    raw_operators = program[0x71A8 - 0x6F19:0x71D6 - 0x6F19]
    operators = [raw_operators[index:index + 2].decode('ascii').rstrip()
                 for index in range(0, len(raw_operators), 2)]
    storm_instructions = []
    for mention in inventory['structured_storm_inspection']['mentions']:
        raw = bytes.fromhex(mention['original_record_hex'])
        head = instruction_head(raw, mnemonics)
        reader = OperandReader(raw, operators)
        list(reader.walk())
        item = dict(source=mention['source'], line=mention['line'], mnemonic=head['mnemonic'],
                    operands=reader.operands, comments=reader.comments, raw=raw.hex())
        if head['mnemonic'] == 'SET':
            bit_token = raw[head['token_offset'] + 1]
            assert 0xDD <= bit_token <= 0xE4
            item['bit'] = bit_token - 0xDD
        storm_instructions.append(item)
    assert [(item['source'], item['line'], item['mnemonic'], item.get('bit'))
            for item in storm_instructions] == [
        ('BLK1    C', 425, 'SET', 0), ('BLK1    C', 426, 'SET', 3), ('BLK2    C', 109, 'ADD', None),
        ('BLK2    C', 496, 'LD', None), ('BLK6    C', 329, 'SET', 0), ('EQUS    C', 29, 'EQU', None),
    ]
    assert [row['operands'][0]['text'] for row in storm_instructions[:2]] == ['(IX+Actn)'] * 2

    text_bits = []
    for row in inventory['text_mentions']:
        raw = bytes.fromhex(row['raw_line_hex'])
        # ALASM SET и BIT с простым десятичным номером разряда перед операндом.
        for mnemonic, opcode in (('SET', b'\x05A\x06\x82'), ('BIT', b'\x05?\x06\x82')):
            position = raw.find(opcode)
            if position < 0:
                continue
            token = raw[position + len(opcode):].split(b',', 1)[0]
            assert len(token) == 1 and token in b'01234567'
            text_bits.append(dict(source=row['source'], line=row['line'], mnemonic=mnemonic, bit=int(token)))
    assert len(inventory['text_mentions']) == 25
    assert Counter((row['mnemonic'], row['bit']) for row in text_bits) == {
        ('SET', 0): 2, ('SET', 1): 1, ('SET', 2): 1, ('SET', 3): 1, ('BIT', 3): 1,
    }
    control = text_sources['awk1.trd', 'SETCONTRa']
    brain = text_sources['awk1.trd', 'BRAINPROa']
    assert 'ПРОТ.РАКЕТНАЯ СИСТЕМА'.encode('cp866') == control[511]
    assert 'ЕСЛИ ЭТО БЫЛ ПРОТИВОРАКЕТНЫЙ ЛАЗЕР'.encode('cp866') == brain[1159]

    # Сохранились обход записей, ветвь выбора цели и запись двух битов.
    records = []
    for label, data, file_offset, delta in (
        ('AWAKEN_D:SPACE.C', demo, 0x153F, 0x2D3),
        ('awk5.trd:SP.C', sp, 0x1318, 0x23D),
        ('Awakenv02:ACTION', current, 0x14B4, 0x23D),
    ):
        signature = bytes.fromhex('2D7EFE80C82C197EFE8028F47DC6116F4E2D2D2D46D6116F'
                                  '79FE1120E978FE1A20E4DDE52DE5DDE1DDCB0CC6DDCB0CDE')
        start = file_offset + 8 - len(signature)
        assert data.count(signature) == 1 and data[start:file_offset + 8] == signature
        if delta == 0x2D3:
            assert data[0x2A:0x35] == bytes.fromhex('21d362 110060 01631f edb0')
        else:
            assert data[0x36:0x43] == bytes.fromhex('214360 110042 d5 01fa01 edb0 c9')
            assert data[0x43:0x4A] == bytes.fromhex('3100c0 e5 110060')
            assert 0x6043 + 0x01FA == 0x6000 + delta
        records.append(dict(version=label, original_file_offset=file_offset,
                            runtime_set0=0x6000 + file_offset - delta,
                            runtime_set3=0x6000 + file_offset - delta + 4,
                            shared_data_hex=signature.hex()))
    return dict(passed=True, disk_sha256=sha256(DISK).hexdigest(), archive_sha256=inventory['archive_sha256'],
                examined_text_sources=129, examined_storm_sources=31, text_mentions=inventory['text_mentions'],
                explicit_text_bits=text_bits, storm_instructions=storm_instructions, matched_machine_code=records,
                explicit_source_high_bit_operation_found=False, runtime_high_bit_role_established=False,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = ROOT / 'Tools/Disasm/Reports/ArchivedActionFlagSymbolsInspection.json'
    report.write_text(json.dumps(inspect(), indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Сверены ACTN в авторских исходниках и противоракетные писатели трёх версий')
