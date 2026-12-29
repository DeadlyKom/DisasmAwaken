"""Различие архивной и текущей упаковки узла, без назначения неизвестных полей по догадке."""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
import re
from zipfile import ZipFile

from ArchivedSourceInventory import load_sources
from CheckActionArchivedFileEnd import read_space_file
from CheckActionParameterActivation import flat_action
from CheckControlsAuthorDemoHyperJump import unpack
from CheckControlsArchivedHyperEffect import read_entry
from CheckIntro import ROOT
from CheckMissionOfferArchivePresence import iter_packed_streams
from CheckMusic import Simulator, get_registers, PC, SP
from CheckMusicGateTicks import Memory
from CheckStationFlightCycle import DISK


def check_archived_header_symbols(archive_path):
    sources, _, _ = load_sources(archive_path)
    entries = {(row['member'], row['name']): row['content'].split(b'\r') for row in sources}
    checks = [
        ('awk1.trd', '3DTABS  a', 120, [b'SETS:\x06\x87\x05g\x06\x830', b'INDX:\x06\x87\x05g\x06\x830']),
        ('awk3.trd', '3DTABS_ a', 92, [b'SETS:\x06\x87\x05g\x06\x830', b'INDX:\x06\x87\x05g\x06\x830']),
        ('awk4.trd', 'S3D     a', 288, [b'Sets\x06\x84\x05g0', b'Indx\x06\x84\x05g0']),
        ('awk6.trd', 'DATA3D  a', 315, [b'Sets\x06\x88\x05g\x06\x830', b'Indx\x06\x88\x05g\x06\x830']),
        ('awk4.trd', 'XR1     C', 559, [b'        POP HL', b'        LD (Sets),HL;BITS/IND']),
        ('awk4.trd', 'XR1     C', 579, [b'        LD A,(Sets+1);INDEX', b'        OR A',
                                        b'        JP M,VOXOBJ']),
        ('awk4.trd', 'XR1     C', 585, [b'        LD A,(Sets)', b'        BIT 2,A', b'        JR Z,La326']),
    ]
    for member, name, first, expected in checks:
        assert entries[member, name][first - 1:first - 1 + len(expected)] == expected
    return [dict(member=member, name=name, lines=[first, first + len(expected) - 1],
                 original_hex=[line.hex() for line in expected])
            for member, name, first, expected in checks]


def scan_queue_header_transfers(data):
    writer = re.compile(
        rb'\xC6\x0E\x32..\x6F\xF9(?P<extra>\xD5?)\xC5\x2A..\xE5\x2A..\xE5'
        rb'\x3A(?P<phase2>..)\xF5\x33\x2A(?P<phases>..)\xE5\x2A(?P<header>..)\xE5\xC3..', re.S)
    stack_reader = re.compile(
        rb'\xE5\xED\x73..\x2C\x2C\x2C\xF9\xE1\x22(?P<header>..)\xE1\x22(?P<phases>..)'
        rb'\x3B\xF1\x32(?P<phase2>..)\xE1\x22..\xD1\xED\x53..\xC1\xED\x43..\x31..', re.S)
    early_stack_reader = re.compile(
        rb'\xE5\xED\x73..\x2C\xF9\xE1\x22(?P<header>..)\xE1\x22(?P<phases>..)'
        rb'\x3B\xF1\x32(?P<phase2>..)(?:\xE1\x22..){4}\x31..', re.S)
    linear_reader = re.compile(
        rb'\xE5\x2C\x5E\x2C\x56\x2C\xED\x53(?P<header>..)'
        rb'\x5E\x2C\x56\x2C\xED\x53(?P<phases>..)\x7E\x2C\x32(?P<phase2>..)'
        rb'(?:\x5E\x2C\x56\x2C\xED\x53..){4}', re.S)
    found = []
    for role, pattern in (('writer', writer), ('stack_reader', stack_reader),
                          ('early_stack_reader', early_stack_reader), ('linear_reader', linear_reader)):
        for match in pattern.finditer(data):
            header, phases, phase2 = (int.from_bytes(match[field], 'little')
                                      for field in ('header', 'phases', 'phase2'))
            if phase2 - phases != 2:
                continue
            plus_one = role in ('linear_reader', 'early_stack_reader') or (
                role == 'writer' and match['extra'] == b'\xD5')
            found.append(dict(role=role, file_offset=match.start(), header_address=header,
                              phase_address=phases, header_offset=1 if plus_one else 3))
    return sorted(found, key=lambda row: row['file_offset'])


