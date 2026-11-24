"""Первый клавиатурный выход за BAR и рисование на физических страницах с защищённым ROM.

Документация: ../../../Docs/ArchiveEngineAnimation.md
"""
from hashlib import sha256
import argparse
import json
from pathlib import Path

from CheckBankStripArchiveConsumer import ArchivePorts, ExtendedMemory
from CheckArchiveEngineSource import ARCHIVE, ROOT, compare_source, decoder
from CheckMusic import Simulator, get_registers, PC, SP
from skoolkit.simutils import H, L, D, E
from InspectArchiveFighterUnknownFields import check_preserved_index_boundaries


def check(*, boot_residual=False, boot_memory=None, save_report=True):
    assert not (boot_residual and boot_memory is not None)
    residual_value, residual_evidence = 0, None
    if boot_residual:
        relative = 'Tools/Disasm/Reports/ArchiveResidualSpriteCodeVerification.json'
        evidence_bytes = (ROOT / relative).read_bytes()
        evidence = json.loads(evidence_bytes)
        assert evidence['passed'] and evidence['restored_archive_names_and_file_count_required']
        assert evidence['source_script_sha256'] == sha256(
            (Path(__file__).parent / 'CheckArchiveResidualSpriteCode.py').read_bytes()).hexdigest()
        assert evidence['handoff_source_sha256'] == sha256(
            (Path(__file__).parent / 'CheckArchiveMenuHandoff.py').read_bytes()).hexdigest()
        assert evidence['original_disk_sha256'] == sha256(
            (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest()
        assert evidence['prior_handoff_report_sha256'] == sha256(
            (ROOT / 'Tools/Disasm/Reports/ArchiveMenuHandoffVerification.json').read_bytes()).hexdigest()
        assert evidence['engine_frames'] == 32 and len(evidence['engine_main_checkpoints']) == 65
        assert all(row['value'] == 255 for row in evidence['engine_main_checkpoints'])
        residual_value = evidence['engine_main_checkpoints'][0]['value']
        residual_evidence = dict(path=relative, sha256=sha256(evidence_bytes).hexdigest(),
            value=residual_value, BASIC_ROM_sha256=evidence['BASIC_ROM_sha256'],
            only_one_byte_imported_not_full_boot_RAM=True)
    raw = (ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()
    instructions = []
    assert compare_source(raw, instructions_out=instructions) == (1325, 653)
    flat = [0] * 65536
    flat[0x4000:0x5100] = raw
    disassembler = decoder(flat)
    code_owners = {}
    for pc, _ in instructions:
        decoded, *_ = disassembler.disassemble(pc, pc + 1, 'h')
        for address in range(pc, pc + len(decoded.bytes)):
            code_owners[address] = pc
    rom_path = ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom'
    rom = rom_path.read_bytes()
    assert sha256(rom).hexdigest() == '8d93c3342321e9d1e51d60afcd7d15f6a7afd978c231b43435a7c0757c60b9a3'
    fields = {0x484A, 0x484C, 0x489D, 0x489F, 0x4A51, 0x4A52, 0x4A56}
    result = None
    initial_memory = None
    if boot_memory is not None:
        assert len(boot_memory['banks']) == 16 and boot_memory['PC'] == 0x4030 and boot_memory['SP'] == 0x6000
        assert all(len(bank) == 0x4000 for bank in boot_memory['banks'])
        assert boot_memory['active_ROM'] == rom
        assert boot_memory['roms'] == (rom, rom)
        initial_memory = (boot_memory['active_ROM'] + boot_memory['banks'][5]
                          + boot_memory['banks'][2] + boot_memory['banks'][0])
        residual_value = initial_memory[0x510E]

    class Memory(ExtendedMemory):
        watching = False

        def physical_code_address(self, address):
            if 0x4000 <= address < 0x8000:
                return address
            if address >= 0xC000 and self.memory[3] is self.banks[5]:
                return address - 0x8000
            return None

        def __getitem__(self, address):
            value = super().__getitem__(address)
            if self.watching and isinstance(address, int):
                physical = self.physical_code_address(address)
                if physical in fields:
                    self.field_reads.append(dict(PC=self.cpu.registers[PC], address=address,
                        fixed_address=physical, value=value))
                if address < 0x4000:
                    self.ROM_reads += 1
            return value

        def __setitem__(self, address, value):
            if address < 0x4000:
                if self.watching:
                    self.ROM_write_callbacks += 1
                return
            if self.watching:
                pc = self.cpu.registers[PC]
                if pc in (0x479E, 0x47E2):
                    self.pixel_writes += 1
                physical = self.physical_code_address(address)
                if physical in code_owners and value != super().__getitem__(address) and self.first_code_change is None:
                    self.first_code_change = dict(writer_PC=pc, address=address, fixed_address=physical,
                        instruction_PC=code_owners[physical], old_value=super().__getitem__(address),
                        new_value=value, pixel_write_number=self.pixel_writes)
            super().__setitem__(address, value)

    def observe(snapshot, transition):
        nonlocal result
        if result is not None:
            return
        assert transition['record'] == 0x4842 and transition['source_action'] == 3
        assert transition['target_action'] == 0x1C and transition['preserved_index'] == 16
        memory = Memory()
        memory.roms = (bytearray(rom), bytearray(rom))
        if boot_memory is not None:
            for bank, data in enumerate(boot_memory['banks']):
                memory.banks[bank][:] = data
        for bank, origin in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
            memory.banks[bank][:] = bytes(snapshot[origin:origin + 0x4000])
        # Перенос только доказанного остаточного байта, без объявления прочей RAM снимком загрузки.
        if boot_memory is None:
            memory.banks[5][0x110E] = residual_value
        else:
            assert memory.banks[5][0x110E] == residual_value
        # Подготовка исходных физических BD, их байты не выбираются по ошибочному индексу.
        disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
        manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
        assert sha256(disk).hexdigest() == manifest['sha256']
        for entry in manifest['entries']:
            if entry['slot'] in range(40, 44):
                bank = 8 + entry['slot'] - 40
                if boot_memory is None:
                    data = disk[entry['offset']:entry['offset'] + entry['allocated_length']]
                    memory.banks[bank][:len(data)] = data
                else:
                    data = disk[entry['offset']:entry['offset'] + entry['length']]
                    assert bytes(memory.banks[bank][:len(data)]) == data
        # Исходный селектор Pentagon выбран до наблюдения, состояние кадра переносится без изменений.
        if boot_memory is None:
            memory.banks[5][0x0FB6:0x0FB8] = (0x4FB8).to_bytes(2, 'little')
        else:
            assert bytes(memory.banks[5][0x0FB6:0x0FB8]) == (0x4FB8).to_bytes(2, 'little')
        return_stack = 0xBFFE if boot_memory is None else 0x5FFE
        stack_bank, stack_offset = (2, 0x3FFE) if boot_memory is None else (5, 0x1FFE)
        memory.banks[stack_bank][stack_offset:stack_offset + 2] = bytes((255, 63))
        memory.out7ffd(0x18)
        cpu = Simulator(memory)
        memory.cpu = cpu
        ports = ArchivePorts(memory)
        cpu.set_tracer(ports)
        # Подготовка исходной таблицы зеркалирования, профиль выбора клавиш не нуждался в ней до рисования.
        fighter_before = bytes(memory[transition['record']:transition['record'] + 0x53])
        cpu.registers[:] = get_registers(dict(PC=0x46C4, SP=return_stack), None, False)
        for _ in range(10000):
            if cpu.registers[PC] == 0x3FFF:
                break
            cpu.run()
        else:
            raise AssertionError('mirror_table_preparation_limit')
        assert bytes(memory[0x7600:0x7700]) == bytes(int(f'{value:08b}'[::-1], 2) for value in range(256))
        assert bytes(memory[transition['record']:transition['record'] + 0x53]) == fighter_before
        assert bytes(memory[return_stack:return_stack + 2]) == bytes((255, 63))
        memory.field_reads, memory.pixel_writes = [], 0
        memory.ROM_reads, memory.ROM_write_callbacks, memory.first_code_change = 0, 0, None
        # Проверка наблюдателя настоящим LD A,(HL), включая физический алиас и другую страницу по тому же адресу.
        assert dict(instructions)[0x4791] == 'LDA,(HL)'
        for address in sorted(fields):
            for page, source, expected_count in ((0x18, address, 1),
                                                (0x1D, address + 0x8000, 1),
                                                (0x18, address + 0x8000, 0)):
                memory.out7ffd(page)
                cpu.registers[:] = get_registers(dict(PC=0x4791, HL=source), None, False)
                before = len(memory.field_reads)
                memory.watching = True
                try:
                    cpu.run()
                finally:
                    memory.watching = False
                assert len(memory.field_reads) - before == expected_count
        # Проверка защиты ROM исходной LD (HL),A, изменение запрещённого адреса не сохраняется.
        assert dict(instructions)[0x479E] == 'LD(HL),A'
        cpu.registers[:] = get_registers(dict(PC=0x479E, HL=0x0100, AF=(rom[0x100] ^ 255) << 8), None, False)
        memory.watching = True
        try:
            cpu.run()
        finally:
            memory.watching = False
        assert bytes(memory.roms[0]) == bytes(memory.roms[1]) == rom
        memory.out7ffd(0x18)
        memory.field_reads, memory.pixel_writes = [], 0
        memory.ROM_reads, memory.ROM_write_callbacks, memory.first_code_change = 0, 0, None
        cpu.registers[:] = get_registers(dict(PC=0x4753, SP=return_stack, IX=transition['record']), None, False)
        invalid_code_address = 0x5014 + transition['loaded_BD']
        invalid_code_value = memory[invalid_code_address]
        pixel_store_attempts = ROM_pixel_store_attempts = 0
        for steps in range(1000000):
            if cpu.registers[PC] == 0x3FFF:
                reason = 'returned'
                break
            # Подсчёт самих инструкций записи, CPU может отвергнуть ROM раньше вызова Memory.__setitem__.
            pc = cpu.registers[PC]
            if pc in (0x479E, 0x47E2):
                high, low = (H, L) if pc == 0x479E else (D, E)
                destination = cpu.registers[high] * 256 + cpu.registers[low]
                pixel_store_attempts += 1
                ROM_pixel_store_attempts += destination < 0x4000
            memory.watching = True
            try:
                cpu.run()
            finally:
                memory.watching = False
            if memory.first_code_change is not None:
                reason = 'first_instruction_change'
                break
        else:
            reason = 'instruction_limit'
        result = dict(transition=transition, stop_reason=reason, stop_PC=cpu.registers[PC],
            stop_SP=cpu.registers[SP], executed_steps=steps + 1, paging_values=ports.pages,
            invalid_sprite_code_address=invalid_code_address, invalid_sprite_code_value=invalid_code_value,
            field_reads=memory.field_reads, pixel_writes=memory.pixel_writes,
            pixel_store_instructions=pixel_store_attempts,
            ROM_pixel_store_instructions_ignored=ROM_pixel_store_attempts,
            ROM_reads=memory.ROM_reads, ROM_write_callbacks_ignored=memory.ROM_write_callbacks,
            first_instruction_change=memory.first_code_change,
            original_mirror_table_prepared_and_all_256_bytes_checked=True,
            original_mirror_preparation_preserves_boundary_fighter_record=True,
            changed_instruction_executed_after_write=False)
        assert pixel_store_attempts == memory.pixel_writes + ROM_pixel_store_attempts
        assert bytes(memory.roms[0]) == rom and bytes(memory.roms[1]) == rom

    check_preserved_index_boundaries(keyboard_ports=True, boundary_observer=observe, initial_memory=initial_memory)
    assert result is not None
    assert result['stop_reason'] == 'first_instruction_change'
    if boot_memory is None:
        assert {item['fixed_address'] for item in result['field_reads']} == fields
    assert all(item['PC'] in (0x4794, 0x4799, 0x47DE, 0x47E0) for item in result['field_reads'])
    assert result['invalid_sprite_code_address'] == 0x510E and result['invalid_sprite_code_value'] == residual_value
    assert result['paging_values'] == ([0x5F] if residual_value == 255 else [0x18]) and result['ROM_reads'] > 0
    if boot_memory is None:
        assert result['first_instruction_change']['fixed_address'] == 0x4000
    report = dict(passed=True, source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_engine_sha256=sha256(raw).hexdigest(), ROM_sha256=sha256(rom).hexdigest(), profile=result,
        helper_source_sha256=sha256((Path(__file__).parent / 'InspectArchiveFighterUnknownFields.py').read_bytes()).hexdigest(),
        physical_paging_Pentagon_model=True, ROM_write_protection=True,
        field_observer_CPU_fixed_and_alias_positive_and_wrong_page_negative_controls=True,
        original_CPU_store_to_ROM_control_passed=True,
        first_boundary_snapshot_from_original_keyboard_select_advance_apply=True,
        boundary_frame_fields_not_overridden=True,
        direct_DrawFighter_entry_and_return_stack_prepared=True,
        nonloaded_RAM_and_invalid_sprite_table_tail_from_zero_based_model=not boot_residual and boot_memory is None,
        residual_510E_evidence=residual_evidence,
        nonloaded_RAM_except_imported_residual_from_zero_based_model=boot_memory is None,
        full_boot_RAM_snapshot_replayed=boot_memory is not None,
        BD_boot_sector_tails_and_510E_not_replaced=boot_memory is not None,
        prepared_external_return_word_address=0xBFFE if boot_memory is None else 0x5FFE,
        boot_initial_flat_memory_sha256=sha256(initial_memory).hexdigest() if initial_memory is not None else None,
        all_16_boot_bank_sha256=[sha256(bank).hexdigest() for bank in boot_memory['banks']] if boot_memory is not None else None,
        all_seven_fields_read_before_stop={item['fixed_address'] for item in result['field_reads']} == fields,
        full_game_boot_proved=False, IRQ_executed=False, DOS_executed=False,
        native_execution=False, assembly_executed=False)
    if residual_evidence is not None:
        assert residual_evidence['BASIC_ROM_sha256'] == sha256(rom).hexdigest()
    report_name = 'ArchiveKeyboardBoundaryBootResidualDrawVerification' if boot_residual else 'ArchiveKeyboardBoundaryDrawVerification'
    if boot_memory is not None:
        report_name = 'ArchiveKeyboardBoundaryBootMemoryDrawVerification'
    if save_report:
        (ROOT / ('Tools/Disasm/Reports/' + report_name + '.json')).write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, imported_boot_residual=boot_residual,
        full_boot_memory=boot_memory is not None,
        sprite_code_byte=residual_value, paging_values=result['paging_values'],
        field_reads=len(result['field_reads']), pixel_writes=result['pixel_writes'],
        first_instruction_change=result['first_instruction_change']), ensure_ascii=False))
    return report


