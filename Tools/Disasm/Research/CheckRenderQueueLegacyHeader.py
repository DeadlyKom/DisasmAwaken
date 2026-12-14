"""Различие архивной и текущей упаковки узла, без назначения неизвестных полей по догадке."""
from collections import Counter
from hashlib import sha256
import json
from zipfile import ZipFile

from ArchivedSourceInventory import load_sources
from CheckActionParameterActivation import flat_action
from CheckControlsArchivedHyperEffect import read_entry
from CheckIntro import ROOT
from CheckMusic import Simulator, get_registers, PC, SP
from CheckMusicGateTicks import Memory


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
        earlier_s3d_writer_and_reader=check_s3d_node(s3d_disk),
        archived_final_sp_offset=1, current_final_sp_offset=3,
        current_bytes_1_2_preserved=True, node_link_preserved=True,
        current_global_role_of_bytes_1_2_proved=False, interrupt_padding_intent_proved=False,
        full_queue_composition_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/RenderQueueLegacyHeaderVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Проверены {cases} пар раскладок на исходных инструкциях, архивный SETS находился по +1, текущий заголовок по +3.')


if __name__ == '__main__':
    main()
