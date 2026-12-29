"""Сверяет авторские списки карты и измеритель расстояния с кодом Awakenv02."""
import argparse
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
from zipfile import ZipFile

from CheckControlsArchivedHyperEffect import read_entry
from CheckActionArchivedFileEnd import read_space_file
from CheckControlsAuthorDemoHyperJump import MAIN, unpack
from CheckCoordinateDistance import reference
from CheckMissionOfferArchivePresence import iter_packed_streams
from CheckStationFlightCycle import DISK, ENTRIES, ROOT, payload
from skoolkit.simulator import Simulator
from skoolkit.simutils import A, B, C, D, E, H, L, MEMPTR, PC, SP, R, T, xB, xC, xD, xE, get_registers


def check_layout(author, flight):
    _, labels, _ = read_entry(author, b'LABELS  a')
    names = (b'MSTARS', b'WAY', b'WAYMASK')
    addresses = {
        name.decode(): int(next(line.split(b'\x04f')[1] for line in labels.split(b'\r')
                                if line.startswith(name + b'\x06')))
        for name in names
    }
    assert list(addresses.values()) == [0x9C8A, 0x9CBD, 0x9CF0]
    one_list = bytes((0xFF,)) * 50 + bytes((0x80,))
    layout = one_list * 2 + bytes((0x22,)) + bytes(10)
    data_origin, data, _ = read_entry(author, b'DATAS   C')
    flight_origin, old_flight, _ = read_entry(flight, b'SP      C')
    copies = (
        ('awk1.trd:DATAS.C', data_origin, data, addresses['MSTARS']),
        ('awk5.trd:SP.C', flight_origin, old_flight, 0x9C88),
        ('Awakenv02:ACTION', 0x6000, payload(17), 0x9C8C),
        ('Awakenv02:STATIONF', 0x6000, payload(4), 0x990A),
    )
    evidence = []
    for source, origin, data, start in copies:
        offset = start - origin
        assert data[offset:offset + len(layout)] == layout
        evidence.append(dict(source=source, saved_points=start, route_points=start + len(one_list),
                             route_order=start + 2 * len(one_list)))
    return dict(exact_bytes_per_copy=len(layout), copies=evidence)


def check_consumers(station):
    _, source, _ = read_entry(station, b'KARTA   a')
    origin, code, _ = read_entry(station, b'KARTA   C')
    assert origin == 0xC000
    assert b'MSTARS-5\r' in source and b'WAY-5\r' in source
    route_start = source.index('ПОКАЗАТЬ МАРШРУТ ЛИНИИ'.encode('cp866'))
    route_lines = source[route_start:].split(b'\r')[:5]
    assert route_lines[1].endswith(b',WAY') and route_lines[2].endswith(b',WAYMASK')
    assert route_lines[4].endswith(b',OUTLINE')

    current = payload(7)
    assert code[0x40F:0x44A].startswith(bytes.fromhex('DD 21 03 99 01 05 00 ED 5B 46 98 DD 09 DD 7E 00'))
    assert current[0x40F:0x44A] == code[0x40F:0x411] + b'\x05' + code[0x412:0x44A]
    assert code[0x140:0x14B] == bytes.fromhex('21 3B 99 11 6E 99 CB 7E CC AC D1')
    assert current[0x140:0x14B] == bytes.fromhex('21 3D 99 11 70 99 CB 7E CC AC D1')
    first_points = [int.from_bytes(raw[0x411:0x413], 'little') + 5 for raw in (code, current)]
    assert first_points == [0x9908, 0x990A]
    return dict(source='awk6.trd:KARTA.a', saved_lookup=0xC40F, saved_lookup_bytes=0x3B,
                route_dispatch=0xC140, route_consumer=0xD1AC,
                saved_lookup_base_before_record=[0x9903, 0x9905], first_saved_points=first_points,
                route_points=[0x993B, 0x993D], route_order=[0x996E, 0x9970])


