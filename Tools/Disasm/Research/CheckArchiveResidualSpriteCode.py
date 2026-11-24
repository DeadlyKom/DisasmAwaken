"""Байт #510E после архивной загрузки через ROM, с наблюдением его физических писателей.

Документация: ../../../Docs/ArchiveEngineAnimation.md
"""
from hashlib import sha256
import json
from pathlib import Path

import CheckArchiveMenuHandoff as model
from skoolkit.simutils import PC, SP, H, L, D, E


def check(*, engine_snapshot_observer=None):
    base_memory, base_simulator = model.HandoffMemory, model.Simulator
    writes, checkpoints, instances = [], [], []
    initial_checkpoint = {}

    class Memory(base_memory):
        in_observed_run = False

        def __setitem__(self, address, value):
            if self.in_observed_run and isinstance(address, int):
                canonical = address if 0x4000 <= address < 0x8000 else (
                    address - 0x8000 if address >= 0xC000 and self.memory[3] is self.memory[1] else None)
                if canonical == 0x510E:
                    registers = self.cpu.registers
                    writes.append(dict(PC=registers[PC], address=address, value=value,
                        SP=registers[SP], opcode_hex=bytes(self[registers[PC]:registers[PC] + 4]).hex(),
                        HL=registers[H] * 256 + registers[L], DE=registers[D] * 256 + registers[E],
                        page=self.o7ffd, phase='ENGINE' if self.watch_engine else 'START' if self.watch_start else 'bootstrap_or_RUN'))
            super().__setitem__(address, value)

    class CPU(base_simulator):
        def __init__(self, memory, *args, **kwargs):
            super().__init__(memory, *args, **kwargs)
            memory.cpu = self
            instances.append(self)

        def run(self, *args, **kwargs):
            memory = self.memory
            previous = memory.in_observed_run
            memory.in_observed_run = True
            try:
                value = super().run(*args, **kwargs)
                if memory.watch_engine and self.registers[PC] == 0x4030:
                    checkpoints.append(dict(ordinal=len(checkpoints) + 1, PC=0x4030,
                        SP=self.registers[SP], value=memory[0x510E],
                        around_510E_hex=bytes(memory[0x5100:0x5114]).hex(),
                        observed_prior_write_count=len(writes), last_write=writes[-1] if writes else None))
                    if len(checkpoints) == 1:
                        # Передача неизменяемых копий всех страниц, исходный загрузочный CPU продолжает прежний путь.
                        snapshot = dict(banks=tuple(bytes(bank) for bank in memory.banks),
                            roms=tuple(bytes(image) for image in memory.roms),
                            active_ROM=bytes(memory.memory[0]), page=memory.o7ffd,
                            PC=self.registers[PC], SP=self.registers[SP],
                            registers=tuple(self.registers))
                        initial_checkpoint.update(PC=snapshot['PC'], SP=snapshot['SP'], page=snapshot['page'],
                            bank_sha256=[sha256(bank).hexdigest() for bank in snapshot['banks']],
                            active_ROM_sha256=sha256(snapshot['active_ROM']).hexdigest(),
                            flat_upper_bank_0_sha256=sha256(snapshot['active_ROM'] + snapshot['banks'][5]
                                + snapshot['banks'][2] + snapshot['banks'][0]).hexdigest())
                        if engine_snapshot_observer is not None:
                            engine_snapshot_observer(snapshot)
                return value
            finally:
                memory.in_observed_run = previous

    root = model.ROOT
    # Проверка настоящей LD (HL),A через фиксированное окно, физический алиас и другую страницу.
    from CheckArchiveEngineSource import ARCHIVE
    raw = (ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()
    assert raw[0x79E] == 0x77
    control_memory = Memory(0)
    model.put(control_memory, 0x4000, raw)
    control_cpu = CPU(control_memory)
    for page, address, byte, expected in ((0x10, 0x510E, 0x5A, 1),
                                           (0x15, 0xD10E, 0x6B, 2),
                                           (0x10, 0xD10E, 0x7C, 2)):
        control_memory.out7ffd(page)
        control_cpu.registers[PC] = 0x479E
        control_cpu.registers[H], control_cpu.registers[L] = address >> 8, address & 255
        control_cpu.registers[0] = byte
        control_cpu.run()
        assert len(writes) == expected
    control_memory[0x510E] = 0
    assert len(writes) == 2
    writes.clear()
    checkpoints.clear()
    instances.clear()
    prior_path = root / 'Tools/Disasm/Reports/ArchiveMenuHandoffVerification.json'
    prior = prior_path.read_bytes()
    rom_path = root / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'
    rom = model.model_rom_context(rom_path)
    disk, entries = model.catalogue_fixture()
    model.HandoffMemory, model.Simulator = Memory, CPU
    try:
        profile = model.check_handoff(rom, disk, entries, mode=0)
    finally:
        model.HandoffMemory, model.Simulator = base_memory, base_simulator
    assert prior_path.read_bytes() == prior
    assert len(instances) == 1 and checkpoints
    assert all(row['SP'] == 0x6000 for row in checkpoints)
    assert len(writes) == 24 and len(checkpoints) == 65
    assert all(row['value'] == 255 and row['observed_prior_write_count'] == 24 for row in checkpoints)
    assert checkpoints[0]['last_write']['PC'] == 0x99D8
    assert checkpoints[0]['last_write']['address'] == 0xD10E
    result = dict(passed=True, source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        handoff_source_sha256=sha256((Path(__file__).parent / 'CheckArchiveMenuHandoff.py').read_bytes()).hexdigest(),
        original_disk_sha256=sha256(model.DISK).hexdigest(),
        BASIC_ROM_sha256=sha256(rom[0]).hexdigest(), DOS_ROM_sha256=sha256(rom[1]).hexdigest(),
        restored_catalogue_fixture_sha256=sha256(disk).hexdigest(),
        prior_handoff_report_sha256=sha256(prior).hexdigest(),
        writes=writes, engine_main_checkpoints=checkpoints,
        initial_engine_checkpoint=initial_checkpoint,
        engine_logical_length=profile['engine']['logical_length'], engine_file_origin=0x4000,
        engine_resource_loads=len(profile['engine_loads']), engine_frames=profile['fighter_frames'],
        actual_ROM_and_controller_model_executed=True, writes_observed_only_inside_CPU_run=True,
        fixed_window_and_upper_page_5_alias_writes_included=True,
        original_CPU_store_fixed_and_alias_positive_and_wrong_page_negative_controls=True,
        writes_outside_CPU_run_excluded_by_control=True,
        restored_archive_names_and_file_count_required=True,
        byte_510E_not_assigned_by_this_observer=True,
        zero_initialized_RAM_of_archive_boot_model_retained=True,
        native_RAM_power_on_state_and_original_catalogue_boot_proved=False,
        native_execution=False, assembly_executed=False)
    (root / 'Tools/Disasm/Reports/ArchiveResidualSpriteCodeVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, writes=len(writes), checkpoints=len(checkpoints),
        first=checkpoints[0], last=checkpoints[-1]), ensure_ascii=False))
    return result


if __name__ == '__main__':
    check()
