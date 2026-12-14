"""Исторические фазовые и ракетные обращения к смещениям RAND.

Документация: ../../../Docs/ActionPanelPhysicalData.md#фазовое-использование-rand-в-четырёх-редакциях
"""
from hashlib import sha256
import json
from zipfile import ZipFile

from ArchivedSourceInventory import load_sources
from CheckActionArchivedFileEnd import read_space_file
from CheckControlsArchivedHyperEffect import read_entry
from CheckControlsAuthorDemoHyperJump import MAIN, unpack
from CheckStationFlightCycle import DISK, ROOT, payload
from skoolkit.simulator import Simulator
from skoolkit.simutils import A, PC, SP, get_registers


def archive_examples():
    sources = load_sources()[0]
    examples = []
    contexts = (('OBJGENERa', 923, ('ALFA', 'RAND', 'BETA', 'RAND+1')),
                ('BRAINPROa', 1025, ('RAND', 'EYEA_+1', 'RAND+1')))
    for name, start, symbols in contexts:
        source = next(row for row in sources if row['member'] == 'awk1.trd' and row['name'] == name)
        lines = source['content'].split(b'\r')[start - 1:start - 1 + len(symbols)]
        for line, symbol in zip(lines, symbols, strict=True):
            assert symbol.encode('ascii') in line and line.startswith(bytes.fromhex('068C05200683'))
        examples.append(dict(file=name, first_line=start, symbols_in_order=symbols,
                             records_hex=[line.hex() for line in lines]))
    return examples


def run_prefix(data, offset, expected_destinations):
    pc = 0x6000 + offset
    prefix = data[offset:offset + 20]
    present = tuple(int.from_bytes(prefix[pos:pos + 2], 'little') for pos in (4, 12, 18))
    assert present == expected_destinations
    canonical = bytearray(prefix)
    for pos in (4, 12, 18):
        canonical[pos:pos + 2] = bytes(2)
    assert canonical == bytes.fromhex('DD7E0D 320000 DD7E0E C680 320000 DD7E0F 320000')
    # Исполняется только общий префикс, относительные адреса вызывающих не подменяются.
    memory = bytearray(0x10000)
    memory[pc:pc + len(prefix)] = prefix
    original = memory[:]
    cpu = Simulator(memory)
    record = 0x5100
    for case in range(256):
        inputs = (case, case ^ 0x53, (case * 5 + 0xA7) & 255)
        memory[record + 13:record + 16] = bytes(inputs)
        expected = original[:]
        expected[record + 13:record + 16] = bytes(inputs)
        for dest, result in zip(present, (inputs[0], (inputs[1] + 0x80) & 255, inputs[2]), strict=True):
            memory[dest] = result ^ 0xFF
            expected[dest] = result
        cpu.registers[:] = get_registers(dict(PC=pc, IX=record, SP=0x5FFE), None, False)
        cpu.run(pc, pc + len(prefix))
        assert cpu.registers[PC] == pc + len(prefix) and cpu.registers[SP] == 0x5FFE
        assert cpu.registers[A] == inputs[2] and memory == expected
    return dict(file_offset=offset, output_operands=present, prefix=prefix.hex(), tested_inputs_per_field=256)


def inspect():
    base = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    space, metadata = read_space_file(base / 'ArchiveAwakenSpace.zip')
    with ZipFile(base / 'ArchiveAwakenAuthor.zip') as archive:
        demo = unpack(archive.read('AWAKEN_D.SCL'), MAIN)
    with ZipFile(base / 'ArchiveAwakenSources.zip') as archive:
        origin, sp, _ = read_entry(archive.read('awk5.trd'), b'SP      C')
    assert metadata['origin'] == origin == 0x6000
    current = payload(17)
    profiles = (('SPACE.SCL:SPACE.C', space, 0x1764, (0xFE64, 0xFE6E, 0xFE7B)),
                ('AWAKEN_D.SCL:SPACE.C', demo, 0x081B, (0xFCD7, 0xFCE1, 0xFCEE)),
                ('awk5.trd:SP.C', sp, 0x96B9, (0xB0D0, 0xB0DA, 0xB0E7)),
                ('Awakenv02:ACTION', current, 0x96D0, (0xB045, 0xB04F, 0xB05C)))
    results = [dict(copy=name, sha256=sha256(data).hexdigest(), **run_prefix(data, offset, targets))
               for name, data, offset, targets in profiles]
    # В ракетном префиксе байт #0D читается у ракеты и передаётся цели, а #0E здесь не читается.
    assert sp[0x9592:0x9598] == current[0x9589:0x958F] == bytes.fromhex('DD7E0D FD7715')
    return dict(passed=True, disk_sha256=sha256(DISK).hexdigest(), profiles=results,
                phase_runs=4 * 256, author_examples=archive_examples(),
                rocket_copy_offsets=dict(archived=0x9592, current=0x9589, bytes='dd7e0dfd7715'),
                player_panel_consumer_proved=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ArchivedRandPhaseRolesVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверено 1024 фазовых префикса в четырёх редакциях и две команды переноса связи ракеты')
