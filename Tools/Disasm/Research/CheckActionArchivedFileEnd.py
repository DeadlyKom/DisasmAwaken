"""Границы SP.C и SPACE.C и физические хвосты исходного TRD и SCL.

Документация: ../../../Docs/ActionArchivedFileEnd.md, ../../../Docs/ActionObjectRecords.md,
../../../Docs/ActionTimedDecayState.md.
"""
import argparse
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from zipfile import ZipFile

from ProbeShipPreviewCallbacks import payload
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from CheckMusicGateTicks import Memory
from CheckControlsArchivedHyperEffect import read_entry
from PackedResourceCodec import decode
from skoolkit.simutils import A, F, H, IYh, IYl, L


def compare_archived_sp(archive):
    with ZipFile(archive) as bundle:
        disk = bundle.read('awk5.trd')
    slot = 68
    header = disk[slot * 16:(slot + 1) * 16]
    assert header[:9] == b'SP      C'
    address, length = (int.from_bytes(header[i:i + 2], 'little') for i in (9, 11))
    disk_start = (16 * header[15] + header[14]) * 256
    archived = disk[disk_start:disk_start + header[13] * 256]
    current = payload(17)
    assert (address, length, len(archived)) == (0x6000, 0x984B, 0x9900)
    assert archived[length - 3:length] == bytes.fromhex('C3 1E F7')
    assert current[0x9863:0x9866] == bytes.fromhex('C3 35 F7')
    # Ветви адресуют те же места с поправкой #17. Хвост вызова меняет кадр IX.
    delta = 0x17
    assert int.from_bytes(archived[length - 2:length], 'little') + delta == 0xF735
    start, end = 0x97C6, 0x984F
    relocated = bytearray(archived[start - delta:end - delta])
    addresses = (0x97D8, 0x97DD, 0x97E4, 0x97EF, 0x97F7, 0x9806,
                 0x980B, 0x9810, 0x981C, 0x9823, 0x982A)
    for offset in addresses:
        index = offset - start
        old = int.from_bytes(relocated[index:index + 2], 'little')
        relocated[index:index + 2] = (old + delta).to_bytes(2, 'little')
    target = 0x97CC - start
    assert relocated[target:target + 2] == b'\x7E\xF0'
    relocated[target:target + 2] = b'\x75\xF0'
    assert relocated == current[start:end]
    assert archived[end - delta:length] == bytes.fromhex('11 61 EF 19 7E 23 66 6F 11 45 F8 D5 E9 CD 61 E5 C3 1E F7')
    assert current[end:0x9866] == bytes.fromhex('11 50 EF 19 7E 23 66 6F DD E5 11 5E F8 D5 E9 DD E1 CD 5C E5 C3 35 F7')
    assert archived[length:] == bytes(0xB5) and current[0x9866:] == bytes(0x79A)
    return dict(archive_sha256=sha256(archive.read_bytes()).hexdigest(), disk_member='awk5.trd', slot=slot,
                archived_origin=address, archived_logical_end_exclusive=address + length,
                archived_sector_end_exclusive=address + len(archived), archived_sector_suffix_bytes=0xB5,
                current_origin=0x6000, current_dispatch_end_exclusive=0xF866,
                current_logical_end_exclusive=0x10000, current_loaded_zero_tail_bytes=0x79A,
                compared_dispatch_prefix_bytes=end - start, relocated_operands=addresses,
                class18_target_old=0xF07E, class18_target_current=0xF075,
                historical_loop_target=0xF71E, current_loop_target=0xF735)


