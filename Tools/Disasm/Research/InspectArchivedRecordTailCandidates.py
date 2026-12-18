"""Проверяет границы кандидатов на индексный доступ к хвосту записи в архивах.

Документация: ../../../Docs/ActionObjectRecords.md#ложные-индексные-опкоды-в-двух-ранних-копиях
"""
from hashlib import sha256
import json
import re
from zipfile import ZipFile

from CheckActionArchivedFileEnd import read_space_file
from CheckMissionOfferArchivePresence import iter_packed_streams
from CheckControlsArchivedHyperEffect import read_entry
from CheckControlsAuthorDemoHyperJump import MAIN, unpack
from CheckStationFlightCycle import DISK, ROOT, payload
from InspectFlightIndexedAccesses import indexed_access
from skoolkit.traceutils import disassemble


def tail_candidates(memory, origin):
    result = {}
    for pc in range(origin, len(memory) - 2):
        if memory[pc] not in (0xDD, 0xFD):
            continue
        operation, length = disassemble(memory, pc, prefix='#')
        access = indexed_access(memory[pc:pc + length])
        if access and 0x27 <= access[1] <= 0x3F:
            result[pc] = dict(operation=operation, bytes=memory[pc:pc + length].hex())
    return result


def inspect_physical_record_copies(archives):
    shapes = {stride: re.compile(rb'((?:\x00\x80.{%d}){8,60})\x80\x80.{%d}' %
                                 (stride - 2, stride - 2), re.S) for stride in (16, 32, 64, 128)}
    original = payload(17)[0x4100:0x4780]
    regions = [('original.trd', DISK)]
    for path in sorted(archives.glob('*.zip')):
        with ZipFile(path) as archive:
            regions.extend((name, archive.read(name)) for name in archive.namelist()
                           if name.lower().endswith(('.scl', '.trd')))
    layouts, aliases, demo_images = [], [], {}
    streams = 0
    for member, image in regions:
        expanded = list(iter_packed_streams(image))
        streams += len(expanded)
        for packed, codec, data in [(None, None, image), *expanded]:
            for stride, shape in shapes.items():
                for hit in shape.finditer(data):
                    count = len(hit[1]) // stride
                    body = hit[0]
                    row = dict(member=member, packed_offset=packed, codec=codec, offset=hit.start(),
                               step=stride, empty_slots=count, bytes_sha256=sha256(body).hexdigest())
                    if count == 25:
                        assert stride in (32, 64)
                        baseline = original if stride == 64 else b''.join(
                            original[i:i + 32] for i in range(0, len(original), 64))
                        assert body == baseline
                        row['nonzero_body_bytes'] = sum(bool(byte) for i, byte in enumerate(body) if i % stride >= 2)
                        layouts.append(row)
                        if packed is not None:
                            demo_images[member] = data
                    else:
                        entries = [item for item in layouts if item['member'] == member and
                                   item['packed_offset'] == packed and hit.start() == item['offset'] + item['step']]
                        entry, = entries
                        assert count == 12 and stride == 2 * entry['step']
                        row['real_array_step'] = entry['step']
                        aliases.append(row)
    assert len(regions) == 12 and streams == 144
    assert len(layouts) == len(aliases) == 9
    assert {(row['member'], row['packed_offset'], row['offset']) for row in layouts} == {
        ('original.trd', None, 0x3DC00), ('original.trd', None, 0x45000),
        ('AWAK_SDC.SCL', None, 0x2BC91), ('AWAK_SDC.SCL', None, 0x33091),
        ('awk1.trd', None, 0x7FF00), ('awk5.trd', None, 0x7C400),
        ('SPACE.SCL', None, 0x665D), ('AWAKEN_D.SCL', 0x24636, 0x4800),
        ('CITY53.SCL', 0x358F1, 0x4800),
    }
    assert set(demo_images) == {'AWAKEN_D.SCL', 'CITY53.SCL'}
    demo = demo_images['AWAKEN_D.SCL']
    assert demo == demo_images['CITY53.SCL'] and len(demo) == 0x9F88

    # Контроль сохраняет обнаружение массива при ненулевом хвосте и проверяет ложный двойной шаг.
    sample = bytearray(original)
    sample[0x27] = 0xA5
    hit, = shapes[64].finditer(sample)
    assert len(hit[1]) // 64 == 25 and hit[0][0x27] == 0xA5
    alias, = shapes[128].finditer(sample + bytes(64))
    assert alias.start() == 64 and len(alias[1]) // 128 == 12
    return dict(images_checked=len(regions), decoded_streams=streams, layouts=layouts,
                stride_aliases=aliases, body_pattern_allows_arbitrary_bytes=True,
                positive_control_detected_nonzero_tail=True,
                demo_main_binaries_identical=True, demo_main_sha256=sha256(demo).hexdigest(),
                demo_main_bytes=len(demo), current_runtime_accesses_resolved=False)


