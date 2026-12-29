"""Машинные писатели и читатели бита 2 SETS из раннего S3D.C.

Документация: ../../../Docs/PreviewQueueBuild.md#машинный-писатель-и-читатель-sets-в-s3dc
"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
import re
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE, load_sources
from CheckControlsArchivedHyperEffect import read_entry
from CheckMissionOfferArchivePresence import iter_packed_streams
from CheckStationFlightCycle import DISK, ROOT
from skoolkit.simulator import Simulator
from skoolkit.simutils import A, B, C, D, E, F, PC, SP, get_registers, xA


WRITER = '21 ?? ?? F2 ?? ?? CB 96 C3 ?? ?? CB D6'
READER = '3A ?? ?? B7 FA ?? ?? CD ?? ?? 3A ?? ?? CB 57 28 ?? CD ?? ?? C3 ?? ?? CD ?? ?? 28 ?? 47 2F E6 F0 20 ??'
SETS = 0xDCC1


def pattern(specification):
    return re.compile(b''.join(b'.' if word == '??' else re.escape(bytes.fromhex(word))
                               for word in specification.split()), re.S)


def scan(data):
    return {name: [dict(offset=match.start(), bytes=match[0].hex()) for match in signature.finditer(data)]
            for name, signature in (('writer', pattern(WRITER)), ('reader', pattern(READER)))}


def inspect_images():
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    manifest = json.loads((archives / 'Manifest.json').read_bytes())
    images = [('original.trd', DISK)]
    for entry in manifest['archives']:
        path = ROOT / entry['path']
        assert sha256(path.read_bytes()).hexdigest() == entry['sha256']
        with ZipFile(path) as archive:
            for member in entry['members']:
                name = member['name']
                if name.lower().endswith(('.trd', '.scl')):
                    data = archive.read(name)
                    assert sha256(data).hexdigest() == member['sha256']
                    images.append((name, data))
    scans = []
    for name, data in images:
        streams = list(iter_packed_streams(data))
        assert all(not any(scan(expanded).values()) for _, _, expanded in streams)
        scans.append(dict(name=name, decoded_streams=len(streams), direct=scan(data)))
    assert len(scans) == 12 and sum(row['decoded_streams'] for row in scans) == 144
    found = [row for row in scans if any(row['direct'].values())]
    assert [row['name'] for row in found] == ['awk2.trd']
    assert [row['offset'] for row in found[0]['direct']['writer']] == [0x43938]
    assert [row['offset'] for row in found[0]['direct']['reader']] == [0x43A0E]
    return scans


def run_to(cpu, start, stop, limit=8):
    cpu.registers[PC] = start
    for _ in range(limit):
        if cpu.registers[PC] == stop:
            return
        cpu.run()
    raise AssertionError((hex(start), hex(stop), hex(cpu.registers[PC])))


def check_clip_flag_source(memory):
    spans = {
        (0xE89C, 0xE8AD): '2A36D2 B7 ED5A FA99E7 2A36D2 B7 ED52 7C 08',
        (0xE8CA, 0xE8F1): '2A36D2 CB2C CB1D ED4B46D4 09 CB2C CB1D A7 ED5A FA99E7'
                           ' A7 ED42 FA99E7 A7 ED52 A7 ED52 08 B4 09 B4 08',
        (0xE90E, 0xE938): '2A36D2 CB2C CB1D CB2C CB1D ED4B58D2 09 CB2C CB1D A7 ED5A FA99E7'
                           ' A7 ED42 FA99E7 A7 ED52 A7 ED52 08 B4 09 B4',
    }
    for (start, end), hexdump in spans.items():
        assert memory[start:end] == bytes.fromhex(hexdump), (hex(start), memory[start:end].hex())
    cpu = Simulator(memory)
    regs = cpu.registers
    rejected = 0xE799

    def reach(start, finish, radius, should_reject):
        regs[PC] = start
        regs[D], regs[E] = divmod(radius, 256)
        for _ in range(32):
            if regs[PC] in (finish, rejected):
                break
            cpu.run()
        assert regs[PC] == (rejected if should_reject else finish)
        assert regs[SP] == 0x5FFE

    def signed16(value):
        value &= 0xFFFF
        return value - 0x10000 if value >= 0x8000 else value

    def axis_limits(divided_depth, offset, radius):
        midpoint = signed16(divided_depth + offset) // 2
        outside = signed16(midpoint + radius) < 0 or signed16(midpoint + radius - offset) < 0
        lower = [midpoint - radius, midpoint - offset - radius]
        return outside, [(value & 0xFFFF) >> 8 for value in lower]

    profiles = Counter()
    values = (-32768, -1025, -3, 0, 3, 256, 1023, 32767)
    radii = ((0, 0, 0), (1, 1, 1), (4, 8, 16), (64, 256, 32), (0, 32, 256), (256, 0, 0))
    for depth, tx, ty, (rz, rx, ry), flags in product(values, values, values, radii, (0xA1, 0xA5)):
        for address, value in ((0xD236, depth), (0xD446, tx), (0xD258, ty)):
            memory[address:address + 2] = (value & 0xFFFF).to_bytes(2, 'little')
        memory[SETS:SETS + 2] = bytes((flags, 0x35))
        regs[:] = get_registers(dict(SP=0x5FFE, AF=0x0081), None, False)
        outside_depth = signed16(depth + rz) < 0
        reach(0xE89C, 0xE8AD, rz, outside_depth)
        if outside_depth:
            profiles['depth_rejection'] += 1
        else:
            mask = ((depth - rz) & 0xFFFF) >> 8
            assert regs[xA] == mask
            outside_x, (x0, x1) = axis_limits(depth // 2, tx, rx)
            reach(0xE8CA, 0xE8F1, rx, outside_x)
            if outside_x:
                profiles['x_rejection'] += 1
            else:
                mask |= x0 | x1
                assert regs[xA] == mask
                outside_y, (y0, y1) = axis_limits(depth // 4, ty, ry)
                reach(0xE90E, 0xE938, ry, outside_y)
                if outside_y:
                    profiles['y_rejection'] += 1
                else:
                    mask |= y0 | y1
                    assert regs[A] == mask and bool(regs[F] & 0x80) == bool(mask & 0x80)
                    run_to(cpu, 0xE938, 0xE945)
                    profiles['mask_path' if mask & 0x80 else 'direct_polygon_path'] += 1
                    flags = (flags & 0xFB) | (0 if mask & 0x80 else 4)
        assert memory[SETS:SETS + 2] == bytes((flags, 0x35))
    assert all(profiles[key] for key in ('depth_rejection', 'x_rejection', 'y_rejection',
                                         'mask_path', 'direct_polygon_path'))
    return dict(profiles=dict(profiles), total=sum(profiles.values()), radius_generation_executed=False,
                position_operands=dict(depth=0xD236, x=0xD446, y=0xD258),
                sections=[dict(start=start, end=end, bytes=hexdump.replace(' ', ''))
                          for (start, end), hexdump in spans.items()],
                rejection_target=rejected, queue_and_renderer_executed=False)


def check_index_through_queue(original):
    memory = bytearray(original)
    initialization = bytes.fromhex('2174ef11006d010001edb0c9')
    selector = bytes.fromhex('7ab7fa99e7 fe1f 3ac2dc f22ae8 c602 32c2dc 266d 3ac2dc 6f f9 e1 f9 c1')
    assert memory[0xCC2D:0xCC39] == initialization
    assert memory[0xE818:0xE834] == selector
    memory[0x5FFE:0x6000] = bytes.fromhex('ff3f')
    cpu = Simulator(memory, dict(SP=0x5FFE))
    run_to(cpu, 0xCC2D, 0x3FFF, limit=300)
    assert memory[0x6D00:0x6E00] == memory[0xEF74:0xF074]

    entries = {0x00: 0xF00C, 0x04: 0xF19E, 0x08: 0xF134, 0x0C: 0xF078,
               0x80: 0xF000, 0x84: 0xF004, 0x88: 0xF008}
    for index, pointer in entries.items():
        table_record = pointer.to_bytes(2, 'little') * 2
        assert memory[0x6D00 + index:0x6D04 + index] == table_record

    baseline = bytes(memory)
    counts = Counter()
    for (index, pointer), depth_high in product(entries.items(), range(256)):
        memory[:] = baseline
        memory[SETS + 1] = index
        depth = depth_high << 8
        cpu.registers[:] = get_registers(dict(DE=depth, SP=0x5FFE), None, False)
        if depth_high & 0x80:
            run_to(cpu, 0xE818, 0xE799)
            assert memory[SETS + 1] == index and cpu.registers[SP] == 0x5FFE
            counts['negative_depth'] += 1
        else:
            run_to(cpu, 0xE818, 0xE834, limit=24)
            selected = index + 2 if depth_high < 0x1F else index
            assert memory[SETS + 1] == selected and cpu.registers[SP] == pointer + 2
            assert bytes((cpu.registers[C], cpu.registers[B])) == memory[pointer:pointer + 2]
            counts['second_pointer' if depth_high < 0x1F else 'first_pointer'] += 1

    routes = []
    for (index, pointer), depth_high, sign in product(entries.items(), (0, 0x1E, 0x1F, 0x7F), (0, 0x80)):
        memory[:] = baseline
        depth = depth_high << 8
        memory[0xD236:0xD238] = depth.to_bytes(2, 'little')
        memory[SETS:SETS + 2] = bytes((0xA3, index))
        cpu.registers[:] = get_registers(dict(DE=depth, SP=0x5FFE, AF=sign), None, False)
        run_to(cpu, 0xE782, 0xE792)
        run_to(cpu, 0xE818, 0xE834, limit=24)
        selected = index + 2 if depth_high < 0x1F else index
        cpu.registers[F] = sign
        run_to(cpu, 0xE938, 0xE799, limit=64)
        lower = 0xA3 if sign else 0xA7
        assert memory[0xDCCB:0xDCCD] == bytes((0, 14))
        assert memory[0xC700] == 1 and memory[0xC703:0xC705] == bytes((lower, selected))
        assert int.from_bytes(memory[0xC70C:0xC70E], 'little') == depth
        memory[SETS:SETS + 2] = bytes((lower ^ 255, selected ^ 255))
        target = 0x6C12 if selected & 0x80 else 0xEA25 if sign else 0xEA1F
        run_to(cpu, 0xE9DC, target, limit=20000)
        assert memory[SETS:SETS + 2] == bytes((lower, selected))
        assert cpu.registers[SP] == 0x5FFC and memory[0x5FFC:0x5FFE] == bytes.fromhex('00c7')
        routes.append(dict(initial_index=index, selected_index=selected, pointer=pointer, depth_high=depth_high,
                           prepared_clipping_sign=sign, stored_lower_flags=lower, next_PC=target))
    assert counts == {'negative_depth': 896, 'second_pointer': 217, 'first_pointer': 679}
    assert Counter(row['next_PC'] for row in routes) == {0x6C12: 24, 0xEA1F: 16, 0xEA25: 16}
    return dict(initializer=0xCC2D, selector_entry=0xE818, selector_bytes=selector.hex(),
                selected_pointer_table=0x6D00, pointer_pairs=entries, depth_profiles=dict(counts),
                queue_header_offsets=[3, 4], original_polygon_preparation_executed=True,
                branch_profiles=routes, queue_builder_boundary=0xE799, queue_reader_entry=0xE9DC,
                original_clipping_sign_prepared_by_model=True, final_renderers_executed=False)


def inspect():
    with ZipFile(ARCHIVE) as archive:
        disk = archive.read('awk2.trd')
    origin, code, _ = read_entry(disk, b'S3D.C   C')
    start = 0x41000
    assert origin == 0xC000 and len(code) == 0x3F17 and disk[start:start + len(code)] == code
    memory = bytearray(0x10000)
    memory[origin:origin + len(code)] = code
    assert bytes(memory[0xE938:0xE945]) == bytes.fromhex('21c1dcf243e9cb96c345e9cbd6')
    assert bytes(memory[0xEA0E:0xEA30]) == bytes.fromhex('3ac2dcb7fa126ccddcd03ac1dccb572806cdb0d7c33eeacd7dd92814472fe6f0200e')
    source = next(row for row in load_sources()[0]
                  if row['member'] == 'awk4.trd' and row['name'] == 'XR1     C')
    lines = source['content'].decode('cp866').split('\r')
    assert [lines[index - 1].strip() for index in (440, 441, 442, 445, 579, 581, 585, 586, 587)] == [
        'LD HL,Sets', 'JP P,La1c7', 'RES 2,(HL)', 'SET 2,(HL)', 'LD A,(Sets+1);INDEX',
        'JP M,VOXOBJ', 'LD A,(Sets)', 'BIT 2,A', 'JR Z,La326',
    ]
    cpu = Simulator(memory)
    initial = get_registers(dict(SP=0x5FFE), None, False)
    for flags in (0x4D, 0xCD):
        for value in range(256):
            memory[SETS:SETS + 2] = bytes((value, 0xA6))
            cpu.registers[:] = initial
            cpu.registers[F] = flags
            run_to(cpu, 0xE938, 0xE945)
            expected = value & 0xFB if flags & 0x80 else value | 4
            assert tuple(memory[SETS:SETS + 2]) == (expected, 0xA6)
            assert cpu.registers[F] == flags

    for value in range(256):
        memory[SETS:SETS + 2] = bytes((0xA6, value))
        cpu.registers[:] = initial
        run_to(cpu, 0xEA0E, 0x6C12 if value & 0x80 else 0xEA15)
        assert tuple(memory[SETS:SETS + 2]) == (0xA6, value)

        memory[SETS:SETS + 2] = bytes((value, 0xA6))
        cpu.registers[:] = initial
        run_to(cpu, 0xEA18, 0xEA1F if value & 4 else 0xEA25)
        assert tuple(memory[SETS:SETS + 2]) == (value, 0xA6)

    assert bytes(memory[0xEA1F:0xEA22]) == bytes.fromhex('cd b0 d7')
    assert bytes(memory[0xEA25:0xEA28]) == bytes.fromhex('cd 7d d9')
    return dict(passed=True, current_disk_sha256=sha256(DISK).hexdigest(), archive_disk_sha256=sha256(disk).hexdigest(),
                archived_machine=dict(member='awk2.trd', file='S3D.C', file_start=start, origin=origin,
                                      file_sha256=sha256(code).hexdigest(), lower_SETS=SETS, upper_SETS=SETS + 1),
                archived_source=dict(member='awk4.trd', file='XR1.C', source_sha256=source['sha256']),
                writer=dict(entry=0xE938, profiles=512, masks=dict(nonnegative=4, negative=0xFB)),
                upper_reader=dict(entry=0xEA0E, profiles=256, negative_target=0x6C12, nonnegative_call=0xEA15),
                lower_reader=dict(entry=0xEA18, profiles=256, set_call=0xEA1F, clear_call=0xEA25,
                                  draw_polygon_target=0xD7B0, mask_target=0xD97D),
                clip_flag_source=check_clip_flag_source(memory),
                selected_model_index_through_queue=check_index_through_queue(bytes(origin) + code
                                                                            + bytes(65536 - origin - len(code))),
                scans=inspect_images(), callee_bodies_or_current_bit_meaning_proved=False,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ArchivedPreviewSetsBitVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"Проверены 1024 входа писателя и читателей SETS, {result['clip_flag_source']['total']} проверок границ")
