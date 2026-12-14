"""Контекстные биты ReuseByte в распакованном AWAKEN_D и исходном ACTION.

Документация: ../../../Docs/ActionObjectRecords.md#разряды-reusebyte-в-awaken_d
"""
from hashlib import sha256
import json
from zipfile import ZipFile

from CheckActionParameterActivation import flat_action
from CheckControlsAuthorDemoHyperJump import MAIN, unpack
from CheckStationFlightCycle import DISK, ROOT
from skoolkit.simulator import Simulator
from skoolkit.simutils import A, F, PC, SP, get_registers


ORIGIN = 0x6000
RECORD_IX, RECORD_IY = 0xA7C0, 0xA800
STACK = 0xBFFE


def execute(sim, start, exits):
    sim.registers[:] = get_registers(dict(PC=start, SP=STACK, IX=RECORD_IX, IY=RECORD_IY,
                                         AF=0x5C81), None, False)
    for _ in range(25):
        if sim.registers[PC] in exits:
            assert sim.registers[SP] == STACK
            return sim.registers[PC]
        sim.run()
    raise AssertionError((hex(start), hex(sim.registers[PC])))


def inspect():
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    with ZipFile(archives / 'ArchiveAwakenAuthor.zip') as archive:
        scl = archive.read('AWAKEN_D.SCL')
    demo_raw = unpack(scl, MAIN)
    old = bytearray(bytes(ORIGIN) + demo_raw)
    new = bytearray(flat_action())
    encoded = (
        (old, 0xF601, 'fd360180 fd360000 fdcb1866 cae3f5 cd26fe'),
        (new, 0xF02D, 'fdcb1866 cd3df0 ca03f0 cd29ea'),
        (new, 0xF03D, 'fd360180 fd360000 fd3618ff c9'),
        (old, 0xF630, 'ddcb1896 c3f9fe'),
        (new, 0xF068, 'fdcb1896 c394f3'),
        (old, 0xFA99, 'ddcb185e 3e0a 2802 3e32 c3f7a3'),
        (new, 0xF273, 'ddcb185e 3e0a 2802 3e32'),
    )
    for memory, pc, pattern in encoded:
        raw = bytes.fromhex(pattern)
        assert memory[pc:pc + len(raw)] == raw
    old_cpu, new_cpu = Simulator(old), Simulator(new)
    for value in range(256):
        for memory, cpu, start, branched, stays, final in (
                (old, old_cpu, 0xF601, 0xF5E3, 0xF610, value),
                (new, new_cpu, 0xF02D, 0xF003, 0xF037, 0xFF)):
            memory[RECORD_IY:RECORD_IY + 2] = bytes.fromhex('6423')
            memory[RECORD_IY + 0x18] = value
            reached = execute(cpu, start, (branched, stays))
            assert reached == (stays if value & 0x10 else branched)
            assert bool(cpu.registers[F] & 0x40) == (not value & 0x10)
            assert memory[RECORD_IY:RECORD_IY + 2] == bytes.fromhex('0080')
            assert memory[RECORD_IY + 0x18] == final
        for memory, cpu, start, stop, owner in (
                (old, old_cpu, 0xF630, 0xF634, RECORD_IX),
                (new, new_cpu, 0xF068, 0xF06C, RECORD_IY)):
            memory[RECORD_IX + 0x18] = memory[RECORD_IY + 0x18] = value
            execute(cpu, start, (stop,))
            assert memory[RECORD_IX + 0x18] == (value & 0xFB if owner == RECORD_IX else value)
            assert memory[RECORD_IY + 0x18] == (value & 0xFB if owner == RECORD_IY else value)
        for memory, cpu, start, stop in (
                (old, old_cpu, 0xFA99, 0xFAA3), (new, new_cpu, 0xF273, 0xF27D)):
            memory[RECORD_IX + 0x18] = value
            execute(cpu, start, (stop,))
            assert cpu.registers[A] == (0x32 if value & 8 else 0x0A)
            assert memory[RECORD_IX + 0x18] == value
    return dict(passed=True, disk_sha256=sha256(DISK).hexdigest(),
                demo_scl_sha256=sha256(scl).hexdigest(), demo_payload_sha256=sha256(demo_raw).hexdigest(),
                runs=6 * 256, resolved_bits=[2, 3, 4], upper_bits_tested_but_roles_not_assigned=[5, 6, 7],
                old_effect_branch=0xF610, current_effect_branch=0xF037,
                old_releases_first_word_and_keeps_reuse_byte=True,
                current_releases_first_word_and_writes_reuse_FF=True,
                old_res2_register='IX', current_res2_register='IY', initial_effect_reserve=[10, 50],
                verified_instruction_prefixes=[dict(copy='AWAKEN_D' if memory is old else 'ACTION',
                                                    PC=pc, raw=pattern) for memory, pc, pattern in encoded],
                external_effects_and_IRQ_executed=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/DemoReuseByteRolesVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверено шесть префиксов с каждым из 256 значений ReuseByte')