def compare_route_order_rebuild(station):
    origin, old, _ = read_entry(station, b'KARTA   C')
    assert origin == 0xC000
    current = payload(7)
    entry, length = 0xC9FB, 74
    start = entry - origin
    assert [(index, before, after) for index, (before, after) in enumerate(zip(
        old[start:start + length], current[start:start + length], strict=True)) if before != after] == [
        (18, 0x3B, 0x3D), (33, 0x3B, 0x3D),
        (52, 0x6E, 0x70), (58, 0x6E, 0x70), (64, 0x6F, 0x71),
    ]
    contexts = []
    for map_data, base in ((old, 0x993B), (current, 0x993D)):
        memory = bytearray(65536)
        memory[origin:origin + len(map_data)] = map_data
        memory[0x7FFE:0x8000] = b'\xFF\x3F'
        memory[base - 5] = 0x21
        memory[base + 50] = 0x80
        contexts.append((memory, Simulator(memory), base))
    profiles = 0
    for mask, upper in product(range(1 << 10), range(16)):
        occupied = [index for index in range(10) if mask & (1 << index)]
        count = len(occupied)
        header = upper << 4 | (mask & 0x0F)
        phases = []
        for memory, cpu, base in contexts:
            order = base + 51
            for index in range(10):
                memory[base + 5 * index] = 0x17 + index if index in occupied else 0xFF
            memory[0x6309:0x630B] = (base + 50).to_bytes(2, 'little')
            memory[order:order + 11] = bytes((header, *range(0xA0, 0xAA)))
            expected = memory[:]
            cursor = base + 5 * (occupied[-1] if count else 0)
            expected[0x6309:0x630B] = cursor.to_bytes(2, 'little')
            expected[order] = (header & 0xF0) | count
            expected[order + 1:order + count + 1] = bytes(5 * index for index in range(count))
            cpu.registers[:] = get_registers(dict(PC=entry, SP=0x7FFE, R=mask & 0xFF), None, False)
            cpu.run(start=entry, stop=0x3FFF)
            assert memory == expected and cpu.registers[SP] == 0x8000
            hl = cpu.registers[H] << 8 | cpu.registers[L]
            assert hl == (order + 1 + count if count else order + 4)
            phases.append(tuple(value for index, value in enumerate(cpu.registers)
                                if index not in (H, L, MEMPTR)))
        assert phases[0] == phases[1]
        profiles += 1
    return dict(profiles=profiles, executions=2 * profiles, entry=entry, module_origins=[origin] * 2,
                point_bases=[row[2] for row in contexts], occupancy_masks=1 << 10, upper_nibbles=16,
                entire_ram_compared=True, normalized_registers_R_and_T_equal=True, memptr_compared=False,
                capacity_exceeded=False, renderer_executed=False)