def inspect_archive_queue_transfers():
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    manifest = json.loads((archives / 'Manifest.json').read_bytes())
    images = [('original.trd', DISK)]
    for archive in manifest['archives']:
        path = ROOT / archive['path']
        assert sha256(path.read_bytes()).hexdigest() == archive['sha256']
        with ZipFile(path) as bundle:
            for member in archive['members']:
                if member['name'].lower().endswith(('.trd', '.scl')):
                    data = bundle.read(member['name'])
                    assert sha256(data).hexdigest() == member['sha256']
                    images.append((member['name'], data))
    rows = []
    for name, image in images:
        streams = list(iter_packed_streams(image))
        rows.append(dict(member=name, direct=scan_queue_header_transfers(image),
                         packed=[dict(offset=offset, codec=codec, sites=sites)
                                 for offset, codec, data in streams if (sites := scan_queue_header_transfers(data))],
                         streams=len(streams)))
    assert len(rows) == 12 and sum(row['streams'] for row in rows) == 144
    early = []
    for row in rows:
        sources = [(None, row['direct']), *((stream['offset'], stream['sites']) for stream in row['packed'])]
        for offset, sites in sources:
            for reader in (site for site in sites if site['role'] == 'early_stack_reader'):
                partners = [site for site in sites if site['role'] == 'writer'
                            and site['header_address'] == reader['header_address']
                            and site['phase_address'] == reader['phase_address']]
                assert len(partners) == 1 and partners[0]['header_offset'] == reader['header_offset'] == 1
                early.append((row['member'], offset, partners[0]['file_offset'], reader['file_offset']))
    assert early == [
        ('AWAKEN_D.SCL', 0x24636, 0x74FD, 0x75F9),
        ('awk1.trd', 0x74903, 0x6EFA, 0x6F29),
        ('SPACE.SCL', None, 0x9C05, 0x9C31),
        ('CITY53.SCL', 0x358F1, 0x74FD, 0x75F9),
    ], early
    return rows


