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
