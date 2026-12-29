"""Положение головы и свободного смещения очереди в четырёх редакциях.

Документация: ../../../Docs/ActionInputContextData.md#голова-очереди-в-четырёх-машинных-редакциях
"""
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from CheckActionArchivedFileEnd import read_space_file
from CheckControlsArchivedHyperEffect import read_entry
from CheckControlsAuthorDemoHyperJump import MAIN, unpack
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from CheckMusicGateTicks import Memory
from skoolkit.simutils import A, H, L


ORIGIN = 0x6000
CAMERA_BYTES = set(range(0x9B98, 0x9BA1))
NODES = tuple(range(0, 0xFC, 14))
ARCHIVE_DIR = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'


def locate(raw):
    reset, = re.finditer(rb'\x21\x01\0\x22(..)\x01(..)\x21..\xED\x73(..)', raw, re.S)
    prepend, = re.finditer(rb'\x6F\x26(.)\x3A(..)\x77\x7D\x32\2\xC3(..)', raw, re.S)
    head = int.from_bytes(reset[1], 'little')
    assert reset[1] == prepend[2]
    head_word = reset[1]
    next_word = (head + 1).to_bytes(2, 'little')
    read_at = int.from_bytes(reset[3], 'little') - 1
    allocate = int.from_bytes(prepend[3], 'little')
    base = prepend[1][0] << 8
    assert int.from_bytes(reset[2], 'little') in (0x20, 0x40)
    assert raw[allocate - ORIGIN:allocate - ORIGIN + 7] == b'\xC6\x0E\x32' + next_word + b'\x6F\xF9'
    reader = raw[read_at - ORIGIN:read_at - ORIGIN + 11]
    assert reader[:9] == b'\x31\0\0\x3A' + head_word + b'\x26' + prepend[1] + b'\xC3'
    decide = int.from_bytes(reader[9:11], 'little')
    decision = raw[decide - ORIGIN:decide - ORIGIN + 7]
    assert decision[:5] == b'\xFE\x01\xC8\x6F\xC3'
    return dict(head=head, free_offset=head + 1, queue_page=base, reset=ORIGIN + reset.start(),
                prepend=ORIGIN + prepend.start(), allocate=allocate, reader=read_at,
                selected_node_entry=int.from_bytes(decision[5:7], 'little'),
                reset_instruction_bytes=reset[0].hex(), prepend_instruction_bytes=prepend[0].hex(),
                reader_instruction_bytes=reader.hex())


def check_cpu(raw, locations):
    head, free = locations['head'], locations['free_offset']
    base, reader = locations['queue_page'], locations['reader']
    memory = Memory(list((bytes(ORIGIN) + raw).ljust(65536, b'\0')))
    cpu = Simulator(memory)
    initial_camera = {address: (address * 37) & 255 for address in CAMERA_BYTES}
    for address, value in initial_camera.items():
        memory[address] = value
    memory[head], memory[free] = 0xA5, 0x5A
    memory[0xBFFE:0xC000] = [255, 63]
    cpu.registers[:] = get_registers(dict(PC=locations['reset'], SP=0xBFFE), None, False)
    memory.writes, memory.recording = [], True
    for _ in range(5):
        cpu.run()
    assert memory.writes == [(head, 1), (free, 0), (reader + 1, 0xFE), (reader + 2, 0xBF)]
    memory.writes.clear()
    cpu.run(reader, 0x3FFF)
    assert cpu.registers[SP] == 0xC000 and not memory.writes
    memory.recording = False

    cases = 0
    for new_node in NODES:
        address = base + new_node
        allowed_previous = [1] + [offset for offset in NODES if offset < new_node]
        for previous in allowed_previous:
            memory[head], memory[free], memory[address] = previous, new_node, 0xD5
            cpu.registers[:] = get_registers(dict(PC=locations['prepend'], SP=0xBFFC,
                                                  AF=(new_node << 8) | 0xFF), None, False)
            memory.writes, memory.recording = [], True
            cpu.run(locations['prepend'], locations['allocate'] + 7)
            assert cpu.registers[SP] == address + 14
            assert memory.writes == [(address, previous), (head, new_node), (free, new_node + 14)]
            assert (memory[address], memory[head], memory[free]) == (previous, new_node, new_node + 14)
            memory.writes.clear()
            cpu.run(reader, locations['selected_node_entry'])
            assert cpu.registers[SP] == 0xBFFE and not memory.writes
            assert (cpu.registers[A], cpu.registers[H] * 256 + cpu.registers[L]) == (new_node, address)
            memory.recording = False
            cases += 1
    assert cases == 171
    overlap = sorted(CAMERA_BYTES & {head, free})
    assert all(memory[address] == value for address, value in initial_camera.items() if address not in overlap)
    return dict(empty_reset_cases=1, nonempty_prepend_and_read_cases=cases,
                actual_writes_inside_current_numeric_EYE_STP_range=overlap,
                tested_offsets=NODES, node_fields_after_first_link_byte_not_executed=True)


def initial_queue_bytes(raw, origin, page):
    """Физические байты области узлов до первого обращения к очереди."""
    offset = page - origin
    snapshot = raw[offset:offset + 0x100]
    assert len(snapshot) == 0x100 and snapshot == bytes(0x100)
    nodes = [dict(address=page + node, next=snapshot[node],
                  gap=list(snapshot[node + 1:node + 3])) for node in NODES]
    assert NODES[-1] + 14 == 0xFC and len(nodes) == 18
    return dict(file_offset=offset, origin=page, preserved_page_sha256=sha256(snapshot).hexdigest(),
                inactive_node_slots=nodes, page_tail=snapshot[0xFC:].hex())


