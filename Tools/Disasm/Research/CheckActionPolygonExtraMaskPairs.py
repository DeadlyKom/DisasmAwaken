"""Проверка дополнительных индексов D511 по исходным байтам и трассе чтений."""

from collections import Counter
from hashlib import sha256
import json

from CheckActionArchivedFileEnd import read_space_file
from CheckActionParameterActivation import RecordedBanks, flat_action
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from CheckMusicGateTicks import Memory
from ReferenceActionPolygonFill import fill


class MaskMemory(RecordedBanks):
    def __getitem__(self, index):
        value = super().__getitem__(index)
        if self.recording and isinstance(index, int):
            if 0x8C00 <= index < 0x8E00 or 0xD10A <= index < 0xD110:
                self.reads.append((index, value))
        return value


def check_overlay(flat):
    base = [bytearray(0x4000) for _ in range(8)]
    for bank, origin in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        base[bank][:] = flat[origin:origin + 0x4000]
    memory = MaskMemory(banks=[bytearray(b) for b in base], out7ffd=16)
    simulator = Simulator(memory)
    touched = set()
    cases = 0
    for mode in (5, 6, 7):
        for left_phase in range(8):
            for right_phase in range(8):
                for first_row in (0, 7):
                    x_left, x_right = 8 + left_phase, 48 + right_phase
                    vertices = ((first_row, x_left), (first_row, x_right),
                                (first_row + 2, x_right), (first_row + 2, x_left))
                    for bank in (0, 2):
                        memory.banks[bank][:] = base[bank]
                    memory.banks[2][:3072] = bytes((i * 37 + cases) & 255 for i in range(3072))
                    for index, (row, column) in enumerate(vertices):
                        memory[0x9000 + 2 * index], memory[0x9001 + 2 * index] = column, row
                    memory[0x9BA3], memory[0xD560] = 2 * len(vertices), mode
                    memory[0xBFFE], memory[0xBFFF] = 255, 63
                    simulator.registers[:] = get_registers(
                        {'PC': 0xD511, 'SP': 0xBFFE, 'HL': 0x1357}, None, False)
                    expected_ram, expected_writes = fill(memory.banks, vertices, mode)
                    pattern_address = 0xD100 + 2 * mode
                    expected_reads = [(a, flat[a]) for a in (pattern_address, pattern_address + 1)]
                    for page in (0x8C00, 0x8D00):
                        left = page + 32 * left_phase + 2 * mode
                        right = page + 32 * right_phase + 16 + 2 * mode
                        expected_reads.extend((a, flat[a]) for a in (left, left + 1, right, right + 1))
                        touched.update((left, left + 1, right, right + 1))
                    memory.reads, memory.writes = [], []
                    memory.recording = True
                    for _ in range(10000):
                        if simulator.registers[PC] == 0x3FFF:
                            break
                        simulator.run()
                    else:
                        raise AssertionError(('возврат D511', vertices, mode))
                    memory.recording = False
                    assert simulator.registers[SP] == 0xC000
                    assert memory.reads == expected_reads, (vertices, mode, memory.reads, expected_reads)
                    assert memory.banks == expected_ram, (vertices, mode, 'RAM')
                    assert Counter(memory.writes) == Counter(expected_writes), (vertices, mode, 'записи')
                    cases += 1
    return cases, touched


