"""Сверка перенесённых процедур на месте нынешних нулей ACTION."""

from hashlib import sha256
from itertools import product
import json
from zipfile import ZipFile

from CheckActionArchivedFileEnd import read_space_file
from CheckActionParameterActivation import flat_action
from CheckControlsAuthorDemoHyperJump import MAIN, unpack
from CheckStationFlightCycle import DISK, ROOT, payload
from VerifySources import structure_symbols
from skoolkit.simulator import Simulator
from skoolkit.simutils import A, B, C, H, IXh, IXl, IYh, IYl, L, MEMPTR, PC, R, SP, T, xA, xB, xC, xD, xE, xF, xH, xL, get_registers
from skoolkit.traceutils import disassemble


ORIGIN = 0x6000
ARCHIVES = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'


def compare_code(image, entry, length, current, current_entry, *, logical_clear=False, page=None):
    previous = bytearray(image[entry:entry + length])
    new = bytes(current[current_entry:current_entry + length])
    changes = []
    offset = 0
    while offset < length:
        _, old_size = disassemble(image, entry + offset, prefix='#')
        _, new_size = disassemble(current, current_entry + offset, prefix='#')
        assert old_size == new_size
        old = previous[offset:offset + old_size]
        expected = new[offset:offset + new_size]
        if old != expected:
            if logical_clear:
                assert offset in (0x35, 0x3B) and old == b'\xA7' and expected == b'\xB7'
            elif offset == 0 and page is not None:
                assert old == bytes((0x21, 1, page)) and expected == b'\x21\x01\x8E'
            else:
                assert old_size == 3 and old[0] == expected[0] and old[0] in (0xC2, 0xC3, 0xFA)
                previous_target = int.from_bytes(old[1:], 'little')
                new_target = int.from_bytes(expected[1:], 'little')
                assert entry <= previous_target < entry + length
                assert previous_target - entry == new_target - current_entry
            changes.append(dict(previous_PC=entry + offset, current_PC=current_entry + offset,
                                old=old.hex(), new=expected.hex()))
            previous[offset:offset + old_size] = expected
        offset += old_size
    assert offset == length and bytes(previous) == new
    return changes


def compare_executions(versions):
    machines = [(Simulator(memory), memory, folded, pair, page)
                for memory, folded, pair, page in versions]
    initial = get_registers(dict(SP=0xBFFE, HL=0x8800, DE=0x2468, BC=0x369C,
                                IX=0xA100, IY=0xA140, AF=0xA5FF, **{'^AF': 0x1357}), None, False)
    for _, memory, _, _, _ in machines:
        memory[0xBFFE:0xC000] = b'\xFF\x3F'

    folded_cases = list(product((0, 1, 2, 127, 128, 255, 256, 32767, 32768, 65534, 65535), range(256)))
    for word, byte in folded_cases:
        outcomes = []
        for cpu, memory, folded, _, _ in machines:
            memory[0x8800:0x8803] = word.to_bytes(2, 'little') + bytes((byte,))
            cpu.registers[:] = initial
            cpu.run(folded, 0x3FFF)
            assert cpu.registers[SP] == 0xC000
            outcomes.append((tuple(cpu.registers), bytes(memory[0x8800:0x8803]), bytes(memory[0xBFFC:0xBFFE])))
        assert outcomes[0] == outcomes[1] == outcomes[2], (word, byte)

    corners = (0, 95, 96, 255, 256, 32767, 32768, 33024, 65535)
    for words in product(corners, repeat=4):
        points = b''.join(words[offset].to_bytes(2, 'little') + words[offset + 1].to_bytes(2, 'little') + b'\xA5'
                          for offset in (0, 2))
        outcomes = []
        for cpu, memory, _, pair, page in machines:
            address = page << 8
            memory[address:address + 10] = points
            cpu.registers[:] = initial
            cpu.run(pair, 0x3FFF)
            assert (cpu.registers[H], cpu.registers[L], cpu.registers[SP]) == (page, 11, 0xC000)
            compared = cpu.registers[:]
            compared[H] = 0
            outcomes.append((tuple(compared), bytes(memory[address:address + 10])))
        assert outcomes[0] == outcomes[1] == outcomes[2], words
    return dict(folded_profiles=len(folded_cases), pair_profiles=len(corners) ** 4, machine_versions=3,
                folded_output_registers_state_and_stack_equal=True,
                projected_pair_output_and_registers_equal_after_normalizing_HL=True)


