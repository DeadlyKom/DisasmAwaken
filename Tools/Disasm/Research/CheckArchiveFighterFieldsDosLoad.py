"""Два поля бойца при старте ENGINE и семи загрузках BD/scene1po/BAR через ROM TR-DOS.

Документация: ../../../Docs/FighterAssets.md#поля-бойца-при-загрузках-bar-и-bd
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import CheckFighterArchiveConsumer as model
from CheckAwakenBasicRun import model_rom_context
from skoolkit.simutils import A, H, L, PC, SP, get_registers


WATCHED = {0x484A, 0x484C, 0x489D, 0x489F}
ACTION_FLAGS = {0x485F, 0x48B2}


class FieldMemory(model.ExtendedMemory):
    def __init__(self):
        self.inside_CPU = False
        self.accesses = Counter()
        self.alias_accesses = Counter()
        self.bar_flags = set()
        self.bar_flag_writes = []
        self.bar_flag_reads = Counter()
        self.action_flag_accesses = Counter()
        super().__init__()

    def record(self, kind, address):
        if not self.inside_CPU:
            return
        addresses = (address,) if isinstance(address, int) else range(*address.indices(65536))
        for target in addresses:
            canonical = target
            if 0xC000 <= target < 0x10000 and self.memory[3] is self.memory[1]:
                canonical = 0x4000 + (target & 0x3FFF)
            if canonical in WATCHED:
                self.accesses[kind, self.cpu.registers[PC], canonical] += 1
                if canonical != target:
                    self.alias_accesses[kind, self.cpu.registers[PC], target, canonical] += 1
            if canonical in ACTION_FLAGS:
                self.action_flag_accesses[kind, self.cpu.registers[PC], canonical] += 1
            if kind == 'read' and target in self.bar_flags and self.memory[3] is self.banks[0]:
                self.bar_flag_reads[self.cpu.registers[PC], target] += 1

    def __getitem__(self, address):
        self.record('read', address)
        return super().__getitem__(address)

    def __setitem__(self, address, value):
        self.record('write', address)
        if self.inside_CPU and isinstance(address, int) and address in self.bar_flags and self.memory[3] is self.banks[0]:
            self.bar_flag_writes.append((self.cpu.registers[PC], address, value))
        return super().__setitem__(address, value)


class FieldCPU(model.Simulator):
    def __init__(self, memory, *args, **kwargs):
        super().__init__(memory, *args, **kwargs)
        memory.cpu = self
        self.ROM_steps = 0

    def run(self, *args, **kwargs):
        old = self.memory.inside_CPU
        self.memory.inside_CPU = True
        if self.registers[PC] < 0x4000:
            self.ROM_steps += 1
        try:
            return super().run(*args, **kwargs)
        finally:
            self.memory.inside_CPU = old


def main():
    root = model.ROOT
    reports = root / 'Tools/Disasm/Reports'
    manifest = json.loads((root / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(model.DISK).hexdigest() == manifest['sha256']
    dos_path = root / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'
    basic, dos, sysvars = model_rom_context(dos_path)
    memory = FieldMemory()
    engine = model.DISK[model.FIXED_OFFSET:model.FIXED_OFFSET + 0x1100]
    model.put(memory, 0x4000, engine)
    assert engine[0x791] == 0x7E and engine[0x79E] == 0x77
    assert engine[0x2E0:0x2E5] == bytes.fromhex('7E 23 DD 77 1D')
    cpu = FieldCPU(memory)
    # Проверка наблюдателя исходными LD через HL, в фиксированном и отображённом окне той же физической страницы.
    for aliases in (False, True):
        memory.out7ffd(0x15 if aliases else 0x10)
        for canonical in sorted(WATCHED):
            address = canonical + (0x8000 if aliases else 0)
            old = memory[address]
            memory[address] = 0x5A
            cpu.registers[:] = get_registers(dict(PC=0x4791, HL=address), None, False)
            cpu.run()
            assert cpu.registers[A] == 0x5A
            cpu.registers[:] = get_registers(dict(PC=0x479E, HL=address, AF=0xA500), None, False)
            cpu.run()
            assert memory[address] == 0xA5
            memory[address] = old
    assert sum(memory.accesses.values()) == 16 and sum(memory.alias_accesses.values()) == 8
    controls = sum(memory.accesses.values())
    memory.accesses.clear()
    memory.alias_accesses.clear()
    memory.out7ffd(0x10)
    model.put(memory, 0x5C00, sysvars)
    memory[0x5D06] = 9
    # Исходный старт сам настраивает селектор, стек, загрузчики и режим сцены.
    memory[0x5F5E] = 0
    cpu.set_tracer(model.ArchivePorts(memory))
    bd_requests = [(40 + index, 0x58 + index, 0xC000) for index in range(4)]
    bar_requests = [(39, 0x18, 0xC000), (39, 0x18, 0xD000)]
    bar = model.payload(39)
    _, groups, _, _ = model.decode(bar, [model.payload(slot) for slot, _, _ in bd_requests])
    expected_flags = {base + group['offset'] + 1: bar[group['offset'] + 1]
                      for _, _, base in bar_requests for group in groups}
    assert len(groups) == 37 and len(expected_flags) == 74 and set(expected_flags.values()) == {0, 0x40}
    memory.bar_flags = set(expected_flags)
    initial_fields = {address: memory[address] for address in WATCHED}
    cpu.registers[:] = get_registers(dict(PC=0x4000, IY=0x5C3A), None, False)
    requests = bd_requests + [(30, 0x5B, 0x7700)] + bar_requests
    loads = model.service_requests(cpu, requests, (basic, dos))
    model.run_to(cpu, 0x4030)
    assert cpu.registers[SP] == 0x6000 and len(loads) == 7
    assert not memory.accesses and not memory.alias_accesses
    assert {address: memory[address] for address in WATCHED} == initial_fields
    assert cpu.ROM_steps > 0 and all(row['physical_sectors'] for row in loads)
    assert dos[0x3FEC:0x3FEE] == bytes.fromhex('ED A2')
    assert Counter((pc, address, value) for pc, address, value in memory.bar_flag_writes) == Counter(
        (0x3FEC, address, value) for address, value in expected_flags.items())
    idle_offset = int.from_bytes(bar[:2], 'little')
    idle_flag_addresses = [base + idle_offset + 1 for _, _, base in bar_requests]
    assert memory.bar_flag_reads == Counter((0x42E0, address) for address in idle_flag_addresses), memory.bar_flag_reads
    assert memory.action_flag_accesses == Counter(('write', 0x42E2, address) for address in ACTION_FLAGS)
    assert {memory[address] for address in ACTION_FLAGS} == {bar[idle_offset + 1]} == {0}
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        original_engine_sha256=sha256(engine).hexdigest(), basic_ROM_sha256=sha256(basic).hexdigest(),
        dos_ROM_sha256=sha256(dos).hexdigest(), source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        loader_model_sha256=sha256((Path(__file__).parent / 'CheckFighterArchiveConsumer.py').read_bytes()).hexdigest(),
        field_addresses=sorted(WATCHED), loads=loads, observed_ROM_steps=cpu.ROM_steps,
        bar_repeat_flags=dict(physical_bank=0, physical_headers_per_copy=len(groups),
            connected_headers_at_boot=len(idle_flag_addresses), loaded_flag_bytes=len(expected_flags),
            loaded_value_counts=dict(Counter(expected_flags.values())),
            locations=[dict(pc=pc, address=address, value=value) for pc, address, value in memory.bar_flag_writes],
            initial_reads=[dict(pc=pc, address=address, count=count)
                           for (pc, address), count in sorted(memory.bar_flag_reads.items())],
            action_flags_writers=[dict(pc=pc, address=address, count=count, value=memory[address])
                                  for (_, pc, address), count in sorted(memory.action_flag_accesses.items())]),
        field_accesses=[], physical_alias_accesses=[], fields_preserved=True,
        original_instruction_controls=controls, controls_include_physical_page5_alias=True,
        ROM_TRDOS_executed=True, disk_controller_responses_modelled=True,
        MemoryMode=0, selector_operand_written_by_original_startup=True, IY_at_engine_entry=0x5C3A,
        DOS_profile_byte_5D06=9,
        engine_entry_execution_prepared_directly=True, full_engine_startup_executed=True,
        stopped_before_first_frame=True,
        other_machine_modes_or_global_unusedness_proved=False, CPU_execution=True,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'ArchiveFighterFieldsDosLoadVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, loads=7, ROM_steps=cpu.ROM_steps, field_accesses=0,
                         physical_alias_accesses=0, positive_instruction_controls=controls)))


if __name__ == '__main__':
    main()
