"""Происхождение снимка RDS и четыре управляющих бита ранней дуги STARHIDE."""
from hashlib import sha256
from itertools import product
import json
import re
from zipfile import ZipFile

from ArcWorkspaceTable import ORIGINAL
from CheckActionArchivedFileEnd import read_space_entry
from CheckControlsArchivedHyperEffect import read_entry
from CheckIntro import ROOT
from CheckMissionOfferArchivePresence import iter_packed_streams
from CheckStationFlightCycle import payload
from ArchivedSourceInventory import load_sources
from CheckMusic import PC, SP, Simulator, get_registers
from CheckMapCharacterTextIdentity import constant_HL_candidates
from InspectActionRecordByte11Accesses import constant_pair_candidates
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from skoolkit.simutils import A, B, C, D, E, F, H, L, R, T, xA, xF


def match_readers(hits, old, current, origin):
    start, stop = 0xDFC3, 0xE6B3
    old_code = old[start - origin:stop - origin]
    assert old_code == current[start - origin:stop - origin]
    encodings = {
        b'\x03~,(RDS)': (bytes.fromhex('3AADDF'), 'A'),
        b'\x03\x8b,(RDS)': (bytes.fromhex('ED5BADDF'), 'DE'),
    }
    addresses = []
    for operand, (encoding, register) in encodings.items():
        offset = old_code.find(encoding)
        while offset != -1:
            addresses.append((start + offset, register, operand, encoding.hex()))
            offset = old_code.find(encoding, offset + 1)
    addresses.sort()
    assert [row[0] for row in addresses] == [
        0xDFE6, 0xE044, 0xE05F, 0xE0C6, 0xE0F9, 0xE11E, 0xE12A,
        0xE165, 0xE176, 0xE194, 0xE1AC, 0xE20C, 0xE27C,
    ]
    reads = [row for row in hits if row['name'] == 'CIRCMATHa' and row['line'] != 30]
    assert len(addresses) == len(reads)
    rows = []
    for (address, register, operand, encoded), source in zip(addresses, reads):
        assert bytes.fromhex(source['raw_line_hex']).endswith(operand)
        rows.append(dict(address=address, register=register, source_line=source['line'], hex=encoded))
    return dict(address_range=[start, stop - 1], identical_bytes=len(old_code), reads=rows)