def compare_phase_step(demo, current, ranges):
    """Сверяет подготовку координат и отдельный шаг на готовых B и C."""
    old = bytearray(bytes(ORIGIN) + demo)
    assert old[0x602A:0x6035] == bytes.fromhex('21d362 110060 01631f edb0')
    old[0x6000:0x7F63] = old[0x62D3:0x8236]
    new = bytearray(flat_action())
    assert old[0xFF00:0xFF26] == current[0xF36B:0xF391]
    assert old[0xFF26:0xFF2C] == bytes.fromhex('cd3561 c305f7')
    assert new[0xF391:0xF394] == bytes.fromhex('c36562')
    assert old[0x6135:0x6138] == bytes.fromhex('cd1660')
    assert new[0x6265:0x6268] == bytes.fromhex('cd5aad')
    x, y = 0xA100, 0xA140
    step = structure_symbols()['FACTIONRECORD.TARGETCODESTEP']
    machines = [(Simulator(old), old, 0xFF00, 0xFF26, 0x6138),
                (Simulator(new), new, 0xF36B, 0xF391, 0x6268)]
    for _, memory, *_ in machines:
        memory[0xBFFE:0xC000] = b'\xFF\x3F'
        memory[x + step] = 2

    boundary_cases = 0
    for i in range(256):
        values = tuple((i * (2 * index + 1) + index * 347) & 65535 for index in range(6))
        expected = None
        for cpu, memory, entry, stop, _ in machines:
            for address, words in ((x, values[:3]), (y, values[3:])):
                memory[address:address + 6] = b''.join(word.to_bytes(2, 'little') for word in words)
            cpu.registers[:] = get_registers(dict(SP=0xBFFE, IX=x, IY=y), None, False)
            cpu.run(entry, stop)
            outcome = tuple(value for index, value in enumerate(cpu.registers) if index != PC)
            if expected is None:
                expected = outcome
            assert outcome == expected
        boundary_cases += 1

    fixed_step_cases = 0
    for phase, difference in product(range(256), repeat=2):
        first, second = phase, (phase * 41 + 19) & 255
        target1 = (first - difference) & 255
        target2 = (second - (difference * 73 + 19)) & 255
        expected = None
        for cpu, memory, _, _, apply in machines:
            memory[x + 8:x + 10] = bytes((first, second))
            cpu.registers[:] = get_registers(dict(SP=0xBFFE, IX=x, BC=(target1 << 8) | target2), None, False)
            cpu.run(apply, 0x3FFF)
            registers = tuple(value for index, value in enumerate(cpu.registers) if index not in (R, T, MEMPTR))
            outcome = (registers, bytes(memory[x + 8:x + 10]))
            if expected is None:
                expected = outcome
            assert outcome == expected, (phase, difference)
        fixed_step_cases += 1

    # Разница между фиксированным историческим шагом и явно заданным нынешним.
    changed_step_outputs = []
    new[x + step] = 5
    for cpu, memory, _, _, apply in machines:
        memory[x + 8:x + 10] = bytes((0, 0))
        cpu.registers[:] = get_registers(dict(SP=0xBFFE, IX=x, BC=0x0303), None, False)
        cpu.run(apply, 0x3FFF)
        changed_step_outputs.append(list(memory[x + 8:x + 10]))
    assert changed_step_outputs == [[2, 2], [2, 0]]
    previous_start, previous_end = 0xFF00, 0xFF2C
    intersections = [[max(previous_start, start), min(previous_end, end)] for start, end in ranges
                     if max(previous_start, start) < min(previous_end, end)]
    assert all(not any(current[start:end]) for start, end in intersections)
    overlap = sum(end - start for start, end in intersections)
    assert overlap == 41
    return dict(archive_entry=previous_start, current_entry=0xF36B, exact_coordinate_setup_bytes=38,
                archived_call=0x6135, archived_return_jump=0xF705, current_tail_jump=0x6265,
                archived_apply_entry=0x6138, current_apply_entry=0x6268,
                boundary_cases=boundary_cases, fixed_step_cases=fixed_step_cases,
                divergence_step_5_targets_3=changed_step_outputs,
                current_unclassified_intersections=intersections,
                current_unclassified_bytes=overlap)