def compare_scl(archive):
    with ZipFile(archive) as bundle:
        scl = bundle.read('AWAK_SDC.SCL')
    assert scl[:8] == b'SINCLAIR' and int.from_bytes(scl[-4:], 'little') == sum(scl[:-4])
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    renamed = {3: (b'_awaken_B', b' AWAKEN B'), 25: (b'PANELN  C', b'PANEL   C'),
               28: (b'PANEL   C', b'PANELFF C')}
    assert scl[8] == 28
    results = []
    panels = {}
    position = 9 + 14 * scl[8]
    for index, slot in enumerate(range(3, 31)):
        header = scl[9 + 14 * index:23 + 14 * index]
        size = 256 * header[13]
        entry = disk[slot * 16:(slot + 1) * 16]
        disk_start = (16 * entry[15] + entry[14]) * 256
        physical = scl[position:position + size]
        assert header[9:] == entry[9:14] and physical == disk[disk_start:disk_start + size]
        assert (header[:9], entry[:9]) == renamed.get(slot, (header[:9], header[:9]))
        results.append(dict(scl_index=index, trd_slot=slot, scl_key=header[:9].decode('cp866'),
                            trd_key=entry[:9].decode('cp866'), allocated_bytes=size,
                            logical_bytes=int.from_bytes(entry[11:13], 'little'),
                            physical_sha256=sha256(physical).hexdigest()))
        if slot in (25, 28):
            packed = int.from_bytes(physical[4:6], 'little')
            raster = decode(physical[:packed], physical[packed:packed + 2])['data']
            assert len(raster) == 6912
            panels[slot] = dict(packed_bytes=packed, unpacked_bytes=len(raster),
                                unpacked_sha256=sha256(raster).hexdigest(), byte_at_daeb=raster[0x1AEB])
        position += size
    assert position == len(scl) - 4 and panels[25]['byte_at_daeb'] == 0x04
    return dict(archive_sha256=sha256(archive.read_bytes()).hexdigest(),
                scl_checksum_verified=True, files=results, panel_screens=panels)


def check_space_records(old, current):
    base, marker, stride = 0xA100, 0xA420, 0x20
    assert old[0x4100:0x4440] == (b'\x00\x80' + bytes(30)) * 25 + b'\x80\x80' + bytes(30)
    for index in range(26):
        offset = 0x4100 + index * stride
        current_offset = 0x4100 + index * 64
        assert old[offset:offset + stride] == current[current_offset:current_offset + stride]
        assert current[current_offset + stride:current_offset + 64] == bytes(32)

    entry, templates = 0x6ADD, 0x6A4F
    assert old[0xADD:0xAEF] == bytes.fromhex('012000 21E1A0 09 7E FE80 C2E36A 2B 7E FE80 C8')
    assert old[0xB50:0xB63] == bytes.fromhex('010800 FD09 FD7E01 FE80 C1 D1 E1 C8 D9 23 C3E36A')
    assert old[0xA77:0xA79] == b'\xFF\x80'
    rows = [old[offset:offset + 8] for offset in range(0xA4F, 0xA77, 8)]
    assert len(rows) == 5 and all(row[1] != 0x80 for row in rows)

    # Запускаем настоящий сканер свободных записей после EXX, задаём только рамку и координаты.
    cases = 0
    for coordinates in ((0, 0, 0), (0x1234, 0xFEDC, 0x0080), (0xFFFA, 0x7FFD, 0xFFFD)):
        for occupied in range(26):
            memory = Memory(list(bytes(0x6000) + old))
            for index in range(occupied):
                memory[base + index * stride + 1] = 1
            memory[0xBFFE:0xC000] = [0xFF, 0x3F]
            expected = memory[base:marker + stride]
            created = min(len(rows), 25 - occupied)
            for index, row in enumerate(rows[:created], occupied):
                offset = index * stride
                for position, coordinate in zip((0, 2, 4), coordinates, strict=True):
                    delta = int.from_bytes(row[position:position + 2], 'little')
                    expected[offset + position:offset + position + 2] = ((coordinate + delta) & 0xFFFF).to_bytes(2, 'little')
                expected[offset + 6:offset + 0x14] = bytes((row[6], 0, row[7], 0, 9)) + bytes(7) + b'\x12\xFF'
            cpu = Simulator(memory)
            cpu.registers[:] = get_registers({'^HL':coordinates[0], '^DE':coordinates[1], '^BC':coordinates[2],
                                             'IX':0xB020, 'IY':templates, 'SP':0xBFFE, 'PC':entry}, None, False)
            memory.writes = []
            memory.recording = True
            for _ in range(1600):
                if cpu.registers[PC] == 0x3FFF:
                    break
                cpu.run()
            assert (cpu.registers[PC], cpu.registers[SP]) == (0x3FFF, 0xC000), (coordinates, occupied)
            assert memory[base:marker + stride] == expected, (coordinates, occupied)
            record_writes = [(address, value) for address, value in memory.writes if base <= address < marker + stride]
            assert len(record_writes) == len(set(address for address, _ in record_writes)) == created * 0x14
            assert all(value == expected[address - base] for address, value in record_writes)
            assert all(base <= address < marker or 0xBFF4 <= address < 0xBFFE for address, _ in memory.writes)
            cases += 1
    return dict(start=base, marker=marker, stride=stride, slots_before_marker=25,
                old_prefix_bytes_matching_action=26 * stride, action_extra_bytes_per_slot=32,
                allocator_scan=0x6AE3, template_base=templates, template_stride=8,
                template_record_count=len(rows), allocator_cases=cases,
                written_record_offsets=list(range(0x14)), prepared_coordinates=True)


