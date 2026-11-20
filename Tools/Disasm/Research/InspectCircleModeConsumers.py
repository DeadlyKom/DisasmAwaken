"""Статический разбор прямых чтений D18C, отдельно от Direction по D18B."""
from hashlib import sha256
import json
from zipfile import ZipFile
import ast
import re

from CheckControlsArchivedHyperEffect import read_entry
from CheckStationFlightCycle import ROOT, payload


def absolute_and_logical_domain(flow, original):
    """Все абсолютные обращения и точный F пары LD A,(Mode)/AND A.

    Документация: ../../../Docs/ControlsCircleWork.md#полный-байт-mode-и-абсолютные-обращения
    """
    from CheckMusic import Simulator, get_registers, PC
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    loads, stores = [], []
    checked = 0
    for region in flow:
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked += 1
            operation = row['operation']
            load = re.fullmatch(r'LD (A|HL|DE|BC|SP|IX|IY),\(#([0-9A-F]{4})\)', operation)
            store = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)', operation)
            if not (load or store):
                continue
            address = int(load[2] if load else store[1], 16)
            register = load[1] if load else store[2]
            width = 1 if register == 'A' else 2
            if any((address + i) & 65535 == 0xD18C for i in range(width)):
                (loads if load else stores).append(dict(region=region['name'], pc=row['address'],
                    slot=row['slot'], operation=operation, width=width))
    assert len(loads) == 15 and len(stores) == 2
    assert all(row['region'] == 'Controls' and row['slot'] == 22 and row['width'] == 1
               for row in loads + stores)
    code = {row['address']: row for region in flow if region['name'] == 'Controls'
            for row in region['instructions']}
    for row in loads:
        assert code[row['pc'] + 3]['operation'] == 'AND A'

    # Исполнение двух настоящих инструкций для полного произведения Mode и прежнего F.
    memory = [0] * 65536
    memory[0xC000:0xC000 + len(original)] = original
    cpu = Simulator(memory)
    initial = get_registers({'AF': 0xA5FF, 'PC': 0xD19B, 'SP': 0xBFFE}, None, False)
    classes = {}
    for mode in range(256):
        parity = int(mode.bit_count() % 2 == 0)
        expected = (mode & 0xA8) | (0x40 if mode == 0 else 0) | 0x10 | (parity << 2)
        classes.setdefault(expected, []).append(mode)
        memory[0xD18C] = mode
        for old_flags in range(256):
            cpu.registers[:] = initial
            cpu.registers[1] = old_flags
            cpu.run()
            cpu.run()
            assert cpu.registers[PC] == 0xD19F
            assert cpu.registers[0] == mode and cpu.registers[1] == expected
    assert len(classes) == 17
    return dict(original_instructions_checked=checked,
        absolute_loads_in_all_registered_regions=loads, absolute_stores_in_all_registered_regions=stores,
        overlapping_word_accesses_found=False, address_wrap_included=True,
        every_direct_byte_load_immediately_followed_by_AND_A=True,
        actual_two_instruction_CPU_cases=65536, input_Mode_and_old_F_full_product=True,
        logical_F_classes=[dict(flags=flags, mode_count=len(values), representative=values[0])
                           for flags, values in sorted(classes.items())],
        final_F_independent_of_old_F=True, indirect_block_stack_and_generated_accesses_excluded=False,
        independent_circle_control_bits_assigned=False, intended_graphical_mode_purpose_proved=False,
        IRQ_executed=False, assembly_executed=False, native_execution=False)


