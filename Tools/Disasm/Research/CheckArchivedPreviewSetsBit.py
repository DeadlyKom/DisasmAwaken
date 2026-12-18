"""Машинные писатели и читатели бита 2 SETS из раннего S3D.C.

Документация: ../../../Docs/PreviewQueueBuild.md#машинный-писатель-и-читатель-sets-в-s3dc
"""
from hashlib import sha256
import json
import re
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE, load_sources
from CheckControlsArchivedHyperEffect import read_entry
from CheckMissionOfferArchivePresence import iter_packed_streams
from CheckStationFlightCycle import DISK, ROOT
from skoolkit.simulator import Simulator
from skoolkit.simutils import F, PC, get_registers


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


def run_to(cpu, start, stop):
    cpu.registers[PC] = start
    for _ in range(8):
        if cpu.registers[PC] == stop:
            return
        cpu.run()
    raise AssertionError((hex(start), hex(stop), hex(cpu.registers[PC])))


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
                scans=inspect_images(), callee_bodies_or_current_bit_meaning_proved=False,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ArchivedPreviewSetsBitVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены 1024 входа архивных писателя и читателей SETS')
