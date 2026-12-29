"""Сверяет поля записей OBJECT.a и начальный список Sur1 с исходным STATIONF."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from CheckControlsArchivedHyperEffect import read_entry
from CheckStationFlightCycle import DISK, ROOT, payload


WORD = b'\x06\x8c\x05h\x06\x83'
BYTE = b'\x06\x8c\x05g\x06\x83'
OUTPUT_PREFIX = b'\x06\x8c\x05v'
OUTPUT_OPERANDS = re.compile(rb'\s*"([A-Z0-9]+)\.C",#([0-9A-F]{4})')


def read_descriptors(lines):
    assert lines[29].decode('cp866').endswith('РЕЗЕРВ')
    rows = {}
    for index, line in enumerate(lines):
        if not (line.startswith(WORD) and line.endswith(b'_,0')):
            continue
        name = line[len(WORD):-2].decode('ascii')
        flags, text, coords = (lines[index - step] for step in (4, 3, 1))
        assert flags.startswith(BYTE + b'%') and text.startswith(BYTE)
        text_id = int(text[len(BYTE):].split(b';', 1)[0])
        bounds = re.search(rb'#([A-F0-9]{4}),#([A-F0-9]{4})$', coords)
        assert bounds and name not in rows
        rows[name] = bytes((int(flags[len(BYTE) + 1:], 2), text_id)) + b''.join(
            int(value, 16).to_bytes(2, 'little') for value in bounds.groups())
    assert len(rows) == 51
    return rows


def read_root_outputs(lines, disk):
    outputs = []
    for number, line in enumerate(lines, 1):
        if not line.startswith(OUTPUT_PREFIX):
            continue
        match = OUTPUT_OPERANDS.fullmatch(line[len(OUTPUT_PREFIX):])
        assert match, (number, line.hex())
        name, origin = match.groups()
        address, data, _ = read_entry(disk, name.ljust(8) + b'C')
        assert address == int(origin, 16)
        outputs.append(dict(line=number, name=name.decode('ascii') + '.C',
                            origin=address, logical_bytes=len(data)))
    return outputs


def compare_interface(archive_path):
    with ZipFile(archive_path) as archive:
        disk = archive.read('awk6.trd')
        _, data, _ = read_entry(disk, b'OBJECT  a')
        _, station_source, _ = read_entry(disk, b'DOS     a')
    lines = data.split(b'\r')
    marker = lines.index(b'Sur1')
    older = read_descriptors(lines[:marker])
    list_words = [line[len(WORD):].split(b';', 1)[0].decode('ascii')
                  for line in lines[marker + 1:] if line.startswith(WORD)]
    assert len(list_words) == 14 and list_words[-1] == '#0101'
    assert set(list_words[:-1]) <= set(older)
    terminator = lines.index(WORD + b'#0101;END', marker)
    assert not any(lines[terminator + 1:])
    root_lines = station_source.split(b'\r')
    include = root_lines.index(b'\x06\x8c\x05n"OBJECT"')
    assert root_lines[include - 4:include + 7] == [
        b'\x06\x8c\x05n"OBJ"', b'\x06\x8c\x05n"DATAT"', b'', b'Objvec',
        b'\x06\x8c\x05n"OBJECT"', b'', b'', b'END', b'\xb1' * 12,
        b'\x06\x8c\x05v"LANG.C",#C000', b'\x06\x8c\x05n"LANG"',
    ]
    root_outputs = read_root_outputs(root_lines, disk)
    assert [(row['line'], row['name']) for row in root_outputs] == [
        (40, 'LANG.C'), (44, 'D3D.C'), (64, 'KARTA.C'), (69, 'HELP.C'),
    ]
    assert root_lines[6] == b'\x06\x8c\x05e\x06\x82#6000'

    station = payload(4)
    base, list_start = 0x90FD, 0x93DE
    assert station[list_start - 1] == 0x80 and list_start - 1 - base == 46 * 16
    draw_indices, matched = {}, {}
    reserved = bytearray()
    for index in range(46):
        start = base + 16 * index
        row = station[start:start + 16]
        signature = row[4:6] + row[8:12]
        candidates = [name for name, fields in older.items() if fields == signature]
        assert len(candidates) <= 1
        if candidates:
            matched[index] = candidates[0]
        handler = int.from_bytes(row[12:14], 'little')
        assert handler not in draw_indices
        draw_indices[handler] = index
        reserved.extend(row[14:16])
    assert set(range(46)) - matched.keys() == {2, 6, 31, 32, 33}
    assert reserved == bytes(92)
    words = [int.from_bytes(station[offset:offset + 2], 'little')
             for offset in range(list_start, 0x93F4, 2)]
    assert words[-1] == 0x0101 and station[0x93F4:] == bytes(0xC0C)
    indices = [draw_indices[handler] for handler in words[:-1]]
    assert indices == [0, 2, 3, 4, 5, 6, 7, 8, 9, 45]
    common = [matched[index] for index in indices if index in matched]
    assert common == [name for name in list_words[:-1] if name in common]
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                archive_sha256=sha256(archive_path.read_bytes()).hexdigest(), source='awk6.trd:OBJECT.a',
                authored_records=len(older), current_records=46, reserved_field_offset=14,
                current_reserved_zero_bytes=len(reserved), descriptor_exact_nonpointer_matches=matched,
                authored_draw_handlers=list_words[:-1], current_draw_indices=indices,
                exact_descriptor_matches_in_both_draw_lists=common, sentinel=words[-1],
                author_object_source_ends_at_list=True, current_bytes_after_draw_list=len(station) - 0x93F4,
                archived_source_boundary=dict(root='awk6.trd:DOS.a', object_include_line=include + 1,
                    object_terminator_line=terminator + 1, end_label_line=include + 4,
                    next_output_line=include + 6, next_output='LANG.C',
                    first_origin_line=7, first_origin=0x6000,
                    matched_explicit_outputs=root_outputs,
                    explicit_output_for_first_block_found=False,
                    root_context_hex=[line.hex() for line in root_lines[include - 4:include + 7]]),
                original_purpose_of_entire_tail_proved=False, assembly_executed=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    result = compare_interface(parser.parse_args().archive)
    (ROOT / 'Tools/Disasm/Reports/StationArchivedInterfaceVerification.json').write_text(
        json.dumps(result, indent=2) + '\n', 'utf-8')
    print('Подтверждены резервное слово 46 записей и происхождение списка рисователей станции.')


if __name__ == '__main__':
    main()