def check_starhide_quadrant(current):
    archive = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenSpace.zip'
    starhide, metadata = read_space_entry(archive, b'STARHIDEC')
    assert (metadata['scl_slot'], metadata['origin'], metadata['logical_length']) == (4, 0xC000, 0x3C5C)
    memory = list(bytes(0xC000) + starhide + bytes(0x4000 - len(starhide)))
    assert starhide[0x2E00:0x3000] == current[0x2900:0x2B00]
    assert bytes(memory[0xE2C7:0xE2D0]) == bytes.fromhex('E5 26EE 6F 5E 24 56 E1 C9')
    assert current[0x265D:0x2666] == bytes.fromhex('E5 26E9 6F 5E 24 56 E1 C9')
    assert bytes(memory[0xDEAF:0xDEB4]) == bytes.fromhex('D9 010300 D9')
    for pc in (0xDF0C, 0xDFE6):
        assert bytes(memory[pc:pc + 6]) == bytes.fromhex('D9 78 D9 3223E1')
    assert bytes(memory[0xE06E:0xE07B]) == bytes.fromhex('E5 D9 0D D9 A7 ED52 DABBE0 CAABE0')
    assert bytes(memory[0xE0AB:0xE0C3]) == bytes.fromhex(
        'C5 79 90 C1 380A 2808 C37BE0 CBD0 C3C1E0 D9 0D 20F7 CBD8 0C D9')
    assert bytes(memory[0xE21A:0xE23E]) == bytes.fromhex(
        '79 FE30 CB5B 08 78 FE78 CB53 280C 300B 08 2804 3038 180E D0 1833 D0 08 2804 305D 1818 D0 1858')

    cpu = Simulator(memory)
    memory[0xBFFE:0xC000] = [0xFF, 0x3F]
    compare_cases = 0
    # При равных старших словах решение зависит от всех пар младших байтов.
    for axis, counter in ((2, 3), (3, 2)):
        for high_n, high_d, low_range in ((0x1200, 0x1200, range(256)),
                                          (0x11FF, 0x1200, (0, 255)), (0x1201, 0x1200, (0, 255))):
            for low_n in low_range:
                for low_d in low_range:
                    cpu.registers[:] = get_registers({'HL':high_n, 'DE':high_d, 'BC':low_d * 256 + low_n,
                                                     '^BC':0x0300 + counter, 'SP':0xBFFE, 'PC':0xE06E}, None, False)
                    for _ in range(32):
                        if cpu.registers[PC] in (0xE07B, 0xE0C3):
                            break
                        cpu.run()
                    within = high_n * 256 + low_n <= high_d * 256 + low_d
                    assert cpu.registers[PC] == (0xE0C3 if within else 0xE07B)
                    assert cpu.registers[18:20] == [3 | ((1 << axis) if within else 0), counter - 1]
                    assert cpu.registers[SP] == 0xBFFC
                    compare_cases += 1

    cases = 0
    targets = {0x3FFF, 0xE23E, 0xE253, 0xE266, 0xE296}
    for flag in range(256):
        for x in (0, 1, 0x77, 0x78, 0x79, 0xFF):
            for y in (0, 1, 0x2F, 0x30, 0x31, 0xFF):
                cpu.registers[:] = get_registers({'BC':x * 256 + y, 'DE':0x2800 + flag,
                                                 'SP':0xBFFE, 'PC':0xE21A}, None, False)
                for _ in range(24):
                    if cpu.registers[PC] in targets:
                        break
                    cpu.run()
                x_inside, y_inside = x < 0x78, y < 0x30
                if (not x_inside and not flag & 4) or (not y_inside and not flag & 8):
                    expected = 0x3FFF
                elif x_inside and flag & 4:
                    expected = 0xE23E if y_inside and flag & 8 else 0xE266
                else:
                    expected = 0xE253 if y_inside and flag & 8 else 0xE296
                assert cpu.registers[PC] == expected, (flag, x, y, cpu.registers[PC], expected)
                assert cpu.registers[SP] == (0xC000 if expected == 0x3FFF else 0xBFFE)
                cases += 1
    return dict(**metadata, source_name='STARHIDE.C', flag_address=0xE123, initial_flag=starhide[0x2123],
                square_table_matches_karta_bytes=512, compare_cases=compare_cases, clip_dispatch_cases=cases,
                bit2_writer=0xE0B6, bit3_writer=0xE0BF, bit2_reader=0xE223, bit3_reader=0xE21D,
                compares_abs_component_to_depth_unsigned_24bit=True,
                full_arc_rasterizer_executed=False, current_high_bit_use_proved=False)


def compare_arc_clip_bodies(starhide, controls, code):
    origin = 0xC000
    current_start, historical_start = 0xD25E, 0xE21A
    stop, relocation = 0xD314, 0xD25E - 0xE21A
    field_remap = {0xE125: 0xD181, 0xE126: 0xD182}
    entry_remap = {0xE447: 0xD485}

    def current_entry(earlier):
        return entry_remap.get(earlier, earlier + relocation)

    changes = []
    pc = current_start
    while pc < stop:
        row = code[pc]
        raw = bytes.fromhex(row['hex'])
        assert controls[pc - origin:pc - origin + len(raw)] == raw
        historical_pc = pc - relocation
        earlier = starhide[historical_pc - origin:historical_pc - origin + len(raw)]
        if raw != earlier:
            if pc == 0xD30C:
                assert raw == b'\x26\xC3' and earlier == b'\x26\xEE'
                changes.append(dict(pc=pc, role='square_page', old=0xEE, current=0xC3))
            else:
                assert len(raw) >= 3 and raw[:-2] == earlier[:-2]
                old = int.from_bytes(earlier[-2:], 'little')
                new = int.from_bytes(raw[-2:], 'little')
                if row['operation'].startswith(('JP ', 'CALL ')):
                    assert new == current_entry(old), (hex(pc), hex(old), hex(new))
                    role = 'entry'
                else:
                    assert row['operation'].startswith('LD (#') and field_remap[old] == new
                    role = 'workspace'
                changes.append(dict(pc=pc, role=role, old=old, current=new))
        pc += len(raw)
    assert pc == stop
    assert starhide[0x2E00:0x3000] == controls[0x0300:0x0500]

    old_memory = bytearray(bytes(origin) + starhide)
    new_memory = bytearray(bytes(origin) + controls)
    cases = 0
    exits = set()
    return_pc = 0x3FFF
    historical_targets = {0xE2D0, 0xE3A0, 0xE306, 0xE2FC, 0xE396,
                          0xE447, 0xE352, 0xE3CA, 0xE348, 0xE3C0}
    for x, y, radius, flag in product(
            (0, 1, 47, 48, 119, 120, 121, 240, 248, 255),
            (0, 1, 47, 48, 49, 119, 120, 248, 255),
            (9, 0x28, 0x78, 0xF0, 0xFF), (0, 4, 8, 12)):
        contexts = []
        for memory, start, work, targets in (
                (old_memory, historical_start, 0xE125, historical_targets | {return_pc}),
                (new_memory, current_start, 0xD181, {current_entry(pc) for pc in historical_targets} | {return_pc})):
            memory[work:work + 2] = bytes((y, x))
            memory[0xBFFE:0xC000] = b'\xFF\x3F'
            cpu = Simulator(memory)
            cpu.registers[:] = get_registers(dict(PC=start, SP=0xBFFE, BC=x << 8 | y,
                                                  DE=radius << 8 | flag, AF=0x1554), None, False)
            for _ in range(120):
                if cpu.registers[PC] in targets:
                    break
                cpu.run()
            assert cpu.registers[PC] in targets
            contexts.append((cpu.registers, tuple(memory[work:work + 2])))
        old_regs, old_work = contexts[0]
        new_regs, new_work = contexts[1]
        expected_pc = return_pc if old_regs[PC] == return_pc else current_entry(old_regs[PC])
        assert new_regs[PC] == expected_pc and old_work == new_work
        assert all(old_regs[index] == new_regs[index] for index in (A, F, B, C, D, E, H, L, SP, R, T, xA, xF))
        exits.add(expected_pc)
        cases += 1
    assert exits == {current_entry(pc) for pc in historical_targets} | {return_pc}, sorted(exits)
    return dict(historical_start=historical_start, current_start=current_start, bytes=stop - current_start,
                operand_relocations=changes, square_table_bytes=512, paired_profiles=cases,
                current_exits=sorted(exits), downstream_raster_executed=False)


