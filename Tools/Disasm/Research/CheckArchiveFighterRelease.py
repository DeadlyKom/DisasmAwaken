"""Сверка архивных секторов MK-II с опубликованным демо 0.2."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from CheckArchiveMenuHandoff import ARCHIVE_ROWS
from CheckMissionOfferArchivePresence import find_all, iter_packed_streams
from CheckStationFlightCycle import DISK, ENTRIES, ROOT, payload


KEY_ROWS = {
    0xFEFE: ('Caps Shift', 'Z', 'X', 'C', 'V'),
    0xFDFE: tuple('ASDFG'),
    0xFBFE: tuple('QWERT'),
    0xF7FE: tuple('12345'),
    0xEFFE: tuple('09876'),
    0xDFFE: tuple('POIUY'),
    0xBFFE: ('En', 'L', 'K', 'J', 'H'),
    0x7FFE: ('Space', 'Symbol Shift', 'M', 'N', 'B'),
}


def check_controls(engine, readme):
    text = readme.decode('ascii')
    assert 'Mortal Kombat - II' in text and 'demo 0.2' in text and 'Looker\'2004' in text
    pairs = []
    for line in text.splitlines():
        body = re.sub(r'^F[12]\s*-\s*', '', line.strip())
        if match := re.fullmatch(r'([A-Z7]|En)\s*-\s*([a-z]+(?: [a-z]+)*)', body):
            pairs.append(match.groups())
    assert len(pairs) == len(dict(pairs)) == 18
    labels = dict(pairs)

    def keys(start, count):
        result = []
        for offset in range(start, start + 3 * count, 3):
            port = int.from_bytes(engine[offset:offset + 2], 'little')
            mask = engine[offset + 2]
            assert mask in (1, 2, 4, 8, 16)
            key = KEY_ROWS[port][mask.bit_length() - 1]
            result.append(dict(key=key, role=labels[key], port=port, mask=mask))
        return result

    target = int.from_bytes(engine[0x4DE:0x4E0], 'little') - 0x4000
    rules = [tuple(engine[offset:offset + 5])
             for offset in range(target + 1, target + 1 + engine[target] * 5, 5)]
    profiles = []
    for state in (0x4842, 0x4895):
        offset = state - 0x4000
        primary = keys(offset + 0x1E, 5)
        mirror = keys(offset + 0x2D, 5)
        extra = keys(offset + 0x3C, 4)
        assert [row['role'] for row in primary] == ['jump', 'crouch', 'right', 'left', 'block']
        assert mirror == [primary[0], primary[1], primary[3], primary[2], primary[4]]
        assert [row['role'] for row in extra] == ['low punch', 'high punch', 'low kick', 'high kick']
        for rows, is_primary in ((primary, True), (extra, False)):
            for bit, row in enumerate(rows):
                first, second = (1 << bit, 0) if is_primary else (0, 1 << bit)
                row['action_from_idle'] = next(code for pm, pv, em, ev, code in rules
                                               if first & pm == pv and second & em == ev)
        assert [row['action_from_idle'] for row in primary] == [3, 4, 1, 2, 9]
        assert [row['action_from_idle'] for row in extra] == [12, 13, 14, 15]
        profiles.append(dict(record=state, primary=primary, mirrored_key_order=[row['key'] for row in mirror], extra=extra))
    assert set(labels) == {row['key'] for profile in profiles for row in profile['primary'] + profile['extra']}
    return profiles


def inspect_pose_header_variants():
    bar = payload(39)
    offsets = {int.from_bytes(bar[index:index + 2], 'little') for index in range(0, 72, 2)}
    offsets.add(0x04DC)
    assert len(offsets) == 37
    expected = {offset: bar[offset + 1] for offset in sorted(offsets)}
    assert set(expected.values()) == {0, 0x40}

    def groups(image):
        copies = {}
        for offset in expected:
            count, _, repeat, next_action = bar[offset:offset + 4]
            body = bar[offset + 4:offset + 4 + 14 * count]
            assert count and len(body) == 14 * count
            for position in find_all(image, body):
                if position < 4:
                    continue
                steps, flags, repeat_index, following = image[position - 4:position]
                if (steps, repeat_index, following) == (count, repeat, next_action):
                    copies.setdefault(position - 4 - offset, {})[offset] = flags
        return copies

    def scan(name, image):
        decoded = list(iter_packed_streams(image))
        assert all(not groups(data) for _, _, data in decoded), name
        copies = groups(image)
        if name == 'original.trd':
            assert copies == {ENTRIES[39]['offset']: expected}
        elif name == 'MKDEMO2.SCL':
            header = image[9 + 14 * 9:23 + 14 * 9]
            start = 9 + 14 * image[8] + sum(image[22 + 14 * slot] for slot in range(9)) * 256
            assert header[:9] == b'BAR     C' and copies == {start: expected}
        else:
            assert not copies, name
        return dict(image=name, sha256=sha256(image).hexdigest(),
                    decoded_streams=len(decoded), groups_by_file_base=copies)

    # Проверка обнаруживает копию с изменёнными битами флага и другим смещением.
    prefix_size = 13
    edited = bytearray(bytes(prefix_size) + bar)
    changed = {offset: flags ^ 0xBF for offset, flags in expected.items()}
    for offset, flags in changed.items():
        edited[prefix_size + offset + 1] = flags
    assert groups(edited) == {prefix_size: changed}

    scans = [scan('original.trd', DISK)]
    manifest_path = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/Manifest.json'
    for release in json.loads(manifest_path.read_bytes())['archives']:
        archive = ROOT / release['path']
        assert sha256(archive.read_bytes()).hexdigest() == release['sha256']
        with ZipFile(archive) as bundle:
            for member in release['members']:
                name = member['name']
                if name.lower().endswith(('.trd', '.scl')):
                    image = bundle.read(name)
                    assert sha256(image).hexdigest() == member['sha256']
                    scans.append(scan(name, image))
    assert len(scans) == 12 and sum(row['decoded_streams'] for row in scans) == 144
    return dict(pose_groups=len(expected), flag_bytes_checked_per_detected_copy=len(expected),
                shifted_changed_control=changed, scans=scans, changed_pose_bodies_excluded_by_match=True)


def compare_release(archive_path):
    member = 'MKDEMO2.SCL'
    with ZipFile(archive_path) as bundle:
        scl = bundle.read(member)
    assert scl[:9] == b'SINCLAIR\x13' and int.from_bytes(scl[-4:], 'little') == sum(scl[:-4])
    archive_keys = {slot: key for slot, key, *_ in ARCHIVE_ROWS}
    position = 9 + 14 * scl[8]
    rows = []
    start_suffix = None
    for index, slot in enumerate(range(30, 48)):
        header = scl[9 + 14 * index:23 + 14 * index]
        entry = DISK[16 * slot:16 * (slot + 1)]
        key = header[:9]
        if slot in archive_keys:
            assert key == archive_keys[slot] and entry[0] == 0 and entry[1:14] == header[1:14]
        else:
            assert entry[:14] == header
        size = 256 * header[13]
        offset = (16 * entry[15] + entry[14]) * 256
        physical = scl[position:position + size]
        assert len(physical) == size and physical == DISK[offset:offset + size]
        if slot == 46:
            engine = physical
        if slot == 47:
            length = int.from_bytes(header[11:13], 'little')
            suffix = physical[length:]
            assert length == 0x80C7 and offset + length == 0x942C7
            assert len(suffix) == 57
            assert suffix[:9] == bytes.fromhex('20430BC0EB00010525')
            assert [suffix[i:i + 9] for i in (9, 25, 41)] == [
                b'OFILD   C', b'MKCOD   C', b'selnumb s',
            ]
            start_suffix = dict(scl_offset=position + length, trd_offset=offset + length,
                                bytes=len(suffix), sha256=sha256(suffix).hexdigest(),
                                surviving_partial_descriptor_bytes=9,
                                intact_descriptor_count=3)
        rows.append(dict(scl_index=index, trd_slot=slot, published_key=key.decode('ascii'),
                         original_header_hex=entry.hex(), original_disk_offset=offset,
                         logical_bytes=int.from_bytes(header[11:13], 'little'), allocated_bytes=size,
                         physical_sha256=sha256(physical).hexdigest()))
        position += size

    header = scl[9 + 14 * 18:9 + 14 * 19]
    assert header[:9] == b'readme  t' and position + header[13] * 256 == len(scl) - 4
    readme_length = int.from_bytes(header[11:13], 'little')
    readme = scl[position:position + readme_length]
    assert readme not in DISK
    matched = sum(row['allocated_bytes'] for row in rows)
    assert matched == 972 * 256 and len(rows) == 18 and start_suffix is not None
    return dict(passed=True, archive_sha256=sha256(archive_path.read_bytes()).hexdigest(), scl_member=member,
                scl_sha256=sha256(scl).hexdigest(), original_disk_sha256=sha256(DISK).hexdigest(),
                scl_checksum_verified=True, matching_allocated_bytes=matched, files=rows,
                START_catalogue_suffix=start_suffix,
                readme_sha256=sha256(readme).hexdigest(), readme_logical_bytes=readme_length,
                readme_exact_copy_in_trd=False, controls=check_controls(engine, readme),
                pose_header_variant_search=inspect_pose_header_variants(), assembly_executed=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('release_archive', type=Path)
    result = compare_release(parser.parse_args().release_archive)
    (ROOT / 'Tools/Disasm/Reports/ArchiveFighterReleaseVerification.json').write_text(
        json.dumps(result, indent=2) + '\n', 'utf-8')
    print('Сверены 972 сектора из 18 файлов MK-II и 18 назначений клавиш.')


if __name__ == '__main__':
    main()