def inspect_machine_route_variants():
    patterns = {
        'writer': re.compile(
            rb'\x3a(..)\xe6(.)\xb0\x32\1\x78\xa7\xc8\x21(..)\xaf\x77\x23\xc6(.)\x10\xfa\xc9', re.S),
        'reader': re.compile(
            rb'\x7e\xe6(.)\x47\x05\x7e\x23\xe6(.)\x28.\xfe(.)\x28.\x11..\x3e.\xc3..', re.S),
        'caller': re.compile(rb'\x21(..)\x11(..)\xcb\x7e\xcc(..)', re.S),
    }

    def scan(data):
        hits = {}
        for kind, pattern in patterns.items():
            hits[kind] = []
            for match in pattern.finditer(data):
                operands = [int.from_bytes(part, 'little') for part in match.groups()]
                if kind == 'caller' and operands[1] - operands[0] != 51:
                    continue
                hits[kind].append(dict(offset=match.start(), operands=operands))
        return hits

    def scan_layouts(data):
        empty_list = bytes((0xFF,)) * 50 + b'\x80'
        candidates = set()
        for match in re.finditer(re.escape(empty_list), data):
            candidates.add(match.start())
            candidates.add(match.start() - len(empty_list))
        matches = []
        for start in sorted(candidates):
            if start < 0 or start + 113 > len(data) or data[start + 50] != 0x80 or data[start + 101] != 0x80:
                continue
            # Сохраняем свободными координаты, вариант, Layout и все десять смещений.
            marked = data[start:start + 50:5]
            route = data[start + 51:start + 101:5]
            if any(0x80 <= marker < 0xFF for marker in marked + route):
                continue
            offset = start + 102
            matches.append(dict(start=start, layout_offset=offset, layout=data[offset],
                                order=data[offset + 1:offset + 11].hex(),
                                marks_present=sum(marker != 0xFF for marker in marked),
                                route_points_present=sum(marker != 0xFF for marker in route)))
        return matches

    route = bytearray(payload(7))
    # Маски, операнды переходов и шаг записи могут отличаться в вариантах.
    route[0xA32], route[0xA40 + 1], route[0x11F9], route[0x11FF] = 0xC0, 6, 7, 0x60
    changed = scan(route)
    assert changed['writer'] == [dict(offset=0xA2E, operands=[0x9970, 0xC0, 0x9971, 6])]
    assert changed['reader'] == [dict(offset=0x11F7, operands=[7, 0x60, 0x10])]
    route[0xA35] ^= 1
    assert not scan(route)['writer']
    control = bytearray(payload(4)[0x390A:0x397B])
    control[102:113] = bytes((0xEA, *range(10)))
    for occupied_list in (0, 51):
        changed_layout = control.copy()
        changed_layout[occupied_list + 15:occupied_list + 20] = bytes((1, 2, 3, 4, 5))
        assert scan_layouts(changed_layout) == [dict(start=0, layout_offset=102, layout=0xEA,
            order='00010203040506070809', marks_present=int(occupied_list == 0),
            route_points_present=int(occupied_list == 51))]
        changed_layout[occupied_list + 50] = 0xFF
        assert not scan_layouts(changed_layout)

    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    images = [('original.trd', DISK)]
    for path in sorted(archives.glob('*.zip')):
        with ZipFile(path) as archive:
            images.extend((name, archive.read(name)) for name in archive.namelist()
                          if name.lower().endswith(('.scl', '.trd')))
    expected = {'original.trd': (ENTRIES[7]['offset'], 0x9970),
                'AWAK_SDC.SCL': (0x11D91, 0x9970), 'awk6.trd': (0x7E900, 0x996E)}
    results = []
    for name, image in images:
        direct = scan(image)
        layouts = []
        streams_by_depth = [0, 0, 0]

        def visit(data, path):
            layouts.extend(dict(path=path, **row) for row in scan_layouts(data))
            if path:
                assert not any(scan(data).values())
            if len(path) < len(streams_by_depth):
                for offset, codec, decoded in iter_packed_streams(data):
                    streams_by_depth[len(path)] += 1
                    visit(decoded, [*path, dict(offset=offset, codec=codec)])

        visit(image, [])
        if name in expected:
            origin, header = expected[name]
            assert direct == {
                'writer': [dict(offset=origin + 0xA2E, operands=[header, 0xF0, header + 1, 5])],
                'reader': [dict(offset=origin + 0x11F7, operands=[0x0F, 0x30, 0x10])],
                'caller': [dict(offset=origin + 0x140, operands=[header - 51, header, 0xD1AC])],
            }
        else:
            assert not any(direct.values())
        results.append(dict(image=name, sha256=sha256(image).hexdigest(), direct=direct,
                            streams=streams_by_depth[0], streams_by_depth=streams_by_depth, layouts=layouts))
    assert len(results) == 12 and sum(row['streams'] for row in results) == 144
    assert sum(sum(row['streams_by_depth'][1:]) for row in results) == 25
    layouts = [layout for image in results for layout in image['layouts']]
    assert len(layouts) == 18 and all(layout['layout'] == 0x22 for layout in layouts)
    assert all(not (layout['marks_present'] or layout['route_points_present'])
               and layout['order'] == '00' * 10 and not layout['path'] for layout in layouts)
    original_layouts = [(4, 0x390A), *((slot, 0xCF) for slot in (11, 12, 13, 14, 16)),
                        (17, 0x3C8C), (18, 0x108C)]
    assert [ENTRIES[slot]['offset'] + offset for slot, offset in original_layouts] == [
        layout['start'] for layout in results[0]['layouts']]
    for (slot, offset), layout in zip(original_layouts, results[0]['layouts']):
        layout.update(slot=slot, file_offset=offset)
    return dict(images=results, tested_changed_masks_and_stride=True,
                layouts_with_either_empty_list=len(layouts), arbitrary_layout_and_nonempty_list_control=True,
                tested_mismatched_writer_operands=True, equivalent_instruction_forms_exhausted=False)