def compare_offset_coefficients(space, demo, current, ranges):
    entry, size = 0xB044, 165
    current_targets = (0x6D0E, 0x6D1C, 0x6D2A)
    variants = [
        ('Awakenv02', bytearray(flat_action()), entry, 0x98, current_targets),
        ('SPACE.SCL', bytearray(bytes(ORIGIN) + space), 0xFE63, 0x8F, (0x7897, 0x78A5, 0x78B3)),
        ('AWAKEN_D.SCL', bytearray(bytes(ORIGIN) + demo), 0xFCD6, 0x9A, (0xA170, 0xA17E, 0xA18C)),
    ]
    operands = ((0x03, 0x26, 1), (0x22, 0x26, 1), (0x32, 0x32, 2),
                (0x61, 0xE2, 2), (0x66, 0xE2, 2), (0x6A, 0x32, 2),
                (0x99, 0xE2, 2), (0x9E, 0xE2, 2), (0xA2, 0x32, 2))
    first_correction, second_correction = 0xB0AD - entry, 0xB0E5 - entry
    original_body = bytes(current[entry:entry + size])
    assert original_body[-1] == 0xC9
    historical = []
    for name, memory, start, page, targets in variants[1:]:
        previous = bytearray(memory[start:start + size])
        values = (page + 1, page, targets[0], start + first_correction, start + first_correction,
                  targets[1], start + second_correction, start + second_correction, targets[2])
        replacements = []
        for (offset, opcode, width), value in zip(operands, values, strict=True):
            assert previous[offset - 1] == original_body[offset - 1] == opcode
            assert previous[offset:offset + width] == value.to_bytes(width, 'little')
            replacement = original_body[offset:offset + width]
            previous[offset:offset + width] = replacement
            replacements.append(dict(previous_address=start + offset, current_address=entry + offset,
                                     previous=value, current=int.from_bytes(replacement, 'little'), width=width))
        assert previous == original_body
        assert memory[page << 8:(page + 2) << 8] == current[0x9800:0x9A00]
        assert all(memory[address - 1:address + 1] == b'\x3E\x00' for address in targets)
        intersections = [[max(start, left), min(start + size, right)] for left, right in ranges
                         if max(start, left) < min(start + size, right)]
        assert all(not any(current[left:right]) for left, right in intersections)
        historical.append(dict(archive=name, previous_entry=start, replacements=replacements,
                               coefficient_addresses=targets, current_unclassified_intersections=intersections,
                               current_unclassified_bytes=sum(right - left for left, right in intersections)))

    machines = [(Simulator(memory), memory, start, page, targets) for _, memory, start, page, targets in variants]
    initial = get_registers(dict(SP=0xBFFE, HL=0x8800, DE=0x2468, BC=0x369C,
                                IX=0xA100, IY=0xA140, AF=0xA5FF, **{'^AF': 0x1357}), None, False)
    phase_offsets = (1, 11, 24)
    phases = (0, 1, 31, 32, 63, 64, 127, 128, 192, 255)
    for phases_now in product(phases, repeat=3):
        outcomes = []
        for cpu, memory, start, page, targets in machines:
            memory[0xBFFE:0xC000] = b'\xFF\x3F'
            for offset, phase in zip(phase_offsets, phases_now, strict=True):
                assert memory[start + offset - 1] == 0x3E
                memory[start + offset] = phase
            for target in targets:
                memory[target] = 0xA5
            expected_memory = memory.copy()
            cpu.registers[:] = initial
            cpu.run(start, 0x3FFF)
            assert (cpu.registers[SP], cpu.registers[H]) == (0xC000, page)
            coefficients = bytes(memory[target] for target in targets)
            for target, value in zip(targets, coefficients, strict=True):
                expected_memory[target] = value
            assert memory == expected_memory
            registers = cpu.registers[:]
            registers[H] = 0
            outcomes.append((registers, coefficients))
        assert outcomes[0] == outcomes[1] == outcomes[2], phases_now
    return dict(current_entry=entry, body_bytes=size, identical_table_bytes=512, historical_versions=historical,
                selected_phase_triples=len(phases)**3, output_registers_and_coefficients_match=True,
                no_other_final_ram_changes=True)


