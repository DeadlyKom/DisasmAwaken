"""Подтверждает назначение TEMPE и HIGH по исходникам и машинному коду.

Документация: ../../../Docs/ActionPanelGauges.md#температура-и-близость-планеты
"""
from hashlib import sha256
import json
import re
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE, load_sources
from CheckActionParameterActivation import flat_action
from CheckControlsArchivedHyperEffect import read_entry
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers


GAUGES = (
    ('Temperature', 'TEMPE', 'FTEMPE', 0x6682, 0x667D, 0x6823, 0x6A60, 0x7B, 1154, 1156),
    ('PlanetProximity', 'HIGH', 'FHIGH', 0x6693, 0x668E, 0x6957, 0x6B63, 0x7C, 1283, 1285),
)


def verify_star_position(sources, archive, old, current, current_memory, disk):
    declarations = next(row for row in sources if (row['member'], row['name']) == ('awk1.trd', '3DTABS  a'))
    listing = next(row for row in sources if (row['member'], row['name']) == ('awk1.trd', 'LABELS  a'))
    declarations_lines, listing_lines = (row['content'].split(b'\r') for row in (declarations, listing))
    data_disk = archive.read('awk1.trd')
    data_origin, data, _ = read_entry(data_disk, b'DATAS   C')
    position = 0x9B6F
    fields = []
    initial = bytearray()
    for name in (b'SNX', b'SNY', b'SNZ'):
        line, = (line for line in declarations_lines if line.startswith(name + b':'))
        match = re.fullmatch(rb'[A-Z]+:\x06\x88\x05g\x06\x830:\x05h #([0-9A-F]{4})', line)
        assert match
        listing_line, = (line for line in listing_lines if line.startswith(name + b'\x06'))
        address = int(listing_line.split(b'\x04f')[1])
        assert address == position + len(initial)
        raw = bytes((0,)) + int(match[1], 16).to_bytes(2, 'little')
        initial.extend(raw)
        fields.append(dict(name=name.decode(), address=address, physical_hex=raw.hex(),
                           declaration_line=declarations_lines.index(line) + 1,
                           listing_line=listing_lines.index(listing_line) + 1))
    initial = bytes(initial)
    assert initial == bytes.fromhex('00 00 00 00 00 00 00 80 E0')
    assert data[position - data_origin:position - data_origin + 9] == initial
    assert old[position - 0x6000:position - 0x6000 + 9] == current[position - 0x6000:position - 0x6000 + 9] == initial

    # В FARSUN переехали только три адреса внутренних переходов.
    old_far = old[0xBAB:0xBCD]
    new_far = bytes(current_memory[0x699C:0x69BE])
    assert len(old_far) == len(new_far) == 34
    assert [index for index, (old_byte, new_byte) in enumerate(zip(old_far, new_far, strict=True))
            if old_byte != new_byte] == [5, 14, 26]
    for offset, field in zip((0, 9, 21), fields, strict=True):
        assert new_far[offset:offset + 3] == b'\x3A' + (field['address'] + 2).to_bytes(2, 'little')
    old_calls, modern_calls = [], []
    for old_offset, pc, suffix in ((0xA32, 0x67F5, '7D A7 20 63'), (0x1C1C, 0x7B7B, '7D CB 3F CB'),
                                   (0x90B5, 0xF0AC, '7D FE 04 30')):
        raw_tail = bytes.fromhex(suffix)
        assert old[old_offset:old_offset + 7] == bytes.fromhex('CD 6E 69') + raw_tail
        assert bytes(current_memory[pc:pc + 7]) == bytes.fromhex('CD 9C 69') + raw_tail
        old_calls.append(old_offset)
        modern_calls.append(pc)

    # Сброс и проекция используют одни физические компоненты.
    prefix = bytes.fromhex('21 6F 9B 11 1E 9B') + bytes.fromhex('ED A0') * 9
    assert bytes(current_memory[0x6A6E:0x6A6E + len(prefix)]) == prefix
    origin, control, _ = read_entry(disk, b'CONTROL C')
    reset = bytes.fromhex('3A 30 9C 3C 01 00 02 28 02 06 11 21 00 00 ED 43 76 9B 22 70 9B 22 73 9B')
    assert origin == 0xDADE and control[0xDD87 - origin:0xDD9F - origin] == reset
    return dict(initial_fields=fields, initial_bytes=initial.hex(),
                archived_definition_sha256=declarations['sha256'], archived_listing_sha256=listing['sha256'],
                archived_FARSUN=0x696E, current_FARSUN=0x699C,
                archived_call_file_offsets=old_calls, current_calls=modern_calls,
                projection_copy_pc=0x6A6E, projection_copy_hex=prefix.hex(),
                reset_pc=0xDD87, reset_hex=reset.hex())