def check_record_decay(space, sp, action):
    versions = (
        ('SPACE.C', space, 0x7AE4, 0xF708, 0xF6F5, 0x770B, 0x7710, 0xF872, 0xA100, False),
        ('SP.C', sp, 0xF709, 0xEF61, 0xF838, 0xF653, 0xF39D, 0xF101, 0xA200, True),
        ('ACTION', action, 0xF720, 0xEF50, 0xF84F, 0xF66A, 0xF394, 0xF0F8, 0xA100, True),
    )
    results = []
    for name, data, setup, table, dispatch, entry, free, tail, record, mark_reuse in versions:
        memory = Memory(list(bytes(0x6000) + data.ljust(0xA000, b'\x00')))
        assert bytes(memory[setup:setup + 9]) == bytes.fromhex('DD360A07 DD361112 C9')
        assert bytes(memory[dispatch:dispatch + 7]) == b'\x11' + table.to_bytes(2, 'little') + b'\x19\x7E\x23\x66'
        assert bytes(memory[table + 14:table + 16]) == entry.to_bytes(2, 'little')
        assert bytes(memory[entry:entry + 3]) == bytes.fromhex('DD3511')
        free_bytes = bytes.fromhex('DD360180 DD360000' + (' DD3618FF' if mark_reuse else '') + ' C9')
        assert bytes(memory[free:free + len(free_bytes)]) == free_bytes
        memory[0xBFFE:0xC000] = [0xFF, 0x3F]
        cpu = Simulator(memory)
        counts = dict(setup=1, expired=0, zero_scale=0, halved=0)
        memory[record + 0x0A] = memory[record + 0x11] = 0xA5
        cpu.registers[:] = get_registers({'IX':record, 'SP':0xBFFE, 'PC':setup}, None, False)
        memory.writes = []
        memory.recording = True
        for _ in range(3):
            cpu.run()
        memory.recording = False
        assert (cpu.registers[PC], cpu.registers[SP]) == (0x3FFF, 0xC000)
        assert memory.writes == [(record + 0x0A, 7), (record + 0x11, 0x12)]
        for lifetime in range(256):
            for scale in (0, 1, 2, 127, 128, 255):
                for carry in (0, 1):
                    memory[record:record + 2] = [0x34, 0x12]
                    memory[record + 0x10:record + 0x12] = [scale, lifetime]
                    memory[record + 0x18] = 0x5A
                    cpu.registers[:] = get_registers({'AF':0xA500 | carry, 'IX':record,
                                                     'SP':0xBFFE, 'PC':entry}, None, False)
                    memory.writes = []
                    memory.recording = True
                    for _ in range(12):
                        if cpu.registers[PC] in (tail, 0x3FFF):
                            break
                        cpu.run()
                    memory.recording = False
                    expected = [(record + 0x11, (lifetime - 1) & 0xFF)]
                    if lifetime == 1:
                        expected += [(record + 1, 0x80), (record, 0)]
                        if mark_reuse:
                            expected.append((record + 0x18, 0xFF))
                        assert (cpu.registers[PC], cpu.registers[SP]) == (0x3FFF, 0xC000)
                        assert cpu.registers[:2] == [0xA5, 0x42 | carry]
                        counts['expired'] += 1
                    else:
                        if scale:
                            expected.append((record + 0x10, scale // 2))
                        assert (cpu.registers[PC], cpu.registers[SP]) == (tail, 0xBFFE)
                        assert cpu.registers[0] == scale // 2
                        counts['halved' if scale else 'zero_scale'] += 1
                    assert memory.writes == expected, (name, lifetime, scale, carry, memory.writes)
        results.append(dict(version=name, setup=setup, dispatch_table=table, state07_entry=entry,
                            if_expired=free, shared_tail=tail, writes_reuse_on_expiry=mark_reuse, cases=counts))
    return results


def read_space_entry(archive, key):
    with ZipFile(archive) as bundle:
        scl = bundle.read('SPACE.SCL')
    assert scl[:8] == b'SINCLAIR' and int.from_bytes(scl[-4:], 'little') == sum(scl[:-4])
    headers = [scl[9 + 14 * i:23 + 14 * i] for i in range(scl[8])]
    slot = next(i for i, header in enumerate(headers) if header[:9] == key)
    header = headers[slot]
    origin, logical_length = (int.from_bytes(header[i:i + 2], 'little') for i in (9, 11))
    physical_size = header[13] * 256
    start = 9 + len(headers) * 14 + sum(h[13] * 256 for h in headers[:slot])
    old = scl[start:start + physical_size]
    assert sum(h[13] * 256 for h in headers) == len(scl) - 4 - 9 - len(headers) * 14
    assert 0 < logical_length <= physical_size == len(old)
    return old, dict(archive_sha256=sha256(archive.read_bytes()).hexdigest(), scl_sha256=sha256(scl).hexdigest(),
                     scl_slot=slot, origin=origin, logical_length=logical_length)


def read_space_file(archive):
    old, metadata = read_space_entry(archive, b'SPACE   C')
    assert (metadata['scl_slot'], metadata['origin'], metadata['logical_length'], len(old)) == (3, 0x6000, 0x9F08, 0xA000)
    assert old[0x9F08:] == bytes(0xF8)
    return old, metadata


def compare_space_tail(archive, source_archive):
    old, metadata = read_space_file(archive)
    origin, logical_length = metadata['origin'], metadata['logical_length']

    current = payload(17)
    old_entry, current_entry = 0xFE63, 0xB044
    previous = old[old_entry - origin:logical_length]
    present = current[current_entry - origin:0x50E9]
    assert len(previous) == len(present) == 165
    assert previous[-1] == present[-1] == 0xC9
    normalized = bytearray(previous)
    operands = []
    for offset, opcode, size, old_value, new_value in (
        (0x03, 0x26, 1, 0x90, 0x99), (0x22, 0x26, 1, 0x8F, 0x98),
        (0x32, 0x32, 2, 0x7897, 0x6D0E), (0x61, 0xE2, 2, 0xFECC, 0xB0AD),
        (0x66, 0xE2, 2, 0xFECC, 0xB0AD), (0x6A, 0x32, 2, 0x78A5, 0x6D1C),
        (0x99, 0xE2, 2, 0xFF04, 0xB0E5), (0x9E, 0xE2, 2, 0xFF04, 0xB0E5),
        (0xA2, 0x32, 2, 0x78B3, 0x6D2A),
    ):
        assert previous[offset - 1] == present[offset - 1] == opcode
        assert previous[offset:offset + size] == old_value.to_bytes(size, 'little')
        assert present[offset:offset + size] == new_value.to_bytes(size, 'little')
        normalized[offset:offset + size] = new_value.to_bytes(size, 'little')
        operands.append(dict(offset=offset, opcode=opcode, old=old_value, current=new_value, width=size))
    assert normalized == present
    assert old[0x2F00:0x3100] == current[0x3800:0x3A00]
    for address in (0x7897, 0x78A5, 0x78B3):
        assert old[address - origin - 1:address - origin + 1] == b'\x3E\x00'

    source_map_bytes = (ROOT / 'Tools/Disasm/Reports/SourceMap.json').read_bytes()
    ranges = []
    for item in json.loads(source_map_bytes):
        if item['slot'] != 17 or item['kind'] != 'unclassified':
            continue
        offset, length = item['offset'], item['length']
        assert current[offset:offset + length] == bytes(length) == (ROOT / item['path']).read_bytes()
        ranges.append(dict(offset=offset, length=length,
                           old_nonzero_bytes=sum(bool(byte) for byte in old[offset:offset + length])))
    # Последний открытый байт #FF7F предшествует области изменений вершин с #FF80.
    assert (len(ranges), sum(row['length'] for row in ranges)) == (41, 1777)
    assert max(row['offset'] + row['length'] for row in ranges) == 0x9F80
    assert sum(max(0, min(logical_length - row['offset'], row['length'])) for row in ranges) == 1662
    assert sum(row['old_nonzero_bytes'] for row in ranges) == 1578
    assert sum(row['old_nonzero_bytes'] > 0 for row in ranges) == 34
    with ZipFile(source_archive) as bundle:
        sp_origin, sp, _ = read_entry(bundle.read('awk5.trd'), b'SP      C')
    assert sp_origin == origin
    return dict(**metadata, source_map_sha256=sha256(source_map_bytes).hexdigest(),
                logical_end_exclusive=origin + logical_length, sector_padding_bytes=0xF8,
                old_coefficient_routine=old_entry, current_coefficient_routine=current_entry,
                matched_code_bytes_after_operand_translation=len(present), operands=operands,
                matching_lookup_table_bytes=512, unknown_action_ranges_at_same_offsets=ranges,
                object_record_comparison=check_space_records(old, current),
                record_decay_comparison=check_record_decay(old, sp, current))


def compare_demo_candidate_selection(demo, current):
    origin = 0x6000
    old_entry, new_entry = 0xFDC9, 0xE9C2
    old_body = demo[old_entry-origin:0x9E07]
    new_body = current[new_entry-origin:0x8A00]
    assert len(old_body) == len(new_body) == 62
    normalized = old_body
    for old,new,count in ((0xFDEE,0xE9E7,2),(0xA46E,0xA01B,1),(0xFDD1,0xE9CA,3),
                          (0x6277,0xE6A7,1),(0xFF35,0xEAE9,1),(0xFE05,0xE9FE,1)):
        operand = old.to_bytes(2,'little')
        assert normalized.count(operand) == count
        normalized = normalized.replace(operand,new.to_bytes(2,'little'))
    assert normalized == new_body
    assert demo[0x2A:0x35] == bytes.fromhex('21 D3 62 11 00 60 01 63 1F ED B0')
    helper = bytes.fromhex('67 AF CB 3C 1F CB 3C 1F C5 01 00 A8 6F 09 C1 C9')
    assert demo[0x654A-origin:0x655A-origin] == helper
    current_helper = bytes.fromhex('2E 00 CB 3F CB 1D CB 3F CB 1D C6 A1 67 C9')
    assert current[0xE6A7-origin:0xE6B5-origin] == current_helper
    mapper = Simulator([0]*65536)
    mapper.memory[0xBFFE:0xC000] = [0xFF,0x3F]
    for entry,body,base in ((0x6277,helper,0xA800),(0xE6A7,current_helper,0xA100)):
        mapper.memory[entry:entry+len(body)] = body
        for index in range(256):
            mapper.registers[:] = get_registers(dict(SP=0xBFFE),None,False)
            mapper.registers[A] = index
            mapper.run(start=entry,stop=0x3FFF)
            assert (mapper.registers[H] << 8 | mapper.registers[L]) == base+64*index
            assert mapper.registers[SP] == 0xC000

    profiles = (
        ('different_nearest', (0,1,0xFE), ((0x800,0x700,0),(0x900,0,0)), ((1,9),(0,8))),
        ('different_nearest_reversed_list', (1,0,0xFE), ((0x800,0x700,0),(0x900,0,0)), ((1,9),(0,8))),
        ('equal_only_after_change', (0,1,0xFE), ((0x800,0x700,0),(0x800,0,0)), ((1,8),(0,8))),
        ('equal_both_versions', (1,0,0xFE), ((0x800,0,0),(0x800,0,0)), ((1,8),(1,8))),
        ('distance_equal_to_initial_threshold', (0,0xFE), ((0x7F00,0x8000,0),), ((0x2A,255),(0,128))),
        ('skip_stale_candidate', (0,0xFF,1,0xFE), ((0x8000,0,0),(0x800,0,0)), ((1,8),(1,8))),
        ('no_ordinary_candidates', (0xFF,0xFE), (), ((0x2A,255),(0x2A,255))),
    )
    evidence = []
    for name,candidates,words,expected in profiles:
        observed = []
        for variant in (0,1):
            image = (demo,current)[variant]
            record_base = (0xA800,0xA100)[variant]
            list_base = (0xA46F,0xA01C)[variant]
            chosen = (0xFE05,0xE9FE)[variant]
            distance = (0xFDEE,0xE9E7)[variant]
            entry = (old_entry,new_entry)[variant]
            memory = [0]*65536
            memory[origin:origin+len(image)] = image
            if variant == 0:
                # Результат исходного LDIR для фиксированного ядра MAIN.
                memory[0x6000:0x7F63] = demo[0x2D3:0x2236]
            for index,coords in enumerate(words):
                start = record_base+64*index
                memory[start:start+6] = b''.join(word.to_bytes(2,'little') for word in coords)
            reference = record_base+3*64
            memory[reference:reference+6] = bytes(6)
            memory[chosen] = 0x2A
            memory[list_base:list_base+len(candidates)] = candidates
            memory[0xBFFE:0xC000] = [0xFF,0x3F]
            cpu = Simulator(memory)
            cpu.registers[:] = get_registers(dict(IX=reference,SP=0xBFFE),None,False)
            cpu.run(start=entry,stop=0x3FFF)
            assert (cpu.registers[PC],cpu.registers[SP]) == (0x3FFF,0xC000)
            assert (cpu.registers[H] << 8 | cpu.registers[L]) == list_base+len(candidates)-1
            assert (cpu.registers[A],memory[distance]) == expected[variant]
            assert memory[chosen] == cpu.registers[A]
            result_list = tuple(memory[list_base:list_base+len(candidates)])
            assert result_list == ((0xFF,)+candidates[1:] if name == 'skip_stale_candidate' else candidates)
            observed.append(dict(chosen=cpu.registers[A],closest_high=memory[distance],after_list=result_list))
        evidence.append(dict(profile=name,indices=candidates,component_words=words,
                            demo=observed[0],current=observed[1]))
    return dict(demo_entry=old_entry,current_entry=new_entry,cpu_executions=2*len(profiles),
        normalized_scanner_bytes=len(new_body),address_mapper_cases=512,profiles=evidence,
        prepared_candidates_and_reference=True,full_game_paths_executed=False)


def compare_demo_record_pool(demo, current):
    origin, stride, count = 0x6000, 0x40, 25
    old_base, new_base = 0xA800, 0xA100
    length = stride*(count+1)
    expected_pool = (b'\x00\x80'+bytes(stride-2))*count + b'\x80\x80'+bytes(stride-2)
    assert demo[old_base-origin:old_base-origin+length] == expected_pool
    assert current[new_base-origin:new_base-origin+length] == expected_pool
    old_entry, new_entry = 0xFDA4, 0xE9A1
    assert demo[old_entry-origin:old_entry-origin+37] == bytes.fromhex(
        '21 C1 A7 11 40 00 19 7E FE 80 20 FA 2D 7E FE 80 C8 7D C6 18 6F '
        '7E 36 00 3C 08 7D D6 17 6F 08 28 E5 08 2D 08 C9')
    assert current[new_entry-origin:new_entry-origin+33] == bytes.fromhex(
        'FD 21 C0 A0 11 40 00 FD 19 FD 7E 01 FE 80 20 F7 FD 7E 00 FE 80 C8 '
        'FD 7E 18 FD 36 18 00 3C 28 E7 C9')

    class ObservedPool(Memory):
        def __getitem__(self, address):
            if self.recording and isinstance(address,int) and self.base <= address < self.end:
                self.reads.append(address-self.base)
            return super().__getitem__(address)

    outcomes = []
    for data,base,entry,position_registers in (
            (demo,old_base,old_entry,(H,L)),(current,new_base,new_entry,(IYh,IYl))):
        memory = ObservedPool([0]*65536)
        memory.base, memory.end = base, base+length
        memory.recording = False
        memory[origin:origin+len(data)] = data
        memory[0xBFFE:0xC000] = [0xFF,0x3F]
        cpu = Simulator(memory)
        initial = get_registers(dict(SP=0xBFFE),None,False)
        selections, skips, marker_returns = 0,0,0
        for index in range(count):
            prefix = bytearray(expected_pool)
            for occupied in range(index):
                prefix[occupied*stride+1] = 0
            for reuse in range(256):
                pool = prefix.copy()
                pool[index*stride+0x18] = reuse
                cpu.memory[base:base+length] = pool
                cpu.registers[:] = initial
                memory.reads, memory.writes = [], []
                memory.recording = True
                cpu.run(start=entry,stop=0x3FFF)
                memory.recording = False
                target = index+int(reuse == 0xFF)
                high,low = position_registers
                assert (cpu.registers[high] << 8 | cpu.registers[low]) == base+stride*target
                assert (cpu.registers[PC],cpu.registers[SP]) == (0x3FFF,0xC000)
                expected_a = (0x80 if target == count else 1) if reuse == 0xFF else reuse+1
                assert cpu.registers[A] == expected_a
                assert bool(cpu.registers[F] & 0x40) == (target == count)
                expected_reads = [occupied*stride+1 for occupied in range(index)]
                expected_reads.extend(index*stride+field for field in (1,0,0x18))
                expected_writes = [(base+index*stride+0x18,0)]
                if target != index:
                    expected_reads.extend(target*stride+field for field in (1,0))
                    if target < count:
                        expected_reads.append(target*stride+0x18)
                        expected_writes.append((base+target*stride+0x18,0))
                assert memory.reads == expected_reads and memory.writes == expected_writes
                pool[index*stride+0x18] = 0
                assert bytes(cpu.memory[base:base+length]) == pool
                skips += reuse == 0xFF
                marker_returns += target == count
                selections += target < count
        assert (selections,skips,marker_returns) == (6399,25,1)
        outcomes.append(dict(entry=entry,base=base,marker=base+count*stride,
            selected=selections,single_pass_clear_and_skip=skips,marker_returns=marker_returns))
    return dict(pool_sha256=sha256(expected_pool).hexdigest(),bytes_per_version=length,
        record_stride=stride,ordinary_records=count,shared_physical_zero_tail_bytes=26*(stride-0x27),
        cpu_cases=2*count*256,outcomes=outcomes,full_pool_compared=True,pool_read_offsets=[0,1,0x18],
        pool_write_offsets=[0x18],
        unknown_tail_current_role_proved=False)


def compare_demo_distance_tail():
    from CheckControlsAuthorDemoHyperJump import MAIN, unpack

    archive = ROOT/'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenAuthor.zip'
    with ZipFile(archive) as bundle:
        scl = bundle.read('AWAKEN_D.SCL')
    demo = unpack(scl, MAIN)
    footer = MAIN+int.from_bytes(scl[MAIN+4:MAIN+6], 'little')
    assert scl[footer:footer+13] == b'SPACE   C\x00\x60\x88\x9F'
    assert len(demo) == 0x9F88 and demo[-1] == 0xC9
    origin, old_entry, new_entry = 0x6000, 0xFF35, 0xEAE9
    current = payload(17)
    old_code = demo[old_entry-origin:]
    new_code = current[new_entry-origin:0x8B41]
    reduction = 0x4D
    normalized = bytearray(old_code[:reduction])
    assert len(old_code) == 83 and len(new_code) == 88
    for offset in (0x0C,0x26,0x40):
        assert normalized[offset] == 0xA7 and new_code[offset] == 0xB7
        normalized[offset] = 0xB7
        assert normalized[offset+3] == new_code[offset+3] == 0xF2
        target = int.from_bytes(normalized[offset+4:offset+6],'little')+new_entry-old_entry
        normalized[offset+4:offset+6] = target.to_bytes(2,'little')
    assert normalized == new_code[:reduction]
    assert old_code[reduction:] == bytes.fromhex('D1 7C B2 D1 B2 C9')
    assert new_code[reduction:] == bytes.fromhex('D1 7C BA 30 01 7A D1 BA D0 7A C9')

    old_calls = [(0x63FE,0x0A),(0xF5F9,0x01),(0xFDEA,0xFF),(0xFEF9,0x02)]
    new_calls = [(0x625B,0x0A),(0xE9E3,0xFF),(0xF025,0x01),(0xF061,0x02),(0xF35E,0x02)]
    for image,entry,calls in ((demo,old_entry,old_calls),(current,new_entry,new_calls)):
        for pc,threshold in calls:
            key = b'\xCD'+entry.to_bytes(2,'little')+bytes((0xFE,threshold))
            offset = pc-origin
            if pc == 0x625B and image is current:
                offset += 0x23D
            assert image[offset:offset+5] == key

    limits = (1,2,10,255)
    changes = {threshold:0 for threshold in limits}
    different = 0
    for x,y,z in product(range(129),repeat=3):
        before,after = x | y | z,max(x,y,z)
        different += before != after
        for threshold in limits:
            changes[threshold] += (before < threshold) != (after < threshold)
    assert changes == {1:0,2:0,10:432,255:6564} and different == 1918740

    cpus = []
    for image in (demo,current):
        memory = [0]*65536
        memory[origin:origin+len(image)] = image
        memory[0xBFFE:0xC000] = [0xFF,0x3F]
        cpus.append(Simulator(memory))
    words = (0,1,0xFF,0x100,0x700,0x800,0x900,0x7FFF,0x8000,0x8100,0xFEFF,0xFFFF)
    initial = get_registers(dict(IX=0xA100,IY=0xA140,SP=0xBFFE),None,False)
    base = (0x2F18,0xF110,0x8000)
    for offsets in product(words,repeat=3):
        for cpu,entry in zip(cpus,(old_entry,new_entry)):
            for index in range(3):
                cpu.memory[0xA100+2*index:0xA102+2*index] = list(base[index].to_bytes(2,'little'))
                cpu.memory[0xA140+2*index:0xA142+2*index] = list(((base[index]+offsets[index]) & 65535).to_bytes(2,'little'))
            cpu.registers[:] = initial
            cpu.run(start=entry,stop=0x3FFF)
            assert (cpu.registers[PC],cpu.registers[SP]) == (0x3FFF,0xC000)
        x,y,z = [min(word,65536-word)>>8 for word in offsets]
        assert (cpus[0].registers[A],cpus[1].registers[A]) == (x | y | z,max(x,y,z))

    ranges = []
    for row in json.loads((ROOT/'Tools/Disasm/Reports/SourceMap.json').read_bytes()):
        if row['slot'] != 17 or row['kind'] != 'unclassified':
            continue
        offset,length = row['offset'],row['length']
        assert current[offset:offset+length] == bytes(length) == (ROOT/row['path']).read_bytes()
        old_bytes = demo[offset:offset+length]
        overlap = max(0,min(offset+length,len(demo))-max(offset,old_entry-origin))
        ranges.append(dict(offset=offset,length=length,archived_present=len(old_bytes),
            archived_nonzero=sum(value != 0 for value in old_bytes),archived_distance_bytes=overlap))
    assert len(ranges) == 41
    assert tuple(sum(row[key] for row in ranges) for key in ('length','archived_present','archived_nonzero','archived_distance_bytes')) == (
        1777,1777,1704,71)
    # Из последних девяти байтов вычислителя в открытых диапазонах остался только #FF7F.
    assert demo[0x9F7F:] == bytes.fromhex('2F 67 23 D1 7C B2 D1 B2 C9')
    assert any(row['offset'] == 0x9F7F and row['length'] == 1 for row in ranges)
    assert all(row['archived_nonzero'] for row in ranges)
    return dict(archive_sha256=sha256(archive.read_bytes()).hexdigest(),scl_sha256=sha256(scl).hexdigest(),
        expanded_sha256=sha256(demo).hexdigest(),scl_stream_offset=MAIN,origin=origin,length=len(demo),
        archived_distance=old_entry,current_distance=new_entry,shared_prefix_bytes_after_translation=reduction,
        old_combination='bitwise OR',new_combination='maximum',cpu_cases_per_version=len(words)**3,
        computed_high_byte_triples=129**3,triples_with_different_results=different,
        threshold_decision_changes=changes,archived_CALL_thresholds=old_calls,current_CALL_thresholds=new_calls,
        complete_candidate_selection=compare_demo_candidate_selection(demo,current),
        object_pool_and_allocator=compare_demo_record_pool(demo,current),
        same_offset_unclassified_ranges=ranges,global_original_zero_tail_usage_proved=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_archive', type=Path)
    parser.add_argument('scl_archive', type=Path)
    args = parser.parse_args()
    reports = ROOT / 'Tools/Disasm/Reports'
    result = dict(passed=True, archived_dispatch=compare_archived_sp(args.source_archive),
                  scl_physical_identity=compare_scl(args.scl_archive),
                  space_tail_comparison=compare_space_tail(
                      ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenSpace.zip', args.source_archive),
                  demo_distance_tail_comparison=compare_demo_distance_tail(),
                  original_disk_purpose_of_tail_proved=False, assembly_executed=False, native_execution=False)
    (reports / 'ActionArchivedFileEndVerification.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print('Сверены границы SP.C и SPACE.C, объекты SPACE, State07 в трёх редакциях и 28 файлов AWAK_SDC.SCL.')


if __name__ == '__main__':
    main()
