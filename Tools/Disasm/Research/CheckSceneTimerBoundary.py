"""Поля сцены в последней секунде и при остановке ENGINE.

Документация: ../../../Docs/Scene1PixelPairs.md#последняя-секунда-и-остановка-engine
"""
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

from CheckArchiveEngineSource import ARCHIVE, ROOT, compare_source
from CheckArchiveResidualSpriteCode import check as boot_check
from CheckBankStripArchiveConsumer import ArchivePorts, ExtendedMemory
from CheckMusic import Simulator, get_registers
from skoolkit.simutils import HALT, IFF, PC, SP, T


FIELDS = (0x4A51, 0x4A52, 0x4A56)
SECONDS, TICKS = 0x4C8A, 0x4C8B


class WaitWindowObserved(Exception):
    pass


class SceneFieldsMemory(ExtendedMemory):
    observed_cpu = None

    def __init__(self):
        super().__init__()
        self.accesses = []

    def watch(self, kind, address, value):
        if self.observed_cpu is None or not isinstance(address, int):
            return
        physical_address = address
        if address >= 0xC000 and self.memory[3] is self.banks[5]:
            physical_address -= 0x8000
        if physical_address in FIELDS:
            self.accesses.append((kind, self.observed_cpu.registers[PC], address, physical_address, value))

    def __getitem__(self, address):
        value = super().__getitem__(address)
        self.watch('read', address, value)
        return value

    def __setitem__(self, address, value):
        self.watch('write', address, value)
        super().__setitem__(address, value)


def check_observer():
    memory = SceneFieldsMemory()
    cpu = Simulator(memory)
    memory.cpu = cpu
    memory[0x4100], memory[0x4101] = 0x7E, 0x77  # LD A,(HL) и LD (HL),A
    observed = 0
    for physical in FIELDS:
        memory[physical] = 0x91
        for page, address, expected in ((0x10, physical, True),
                                        (0x15, physical + 0x8000, True),
                                        (0x10, physical + 0x8000, False)):
            memory.out7ffd(page)
            cpu.registers[:] = get_registers(dict(PC=0x4100, HL=address), None, False)
            memory.accesses.clear()
            memory.observed_cpu = cpu
            cpu.run(0x4100, 0x4102)
            memory.observed_cpu = None
            wanted = [(kind, pc, address, physical, 0x91)
                      for kind, pc in (('read', 0x4100), ('write', 0x4101))] if expected else []
            assert memory.accesses == wanted
            observed += len(wanted)
    return observed