def compare_linked_missile_prefix(space, demo, current, ranges):
    early = bytearray(bytes(ORIGIN) + space)
    middle = bytearray(bytes(ORIGIN) + demo)
    assert middle[0x602A:0x6035] == bytes.fromhex('21 D3 62 11 00 60 01 63 1F ED B0')
    middle[0x6000:0x7F63] = middle[0x62D3:0x8236]
    current_runtime = bytearray(flat_action())
    prefix = bytes.fromhex('DD4E0B D9 DD6E00 DD6601 DD5E02 DD5603 DD4E04 DD4605 D9 08 AF 08')
    assert early[0xFC0F:0xFC29] == middle[0xFA75:0xFA8F] == current[0xF255:0xF26F] == prefix
    assert early[0xFC29:0xFC3F] == bytes.fromhex('DD54 DD5D 21005F 19 7C CB25 17 CB25 17 CB25 17 47 C3B362')
    assert middle[0xFA8F:0xFA98] == bytes.fromhex('DD7C 67 DD7D 6F CDFC63')
    assert middle[0x63FC:0x640A] == bytes.fromhex('C5 010058 09 C1 7C CB25 17 CB25 17 C9')
    selection = bytes.fromhex('47 DDCB185E 3E0A 2802 3E32')
    assert middle[0xFA98:0xFAA3] == current[0xF272:0xF27D] == selection
    assert middle[0xFAA3:0xFAA6] == bytes.fromhex('C3 F7 A3')
    assert current[0xF27D:0xF280] == bytes.fromhex('C3 E8 60')
    versions = (('SPACE.SCL', early, 0xFC0F, 0x62B3, 0xA100, 0x20, 48),
                ('AWAKEN_D.SCL', middle, 0xFA75, 0xA3F7, 0xA800, 0x40, 49),
                ('Awakenv02', current_runtime, 0xF255, 0x60E8, 0xA100, 0x40, 43))
    coverage = []
    for name, memory, start, stop, base, stride, length in versions:
        cpu = Simulator(memory)
        for index, reuse in product(range(25), range(256)):
            record = base + stride * index
            coordinates = (index * 259, (0x8001 + reuse * 257) & 65535, (0xFFA9 - 17 * index) & 65535)
            for offset, word in enumerate(coordinates):
                memory[record + 2 * offset:record + 2 * offset + 2] = word.to_bytes(2, 'little')
            linked = (index + reuse * 3) & 255
            memory[record + 0x0B], memory[record + 0x18] = linked, reuse
            cpu.registers[:] = get_registers(dict(PC=start, SP=0xBFFE, IX=record, AF=0xA501, **{'^AF': 0xFFFF}), None, False)
            cpu.run(start, stop)
            registers = cpu.registers
            assert (registers[PC], registers[SP], registers[B], registers[C]) == (stop, 0xBFFE, index, linked)
            assert (registers[xA], registers[xF]) == (0, 0x44)
            assert tuple(256 * registers[high] + registers[low] for high, low in ((xH, xL), (xD, xE), (xB, xC))) == coordinates
            if stride == 0x20:
                assert registers[A] == index
            else:
                assert registers[A] == (0x32 if reuse & 8 else 0x0A)
        intersections = [[max(start, left), min(start + length, right)] for left, right in ranges
                         if max(start, left) < min(start + length, right)]
        coverage.append(dict(image=name, entry=start, stop_before_creator=stop, record_base=base,
                             record_stride=stride, cases=6400, reuse_bit3_selects_reserve=stride == 0x40,
                             current_unclassified_intersections=intersections,
                             current_unclassified_bytes=sum(end - begin for begin, end in intersections)))
    return dict(shared_source_prefix_bytes=len(prefix), versions=coverage)


