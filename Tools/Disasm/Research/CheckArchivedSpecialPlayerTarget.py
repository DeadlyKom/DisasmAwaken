"""Полная специальная ветвь цели PLAYER в четырёх редакциях.

Документация: ../../../Docs/ActionPanelPhysicalData.md#отдельный-выбор-player-в-четырёх-редакциях
"""
from hashlib import sha256
import json
from zipfile import ZipFile

from CheckActionArchivedFileEnd import read_space_file
from CheckControlsArchivedHyperEffect import read_entry
from CheckControlsAuthorDemoHyperJump import MAIN, unpack
from CheckStationFlightCycle import DISK, ROOT, payload
from skoolkit.simulator import Simulator
from skoolkit.simutils import A, B, C, D, E, F, H, L, PC, SP, IYh, IYl, get_registers


ORIGIN = 0x6000
OPERANDS = (16, 20, 24, 28, 34, 41, 45)


class PanelWatch(bytearray):
    def __init__(self, source, player):
        super().__init__(source)
        self.player = player
        self.panel_reads = []

    def __getitem__(self, address):
        if isinstance(address, int) and self.player <= address < self.player + 21:
            self.panel_reads.append(address)
        return super().__getitem__(address)


def trace_branch(raw, entry, player, record, destinations):
    memory = PanelWatch(bytes(ORIGIN) + raw, player)
    bounds = slice(entry, entry + 49)
    selected = memory[bounds]
    limits = tuple(int.from_bytes(selected[pos:pos + 2], 'little') for pos in OPERANDS)
    assert limits == (*destinations, player)
    template = bytearray(selected)
    for pos in OPERANDS:
        template[pos:pos + 2] = bytes(2)
    assert template == bytes.fromhex('FD210000 DD7E0B FE1A 2026 010000 ED430000 ED430000 ED430000 ED430000'
                                    ' 21B0FF 220000 11FFFF ED530000 FD210000 A7 C9')
    stack = 0x5FFE
    memory[stack:stack + 2] = bytes.fromhex('FF3F')
    baseline = bytes(memory)
    cpu = Simulator(memory)
    for target in range(256):
        memory[:] = baseline
        memory[record + 0x0B] = target
        cpu.registers[:] = get_registers(dict(PC=entry, SP=stack, IX=record, IY=0xAFFF,
                                             BC=0x1245, DE=0x2345, HL=0x3456), None, False)
        take = target == 0x1A
        stop = 0x3FFF if take else entry + len(selected)
        memory.panel_reads.clear()
        for _ in range(20):
            if cpu.registers[PC] == stop:
                break
            cpu.run()
        assert cpu.registers[PC] == stop and not memory.panel_reads
        assert cpu.registers[SP] == stack + (2 if take else 0)
        assert cpu.registers[IYh] << 8 | cpu.registers[IYl] == (player if take else 0)
        expected = bytearray(baseline)
        expected[record + 0x0B] = target
        if take:
            assert tuple(cpu.registers[index] for index in (H, L, D, E, B, C, A, F)) == (
                0xFF, 0xB0, 0xFF, 0xFF, 0, 0, 0x1A, 0x18)
            for dest, value in zip(destinations, ('0000', '0000', '0000', '0000', 'B0FF', 'FFFF'), strict=True):
                expected[dest:dest + 2] = bytes.fromhex(value)
        assert memory == expected
    return dict(entry=entry, player=player, ordinary_object_base=record, special_code=0x1A,
                alternate_branch_entry=entry + len(selected), written_words=destinations,
                compared_codes=256, panel_reads_in_prefix=0,
                initial_panel=baseline[player:player + 21].hex())


def inspect():
    base = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    space, old_metadata = read_space_file(base / 'ArchiveAwakenSpace.zip')
    with ZipFile(base / 'ArchiveAwakenAuthor.zip') as archive:
        demo = unpack(archive.read('AWAKEN_D.SCL'), MAIN)
    with ZipFile(base / 'ArchiveAwakenSources.zip') as archive:
        origin, sp, _ = read_entry(archive.read('awk5.trd'), b'SP      C')
    assert old_metadata['origin'] == origin == ORIGIN
    cases = (
        ('SPACE.SCL:SPACE.C', space, 0xFA65, 0xA440, 0xA100, (0xE491, 0xCBB1, 0xCC1E, 0xCC90, 0xE3D3, 0xE3B1)),
        ('AWAKEN_D.SCL:SPACE.C', demo, 0xF7F9, 0xAE80, 0xA800, (0xE3C7, 0xCBB1, 0xCC1E, 0xCC90, 0xE2D6, 0xE2B4)),
        ('awk5.trd:SP.C', sp, 0xE7A5, 0xA880, 0xA200, (0xD9B8, 0xAFD3, 0xAFE1, 0xAFF4, 0xD7C6, 0xD7A4)),
        ('Awakenv02:ACTION', payload(17), 0xE794, 0xA780, 0xA100, (0xD9B6, 0xAF48, 0xAF56, 0xAF69, 0xD7C4, 0xD7A2)),
    )
    copies = [dict(copy=name, sha256=sha256(raw).hexdigest(), **trace_branch(raw, entry, player, record, targets))
              for name, raw, entry, player, record, targets in cases]
    panels = [bytes.fromhex(row['initial_panel']) for row in copies]
    assert [index for index in range(21) if panels[0][index] != panels[3][index]] == [0x0A, 0x0F]
    assert [index for index in range(21) if panels[1][index] != panels[3][index]] == [0x0F]
    assert panels[2] == panels[3]
    return dict(passed=True, disk_sha256=sha256(DISK).hexdigest(), copies=copies,
                test_cases=4 * 256, branch_after_non_special_entry_executed=False,
                known_player_fields_preserved=True, independent_player_data_usage_proved=False,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ArchivedSpecialPlayerTargetVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверено 1024 вызова выбора PLAYER и начальные поля четырёх редакций')
