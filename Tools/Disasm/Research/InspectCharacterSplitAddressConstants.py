"""Старшие константы раздельно собираемых адресов в станционной фазе.

Документация: ../../../Docs/AuxiliaryMapPoints.md#раздельная-загрузка-старших-байтов-адреса
Документация: ../../../Docs/ScrollWindow.md#замкнутость-исходных-toprow
"""
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]


def bounded_scroll_indices(station, disk, entries):
    """Замкнутость допустимых TopRow при исходных трёх настройках прокрутки."""
    from CheckMusic import Simulator, PC, SP
    from skoolkit.simutils import H, L, B, C
    from InspectRenderHeaderAbsoluteAccesses import absolute_operand
    expected = {
        0xA1FC:'RRA',0xA1FD:'RRA',0xA1FE:'RRA',0xA1FF:'AND #1F',0xA201:'LD C,A',
        0xA20F:'LD A,C',0xA210:'AND A',0xA211:'JR Z,#A20A',
        0xA22C:'LD A,L',0xA22D:'OR H',0xA22E:'JR Z,#A20A',
        0xA230:'DEC HL',0xA231:'JP #A245',0xA234:'LD DE,#0000',
        0xA237:'EX DE,HL',0xA238:'OR A',0xA239:'SBC HL,DE',
        0xA23B:'LD B,#00',0xA23D:'SBC HL,BC',0xA23F:'EX DE,HL',
        0xA240:'JR Z,#A20A',0xA242:'JR C,#A20A',0xA244:'INC HL'}
    # Проверка всех команд локальных развилок, слово EndLimit меняется только как вход сценария.
    assert all(station[pc]['operation']==op for pc,op in expected.items())
    base = bytearray(65536)
    allocation = entries[4]
    base[0x6000:0x6000+allocation['length']] = disk[allocation['offset']:allocation['offset']+allocation['length']]
    cpu = Simulator(base)
    profiles, cases = [], dict(down=0,up=0,zero_rows=0,out_of_range_controls=0)

    def run(start, index, visible):
        cpu.registers[:] = [0]*len(cpu.registers)
        cpu.registers[PC],cpu.registers[SP] = start,0x7FFE
        cpu.registers[H],cpu.registers[L] = index>>8,index&255
        cpu.registers[B],cpu.registers[C] = 0xE0,visible
        trace = []
        # Остановка до опроса или перерисовки, дочерние процедуры здесь не подменяются.
        for _ in range(16):
            pc = cpu.registers[PC]
            if pc in (0xA20A,0xA245):
                break
            assert pc in expected
            raw = bytes.fromhex(station[pc]['hex'])
            if pc==0xA234:
                assert base[pc]==raw[0]
            else:
                assert base[pc:pc+len(raw)]==raw
            trace.append(pc)
            cpu.run()
        else:
            raise AssertionError(('scroll local branch did not stop',start,index,visible))
        assert cpu.registers[SP]==0x7FFE
        return cpu.registers[PC],256*cpu.registers[H]+cpu.registers[L],trace

    for limit,load,initial,call,store,word in (
            (12,0x6B1A,0x6B22,0x6B25,0x6B28,0x6B23),
            (29,0x701D,0x7025,0x7028,0x702B,0x7026),
            (26,0x75CA,0x75D2,0x75D5,0x75D8,0x75D3)):
        assert station[load]['operation']==f'LD HL,#{limit:04X}'
        assert station[load+3]['operation']=='LD (#A235),HL'
        assert station[initial]['operation']=='LD HL,#0000'
        assert station[call]['operation']=='CALL #A1D6'
        assert station[store]['operation']==f'LD (#{word:04X}),HL'
        assert word==initial+1 and store==call+3
        direct_writers = []
        # Проверка перекрывающих абсолютных записей к обоим байтам сохраняемого TopRow.
        for pc,row in station.items():
            operand = absolute_operand(bytes.fromhex(row['hex']))
            if operand is None or operand[0]!='write':
                continue
            _,address,width = operand
            if {word,word+1}.intersection((address+byte)&65535 for byte in range(width)):
                direct_writers.append(pc)
        assert direct_writers==[store]
        base[0xA235:0xA237] = limit.to_bytes(2,'little')
        snapshot = bytes(base)
        for index in range(limit+1):
            for visible in range(1,32):
                end,result,_ = run(0xA234,index,visible)
                accepted = index+visible<limit
                assert end==(0xA245 if accepted else 0xA20A)
                assert result==index+int(accepted) and 0<=result<=limit
                if index<limit:
                    assert result<limit
                cases['down'] += 1
            end,result,_ = run(0xA22C,index,1)
            assert end==(0xA245 if index else 0xA20A) and result==max(0,index-1)
            cases['up'] += 1
            end,result,_ = run(0xA20F,index,0)
            assert end==0xA20A and result==index
            cases['zero_rows'] += 1
        # Положительный контроль исходной ошибки ограничения при уже испорченном начальном индексе.
        end,result,trace = run(0xA234,limit+1,1)
        assert end==0xA245 and result==limit+2
        cases['out_of_range_controls'] += 1
        assert base==snapshot
        profiles.append(dict(limit=limit,initial_index=0,closed_index_interval=[0,limit-1],
            source_initial_load=station[initial],source_limit_load=station[load],
            source_scroll_call=station[call],source_result_store=station[store],operand_address=word,
            own_Station_absolute_writers=direct_writers,
            invalid_entry_control=dict(index=limit+1,visible_rows=1,result=limit+2,trace=trace)))
    assert cases==dict(down=2170,up=70,zero_rows=70,out_of_range_controls=3)
    return dict(method='original_local_Z80_branches_and_finite_index_induction',profiles=profiles,cases=cases,
        critical_instructions=[station[pc] for pc in expected],
        visible_rows_domain=[0,31],
        absolute_store_classifier_sha256=sha256((Path(__file__).parent/'InspectRenderHeaderAbsoluteAccesses.py').read_bytes()).hexdigest(),
        local_PC_SP_results_and_RAM_preservation_checked=True,
        initial_zero_and_only_original_result_stores_required=True,
        intact_frames_normal_children_and_HL_preserving_exit_required=True,
        callback_EndLimit_preservation_and_no_external_operand_writers_required=True,
        whole_callback_pointer_IRQ_or_native_execution=False,
        arbitrary_corrupted_entry_indices_rejected=False,
        CPU_execution=True)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    candidates, checked, station = [], 0, {}
    # Проверка полных двух областей, включая команды без адресных совпадений.
    for region in json.loads(flow_bytes):
        if region['name'] not in ('Station', 'StationBoot'):
            continue
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked += 1
            if region['name'] == 'Station':
                station[row['address']] = row
            if re.fullmatch(r'LD [HDB],#E[012]', row['operation']):
                candidates.append(dict(region=region['name'], instruction=row))
    assert [(row['region'], row['instruction']['address'], row['instruction']['operation'])
            for row in candidates] == [('Station', 0xC744, 'LD B,#E0')]
    row = candidates[0]['instruction']
    owner = [f for f in functions if f['region'] == 'Station' and f['slot'] == row['slot']
             and f['offset'] <= row['offset'] < f['end_offset']]
    assert len(owner) == 1 and owner[0]['name'] == 'ClearScrollWindowBody'
    body = [value for value in station.values() if value['slot'] == row['slot']
            and row['offset'] <= value['offset'] < owner[0]['end_offset']]
    b_uses = [value for value in body if re.search(r'\bB\b', value['operation'])]
    assert [value['operation'] for value in b_uses] == ['LD B,#E0', 'AND B', 'AND B', 'AND B']
    assert not any('(BC)' in value['operation'] or value['operation'].startswith('CALL ') for value in body)
    candidates[0].update(owner=owner[0], B_uses=b_uses,
        own_BC_dereference_or_CALL_after_constant=False,
        returned_BC_use_by_callers_exhausted=False)
    # Проверка собственного продолжения единственного прямого вызывающего и сохранённого BC.
    callers = [value for value in station.values() if value['operation'].startswith(('CALL ', 'JP ', 'JR '))
               and value['operation'].endswith('#C6B0')]
    assert [(value['address'], value['operation']) for value in callers] == [(0xA25F, 'CALL #C6B0')]
    expected = {0xA245: 'PUSH BC', 0xA246: 'PUSH HL', 0xA25F: 'CALL #C6B0',
                0xA262: 'POP HL', 0xA263: 'PUSH HL', 0xA264: 'CALL #0000',
                0xA267: 'POP HL', 0xA268: 'CALL #A499', 0xA26B: 'POP BC', 0xA26C: 'JP #A20A'}
    assert all(station[pc]['operation'] == operation for pc, operation in expected.items())
    writers = sorted(value for value in station if station[value]['operation'] == 'LD (#A265),HL')
    expected_targets = {0x6927: 0x6952, 0x6991: 0x69CF, 0x6A09: 0x6A6C,
                        0x6A98: 0x6ADE, 0x6B17: 0x6BB6, 0x701A: 0x708E,
                        0x71AD: 0x7244, 0x7371: 0x73FB, 0x75C7: 0x7648}
    assert writers == sorted(expected_targets)
    callbacks = []
    for writer, target in expected_targets.items():
        assert station[writer - 3]['operation'] == f'LD HL,#{target:04X}'
        callbacks.append(dict(writer=station[writer], setup=station[writer - 3], target=target))
    modifications_bytes = (reports / 'ModifiedCode.json').read_bytes()
    registered = {value['writer'] for value in json.loads(modifications_bytes)
                  if value['region'] == 'Station' and value['target'] == 0xA265}
    assert registered == set(writers)
    reset = {0x6ADE: 'EX DE,HL', 0x6ADF: 'LD HL,#0000',
             0x6AE2: 'LD BC,#0800', 0x6AE5: 'CALL #A843'}
    assert all(station[pc]['operation'] == operation for pc, operation in reset.items())
    frontier = dict(direct_caller=callers[0], caller_frame=[station[pc] for pc in expected],
        known_RenderCall_setups=callbacks, modified_code_sha256=sha256(modifications_bytes).hexdigest(),
        callback_receives_clearer_BC=True, caller_restores_saved_BC_after_callback=True,
        intact_frame_and_normal_child_returns_required=True,
        callback_reset_before_child_call=[station[pc] for pc in reset],
        reset_callback_target=0x6ADE, other_callback_targets_pending=sorted(set(expected_targets.values()) - {0x6ADE}),
        arbitrary_operand_writers_or_indirect_clearer_entries_exhausted=False)
    # Проверка банковых продолжений, одинаковый числовой PC другого файла здесь не подходит.
    selector_pcs = [0x6396, 0x6397, 0x6398, 0x639B, 0x639D, 0x639E,
                    0x639F, 0x63A0, 0x63A3, 0x63A6, 0x63A8, 0x63A9]
    assert [station[pc]['operation'] for pc in selector_pcs] == [
        'PUSH BC', 'LD C,A', 'LD A,(#6306)', 'AND #F8', 'OR C', 'POP BC',
        'PUSH BC', 'LD (#6306),A', 'LD BC,#7FFD', 'OUT (C),A', 'POP BC', 'RET']
    mappings = [(0x6952, 0x14, 0x6954, 0x695A, 0xE154, 'D3D', 6, 4),
                (0x69CF, 0x17, 0x69D1, 0x69D4, 0xDB42, 'Help', 8, 7),
                (0x6A6C, 0x17, 0x6A6E, 0x6A71, 0xDB5B, 'Help', 8, 7)]
    banked = []
    all_code = {region['name']: {row['address']: row for row in region['instructions']}
                for region in json.loads(flow_bytes)}
    for target, argument, select, call, entry_pc, region, slot, bank in mappings:
        assert station[target]['operation'] == f'LD A,#{argument:02X}'
        assert station[select]['operation'] == 'CALL #6396'
        assert station[call]['operation'] == f'CALL #{entry_pc:04X}'
        function = next(f for f in functions if f['region'] == region and f['address'] == entry_pc)
        body_rows = [value for value in all_code[region].values() if value['slot'] == slot
                     and function['offset'] <= value['offset'] < function['end_offset']]
        for value in body_rows:
            raw = bytes.fromhex(value['hex'])
            offset = entries[slot]['offset'] + value['offset']
            assert disk[offset:offset + len(raw)] == raw
        banked.append(dict(callback=target, bank_argument=argument, physical_bank=bank,
            region=region, slot=slot, call=station[call], function=function, body=body_rows))
    preview = banked[0]['body']
    assert [value['operation'] for value in preview if re.search(r'\b(?:BC|B)\b', value['operation'])] == ['LD BC,#0800']
    reset_index = next(index for index, value in enumerate(preview) if value['operation'] == 'LD BC,#0800')
    assert [value['operation'] for value in preview[:reset_index] if value['operation'].startswith('CALL ')] == ['CALL #A390']
    lf_rows = [station[pc] for pc in sorted(station) if 0xA390 <= pc < 0xA3A1]
    assert [value['operation'] for value in lf_rows] == [
        'PUSH DE', 'PUSH BC', 'INC A', 'LD E,A', 'LD B,#FF', 'LD A,#0A',
        'CPIR', 'DEC E', 'JP NZ,#A398', 'POP BC', 'POP DE', 'RET']
    assert banked[1]['body'][0]['operation'] == 'LD BC,#0800'
    frontier.update(banked_callback_entries=banked, BC_preserving_selector=[station[pc] for pc in selector_pcs],
        LF_helper_B_reset_and_restore=lf_rows, additional_B_reset_callbacks=[0x6952, 0x69CF],
        input_B_used_as_pointer_before_reset_in_two_closed_bodies=False,
        preserved_stack_words_are_not_pointer_consumers_under_intact_stack_contract=True,
        ordinary_unlocked_paging_and_original_loaded_D3D_HELP_required=True,
        other_callback_targets_pending=sorted(set(expected_targets.values()) - {0x6ADE, 0x6952, 0x69CF}))
    # Обход HELP с фиксированными станционными помощниками, банковые команды должны отсутствовать во всём графе.
    from InspectPreviewTextPrintStack import walk
    glyph_bytes = (reports / 'PreviewTextPrintStackInspection.json').read_bytes()
    glyph = json.loads(glyph_bytes)
    helper_bytes = Path(__file__).with_name('InspectPreviewTextPrintStack.py').read_bytes()
    assert glyph['passed'] and glyph['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert glyph['source_script_sha256'] == sha256(helper_bytes).hexdigest()
    table_offset = entries[4]['offset'] + glyph['route_table_file_offset']
    table = disk[table_offset:table_offset + 512]
    assert sha256(table).hexdigest() == glyph['route_table_sha256']
    routes = {int.from_bytes(table[index:index + 2], 'little') for index in range(0, 512, 2)} - {0}
    assert sorted(routes) == glyph['route_targets']
    help_code = dict(station)
    help_code.update(all_code['Help'])
    help_graph = walk(help_code, 0xDB5B, routes)
    paging_sites = []
    upper_slots = set()
    for pc in help_graph['visited']:
        value = help_code[pc]
        raw = bytes.fromhex(value['hex'])
        offset = entries[value['slot']]['offset'] + value['offset']
        assert disk[offset:offset + len(raw)] == raw
        if value['operation'].startswith(('OUT', 'OTIR', 'OTDR')):
            paging_sites.append(value)
        if pc >= 0xC000:
            upper_slots.add(value['slot'])
    assert not paging_sites and upper_slots == {8}
    assert station[0x63A6]['operation'].startswith('OUT ') and 0x63A6 not in help_graph['visited']
    frontier.update(HELP_DB5B_bank_isolation=dict(graph=help_graph, OUT_sites=paging_sites,
        upper_window_instruction_slots=sorted(upper_slots), entry_bank=7,
        original_bank0_NABONS_not_mapped_at_E0xx=True,
        source_slot8_and_original_fixed_helpers_required=True,
        original_glyph_routes_and_normal_stack_returns_required=True,
        interrupts_external_writers_and_other_memory_copies_not_covered=True,
        graph_helper_sha256=sha256(helper_bytes).hexdigest(),
        glyph_route_report_sha256=sha256(glyph_bytes).hexdigest()),
        bank_isolated_callback_targets=[0x6A6C],
        other_callback_targets_pending=sorted(set(expected_targets.values()) - {0x6ADE, 0x6952, 0x69CF, 0x6A6C}))
    # Проверка двух префиксов оснащения до общей полной замены BC.
    equipment_prefixes = []
    for callback, target in ((0x7244, 0x724C), (0x73FB, 0x7403)):
        assert station[callback]['operation'] == f'CALL #{target:04X}'
        prefix, pc = [], target
        while True:
            assert len(prefix) < 32 and pc not in {value['address'] for value in prefix}
            value = station[pc]
            prefix.append(value)
            operation = value['operation']
            if operation == 'LD BC,#1800':
                assert pc == 0x7264
                break
            assert not re.search(r'\b(?:BC|B|C)\b', operation)
            if operation.startswith('JP '):
                assert operation == 'JP #7264'
                pc = 0x7264
            else:
                assert not operation.startswith(('CALL ', 'RET', 'JR ', 'DJNZ ', 'RST '))
                pc += len(bytes.fromhex(value['hex']))
        equipment_prefixes.append(dict(callback=callback, child_entry=target, prefix=prefix,
            input_BC_not_read_before_full_reset=True, reset_PC=0x7264))
    frontier.update(equipment_full_BC_reset_prefixes=equipment_prefixes,
        text_separator_use_still_requires_analysis=True,
        other_callback_targets_pending=[0x6BB6, 0x708E, 0x7648])
    # Положительный CPU-контроль реального потребителя B, это не адрес, а дополнительный разделитель текста.
    from CheckRowHighlight import make_context
    from CheckMusic import Simulator, get_registers, PC, SP
    from skoolkit.pagingtracer import SliceableMemory
    from skoolkit.simutils import B, C, H, L, A
    _, _, banks = make_context()
    controls = []
    for delimiter in (0, 0xE0):
        memory = SliceableMemory(banks=[bytearray(bank) for bank in banks], out7ffd=0x10)
        for address, value in ((0x5D00, 0xE0), (0x5D01, 10), (0x7FFE, 255), (0x7FFF, 63)):
            memory[address] = value
        width = memory[0x89E0]
        assert 2 <= width <= 8 and width == disk[entries[4]['offset'] + 0x29E0]
        cpu = Simulator(memory)
        cpu.registers[:] = get_registers(dict(SP=0x7FFE, HL=0x5D00, BC=delimiter * 256 + 0x5A, DE=0x2468), None, False)
        cpu.registers[PC] = 0xBDA6
        steps = 0
        while cpu.registers[PC] != 0x3FFF:
            assert steps < 64
            row = station[cpu.registers[PC]]
            raw = bytes.fromhex(row['hex'])
            assert bytes(memory[row['address']:row['address'] + len(raw)]) == raw
            cpu.run()
            steps += 1
        r = cpu.registers
        assert r[SP] == 0x8000 and (r[B], r[C]) == (delimiter, 0x5A)
        assert (r[H] * 256 + r[L], r[A]) == ((0x5D00, 0) if delimiter else (0x5D01, width))
        controls.append(dict(input_B=delimiter, output_HL=r[H] * 256 + r[L], output_A=r[A],
                             instructions=steps, character_width=width))
    assert station[0xBDB5]['operation'] == 'CP B' and station[0xBDB6]['operation'] == 'JR Z,#BDC6'
    frontier['text_B_separator_CPU_controls'] = dict(prepared_text_hex='e00a',
        cases=controls, input_B_changes_result=True, comparison_PC=0xBDB5,
        full_callback_or_IRQ_execution=False)
    # Проверка всех допустимых начал трёх исходных подписей, без подмены строк или числовых индексов.
    source_map_bytes = (reports / 'SourceMap.json').read_bytes()
    source_map = json.loads(source_map_bytes)
    caption_profiles = [(0x6BB6, 0x6BBE, 0xDECB, 0x6BC5, 0x6BCA, 0x6B1A, 12, 0x6BD3, 0x9728),
                        (0x708E, 0x7096, 0xEC4C, 0x709D, 0x70A2, 0x701D, 29, 0x70AC, None),
                        (0x7648, 0x7650, 0xDF3C, 0x7657, 0x765C, 0x75CA, 26, 0x7665, 0x9736)]
    captions = []
    for callback, child, base, setup, call, limit_pc, limit, reset_pc, reset_value in caption_profiles:
        assert station[callback]['operation'] == f'CALL #{child:04X}'
        assert station[setup]['operation'] == f'LD HL,#{base:04X}'
        assert station[call]['operation'] == 'CALL #A36E'
        assert station[limit_pc]['operation'] == f'LD HL,#{limit:04X}'
        assert station[limit_pc + 3]['operation'] == 'LD (#A235),HL'
        prefix = [value for pc, value in station.items() if child <= pc < call]
        assert not any(re.search(r'\b(?:BC|B|C)\b', value['operation']) or
                       value['operation'].startswith(('CALL ', 'JP ', 'JR ', 'RET', 'DJNZ ')) for value in prefix)
        allocation = next(value for value in source_map if value['slot'] == 4 and value['offset'] == base - 0x6000)
        text = (ROOT / allocation['path']).read_bytes()
        offset = entries[4]['offset'] + allocation['offset']
        assert len(text) == allocation['length'] and disk[offset:offset + len(text)] == text
        assert text[-1] == 10 and text.count(10) == 1 and 0 not in text
        cr = [index for index, byte in enumerate(text) if byte == 13]
        assert limit < len(cr)
        starts = [base + cr[index] + 1 for index in range(limit + 1)]
        assert all(base <= start <= base + len(text) - 1 for start in starts)
        assert len(text) < 0xFF00
        assert base + len(text) <= 0xE0FC or base >= 0xE262
        after = [value for pc, value in station.items() if call + 3 <= pc <= reset_pc]
        if reset_value is not None:
            assert station[reset_pc]['operation'] == f'LD BC,#{reset_value:04X}'
            assert [value['operation'] for value in after] == [
                f"LD A,#{8:02X}", 'LD (#6321),A', 'POP HL', f'LD BC,#{reset_value:04X}']
        else:
            assert [value['operation'] for value in after] == [
                'LD A,#20', 'LD (#6321),A', 'POP HL', 'ADD HL,HL', 'LD B,H']
            assert station[reset_pc + 1]['operation'] == 'LD C,L'
            after.append(station[reset_pc + 1])
        captions.append(dict(callback=callback, child_entry=child, text_base=base,
            allocation=allocation, text_sha256=sha256(text).hexdigest(), CR_count=len(cr),
            configured_limit=limit, limit_setup=[station[limit_pc], station[limit_pc + 3]],
            all_bounded_caption_starts=starts, LF_address=base + len(text) - 1,
            zero_control_absent=True, maximum_search_bytes=len(text), minimum_initial_CPIR_limit=0xFF00,
            prefix_before_text=prefix, after_text_BC_replacement=after,
            top_row_within_configured_limit_and_original_text_required=True))
    assert sum(len(value['all_bounded_caption_starts']) for value in captions) == 70
    frontier.update(bounded_caption_callback_domains=captions, source_map_sha256=sha256(source_map_bytes).hexdigest(),
        normal_PrintText_stream_and_glyph_contracts_and_intact_stack_required=True,
        text_B_separator_use_in_these_original_bounded_captions=False,
        text_separator_use_still_requires_analysis=False,
        all_nine_known_callbacks_conditionally_accounted_for_this_input_B_hypothesis=True,
        unbounded_indices_modified_text_unknown_writers_and_other_initial_register_values_not_exhausted=True,
        other_callback_targets_pending=[])
    frontier['bounded_TopRow_induction'] = bounded_scroll_indices(station,disk,entries)
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(),
        original_instructions_physically_checked=checked, candidates=candidates,
        returned_BC_caller_frontier=frontier,
        immediate_high_byte_values_checked=[0xE0, 0xE1, 0xE2],
        registers_checked=['H', 'D', 'B'],
        arithmetic_table_byte_stack_exchange_and_caller_propagation_exhausted=False,
        other_program_phases_or_generated_opcodes_exhausted=False,
        NABONS_pointer_or_character_binding_established=False,
        CPU_execution=True, CPU_scope='two prepared MeasureTextRun controls and 2313 original local scroll branches',
        assembly_executed=False, native_execution=False)
    (reports / 'CharacterSplitAddressConstantsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print('Physically checked:', checked, 'split high-byte candidates:', len(candidates))
    return result


if __name__ == '__main__':
    inspect()
