"""Проверка обоих байтов стоимости прыжка в AWAKEN_D.

Документация: ../../../Docs/ActionArchivedBodyContext.md#слово-дальности-в-awaken_d
"""
from collections import Counter
from hashlib import sha256
import json
from math import isqrt
import re
from zipfile import ZipFile

from CheckControlsAuthorDemoHyperJump import MAIN, unpack
from CheckMissionOfferArchivePresence import iter_packed_streams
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


class StationMemory(bytearray):
    observed_start = 0xBB13

    def __setitem__(self, address, value):
        if isinstance(address, int) and self.observed_start <= address < self.observed_start + 19:
            self.writes.append((self.registers[PC], address, value))
        return super().__setitem__(address, value)


def inspect_station_writer(scl):
    module = unpack(scl, 0x1C836)
    early = unpack(scl, 0x10B36)
    bank3 = unpack(scl, 0x29533)
    station_context = module[0x504F:0x5126]
    reset_context = bank3[0x32B1:0x3388]
    short_context = early[0xEA:0x1BF]
    assert [index for index, (a, b) in enumerate(zip(station_context, reset_context)) if a != b] == [16, 17, 18]
    assert short_context == reset_context[:0xC4] + reset_context[0xC6:]
    assert station_context[0xC4:0xC6] == bytes(2)
    codes = station_context[0xC6:]
    assert codes == bytes.fromhex('02 01 01 03 01 01 02 03 02 01 01 01 01 01 01 01 ff')
    assert early[0x1BF:0x1C1] == b'HR'

    origin, entry, end = 0x6A00, 0xD871, 0xD912
    original = bytes(origin) + module
    assert original[entry:0xD88D] == bytes.fromhex(
        'ed4b7dd7 ed5b66d7 cd8dd8 2806 2213bb c38eb2 2213bb 21bc6d c36ab2')
    assert original[0xD8DE:end] == bytes.fromhex(
        'e5 c5 cd2b2d c1 cd2b2d ef0438 c1 c5 cd2b2d c1 cd2b2d ef040f2838 '
        '3e03 cd282d ef0538 cda22d 60 69 7d b4 2005 2c 1802 67 6f 310000 c9')
    rom = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/48.rom').read_bytes()
    assert len(rom) == 0x4000
    offsets = ((0, 0), (1, 0), (1, 1), (2, 0), (2, 1), (3, 0), (4, 3), (5, 5),
               (100, 0), (255, 255), (768, 0), (768, 768), (1000, 1000), (300, 400),
               (-1, 0), (0, -2), (-4, 3), (4, -3), (-255, -255), (-768, 0), (0, -768))
    frames = []
    x, y = 0x4B39, 0x0620
    for dx, dy in offsets:
        memory = StationMemory(65536)
        memory[:len(rom)] = rom
        memory[origin:origin + len(module)] = module
        memory[0xD77D:0xD77F] = bytes((x & 255, y & 255))
        memory[0xD766:0xD768] = bytes((x >> 8, y >> 8))
        for address, value in ((0xE6F8, (x + dx) & 255), (0xE6FB, (x + dx) >> 8),
                               (0xE6F9, (y + dy) & 255), (0xE6FC, (y + dy) >> 8)):
            memory[address] = value
        memory[0xBB13:0xBB15] = bytes.fromhex('5a a5')
        assert memory[0xBB15:0xBB26] == codes
        cpu = Simulator(memory, dict(PC=entry, SP=0x5FFE, IY=0x5C3A))
        memory.registers = cpu.registers
        memory.writes = []
        square = dx * dx + dy * dy
        floor_distance = isqrt(square) // 3
        rounded = floor_distance + (4 * square >= 9 * (2 * floor_distance + 1) ** 2)
        expected = max(1, rounded) if square else 0
        writer, continuation = (0xD87E, 0xB28E) if square else (0xD884, 0xB26A)
        for steps in range(200000):
            if cpu.registers[PC] in (0xB28E, 0xB26A, 0x0008):
                break
            cpu.run()
        else:
            raise AssertionError((dx, dy, hex(cpu.registers[PC])))
        assert (cpu.registers[PC], cpu.registers[SP]) == (continuation, 0x5FFE)
        assert memory.writes == [(writer, 0xBB13, expected & 255), (writer, 0xBB14, expected >> 8)], (
            dx, dy, expected, memory.writes)
        assert memory[0xBB15:0xBB26] == codes
        frames.append(dict(dx=dx, dy=dy, expected=expected, steps=steps, writes=memory.writes,
                           next_PC=continuation))
    assert any(row['expected'] > 255 for row in frames)
    return dict(station_program_sha256=sha256(module).hexdigest(), ROM48_sha256=sha256(rom).hexdigest(),
                physical_stage_offsets=[0xEA, 0x504F, 0x32B1],
                context_prefix_lengths_before_codes=[0xC4, 0xC6, 0xC6],
                station_word_address=0xBB13, flight_word_address=DISTANCE, next_codes_address=0xBB15,
                code_bytes_unchanged=codes.hex(), station_entry=entry,
                station_code_hex=original[entry:end].hex(), profiles=frames)


