"""Младший байт второго слова срока при генерации и принятии заказа STAT.C.

Документация: ../../../Docs/StationArchivedJobs.md#младший-байт-второго-слова-срока-в-statc
"""
from hashlib import sha256
import json
from zipfile import ZipFile

from CheckArchivedDeliveryOrder import ACCEPTED, AVAILABLE, ORIGIN, PACKED, unpack
from CheckStationFlightCycle import DISK, ROOT
from skoolkit.simulator import Simulator
from skoolkit.simutils import F, PC, SP, get_registers


OFFER_BYTE, ORDER_BYTE = AVAILABLE + 6, ACCEPTED + 6
WATCHED = {OFFER_BYTE, ORDER_BYTE}


class WatchedMemory(bytearray):
    recording = False

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if self.recording and isinstance(address, int) and address in WATCHED:
            self.accesses.append(('read', self.registers[PC], address, value))
        return value

    def __setitem__(self, address, value):
        if self.recording and isinstance(address, int) and address in WATCHED:
            self.accesses.append(('write', self.registers[PC], address, value))
        super().__setitem__(address, value)


def inspect():
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    with ZipFile(archives / 'ArchiveAwakenAuthor.zip') as archive:
        scl = archive.read('AWAKEN_D.SCL')
    source = unpack(scl, PACKED)
    assert len(source) == 0x926B and scl[0x20CC0:0x20CCD] == b'STAT.C  C\x00\x6a\x6b\x92'
    rom = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    baseline = bytearray(0x10000)
    baseline[:0x4000] = rom
    baseline[ORIGIN:ORIGIN + len(source)] = source
    baseline[0x5FFE:0x6000] = bytes.fromhex('ff3f')
    assert baseline[0xBA4F:0xBA53] == bytes.fromhex('22011010')
    assert baseline[AVAILABLE:AVAILABLE + 160] == bytes(160)
    assert baseline[ACCEPTED:ACCEPTED + 64] == (b'\xFF' + bytes(15)) * 4
    for pc, encoded in ((0x9F77, 'c52a4fba'), (0xA0B5, 'dd7e0b8527dd7707'), (0x9E9F, 'edb0'), (0x8231, 'dd6e06')):
        raw = bytes.fromhex(encoded)
        assert baseline[pc:pc + len(raw)] == raw

    memory = WatchedMemory(baseline)
    cpu = Simulator(memory)
    memory.registers = cpu.registers

    def run(start, stop, limit, **registers):
        cpu.registers[:] = get_registers(dict(PC=start, SP=0x5FFE, **registers), None, False)
        memory.accesses = []
        memory.recording = True
        try:
            for step in range(limit):
                if cpu.registers[PC] == stop:
                    return step, list(memory.accesses)
                cpu.run()
            raise AssertionError((hex(start), hex(cpu.registers[PC]), hex(stop)))
        finally:
            memory.recording = False

    expected_record = bytes.fromhex('374c22e3220100672201991084092101')
    reference = None
    generated_steps, expired = set(), []
    for value in range(256):
        memory[:] = baseline
        memory[OFFER_BYTE] = value
        steps, accesses = run(0x9F77, 0x3FFF, 100000, IX=AVAILABLE)
        assert not accesses and cpu.registers[SP] == 0x6000
        generated_steps.add(steps)
        expected = expected_record[:6] + bytes((value,)) + expected_record[7:]
        assert bytes(memory[AVAILABLE:AVAILABLE + 16]) == expected
        normalized = bytearray(memory)
        normalized[OFFER_BYTE] = 0
        state = (bytes(normalized), tuple(cpu.registers))
        if reference is None:
            reference = state
        assert state == reference

        memory[0xBA62:0xBA64] = bytes((0, 0xFF))
        _, accesses = run(0x9E6F, 0x9EA9, 60)
        assert accesses == [('read', 0x9E9F, OFFER_BYTE, value), ('write', 0x9E9F, ORDER_BYTE, value)]
        assert bytes(memory[ACCEPTED:ACCEPTED + 16]) == expected and memory[OFFER_BYTE] == value

        memory[0xBA4F:0xBA53] = expected[4:6] + bytes.fromhex('8067')
        _, accesses = run(0x8221, 0x3FFF, 30, IX=ACCEPTED)
        assert accesses == [('read', 0x8231, ORDER_BYTE, value)]
        assert bool(cpu.registers[F] & 1) == (value < 0x80) and cpu.registers[SP] == 0x6000
        if cpu.registers[F] & 1:
            expired.append(value)
    assert expired == list(range(0x80)) and len(generated_steps) == 1
    return dict(passed=True, current_disk_sha256=sha256(DISK).hexdigest(), STAT_C_sha256=sha256(source).hexdigest(),
                BASIC_ROM_sha256=sha256(rom).hexdigest(), profiles=256, generated_instructions=generated_steps.pop(),
                initial_zero_case_offer=expected_record.hex(), generation_entry=0x9F77, acceptance_copy=0x9E9F,
                offer_low_byte=OFFER_BYTE, accepted_low_byte=ORDER_BYTE, expiry_reader=0x8231,
                expiry_clock=[0x0122, 0x6780], expired_count=len(expired), expired_low_range=[0, 0x7F],
                all_other_RAM_and_registers_equal_after_generation=True, original_generator_and_acceptance_code=True,
                current_MissionOffer_same_role_proved=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ArchivedJobDeadlineByteVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены генерация, принятие и срок заказа для всех 256 значений байта +06')