def check_route_and_geometry_modes(flight):
    archives = ROOT/'Tools/Disasm/Research/References/AuthorArchives'
    demo_archive = archives/'ArchiveAwakenAuthor.zip'
    with ZipFile(demo_archive) as bundle:
        demo = unpack(bundle.read('AWAKEN_D.SCL'), MAIN)
    space, _ = read_space_file(archives/'ArchiveAwakenSpace.zip')
    old_origin, old_flight, _ = read_entry(flight, b'SP      C')
    cases = (
        ('AWAKEN_D.SCL:MAIN', 0x6000, demo, 0xE546, 0x995A, 0xD0),
        ('SPACE.SCL:SPACE.C', 0x6000, space, 0xE5DF, 0x8D5A, 0xB0),
        ('awk5.trd:SP.C', old_origin, old_flight, 0xDC23, 0x8D5A, 0x10),
        ('Awakenv02:ACTION', 0x6000, payload(17), 0xDC21, 0x8D5A, 0x10),
        ('Awakenv02:D3D', 0xC000, payload(6), 0xDC4D, 0xC27B, 0xB0),
    )
    rows = []
    modes = bytes.fromhex('05 7E 23 E6 30 28 0C FE 10 28 10 11 A9 38')
    initial = get_registers(dict(HL=0x7400, SP=0x5FFE), None, False)
    for name, origin, image, entry, gate, raster_mode in cases:
        index = entry-origin
        gate_code = bytes.fromhex('E6 0F 47 CB 76 28 06 3A')+gate.to_bytes(2,'little')+b'\xA7\x20\xEB'
        assert image[index:index+len(gate_code)] == gate_code
        assert image[index+13:index+13+len(modes)] == modes
        assert image[index+27] == 0x3E and image[index+28] == raster_mode
        memory = [0]*65536
        memory[origin:origin+len(image)] = image
        cpu = Simulator(memory)
        accepted, skipped = entry+13, entry-8
        outcomes = dict(mode_selector=0, record_skip=0)
        for header in range(128,256):
            memory[0x7400] = header
            for value in range(256):
                memory[gate] = value
                cpu.registers[:] = initial
                cpu.registers[A] = header
                cpu.registers[PC] = entry
                for _ in range(8):
                    if cpu.registers[PC] in (accepted,skipped):
                        break
                    cpu.run()
                else:
                    raise AssertionError((name,header,value,cpu.registers[PC]))
                reject = bool(header & 0x40 and value)
                assert cpu.registers[PC] == (skipped if reject else accepted)
                assert cpu.registers[B] == (header & 15)
                assert (cpu.registers[H],cpu.registers[L],cpu.registers[SP]) == (0x74,0,0x5FFE)
                outcomes['record_skip' if reject else 'mode_selector'] += 1
        assert outcomes == dict(mode_selector=16448,record_skip=16320)
        rows.append(dict(source=name, entry=entry, gate=gate, accept=accepted, skip=skipped,
            asset_sha256=sha256(image).hexdigest(), gate_hex=gate_code.hex(), outcomes=outcomes))

    route = payload(7)
    origin, entry = 0xC000, 0xD1F7
    index = entry-origin
    assert route[index:index+4] == b'\x7E\xE6\x0F\x47'
    assert route[index+4:index+4+len(modes)] == modes
    memory = [0]*65536
    memory[origin:origin+len(route)] = route
    cpu = Simulator(memory)
    for layout in range(256):
        memory[0x7400] = layout
        cpu.registers[:] = initial
        cpu.run(start=entry,stop=0xD21B)
        mode = (layout >> 4) & 3
        expected = ((0x30A1,0x28),(0x38B1,0x20),(0x38A9,0x20),(0x38A9,0x20))[mode]
        assert (cpu.registers[D] << 8 | cpu.registers[E],cpu.registers[A]) == expected
        assert (cpu.registers[H],cpu.registers[L],cpu.registers[SP]) == (0x74,1,0x5FFE)
        assert cpu.registers[B] == ((layout & 15)-1) & 255
    return dict(geometry=rows, geometry_CPU_cases=5*128*256,
        shared_mode_prefix_hex=modes.hex(), route_entry=entry, route_mode_store=0xD21B,
        route_CPU_cases=256, route_entered_after_count_and_geometry_validation=True,
        route_bit6_geometry_gate_absent=True, route_bit7_geometry_dispatch_absent=True,
        global_route_upper_bits_role_established=False)


