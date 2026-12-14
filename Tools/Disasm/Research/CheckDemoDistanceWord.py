"""Проверка обоих байтов стоимости прыжка в AWAKEN_D.

Документация: ../../../Docs/ActionArchivedBodyContext.md#слово-дальности-в-awaken_d
"""
from collections import Counter
from hashlib import sha256
import json
from zipfile import ZipFile

from CheckControlsAuthorDemoHyperJump import MAIN, unpack
from CheckStationFlightCycle import ROOT
from skoolkit.simulator import Simulator
from skoolkit.simutils import PC, SP, get_registers


ORIGIN, RELOCATION = 0x6000, 0x2D3
ENTRY, AFTER_CHECK, OUTER_RETURN = 0x71A9, 0x71C2, 0x3FFF
FUEL, DISTANCE = 0x9261, 0x92F4


class ReadingMemory(bytearray):
    def __getitem__(self, address):
        value = super().__getitem__(address)
        if isinstance(address, int) and address in (FUEL, FUEL + 1, DISTANCE, DISTANCE + 1):
            self.reads.append((self.registers[PC], address, value))
        return value


def inspect():
    archive_path = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenAuthor.zip'
    with ZipFile(archive_path) as archive:
        scl = archive.read('AWAKEN_D.SCL')
    raw_demo = unpack(scl, MAIN)
    original = bytes(ORIGIN) + raw_demo
    expected_prefix = bytes.fromhex(
        '2a6192 1e00 7c a7 2004 1e01 7d 1f a7 c8 4f 2af492 7c a7 c0 79 bd d8')
    start, end = ENTRY + RELOCATION, AFTER_CHECK + RELOCATION
    assert original[start:end] == expected_prefix
    assert original[DISTANCE:DISTANCE + 2] == bytes(2)
    memory = ReadingMemory(65536)
    memory[ENTRY:AFTER_CHECK] = original[start:end]
    memory[0xBFFE:0xC000] = OUTER_RETURN.to_bytes(2, 'little')
    cpu = Simulator(memory)
    memory.registers = cpu.registers
    initial = get_registers(dict(PC=ENTRY, SP=0xBFFE, AF=0xFF01), None, False)
    profiles = []
    for fallback, preferred in ((0, 0), (1, 0), (2, 0), (14, 0), (255, 0),
                                (255, 1), (255, 7), (0, 128), (0, 255)):
        memory[FUEL:FUEL + 2] = bytes((fallback, preferred))
        available = preferred or fallback // 2
        low_values = {0, 1, 127, 128, 255, available}
        if 0 < available:
            low_values.add(available - 1)
        if available < 255:
            low_values.add(available + 1)
        outcomes = Counter()
        for low in sorted(low_values):
            for high in range(256):
                memory[DISTANCE:DISTANCE + 2] = bytes((low, high))
                memory.reads = []
                cpu.registers[:] = initial
                for _ in range(24):
                    if cpu.registers[PC] in (AFTER_CHECK, OUTER_RETURN):
                        break
                    cpu.run()
                else:
                    raise AssertionError((fallback, preferred, low, high, cpu.registers[PC]))
                allowed = available != 0 and high == 0 and low <= available
                assert cpu.registers[PC] == (AFTER_CHECK if allowed else OUTER_RETURN)
                assert cpu.registers[SP] == (0xBFFE if allowed else 0xC000)
                reads = [(ENTRY, FUEL, fallback), (ENTRY, FUEL + 1, preferred)]
                if available:
                    reads.extend(((0x71B9, DISTANCE, low), (0x71B9, DISTANCE + 1, high)))
                assert memory.reads == reads
                cause = ('accepted' if allowed else 'empty_fuel' if not available
                         else 'high_distance_byte' if high else 'low_byte_over_available')
                outcomes[cause] += 1
        profiles.append(dict(fallback=fallback, preferred=preferred, available=available,
                             low_values=sorted(low_values), high_values=256, outcomes=dict(outcomes)))
    return dict(passed=True, demo_scl_sha256=sha256(scl).hexdigest(),
                uncompressed_payload_sha256=sha256(raw_demo).hexdigest(),
                physical_prefix_offset=start - ORIGIN, runtime_prefix=ENTRY,
                prefix_bytes=expected_prefix.hex(), distance=DISTANCE, after_check=AFTER_CHECK,
                profiles=profiles, runs=sum(sum(row['outcomes'].values()) for row in profiles),
                original_prefix_steps=True, host_prepared_CPU_and_RAM=True,
                transfer_and_effect_executed=False, IRQ_executed=False,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/DemoDistanceWordVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"{result['runs']} комбинаций слова дальности AWAKEN_D проверено")