def returned_flag_paths(code, original):
    """Проверка продолжений трёх чтений, не теряющих флаги внутри помощника."""
    def sequence(start, operations):
        address = start
        for operation in operations:
            row = code[address]
            assert row['slot'] == 22 and row['operation'] == operation
            raw = bytes.fromhex(row['hex'])
            assert original[row['offset']:row['offset'] + len(raw)] == raw
            address += len(raw)
        return address

    # После каждой полноширинной заливки вызывается один и тот же загрузчик.
    fills = [(0xD35C, 0xD208), (0xD377, 0xD211),
             (0xD3AE, 0xD211), (0xD3C5, 0xD208)]
    for site, target in fills:
        sequence(site, [f'CALL #{target:04X}', 'CALL #D56C'])
    # LD сохраняет флаги, но SUB B заменяет их до любого выбора ветви.
    sequence(0xD56C, ['LD BC,(#D181)', 'LD A,#88', 'SUB B', 'EXX',
                       'LD C,A', 'LD A,(#D185)', 'LD E,A', 'EXX', 'RET'])
    sequence(0xD605, ['POP BC', 'POP AF', 'POP DE', 'RET'])

    # Два вызова левого подготовителя передают его AF в рамку половины.
    sequence(0xD3F8, ['CALL #D4E4', 'CALL #D1B6', 'CALL #D4E4', 'JP #D1CB'])
    sequence(0xD4F9, ['LD A,(#D18C)', 'AND A', 'LD A,B', 'LD B,#00', 'RET'])
    for start, direction, read in ((0xD1B6, ['LD A,#01'], 0xD1C4),
                                   (0xD1CB, ['XOR A'], 0xD1D8)):
        sequence(start, ['PUSH AF', 'EXX', 'LD HL,#0000', 'LD D,H',
                         'LD B,#FF', 'EXX'] + direction +
                        ['LD (#D18B),A', 'LD A,(#D18C)', 'AND A', 'JP #D73B'])
        assert read in code
    sequence(0xD73B, ['LD A,L', 'AND #1F', 'CP #20'])
    return dict(
        method='contiguous_instruction_sequences_checked_against_original_CONTROL0',
        full_width_calls=[dict(call=site, target=target, following_call=site + 3)
                          for site, target in fills],
        full_width_flags_replaced_at=0xD572,
        full_width_return_frame_restore=0xD605,
        left_setup_call_sites=[0xD3F8, 0xD3FE],
        left_half_saved_af_sites=[0xD1B6, 0xD1CB],
        left_half_internal_flags_replaced_at=0xD73C,
        left_half_saved_flags_remain_part_of_return_contract=True,
        callers_beyond_circle_dispatch_proved=False,
        whole_raster_mode_independence_proved=False)


def archived_provenance(instructions, current):
    archive_path = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenSources.zip'
    digest = sha256(archive_path.read_bytes()).hexdigest()
    assert digest == 'd3a9efb3b7d4dbd9a2c44f5ed4d43801723a2a9f6393e7266c7ebb57c6c3647b'
    with ZipFile(archive_path) as archive:
        disk = archive.read('awk1.trd')
        _, old, _ = read_entry(disk, b'CONTROL0C')
        _, effect, _ = read_entry(disk, b'EFF     c')
        _, source, _ = read_entry(disk, b'STARHSUNa')
    assert len(effect) == 0x535 and old[0x600:0xB35] == effect
    assert source.count(b'SEDETECT\x06\x84\x05g\x06\x830\r') == 1
    assert source.count(b'\x03~,(SEDETECT)') == 15
    assert source.count(b'(SEDETECT),\x05~') == 2
    start, end, delta = 0xD18D, 0xD9DE, 0x535
    candidate = bytearray(old[start - 0xC000 + delta:end - 0xC000 + delta])
    expected = current[start - 0xC000:end - 0xC000]
    equal = shifted = instruction_bytes = 0
    for row in instructions:
        if row['slot'] != 22 or not start <= row['address'] < end:
            continue
        offset = row['address'] - start
        raw = bytes.fromhex(row['hex'])
        prior = bytes(candidate[offset:offset + len(raw)])
        instruction_bytes += len(raw)
        if prior == raw:
            equal += 1
        else:
            # Разрешена только разность последнего 16-битного операнда, опкод и остальные байты неизменны.
            assert len(raw) >= 3 and prior[:-2] == raw[:-2]
            assert int.from_bytes(prior[-2:], 'little') == int.from_bytes(raw[-2:], 'little') + delta
            candidate[offset + len(raw) - 2:offset + len(raw)] = raw[-2:]
            shifted += 1
    assert (equal, shifted, instruction_bytes) == (1025, 222, 2075)
    # Проверка всего блока включает и 54 байта вне декодированных инструкций.
    assert len(candidate) == 2129 and candidate == expected
    assert old[0xD6C1 - 0xC000] == current[0xD18C - 0xC000] == 0
    return dict(archive_sha256=digest, source='awk1.trd:STARHSUN.a',
        compiled='awk1.trd:CONTROL0.C', archived_identifier='SEDETECT',
        archived_mode_address=0xD6C1, current_mode_address=0xD18C,
        archived_code_start=start + delta, current_code_start=start,
        code_bytes=2129, decoded_instruction_bytes=2075, other_compared_bytes=54,
        identical_instructions=equal, changed_terminal_word_operands=shifted,
        operand_delta=delta, delta_equals_removed_effect_bytes=True,
        normalized_block_sha256=sha256(candidate).hexdigest(),
        archived_named_reads=15, archived_named_writes=2,
        identifier_expansion_or_graphical_intent_proved=False)