def compare_linked_overlay(demo, current, ranges):
    """Сверяет подготовку связанных векторов и родительскую проверку сегмента."""
    old = bytes(ORIGIN) + demo
    old_load, new_load = 0xF7F9, 0xE794
    old_check, new_check = 0xF869, 0xE804
    vectors = ((0xE3C7, 0xD9B6), (0xCBB1, 0xAF48), (0xCC1E, 0xAF56),
               (0xCC90, 0xAF69), (0xE2D6, 0xD7C4), (0xE2B4, 0xD7A2))
    player = (0xAE80, 0xA780)
    load_operands = [*zip((0x10, 0x14, 0x18, 0x1C, 0x22, 0x29), vectors, strict=True),
                     (0x2D, player), *zip((0x40, 0x49, 0x52, 0x5A, 0x63, 0x6D),
                                         (vectors[i] for i in (1, 2, 3, 0, 4, 5)), strict=True)]
    check_operands = [(0x19, (old_load, new_load)), (0x2B, (0x63FC, 0xE6C7)),
                      (0x37, vectors[0]), (0x41, vectors[5]), (0x4D, vectors[4]),
                      (0x59, (0xA137, 0xEB41))]

    def compare_block(old_start, new_start, length, operands, logic_offsets=()):
        original = bytearray(old[old_start:old_start + length])
        matched = bytes(current[new_start:new_start + length])
        changes = []
        for offset, (before, after) in operands:
            assert original[offset:offset + 2] == before.to_bytes(2, 'little')
            original[offset:offset + 2] = after.to_bytes(2, 'little')
            changes.append(dict(offset=offset, archive=before, current=after))
        for offset, sub_opcode in logic_offsets:
            assert original[offset:offset + 3] == bytes((0xA7, 0xED, sub_opcode))
            original[offset] = 0xB7
        assert original == matched
        return changes

    load_changes = compare_block(old_load, new_load, 112, load_operands)
    logic_offsets = ((0x39, 0x42), (0x43, 0x52), (0x4F, 0x52))
    check_changes = compare_block(old_check, new_check, 95, check_operands, logic_offsets)
    machines = []
    for version, (image, entry, record) in enumerate(((old, old_load, 0xA840), (current, new_load, 0xA140))):
        memory = bytearray(image)
        assert memory[entry:entry + 4] == bytes.fromhex('fd210000')
        memory[entry + 2:entry + 4] = record.to_bytes(2, 'little')
        memory[0xBFFE:0xC000] = b'\xFF\x3F'
        outputs = [pair[version] for pair in vectors]
        machines.append((Simulator(memory), memory, entry, record, record - 0x40, outputs, player[version]))

    for link, high in product(range(256), (0, 0x7F, 0x80, 0x81, 0xFF)):
        states = []
        for cpu, memory, entry, record, parent, outputs, special in machines:
            memory[parent + 0x0B] = link
            memory[record:record + 6] = bytes.fromhex('67452301abc9')
            memory[record + 0x1A:record + 0x20] = bytes((0x53, high, 0x71, 0xE9, 0x24, 0x6B))
            for output in outputs:
                memory[output:output + 2] = b'\x5A\xA5'
            initial = bytes(memory)
            cpu.registers[:] = get_registers(dict(SP=0xBFFE, IX=parent, IY=0x1111, AF=0x44FF), None, False)
            cpu.run(entry, 0x3FFF)
            registers = cpu.registers.copy()
            assert registers[SP] == 0xC000
            assert ((registers[IYh] << 8) | registers[IYl]) == (special if link == 0x1A else record)
            assert ((registers[IXh] << 8) | registers[IXl]) == parent
            values = [bytes(memory[output:output + 2]).hex() for output in outputs]
            if link == 0x1A:
                assert values == ['0000', '0000', '0000', '0000', 'b0ff', 'ffff']
            elif high == 0x80:
                assert values == ['5aa5'] * 6
            else:
                assert values == [bytes((0x53, high)).hex(), '6745', '2301', 'abc9', '71e9', '246b']
            normalized = bytearray(memory)
            for output in outputs:
                normalized[output:output + 2] = initial[output:output + 2]
            assert bytes(normalized) == initial
            registers[IXh] = registers[IXl] = registers[IYh] = registers[IYl] = 0
            states.append((registers, values))
        assert states[0] == states[1], (link, high, states)

    end = old_check + 95
    intersections = [[max(old_load, start), min(end, stop)] for start, stop in ranges
                     if max(old_load, start) < min(end, stop)]
    assert intersections and all(not any(current[start:stop]) for start, stop in intersections)
    return dict(archive='AWAKEN_D.SCL:SPACE.C', previous_loader=old_load, current_loader=new_load,
                loader_length=112, loader_relocations=load_changes, loader_CPU_profiles=1280,
                previous_check=old_check, current_check=new_check, check_length=95,
                check_relocations=check_changes, and_to_or_offsets=[row[0] for row in logic_offsets],
                check_executed=False, current_unclassified_intersections=intersections,
                current_unclassified_bytes=sum(stop - start for start, stop in intersections))