def compare_projection_flag_lineage(disk):
    directory = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    map_data = payload(7)
    workspace_pattern = re.compile(
        re.escape(map_data[0x1F98:0x1FAB]) + rb'(.{24})' + re.escape(map_data[0x1FC3:0x1FD0]), re.S)
    altered_workspace = bytes(range(0x80, 0x98))
    test = map_data[0x1F98:0x1FAB] + altered_workspace + map_data[0x1FC3:0x1FD0]
    assert workspace_pattern.fullmatch(test)[1] == altered_workspace
    assert not workspace_pattern.search(test[1:])
    patterns = {
        'write_depth_flags': re.compile(
            rb'\xC5\x79\x90\xC1\x38.\x28.\xC3..\xCB\xD0\xC3..'
            rb'\xD9\x0D\x20.\xCB\xD8\x0C\xD9', re.S),
        'read_depth_flags': re.compile(
            rb'\x79\xFE\x30\xCB\x5B\x08\x78\xFE\x78\xCB\x53\x28.\x30.'
            rb'\x08\x28.\x30.\x18.\xD0\x18.\xD0\x08\x28.\x30.', re.S),
        'map_sign_writer': re.compile(rb'\x08\x67\xAF\xCB\x03\x3F\x17\xCB\x04\x3F\x17\x32..\xCD..', re.S),
    }
    images = [('original.trd', disk)]
    for path in sorted(directory.glob('*.zip')):
        with ZipFile(path) as archive:
            images.extend((name, archive.read(name)) for name in archive.namelist()
                          if name.lower().endswith(('.scl', '.trd')))
    rows = []
    workspaces = []
    stream_count = 0
    for name, image in images:
        streams = list(iter_packed_streams(image))
        stream_count += len(streams)
        for offset, codec, data in [(None, None, image), *streams]:
            matches = {kind: [match.start() for match in pattern.finditer(data)]
                       for kind, pattern in patterns.items()}
            for match in workspace_pattern.finditer(data):
                start = match.start(1)
                assert len(matches['map_sign_writer']) == 1
                producer = matches['map_sign_writer'][0]
                assert start - producer == 0x1FAB - 0x93
                write_target = int.from_bytes(data[producer + 12:producer + 14], 'little')
                dispatcher = int.from_bytes(data[producer + 15:producer + 17], 'little')
                assert write_target == 0xDFAD and dispatcher == 0xDFC3
                assert match[1] == ORIGINAL
                workspaces.append(dict(member=name, packed_offset=offset, workspace_offset=start,
                    workspace_hex=match[1].hex(), quadrant_code=match[1][2],
                    sign_producer_offset=producer, quadrant_destination=write_target,
                    dispatcher_target=dispatcher))
            if any(matches.values()):
                rows.append(dict(member=name, packed_offset=offset, codec=codec, matches=matches))
    assert len(images) == 12 and stream_count == 144
    assert {(item['member'], item['packed_offset']) for item in rows if item['matches']['write_depth_flags']} == {
        ('original.trd', None), ('AWAK_SDC.SCL', None), ('awk1.trd', None), ('SPACE.SCL', None),
        ('AWAKEN_D.SCL', 0x29533), ('CITY53.SCL', 0x3A7EE),
    }
    assert {(item['member'], item['packed_offset']) for item in rows if item['matches']['map_sign_writer']} == {
        ('original.trd', None), ('AWAK_SDC.SCL', None), ('awk6.trd', None),
    }
    assert all(bool(item['matches']['write_depth_flags']) == bool(item['matches']['read_depth_flags'])
               for item in rows)
    assert [(row['member'], row['packed_offset'], row['workspace_offset']) for row in workspaces] == [
        ('original.trd', None, 0x25CAB), ('AWAK_SDC.SCL', None, 0x13D3C), ('awk6.trd', None, 0x808AB)]

    starhide, _ = read_space_entry(directory / 'ArchiveAwakenSpace.zip', b'STARHIDEC')
    controls = payload(22)
    old_write = bytearray(starhide[0x20AB:0x20C3])
    assert old_write[9:11] == b'\x7B\xE0' and old_write[14:16] == b'\xC1\xE0'
    old_write[9:11] = b'\xD7\xD0'
    old_write[14:16] = b'\x1D\xD1'
    assert old_write == controls[0x1107:0x111F]
    assert controls[0x125E:0x1282] == starhide[0x221A:0x223E]

    # Совпадение команд связывает вычисление флагов с отдельной текущей рабочей областью.
    flow = json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    code = {row['address']: row for region in flow if region['name'] == 'Controls'
            for row in region['instructions'] if row['slot'] == 22}
    for address, operation in ((0xD112, 'SET 2,B'), (0xD11B, 'SET 3,B'),
                               (0xD261, 'BIT 3,E'), (0xD267, 'BIT 2,E')):
        row = code[address]
        encoded = bytes.fromhex(row['hex'])
        assert row['operation'] == operation
        assert controls[address - 0xC000:address - 0xC000 + len(encoded)] == encoded
    map_code = {row['address']: row for region in flow if region['name'] == 'Map'
                for row in region['instructions'] if row['slot'] == 7}
    field_accesses = (
        (code, controls, 0xCF6B, 'LD (#D17F),A'),
        (code, controls, 0xD045, 'LD (#D17F),A'),
        (code, controls, 0xD242, 'LD DE,(#D17F)'),
        (map_code, map_data, 0xC09E, 'LD (#DFAD),A'),
        (map_code, map_data, 0xDFE6, 'LD DE,(#DFAD)'),
    )
    for instructions, source, address, operation in field_accesses:
        row = instructions[address]
        encoded = bytes.fromhex(row['hex'])
        offset = address - 0xC000
        assert row['operation'] == operation
        assert source[offset:offset + len(encoded)] == encoded

    assert not any(pattern.search(map_data) for key, pattern in patterns.items() if key != 'map_sign_writer')
    assert patterns['map_sign_writer'].search(map_data).start() == 0x93
    return dict(images_checked=len(images), decoded_streams=stream_count, signature_matches=rows,
                initial_workspace_matches=workspaces, workspace_control_replaces_all_24_bytes=True,
                current_controls_slot=22, controls_equal_comparison_bytes=len(old_write),
                controls_absolute_operand_relocations=[0xD110, 0xD115],
                controls_identical_clip_dispatch_bytes=0x24,
                full_clip_comparison=compare_arc_clip_bodies(starhide, controls, code),
                controls_bit_writers=[0xD112, 0xD11B], controls_bit_readers=[0xD267, 0xD261],
                controls_runtime_flag_address=0xD17F,
                controls_runtime_flag_writers=[0xCF6B, 0xD045],
                controls_runtime_flag_load_before_bit_readers=0xD242,
                map_runtime_flag_address=0xDFAD, map_runtime_flag_writer=0xC09E,
                map_example_runtime_flag_load=0xDFE6,
                current_map_has_only_the_sign_writer_signature=True,
                current_map_uses_same_runtime_flag_record=False, source_assembly_executed=False)