def check_from_boot_memory():
    from CheckArchiveResidualSpriteCode import check as boot
    results = []
    def observe(snapshot):
        results.append(check(boot_memory=snapshot, save_report=False))
    boot_report = boot(engine_snapshot_observer=observe)
    assert len(results) == 1 and boot_report['passed']
    report = results[0]
    assert report['all_16_boot_bank_sha256'] == boot_report['initial_engine_checkpoint']['bank_sha256']
    assert report['boot_initial_flat_memory_sha256'] == boot_report['initial_engine_checkpoint']['flat_upper_bank_0_sha256']
    producer = ROOT / 'Tools/Disasm/Reports/ArchiveResidualSpriteCodeVerification.json'
    report['boot_producer_report_sha256'] = sha256(producer.read_bytes()).hexdigest()
    report['boot_producer_script_sha256'] = boot_report['source_script_sha256']
    report['producer_archived_catalogue_fixture_required'] = True
    report['full_continuous_frame_loop_to_input_executed'] = False
    report['DOS_executed'] = True
    report['IRQ_executed'] = True
    report['DOS_and_IRQ_scope'] = 'boot_producer_and_separate_normal_frame_validation'
    report['DOS_during_boundary_and_draw'] = False
    report['IRQ_during_boundary_and_draw'] = False
    report['boot_checkpoint_before_engine_frame_validation'] = True
    report['producer_validation_engine_frames'] = boot_report['engine_frames']
    (ROOT / 'Tools/Disasm/Reports/ArchiveKeyboardBoundaryBootMemoryDrawVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--boot-residual', action='store_true')
    parser.add_argument('--boot-memory', action='store_true')
    args = parser.parse_args()
    assert not (args.boot_residual and args.boot_memory)
    check_from_boot_memory() if args.boot_memory else check(boot_residual=args.boot_residual)