def inspect():
    space, metadata = read_space_file(ARCHIVES / 'ArchiveAwakenSpace.zip')
    with ZipFile(ARCHIVES / 'ArchiveAwakenAuthor.zip') as archive:
        demo = unpack(archive.read('AWAKEN_D.SCL'), MAIN)
    current = bytearray(bytes(ORIGIN) + payload(17))
    source_map = (ROOT / 'Tools/Disasm/Reports/SourceMap.json').read_bytes()
    ranges = [(item['offset'] + ORIGIN, item['offset'] + ORIGIN + item['length'])
              for item in json.loads(source_map) if item['slot'] == 17 and item['kind'] == 'unclassified']
    versions = []
    machines = [(current, 0xEC08, 0xEC54, 0x8E)]
    for name, raw, folded, pair, page in (
        ('SPACE.SCL:SPACE.C', space[:metadata['logical_length']], 0xFDC3, 0xFE0F, 0x92),
        ('AWAKEN_D.SCL:SPACE.C', demo, 0xFC36, 0xFC82, 0x8E),
    ):
        memory = bytearray(bytes(ORIGIN) + raw)
        assert folded + 76 == pair
        folded_changes = compare_code(memory, folded, 76, current, 0xEC08, logical_clear=True)
        pair_changes = compare_code(memory, pair, 84, current, 0xEC54, page=page)
        assert len(folded_changes) == 2 and len(pair_changes) == 9 + int(page != 0x8E)
        intersections = [[max(folded, start), min(pair + 84, end)] for start, end in ranges
                         if max(folded, start) < min(pair + 84, end)]
        assert all(not any(current[start:end]) for start, end in intersections)
        versions.append(dict(archive=name, folded=folded, pair=pair, projected_page=page,
                             folded_changes=folded_changes, pair_changes=pair_changes,
                             current_unclassified_intersections=intersections,
                             current_unclassified_bytes=sum(end - start for start, end in intersections)))
        machines.append((memory, folded, pair, page))
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                source_map_sha256=sha256(source_map).hexdigest(), historical_versions=versions,
                phase_step=compare_phase_step(demo, current, ranges),
                object_offset_coefficients=compare_offset_coefficients(space, demo, current, ranges),
                linked_missile_prefix=compare_linked_missile_prefix(space, demo, current, ranges),
                linked_overlay=compare_linked_overlay(demo, current, ranges),
                **compare_executions(machines), assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/RelocatedActionTailKernelsInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Сверены переносы генератора, классификатора, фаз, коэффициентов и связанных векторов')