def observe(snapshot, fields):
    memory = SceneFieldsMemory()
    for bank, saved in zip(memory.banks, snapshot['banks'], strict=True):
        bank[:] = saved
    memory.roms = tuple(bytearray(rom) for rom in snapshot['roms'])
    memory.out7ffd(snapshot['page'])
    cpu = Simulator(memory)
    memory.cpu = cpu
    cpu.registers[:] = snapshot['registers']
    regs = cpu.registers
    ports = ArchivePorts(memory)
    cpu.set_tracer(ports)
    for address, value in zip(FIELDS, fields, strict=True):
        memory[address] = value
    memory[SECONDS], memory[TICKS] = 1, 1
    frames = []
    for frame in range(1, 52):
        # Прыжок начинается в уже идущем обычном кадровом цикле при отображаемом 00.
        ports.menu_key = (0xFBFE, 2) if 9 <= frame <= 40 else None
        assert (regs[PC], regs[SP], regs[IFF]) == (0x4030, 0x6000, 1)
        regs[T] = (regs[T] // cpu.frame_duration + 1) * cpu.frame_duration
        trace = sha256()
        updated = sampled = False
        displayed_offset = None
        memory.observed_cpu = cpu
        try:
            assert cpu.accept_interrupt(regs, memory, 0x4048)
            for count in range(500000):
                pc = regs[PC]
                trace.update(pc.to_bytes(2, 'little') + bytes((memory.o7ffd,)))
                if pc == 0x4A5C:
                    updated = True
                if pc == 0x4659:
                    sampled = True
                if pc == 0x4974:
                    assert displayed_offset is None
                    displayed_offset = memory[0x4A55]
                cpu.run()
                completed_frame = displayed_offset is not None and regs[PC] == 0x4030
                if completed_frame or (regs[PC] == 0x4A83 and regs[HALT]):
                    break
            else:
                raise AssertionError((frame, hex(regs[PC]), regs[SP]))
        finally:
            memory.observed_cpu = None
        assert updated and memory[SECONDS] == 0
        assert not memory.accesses
        assert tuple(memory[address] for address in FIELDS) == fields
        if frame <= 50:
            assert sampled and (regs[PC], regs[SP], regs[IFF], regs[HALT]) == (0x4030, 0x6000, 1, 0)
            assert displayed_offset is not None and memory[TICKS] == 51 - frame
        else:
            assert not sampled and (regs[PC], regs[SP], regs[IFF], regs[HALT]) == (0x4A83, 0x462B, 0, 1)
            assert displayed_offset is None and memory[TICKS] == 50
            assert bytes(memory[0x462B:0x462D]) == b'\x59\x46'
            assert bytes(memory[0x4669:0x466B]) == b'\xFE\x5F'
            assert bytes(memory[0x5FFE:0x6000]) == b'\x30\x40'
        output = [bytearray(bank) for bank in memory.banks]
        for address in FIELDS:
            output[5][address - 0x4000] = 0
        frames.append(dict(frame=frame, key=ports.menu_key, instructions=count + 1,
                           displayed_VerticalOffset=displayed_offset, seconds=memory[SECONDS], ticks=memory[TICKS],
                           PC=regs[PC], SP=regs[SP], IFF=regs[IFF], sampled_input=sampled,
                           path_sha256=trace.hexdigest(),
                           normalized_all_RAM_sha256=sha256(b''.join(output)).hexdigest(),
                           registers=list(regs)))
    offsets = {row['displayed_VerticalOffset'] for row in frames[:-1]}
    assert offsets == {0, 5, 7, 11}, offsets
    regs[T] = (regs[T] // cpu.frame_duration + 1) * cpu.frame_duration
    halt = cpu.opcodes[0x76]
    samples = 0

    def bounded_halt():
        nonlocal samples
        if samples == 16:
            raise WaitWindowObserved
        samples += 1
        halt()

    cpu.opcodes[0x76] = bounded_halt
    try:
        with patch.object(cpu, 'accept_interrupt', side_effect=AssertionError('IRQ после DI')):
            try:
                cpu.run(stop=0x4030, interrupts=True)
            except WaitWindowObserved:
                pass
        assert samples == 16
    finally:
        cpu.opcodes[0x76] = halt
    assert (regs[PC], regs[SP], regs[IFF], regs[HALT]) == (0x4A83, 0x462B, 0, 1)
    return frames


def inspect():
    raw = (ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()
    assert compare_source(raw) == (1325, 653)
    assert raw[0xA82:0xA84] == bytes.fromhex('F3 76')
    controls = check_observer()
    snapshots = []
    parent = ROOT / 'Tools/Disasm/Reports/ArchiveResidualSpriteCodeVerification.json'
    previous = parent.read_bytes()
    write_text = Path.write_text

    def preserve_report(path, data, *args, **kwargs):
        return len(data) if path == parent else write_text(path, data, *args, **kwargs)

    with patch.object(Path, 'write_text', preserve_report):
        boot = boot_check(engine_snapshot_observer=snapshots.append)
    assert parent.read_bytes() == previous
    assert len(snapshots) == 1 and boot['passed']
    snapshot = snapshots[0]
    original = tuple(snapshot['banks'][5][address - 0x4000] for address in FIELDS)
    assert original == (203, 0, 0)
    changed = (0xE2, 0xC7, 0x5D)
    baseline = observe(snapshot, original)
    assert observe(snapshot, changed) == baseline
    return dict(passed=True, original_disk_sha256=boot['original_disk_sha256'],
                producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                initial_engine_checkpoint=boot['initial_engine_checkpoint'],
                initial_timer_prepared_as=(1, 1), addresses=FIELDS, original=original, changed=changed,
                frame_and_terminal_registers_and_other_banks_match=True,
                source_rows_and_0B_accesses=0, masked_IRQ_rejected_after_HALT=True,
                control_memory_operations_detected=controls,
                frames=baseline, IRQ_delivery_at_frame_boundaries=True,
                complete_countdown_from_99_executed=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/SceneTimerBoundaryVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены 50 кадров с нулевым таймером и остановка в 51-м IRQ')
