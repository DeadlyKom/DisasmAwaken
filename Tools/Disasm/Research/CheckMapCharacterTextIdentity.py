"""Имена и системы NABONS из архива, реально сохранённые в текущем STATIONF.

Документация: ../../../Docs/AuxiliaryMapPoints.md#имена-персонажей-в-текущем-образе
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from ArchivedSourceInventory import ARCHIVE_SHA256, load_sources


ROOT = Path(__file__).resolve().parents[3]


def constant_HL_candidates(flow, functions, targets, *, observed_pair='HL'):
    """Точные константы выбранной пары в коротких прямолинейных префиксах."""
    hits = []
    supported = 0
    pairs = {'HL': 'HL', 'DE': 'DE', 'BC': 'BC'}
    if observed_pair in ('IX', 'IY'):
        pairs[observed_pair] = (observed_pair + 'H', observed_pair + 'L')
    assert observed_pair in pairs
    words = '|'.join(pairs)
    bytes_ = '[ABCDEHL]' if observed_pair == 'HL' else f'{observed_pair}[HL]|[ABCDEHL]'
    word_load = re.compile(rf'LD ({words}),#([0-9A-F]{{4}})')
    byte_load = re.compile(rf'LD ({bytes_}),#([0-9A-F]{{2}})')
    byte_copy = re.compile(rf'LD ({bytes_}),({bytes_})')
    word_step = re.compile(rf'(INC|DEC) ({words})')
    inc_dec_byte = re.compile(rf'(INC|DEC) ({bytes_})')
    add_pair = re.compile(rf'ADD (HL|{observed_pair}),({words}|SP)')
    for region in flow:
        rows = region['instructions']
        leaders = {row['address'] for row in functions if row['region'] == region['name']}
        for index, row in enumerate(rows):
            if row['operation'].startswith(('CALL ', 'JP ', 'JR ', 'DJNZ ', 'RET', 'RST ')):
                if index + 1 < len(rows):
                    leaders.add(rows[index + 1]['address'])
                match = re.search(r'#([0-9A-F]{4})$', row['operation'])
                if match:
                    leaders.add(int(match[1], 16))
        registers = {}
        trace = []
        end = None

        def pair(name):
            high, low = pairs[name]
            if high in registers and low in registers:
                return registers[high] * 256 + registers[low]

        def store(name, value):
            high, low = pairs[name]
            registers.pop(high, None)
            registers.pop(low, None)
            if value is not None:
                registers[high], registers[low] = value >> 8, value & 255

        for row in rows:
            pc, operation = row['address'], row['operation']
            if pc != end or pc in leaders:
                registers.clear()
                trace = []
            old_value = pair(observed_pair)
            recognized = True
            word = word_load.fullmatch(operation)
            byte = byte_load.fullmatch(operation)
            copy = byte_copy.fullmatch(operation)
            step = word_step.fullmatch(operation)
            add = add_pair.fullmatch(operation)
            byte_step = inc_dec_byte.fullmatch(operation)
            immediate_alu = re.fullmatch(r'(ADD A,|SUB |AND |OR |XOR )#([0-9A-F]{2})', operation)
            if word:
                store(word[1], int(word[2], 16))
            elif byte:
                registers[byte[1]] = int(byte[2], 16)
            elif copy:
                value = registers.get(copy[2])
                registers.pop(copy[1], None)
                if value is not None:
                    registers[copy[1]] = value
            elif step:
                value = pair(step[2])
                store(step[2], None if value is None else (value + (1 if step[1] == 'INC' else -1)) & 65535)
            elif add and add[2] in pairs and (add[2] in ('DE', 'BC') or add[1] == add[2]):
                left, right = pair(add[1]), pair(add[2])
                store(add[1], None if left is None or right is None else (left + right) & 65535)
            elif operation == 'EX DE,HL':
                left, right = pair('HL'), pair('DE')
                store('HL', right)
                store('DE', left)
            elif operation == 'XOR A':
                registers['A'] = 0
            elif byte_step:
                value = registers.get(byte_step[2])
                registers.pop(byte_step[2], None)
                if value is not None:
                    registers[byte_step[2]] = (value + (1 if byte_step[1] == 'INC' else -1)) & 255
            elif immediate_alu:
                value = registers.pop('A', None)
                operand = int(immediate_alu[2], 16)
                if value is not None:
                    operator = immediate_alu[1]
                    calculated = {'ADD A,': lambda: value + operand,
                                  'SUB ': lambda: value - operand,
                                  'AND ': lambda: value & operand,
                                  'OR ': lambda: value | operand,
                                  'XOR ': lambda: value ^ operand}[operator]()
                    registers['A'] = calculated & 255
            elif operation in ('RRCA', 'RLCA'):
                value = registers.pop('A', None)
                if value is not None:
                    registers['A'] = ((value >> 1) | (value << 7)) & 255 if operation == 'RRCA' else ((value << 1) | (value >> 7)) & 255
            else:
                recognized = False
                registers.clear()
                trace = []
            if recognized:
                supported += 1
                trace.append(dict(address=pc, operation=operation))
                value = pair(observed_pair)
                if value in targets and value != old_value:
                    hits.append(dict(region=region['name'], value=value, instruction_prefix=list(trace)))
            end = pc + len(bytes.fromhex(row['hex']))
    return dict(method='constant_only_straight_line_HL_prefixes', candidates=hits,
                supported_instruction_positions=supported,
                register_pair_loads=True, split_high_low_byte_loads=True,
                byte_register_copies=True, INC_DEC_pairs=True, ADD_HL_pairs=True,
                EX_DE_HL=True, XOR_A_zero=True,
                byte_INC_DEC_and_immediate_A_ALU=True, RRCA_RLCA_without_input_Carry=True,
                ADC_SBC_RLA_RRA_and_flag_inference_supported=False,
                unknown_operations_calls_branches_and_function_roots_reset_all_facts=True,
                memory_reads_and_stack_values_not_propagated=True,
                branch_joins_and_cross_call_values_not_propagated=True,
                self_modified_runtime_operands_not_modelled=True,
                candidate_is_not_resource_pointer_or_runtime_bank_proof=True,
                all_computed_pointers_excluded=False)


def check_constant_prefix_controls():
    """Положительные и отрицательные примеры проверяются настоящими Z80-командами в отдельной RAM."""
    from CheckMusic import Simulator, PC, SP
    from InspectZ80 import decoder
    controls = []
    fixtures = (
        ('split_bytes', '26E02EFC', None, True),
        ('base_plus_offset', '2100E011FC0019', None, True),
        ('word_wrap', '21FFFF2311FCE019', None, True),
        ('exchange', '11FCE0EB', None, True),
        ('byte_copy', '3EE0672EFC', None, True),
        ('add_immediate', '3E60C680672EFC', None, True),
        ('sub_immediate', '3EF0D610672EFC', None, True),
        ('byte_wrap_sub', '3E10D630672EFC', None, True),
        ('mask_immediate', '3EFAE6E0672EFC', None, True),
        ('or_immediate', '3EC0F620672EFC', None, True),
        ('xor_immediate', '3EFFEE1F672EFC', None, True),
        ('inc_high_byte', '26DF242EFC', None, True),
        ('dec_low_byte', '26E02EFD2D', None, True),
        ('rotate_right_A', '3E070F0F0F672EFC', None, True),
        ('rotate_left_A', '3E7007672EFC', None, True),
        ('ADC_not_inferred', '3E6F37CE70672EFC', None, False),
        ('SBC_not_inferred', '3EDFB7DEFF672EFC', None, False),
        ('call_cuts_facts', '26E0CD10602EFC', bytes.fromhex('C9'), False),
        ('branch_cuts_facts', '26E018002EFC', None, False),
        ('RAM_load_not_propagated', '2A1060', bytes.fromhex('FCE0'), False),
    )
    for name, hex_bytes, extra, expected_hit in fixtures:
        raw = bytes.fromhex(hex_bytes)
        memory = bytearray(65536)
        memory[0x6000:0x6000 + len(raw)] = raw
        if extra is not None:
            memory[0x6010:0x6010 + len(extra)] = extra
        rows = [dict(address=row.address, operation=row.operation, hex=row.bytes.hex())
                for row in decoder(memory).disassemble(0x6000, 0x6000 + len(raw), base='h')]
        flow = [dict(name='Synthetic', instructions=rows)]
        inference = constant_HL_candidates(flow, [], (0xE0FC,))
        assert bool(inference['candidates']) == expected_hit, name
        predicted = {row['instruction_prefix'][-1]['address']: row['value'] for row in inference['candidates']}
        cpu = Simulator(memory)
        cpu.registers[PC] = 0x6000
        cpu.registers[SP] = 0x7FFE
        observed = {}
        # Проверка каждого предсказанного значения после соответствующей настоящей инструкции.
        for steps in range(32):
            pc = cpu.registers[PC]
            if pc == 0x6000 + len(raw):
                break
            assert 0x6000 <= pc < 0x6000 + len(raw) or name == 'call_cuts_facts' and pc == 0x6010
            cpu.run()
            if pc in predicted:
                value = 256 * cpu.registers[6] + cpu.registers[7]
                assert value == predicted[pc], (name, pc, value)
                observed[pc] = value
        else:
            raise AssertionError(('Нет конца синтетического профиля', name))
        assert observed == predicted
        assert cpu.registers[6:8] == [0xE0, 0xFC], name
        controls.append(dict(name=name, bytes_hex=hex_bytes, extra_bytes_hex=extra.hex() if extra else None,
                             static_candidate_found=expected_hit, final_CPU_HL=0xE0FC,
                             candidate_values_checked_by_CPU=True, CPU_steps=steps,
                             synthetic_RAM_not_game_memory=True))
    return controls


def full_text_address_inventory(flow, functions, manifest, disk):
    """Весь нынешний ресурс строк, включая внутренние адреса, с отдельной квалификацией Station."""
    entries = {row['slot']: row for row in manifest['entries']}
    low, end = 0xE0E4, 0xE262
    codes = {region['name']: {row['address']: row for row in region['instructions']} for region in flow}
    literals, index_candidates, checked = [], [], 0
    for region in flow:
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked += 1
            values = sorted({int(value, 16) for value in re.findall(r'#([0-9A-F]{4})', row['operation'])
                             if low <= int(value, 16) < end})
            if values:
                literals.append(dict(region=region['name'], instruction=row, numeric_values=values))
            if match := re.fullmatch(r'LD (IX|IY),#([0-9A-F]{4})', row['operation']):
                base = int(match[2], 16)
                if low - 127 <= base < end + 128:
                    index_candidates.append(dict(region=region['name'], row=row, register=match[1], base=base))
    assert [(item['region'], item['row']['address'], item['register'], item['base'])
            for item in index_candidates] == [('Action', 0xE145, 'IY', 0xE14C)]
    action = codes['Action']
    candidate, = index_candidates
    assert [action[pc]['operation'] for pc in (0xE145, 0xE149, 0xE14C)] == [
        'LD IY,#E14C', 'JP #AF43', 'JP PE,#E0E2']
    paths = {}
    for name in ('ComputePatchedVector', 'MultiplySignedScaled'):
        owner, = [item for item in functions if item['region'] == 'Action' and item['name'] == name]
        paths[name] = {pc: row for pc, row in action.items() if row['slot'] == owner['slot']
                       and owner['offset'] <= row['offset'] < owner['end_offset']}
    vector, multiply = paths['ComputePatchedVector'], paths['MultiplySignedScaled']
    assert [(pc, row['operation']) for pc, row in vector.items() if 'IY' in row['operation']] == [
        (0xAFF3, 'JP (IY)')]
    assert all('IY' not in row['operation'] for row in multiply.values())
    assert all(not row['operation'].startswith(('CALL ', 'RET', 'RST ', 'OUT', 'EI'))
               for path in paths.values() for row in path.values())
    multiplier_jumps = [pc for pc, row in vector.items() if row['operation'] == 'JP #D12C']
    assert len(multiplier_jumps) == 9
    assert all(vector[pc - 4]['operation'] == f'LD IX,#{pc + 3:04X}' for pc in multiplier_jumps)
    assert multiply[0xD192]['operation'] == 'JP (IX)'
    assert all(int(match[1], 16) in multiply for row in multiply.values()
               if (match := re.fullmatch(r'(?:JP|JR) (?:[A-Z]+,)?#([0-9A-F]{4})', row['operation'])))
    assert all(int(match[1], 16) in vector or int(match[1], 16) == 0xD12C for row in vector.values()
               if (match := re.fullmatch(r'(?:JP|JR) (?:[A-Z]+,)?#([0-9A-F]{4})', row['operation'])))
    candidate.update(projection_entry=action[0xE149], projection_continuation=action[0xE14C],
                     vector_IY_exit=vector[0xAFF3], multiply_IX_exit=multiply[0xD192],
                     vector_instructions_checked=len(vector), multiply_instructions_checked=len(multiply),
                     continuation_used_as_code_target=True, indexed_text_consumer_on_this_route=False)
    prefix_inference = constant_HL_candidates(flow, functions, set(range(low, end)))
    assert [(row['region'], row['value']) for row in prefix_inference['candidates']] == [
        ('Music', 0xE0EE), ('Music', 0xE1EE)]
    station = codes['Station']
    setups = {0x67B9: 0x67AD, 0x68B1: 0x689A, 0x695A: 0x6952, 0x696B: 0x6963,
              0x79D4: 0x79CC, 0x7A2B: 0x7A25, 0x7A6B: 0x7A65, 0x7E4A: 0x7E44,
              0xAA22: 0xAA1D, 0xAA26: 0xAA1D}
    own = [row for row in literals if row['region'] in ('Station', 'StationBoot')]
    assert [(row['region'], row['instruction']['address']) for row in own] == [('Station', pc) for pc in setups]
    selector = [station[pc] for pc in sorted(station) if 0x6396 <= pc <= 0x63A9]
    assert [row['operation'] for row in selector] == [
        'PUSH BC', 'LD C,A', 'LD A,(#6306)', 'AND #F8', 'OR C', 'POP BC',
        'PUSH BC', 'LD (#6306),A', 'LD BC,#7FFD', 'OUT (C),A', 'POP BC', 'RET']
    assert all((((shadow & 0xF8) | 0x14) & 7) == 4 for shadow in range(256))
    for item in own:
        pc = item['instruction']['address']
        cursor = setups[pc]
        assert station[cursor]['operation'] == 'LD A,#14'
        assert station[cursor + 2]['operation'] == 'CALL #6396'
        prefix = [station[cursor], station[cursor + 2]]
        cursor += 5
        while cursor <= pc:
            row = station[cursor]
            if cursor != pc:
                assert not row['operation'].startswith(('CALL ', 'JP ', 'JR ', 'RET', 'OUT')) or (
                    cursor == 0x67B7 and row['operation'] == 'JR Z,#67BC')
            prefix.append(row)
            cursor += len(bytes.fromhex(row['hex']))
        item.update(qualified_target_region='D3D', qualified_target_slot=6, expected_upper_bank=4,
                    bank_selection_prefix=prefix, original_prefix_and_unlocked_paging_required=True)
    modified_bytes = (ROOT / 'Tools/Disasm/Reports/ModifiedCode.json').read_bytes()
    registered = {row['writer'] for row in json.loads(modified_bytes)
                  if row['region'] == 'Station' and row['target'] == 0xE146 and row['target_region'] == 'D3D'}
    assert registered == {0x67B9, 0x79D4, 0x7A2B, 0x7A6B, 0x7E4A}
    boot = codes['StationBoot']
    loader = [boot[pc] for pc in sorted(boot) if 0x408F <= pc <= 0x40A9]
    assert [row['operation'] for row in loader] == [
        'LD A,#13', 'CALL #639F', 'LD HL,#4033', 'LD DE,#5CDD', 'LD BC,#0009',
        'LDIR', 'LD HL,#DB00', 'LD C,#0E', 'LD A,#03', 'CALL #3D13', 'CALL #DB00']
    filename = disk[entries[4]['offset'] + 0x34C:entries[4]['offset'] + 0x355]
    assert filename == disk[10 * 16:10 * 16 + 9] == b'MUZ1    C'
    for item in prefix_inference['candidates']:
        final_pc = item['instruction_prefix'][-1]['address']
        row = codes['Music'][final_pc]
        assert row['slot'] == 10
        item.update(qualified_source_slot=10, normal_station_load_bank=3,
                    normal_loader_origin=0xDB00, current_bank0_text_pointer_proved=False)
    return dict(first_address=low, end_address_exclusive=end, resource_bytes=end - low,
        original_instructions_physically_checked=checked, literal_sites=literals,
        immediate_signed_index_base_candidates=index_candidates,
        constant_HL_prefix_inference=prefix_inference, station_sites=own,
        all_ten_station_literals_qualified_as_bank4=True,
        selector_original_instructions=selector, context_preserving_interrupts_required=True,
        modified_code_sha256=sha256(modified_bytes).hexdigest(),
        music_loader_original_instructions=loader, music_loader_filename_hex=filename.hex(),
        successful_original_TRDOS_load_and_normal_bank_selection_required=True,
        other_region_literals_or_arbitrary_runtime_copies_exhausted=False,
        table_stack_RAM_and_control_flow_join_pointers_exhausted=False,
        character_slot_binding_established=False)


def trace_subscriber_text(resource, station):
    """Проверяет управляющие коды ресурса через исходный PrintText и DrawGlyph."""
    from CheckInsetFrame import bitmap_address
    from CheckRowHighlight import make_context
    from CheckScreenUpdate import put
    from skoolkit.pagingtracer import SliceableMemory
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import A, F, H, L, PC, SP, get_registers

    original_station, _, banks = make_context()
    assert original_station == station
    # Последний CR находится в таблице, завершающий LF принадлежит смежному ресурсу.
    stream = station[0x80E4:0x8263]
    assert stream == resource + b'\n' and resource.endswith(b'\r')
    records = [record + b'\n' for record in stream[:-1].split(b'\n')]
    assert len(records) == 17 and b''.join(records) == stream
    profiles = []
    for column, origin_x, origin_y in ((112, 0, 0), (144, 3, 5)):
        memory = SliceableMemory(banks=[bank.copy() for bank in banks], out7ffd=0x10)
        cpu = Simulator(memory)
        put(memory, 0x4000, bytes(6912))
        for address, value in ((0x6320, 0), (0x6321, 0), (0xAEAB, 184), (0xAEB3, 230),
                (0xAEBB, origin_x), (0xAEBF, 0), (0xAEC7, origin_y), (0xAECB, 0),
                (0xBD26, 0), (0xBD73, column)):
            memory[address] = value
        assert bytes(memory[0xAED5:0xAED8]) == bytes.fromhex('68 48 26')
        assert memory[0xBD4F] == 0xC3
        expected_bitmap = bytearray(6144)
        pointer = 0xE0E4
        x = y = 0
        placements = []
        for record in records:
            assert record.count(2) == 1 and record.endswith(b'\n')
            expected_glyphs = []
            for value in record[:-1]:
                if value == 2:
                    x = column
                elif value == 13:
                    x = 0
                    y += 8
                else:
                    assert value >= 32
                    expected_glyphs.append((value, x, y))
                    for row, raster in enumerate(station[0x2A00 + value * 8:0x2A08 + value * 8]):
                        for bit in range(8):
                            if raster & (0x80 >> bit):
                                px = origin_x + x + bit
                                py = origin_y + y + row
                                target = bitmap_address(py, px // 8) - 0x4000
                                expected_bitmap[target] ^= 0x80 >> (px % 8)
                    x += station[0x2900 + value]
            assert bytes(memory[pointer:pointer + len(record)]) == record
            put(memory, 0x5FF0, bytes.fromhex('FF3F'))
            cpu.registers[:] = get_registers({'PC': 0xBD08, 'HL': pointer, 'SP': 0x5FF0}, None, False)
            glyphs = []
            visited_stream_addresses = []
            for _ in range(20000):
                pc = cpu.registers[PC]
                if pc == 0x3FFF:
                    break
                if pc == 0xAE8D:
                    glyphs.append((cpu.registers[A], memory[0x6320], memory[0x6321]))
                if pc == 0xBD08:
                    visited_stream_addresses.append(cpu.registers[H] * 256 + cpu.registers[L])
                cpu.run()
            else:
                raise AssertionError(('Нет возврата после печати записи', pointer))
            assert glyphs == expected_glyphs
            assert visited_stream_addresses == list(range(pointer, pointer + len(record)))
            assert (cpu.registers[A], cpu.registers[F], cpu.registers[SP]) == (10, 0x4A, 0x5FF2)
            assert bytes(memory.banks[5][:6144]) == expected_bitmap
            placements.append(dict(start=pointer, terminator=visited_stream_addresses[-1],
                                   glyphs=len(glyphs), column_2=column,
                                   cursor_after_LF=[x, y]))
            pointer += len(record)
            assert (cpu.registers[H] * 256 + cpu.registers[L], memory[0x6320], memory[0x6321]) == (pointer, x, y)
        assert pointer == 0xE263 and bytes(memory[0xE0E4:pointer]) == stream
        assert memory.o7ffd == 0x10 and any(expected_bitmap)
        profiles.append(dict(origin=[origin_x, origin_y], records=placements,
                             bitmap_sha256=sha256(expected_bitmap).hexdigest()))
    return dict(print_PC=0xBD08, glyph_PC=0xAE8D, case_count=34, profiles=profiles,
                final_row_external_LF=0xE262, final_HL=0xE263,
                original_bitmap_rasterization_checked=True, original_text_pointers_preserved=True,
                text_window_prepared=True, current_gameplay_caller_executed=False)


def check():
    sources, _, _ = load_sources()
    source = next(row for row in sources if row['member'] == 'awk6.trd' and row['slot'] == 57)
    assert source['name'] == 'DATAT   a'
    lines = source['content'].split(b'\r')
    label = lines.index(b'NABONS')
    assert lines[label + 1] == b' \x05gET'
    rows = []
    body = bytearray()
    # Разбор только явных строк DB с исходными CR и ET, никакая архивная программа не собирается.
    for index in range(16):
        number = label + 2 + index
        match = re.fullmatch(rb' \x05g"([^"]+)",2,"([^"]+)",CR(,ET)?', lines[number])
        assert match, (number + 1, lines[number].hex())
        name, system = match[1], match[2]
        suffix = b'\r\n' if match[3] else b'\r'
        assert bool(match[3]) == (index < 15)
        raw = name + b'\x02' + system + suffix
        rows.append(dict(text_row=index, archived_line=number + 1,
                         archived_original_line_hex=lines[number].hex(),
                         name=name.decode('cp866'), system=system.decode('cp866'),
                         body_offset=len(body), bytes_hex=raw.hex()))
        body.extend(raw)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 4)
    path = 'Source/Station/Resources/SubscriberSystemRows.bin'
    resource = (ROOT / path).read_bytes()
    header = 'Имя абонента:\x02Система:'.encode('cp866') + b'\r\r\n'
    # Сверка всего нынешнего ресурса с физическим TRD и всех шестнадцати строк с архивом.
    assert resource == disk[entry['offset'] + 0x80E4:entry['offset'] + 0x8262]
    assert resource == header + body
    assert len(resource) == 382
    # Расчёт отдельного входа NABONS, его начальный ET является последним LF нынешнего заголовка.
    table_entry = 0x6000 + 0x80E4 + len(header) - 1
    assert table_entry == 0xE0FC and resource[len(header) - 1:] == b'\n' + body
    reports = ROOT / 'Tools/Disasm/Reports'
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    source_map_bytes = (reports / 'SourceMap.json').read_bytes()
    source_ranges = json.loads(source_map_bytes)
    following = next(row for row in source_ranges if row['slot'] == 4 and row['offset'] == 0x8262)
    assert following['path'] == 'Source/Station/Resources/DecodedMessages.bin'
    assert (ROOT / following['path']).read_bytes()[0] == disk[entry['offset'] + 0x8262] == 10
    entries = {row['slot']: row for row in manifest['entries']}
    numeric_references = []
    checked = 0
    targets = (table_entry - 1, table_entry, table_entry + 1)
    flow = json.loads(flow_bytes)
    for region in flow:
        for instruction in region['instructions']:
            raw = bytes.fromhex(instruction['hex'])
            position = entries[instruction['slot']]['offset'] + instruction['offset']
            assert disk[position:position + len(raw)] == raw
            checked += 1
            for address in targets:
                if re.search(r'#' + f'{address:04X}' + r'(?![0-9A-F])', instruction['operation']):
                    numeric_references.append(dict(region=region['name'], target=address, instruction=instruction))
    assert [(row['region'], row['instruction']['address'], row['instruction']['operation'])
            for row in numeric_references] == [
        ('Action', 0xE0F8, 'JP P,#E0FD'), ('Controls', 0xE0F8, 'JR NC,#E0FC')]
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    constant_prefixes = constant_HL_candidates(flow, functions, targets)
    prefix_controls = check_constant_prefix_controls()
    # Поиск нынешних и архивных буквальных баз отделяет ключ карты от контрактного указателя.
    base_references = []
    for region in flow:
        for instruction in region['instructions']:
            if not re.search(r'#(?:99A3|997B|9A41|9979)(?![0-9A-F])', instruction['operation']):
                continue
            owners = [function for function in functions
                      if function['region'] == region['name'] and function['slot'] == instruction['slot']
                      and function['offset'] <= instruction['offset'] < function['end_offset']]
            assert len(owners) == 1
            base_references.append(dict(region=region['name'], PC=instruction['address'],
                                        operation=instruction['operation'], function=owners[0]['name'],
                                        source=owners[0]['path'], bytes_hex=instruction['hex']))
    assert [(row['region'], row['PC']) for row in base_references] == [
        ('Station', 0x6ED6), ('Station', 0x6EF0), ('Station', 0x6F5E),
        ('Station', 0x7CCB), ('Station', 0x7CD6), ('Station', 0x7CE3),
        ('Station', 0xAAAD), ('Station', 0xAB44), ('Text', 0xC194),
        ('Map', 0xC0F9), ('Map', 0xC0FD)]
    # Проверка полного тела контрактного выбора, числовое совпадение ABONS не заменяет его алгоритм.
    owner = next(function for function in functions
                 if function['region'] == 'Station' and function['name'] == 'CenterContractMap')
    station = next(region['instructions'] for region in flow if region['name'] == 'Station')
    contract = [row for row in station if row['slot'] == owner['slot']
                and owner['offset'] <= row['offset'] < owner['end_offset']]
    expected = ['LD A,#01', 'LD (#98BF),A', 'LD HL,#99A3', 'INC HL',
                'LD A,(#0001)', 'AND A', 'JP P,#7CD9', 'LD HL,#99A3',
                'JR Z,#7CCE', 'LD (#7CCC),HL', 'LD A,(#0001)', 'AND A',
                'RET Z', 'LD DE,#99A3', 'SBC HL,DE', 'ADD HL,HL', 'ADD HL,HL',
                'LD DE,#98B0', 'ADD HL,DE', 'LD E,(HL)', 'INC HL', 'LD D,(HL)',
                'INC HL', 'LD A,(HL)', 'INC HL', 'LD H,(HL)', 'LD L,A', 'JR #7D14']
    assert [row['operation'] for row in contract] == expected
    assert (contract[0]['address'], contract[-1]['address']) == (0x7CC6, 0x7CF6)
    current_contact_candidates = dict(literal_base_references=base_references,
        searched_numeric_bases=[0x9979, 0x997B, 0x99A3, 0x9A41],
        contract_function_source=owner['path'], contract_original_instructions=contract,
        contract_code_index_base=0x99A3, contract_key_base=0x98B0,
        current_auxiliary_key_base=0x997B, contract_key_base_is_auxiliary_key_base=False,
        contract_reads_ROM0001_not_contents_at_cursor=True,
        computed_encoded_or_unregistered_table_pointers_excluded=False,
        current_ABONS_slot_to_text_row_association_proved=False)
    # Проверка архивных координат фотографий отдельно от нынешнего содержимого того же банка.
    equs = next(row for row in sources if row['member'] == 'awk6.trd' and row['slot'] == 54)
    equs_lines = equs['content'].split(b'\r')
    assert equs_lines[12] == b'PGFOTOS\x06\x85\x05f\x06\x82#17'
    assert equs_lines[14] == b'FOTOS\x06\x87\x05f\x06\x82#E700'
    boot = {row['address']: row for region in flow if region['name'] == 'StationBoot'
            for row in region['instructions']}
    load_operations = ['LD A,#17', 'CALL #639F', 'LD HL,#4045', 'LD DE,#5CDD',
                       'LD BC,#0009', 'LDIR', 'LD HL,#DB00', 'LD C,#0E',
                       'LD A,#03', 'CALL #3D13']
    load_rows = []
    pc = 0x40AC
    for operation in load_operations:
        instruction = boot[pc]
        assert instruction['operation'] == operation and instruction['slot'] == 4
        assert instruction['offset'] == 0x319 + pc - 0x4000
        load_rows.append(instruction)
        pc += len(bytes.fromhex(instruction['hex']))
    key_offset = 0x319 + 0x45
    assert disk[entry['offset'] + key_offset:entry['offset'] + key_offset + 9] == b'HELP    C'
    selector = {row['address']: row for row in station}
    select_operations = ['PUSH BC', 'LD (#6306),A', 'LD BC,#7FFD', 'OUT (C),A', 'POP BC', 'RET']
    selector_rows = []
    pc = 0x639F
    for operation in select_operations:
        instruction = selector[pc]
        assert instruction['operation'] == operation
        selector_rows.append(instruction)
        pc += len(bytes.fromhex(instruction['hex']))
    assert 0x17 & 7 == 7 and not 0x17 & 0x20
    help_entry = entries[8]
    assert (help_entry['name'], help_entry['parameter']) == ('HELP', 0xDB00)
    photo_address = 0xE700
    photo_offset = photo_address - help_entry['parameter']
    section = next(row for row in source_ranges if row['slot'] == 8
                   and row['path'] == 'Source/Resources/08_HELP/SectionTexts.bin')
    section_bytes = (ROOT / section['path']).read_bytes()
    assert len(section_bytes) == section['length']
    first = help_entry['offset'] + section['offset']
    assert section_bytes == disk[first:first + section['length']]
    assert section['offset'] <= photo_offset and photo_offset + 96 <= section['offset'] + section['length']
    excerpt = section_bytes[photo_offset - section['offset']:photo_offset - section['offset'] + 96]
    assert b'\r\r' in excerpt and 'Действие на объект'.encode('cp866') in excerpt
    photo_mapping = dict(archived_equ_source='awk6.trd:EQUS.a',
        archived_equ_source_sha256=sha256(equs['content']).hexdigest(),
        archived_PGFOTOS_line=dict(line=13, bytes_hex=equs_lines[12].hex()),
        archived_FOTOS_line=dict(line=15, bytes_hex=equs_lines[14].hex()),
        archived_port_value=0x17, archived_physical_bank=7, archived_FOTOS_address=photo_address,
        original_HELP_loader_instructions=load_rows, original_direct_selector_instructions=selector_rows,
        original_HELP_file_key_hex=b'HELP    C'.hex(), key_file_offset=key_offset,
        HELP_slot=8, HELP_load_address=0xDB00, HELP_logical_length=help_entry['length'],
        FOTOS_numeric_address_in_HELP_file=photo_offset,
        current_source=section['path'], current_source_sha256=sha256(section_bytes).hexdigest(),
        text_excerpt_hex=excerpt.hex(), text_excerpt_cp866=excerpt.decode('cp866'),
        assumptions=['successful original HELP load into bank 7, paging unlocked',
                     'no later overwrite of the inspected address before this observation'],
        current_HELP_load_not_portrait_table_binding=True,
        all_later_writers_or_other_banks_excluded=False,
        current_portrait_to_map_slot_association_proved=False)
    # Поиск буквальных слов охватывает весь физический диск, включая удалённые размещения и хвосты секторов.
    literal_words = []
    for address in targets:
        needle = address.to_bytes(2, 'little')
        start = 0
        while True:
            position = disk.find(needle, start)
            if position < 0:
                break
            owners = []
            for entry_row in manifest['entries']:
                if entry_row['offset'] <= position < entry_row['offset'] + entry_row['allocated_length']:
                    offset = position - entry_row['offset']
                    owners.append(dict(slot=entry_row['slot'], file_offset=offset,
                                       inside_logical_file=position + 2 <= entry_row['offset'] + entry_row['length'],
                                       source_ranges=[dict(path=row['path'], kind=row['kind'])
                                                      for row in source_ranges if row['slot'] == entry_row['slot']
                                                      and row['offset'] <= offset < row['offset'] + row['length']]))
            literal_words.append(dict(word=address, disk_offset=position, physical_owners=owners))
            start = position + 1
    for row in rows:
        offset = 0x80E4 + len(header) + row['body_offset']
        row.update(current_file_offset=offset, current_bank0_address=0x6000 + offset,
                   original_disk_offset=entry['offset'] + offset,
                   current_map_code_index_assigned=False)
    full_range_inventory = full_text_address_inventory(flow, functions, manifest, disk)
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  original_disk_sha256=manifest['sha256'], author_archive_sha256=ARCHIVE_SHA256,
                  archived_source='awk6.trd:DATAT.a', archived_source_sha256=sha256(source['content']).hexdigest(),
                  current_resource=path, current_resource_sha256=sha256(resource).hexdigest(),
                  current_resource_bytes=382, matched_archived_row_bytes=len(body), rows=rows,
                  prepared_station_text_execution=trace_subscriber_text(resource,
                      disk[entry['offset']:entry['offset'] + entry['length']]),
                  current_NABONS_start=table_entry, current_NABONS_bytes=1 + len(body),
                  current_first_name_start=table_entry + 1,
                  control_flow_sha256=sha256(flow_bytes).hexdigest(),
                  source_map_sha256=sha256(source_map_bytes).hexdigest(),
                  function_registry_sha256=sha256(functions_bytes).hexdigest(),
                  constant_HL_prefix_inspection=constant_prefixes,
                  full_current_text_address_inventory=full_range_inventory,
                  constant_prefix_controls=prefix_controls,
                  current_table_base_reference_inspection=current_contact_candidates,
                  archived_photo_address_current_mapping=photo_mapping,
                  synthetic_prefix_controls_CPU_executed=True,
                  original_registered_instructions_checked=checked,
                  numeric_references_to_NABONS_and_adjacent_bytes=numeric_references,
                  literal_word_occurrences_in_full_disk=literal_words,
                  current_station_direct_pointer_to_NABONS_found=False,
                  computed_encoded_or_unregistered_NABONS_pointers_excluded=False,
                  original_spelling_and_all_separators_preserved=True,
                  system_labels_not_reinterpreted_as_callsigns=True,
                  current_character_window_caller_proved=False,
                  current_ABONS_slot_to_text_row_association_proved=False,
                  Unknown02_to_Unknown09_gameplay_entities_established=False,
                  CPU_execution=True, prepared_original_text_routine_executed=True,
                  assembly_executed=False, native_execution=False)
    target = ROOT / 'Tools/Disasm/Reports/MapCharacterTextIdentityVerification.json'
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, characters=len(rows), resource_bytes=382,
                          archived_row_bytes=len(body), map_slot_association_proved=False)))
    return result


if __name__ == '__main__':
    check()
