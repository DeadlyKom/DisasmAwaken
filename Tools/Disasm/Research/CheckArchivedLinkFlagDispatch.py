"""Выбор ветви LinkFlags в четырёх редакциях.

Документация: ../../../Docs/ActionLinkFlagWrites.md#выбор-ветви-в-четырёх-машинных-редакциях
"""
from zipfile import ZipFile

from CheckActionArchivedFileEnd import read_space_file
from CheckControlsArchivedHyperEffect import read_entry
from CheckControlsAuthorDemoHyperJump import MAIN, unpack
from CheckStationFlightCycle import ROOT, payload
from skoolkit.simulator import Simulator
from skoolkit.simutils import PC, get_registers


def check_dispatch(data, entry, clear, ordinary, bit1, ordinary_field, ordinary_limit, bit1_limit):
    memory = bytearray(0x10000)
    window = data[entry - 0x6000:bit1 - 0x6000 + 5]
    memory[entry:entry + len(window)] = window
    assert entry + 12 == ordinary
    assert memory[entry:ordinary] == (
        bytes.fromhex('DD7E0C A7 CA') + clear.to_bytes(2, 'little')
        + bytes.fromhex('CB4F C2') + bit1.to_bytes(2, 'little')
    )
    assert memory[ordinary:ordinary + 5] == bytes((0xDD, 0x7E, ordinary_field, 0xFE, ordinary_limit))
    assert memory[bit1:bit1 + 5] == bytes((0xDD, 0x7E, 0x12, 0xFE, bit1_limit))
    assert data[clear - 0x6000:clear - 0x6000 + 4] == bytes.fromhex('DD360C00')

    record = 0xA100
    initial = get_registers(dict(PC=entry, IX=record, SP=0xBFFE, AF=0x5ACF), None, False)
    stops = {clear, ordinary + 5, bit1 + 5}
    cpu = Simulator(memory)

    def trace(flags, value):
        memory[record + 0x0C] = flags
        memory[record + ordinary_field] = value
        memory[record + 0x12] = value
        cpu.registers[:] = initial
        addresses = []
        while cpu.registers[PC] not in stops:
            assert len(addresses) < 7
            addresses.append(cpu.registers[PC])
            cpu.run()
        return tuple(addresses), tuple(cpu.registers)

    reference = {(flags, value): trace(flags, value) for flags in range(32) for value in range(256)}
    for flags in range(256):
        folded = (flags & 15) | (16 if flags & 0xF0 else 0)
        expected = bit1 + 5 if flags & 2 else ordinary + 5 if flags else clear
        for value in range(256):
            outcome = trace(flags, value)
            assert outcome[1][PC] == expected, (hex(entry), flags, value)
            assert outcome == reference[folded, value], (hex(entry), flags, value)


def verify():
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    space, metadata = read_space_file(archives / 'ArchiveAwakenSpace.zip')
    with ZipFile(archives / 'ArchiveAwakenAuthor.zip') as archive:
        demo = unpack(archive.read('AWAKEN_D.SCL'), MAIN)
    with ZipFile(archives / 'ArchiveAwakenSources.zip') as archive:
        origin, sp, _ = read_entry(archive.read('awk5.trd'), b'SP      C')
    assert metadata['origin'] == origin == 0x6000
    profiles = (
        (space, 0xF677, 0xF6E9, 0xF683, 0xF69B, 0x0B, 0x1A, 0x10),
        (demo, 0xF380, 0xF449, 0xF38C, 0xF3ED, 0x12, 0x12, 0x12),
        (sp, 0xF742, 0xF82C, 0xF74E, 0xF7AF, 0x12, 0x12, 0x12),
        (payload(17), 0xF759, 0xF843, 0xF765, 0xF7C6, 0x12, 0x12, 0x12),
    )
    for profile in profiles:
        check_dispatch(*profile)
    print(f'Проверено {len(profiles) * 256 * 256} сочетаний в четырёх редакциях')


if __name__ == '__main__':
    verify()
