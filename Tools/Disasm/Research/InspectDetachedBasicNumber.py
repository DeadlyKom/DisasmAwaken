"""Происхождение совпадений числа 15616 после логического BASIC.

Документация: ../../../Docs/BasicProgram.md#тот-же-числовой-фрагмент-в-других-загрузчиках
"""

from hashlib import sha256
import json
import re
from zipfile import ZipFile

from CheckStationFlightCycle import DISK, ENTRIES, ROOT


def locate(image, offset, scl):
    if scl:
        assert image[:8] == b'SINCLAIR'
        count = image[8]
        cursor = 9 + 14 * count
        for slot in range(count):
            start = 9 + 14 * slot
            header = image[start:start + 14]
            end = cursor + header[13] * 256
            if cursor <= offset < end:
                return slot, cursor, header
            cursor = end
    else:
        for slot in range(128):
            header = image[16 * slot:16 * (slot + 1)]
            cursor = (16 * header[15] + header[14]) * 256
            if header[0] and cursor <= offset < cursor + header[13] * 256:
                return slot, cursor, header
    return None


def inspect():
    offset = ENTRIES[3]['offset']
    number = DISK[offset + 0x84:offset + 0x90]
    suffix = DISK[offset + 0x7B:offset + 0x83]
    assert number == b'15616\x0E\x00\x00\x00\x3D\x00\x0D'
    assert suffix == b'uck"\xCA20\x0D'
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    manifest = json.loads((archives / 'Manifest.json').read_bytes())
    images = {'Awakenv02.trd': DISK}
    for archive in manifest['archives']:
        path = ROOT / archive['path']
        assert sha256(path.read_bytes()).hexdigest() == archive['sha256']
        with ZipFile(path) as bundle:
            for member in archive['members']:
                name = member['name']
                if name.lower().endswith(('.trd', '.scl')):
                    image = bundle.read(name)
                    assert sha256(image).hexdigest() == member['sha256'] and name not in images
                    images[name] = image
    assert len(images) == 12
    published_mk2 = images['MKDEMO2.SCL']
    mk2_slot, mk2_start, mk2_header = locate(published_mk2, 0x2FD37, True)
    assert mk2_slot == 14 and mk2_start == 0x2FD13 and mk2_header[:9] == b'MK-II.d2B'
    sector = DISK[0x87300:0x87400]
    assert sector == published_mk2[mk2_start:mk2_start + 256]

    def matches(pattern):
        hits = []
        for name, image in images.items():
            for match in re.finditer(re.escape(pattern), image):
                at = match.start()
                location = locate(image, at, name.endswith('.SCL'))
                if name == 'Awakenv02.trd' and at == 0x87324:
                    assert location is None
                    # Номер 44 относится к восстановленному архивному размещению.
                    location = (44, 0x87300, mk2_header)
                assert location is not None, (name, at)
                slot, start, header = location
                length = int.from_bytes(header[11:13], 'little')
                assert header[8:9] == b'B' and at >= start + length
                hits.append(dict(image=name, offset=at, slot=slot, name=header[:9].decode('ascii'),
                                 file_offset=at - start, logical_length=length,
                                 previous_byte=image[at - 1], following_byte=image[at + len(pattern)],
                                 context_hex=image[at - 12:at + len(pattern) + 2].hex()))
        return hits

    numbers = matches(number)
    assert {(row['image'], row['offset']) for row in numbers} == {
        ('Awakenv02.trd', 0x12184), ('Awakenv02.trd', 0x87324), ('AWAK_SDC.SCL', 0x215),
        ('awk2.trd', 0x1339C), ('SPACE.SCL', 0xAB), ('MKDEMO2.SCL', 0x2FD37),
    }
    assert all(row['previous_byte'] == 0x80 for row in numbers)
    line_endings = matches(suffix)
    assert {(row['image'], row['offset']) for row in line_endings} == {
        ('Awakenv02.trd', 0x1217B), ('AWAK_SDC.SCL', 0x20C),
    }
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(), physical_images=len(images),
                number_matches=numbers, line_suffix_matches=line_endings,
                matching_MK2_sector_sha256=sha256(sector).hexdigest(),
                original_line_and_command_established=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = ROOT / 'Tools/Disasm/Reports/DetachedBasicNumberInspection.json'
    report.write_text(json.dumps(inspect(), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