def check_s3d_node(disk):
    origin, compiled, _ = read_entry(disk, b'S3D.C   C')
    assert origin == 0xC000 and len(compiled) == 0x3F17
    header = disk[63 * 16:64 * 16]
    assert header[:9] == b'S3D.C   C'
    assert (header[15] * 16 + header[14]) * 256 == 0x41000
    base = [0] * 65536
    base[origin:origin + len(compiled)] = compiled
    assert bytes(base[0xE9BC:0xE9DC]) == bytes.fromhex(
        'C6 0E 32 CC DC 6F F9 C5 2A 58 D2 E5 2A 46 D4 E5 '
        '3A 05 C2 F5 33 2A 03 C2 E5 2A C1 DC E5 C3 99 E7')
    assert bytes(base[0xE9E7:0xEA0E]) == bytes.fromhex(
        'E5 ED 73 0C EA 2C 2C 2C F9 E1 22 C1 DC E1 22 03 C2 3B F1 32 05 C2 '
        'E1 22 46 D4 D1 ED 53 58 D2 C1 ED 43 36 D2 31 00 00')
    assert bytes(base[0xEA0E:0xEA25]) == bytes.fromhex(
        '3A C2 DC B7 FA 12 6C CD DC D0 3A C1 DC CB 57 28 06 CD B0 D7 C3 3E EA')

    class NodeMemory(Memory):
        begin = end = 0

        def __getitem__(self, address):
            if isinstance(address, int) and self.begin <= address < self.end:
                reads.append(address - self.begin)
            return super().__getitem__(address)

    reads = []
    memory = NodeMemory(base)
    cpu = Simulator(memory)
    cases = 0
    for offset in range(0, 252, 14):
        node = 0xC700 + offset
        for seed in range(256):
            fields = (
                (0xDCC1, bytes((seed, 255 - seed))),
                (0xC203, bytes((seed ^ 0x36, seed ^ 0x60))),
                (0xC205, bytes((seed ^ 0x79,))),
                (0xD446, ((seed * 109) ^ 0x5678).to_bytes(2, 'little')),
                (0xD258, ((seed * 251) ^ 0x9ABC).to_bytes(2, 'little')),
                (0xD236, ((seed * 37) ^ 0xDEF0).to_bytes(2, 'little')),
            )
            depth_word = int.from_bytes(fields[-1][1], 'little')
            initial = bytes((seed + byte * 17) & 255 for byte in range(14))
            memory[node:node + 14] = initial
            for address, value in fields[:-1]:
                memory[address:address + len(value)] = value
            cpu.registers[:] = get_registers(dict(AF=offset << 8 | seed, BC=depth_word,
                HL=node, SP=0xBFFE, PC=0xE9BC), None, False)
            memory.writes = []
            memory.recording = True
            cpu.run(start=0xE9BC, stop=0xE799)
            memory.recording = False
            packed = initial[:3] + b''.join(value for _, value in fields)
            assert bytes(memory[node:node + 14]) == packed
            assert cpu.registers[SP] == node + 3 and memory[0xDCCC] == offset + 14
            assert Counter(address - node for address, _ in memory.writes
                           if node <= address < node + 14) == Counter((*range(3, 14), 6))
            # Заменяем весь рабочий снимок, чтобы проверить восстановление из самого узла.
            for address, value in fields:
                memory[address:address + len(value)] = bytes(byte ^ 0xFF for byte in value)
            cpu.registers[:] = get_registers(dict(HL=node, SP=0xBFFE, PC=0xE9E7), None, False)
            reads.clear()
            memory.begin, memory.end = node, node + 14
            memory.writes = []
            memory.recording = True
            cpu.run(start=0xE9E7, stop=0xEA0E)
            memory.recording = False
            memory.begin = memory.end = 0
            assert reads == [3, 4, 5, 6, 6, 7, 8, 9, 10, 11, 12, 13]
            assert not any(node <= address < node + 14 for address, _ in memory.writes)
            assert bytes(memory[node:node + 14]) == packed
            assert cpu.registers[SP] == 0xBFFC and bytes(memory[0xBFFC:0xBFFE]) == node.to_bytes(2, 'little')
            assert all(bytes(memory[address:address + len(value)]) == value for address, value in fields)
            cases += 1
    assert cases == 4608
    return dict(member='awk2.trd', file='S3D.C', slot=63, physical_offset=0x41000,
        file_sha256=sha256(compiled).hexdigest(), origin=origin, cases=cases, node_page=0xC7,
        writer=0xE9BC, reader=0xE9E7, normal_SP_restored_at=0xEA0B,
        header_word=0xDCC1, flag_bit_2_test=0xEA1B, index_sign_test=0xEA11,
        observed_node_reads=reads, header_offset=3, payload_bytes=11,
        skipped_offsets=[1, 2], IRQ_executed=False, later_children_executed=False)