def inspect_current_address_forms(disk):
    reports = ROOT/'Tools/Disasm/Reports'
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries = {row['slot']:row for row in manifest['entries']}
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    functions_bytes = (reports/'Functions.json').read_bytes()
    flow,functions = json.loads(flow_bytes),json.loads(functions_bytes)
    address = 0xDFAD
    memory_hits = []
    checked = 0
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)] == raw
            checked += 1
            operand = absolute_operand(raw)
            if operand is None:
                continue
            mode,operand_address,width = operand
            if address in ((operand_address+i)&0xFFFF for i in range(width or 2)):
                memory_hits.append(dict(region=group['name'],PC=row['address'],mode=mode,target=operand_address))
    assert len(memory_hits)==14 and {row['region'] for row in memory_hits}=={'Map'}
    assert [row['PC'] for row in memory_hits if row['mode']=='write']==[0xC09E]
    assert sum(row['mode']=='read' for row in memory_hits)==13
    targets = {address,address-1}
    prefixes = {pair:constant_HL_candidates(flow,functions,targets,observed_pair=pair)
                for pair in ('HL','IX','IY')}
    prefixes.update({pair:constant_pair_candidates(flow,functions,targets,pair) for pair in ('DE','BC')})
    assert all(not result['candidates'] for result in prefixes.values())
    bases = {(address-displacement)&0xFFFF for displacement in range(-128,128)}
    indexed_prefixes = {pair:constant_HL_candidates(flow,functions,bases,observed_pair=pair) for pair in ('IX','IY')}
    assert all(not result['candidates'] for result in indexed_prefixes.values())
    return dict(control_flow_sha256=sha256(flow_bytes).hexdigest(),functions_sha256=sha256(functions_bytes).hexdigest(),
                original_instruction_positions_checked=checked,explicit_memory_accesses=memory_hits,
                exact_pair_prefixes=prefixes,signed_index_base_count=len(bases),
                signed_index_base_prefixes=indexed_prefixes,physical_map_window_bank=1,
                runtime_pointer_paths_or_generated_code_exhausted=False)


