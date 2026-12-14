"""Поиск описателей частей хвоста BD2 и проверка владельцев совпавших байтов.

Документация: ../../../Docs/FighterAssets.md#поиск-описателей-для-частей-хвоста-bd2
"""

from hashlib import sha256
import json
import re
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE
from CheckControlsArchivedHyperEffect import read_entry
from CheckMissionOfferArchivePresence import find_all, iter_packed_streams
from CheckStationFlightCycle import DISK, ENTRIES, ROOT, payload
from FighterAssetData import decode


START = 0xFCA8
DESCRIPTOR = re.compile(rb'(?=\x02(..)(..))', re.S)


def scan(data, tail):
    results = []
    end = START + len(tail)
    for match in DESCRIPTOR.finditer(data):
        address = int.from_bytes(match[1], 'little')
        width, height = match[2]
        size = 2 * width * height
        if START <= address < end and size and address + size <= end:
            pairs = tail[address - START:address - START + size]
            failures = sum(bool(mask & bits) for mask, bits in zip(pairs[::2], pairs[1::2]))
            results.append(dict(offset=match.start(), address=address, width=width, height=height,
                                aligned_with_mask_pixel_pairs=(address - START) % 2 == 0,
                                overlapping_mask_and_pixel_pairs=failures))
    return results


def inspect_image(image, tail):
    expanded = []
    count = 0
    for offset, codec, data in iter_packed_streams(image):
        count += 1
        candidates = scan(data, tail)
        copies = list(find_all(data, tail))
        if candidates or copies:
            expanded.append(dict(stream_offset=offset, codec=codec, sha256=sha256(data).hexdigest(),
                                 matches=candidates, exact_tail_copies=copies))
    return dict(sha256=sha256(image).hexdigest(), bytes=len(image), direct=scan(image, tail),
                exact_tail_copies=list(find_all(image, tail)), packed=expanded, decoded_streams=count)


def explain_original_hits(tail):
    matches = scan(DISK, tail)
    assert [row['offset'] for row in matches] == [0x22C2D, 0x2D339]
    d3d, screen = matches
    d3d_pc = d3d['offset'] - ENTRIES[6]['offset'] + 0xC000 - 1
    assert d3d_pc == 0xEE2C
    assert DISK[d3d['offset'] - 1:d3d['offset'] + 6] == bytes.fromhex('3A02CF FE01 2860')
    assert d3d['overlapping_mask_and_pixel_pairs'] == 7
    screen_start = ENTRIES[9]['offset'] + 0x4500
    assert screen['offset'] - screen_start == 0xB39
    assert DISK[screen_start:screen_start + 6] == bytes.fromhex('4852 001B 7B12')
    with ZipFile(ARCHIVE) as archive:
        _, archived_screen, _ = read_entry(archive.read('awk5.trd'), b's7      p')
    assert len(archived_screen) == 0x127B
    assert DISK[screen_start:screen_start + len(archived_screen)] == archived_screen
    d3d.update(slot=6, file='D3D', disassembly_PC=d3d_pc, meaning='instruction_boundary_overlap',
               original_instructions=['LD A,(#CF02)', 'CP #01', 'JR Z,#EE93'])
    screen.update(slot=9, file='stscr', screen_index=6, screen_packed_offset=0xB39,
                  meaning='compressed_screen_bytes', equivalent_archive_file='awk5.trd:s7.p',
                  equivalent_archive_file_sha256=sha256(archived_screen).hexdigest())
    return matches


def inspect():
    bar = payload(39)
    banks = [payload(slot) for slot in range(40, 44)]
    _, _, sprites, ends = decode(bar, banks)
    assert len(sprites) == 56 and ends[2] == START - 0xC000
    tail = banks[2][ends[2]:]
    assert len(tail) == 720 and all(mask & bits == 0 for mask, bits in zip(tail[::2], tail[1::2]))
    controls = []
    for address, width, height in ((START, 6, 60), (START + 13, 1, 21), (START + 20, 2, 55)):
        descriptor = b'\x02' + address.to_bytes(2, 'little') + bytes((width, height))
        match = scan(descriptor, tail)
        assert len(match) == 1 and match[0]['address'] == address
        controls.append(dict(descriptor=descriptor.hex(), match=match[0]))
    original = inspect_image(DISK, tail)
    original['direct'] = explain_original_hits(tail)
    tail_offset = ENTRIES[42]['offset'] + ends[2]
    assert original['exact_tail_copies'] == [tail_offset] and not original['packed']

    folder = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    manifest = json.loads((folder / 'Manifest.json').read_bytes())
    members = []
    for entry in manifest['archives']:
        archive_path = ROOT / entry['path']
        assert sha256(archive_path.read_bytes()).hexdigest() == entry['sha256']
        with ZipFile(archive_path) as bundle:
            for record in entry['members']:
                name = record['name']
                if name.lower().endswith(('.scl', '.trd')):
                    result = inspect_image(bundle.read(name), tail)
                    assert result['sha256'] == record['sha256'] and result['bytes'] == record['bytes']
                    members.append(dict(archive=archive_path.name, member=name, **result))
    assert len(members) == 11 and not any(member['packed'] for member in members)
    copy_members = [member for member in members if member['exact_tail_copies']]
    assert [(row['member'], row['exact_tail_copies']) for row in copy_members] == [('MKDEMO2.SCL', [0x2C9BB])]
    assert not copy_members[0]['direct']
    return dict(passed=True, tail_sha256=sha256(tail).hexdigest(), tail_length=len(tail),
                logical_CPU_range=[START, START + len(tail)], controls=controls, original=original,
                members=members, decoded_streams=sum(row['decoded_streams'] for row in (original, *members)),
                BD2_geometry_established=False, multi_image_layout_excluded=False,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/Bd2TailSubframeDescriptorsInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены описатели частей BD2, оба совпадения исходного TRD имеют других владельцев')