def check_early_node(compiled, producer, writer, continuation, reader, page, free, fields):
    base = [0] * 65536
    base[0x6000:0x6000 + len(compiled)] = compiled
    header, phases, phase2, x, y, depth, extra = fields
    assert bytes(base[producer:producer + 8]) == (
        b'\xED\x4B' + depth.to_bytes(2, 'little') + b'\xED\x5B' + extra.to_bytes(2, 'little'))
    reader_end = reader + 0x27
    assert bytes(base[reader_end - 3:reader_end]) == b'\x31\x00\x00'
    reads = []

    class NodeMemory(Memory):
        begin = end = 0

        def __getitem__(self, address):
            if isinstance(address, int) and self.begin <= address < self.end:
                reads.append(address - self.begin)
            return super().__getitem__(address)

    memory = NodeMemory(base)
    cpu = Simulator(memory)
    cases = 0
    for offset in range(0, 252, 14):
        node = page + offset
        for seed in range(256):
            initial = bytes((seed + index * 17) & 255 for index in range(14))
            values = (
                bytes((seed, 255 - seed)),
                bytes((seed ^ 0x36, seed ^ 0x60)),
                bytes((seed ^ 0x79,)),
                *((seed * factor ^ salt).to_bytes(2, 'little') for factor, salt in
                  ((109, 0x5678), (251, 0x9ABC), (37, 0xDEF0), (71, 0xA17C))),
            )
            memory[node:node + 14] = initial
            for address, value in zip(fields, values):
                memory[address:address + len(value)] = value
            cpu.registers[:] = get_registers(dict(AF=offset << 8 | seed, HL=node,
                SP=0xBFFE, PC=producer), None, False)
            cpu.run(start=producer, stop=producer + 8)
            memory.writes = []
            memory.recording = True
            cpu.run(start=writer, stop=continuation)
            memory.recording = False
            packed = initial[:1] + b''.join(values)
            assert bytes(memory[node:node + 14]) == packed
            assert cpu.registers[SP] == node + 1 and memory[free] == offset + 14
            assert Counter(address - node for address, _ in memory.writes
                           if node <= address < node + 14) == Counter((*range(1, 14), 4))

            # Меняем рабочие поля, чтобы доказать, что читатель восстановит их из узла.
            for address, value in zip(fields, values):
                memory[address:address + len(value)] = bytes(byte ^ 0xFF for byte in value)
            cpu.registers[:] = get_registers(dict(HL=node, SP=0xBFFE, PC=reader), None, False)
            reads.clear()
            memory.begin, memory.end = node, node + 14
            memory.writes = []
            memory.recording = True
            cpu.run(start=reader, stop=reader_end)
            memory.recording = False
            memory.begin = memory.end = 0
            assert reads == [1, 2, 3, 4, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13]
            assert not any(node <= address < node + 14 for address, _ in memory.writes)
            assert bytes(memory[node:node + 14]) == packed
            assert cpu.registers[SP] == 0xBFFC and bytes(memory[0xBFFC:0xBFFE]) == node.to_bytes(2, 'little')
            assert all(bytes(memory[address:address + len(value)]) == value
                       for address, value in zip(fields, values))
            cases += 1
    assert cases == 4608
    return dict(payload_sha256=sha256(compiled).hexdigest(), producer=producer, writer=writer,
        reader=reader, reader_stop=reader_end, node_page=page, free_offset=free, cases=cases,
        work_addresses=dict(header=header, phases=phases, phase2=phase2, x=x, y=y,
                            depth=depth, extra=extra),
        header_offset=1, depth_offset=10, extra_offset=12, observed_node_reads=reads)


