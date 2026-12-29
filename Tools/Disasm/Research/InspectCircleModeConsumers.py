"""Статический разбор прямых чтений D18C, отдельно от Direction по D18B."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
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


def normalized_dependency_path(code, original, start, a_site, f_site):
    """Непрерывный путь до устранения зависимости A и F, без предположения о пропущенном коде."""
    address, trace, a_dependent, flag_mask = start, [], False, 0
    for _ in range(12):
        row = code[address]
        operation = row['operation']
        raw = bytes.fromhex(row['hex'])
        assert row['slot'] == 22 and original[row['offset']:row['offset'] + len(raw)] == raw
        trace.append(dict(PC=address, operation=operation, original_hex=raw.hex()))
        # Проверка источника полного Mode и зависимых разрядов логического F, Carry после AND равен нулю.
        if address == start:
            assert operation == 'LD A,(#D18C)'
            a_dependent = True
        elif address == start + 3:
            assert operation == 'AND A' and a_dependent
            flag_mask = 0xEC
        elif address == a_site:
            assert operation in ('LD A,E', 'LD A,L', 'LD A,B', 'LD A,C', 'LD A,(#D17F)')
            a_dependent = False
        elif address == f_site:
            assert not a_dependent
            # Расчёт оставшейся зависимости F, INC и BIT сохраняют только уже независимый Carry.
            if operation in ('INC A', 'BIT 1,A'):
                flag_mask &= 1
            else:
                assert operation in ('AND #1F', 'SUB L', 'OR #1F', 'SLL C', 'AND #E0')
                flag_mask = 0
            assert flag_mask == 0
            return dict(read=start, instructions=trace, instruction_occurrences=len(trace),
                A_and_all_F_bits_independent_at=f_site,
                Mode_dependent_F_mask_after_AND=0xEC, Carry_after_AND_is_constant_zero=True,
                no_data_store_stack_operation_or_conditional_control_before_normalization=True)
        else:
            # Проверка всего промежутка, разрешены только независимые загрузки B/C и безусловный переход.
            assert operation in ('LD B,#00', 'LD B,#FF', 'LD C,#00') or re.fullmatch(r'JP #[0-9A-F]{4}', operation)
        if operation.startswith('JP #'):
            address = int(operation[4:], 16)
        else:
            address += len(raw)
    raise AssertionError(('normalization_path_did_not_terminate', start, f_site))


def direct_incoming_flag_routes(flow,code,original):
    """Все зарегистрированные прямые рёбра в подготовители и левые половины, с контекстом области."""
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    targets={0xD208,0xD211,0xD4E4,0xD1B6,0xD1CB,0xD209,0xD212,0xD4F9}
    incoming=[];checked=0
    # Проверка всех исходных инструкций до поиска, совпадение адреса другой области не считается вызовом CONTROL.
    for group in flow:
        for row in group['instructions']:
            raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)]==raw;checked+=1
            match=re.fullmatch(r'(CALL|JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]+)',row['operation'])
            if match and int(match[3],16) in targets:
                incoming.append(dict(region=group['name'],PC=row['address'],operation=row['operation'],
                    target=int(match[3],16),slot=row['slot'],file_offset=row['offset'],disk_offset=offset))
    controls=[row for row in incoming if row['region']=='Controls']
    assert [row['PC'] for row in controls]==[0xD35C,0xD36A,0xD377,0xD385,0xD3AE,0xD3BC,0xD3C5,
        0xD3D3,0xD3F8,0xD3FB,0xD3FE,0xD401,0xD47E,0xD481]
    numeric=[row for row in incoming if row['region']!='Controls']
    assert [(row['region'],row['PC'],row['target']) for row in numeric]==[
        ('Action',0xD25A,0xD209),('Action',0xD260,0xD211),
        ('ThreeD',0xD25A,0xD209),('ThreeD',0xD260,0xD211)]
    function_bytes=(ROOT/'Tools/Disasm/Reports/Functions.json').read_bytes()
    functions=json.loads(function_bytes)
    for row in numeric:
        owners=[f for f in functions if f['region']==row['region'] and f['slot']==row['slot']
                and f['offset']<=row['file_offset']<f['end_offset']]
        assert len(owners)==1 and owners[0]['name']=='PolygonFillRows'
        row['owner_source']=owners[0]['path']
        row['same_numeric_target_not_CONTROL_circle_call']=True
    def sequence(pc,operations):
        trace=[]
        for operation in operations:
            row=code[pc];raw=bytes.fromhex(row['hex'])
            assert row['slot']==22 and row['operation']==operation
            assert original[row['offset']:row['offset']+len(raw)]==raw
            trace.append(dict(PC=pc,operation=operation));pc+=len(raw)
        return trace
    # Проверка четырёх вызовов половин после полного обновления состояния и новой геометрической проверки BIT.
    independent=[]
    for call,target in ((0xD36A,0xD1CB),(0xD385,0xD1B6),(0xD3BC,0xD1B6),(0xD3D3,0xD1CB)):
        trace=sequence(call-11,['CALL #D56C','CALL #D57B','LD A,(#D17F)','BIT 0,A',f'CALL Z,#{target:04X}'])
        independent.append(dict(call=call,target=target,geometry_BIT_at=call-2,trace=trace,
            inherited_Mode_flags_replaced_before_call=True))
    mask_loader=sequence(0xD57B,['LD A,(#D18C)','AND A','LD A,L','AND #E0','OR #01',
        'LD E,A','LD C,#FF','LD B,#00','RET'])
    # Проверка парного углового вызова, первая половина возвращает сохранённый BIT-F для второго условия.
    corner=sequence(0xD473,['LD A,(#D18C)','AND A','LD B,#00','LD A,(#D17F)',
        'BIT 1,A','CALL NZ,#D1B6','CALL Z,#D1CB'])
    from CheckCircleModePrefixDataflow import half_AF_stack_routes
    half_returns=half_AF_stack_routes(code,original)
    assert half_returns['passed'] and half_returns['all_eight_SavedAF_exits_immediately_RET']
    return dict(instructions_physically_checked=checked,original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()).hexdigest(),
        functions_registry_sha256=sha256(function_bytes).hexdigest(),
        direct_edges=incoming,CONTROL_edges=len(controls),
        numeric_other_region_edges=numeric,full_width_half_call_flag_sources=independent,
        full_width_mask_loader_trace=mask_loader,mask_loader_Carry_is_zero=True,
        corner_pair_trace=corner,corner_Mode_Carry_zero_before_BIT=True,
        corner_other_F_bits_replaced_by_geometry_BIT=True,
        corner_second_condition_requires_first_half_SavedAF_return_contract=True,
        only_direct_left_half_edges_with_Mode_seeded_SavedAF=[0xD3FB,0xD401],
        registered_direct_edges_into_three_Mode_read_interiors=[],
        half_saved_AF_return_certificate=half_returns,
        half_saved_AF_checker_sha256=sha256((Path(__file__).parent/'CheckCircleModePrefixDataflow.py').read_bytes()).hexdigest(),
        other_geometry_registers_independent_of_Mode_required=True,
        original_code_valid_frames_nonoverlap_no_IRQ_required=True,
        indirect_entries_and_all_external_flag_consumers_excluded=False,
        global_graphical_intent_proved=False,CPU_execution=False)


def returned_flag_paths(code, original):
    """Проверка продолжений трёх чтений, не теряющих флаги внутри помощника."""
    from CheckCircleModePrefixDataflow import returned_mode_flags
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
    # Проверка полных участков, на которых логический F доходит до своего сохранения либо RET.
    retained = []
    slices = {
        0xD209: ['LD A,(#D18C)', 'AND A', 'LD A,C', 'JP #D58A',
            'LD HL,#FFE0', 'LD (#D5B5),HL', 'LD HL,#3880', 'JR #D59E',
            'LD (#D600),HL', 'PUSH DE', 'PUSH AF'],
        0xD212: ['LD A,(#D18C)', 'AND A', 'LD A,C', 'JP #D595',
            'LD HL,#0020', 'LD (#D5B5),HL', 'LD HL,#308C',
            'LD (#D600),HL', 'PUSH DE', 'PUSH AF'],
        0xD4F9: ['LD A,(#D18C)', 'AND A', 'LD A,B', 'LD B,#00', 'RET'],
    }
    for start, operations in slices.items():
        address, trace = start, []
        for operation in operations:
            row = code[address]
            raw = bytes.fromhex(row['hex'])
            assert row['operation'] == operation and row['slot'] == 22
            assert original[row['offset']:row['offset'] + len(raw)] == raw
            trace.append(dict(PC=address, operation=operation, original_hex=raw.hex()))
            # Проверка отсутствия иной команды изменения F или чтения условий между AND и границей.
            assert operation == 'AND A' or operation.startswith(('LD ', 'JP #', 'JR #', 'PUSH ')) or operation == 'RET'
            address = int(operation.split('#')[1], 16) if operation.startswith(('JP #', 'JR #')) else address + len(raw)
        assert trace[-1]['PC'] == (0xD500 if start == 0xD4F9 else 0xD5A2)
        retained.append(dict(read=start, instructions=trace,
            logical_Mode_F_preserved_to_boundary=True, conditional_branch_before_boundary=False,
            A_replaced_from='B' if start == 0xD4F9 else 'C',
            boundary='RET' if start == 0xD4F9 else 'PUSH AF'))
    # Проверка первого условного перехода заливки, сохранённый F остаётся в рамке, рабочий F заменяется.
    prefix = ['LD L,A', 'LD H,#04'] + ['ADD HL,HL'] * 5 + [
        'LD DE,#001F', 'ADD HL,DE', 'PUSH BC', 'DEC B', 'INC B', 'JR Z,#D605']
    address, mask, prefix_trace = 0xD5A3, 0xEC, []
    for operation in prefix:
        row = code[address]
        raw = bytes.fromhex(row['hex'])
        assert row['slot'] == 22 and row['operation'] == operation
        assert original[row['offset']:row['offset'] + len(raw)] == raw
        if operation.startswith('ADD HL,'):
            mask &= 0xC4
        elif operation in ('DEC B', 'INC B'):
            mask &= 1
        elif operation == 'JR Z,#D605':
            assert mask == 0 and address == 0xD5B2
        prefix_trace.append(dict(PC=address, operation=operation, remaining_Mode_F_mask=mask))
        address += len(raw)
    # Повторное использование полного проверочного разбора цикла и реальной рамки, без дублирования его правил.
    strip_certificate = returned_mode_flags(code, original)
    assert strip_certificate['saved_AF_at'] == 0xD5A2
    assert strip_certificate['final_AF_restored_at'] == 0xD606
    assert strip_certificate['row_pixels_and_control_independent_of_Mode_under_preconditions']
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
        retained_logical_F_continuous_paths=retained,
        full_width_first_condition_prefix=prefix_trace,
        full_width_working_F_independent_before_first_condition_at=0xD5B0,
        saved_F_in_stack_frame_not_erased_by_working_flag_normalization=True,
        full_strip_dependency_certificate=strip_certificate,
        full_strip_dependency_checker_sha256=sha256(
            (Path(__file__).parent / 'CheckCircleModePrefixDataflow.py').read_bytes()).hexdigest(),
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
    # Поиск точного авторского имени во всех распознанных исходниках сохраняет
    # исходные строки, но не приписывает имени графическое назначение.
    from InspectUnresolvedAuthorSymbols import inspect_all
    search = inspect_all(['SEDETECT'])
    mentions = search['text_mentions']
    assert len(mentions) == 18
    assert all(row['member'] == 'awk1.trd' and row['source'] == 'STARHSUNa'
               for row in mentions)
    assert not search['structured_storm_inspection']['mentions']
    name_search = dict(
        method=search['method'], archive_sha256=search['archive_sha256'],
        text_source_entries=search['text_source_entries'],
        structured_source_entries=search['structured_source_entries'],
        text_mentions=mentions, structured_mentions=[],
        search_script_sha256=sha256((Path(__file__).parent /
            'InspectUnresolvedAuthorSymbols.py').read_bytes()).hexdigest(),
        exact_name_search_does_not_exclude_other_names_or_numeric_accesses=True,
        original_graphical_intent_established=False)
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
        exact_author_name_search=name_search,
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


def inspect_archived_circle_entries():
    """Сравнение двух входов большого контура и кандидатов на прямой вызов."""
    from math import cos, floor, tau
    from CheckCity53AwakenVariant import check_scl
    from CheckMissionOfferArchivePresence import find_all, iter_packed_streams
    from CheckStationFlightCycle import DISK

    both_entries = re.compile(
        rb'\xcd(..)\xfe\x09\xd8\xaf\x32(?P<mode>..)\xc3(..)'
        rb'\xcd(..)\xfe\x09\xd8\x3e\x01\x32(?P=mode)\xcd(..)\xc9', re.S)
    transfer_opcodes = {0xC3, 0xCD, *range(0xC2, 0x100, 8), *range(0xC4, 0x100, 8)}
    images = [('original.trd', DISK)]
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    for path in sorted(archives.glob('*.zip')):
        with ZipFile(path) as archive:
            images.extend((name, archive.read(name)) for name in archive.namelist()
                          if name.lower().endswith(('.trd', '.scl')))
    editions = []
    decoded_streams = 0
    table = None
    for name, image in images:
        for offset, codec, data in [(None, None, image), *iter_packed_streams(image)]:
            decoded_streams += codec is not None
            for entry in both_entries.finditer(data):
                low_helper, mode, tail, high_helper, mask_tail = (
                    int.from_bytes(raw, 'little') for raw in entry.groups())
                assert high_helper == low_helper + 1 and mask_tail == tail + 4
                first_entry, second_entry = tail - 24, tail - 11
                origin = entry.start()
                assert len(entry[0]) == 28
                callers = [at - 1 for at in find_all(data, first_entry.to_bytes(2, 'little'))
                           if at and data[at - 1] in transfer_opcodes]
                caller, = callers
                assert data[caller - 5] == 0xCD
                assert data[caller - 2:caller] == bytes.fromhex('a7 c8') and data[caller] == 0xCD
                assert data[caller + 3] == 0xC9
                candidates = [at - 1 for at in find_all(data, second_entry.to_bytes(2, 'little'))
                              if at and data[at - 1] in transfer_opcodes]
                if candidates:
                    assert name == 'SPACE.SCL' and offset is None and candidates == [0x61AF]
                    directory, file_start = check_scl(image)
                    for header in directory:
                        if header[:9] == b'SPACE   C':
                            break
                        file_start += header[13] * 256
                    else:
                        raise AssertionError('В каталоге SPACE.SCL нет файла SPACE.C')
                    assert file_start == 0x255D and int.from_bytes(header[9:11], 'little') == 0x6000
                    table_start = file_start + 0x3C00
                    cosine = image[table_start:table_start + 256]
                    expected = bytes(0 if i in (64, 192) else floor(64 * cos(tau * i / 256)) & 255
                                     for i in range(256))
                    assert cosine == expected
                    assert image[0x61AF:0x61B2] == bytes.fromhex('e4 e3 e1')
                    table = dict(file='SPACE.C', table_address=0x9C00, source_offset=table_start,
                                 size=len(cosine), sha256=sha256(cosine).hexdigest(),
                                 apparent_transfer_offset=0x61AF, table_indices=[82, 83, 84])
                editions.append(dict(member=name, packed_offset=offset, codec=codec,
                                     binary_sha256=sha256(data).hexdigest(),
                                     entry_offset=origin, mode_address=mode,
                                     normal_entry=first_entry, alternate_entry=second_entry,
                                     normal_caller_offset=caller, normal_caller_bytes=data[caller - 5:caller + 4].hex(),
                                     normal_entry_bytes=entry[0][:13].hex(),
                                     alternate_entry_bytes=entry[0][13:].hex(),
                                     raw_alternate_transfer_candidates=candidates))
    assert (len(images), decoded_streams, len(editions)) == (12, 144, 6)
    assert table is not None
    addresses = sorted({row['alternate_entry'] for row in editions})
    extended = inspect_cross_file_circle_transfers(images, addresses, cosine, transfer_opcodes)
    report = dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                  images=len(images), decoded_streams=decoded_streams, editions=editions,
                  cosine_table=table, verified_alternate_callers=0,
                  cross_file_alternate_transfers=extended,
                  original_graphics_intent_proved=False, assembly_executed=False)
    (ROOT / 'Tools/Disasm/Reports/CircleArchivedEntriesInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return report


def inspect_cross_file_circle_transfers(images, addresses, cosine, opcodes):
    from CheckMissionOfferArchivePresence import find_all, iter_packed_streams

    candidates = []
    streams_by_depth = [0, 0, 0]
    status_suffix = 'татус'.encode('cp866')
    cosine_entry = 0xE1E3
    cosine_index = 82
    assert cosine[cosine_index:cosine_index + 3] == bytes.fromhex('e4e3e1')

    def visit(member, data, path):
        children = list(iter_packed_streams(data)) if len(path) < len(streams_by_depth) else []
        packed_bodies = []
        for offset, codec, _ in children:
            field = offset + len(codec) + 2
            packed = int.from_bytes(data[field:field + 2], 'little')
            packed_bodies.append((offset, offset + packed + (8 if codec == 'hr21' else 0), codec))
        for entry in addresses:
            for operand in find_all(data, entry.to_bytes(2, 'little')):
                offset = operand - 1
                if offset < 0 or data[offset] not in opcodes:
                    continue
                start = offset - cosine_index
                encoded = [item for item in packed_bodies if item[0] + 8 <= offset and offset + 3 <= item[1]]
                if entry == cosine_entry and start >= 0 and data[start:start + len(cosine)] == cosine:
                    classification = 'cosine_table'
                elif offset >= 2 and data[offset - 2:offset + 3] == status_suffix:
                    classification = 'status_text_suffix'
                else:
                    classification = 'encoded_stream' if encoded else 'unresolved_numeric_match'
                candidates.append(dict(member=member, path=path, offset=offset, entry=entry,
                    bytes=data[offset:offset + 3].hex(), classification=classification,
                    enclosing_encoded_ranges=encoded, context_hex=data[max(0, offset - 5):offset + 8].hex()))
        for offset, codec, expanded in children:
            streams_by_depth[len(path)] += 1
            visit(member, expanded, [*path, dict(offset=offset, codec=codec)])

    for member, data in images:
        visit(member, data, [])
    assert streams_by_depth[0] == 144 and sum(streams_by_depth[1:]) == 25
    counts = Counter(row['classification'] for row in candidates)
    assert candidates and not any(row['entry'] == 0xD227 for row in candidates)
    unresolved = [row for row in candidates if row['classification'] == 'unresolved_numeric_match']
    awk5 = dict(images)['awk5.trd']
    catalog_slot = 20
    header = awk5[catalog_slot * 16:(catalog_slot + 1) * 16]
    assert header[:9] == b'EFECT2  C'
    start = (header[15] * 16 + header[14]) * 256
    logical_length = int.from_bytes(header[11:13], 'little')
    assert [(row['member'], row['offset'] - start) for row in unresolved] == [
        ('awk5.trd', 0x2E32), ('awk5.trd', 0x3459)]
    for row in unresolved:
        assert not row['path'] and start <= row['offset'] < start + logical_length
        row['trd_owner'] = dict(slot=catalog_slot, name='EFECT2.C', file_offset=row['offset'] - start)
    return dict(addresses=addresses, streams_by_depth=streams_by_depth, counts=counts,
        candidates=candidates, searches_other_files_and_streams=True,
        numeric_candidates_only=True, indirect_transfers_included=False)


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
                         continuous_dependency_path=normalized_dependency_path(
                             code, original, address, a_site, f_site),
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
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        source_control0_sha256=sha256(original).hexdigest(), mode_address=0xD18C,
        separate_direction_address=0xD18B, direct_reads=sorted(rows, key=lambda row: row['read']),
        direct_writers=[dict(address=0xD221, value=0), dict(address=0xD22F, value=1)],
        writer_entry_contexts=writer_entry_contexts(code, original),
        archived_provenance=archived_provenance(instructions, original),
        returned_flag_paths=returned_flag_paths(code, original),
        direct_incoming_flag_routes=direct_incoming_flag_routes(flow,code,original),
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
