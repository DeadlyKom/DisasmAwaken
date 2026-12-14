"""Маски и каталоги многогранников в распакованном AWAKEN_D.

Документация: ../../../Docs/ActionPolygonExtraMaskPairs.md#те-же-пары-в-распакованном-awaken_d
"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from zipfile import ZipFile

from CheckControlsAuthorDemoHyperJump import MAIN, unpack
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from CheckMusicGateTicks import Memory
from CheckStationFlightCycle import DISK, payload


def inspect_catalogue(original):
    # LD A,(#A52E) и страница #A7 задают смещение в исходном каталоге моделей.
    assert original[0xE05F:0xE072] == bytes.fromhex('3A 2E A5 6F 26 A7 7E 2C 66 6F 3E 04 32 AB E1 23 CD D2 E4')
    pointers = [int.from_bytes(original[address:address + 2], 'little') for address in range(0xA700, 0xA760, 2)]
    assert original[0xA760:0xA762] == bytes(2)
    distinct = sorted(set(pointers))
    assert len(distinct) == 41 and distinct[0] == 0xAE95 and distinct[-1] == 0xBC4C
    models, counts = [], Counter()
    for root, limit in zip(distinct, distinct[1:] + [0xC000], strict=True):
        cursor = root + 2
        while cursor < limit and original[cursor]:
            cursor += 4
        assert cursor < limit
        group_stop = cursor
        cursor += 1
        faces = Counter()
        while cursor < limit and original[cursor]:
            header = original[cursor]
            count = header & 15
            assert 0 < count and cursor + count < limit
            if header < 0x80:
                faces[header >> 4] += 1
            cursor += count + 1
        assert cursor < limit
        counts.update(faces)
        models.append(dict(address=root, groups_end=group_stop, primitive_end=cursor, modes=dict(faces)))
    assert counts == {0: 4, 1: 129, 2: 233, 3: 166, 4: 27}
    return dict(pointer_table=0xA700, pointers=pointers, model_streams=models, positive_faces=dict(counts))


def check_fill(original):
    assert original[0xE65B:0xE687] == bytes.fromhex(
        '7E 23 0F 0F 0F 0F E6 07 32 1A 99 11 00 90 78 87 32 0A 99 06 8E 0F 08'
        '4E 23 0A 12 1C 0C 0C 0A 12 1C 08 3D C2 71 E6 CD DB DB C3 48 E6')
    assert original[0xDC2A:0xDC39] == bytes.fromhex('3A 1A 99 87 4F 26 D8 6F 7E 08 2C 7E 32 00 D9')
    assert original[0xD80A:0xD810] == bytes.fromhex('ED 73 29 D8 31 00')

    class ObservedMemory(Memory):
        def __getitem__(self, address):
            value = super().__getitem__(address)
            if self.recording and isinstance(address, int) and (
                    0x9800 <= address < 0x9A00 or 0xD80A <= address < 0xD810):
                reads.append((cpu.registers[PC], address, value))
            return value

    touched, aliases = set(), Counter()
    profiles = product((5, 6, 7), range(8), range(8), (0, 7))
    for index, (mode, left_phase, right_phase, first_row) in enumerate(profiles):
        memory = ObservedMemory(list(original))
        memory.recording = False
        raster = bytearray((offset * 37 + index) & 255 for offset in range(3072))
        memory[0x8000:0x8C00] = raster
        left, right = 8 + left_phase, 48 + right_phase
        points = ((left, first_row), (right, first_row), (right, first_row + 2), (left, first_row + 2))
        for vertex, (x, y) in enumerate(points):
            address = 0x8E00 + 4 * vertex
            memory[address:address + 3] = [x, 0, y]
        memory[0xBF00:0xBF05] = [16 * mode + 4, 0, 4, 8, 12]
        cpu = Simulator(memory)
        cpu.registers[:] = get_registers(dict(PC=0xE65B, SP=0xBFFE, HL=0xBF00, BC=0x400), None, False)
        reads, memory.writes, memory.recording = [], [], True
        for _ in range(10000):
            if cpu.registers[PC] == 0xE648:
                break
            cpu.run()
        else:
            raise AssertionError(('Возврат к следующей грани AWAKEN_D', mode, points))
        memory.recording = False
        assert cpu.registers[SP] == 0xBFFE
        fields = {0x990A: 8, 0x991A: mode}
        assert [(a, v) for a, v in memory.writes if 0x9800 <= a < 0x9A00] == list(reversed(fields.items()))
        pattern_address = 0xD800 + 2 * mode
        pattern, delta = original[pattern_address:pattern_address + 2]
        expected_reads = [(0xDBDC, 0x990A, 8), (0xDC2A, 0x991A, mode),
                          (0xDC32, pattern_address, pattern), (0xDC35, pattern_address + 1, delta)]
        expected_writes = []
        for line in range(2):
            page = 0x9800 + 256 * line
            first = page + 32 * left_phase + 2 * mode
            last = page + 32 * right_phase + 16 + 2 * mode
            for pc, address in zip((0xD948, 0xD94A, 0xD906, 0xD908), (first, first + 1, last, last + 1), strict=True):
                value = fields.get(address, original[address])
                expected_reads.append((pc, address, value))
                touched.add(address)
                if address in fields:
                    aliases[address, value] += 1
            x0, x1 = 32 * (first_row + line) + left // 8, 32 * (first_row + line) + right // 8
            raster[x0] = (raster[x0] & expected_reads[-4][2]) | expected_reads[-3][2]
            raster[x0 + 1:x1] = bytes([pattern]) * (x1 - x0 - 1)
            raster[x1] = (raster[x1] & expected_reads[-2][2]) | expected_reads[-1][2]
            expected_writes.extend((0x8000 + offset, raster[offset]) for offset in range(x0, x1 + 1))
            pattern ^= delta
        assert reads == expected_reads and bytes(memory[0x8000:0x8C00]) == raster, (mode, points)
        assert [(a, v) for a, v in memory.writes if 0x8000 <= a < 0x8C00] == expected_writes
    assert len(touched) == 192 and aliases == {(0x990A, 8): 16, (0x991A, 5): 16}
    return dict(rectangle_profiles=index + 1, read_mask_addresses=sorted(touched),
                stored_field_alias_reads=[dict(address=address, value=value, count=count)
                                          for (address, value), count in sorted(aliases.items())])


def inspect():
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    manifest = json.loads((archives / 'Manifest.json').read_bytes())
    images = {}
    for filename, member, offset in (('ArchiveAwakenAuthor.zip', 'AWAKEN_D.SCL', MAIN),
                                    ('ArchiveCity53.zip', 'CITY53.SCL', 0x358F1)):
        archive = archives / filename
        item = next(row for row in manifest['archives'] if row['path'].endswith('/' + filename))
        assert sha256(archive.read_bytes()).hexdigest() == item['sha256']
        with ZipFile(archive) as bundle:
            image = bundle.read(member)
        assert sha256(image).hexdigest() == next(row['sha256'] for row in item['members'] if row['name'] == member)
        images[member] = unpack(image, offset)
    demo = images['AWAKEN_D.SCL']
    assert len(demo) == 40840 and demo == images['CITY53.SCL']
    assert demo[0x3800:0x3A00] == payload(6)[:512] == payload(17)[0x2C00:0x2E00]
    original = bytearray(65536)
    original[0x6000:0x6000 + len(demo)] = demo
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                same_demo_in_both_archives=True, demo_sha256=sha256(demo).hexdigest(),
                exact_D3D_and_ACTION_mask_copy=[0x9800, 0x9A00], catalogue=inspect_catalogue(original),
                fill=check_fill(original), prepared_geometry=True, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/DemoPolygonEdgeMasksVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены 48 указателей моделей, 559 граней и все дополнительные пары AWAKEN_D')