def known_action_return_paths(flow):
    """Проверка двух зарегистрированных продолжений после банкового рисования."""
    instructions = next(region['instructions'] for region in flow if region['name'] == 'Action')
    code = {row['address']: row for row in instructions}
    original = payload(17)

    def sequence(start, operations):
        address = start
        for operation in operations:
            row = code[address]
            assert row['slot'] == 17 and row['operation'] == operation
            raw = bytes.fromhex(row['hex'])
            assert original[row['offset']:row['offset'] + len(raw)] == raw
            address += len(raw)

    # Восстановление BC/IY/DE не трогает F, DEC C заменяет всё кроме Carry.
    sequence(0x6B48, ['CALL #6C7E', 'POP BC', 'POP IY', 'POP DE',
                       'DEC C', 'JR NZ,#6B64'])
    # Следующий обход начинается с OR, до него нет проверки входных флагов.
    sequence(0xE0C5, ['CALL NZ,#6A6E', 'CALL #6B16'])
    sequence(0x6B16, ['LD A,#80', 'LD (#9B87),A', 'LD (#9B88),A',
                       'LD (#9B89),A', 'LD A,(#688B)', 'OR A', 'RET Z'])
    return dict(
        method='known_current_ACTION_continuations_checked_against_original_bytes',
        banked_body_return=0x6B4B, flags_replaced_except_carry_at=0x6B4F,
        mode_AND_carry_is_zero_for_all_256_values=True,
        transformed_body_return=0xE0C8, following_entry=0x6B16,
        all_incoming_flags_replaced_at=0x6B24,
        arbitrary_indirect_callers_excluded=False,
        primary_mask_real_caller_proved=False)


def writer_entry_contexts(code, original):
    """Связь двух писателей с их входами и принятой классификацией, без запуска Knowledge."""
    for entry, operations in (
        (0xD21A, ['CALL #D9DE', 'CP #09', 'RET C', 'XOR A', 'LD (#D18C),A', 'JP #D232']),
        (0xD227, ['CALL #D9DF', 'CP #09', 'RET C', 'LD A,#01', 'LD (#D18C),A'])):
        address = entry
        for operation in operations:
            row = code[address]
            assert row['slot'] == 22 and row['operation'] == operation
            raw = bytes.fromhex(row['hex'])
            assert original[row['offset']:row['offset'] + len(raw)] == raw
            address += len(raw)
        assert address == (0xD227 if entry == 0xD21A else 0xD232)
    # Чтение только литеральной классификации, исследовательские импорты не исполняются.
    knowledge_path = ROOT / 'Tools/Disasm/Research/Knowledge.py'
    tree = ast.parse(knowledge_path.read_text(encoding='utf-8-sig'))
    assignment, = [node for node in tree.body if isinstance(node, ast.Assign)
                   and any(isinstance(target, ast.Name) and target.id == 'FUNCTION_USAGE'
                           for target in node.targets)]
    usage = ast.literal_eval(assignment.value)[('Controls', 0xD227)]
    assert usage['status'] == 'unused_in_current_version' and not usage['global_unreachability_proved']
    reference_path = ROOT / usage['reference_report']
    reference = json.loads(reference_path.read_bytes())
    assert reference['passed'] and reference['target'] == 0xD227
    assert not reference['registered_direct_transfers'] and not reference['global_unreachability_proved']
    registry_path = ROOT / 'Tools/Disasm/Reports/ModifiedCode.json'
    assert reference['registered_modified_transfers']['registry_sha256'] == sha256(registry_path.read_bytes()).hexdigest()
    return dict(main_entry=0xD21A, main_writer=0xD221, main_value=0,
                alternate_entry=0xD227, alternate_writer=0xD22F, alternate_value=1,
                alternate_entry_usage=usage, reference_report=usage['reference_report'],
                reference_report_sha256=sha256(reference_path.read_bytes()).hexdigest(),
                current_modified_code_registry_checked=True,
                both_writes_require_large_radius_return=True,
                main_JP_skips_alternate_entry=True, alternate_fallthrough_to_common_tail=0xD232,
                current_Mode_constant_in_all_game_states_proved=False,
                all_indirect_writers_exhausted=False)