def check_s3d_empty_pool(raw):
    memory = Memory(list((bytes(0xC000) + raw).ljust(65536, b'\0')))
    assert bytes(memory[0xE782:0xE792]) == bytes.fromhex('21010022CBDC012000210067ED73DDE9')
    assert bytes(memory[0xE9DC:0xE9E7]) == bytes.fromhex('3100003ACBDC26C7C340EA')
    assert bytes(memory[0xEA40:0xEA43]) == bytes.fromhex('FE01C8')
    cpu = Simulator(memory)
    memory.recording = False
    memory[0xC700:0xC800] = [(index * 73 + 19) & 255 for index in range(256)]
    initial_pool = memory[0xC700:0xC800]
    memory[0xBFFE:0xC000] = [0xFF, 0x3F]
    cpu.registers[:] = get_registers(dict(SP=0xBFFE), None, False)
    memory.writes, memory.recording = [], True
    cpu.run(start=0xE782, stop=0xE792)
    assert memory.writes == [(0xDCCB, 1), (0xDCCC, 0), (0xE9DD, 0xFE), (0xE9DE, 0xBF)]
    memory.writes.clear()
    cpu.run(start=0xE9DC, stop=0x3FFF)
    assert cpu.registers[SP] == 0xC000 and not memory.writes
    assert memory[0xC700:0xC800] == initial_pool
    return dict(reset_entry=0xE782, head=0xDCCB, free_offset=0xDCCC, empty_reader=0xE9DC,
                preserved_during_reset_and_empty_read=256, external_return_restored=True)


def inspect():
    catalog = json.loads((ARCHIVE_DIR / 'Manifest.json').read_bytes())['archives']
    archive_paths = {Path(item['path']).name: item for item in catalog}
    names = ('ArchiveAwakenSources.zip', 'ArchiveAwakenAuthor.zip', 'ArchiveAwakenSpace.zip')
    archives = {name: ROOT / archive_paths[name]['path'] for name in names}
    for name, archive in archives.items():
        assert sha256(archive.read_bytes()).hexdigest() == archive_paths[name]['sha256']
    with ZipFile(archives[names[0]]) as archive:
        origin, sp, _ = read_entry(archive.read('awk5.trd'), b'SP      C')
        s3d_origin, s3d, _ = read_entry(archive.read('awk2.trd'), b'S3D.C   C')
        assert origin == ORIGIN and len(sp) == 0x984B
        assert s3d_origin == 0xC000 and len(s3d) == 0x3F17
    with ZipFile(archives[names[1]]) as archive:
        early = unpack(archive.read('AWAKEN_D.SCL'), MAIN)
        assert len(early) == 0x9F88
    space, space_info = read_space_file(archives[names[2]])
    assert space_info['origin'] == ORIGIN
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    origin, action, _ = read_entry(disk, b'ACTION  C')
    assert origin == ORIGIN and len(action) == 0xA000
    variants = []
    for name, raw, expected_head, expected_page in (
        ('SPACE.SCL:SPACE.C', space[:space_info['logical_length']], 0x9AB3, 0x9300),
        ('AWAKEN_D.SCL:SPACE.C', early, 0xA53E, 0x8F00),
        ('awk5.trd:SP.C', sp, 0x9BA0, 0x8F00),
        ('Awakenv02.trd:ACTION', action, 0x9BA1, 0x8F00),
    ):
        locations = locate(raw)
        assert (locations['head'], locations['queue_page']) == (expected_head, expected_page)
        assert raw[expected_head - ORIGIN:expected_head - ORIGIN + 2] == bytes(2)
        variants.append(dict(source=name, payload_sha256=sha256(raw).hexdigest(),
                             initial_pool=initial_queue_bytes(raw, ORIGIN, expected_page),
                             **locations, **check_cpu(raw, locations)))
    assert [row['actual_writes_inside_current_numeric_EYE_STP_range'] for row in variants] == [
        [], [], [0x9BA0], []]
    assert s3d[0x29B1:0x29C3] == bytes.fromhex('6F26C7DD7E00DD7500777DC60E32CCDC6FF9')
    assert s3d[0x29DF:0x29E7] == bytes.fromhex('3ACBDC26C7C340EA')
    assert s3d[0x1CCB:0x1CCD] == bytes(2)
    current_pool = (ROOT / 'Source/Action/Resources/InitialRenderQueuePool.bin').read_bytes()
    current_tail = (ROOT / 'Source/Action/Resources/RenderQueuePageTail.bin').read_bytes()
    assert (len(current_pool), len(current_tail)) == (252, 4)
    assert current_pool + current_tail == action[0x2F00:0x3000]
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                original_disk_sha256=manifest['sha256'],
                archive_sha256={name: archive_paths[name]['sha256'] for name in names},
                variants=variants, earlier_S3D_initial_pool=initial_queue_bytes(s3d, s3d_origin, 0xC700),
                earlier_S3D_empty_pool=check_s3d_empty_pool(s3d),
                physical_pool_and_tail_compared_in_ACTION=True,
                current_standalone_EYE_STP_roles_proved=False,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ArchivedRenderQueueHeadVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверено положение головы и свободного смещения очереди в четырёх машинных файлах')