def inspect_archived_geometry(original):
    # Полётный подготовитель получает смещение модели из старшего байта SETS.
    assert bytes(original[0xE15D:0xE170]) == bytes.fromhex(
        '3A 9F 9A 6F 26 A0 7E 2C 66 6F 3E 04 32 A9 E2 23 CD 6B E5')
    pointers = [int.from_bytes(bytes(original[address:address + 2]), 'little')
                for address in range(0xA000, 0xA03C, 2)]
    assert original[0xA03C:0xA040] == [0, 0, 0, 0]
    unique = sorted(set(pointers))
    assert len(pointers) == 30 and len(unique) == 24 and unique[0] == 0xA46D
    counts = Counter()
    models = []
    for root, limit in zip(unique, unique[1:] + [0xAD00], strict=True):
        cursor = root + 2
        while cursor < limit and original[cursor]:
            cursor += 4
        assert cursor < limit and original[cursor] == 0
        group_stop = cursor
        cursor += 1
        faces = Counter()
        lines = 0
        while cursor < limit and original[cursor]:
            header = original[cursor]
            count = header & 15
            assert 0 < count and cursor + count < limit
            if header & 128:
                lines += 1
            else:
                faces[header >> 4] += 1
            cursor += count + 1
        assert cursor < limit and original[cursor] == 0
        models.append(dict(address=root, groups_end=group_stop, primitive_end=cursor,
                           face_modes=dict(sorted(faces.items())), line_headers=lines))
        counts.update(faces)
    assert counts == {0: 4, 1: 67, 2: 130, 3: 91, 4: 23}
    return dict(pointer_table=0xA000, pointer_count=len(pointers), pointers=pointers,
        pointer_reader=0xE15D, unique_streams=models, face_mode_counts=dict(sorted(counts.items())),
        faces_with_modes_5_to_7=0, runtime_geometry_modification_excluded=False)


def check_archived_space(current_masks):
    archive = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenSpace.zip'
    old, metadata = read_space_file(archive)
    original = [0] * 0x6000 + list(old)
    assert bytes(original[0x8C00:0x8E00]) == current_masks
    assert bytes(original[0xE6F4:0xE720]) == bytes.fromhex(
        '7E 23 0F 0F 0F 0F E6 07 32 1A 8D 11 00 94 78 87 32 0A 8D 06 92 0F 08 '
        '4E 23 0A 12 1C 0C 0C 0A 12 1C 08 3D C2 0A E7 CD D9 DC C3 E1 E6')
    assert bytes(original[0xDD28:0xDD37]) == bytes.fromhex(
        '3A 1A 8D 87 4F 26 D9 6F 7E 08 2C 7E 32 00 DA')

    class SpaceMemory(Memory):
        def __getitem__(self, address):
            value = super().__getitem__(address)
            if self.recording and isinstance(address, int) and (
                    0x8C00 <= address < 0x8E00 or 0xD90A <= address < 0xD910):
                reads.append((cpu.registers[PC], address, value))
            return value

    cases, touched, aliases = 0, set(), Counter()
    for mode in (5, 6, 7):
        for left_phase in range(8):
            for right_phase in range(8):
                for first_row in (0, 7):
                    left, right = 8 + left_phase, 48 + right_phase
                    rows = ((left, first_row), (right, first_row),
                            (right, first_row + 2), (left, first_row + 2))
                    memory = SpaceMemory(original)
                    memory.recording = False
                    screen = bytearray((i * 37 + cases) & 255 for i in range(3072))
                    memory[0x8000:0x8C00] = screen
                    for index, (x, y) in enumerate(rows):
                        address = 0x9200 + 4 * index
                        memory[address:address + 3] = [x, 0, y]
                    memory[0x9600:0x9605] = [16 * mode + 4, 0, 4, 8, 12]
                    cpu = Simulator(memory)
                    cpu.registers[:] = get_registers(
                        dict(PC=0xE6F4, SP=0xBFFE, HL=0x9600, BC=0x400), None, False)
                    reads, memory.writes = [], []
                    memory.recording = True
                    for _ in range(10000):
                        if cpu.registers[PC] == 0xE6E1:
                            break
                        cpu.run()
                    else:
                        raise AssertionError(('Возврат SPACE.C к следующей грани', mode, rows))
                    memory.recording = False
                    assert cpu.registers[SP] == 0xBFFE
                    assert [(address, value) for address, value in memory.writes
                            if 0x8C00 <= address < 0x8E00] == [(0x8D1A, mode), (0x8D0A, 8)]
                    patterns = 0xD900 + 2 * mode
                    row_pattern, delta = original[patterns:patterns + 2]
                    expected_reads = [(0xDCDA, 0x8D0A, 8), (0xDD28, 0x8D1A, mode),
                                      (0xDD30, patterns, row_pattern), (0xDD33, patterns + 1, delta)]
                    expected_writes = []
                    for line in range(2):
                        page = 0x8C00 + 256 * line
                        left_mask = page + 32 * left_phase + 2 * mode
                        right_mask = page + 32 * right_phase + 16 + 2 * mode
                        for pc, address in zip((0xDA47, 0xDA49, 0xDA06, 0xDA08),
                                              (left_mask, left_mask + 1, right_mask, right_mask + 1)):
                            value = {0x8D0A: 8, 0x8D1A: mode}.get(address, original[address])
                            expected_reads.append((pc, address, value))
                            touched.add(address)
                            if address in (0x8D0A, 0x8D1A):
                                aliases[address, value] += 1
                        first = 32 * (first_row + line) + left // 8
                        last = 32 * (first_row + line) + right // 8
                        screen[first] = (screen[first] & expected_reads[-4][2]) | expected_reads[-3][2]
                        screen[first + 1:last] = bytes([row_pattern]) * (last - first - 1)
                        screen[last] = (screen[last] & expected_reads[-2][2]) | expected_reads[-1][2]
                        expected_writes.extend((0x8000 + offset, screen[offset])
                                               for offset in range(first, last + 1))
                        row_pattern ^= delta
                    assert reads == expected_reads, (mode, rows, reads, expected_reads)
                    assert bytes(memory[0x8000:0x8C00]) == screen
                    assert [item for item in memory.writes if 0x8000 <= item[0] < 0x8C00] == expected_writes
                    cases += 1
    assert cases == 384 and len(touched) == 192 and aliases == {(0x8D0A, 8): 16, (0x8D1A, 5): 16}
    return dict(**metadata, file_sha256=sha256(old[:metadata['logical_length']]).hexdigest(),
        catalogue_geometry=inspect_archived_geometry(original),
        mask_pages_identical=True, mode_from_header_start=0xE6F4, mode_writer=0xE6FC,
        vertex_byte_count_writer=0xE704, fill_entry=0xDCD9, next_primitive=0xE6E1,
        synthetic_rectangles=cases, observed_mask_addresses=len(touched),
        pattern_bytes=bytes(original[0xD90A:0xD910]).hex(),
        stored_field_alias_reads=[dict(address=address,value=value,count=count)
                                 for (address,value),count in sorted(aliases.items())],
        original_geometry_mode_5_to_7_reachability_proved=False)


