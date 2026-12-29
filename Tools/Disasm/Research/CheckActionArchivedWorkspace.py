"""Сверяет исходные резервы страниц L9C, L9D и поля 3DTABS перед TIME."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from random import Random
import re
from zipfile import ZipFile

from CheckActionParameterActivation import flat_action
from CheckActionPatchedVector import COEFFICIENTS, INPUTS, OUTPUTS, adc16, signed
from CheckControlsArchivedHyperEffect import read_entry
from CheckActionArchivedFileEnd import read_space_file
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from CheckMusicGateTicks import Memory
from ArchivedSourceInventory import load_sources


FORMAT = 'ACTION_AUTHORED_RENDER_PAGE_TAIL'
RESOURCES = (
    (0x2EC8, 0x2F00, 'Source/Action/Resources/ProjectedPointsPageTail.bin', FORMAT,
     'Последние 56 байтов авторской страницы L9C после ста пар проекции'),
    (0x2FFC, 0x3000, 'Source/Action/Resources/RenderQueuePageTail.bin', FORMAT,
     'Последние четыре байта авторской страницы L9D за полными узлами очереди'),
)


def inspect_step_references(sources):
    names = (b'STPA', b'STPB', b'STPG')
    references = []
    checked = len(sources)
    for source in sources:
        for number, line in enumerate(source['content'].split(b'\r'), 1):
            for name in names:
                if not re.search(rb'(?<![A-Z0-9_])' + name + rb'(?![A-Z0-9_])', line, re.I):
                    continue
                # Проверка назначения найденной строки, употребление имени не равно обращению к памяти.
                if re.fullmatch(name + rb':\x06[\x80-\x8f]\x05g\x06\x830', line):
                    kind = 'zero_byte_declaration'
                else:
                    assert re.fullmatch(name + rb'\x06.\x04f\d+', line)
                    kind = 'symbol_listing'
                references.append(dict(member=source['member'], slot=source['slot'], line=number,
                                       name=name.decode('ascii'), kind=kind, raw_hex=line.hex()))
    assert checked == 129 and len(references) == 12
    assert {(r['member'], r['slot']) for r in references} == {
        ('awk1.trd', 49), ('awk1.trd', 63), ('awk3.trd', 18), ('awk4.trd', 18)}
    assert sum(r['kind'] == 'zero_byte_declaration' for r in references) == 9
    # Поиск буквальных адресов также включает начало слова на байт раньше первого STP.
    flow = json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    current = []
    for region in flow:
        for item in region['instructions']:
            literals = {int(value, 16) for value in re.findall(r'#([0-9A-F]{4})\b', item['operation'])}
            if literals.intersection(range(0x9B9D, 0x9BA1)):
                current.append(dict(region=region['name'], address=item['address'], operation=item['operation']))
    assert not current
    return dict(active_archived_source_entries_checked=checked, identifier_occurrences=references,
                named_archived_consumers_found=False, current_decoded_literal_references=current,
                watched_literal_addresses=list(range(0x9B9D, 0x9BA1)),
                indirect_or_block_accesses_excluded=False, current_global_unusedness_proved=False)


def inspect_angle_transfer_lineage(disk):
    from CheckMissionOfferArchivePresence import iter_packed_streams

    pattern = re.compile(rb'\x2a(..)\x22(..)\x3a(..)\x32(..)\xcd(..)', re.S)
    vector_pattern = re.compile(rb'\x21(..)\x11(..)' + rb'\xed\xa0' * 9
                                + rb'(?:\x2a(..)\x22(..))' * 3
                                + rb'\xed\x73(..)\xaf\x32(..)\x32(..)\x32(..)\xfd\x21(..)\xc3(..)', re.S)

    def scan_vectors(data):
        hits = []
        for match in vector_pattern.finditer(data):
            words = [int.from_bytes(word, 'little') for word in match.groups()]
            source, workspace = words[:2]
            reads, operands = words[2:8:2], words[3:8:2]
            stack, *zeros, continuation, compute = words[8:]
            assert reads == [workspace + offset for offset in (1, 4, 7)]
            assert zeros == [workspace + offset for offset in (0, 3, 6)]
            assert continuation + 1 == stack
            hits.append(dict(offset=match.start(), source=source, workspace=workspace,
                             word_sources=reads, word_destinations=operands, cleared_low_bytes=zeros,
                             save_sp_operand=stack, continuation=continuation, matrix_entry=compute))
        return hits

    def scan(data):
        hits = []
        for match in pattern.finditer(data):
            source, target, source_third, target_third, callee = (
                int.from_bytes(word, 'little') for word in match.groups())
            if source >= 0x6000 and target >= 0x6000 and source_third == source + 2 and target_third == target + 2:
                hits.append(dict(offset=match.start(), source=source, destination=target, call=callee))
        return hits

    sample = bytes.fromhex('2A005A 2200A0 3A025A 3202A0 CD0040')
    assert not scan(sample)
    sample = bytes.fromhex('2A006A 2200A0 3A026A 3202A0 CD0040')
    assert scan(sample) == [dict(offset=0, source=0x6A00, destination=0xA000, call=0x4000)]
    assert not scan(sample[:10] + b'\x03' + sample[11:])

    archive_dir = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    images = [('original.trd', disk)]
    for path in sorted(archive_dir.glob('*.zip')):
        with ZipFile(path) as archive:
            images.extend((name, archive.read(name)) for name in archive.namelist()
                          if name.lower().endswith(('.scl', '.trd')))
    rows = []
    vector_rows = []
    motion_rows = []
    checked_streams = 0
    for name, image in images:
        streams = list(iter_packed_streams(image))
        checked_streams += len(streams)
        for offset, codec, data in [(None, None, image), *streams]:
            for hit in scan(data):
                rows.append(dict(member=name, packed_offset=offset, codec=codec, **hit))
            for hit in scan_vectors(data):
                vector_rows.append(dict(member=name, packed_offset=offset, codec=codec, **hit))
            for hit in scan_wide_motion(data):
                motion_rows.append(dict(member=name, packed_offset=offset, codec=codec, **hit))
    assert len(images) == 12 and checked_streams == 144
    assert [(row['member'], row['packed_offset'], row['offset'], row['source'], row['destination'], row['call'])
            for row in rows] == [
        ('original.trd', None, 0x41B4E, 0x9B95, 0x9B12, 0xADB7),
        ('AWAKEN_D.SCL', 0x21236, 0xFB1, 0x8E00, 0x8E1E, 0xE82F),
        ('AWAKEN_D.SCL', 0x24636, 0x6FE7, 0x9200, 0x921E, 0x606D),
        ('AWAK_SDC.SCL', None, 0x2FBDF, 0x9B95, 0x9B12, 0xADB7),
        ('awk2.trd', None, 0x43773, 0xC200, 0xC203, 0xEA47),
        ('awk5.trd', None, 0x80256, 0x9B94, 0x9B12, 0xAE4F),
        ('SPACE.SCL', None, 0x9544, 0x8E00, 0x9AA0, 0xEBD4),
        ('CITY53.SCL', 0x324F1, 0xFB1, 0x8E00, 0x8E1E, 0xE82F),
        ('CITY53.SCL', 0x358F1, 0x6FE7, 0x9200, 0x921E, 0x606D)]
    assert [(row['member'], row['packed_offset'], row['offset'], row['source'], row['workspace'])
            for row in vector_rows] == [
        ('original.trd', None, 0x3A7AB, 0x9B6F, 0x9B1E),
        ('AWAKEN_D.SCL', 0x24636, 0xE60, 0xA512, 0x9203),
        ('AWAKEN_D.SCL', 0x24636, 0xEFE, 0xA51B, 0x9203),
        ('AWAK_SDC.SCL', None, 0x2883C, 0x9B6F, 0x9B1E),
        ('awk5.trd', None, 0x78E7D, 0x9B6F, 0x9B1E),
        ('SPACE.SCL', None, 0x3829, 0x9A83, 0x8E03),
        ('SPACE.SCL', None, 0x38C7, 0x9A8C, 0x8E03),
        ('CITY53.SCL', 0x358F1, 0xE60, 0xA512, 0x9203),
        ('CITY53.SCL', 0x358F1, 0xEFE, 0xA51B, 0x9203)]
    assert [(row['member'], row['packed_offset'], row['offset'], row['mode']) for row in motion_rows] == [
        ('original.trd', None, 0x3A5C7, 'patched_quarter_steps'),
        ('AWAK_SDC.SCL', None, 0x28658, 'patched_quarter_steps'),
        ('awk5.trd', None, 0x78CCE, 'direct_steps'),
    ]
    for row in vector_rows:
        if row['member'] in ('AWAKEN_D.SCL', 'SPACE.SCL', 'CITY53.SCL'):
            assert row['word_destinations'] == [0xCBB1, 0xCC1E, 0xCC90]
            assert row['matrix_entry'] == 0xCBB0
    with ZipFile(archive_dir / 'ArchiveAwakenSources.zip') as archive:
        for member, slot, key, hit_offset, cpu_address in (
            ('awk2.trd', 63, b'S3D.C   C', 0x43773, 0xE773),
            ('awk5.trd', 68, b'SP      C', 0x80256, 0xE056),
        ):
            image = archive.read(member)
            header = image[16 * slot:16 * (slot + 1)]
            origin, content, _ = read_entry(image, key)
            file_base = (16 * header[15] + header[14]) * 256
            assert header[:9] == key and origin + hit_offset - file_base == cpu_address
            assert scan(content)[0]['offset'] == hit_offset - file_base
        sp_disk = archive.read('awk5.trd')
        motion = check_legacy_wide_motion(sp_disk)
        projection = compare_legacy_wide_projection(sp_disk)
    return dict(images_checked=len(images), decoded_streams=checked_streams,
                angle_prefixes=rows, input_bytes_per_prefix=3,
                vector_handoffs=vector_rows, vector_bytes_per_handoff=9,
                wide_motion_lineage=motion_rows, legacy_wide_motion=motion,
                legacy_wide_projection=projection,
                callee_behavior_and_current_eye_stp_roles_proved=False)


def scan_wide_motion(data):
    """Связывает установку трёх шагов с циклом вычитания из широких записей."""
    step = rb'\x2A(..)\xCB\x2C\xCB\x1D\xCB\x2C\xCB\x1D\x7C\xB5\x20\x01\x2C\x22(..)'
    matches = []
    for mode, preparation, fetch in (('patched_quarter_steps', rb'\xF5' + step * 3 + rb'\xF1', rb'\x11..'),
                                     ('direct_steps', b'', rb'\xED\x5B(..)')):
        setup = rb'\x3E(.)\xB7\xC8' + preparation + rb'\xFD\x21(..)\x08'
        axes = []
        for base in (0, 4, 8):
            lo, hi, upper_lo, upper_hi = (bytes((base + i,)) for i in range(4))
            axes.append(rb'\xFD\x6E' + lo + rb'\xFD\x66' + hi + fetch + rb'\xCB\x7A\x01\x00\x00'
                        rb'\x28\x01\x0B\xB7\xED\x52\xFD\x75' + lo + rb'\xFD\x74' + hi
                        + rb'\xFD\x6E' + upper_lo + rb'\xFD\x66' + upper_hi + rb'\xED\x42'
                        + rb'\xFD\x75' + upper_lo + rb'\xFD\x74' + upper_hi)
        pattern = re.compile(setup + b''.join(axes) + rb'\x01\x0C\x00\xFD\x09\x08\x3D\xC2(..)', re.S)
        for match in pattern.finditer(data):
            words = [int.from_bytes(value, 'little') for value in match.groups()]
            if mode == 'patched_quarter_steps':
                count, sx, px, sy, py, sz, pz, vectors, loop = words
                patches = [px, py, pz]
                # Три изменяемых операнда принадлежат тому же циклу.
                if patches != [loop + 8, loop + 0x30, loop + 0x58]:
                    continue
            else:
                count, vectors, sx, sy, sz, loop = words
                patches = []
            start_delta = 0x43 if patches else 8
            matches.append(dict(offset=match.start(), bytes=len(match[0]), initial_count=count, mode=mode,
                                step_sources=[sx, sy, sz], patched_words=patches, vector_base=vectors,
                                runtime_loop=loop, runtime_entry=loop - start_delta))
    return sorted(matches, key=lambda row: row['offset'])


def check_legacy_wide_motion(disk):
    origin, sp, _ = read_entry(disk, b'SP      C')
    assert origin == 0x6000
    legacy, = scan_wide_motion(sp)
    offset, length, start = (legacy[key] for key in ('offset', 'bytes', 'runtime_entry'))
    end = start + length
    relocation = origin + offset - start
    assert (start, end, relocation) == (0x6891, 0x691F, 0x23D)
    old_upper = sp[0x6C43 - origin:0x6C5F - origin]
    assert old_upper == bytes(flat_action()[0x6A34:0x6A50])
    # Переносится только тело исходного цикла. Операнды SP.C уже содержат рабочие адреса.
    memory = bytearray(65536)
    memory[start:end] = sp[offset:offset + length]
    memory[0xBFFE:0xC000] = b'\xFF\x3F'
    cpu = Simulator(memory)
    profiles = 0
    for count in range(7):
        for steps in ((0, 0, 0), (4, -5, 1), (-32768, 32767, -1), (1, 2, 3)):
            memory[start + 1] = count
            for address, step in zip(legacy['step_sources'], steps, strict=True):
                memory[address:address + 2] = step.to_bytes(2, 'little', signed=True)
            base = legacy['vector_base']
            for index in range(18):
                address = base + index * 4
                memory[address:address + 4] = (0 if index % 2 else 0x10000).to_bytes(4, 'little')
            expected = memory[:]
            for index in range(count * 3):
                address = base + index * 4
                value = int.from_bytes(expected[address:address + 4], 'little') - steps[index % 3]
                expected[address:address + 4] = (value & 0xFFFFFFFF).to_bytes(4, 'little')
            cpu.registers[:] = get_registers(dict(PC=start, SP=0xBFFE), None, False)
            stop = end if count else 0x3FFF
            for _ in range(600):
                if cpu.registers[PC] == stop:
                    break
                cpu.run()
            assert cpu.registers[PC] == stop
            assert cpu.registers[SP] == (0xBFFE if count else 0xC000)
            assert memory == expected
            profiles += 1
    return dict(file='awk5.trd:SP.C', file_offset=offset, runtime_entry=start,
                runtime_end_exclusive=end, profiles=profiles, direct_signed_step=True,
                source_word_preserved_when_step_zero=True, wide_stride=12,
                upper_word_compare=dict(file_address=0x6C43, runtime_address=0x6C43 - relocation,
                                        current_address=0x6A34, identical_bytes=len(old_upper)),
                continuation_executed=False)


def compare_legacy_wide_projection(disk):
    origin, sp, _ = read_entry(disk, b'SP      C')
    assert origin == 0x6000
    relocation, low_size = 0x23D, 0x1D95
    assert sp[:relocation].count(bytes.fromhex('3100C0 E5 110060 01951D EDB0')) == 1
    old = bytearray(bytes(origin) + sp)
    old[origin:origin + low_size] = sp[relocation:relocation + low_size]
    current = bytearray(flat_action())
    old_check, current_check = 0x69FB, 0x6A29
    length = 69
    assert old[old_check:old_check + length] == current[current_check:current_check + length]
    assert old[0x6B03:0x6B08] == bytes.fromhex('CDFB69 3020')
    assert old[0x6B28:0x6B2F] == bytes.fromhex('FD19 10D7 FDE1 C9')
    assert current[0x6B3C:0x6B41] == bytes.fromhex('CD296A 302A')
    assert current[0x6B6B:0x6B75] == bytes.fromhex('D5FDE5C5 FD4603 FD6602')
    assert current[0x6B16:0x6B22] == bytes.fromhex('3E80 32879B 32889B 32899B 3A')

    def prepare(memory, count, counter, positions):
        memory[counter] = count
        memory[0xBFFE:0xC000] = b'\xFF\x3F'
        for index in range(count):
            for axis in range(3):
                address = 0x9B27 + index * 12 + axis * 4 + 2
                memory[address:address + 2] = positions[axis].to_bytes(2, 'little', signed=True)

    legacy_profiles = current_profiles = 0
    for count in range(7):
        for positions in ((60, 0, 0), (0, -61, 0), (0, 0, 60), (0, 0, -61)):
            legacy_ram = old[:]
            prepare(legacy_ram, count, 0x6892, positions)
            legacy_ram[0x9B86:0x9B89] = b'\x12\x34\x56'
            cpu = Simulator(legacy_ram)
            cpu.registers[:] = get_registers(dict(PC=0x6AE8, SP=0xBFFE, IY=0x5C3A), None, False)
            branches = 0
            for _ in range(380):
                pc = cpu.registers[PC]
                if pc == 0x3FFF:
                    break
                if pc == 0x6B28:
                    branches += 1
                assert pc != 0x6B08
                cpu.run()
            assert cpu.registers[PC] == 0x3FFF and cpu.registers[SP] == 0xC000
            assert legacy_ram[0x9B86:0x9B89] == b'\x12\x34\x56' and branches == count
            legacy_profiles += 1

            new_ram = current[:]
            prepare(new_ram, count, 0x688B, positions)
            cpu = Simulator(new_ram)
            cpu.registers[:] = get_registers(dict(PC=0x6B16, SP=0xBFFE, IY=0x5C3A), None, False)
            target = 0x6B6B if count else 0x3FFF
            for _ in range(120):
                if cpu.registers[PC] == target:
                    break
                cpu.run()
            assert cpu.registers[PC] == target
            assert new_ram[0x9B87:0x9B8A] == b'\x80\x80\x80'
            current_profiles += 1
    return dict(legacy_loop_entry=0x6AE8, current_loop_entry=0x6B16,
                identical_predicate_bytes=length, legacy_predicate=old_check, current_predicate=current_check,
                legacy_far_target=0x6B28, current_far_target=0x6B6B,
                legacy_completed_profiles=legacy_profiles, current_target_profiles=current_profiles,
                legacy_published_bytes_preserved=True, current_published_bytes_initialized=True,
                renderer_and_far_scaling_executed=False)


def inspect_space_render_vectors(action):
    archive = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenSpace.zip'
    space, metadata = read_space_file(archive)
    memory = Memory(list(bytes(metadata['origin']) + space))
    assert bytes(memory[0x8E00:0x8E0C]) == action[0x3B95:0x3BA1] == bytes(12)
    assert bytes(memory[0xCFE7:0xCFF6]) == bytes.fromhex('2A008E 22A09A 3A028E 32A29A CDD4EB')
    assert action[0x804E:0x805D] == bytes.fromhex('2A959B 22129B 3A979B 32149B CDB7AD')
    assert bytes(memory[0x70EE:0x710C]) == bytes.fromhex(
        '2A839A 3A859A ED5BC7F8 CB7A 0E00 2801 0D A7 ED52 22839A 99 EA8670 32859A')
    assert bytes(memory[0x71BF:0x71DD]) == bytes.fromhex(
        '2A8C9A 3A8E9A ED5BC7F8 CB7A 0E00 2801 0D A7 ED52 228C9A 99 EA6972 328E9A')

    workspace = 0x8E03
    operands = (0xCBB1, 0xCC1E, 0xCC90)
    for operand in operands:
        assert memory[operand - 1] == 0x11
    cpu = Simulator(memory)
    vectors = []
    for entry, source, restore_sp in ((0x72CC, 0x9A83, 0x730B), (0x736A, 0x9A8C, 0x73A9)):
        initial = bytes(memory[source:source + 9])
        cases = 0
        for byte_index in range(9):
            for value in range(256):
                vector = bytearray(initial)
                vector[byte_index] = value
                memory[source:source + 9] = vector
                memory[workspace:workspace + 9] = b'\xA5' * 9
                cpu.registers[:] = get_registers({'BC':0x5D11, 'SP':0xBFFE, 'PC':entry}, None, False)
                memory.writes = []
                memory.recording = True
                for _ in range(40):
                    if cpu.registers[PC] == 0xCBB0:
                        break
                    cpu.run()
                memory.recording = False
                assert (cpu.registers[PC], cpu.registers[SP]) == (0xCBB0, 0xBFFE)
                assert cpu.registers[10:12] == [restore_sp >> 8, restore_sp & 255]
                expected = [(workspace + index, byte) for index, byte in enumerate(vector)]
                for index, operand in zip((1, 4, 7), operands, strict=True):
                    expected.extend(((operand, vector[index]), (operand + 1, vector[index + 1])))
                expected.extend(((restore_sp + 1, 0xFE), (restore_sp + 2, 0xBF)))
                expected.extend((workspace + index, 0) for index in (0, 3, 6))
                assert memory.writes == expected
                cases += 1
        memory[source:source + 9] = initial
        vectors.append(dict(entry=entry, source=source, restore_sp=restore_sp, cases=cases,
                            initial_u24=[int.from_bytes(initial[i:i + 3], 'little') for i in (0, 3, 6)]))
    return dict(**metadata, space_angle_bytes=0x8E00, action_angle_bytes=0x9B95,
                space_workspace=workspace, operand_addresses=operands, vectors=vectors,
                space_groups_are_little_endian_three_byte_components=True,
                arithmetic=compare_space_projection(bytes(metadata['origin']) + space, operands),
                current_eye_stp_roles_proved_by_space=False, stopped_at_rotator=0xCBB0)


def compare_space_projection(space, old_inputs):
    current = bytes(flat_action())
    shared = current[0xD12C:0xD192]
    assert len(shared) == 102 and current[0xD192:0xD194] == bytes.fromhex('DD E9')
    old_multipliers = (0xCBB6, 0xCC23, 0xCC95, 0xCD0A, 0xCD78, 0xCDEB, 0xCE60, 0xCECE, 0xCF41)
    for entry in old_multipliers:
        normalized = bytearray(space[entry:entry+len(shared)])
        for offset, target in ((0x11, 0xD141), (0x30, 0xD188), (0x5E, 0xD192)):
            assert int.from_bytes(normalized[offset:offset+2], 'little') == entry + target - 0xD12C
            normalized[offset:offset+2] = target.to_bytes(2, 'little')
        assert normalized == shared
    old_coefficients = ((0xDD9B, 0xDDB1, 0xDDCC), (0xDDE8, 0xDDFE, 0xDE19), (0xDE35, 0xDE4B, 0xDE66))
    old_outputs = (0xE491, 0xE3D3, 0xE3B1)
    assert space[0xCFAF:0xCFB1] == bytes.fromhex('FD E9')
    sims = ((Simulator(Memory(list(space))), 0xCBB0, old_inputs, old_coefficients, old_outputs),
            (Simulator(Memory(list(current))), 0xAF43, INPUTS, COEFFICIENTS, OUTPUTS))
    generator = Random(0xCBB0)
    cases = [([generator.randrange(65536) for _ in range(3)],
              [[generator.randrange(256) for _ in range(3)] for _ in range(3)]) for _ in range(512)]
    for row in range(3):
        for word in (0x7FFF, 0x8000, 16000, (-16000) & 0xFFFF):
            matrix = [[0] * 3 for _ in range(3)]
            matrix[row] = [127] * 3
            cases.append(([word] * 3, matrix))
    for axis in range(3):
        for coefficient in range(256):
            matrix = [[0] * 3 for _ in range(3)]
            matrix[axis][axis] = coefficient
            cases.append(([0x8001, 0x7FFF, 0xFF00], matrix))

    outcomes = set()
    for vector, matrix in cases:
        values = []
        overflow = None
        for row, coefficients in enumerate(matrix):
            partial = 0
            for column, (word, coefficient) in enumerate(zip(vector, coefficients, strict=True)):
                magnitude = abs(signed(word, 16)) * (abs(signed(coefficient, 8)) & 127) // 128
                negative = bool(((word >> 8) ^ coefficient) & 0x80)
                term = (-magnitude if negative else magnitude) & 0xFFFF
                previous = partial
                if column == 0:
                    partial = term
                else:
                    partial, flags = adc16(term, partial, int(negative and magnitude != 0))
                    if flags & 4:
                        overflow = (row, column)
                        break
            if overflow is not None:
                break
            values.append(partial)
        outcomes.add(overflow)
        for cpu, entry, inputs, coefficients, outputs in sims:
            memory = cpu.memory
            for address, word in zip(inputs, vector, strict=True):
                memory[address:address+2] = word.to_bytes(2, 'little')
            for addresses, row in zip(coefficients, matrix, strict=True):
                for address, coefficient in zip(addresses, row, strict=True):
                    memory[address] = coefficient
            for address in outputs:
                memory[address:address+2] = b'\x5A\xA5'
            cpu.registers[:] = get_registers({'IX':0x1234, 'IY':0x3FFF, 'SP':0xBFFE}, None, False)
            memory.writes = []
            memory.recording = True
            cpu.run(entry, 0x3FFF)
            memory.recording = False
            assert cpu.registers[SP] == previous
            expected = [(address + index, byte) for address, word in zip(outputs[:len(values)], values, strict=True)
                        for index, byte in enumerate(word.to_bytes(2, 'little'))]
            if entry == 0xAF43:
                expected[:0] = [(0xAFF1, 0x34), (0xAFF2, 0x12)]
            assert memory.writes == expected, (hex(entry), vector, matrix, overflow)
            all_values = values + [0xA55A] * (3 - len(values))
            assert [int.from_bytes(memory[address:address+2], 'little') for address in outputs] == all_values
    assert outcomes == {None, (0, 1), (0, 2), (1, 1), (1, 2), (2, 1), (2, 2)}
    return dict(paired_cases=len(cases), archived_entry=0xCBB0, current_entry=0xAF43,
                archived_unrolled_multiply_entries=list(old_multipliers), common_multiply_bytes=102,
                absolute_target_word_offsets=[0x11, 0x30, 0x5E], current_multiply_entry=0xD12C,
                archived_outputs=list(old_outputs), current_outputs=list(OUTPUTS),
                all_six_overflow_boundaries_observed=True, partial_output_words_survive_overflow=True,
                old_and_current_output_writes_match_independent_formula=True,
                same_arithmetic_SP_at_continuation=True, wrapper_after_JP_IY_executed=False)


def inspect_spawn_chances(archive, sources):
    declarations = [row for row in sources if row['member'] == 'awk1.trd']
    types = next(row for row in declarations if row['name'] == 'EQUS    a')['content'].split(b'\r')
    names = ('PIRAT', 'TRADER', 'MILITARY', 'POLICE', 'LEGIONER', 'PIRAT2', 'UFO', 'UFO2', 'HERMIT')
    for index, name in enumerate(names):
        symbol = ('T_' + name).encode('ascii')
        assert re.match(re.escape(symbol) + rb'\x06.\x05f\x06\x82#' + f'{index:02X}'.encode('ascii')
                        + rb'\xfe', types[330 + index])
    table_order = ('PIRAT', 'TRADER', 'POLICE', 'MILITARY', 'LEGIONER', 'PIRAT2', 'UFO', 'UFO2', 'HERMIT')
    table_notes = ('ПИРАТЫ', 'МИРНЫЕ', 'ПОЛИЦИЯ', 'ВОЕННЫЕ', 'ЛЕГИОНЕРЫ', 'ПИРАТ2', 'УФО', 'УФО2', 'ОТШЕЛЬНИК')
    table = next(row for row in declarations if row['name'] == '3DTABS  a')['content'].split(b'\r')
    assert tuple(line.decode('cp866') for line in table[167:176]) == table_notes

    pattern = re.compile(rb'(?<![A-Z_0-9])WERPO(?![A-Z_0-9])', re.I)
    references = [(row['member'], row['name'], number)
                  for row in sources for number, line in enumerate(row['content'].split(b'\r'), 1)
                  if pattern.search(line)]
    assert references == [('awk1.trd', '3DTABS  a', 167), ('awk1.trd', 'LABELS  a', 48)]

    origin, sp, _ = read_entry(archive.read('awk5.trd'), b'SP      C')
    assert origin == 0x6000 and sp[0x9BB1-origin:0x9BBB-origin] == bytes(10)
    assert all(value.to_bytes(2, 'little') not in sp for value in range(0x9BB0, 0x9BBB))
    reports = ROOT / 'Tools/Disasm/Reports'
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    literals = [(group['name'], row['address'], row['operation']) for group in flow for row in group['instructions']
                if any(0x9BB2 <= int(value, 16) < 0x9BBD
                       for value in re.findall(r'#([0-9A-F]{4})\b', row['operation']))]
    assert literals == [('Station', 0x9B83, 'JR NZ,#9BB6')]
    stores = json.loads((reports / 'ControlsParameterStoreBoundsVerification.json').read_bytes())['domains']
    thresholds = [stores['first_row_address'], *stores['other_row_addresses']]
    assert thresholds == list(range(0x7B97, 0x7BC8, 6))
    assert list(range(0x9BA4, 0x9BB3)) == stores['parameter_addresses']
    return dict(author_occurrences=references, author_table_order=table_order, author_type_id_order=names,
                differing_order_indices=[index for index, pair in enumerate(zip(table_order, names)) if pair[0] != pair[1]],
                archived_binary_literal_interval=[0x9BB0, 0x9BBB], archived_binary_literal_count=0,
                current_registered_literal_interval=[0x9BB2, 0x9BBD], interval_end_exclusive=True,
                current_registered_literal_hits=literals, current_generated_threshold_operands=thresholds,
                current_chance_table_reader_identified=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--publish', action='store_true')
    args = parser.parse_args()
    digest = sha256(args.archive.read_bytes()).hexdigest()
    assert digest == 'd3a9efb3b7d4dbd9a2c44f5ed4d43801723a2a9f6393e7266c7ebb57c6c3647b'
    archived_sources, _, _ = load_sources(args.archive)
    with ZipFile(args.archive) as archive:
        disk = archive.read('awk1.trd')
        step_references = inspect_step_references(archived_sources)
        spawn_chance_references = inspect_spawn_chances(archive, archived_sources)
    original = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    _, action, _ = read_entry(original, b'ACTION  C')
    origin, data, _ = read_entry(original, b'DATAS   C')
    archive_origin, old_data, _ = read_entry(disk, b'DATAS   C')
    _, source, _ = read_entry(disk, b'3DTABS  a')
    _, masks, _ = read_entry(disk, b'D9000   d')
    _, labels, _ = read_entry(disk, b'LABELS  a')
    assert origin == archive_origin == 0x8C00
    assert data == action[0x2C00:0x482D] and data[:0xFCC] == old_data[:0xFCC]
    assert len(masks) == 0x200 and masks == data[:0x200]
    assert b'\x05m"D9000.dat"\r' in source
    for name in (b'L9C', b'L9D', b'L9E'):
        assert name + b':\x06\x88\x05f\x06\x82$.h\r\x06\x8c\x05i\x06\x83#100\r' in source
    assert data[0x200:0x500] == bytes(0x300)
    assert all(action[first:last] == bytes(last - first) for first, last, *_ in RESOURCES)
    fields = {}
    for name, address, width in ((b'EYE_X', 0x9B98, 2), (b'EYE_Y', 0x9B9A, 2),
                                 (b'EYE_Z', 0x9B9C, 2), (b'STPA', 0x9B9E, 1),
                                 (b'STPB', 0x9B9F, 1), (b'STPG', 0x9BA0, 1)):
        assert any(line.startswith(name + b'\x06') and line.endswith(b'\x04f' + str(address).encode())
                   for line in labels.split(b'\r'))
        directive = b'h' if width == 2 else b'g'
        assert re.search(name + rb':\x06[\x80-\x8F]\x05' + directive + rb'\x06\x830\r', source)
        assert action[address - 0x6000:address - 0x6000 + width] == bytes(width)
        fields[name.decode()] = [address, width]
    assert b'PLANDICTAT: \x05i\x06\x8316\r' in source
    assert b'WERPO:\x06\x86\x05i\x06\x839\r' in source
    assert b'WERPO\x06\x8a\x04f39860\r' in labels
    assert action[0x3BB3:0x3BBD] == bytes(10)
    result = dict(passed=True, archive_sha256=digest, source='awk1.trd:3DTABS.a',
                  common_prefix=0xFCC, archived_camera_fields=fields,
                  archived_parameter_extent=[0x9BA4, 0x9BB4], archived_spawn_chances=[0x9BB4, 0x9BBD],
                  initial_page_ranges=[[0x8E00, 0x8F00], [0x8F00, 0x9000]],
                  tail_file_ranges=[list(row[:2]) for row in RESOURCES],
                  camera_and_chances_current_game_users_proved=False,
                  archived_step_references=step_references,
                  archived_spawn_chance_references=spawn_chance_references,
                  space_render_vectors=inspect_space_render_vectors(action),
                  angle_transfer_lineage=inspect_angle_transfer_lineage(original),
                  assembly_executed=False, native_execution=False)
    path = ROOT / 'Tools/Disasm/Reports/ActionArchivedWorkspaceVerification.json'
    path.write_text(json.dumps(result, indent=2) + '\n', 'utf-8')
    print(json.dumps(result, indent=2))
    if args.publish:
        from ClassifyStationWorkspaceResources import publish

        publish(slot=17, origin=0x6000, ranges=tuple(row[:2] for row in RESOURCES), resources=RESOURCES,
                tag='ActionArchivedWorkspace', resource_module='CheckActionArchivedWorkspace',
                resource_name='ACTION_ARCHIVED_WORKSPACE', proof=dict(archive_proof=path.name))


if __name__ == '__main__':
    main()