def inspect_banked_map_writer(scl, flight, station):
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    bank = unpack(scl, 0x2C633)
    with ZipFile(archives / 'ArchiveCity53.zip') as archive:
        assert unpack(archive.read('CITY53.SCL'), 0x3D8EE) == bank
    origin, entry, end = 0xC000, 0xCE4D, 0xCEEE
    body = bank[entry - origin:end - origin]
    assert body[:0x1C] == bytes.fromhex(
        'ed4b56cd ed5b3fcd cd69ce 2806 22cdc0 c3d2f5 22cdc0 21c4c6 c373f3')
    prior_body = bytes.fromhex(station['station_code_hex'])
    operands = (2, 6, 9, 14, 17, 20, 23, 26, 32, 36, 43, 55, 59, 66, 81, 86, 93, 100, 107)
    relocated = bytearray(prior_body)
    for offset in operands:
        relocated[offset:offset + 2] = body[offset:offset + 2]
    assert relocated == body
    masked = {offset + part for offset in operands for part in (0, 1)}
    signature = re.compile(b''.join(b'.' if index in masked else re.escape(bytes((value,)))
                                    for index, value in enumerate(prior_body)), re.S)
    hits, counts = [], [0, 0, 0, 0]

    def visit(image, member, path):
        counts[len(path)] += 1
        hits.extend((member, path, match.start()) for match in signature.finditer(image))
        if len(path) < 3:
            for offset, _, expanded in iter_packed_streams(image):
                visit(expanded, member, (*path, offset))

    visit((ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes(), 'original.trd', ())
    for bundle in sorted(archives.glob('*.zip')):
        with ZipFile(bundle) as archive:
            for member in archive.namelist():
                if member.lower().endswith(('.trd', '.scl')):
                    visit(archive.read(member), member, ())
    assert counts[0:2] == [12, 144] and sum(counts[2:]) == 25
    assert hits == [('AWAKEN_D.SCL', (0x1C836,), 0x6E71), ('AWAKEN_D.SCL', (0x2C633,), 0xE4D),
                    ('CITY53.SCL', (0x3D8EE,), 0xE4D)]

    rom = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/48.rom').read_bytes()
    assert sha256(rom).hexdigest() == station['ROM48_sha256']
    imported = flight[0x6035:0x6040]
    forward = flight[0xA04E:0xA059]
    reverse = flight[0x9FDE:0x9FE9]
    assert imported == bytes.fromhex('210040 113092 010002 edb0')
    assert forward == bytes.fromhex('213092 1109c0 01c600 edb0')
    assert reverse == bytes.fromhex('113092 2109c0 01c600 edb0')
    station_data = unpack(scl, 0x1C836)[0x504F:0x524F]
    assert len(station_data) == 512 and station['code_bytes_unchanged'] == station_data[0xC6:0xD7].hex()
    frames = []
    x, y = 0x4B39, 0x0620
    for sample in station['profiles']:
        dx, dy, expected = sample['dx'], sample['dy'], sample['expected']
        memory = StationMemory(65536)
        memory[:len(flight)] = flight
        memory[:len(rom)] = rom
        memory[0x4000:0x4200] = station_data
        memory[origin:origin + len(bank)] = bank
        memory[0xCD56:0xCD58] = bytes((x & 255, y & 255))
        memory[0xCD3F:0xCD41] = bytes((x >> 8, y >> 8))
        for address, value in ((0xDF40, (x + dx) & 255), (0xDF43, (x + dx) >> 8),
                               (0xDF41, (y + dy) & 255), (0xDF44, (y + dy) >> 8)):
            memory[address] = value
        codes_in_map = bytes(memory[0xC0CF:0xC0E0])
        cpu = Simulator(memory, dict(PC=entry, SP=0x5FFE, IY=0x5C3A))
        memory.registers, memory.writes = cpu.registers, []
        cpu.run(start=0x6035, stop=0x6040)
        assert memory[0x9230:0x9430] == station_data
        memory.observed_start = 0xC0CD
        cpu.run(start=0xA04E, stop=0xA059)
        assert memory[0xC009:0xC0CF] == station_data[:0xC6]
        assert memory[0xC0CF:0xC0E0] == codes_in_map
        memory.writes.clear()
        writer, continuation = (0xCE5A, 0xF5D2) if expected else (0xCE60, 0xF373)
        cpu.registers[PC] = entry
        for steps in range(200000):
            if cpu.registers[PC] in (0xF5D2, 0xF373, 0x0008):
                break
            cpu.run()
        else:
            raise AssertionError((dx, dy, hex(cpu.registers[PC])))
        assert cpu.registers[PC] == continuation
        assert cpu.registers[SP] == 0x5FFE
        assert memory.writes == [(writer, 0xC0CD, expected & 255), (writer, 0xC0CE, expected >> 8)]
        assert memory[0xC0CF:0xC0E0] == codes_in_map
        cpu.run(start=0x9FDE, stop=0x9FE9)
        assert memory[0x9230:0x92F6] == memory[0xC009:0xC0CF]
        assert int.from_bytes(memory[DISTANCE:DISTANCE + 2], 'little') == expected
        assert memory[0x92F6:0x9307].hex() == station['code_bytes_unchanged']
        frames.append(dict(dx=dx, dy=dy, distance=expected, writes=memory.writes, writer_steps=steps,
                           writer_continuation=continuation, copied_flight_word=memory[DISTANCE:DISTANCE + 2].hex()))
    return dict(module_sha256=sha256(bank).hexdigest(), entry=entry, map_distance_word=0xC0CD,
                map_context=[0xC009, 0xC0CF], flight_context=[0x9230, 0x92F6],
                import_entry=0x6035, import_bytes=imported.hex(), forward_copy_entry=0xA04E,
                forward_copy_bytes=forward.hex(),
                reverse_copy_entry=0x9FDE, reverse_copy_pc=0x9FE7, reverse_copy_bytes=reverse.hex(),
                code_bytes_unchanged=True, profiles=frames,
                normalized_operand_offsets=operands, corpus_size_by_depth=counts, corpus_hits=hits)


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
    station_writer = inspect_station_writer(scl)
    return dict(passed=True, demo_scl_sha256=sha256(scl).hexdigest(),
                uncompressed_payload_sha256=sha256(raw_demo).hexdigest(),
                physical_prefix_offset=start - ORIGIN, runtime_prefix=ENTRY,
                prefix_bytes=expected_prefix.hex(), distance=DISTANCE, after_check=AFTER_CHECK,
                profiles=profiles, runs=sum(sum(row['outcomes'].values()) for row in profiles),
                station_writer=station_writer, banked_map_writer=inspect_banked_map_writer(scl, original, station_writer),
                original_prefix_steps=True, host_prepared_CPU_and_RAM=True,
                transfer_and_effect_executed=False, IRQ_executed=False,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/DemoDistanceWordVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"{result['runs']} комбинаций слова дальности AWAKEN_D проверено")