def verify_writers():
    sources, _, _ = load_sources()
    slow = next(row for row in sources if (row['member'], row['name']) == ('awk1.trd', 'SLOWPRO a'))
    body = next(row for row in sources if (row['member'], row['name']) == ('awk1.trd', 'BODY    a'))
    lines = slow['content'].split(b'\r')
    body_lines = body['content'].split(b'\r')
    assert lines[1146].startswith('МЕНЯЕМ ТЕМПЕР'.encode('cp866'))
    assert lines[1179].startswith('ЕСЛИ ЗВЕЗДА'.encode('cp866'))
    assert lines[1269] == 'ИЗМЕНЕНИЕ ВЫСОТЫ К ПЛАНЕТЕ'.encode('cp866')
    assert lines[1271].endswith(b'FAREAR')
    assert b'(HIGH+1)' in body_lines[74] and b'(TEMPE+1)' in body_lines[80]
    with ZipFile(ARCHIVE) as archive:
        old_origin, old, _ = read_entry(archive.read('awk5.trd'), b'SP      C')
    assert old_origin == 0x6000 and len(old) == 38987
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    current_origin, current, _ = read_entry(disk, b'ACTION  C')
    assert current_origin == 0x6000
    current_memory = flat_action()
    assert bytes(current_memory[0x6000:0x7F8F]) == current[0x23D:0x21CC]
    with ZipFile(ARCHIVE) as archive:
        star = verify_star_position(sources, archive, old, current, current_memory, disk)
    profiles = []
    for role, name, request_name, dest, request, pc, old_file_pc, first, source, source_request in GAUGES:
        for line, symbol in ((source, name), (source_request, request_name)):
            register = b'\x03~' if symbol == 'FTEMPE' else b'\x05~'
            assert lines[line - 1] == b'\x06\x8C\x05 \x06\x83(' + symbol.encode() + b'+1),' + register
        program = (bytes((first,)) + bytes.fromhex('ED 44 CB 3F FE 2F 38 02 3E 2E 32')
                   + dest.to_bytes(2, 'little') + bytes.fromhex('3E 01 32')
                   + request.to_bytes(2, 'little'))
        old_offset = old_file_pc - old_origin
        assert old[old_offset:old_offset + len(program)] == program
        assert bytes(current_memory[pc:pc + len(program)]) == program
        # Обе копии работают после переноса собственных ядер.
        versions = (
            ('Awakenv02', pc, bytearray(current_memory)),
            ('awk5.trd:SP.C', old_file_pc - 0x23D, bytearray(0x6000) + old[0x23D:]),
        )
        for variant, address, memory in versions:
            memory.extend(bytes(0x10000 - len(memory)))
            assert memory[address:address + len(program)] == program
            cpu = Simulator(memory)
            for value in range(256):
                memory[dest], memory[request] = 0xA5, 0x5A
                initial = dict(PC=address, SP=0x5FFE, DE=value, HL=value << 8)
                cpu.registers[:] = get_registers(initial, None, False)
                cpu.run(address, address + len(program))
                assert (memory[dest], memory[request]) == (min(((-value) & 255) >> 1, 46), 1)
                assert (cpu.registers[PC], cpu.registers[SP]) == (address + len(program), 0x5FFE)
            profiles.append(dict(role=role, author_symbol=name, author_request=request_name,
                                 author_lines=[source, source_request], variant=variant,
                                 writer_start=address, machine_hex=program.hex(), inputs=256,
                                 value_operand=dest, request_operand=request))
    threshold = bytes.fromhex('3A 93 66 FE 2E D2 54 60 3A 82 66 FE 2E D2 54 60')
    assert bytes(current_memory[0xA888:0xA898]) == threshold
    assert current[0x4888:0x4898] == threshold
    return dict(passed=True, original_disk_sha256=sha256(disk).hexdigest(),
                archive_sha256=sha256(ARCHIVE.read_bytes()).hexdigest(),
                archived_source_sha256={row['name']: row['sha256'] for row in (slow, body)},
                profiles=profiles, writer_cases=sum(row['inputs'] for row in profiles), star_position=star,
                current_threshold_address=0xA888, current_threshold_hex=threshold.hex(),
                threshold=46, threshold_target=0x6054,
                full_frame_executed=False, physical_units_inferred=False, assembly_executed=False,
                native_execution=False)


if __name__ == '__main__':
    result = verify_writers()
    path = ROOT / 'Tools/Disasm/Reports/BodyHazardGaugeLineageVerification.json'
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(result['writer_cases'])