def check_early_sorted_insert(compiled, entry, stop, page, free_offset, fields):
    base = [0] * 65536
    base[0x6000:0x6000 + len(compiled)] = compiled
    memory = Memory(base)
    cpu = Simulator(memory)
    cursor_cases = {
        entry + 0x1D: 'DD6E0A DD660B ED42',
        entry + 0x2B: 'DD6E0C DD660D ED52',
        entry + 0x4B: 'FD6E0A FD660B ED42',
        entry + 0x5D: 'FD6E0C FD660D ED52',
    }
    for address, encoded in cursor_cases.items():
        expected = bytes.fromhex(encoded)
        assert bytes(base[address:address + len(expected)]) == expected

    # Проверяем равные ключи, границы знака и переполненные разности.
    keys = (0, 1, 0x7FFF, 0x8000, 0xFFFE, 0xFFFF)
    head_offset = free_offset - 1
    free = 28
    counts = Counter()
    zero_offset_equal_comparisons = 0
    for head, tail in ((0, 14), (14, 0)):
        for modes, depth, extra, key, other_key in product(range(8), keys, keys, keys, keys):
            fresh_mode, head_mode, tail_mode = (0x80 if modes & mask else 0 for mask in (1, 2, 4))
            values = (bytes((fresh_mode | 1, 0x37)), b'\x12\x34', b'\x56', b'\x78\x9A',
                      b'\xBC\xDE', depth.to_bytes(2, 'little'), extra.to_bytes(2, 'little'))
            for address, value in zip(fields, values):
                memory[address:address + len(value)] = value
            memory[head_offset:free_offset + 1] = bytes((head, free))
            memory[page + head:page + head + 14] = (
                bytes((tail, head_mode)) + bytes(8)
                + key.to_bytes(2, 'little') + other_key.to_bytes(2, 'little'))
            memory[page + tail:page + tail + 14] = (
                bytes((1, tail_mode)) + bytes(8)
                + other_key.to_bytes(2, 'little') + key.to_bytes(2, 'little'))

            # Рассчитываем положение по знаку разности после сброса Carry командой OR.
            head_delta = other_key - extra if fresh_mode | head_mode else key - depth
            tail_delta = key - extra if fresh_mode | tail_mode else other_key - depth
            if head_delta & 0x8000:
                chain = (free, head, tail)
                counts['before_head'] += 1
            elif tail_delta & 0x8000:
                chain = (head, free, tail)
                counts['between_nodes'] += 1
            else:
                chain = (head, tail, free)
                counts['after_tail'] += 1
            if (head == 0 and head_delta == 0) or (tail == 0 and tail_delta == 0 and not head_delta & 0x8000):
                zero_offset_equal_comparisons += 1
            cpu.registers[:] = get_registers(dict(SP=0xBFFE, PC=entry), None, False)
            cpu.run(start=entry, stop=stop)
            assert memory[head_offset:free_offset + 1] == [chain[0], free + 14]
            assert [memory[page + offset] for offset in chain] == [*chain[1:], 1]
            assert bytes(memory[page + free + 1:page + free + 14]) == b''.join(values)
    assert sum(counts.values()) == 16 * len(keys) ** 4 and len(counts) == 3
    assert zero_offset_equal_comparisons > 0
    return dict(entry=entry, stop=stop, compare_opcodes=cursor_cases,
                key_values=keys, header_mode_masks=list(range(8)), insertion_counts=counts,
                cases=sum(counts.values()), depth_offset=10, extra_offset=12,
                zero_offset_equal_comparisons=zero_offset_equal_comparisons,
                uses_extra_when_either_header_bit_7_set=True,
                compares_wrapped_difference_sign=True, rendering_executed=False)


def check_early_matrix_selector(image, header, selector):
    memory = Memory([0] * 0x6000 + list(image))
    assert bytes(memory[selector:selector + 7]) == b'\x21' + header.to_bytes(2, 'little') + b'\xCB\x46\x28\x2D'
    axis, general = selector + 7, selector + 7 + 0x2D
    cpu = Simulator(memory)
    for sets in range(256):
        memory[header:header + 2] = [sets, 255 - sets]
        cpu.registers[:] = get_registers(dict(SP=0xBFFE), None, False)
        cpu.run(start=selector, stop=axis if sets & 1 else general)
        assert cpu.registers[SP] == 0xBFFE
        assert memory[header:header + 2] == [sets, 255 - sets]
    outer = None
    if header == 0x9C00:
        assert bytes(memory[0xCF50:0xCF5B]) == bytes.fromhex('21009C 3A0B9C A6 CB47 200C')
        for mask_bit in (0, 1):
            for sets in range(256):
                memory[header] = sets
                memory[0x9C0B] = 0xFE | mask_bit
                cpu.registers[:] = get_registers(dict(SP=0xBFFE), None, False)
                target = 0xCF67 if sets & mask_bit else 0xCF5B
                cpu.run(start=0xCF50, stop=target)
                assert cpu.registers[SP] == 0xBFFE
        outer = dict(entry=0xCF50, mask_address=0x9C0B, true_address=0xCF67,
                     false_address=0xCF5B, cases=512, operand='SETS AND RAM[#9C0B], bit 0')
    return dict(header=header, selector=selector, one_axis_start=axis, general_start=general,
                sets_values_checked=256, outer_dispatch=outer, matrix_body_executed=False)