def inspect_space_candidates(space, origin):
    memory = bytes(origin) + space
    candidates = tail_candidates(memory, origin)
    call_sites = (0x6BEE, 0x6BFC, 0x6C0A, 0x6DE2, 0x6DF0, 0x6DFE)
    read_sites = {0xDE87: (0xDD9B, 0x68), 0xDE9E: (0xDDB1, 0x69), 0xDEBA: (0xDDCC, 0x6A),
                  0xDED7: (0xDDE8, 0x68), 0xDEEE: (0xDDFE, 0x69), 0xDF84: (0xDD9B, 0x68),
                  0xDF95: (0xDDB1, 0x69), 0xDFB1: (0xDDCC, 0x6A), 0xDFCE: (0xDDE8, 0x68),
                  0xDFDF: (0xDDFE, 0x69)}
    assert set(candidates) == {pc + 2 for pc in (*call_sites, *read_sites)}
    for pc in call_sites:
        assert memory[pc:pc + 7] == bytes.fromhex('cd45fd cb2c cb1d')
        assert disassemble(memory, pc, prefix='#') == ('CALL #FD45', 3)
        assert disassemble(memory, pc + 3, prefix='#') == ('SRA H', 2)
        assert disassemble(memory, pc + 5, prefix='#') == ('RR L', 2)
        candidates[pc + 2].update(actual_opcode_pc=pc, call_target=0xFD45,
                                  context=memory[pc:pc + 7].hex())
    for pc, (address, register_opcode) in read_sites.items():
        assert memory[pc:pc + 8] == (bytes((0x3A,)) + address.to_bytes(2, 'little')
                                      + bytes((0xCB, 0x2F, register_opcode, 0xCB, 0x2D)))
        assert disassemble(memory, pc, prefix='#') == (f'LD A,(#{address:04X})', 3)
        assert disassemble(memory, pc + 3, prefix='#') == ('SRA A', 2)
        candidates[pc + 2].update(actual_opcode_pc=pc, absolute_address=address,
                                  context=memory[pc:pc + 8].hex())
    return candidates


def inspect():
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    with ZipFile(archives / 'ArchiveAwakenSources.zip') as archive:
        origin, sp_data, _ = read_entry(archive.read('awk5.trd'), b'SP      C')
    with ZipFile(archives / 'ArchiveAwakenAuthor.zip') as archive:
        demo_data = unpack(archive.read('AWAKEN_D.SCL'), MAIN)
    space_data, space_metadata = read_space_file(archives / 'ArchiveAwakenSpace.zip')
    assert origin == space_metadata['origin'] == 0x6000
    assert list(tail_candidates(bytes.fromhex('DD7E27 FDCB3F46'), 0)) == [0, 3]
    assert list(tail_candidates(bytes.fromhex('DD7E26 FD773F'), 0)) == [3]
    sp, demo = (bytes(origin) + data for data in (sp_data, demo_data))
    sp_candidates = tail_candidates(sp, origin)
    assert sp_candidates == {0x71B3: dict(operation='LD (IY+#38),E', bytes='fd7338')}
    assert sp[0x7188] == sp[0x71BD] == 0xC9
    addresses = [int.from_bytes(sp[pos:pos + 2], 'little') for pos in range(0x7189, 0x71BD, 2)]
    assert len(addresses) == 26 and min(addresses) == 0x6F80 and max(addresses) == 0xAD8D
    assert addresses[21:23] == [0x73FD, 0x7438]
    assert sp[0x73FD:0x7405] == bytes.fromhex('CB7C 2004 09 C3CA71')
    sp_candidates[0x71B3].update(address_words=[0x73FD, 0x7438], first_target_opcode='BIT 7,H')

    reads = {0xDDF0: 0xDD00, 0xDE0C: 0xDD1B, 0xDE29: 0xDD37, 0xDE40: 0xDD4D,
             0xDE5C: 0xDD68, 0xDEE1: 0xDD00, 0xDEFD: 0xDD1B, 0xDF1A: 0xDD37,
             0xDF2B: 0xDD4D, 0xDF47: 0xDD68}
    demo_candidates = tail_candidates(demo, origin)
    assert set(demo_candidates) == {pc + 2 for pc in reads}
    for pc, addr in reads.items():
        assert disassemble(demo, pc, prefix='#') == (f'LD A,(#{addr:04X})', 3)
        assert disassemble(demo, pc + 3, prefix='#') == ('SRA A', 2)
        assert demo[pc + 5:pc + 8] in (bytes.fromhex('68CB2D'), bytes.fromhex('69CB2D'),
                                       bytes.fromhex('6ACB2D'))
        demo_candidates[pc + 2].update(actual_opcode_pc=pc, absolute_address=addr,
                                       first_two_opcodes=demo[pc:pc + 5].hex())
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                copies=[dict(copy=name, origin=origin, size=len(data), sha256=sha256(data).hexdigest(),
                             candidates=candidates) for name, data, candidates in
                        (('SPACE.SCL:SPACE.C', space_data, inspect_space_candidates(space_data, origin)),
                         ('awk5.trd:SP.C', sp_data, sp_candidates),
                         ('AWAKEN_D.SCL:SPACE.C', demo_data, demo_candidates))],
                physical_record_copies=inspect_physical_record_copies(archives),
                complete_consumer_graph_proved=False, assembly_executed=False)


if __name__ == '__main__':
    report = ROOT / 'Tools/Disasm/Reports/ArchivedRecordTailCandidatesInspection.json'
    result = inspect()
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверено 27 ложных кандидатов на индексные обращения к хвосту записи')