def main():
    path = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenSources.zip'
    digest = sha256(path.read_bytes()).hexdigest()
    assert digest == 'd3a9efb3b7d4dbd9a2c44f5ed4d43801723a2a9f6393e7266c7ebb57c6c3647b'
    hits = []
    sources, _, _ = load_sources()
    checked = len(sources)
    for text in sources:
        for number, line in enumerate(text['content'].split(b'\r'), 1):
            if re.search(rb'(?<![A-Z0-9_])RDS(?![A-Z0-9_])', line, re.I):
                hits.append(dict(member=text['member'], slot=text['slot'], name=text['name'],
                                 line=number, raw_line_hex=line.hex()))
    with ZipFile(path) as archive:
        _, source, _ = read_entry(archive.read('awk6.trd'), b'CIRCMATHa')
        origin, old, _ = read_entry(archive.read('awk6.trd'), b'KARTA   C')
    assert len(hits) == 15
    assert sum(x['name'] == 'CIRCMATHa' for x in hits) == 14
    assert [(x['name'], x['line']) for x in hits if x['name'] != 'CIRCMATHa'] == [('KARTA   a', 101)]
    rows = source.split(b'\r')
    index = rows.index(b'RDS\x06\x89\x05g\x06\x83#0F')
    notes = rows[index - 2:index]
    assert notes == [' ЗНАКИ b0-X,b1-Y ,1-PLUS'.encode('cp866'),
                     ' ТАК ЖЕ b2,b3=1,1'.encode('cp866')]
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    current_origin, current, _ = read_entry(disk, b'KARTA   C')
    assert origin == current_origin == 0xC000 and checked == 129
    assert old[0x1FAB:0x1FC3] == current[0x1FAB:0x1FC3] == ORIGINAL
    report = dict(passed=True, archive_sha256=digest, original_disk_sha256=sha256(disk).hexdigest(),
                  source='awk6.trd:CIRCMATH.a', source_name='RDS', current_address=0xDFAD,
                  matched_workspace_bytes=len(ORIGINAL), initial_code=ORIGINAL[2],
                  source_notes_cp866_hex=[row.hex() for row in notes],
                  source_prescribes_bits_2_and_3_set=True, active_sources_checked=checked,
                  machine_readers=match_readers(hits, old, current, origin),
                  starhide_quadrant=check_starhide_quadrant(current),
                  projection_flag_lineage=compare_projection_flag_lineage(disk),
                  current_quadrant_address_forms=inspect_current_address_forms(disk),
                  named_references=hits, high_bit_algorithmic_purpose_proved=False,
                  numeric_alias_and_generated_references_excluded=False,
                  assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ArcArchivedQuadrantVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('RDS: совпали 24 байта снимка, найдено именованных ссылок:', len(hits))


if __name__ == '__main__':
    main()