def check_distance(station):
    origin, archived, _ = read_entry(station, b'KARTA   C')
    current = payload(7)
    assert origin == 0xC000 and len(archived) == len(current) == 0x2E00
    entry, exit_point, result_address = 0xE7BA, 0x3FFF, 0x9908
    old_end = 0xE835
    template = bytearray(archived[entry - origin:old_end - origin])
    for address, old, new in ((0xE801, 0x2F, 0x32), (0xE80E, 0x22, 0x25), (0xE811, 0x1F, 0x22),
                              (0xE822, 0x35, 0x38), (0xE834, 0xF3, 0xF0)):
        assert template[address - entry] == old
        template[address - entry] = new
    insertion = 0xE830 - entry
    assert template[insertion] == 0xC9
    template[insertion:insertion] = b'\x32\x08\x99'
    assert template == current[entry - origin:0xE838 - origin]
    assert archived[0x2835:0x28BB] == current[0x2838:0x28BE]
    assert archived[0x2B00:0x2E00] == current[0x2B00:0x2E00]

    cpus = []
    for source in (archived, current):
        memory = bytearray(65536)
        memory[origin:origin + len(source)] = source
        cpus.append(Simulator(memory))
    initial = get_registers({'SP': 0x7FFE, 'HL': 0x1357, 'IX': 0x2468, 'IY': 0x5C3A,
                             '^HL': 0x369C, '^AF': 0x69CF, 'R': 0xFD}, None, False)
    deltas = (0, 1, 2, 3, 47, 48, 127, 181, 255, 256, 257, 32767, 32768, 32769, 65535)
    cases = 0
    for x0, y0, sign in ((0xFFF0, 0x1234, 1), (0x00F0, 0xFEDC, -1)):
        for dx, dy in product(deltas, repeat=2):
            x1, y1 = (x0 + dx * sign) & 65535, (y0 + dy * sign) & 65535
            expected = reference(current, x0, y0, x1, y1, initial[17] & 1)[0]
            sentinel = expected ^ 0xFF
            before_context = bytes((0x50, 0xFF, 0x64, 0xA7, sentinel, 0xA9, 0xFF))
            for cpu in cpus:
                memory, registers = cpu.memory, cpu.registers
                registers[:] = initial
                registers[B], registers[C], registers[D], registers[E] = y0 & 255, x0 & 255, y0 >> 8, x0 >> 8
                registers[xB], registers[xC], registers[xD], registers[xE] = y1 & 255, x1 & 255, y1 >> 8, x1 >> 8
                memory[0x7FFE:0x8000] = exit_point.to_bytes(2, 'little')
                memory[0x9904:0x990B] = before_context
                cpu.run(entry, exit_point)
            old, new = cpus
            assert old.registers[A] == new.registers[A] == expected
            assert old.memory[0x9904:0x990B] == before_context
            assert new.memory[0x9904:0x990B] == before_context[:4] + bytes((expected,)) + before_context[5:]
            assert old.memory[:result_address] == new.memory[:result_address]
            assert old.memory[result_address + 1:origin] == new.memory[result_address + 1:origin]
            assert all(before == after for index, (before, after) in
                       enumerate(zip(old.registers, new.registers)) if index not in (R, T))
            assert new.registers[T] == old.registers[T] + 13
            assert new.registers[R] == (((old.registers[R] + 1) & 0x7F) | (old.registers[R] & 0x80))
            cases += 1
    return dict(entry=entry, archived_return=0xE830, current_write=0xE830, current_return=0xE833,
                destination=result_address, archived_root_entry=0xE835, current_root_entry=0xE838,
                profiles=cases, extra_tstates=13, other_fixed_ram_preserved_relative_to_archive=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_archive', type=Path)
    args = parser.parse_args()
    with ZipFile(args.source_archive) as archive:
        station = archive.read('awk6.trd')
        flight = archive.read('awk5.trd')
        result = dict(passed=True, archive_sha256=sha256(args.source_archive.read_bytes()).hexdigest(),
                      layout=check_layout(archive.read('awk1.trd'), flight),
                      consumers=check_consumers(station), distance=check_distance(station),
                      route_order_rebuild=compare_route_order_rebuild(station),
                      route_and_geometry_modes=check_route_and_geometry_modes(flight),
                      route_machine_variants=inspect_machine_route_variants(),
                      assembly_executed=False, native_execution=False)
    path = ROOT / 'Tools/Disasm/Reports/ArchivedMapPointRolesVerification.json'
    path.write_text(json.dumps(result, indent=2) + '\n', 'utf-8')
    print('Сверены четыре копии списков, два входа KARTA и обе версии измерителя расстояния.')


if __name__ == '__main__':
    main()
