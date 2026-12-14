"""Адреса строк ENGINE при прыжках после загрузки через ROM TR-DOS.

Документация: ../../../Docs/Scene1PixelPairs.md#вертикальная-граница-при-прыжке
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckArchiveEngineSource import ARCHIVE, ROOT, compare_source
from CheckArchiveResidualSpriteCode import check as boot_check
from CheckBankStripArchiveConsumer import ArchivePorts, ExtendedMemory
from CheckMusic import Simulator
from skoolkit.simutils import H, L, PC, SP, T


def observe(snapshot, *, field_overrides=None, frame_observer=None):
    class Memory(ExtendedMemory):
        observing = False

        def watch(self, operation, address):
            if not self.observing or not isinstance(address, int):
                return
            if address >= 0xC000 and self.memory[3] is self.banks[5]:
                address -= 0x8000
            if 0x4A4B <= address < 0x4A5C:
                scene_accesses[operation, cpu.registers[PC], address] += 1

        def __getitem__(self, address):
            self.watch('read', address)
            return super().__getitem__(address)

        def __setitem__(self, address, value):
            self.watch('write', address)
            super().__setitem__(address, value)

    raw = (ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()
    assert compare_source(raw) == (1325, 653)
    assert raw[0xA00:0xA03] == bytes.fromhex('D5 ED A0')
    width = 92
    logical_background = ROOT / 'Tools/Disasm/Extracted/Active/30_scene1po.s.bin'
    assert logical_background.stat().st_size == 203 * width
    memory = Memory()
    for bank, data in zip(memory.banks, snapshot['banks'], strict=True):
        bank[:] = data
    memory.roms = tuple(bytearray(image) for image in snapshot['roms'])
    memory.out7ffd(snapshot['page'])
    for address, value in (field_overrides or {}).items():
        assert address in (0x4A51, 0x4A52, 0x4A53)
        memory[address] = value
    vertical_limit = memory[0x4A53]
    assert 0 <= vertical_limit <= 11
    cpu = Simulator(memory)
    memory.cpu = cpu
    cpu.registers[:] = snapshot['registers']
    regs = cpu.registers
    ports = ArchivePorts(memory)
    cpu.set_tracer(ports)
    scene_accesses = Counter()
    expected_rows = (*range(167), *range(177, 192))
    phases = []
    highest_logical_row = 0
    for count, key in ((8, None), (32, (0xFBFE, 2)), (16, None),
                       (32, (0xEFFE, 8)), (24, None)):
        ports.menu_key = key
        offsets = Counter()
        last_row_addresses = Counter()
        for _ in range(count):
            assert regs[PC] == 0x4030
            regs[T] = (regs[T] // cpu.frame_duration + 1) * cpu.frame_duration
            assert cpu.accept_interrupt(regs, memory, 0x4048)
            rows = []
            offset = column = None
            for _ in range(500000):
                if regs[PC] == 0x4974:
                    assert offset is None
                    offset = memory[0x4A55]
                    column = int.from_bytes(bytes(memory[0x4A57:0x4A59]), 'little')
                if regs[PC] == 0x4A01:
                    assert offset is not None
                    rows.append((regs[H] << 8) | regs[L])
                memory.observing = True
                try:
                    cpu.run()
                finally:
                    memory.observing = False
                if offset is not None and regs[PC] == 0x4030:
                    break
            else:
                raise AssertionError('Не достигнут следующий кадр ENGINE')
            assert regs[SP] == 0x6000 and 0 <= offset <= vertical_limit and 0x7700 <= column <= 0x773A
            assert rows == [column + (offset + row) * width for row in expected_rows]
            highest_logical_row = max(highest_logical_row, (rows[-1] - column) // width)
            offsets[offset] += 1
            last_row_addresses[rows[-1]] += 1
            if frame_observer is not None:
                frame_observer(cpu, offset)
        if vertical_limit == 11:
            assert offsets == (Counter({0: count}) if key is None else {0: 22, 5: 4, 7: 4, 11: 2})
        phases.append(dict(key=key, frames=count, offsets=dict(sorted(offsets.items())),
                           last_row_source_counts=dict(sorted(last_row_addresses.items()))))
    assert not any(address in (0x4A51, 0x4A52, 0x4A56) for _, _, address in scene_accesses)
    for address in (0x4A4B, 0x4A4C, 0x4A53, 0x4A55, 0x4A57, 0x4A58):
        assert any(operation == 'read' and target == address for operation, _, target in scene_accesses)
    return dict(phases=phases, full_rows_per_frame=len(expected_rows),
        frame_count=sum(phase['frames'] for phase in phases), highest_logical_row=highest_logical_row,
        scene_field_accesses=[dict(operation=op, PC=pc, address=address, count=count)
                              for (op, pc, address), count in sorted(scene_accesses.items())])


if __name__ == '__main__':
    result = {}

    def capture(snapshot):
        assert not result
        result.update(observe(snapshot))

    boot = boot_check(engine_snapshot_observer=capture)
    assert boot['passed'] and result
    result.update(passed=True, original_disk_sha256=boot['original_disk_sha256'],
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        initial_bank_sha256=boot['initial_engine_checkpoint']['bank_sha256'],
        restored_catalogue_fixture=True, IRQ_scheduled_at_frame_boundaries=True,
        scene_fields_not_assigned=True, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ReachedArchiveSceneVerticalVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, frames=result['frame_count'],
                          highest_logical_row=result['highest_logical_row'])))
