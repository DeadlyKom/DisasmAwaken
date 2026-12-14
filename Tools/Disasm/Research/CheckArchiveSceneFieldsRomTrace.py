"""Обращения CPU к оставшимся полям сцены в сквозной модели с ROM TR-DOS.

Документация ../../../Docs/Scene1PixelPairs.md#наблюдение-полей-сцены-с-rom-tr-dos
"""
from collections import Counter
from hashlib import sha256
import json

import CheckArchiveMenuHandoff as model
from CheckArchiveEngineSource import ARCHIVE, ROOT, compare_source
from skoolkit.simutils import A, H, L, PC, SP, IYh, IYl
import argparse


UNKNOWN = {0x4A51, 0x4A52, 0x4A56}
POSITIVE = {0x4A4B, 0x4A55, 0x4A57, 0x4A58}
WATCHED = UNKNOWN | POSITIVE


def check(*, mode=0, watch_aliases=False, record_ROM_context=False, record_extra_row=False):
    assert not record_ROM_context or (mode==0 and not watch_aliases), 'Контекст ROM ограничен прежним профилем Pentagon'
    assert not record_extra_row or (mode == 0 and not watch_aliases and not record_ROM_context)
    accesses = Counter()
    alias_accesses = Counter()
    executed = Counter()
    extra_row = range(0xC950, 0xC9AC)
    extra_row_accesses = Counter()
    instances = []
    rom_index_bases, rom_stack_values = set(), set()
    base_memory, base_simulator = model.HandoffMemory, model.Simulator

    class WatchedMemory(base_memory):
        def record(self, kind, address):
            if not (getattr(self, 'in_original_run', False) and self.watch_engine):
                return
            addresses = (address,) if isinstance(address, int) else range(*address.indices(65536))
            for target in addresses:
                if record_extra_row and target in extra_row and self.memory[3] is self.banks[14]:
                    extra_row_accesses[kind, self.cpu.registers[PC], target] += 1
                if target in WATCHED:
                    accesses[kind, self.cpu.registers[PC], target] += 1
                elif (watch_aliases and 0xC000 <= target < 0x10000
                      and self.memory[3] is self.memory[1]):
                    canonical = 0x4000 + (target & 0x3FFF)
                    if canonical in WATCHED:
                        accesses[kind, self.cpu.registers[PC], canonical] += 1
                        alias_accesses[kind, self.cpu.registers[PC], target, canonical] += 1

        def __getitem__(self, address):
            self.record('read', address)
            return super().__getitem__(address)

        def __setitem__(self, address, value):
            self.record('write', address)
            return super().__setitem__(address, value)

    class WatchedSimulator(base_simulator):
        def __init__(self, memory, *args, **kwargs):
            super().__init__(memory, *args, **kwargs)
            memory.cpu = self
            instances.append(self)

        def run(self, *args, **kwargs):
            memory = self.memory
            old = getattr(memory, 'in_original_run', False)
            memory.in_original_run = True
            if memory.watch_engine:
                executed[self.registers[PC]] += 1
                if record_ROM_context and self.registers[PC] < 0x4000:
                    rom_index_bases.add(self.registers[IYh]*256+self.registers[IYl])
                    rom_stack_values.add(self.registers[SP])
            try:
                return super().run(*args, **kwargs)
            finally:
                memory.in_original_run = old

    raw = (ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()
    assert compare_source(raw) == (1325, 653)
    # Проверка настоящих LD A,(HL) и LD (HL),A для каждого неизвестного байта.
    memory = WatchedMemory(0)
    model.put(memory, 0x4000, raw)
    cpu = WatchedSimulator(memory)
    assert raw[0x4791 - 0x4000] == 0x7E and raw[0x479E - 0x4000] == 0x77
    memory.watch_engine = True
    for address in sorted(UNKNOWN):
        cpu.registers[H], cpu.registers[L] = address >> 8, address & 255
        memory[address] = 0x5A
        cpu.registers[PC] = 0x4791
        cpu.run()
        assert cpu.registers[A] == 0x5A and accesses['read', 0x4791, address] == 1
        cpu.registers[A], cpu.registers[PC] = 0xA5, 0x479E
        cpu.run()
        assert memory[address] == 0xA5 and accesses['write', 0x479E, address] == 1
    # Контроль среза и исключения обращений вне исполнения инструкции.
    before = accesses.copy()
    memory[0x4A51:0x4A57]
    assert accesses == before
    memory.in_original_run = True
    memory[0x4A51:0x4A57]
    memory.in_original_run = False
    for address in UNKNOWN:
        assert accesses['read', 0x479F, address] == before['read', 0x479F, address] + 1
    alias_controls = 0
    if watch_aliases:
        # Проверка физического алиаса настоящими LD через верхнее окно страницы 5.
        memory.out7ffd(0x15)
        assert memory.memory[3] is memory.memory[1]
        for address in sorted(UNKNOWN):
            alias = address + 0x8000
            cpu.registers[H], cpu.registers[L] = alias >> 8, alias & 255
            memory[alias] = 0x5A
            cpu.registers[PC] = 0x4791
            cpu.run()
            assert cpu.registers[A] == 0x5A
            assert alias_accesses['read', 0x4791, alias, address] == 1
            cpu.registers[A], cpu.registers[PC] = 0xA5, 0x479E
            cpu.run()
            assert memory[address] == 0xA5
            assert alias_accesses['write', 0x479E, alias, address] == 1
            alias_controls += 2
        # Та же виртуальная ячейка другой физической страницы не должна считаться алиасом.
        memory.out7ffd(0x10)
        assert memory.memory[3] is not memory.memory[1]
        before_aliases = alias_accesses.copy()
        cpu.registers[H], cpu.registers[L], cpu.registers[PC] = 0xCA, 0x51, 0x4791
        cpu.run()
        assert alias_accesses == before_aliases
    accesses.clear()
    alias_accesses.clear()
    executed.clear()
    instances.clear()
    prior_path = ROOT / 'Tools/Disasm/Reports/ArchiveMenuHandoffVerification.json'
    prior = prior_path.read_bytes()
    rom_path = ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'
    rom = model.model_rom_context(rom_path)
    disk, entries = model.catalogue_fixture()
    model.HandoffMemory, model.Simulator = WatchedMemory, WatchedSimulator
    try:
        profile = model.check_handoff(rom, disk, entries, mode=mode)
    finally:
        model.HandoffMemory, model.Simulator = base_memory, base_simulator
    assert prior_path.read_bytes() == prior
    assert len(instances) == 1 and executed[0x3D13] == 7
    unknown = [dict(kind=kind, pc=pc, address=address, count=count)
               for (kind, pc, address), count in sorted(accesses.items()) if address in UNKNOWN]
    positive = [dict(kind=kind, pc=pc, address=address, count=count)
                for (kind, pc, address), count in sorted(accesses.items()) if address in POSITIVE]
    assert not unknown
    assert {row['address'] for row in positive if row['kind'] == 'read'} == POSITIVE
    result = dict(passed=True, mode=mode, original_engine_sha256=sha256(raw).hexdigest(),
        dos_ROM_sha256=sha256(rom_path.read_bytes()).hexdigest(),
        original_disk_sha256=sha256(model.DISK).hexdigest(),
        unknown_addresses=sorted(UNKNOWN), unknown_accesses=unknown, positive_accesses=positive,
        original_instruction_read_write_controls=6, slice_read_control_passed=True,
        outside_CPU_run_excluded=True, observed_CPU_steps=sum(executed.values()),
        observed_ROM_steps=sum(count for pc, count in executed.items() if pc < 0x4000),
        observed_DOS_entries=executed[0x3D13], engine_loads=profile['engine_loads'],
        engine_frames=profile['fighter_frames'], prior_handoff_report_preserved=True,
        prior_handoff_report_sha256=sha256(prior).hexdigest(),
        model_catalogue_restores_archived_names_and_file_count=True,
        original_game_and_ROM_instructions_executed=True, disk_controller_responses_modelled=True,
        injected_frame_IRQs=True, nested_IRQs_exhausted=False,
        hardware_interrupt_acceptance_outside_run_excluded=True,
        all_original_catalogue_routes_proved=False, global_unusedness_proved=False,
        assembly_executed=False, native_execution=False)
    report_name = 'ArchiveSceneFieldsRomTraceVerification.json'
    if watch_aliases:
        result.update(physical_page_aliases_observed=True,
            alias_detection_uses_mapped_page_object_identity=True,
            alias_instruction_read_write_controls=alias_controls,
            different_physical_page_negative_control_passed=True,
            alias_accesses=[dict(kind=kind, pc=pc, virtual_address=virtual,
                                 canonical_address=canonical, count=count)
                            for (kind, pc, virtual, canonical), count in sorted(alias_accesses.items())],
            Scorpion_ATM_physical_hardware_paging_proved=False)
        report_name = f'ArchiveSceneFieldsRomAliasMode{mode}Verification.json'
    if record_ROM_context:
        assert rom_index_bases and rom_stack_values
        previous_path=ROOT/'Tools/Disasm/Reports/ArchiveSceneFieldsRomTraceVerification.json'
        previous=previous_path.read_bytes()
        normalized=json.loads(json.dumps(result,ensure_ascii=False))
        prior_fields=json.loads(previous)
        assert prior_fields.keys()<=normalized.keys()
        assert all(normalized[key]==value for key,value in prior_fields.items())
        # Проверка консервативных областей всех знаковых смещений IY и соседнего стекового слова.
        indexed_domain={(base+offset)&65535 for base in rom_index_bases for offset in range(-128,128)}
        stack_domain={(base+offset)&65535 for base in rom_stack_values for offset in (-2,-1,0,1)}
        assert not UNKNOWN.intersection(indexed_domain)
        assert not UNKNOWN.intersection(stack_domain)
        def intervals(values):
            result=[]
            for value in sorted(values):
                if result and result[-1][1]==value:result[-1][1]=value+1
                else:result.append([value,value+1])
            return result
        result.update(observed_ROM_IY_values=sorted(rom_index_bases),
            observed_ROM_SP_values=sorted(rom_stack_values),
            conservative_IY_signed_displacement_intervals=intervals(indexed_domain),
            conservative_standard_stack_word_intervals=intervals(stack_domain),
            observed_IY_relative_and_standard_stack_windows_exclude_scene_unknowns=True,
            context_collected_before_each_ROM_CPU_step=True,
            prior_ROM_trace_report='Tools/Disasm/Reports/ArchiveSceneFieldsRomTraceVerification.json',
            prior_ROM_trace_report_sha256=sha256(previous).hexdigest(),
            all_prior_ROM_trace_fields_reproduced_exactly=True,
            full_ROM_register_state_space_exhausted=False,
            ROM_other_indirect_address_domains_exhausted=False)
        report_name=f'ArchiveSceneFieldsRomContextMode{mode}Verification.json'
    if record_extra_row:
        expected = Counter(('write', 0x4971, address) for address in extra_row)
        assert extra_row_accesses == expected
        result['extra_scene_row'] = dict(bank=14, start=extra_row.start, end_exclusive=extra_row.stop,
            row_index=203, writer=0x4971, observed_writes=sum(extra_row_accesses.values()),
            observed_reads=0, selected_bank_checked_by_memory_identity=True,
            runtime_uses_outside_observed_frames_excluded=False)
        report_name = 'ArchiveSceneExtraRowRomTraceVerification.json'
    (ROOT / 'Tools/Disasm/Reports' / report_name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rom-context',action='store_true')
    parser.add_argument('--extra-row', action='store_true')
    args=parser.parse_args()
    report = check(record_ROM_context=args.rom_context, record_extra_row=args.extra_row)
    print('ROM TR-DOS, входов:', report['observed_DOS_entries'],
          'кадров:', report['engine_frames'], 'обращений к неизвестным:', len(report['unknown_accesses']))