def check_early_nodes(archive_path):
    folder = archive_path.parent
    with ZipFile(folder / 'ArchiveAwakenAuthor.zip') as archive:
        demo = unpack(archive.read('AWAKEN_D.SCL'), 0x24636)
    with ZipFile(folder / 'ArchiveCity53.zip') as archive:
        city = unpack(archive.read('CITY53.SCL'), 0x358F1)
    with ZipFile(archive_path) as archive:
        awk1 = next(raw for offset, _, raw in iter_packed_streams(archive.read('awk1.trd'))
                    if offset == 0x74903)
    space, info = read_space_file(folder / 'ArchiveAwakenSpace.zip')
    assert len(demo) == len(city) == 0x9F88 and len(awk1) == 0x9F8D
    # Сравниваем только исполненные диапазоны, содержимое остальных мест может различаться.
    for first, end in ((0xD454, 0xD45C), (0xD4FD, 0xD51E), (0xD5F9, 0xD620)):
        assert city[first - 0x6000:end - 0x6000] == demo[first - 0x6000:end - 0x6000]
    variants = (
        ('demo', demo, 0xD454, 0xD4FD, 0xD099, 0xD5F9, 0x8F00, 0xA53F,
         (0xA52D, 0x921E, 0x9220, 0xE3C7, 0xE2D6, 0xE2B4, 0xCC1E)),
        ('awk1', awk1, 0xCE51, 0xCEFA, 0xC694, 0xCF29, 0x9600, 0x9C25,
         (0x9C00, 0x9C02, 0x9C04, 0xDD1C, 0xDC5E, 0xDC3C, 0x9C20)),
        ('space', space[:info['logical_length']], 0xD5FF, 0xD6A8, 0xD09F, 0xD6D4, 0x9300, 0x9AB4,
         (0x9A9E, 0x9AA0, 0x9AA2, 0xE491, 0xE3D3, 0xE3B1, 0xCC1E)),
    )
    results = dict(city_payload_sha256=sha256(city).hexdigest(), rendering_executed=False)
    for (name, image, producer, writer, stop, reader, page, free, fields), selector in zip(
            variants, (0xD651, 0xCF8C, 0xD72C), strict=True):
        results[name] = check_early_node(image, producer, writer, stop, reader, page, free, fields)
        results[name]['sorted_insert'] = check_early_sorted_insert(image, producer, stop, page, free, fields)
        results[name]['matrix_selector'] = check_early_matrix_selector(image, fields[0], selector)
    results['city_has_same_tested_instructions'] = city[0x7454:0x751E] == demo[0x7454:0x751E]
    assert results['city_has_same_tested_instructions']
    assert city[0x7651:0x7658] == demo[0x7651:0x7658]
    results['city_matrix_selector_matches_demo'] = True
    return results