def main():
    extracted = ROOT / 'Tools/Disasm/Extracted/Active'
    flat = flat_action()
    initial_mask_pages = bytes(flat[0x8C00:0x8E00])
    for name in ('06_D3D.C.bin', '18_DATAS.C.bin'):
        assert (extracted / name).read_bytes()[:512] == initial_mask_pages
    overlay = (extracted / '19_3DPART.C.bin').read_bytes()
    assert overlay == bytes(flat[0xC000:0xC000 + len(overlay)])
    three_d = list(flat)
    three_d[0xC000:0xC000 + len(overlay)] = overlay
    action_cases, action_bytes = check_overlay(flat)
    overlay_cases, overlay_bytes = check_overlay(three_d)
    assert action_bytes == overlay_bytes and len(action_bytes) == 192
    report = dict(passed=True, action_cases=action_cases, three_d_cases=overlay_cases,
                  shared_pages_original_bytes=512, selected_extra_mask_bytes=len(action_bytes),
                  selected_pattern_bytes=bytes(flat[0xD10A:0xD110]).hex(),
                  archived_SPACE=check_archived_space(initial_mask_pages),
                  mask_addresses=sorted(action_bytes), geometry_and_gameplay_for_modes_5_to_7_proved=False,
                  assembly_executed=False, native_execution=False)
    path = ROOT / 'Tools/Disasm/Reports/ActionPolygonExtraMaskPairsVerification.json'
    path.write_text(json.dumps(report, indent=2) + '\n', 'utf-8')
    print(json.dumps(dict(passed=True, action_cases=action_cases, three_d_cases=overlay_cases,
        archived_cases=report['archived_SPACE']['synthetic_rectangles'],
        archived_face_mode_counts=report['archived_SPACE']['catalogue_geometry']['face_mode_counts'])))


if __name__ == '__main__':
    main()