def main():
    flow = json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    instructions = next(region['instructions'] for region in flow if region['name'] == 'Controls')
    code = {row['address']: row for row in instructions}
    original = payload(22)
    reads = [row['address'] for row in instructions if row['operation'] == 'LD A,(#D18C)']
    writes = [row['address'] for row in instructions if row['operation'] == 'LD (#D18C),A']
    expected_reads = [0xD19B, 0xD1AF, 0xD1C4, 0xD1D8, 0xD1ED, 0xD201, 0xD209,
                      0xD212, 0xD43D, 0xD473, 0xD4D9, 0xD4F9, 0xD52A, 0xD55B, 0xD57B]
    assert reads == expected_reads and writes == [0xD221, 0xD22F]
    # Привязка всех найденных команд к физическим байтам исходного CONTROL0.
    for address in reads + writes:
        row = code[address]
        assert row['slot'] == 22
        raw = bytes.fromhex(row['hex'])
        assert original[row['offset']:row['offset'] + len(raw)] == raw
    assert code[0xD220]['operation'] == 'XOR A'
    assert code[0xD22D]['operation'] == 'LD A,#01'
    # Ручные точки замены зависимости сверяются с исходными командами графа.
    normalized = {
        0xD19B: (0xD833, 'LD A,E', 0xD834, 'AND #1F'),
        0xD1AF: (0xD833, 'LD A,E', 0xD834, 'AND #1F'),
        0xD1C4: (0xD73B, 'LD A,L', 0xD73C, 'AND #1F'),
        0xD1D8: (0xD73B, 'LD A,L', 0xD73C, 'AND #1F'),
        0xD1ED: (0xD633, 'LD A,E', 0xD634, 'SUB L'),
        0xD201: (0xD633, 'LD A,E', 0xD634, 'SUB L'),
        0xD43D: (0xD441, 'LD A,E', 0xD442, 'AND #1F'),
        0xD473: (0xD479, 'LD A,(#D17F)', 0xD47C, 'BIT 1,A'),
        0xD4D9: (0xD4DD, 'LD A,E', 0xD4DE, 'OR #1F'),
        0xD52A: (0xD52E, 'LD A,B', 0xD531, 'INC A'),
        0xD55B: (0xD55F, 'LD A,C', 0xD562, 'SLL C'),
        0xD57B: (0xD57F, 'LD A,L', 0xD580, 'AND #E0'),
    }
    rows = []
    for address, (a_site, a_op, f_site, f_op) in normalized.items():
        assert code[a_site]['operation'] == a_op and code[f_site]['operation'] == f_op
        rows.append(dict(read=address, category='dependency_replaced_in_known_path',
                         a_replaced_at=a_site, flags_normalized_at=f_site,
                         flags_operation=f_op,
                         note='INC сохраняет Carry, но AND A перед ним уже делает Carry=0' if address == 0xD52A else ''))
    assert [code[a]['operation'] for a in (0xD4FC, 0xD4FD, 0xD4FE, 0xD500)] == [
        'AND A', 'LD A,B', 'LD B,#00', 'RET']
    rows.append(dict(read=0xD4F9, category='logical_flags_returned', return_at=0xD500))
    for address, branch in ((0xD209, 0xD58A), (0xD212, 0xD595)):
        assert code[address + 3]['operation'] == 'AND A'
        assert code[address + 4]['operation'] == 'LD A,C'
        assert code[address + 5]['operation'] == f'JP #{branch:04X}'
        assert code[0xD5A2]['operation'] == 'PUSH AF'
        rows.append(dict(read=address, category='logical_flags_saved_in_row_frame',
                         row_entry=branch, save_af_at=0xD5A2))
    assert len(rows) == 15
    report = dict(passed=True, method='static_instruction_and_manual_dependency_classification',
        source_control0_sha256=sha256(original).hexdigest(), mode_address=0xD18C,
        separate_direction_address=0xD18B, direct_reads=sorted(rows, key=lambda row: row['read']),
        direct_writers=[dict(address=0xD221, value=0), dict(address=0xD22F, value=1)],
        writer_entry_contexts=writer_entry_contexts(code, original),
        archived_provenance=archived_provenance(instructions, original),
        returned_flag_paths=returned_flag_paths(code, original),
        known_action_return_paths=known_action_return_paths(flow),
        absolute_and_logical_domain=absolute_and_logical_domain(flow, original),
        full_interprocedural_dataflow_proved=False, indirect_accesses_excluded=False,
        unusedness_proved=False, original_graphics_intent_proved=False,
        assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/CircleModeConsumers.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Проверены 15 прямых чтений и два писателя D18C, три пути сохраняют зависимые флаги.')


if __name__ == '__main__':
    main()