def main():
    archive_path = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenSources.zip'
    digest = sha256(archive_path.read_bytes()).hexdigest()
    assert digest == 'd3a9efb3b7d4dbd9a2c44f5ed4d43801723a2a9f6393e7266c7ebb57c6c3647b'
    with ZipFile(archive_path) as archive:
        origin, compiled, _ = read_entry(archive.read('awk6.trd'), b'D3D     C')
        _, source, _ = read_entry(archive.read('awk6.trd'), b'CLPXR1  a')
        s3d_disk = archive.read('awk2.trd')
    assert origin == 0xC000
    old_base = [0] * 65536
    old_base[origin:origin + len(compiled)] = compiled
    current_base = flat_action()
    assert bytes(old_base[0xEECD:0xEEEE]) == bytes.fromhex(
        'C6 0E 32 03 CF 6F F9 D5 C5 2A 38 DA E5 2A F6 DA E5 '
        '3A 20 C2 F5 33 2A 1E C2 E5 2A FA CE E5 C3 AE EC')
    assert bytes(current_base[0xE486:0xE4A6]) == bytes.fromhex(
        'C6 0E 32 A2 9B 6F F9 C5 2A C4 D7 E5 2A B6 D9 E5 '
        '3A 14 9B F5 33 2A 12 9B E5 2A 8D 9B E5 C3 E2 E0')
    rows = source.split(b'\r')
    start = next(i for i, row in enumerate(rows) if row.startswith(b'La272\x06'))
    fragment = rows[start:start + 18]
    assert fragment[4:6] == [b'\x06\x8c\x05- \x05\x8b', b'\x06\x8c\x05- \x05\x8a']
    assert fragment[-3:] == [b'\x06\x8c\x05 \x06\x83\x03\x8c,(Sets)',
                              b'\x06\x8c\x05- \x05\x8c', b'\x06\x8c\x053\x06\x83L9efc']
    memories = [Memory(old_base), Memory(current_base)]
    cpus = [Simulator(memory) for memory in memories]
    cases = 0
    for offset in range(0, 252, 14):
        for seed in range(256):
            # Создаём различимые слова снимка и начальный шаблон всех четырнадцати байтов.
            header, phases = seed | ((255 - seed) << 8), ((seed * 73) ^ 0xA15C) & 65535
            x, y, depth, extra = ((seed * factor) ^ salt for factor, salt in
                                  ((257, 0x1234), (109, 0x5678), (71, 0x9ABC), (37, 0xDEF0)))
            x, y, depth, extra = (value & 65535 for value in (x, y, depth, extra))
            phase2 = seed ^ 0x96
            node = 0x8F00 + offset
            initial_node = bytes((seed + i * 17) & 255 for i in range(14))
            for version, (memory, cpu) in enumerate(zip(memories, cpus)):
                memory.recording = False
                memory[node:node + 14] = initial_node
                fields = ((0xCEFA, header), (0xC21E, phases), (0xDAF6, x), (0xDA38, y)) if version == 0 else (
                    (0x9B8D, header), (0x9B12, phases), (0xD9B6, x), (0xD7C4, y))
                for address, value in fields:
                    memory[address:address + 2] = value.to_bytes(2, 'little')
                memory[0xC220 if version == 0 else 0x9B14] = phase2
                cpu.registers[:] = get_registers(dict(AF=offset << 8 | seed, HL=node, DE=extra,
                    BC=depth, SP=0xBFFE, PC=0xEECD if version == 0 else 0xE486), None, False)
                memory.writes = []
                memory.recording = True
                stop = 0xECAE if version == 0 else 0xE0E2
                for _ in range(30):
                    if cpu.registers[PC] == stop:
                        break
                    cpu.run()
                else:
                    raise AssertionError(('Не достигнуто продолжение', version, offset, seed))
                memory.recording = False
                # Сравниваем физическую раскладку, дополнительное архивное слово сдвигает начало на два байта.
                packed = header.to_bytes(2, 'little') + phases.to_bytes(2, 'little') + bytes([phase2])
                packed += x.to_bytes(2, 'little') + y.to_bytes(2, 'little') + depth.to_bytes(2, 'little')
                begin = 1 if version == 0 else 3
                if version == 0:
                    packed += extra.to_bytes(2, 'little')
                expected = initial_node[:begin] + packed
                assert bytes(memory[node:node + 14]) == expected
                assert cpu.registers[SP] == node + begin
                written = {address for address, value in memory.writes if node <= address < node + 14}
                assert written == set(range(node + begin, node + 14))
                assert memory[0xCF03 if version == 0 else 0x9BA2] == offset + 14
            cases += 1
    report = dict(passed=True, cases=cases, machine_executions=cases * 2,
        archive_sha256=digest, archived_compiled='awk6.trd:D3D.C', archived_source='awk6.trd:CLPXR1.a',
        archived_fragment_hex=[row.hex() for row in fragment],
        archived_writer=0xEECD, current_writer=0xE486, node_bytes=14,
        archived_header_offset=1, current_header_offset=3,
        archived_extra_tail_word_offset=12, archived_extra_push='DE',
        archived_header_low_symbol='SETS', archived_header_high_symbol='INDX',
        archived_header_symbol_evidence=check_archived_header_symbols(archive_path),
        archive_queue_transfers=inspect_archive_queue_transfers(),
        early_plus1_writer_and_reader=check_early_nodes(archive_path),
        earlier_s3d_writer_and_reader=check_s3d_node(s3d_disk),
        archived_final_sp_offset=1, current_final_sp_offset=3,
        current_bytes_1_2_preserved=True, node_link_preserved=True,
        current_global_role_of_bytes_1_2_proved=False, interrupt_padding_intent_proved=False,
        full_queue_composition_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/RenderQueueLegacyHeaderVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    early = report['early_plus1_writer_and_reader']
    early_cases = sum(early[version]['cases'] for version in ('demo', 'awk1', 'space'))
    print(f'Проверены {cases} пар раскладок и {early_cases} циклов записи и чтения раннего узла.')


if __name__ == '__main__':
    main()
