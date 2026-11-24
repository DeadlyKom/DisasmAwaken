"""Происхождение callback закрытия на прямых исходных путях диспетчера интерфейса.

Документация: ../../../Docs/ActiveItem.md#цели-callback-на-прямых-диспетчерных-путях
"""
from hashlib import sha256
from collections import Counter
import json
from pathlib import Path
import re

from CheckActiveItem import inspect_dispatch_activation_keys
from StationLegacyReturnPublication import inspect_delta
from InspectRenderHeaderAbsoluteAccesses import absolute_operand


ROOT = Path(__file__).resolve().parents[3]


def drop_entry_frontier(flow, functions, code):
    """Прямые входы удаления и обязательное раннее закрытие в десяти событийных корнях."""
    sites = []
    # Поиск передач из всех зарегистрированных фаз, совпадение адреса без фазы не назначает владельца.
    for group in flow:
        for row in group['instructions']:
            if not re.fullmatch(r'(?:CALL|JP|JR) (?:(?:NZ|Z|NC|C|PO|PE|P|M),)?#(?:C873|CB1C)', row['operation']):
                continue
            owners = [owner for owner in functions if owner['region'] == group['name']
                      and owner['slot'] == row['slot'] and owner['offset'] <= row['offset'] < owner['end_offset']]
            assert len(owners) == 1
            sites.append(dict(region=group['name'], instruction=row, owner=owners[0]['name'], source=owners[0]['path']))
    expected_counts = dict(DropShipDetailPanels=5, HandleHelpTextAction=1, HandleHelpContentsAction=1,
        HandleMapPanelEvent=10, HandleQueuedMessageClick=1, HandleTradePanelClick=1,
        HandleEquipmentListAction=3, HandleSaveSlotAction=1, HandleLoadSlotAction=1,
        ActivateContextMenu=1, ConfirmShipModelTrade=1, RemoveOtherPopups=1,
        CloseAllItems=1, HandleMissionGroupAction=3, DropItemDraw=1)
    assert len(sites) == 32 and all(site['region'] == 'Station' for site in sites)
    assert dict(Counter(site['owner'] for site in sites)) == expected_counts

    def body(name):
        owner = next(owner for owner in functions if owner['region'] == 'Station' and owner['name'] == name)
        return [row for row in code.values() if row['slot'] == owner['slot']
                and owner['offset'] <= row['offset'] < owner['end_offset']]

    # Проверка раннего выхода общего ядра, бит 7 возвращает Carry до CloseActiveItem.
    core = body('RepaintItemCore')[:9]
    assert [row['operation'] for row in core] == ['BIT 7,A', 'SCF', 'RET NZ', 'OR A',
        'PUSH IX', 'PUSH DE', 'PUSH AF', 'CALL #9E77', 'CALL #BE38']
    assert core[0]['address'] == 0xCBF2 and core[-2]['address'] == 0xCBFB
    flag = body('RepaintAndFlag')
    assert [row['operation'] for row in flag] == ["EX AF,AF'", 'LD A,#37', 'LD (#CC17),A', "EX AF,AF'"]
    assert flag[-1]['address'] + len(bytes.fromhex(flag[-1]['hex'])) == core[0]['address']
    track = [row for row in body('RepaintAndTrack') if row['address'] >= 0xCBE2]
    assert [row['operation'] for row in track] == ["EX AF,AF'", 'LD A,#A7', 'LD (#CC17),A', "EX AF,AF'", 'JR #CBF2']
    # Проверка обязательного CALL и RET C в нормальном Entry каждого событийного обработчика.
    roots = []
    for name in ('HandleHelpTextAction', 'HandleHelpContentsAction', 'HandleMapPanelEvent',
                 'HandleQueuedMessageClick', 'HandleTradePanelClick', 'HandleEquipmentListAction',
                 'HandleSaveSlotAction', 'HandleLoadSlotAction', 'ActivateContextMenu', 'HandleMissionGroupAction'):
        prefix = body(name)[:2]
        assert prefix[0]['operation'] == ('CALL #CBE2' if name in ('HandleMapPanelEvent', 'HandleMissionGroupAction') else 'CALL #CBEB')
        assert prefix[1]['operation'] == 'RET C'
        assert prefix[0]['address'] + 3 == prefix[1]['address']
        roots.append(dict(name=name, original_prefix=prefix,
                          direct_drop_sites=[site['instruction']['address'] for site in sites if site['owner'] == name]))
    assert sum(len(root['direct_drop_sites']) for root in roots) == 23
    # Проверка последовательного продолжения, CloseMenuOnRow входит в DropItemDraw после условного RET.
    close_row = body('CloseMenuOnRow')
    assert [row['operation'] for row in close_row] == ['LD A,(#6308)', 'SRL A', 'SRL A', 'SRL A',
        'LD C,A', 'LD A,(#AEC7)', 'SRL A', 'SRL A', 'SRL A', 'CP C', 'RET NZ']
    assert close_row[-1]['address'] + len(bytes.fromhex(close_row[-1]['hex'])) == 0xC873
    # Поиск родителей группового удаления и входов строкового фильтра отдельно от конечных Drop-вызовов.
    parent_sites, row_sites = [], []
    for group in flow:
        for row in group['instructions']:
            match = re.fullmatch(r'(?:CALL|JP|JR) (?:(?:NZ|Z|NC|C|PO|PE|P|M),)?#(6780|A781|C85E)', row['operation'])
            if not match:
                continue
            owners = [owner for owner in functions if owner['region'] == group['name']
                      and owner['slot'] == row['slot'] and owner['offset'] <= row['offset'] < owner['end_offset']]
            assert len(owners) == 1
            item = dict(region=group['name'], instruction=row, owner=owners[0]['name'],
                        source=owners[0]['path'], numeric_target=int(match[1], 16))
            (row_sites if match[1] == 'C85E' else parent_sites).append(item)
    assert {(site['region'], site['instruction']['address'], site['numeric_target']) for site in parent_sites} == {
        ('Station', 0x7556, 0xA781), ('Station', 0x7A0D, 0x6780), ('Action', 0xA8D2, 0x6780)}
    assert len(row_sites) == 21 and all(site['region'] == 'Station' for site in row_sites)
    row_names = {site['owner'] for site in row_sites}
    assert row_names == {'HandleShipModelAction', 'HandleModelPreviewClick', 'HandleModelDescriptionClick',
        'HandleHelpTextAction', 'HandleHelpContentsAction', 'HandleEquipmentInfoAction', 'HandleEnvironmentAction',
        'HandleMapPanelEvent', 'HandleDecodedMessageClick', 'ProcessMissionAction', 'HandleTradePanelClick',
        'HandleEquipmentListAction', 'HandleSaveSlotAction', 'HandleLoadSlotAction', 'ActivateContextMenu',
        'HandleGameSettingsAction', 'HandleSystemInfoAction', 'HandleSystemMapAction', 'HandleWelcomeAction',
        'HandleMissionGroupAction'}
    row_roots = []
    for name in sorted(row_names):
        prefix = body(name)[:2]
        expected = 'CALL #CBE0' if name == 'HandleModelPreviewClick' else (
            'CALL #CBE2' if name in ('HandleMapPanelEvent', 'HandleMissionGroupAction') else 'CALL #CBEB')
        assert [row['operation'] for row in prefix] == [expected, 'RET C']
        row_roots.append(dict(name=name, original_prefix=prefix,
                              row_filter_call_PCs=[site['instruction']['address'] for site in row_sites if site['owner'] == name]))
    assert body('RepaintAndTrack')[0]['operation'] == 'RES 7,A'
    # Проверка физического продолжения корабельного действия в пять удалений.
    ship = body('HandleShipModelAction')
    assert [row['operation'] for row in ship] == ['CALL #CBEB', 'RET C', 'DEC A',
        'JR Z,#67AA', 'CALL #C85E', 'JR NZ,#67A9']
    assert ship[-1]['address'] + len(bytes.fromhex(ship[-1]['hex'])) == 0x6780
    # Проверка прямого выбора команды CloseAllItems после удаления самого контекстного меню.
    context = body('ActivateContextMenu')[:15]
    assert [row['operation'] for row in context] == ['CALL #CBEB', 'RET C', 'DEC A', 'JP Z,#7549',
        'CALL #C85E', 'RET Z', 'RET', 'CALL #C873', 'LD A,(#757A)', 'INC A', 'RET Z',
        'DEC A', 'JP Z,#A770', 'DEC A', 'JP Z,#A781']
    # Проверка числового совпадения другой загруженной фазы, здесь 6780 является UpdateBodyMotion.
    action_code = {row['address']: row for group in flow if group['name'] == 'Action' for row in group['instructions']}
    action_owner = next(owner for owner in functions if owner['region'] == 'Action' and owner['address'] == 0x6780)
    assert action_owner['name'] == 'UpdateBodyMotion'
    assert code[0x6780]['operation'] == 'LD HL,#9A58' and code[0x6780]['slot'] == 4
    assert action_code[0x6780]['operation'] == 'LD HL,#8000' and action_code[0x6780]['slot'] == 17
    parents = dict(numeric_group_target_sites=parent_sites,
        Station_ship_direct_caller='ConfirmShipModelTrade',
        original_ship_action_fallthrough=ship, ship_action_continuation_PC=0x6780,
        original_context_menu_command_prefix=context, CloseAll_command_row=1,
        row_filter_direct_sites=row_sites, row_filter_normal_roots=row_roots,
        row_filter_call_sites=21, row_filter_root_count=20,
        full_Track_entry_first_instruction=body('RepaintAndTrack')[0],
        phase_alias=dict(region='Action', source=action_owner['path'], target_owner=action_owner['name'],
                         original_first_instruction=action_code[0x6780],
                         same_CPU_address_different_loaded_program=True,
                         Station_group_call_not_inferred=True),
        ship_callback_entry_Active_zero_requires_CloseActiveItem_callback_contract=True,
        all_indirect_or_internal_parent_entries_excluded=False)
    return dict(direct_transfer_count=32, direct_sites=sites, counts_by_owner=expected_counts,
                common_prefix_roots=roots, direct_drop_sites_in_these_roots=23,
                original_RepaintItemCore_prefix=core, original_flag_wrapper=flag,
                original_track_wrapper_from_KeepSelector=track,
                CloseMenuOnRow_fallthrough=dict(original_body=close_row, continuation_PC=0xC873),
                grouped_removal_parent_contexts=parents,
                normal_root_continuation_implies_prior_CloseActiveItem_call=True,
                assumptions=['entry through the listed normal handler Entry, original opcodes and operands',
                             'ordinary balanced child returns, no IRQ NMI or external code modification'],
                Active_zero_without_callback_contract_inferred=False,
                internal_entry_origins_all_indirect_transfers_and_full_drop_lifecycle_proved=False)


def check_Flags_group_writer_controls(code):
    """Исходные локальные писатели сохраняют E0, без исполнения внешних рисователей."""
    from CheckMusic import Simulator, PC
    memory = bytearray(65536)
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        memory[row['address']:row['address'] + len(raw)] = raw
    # Проверка точных команд четырёх одноинструкционных писателей и полного условного префикса пятого.
    single = [(0x7E38, 'SET 0,(HL)', 'set'), (0x7E42, 'RES 0,(HL)', 'reset'),
              (0xA80C, 'RES 0,(HL)', 'reset'), (0xA81F, 'SET 0,(HL)', 'set')]
    assert all(code[pc]['operation'] == operation for pc, operation, _ in single)
    toggle_pcs = (0x9EAC, 0x9EAD, 0x9EAF, 0x9EB1, 0x9EB3)
    assert [code[pc]['operation'] for pc in toggle_pcs] == [
        'LD A,(HL)', 'BIT 4,A', 'JR NZ,#9EC0', 'XOR #01', 'LD (HL),A']
    baseline = bytes(memory)
    target = 0xF101
    profiles = []
    # Исполнение всех исходных значений поля, включая запрещённый по bit4 путь без записи.
    for pc, kind in [(pc, kind) for pc, _, kind in single] + [(0x9EAC, 'toggle_unless_bit4')]:
        branches = dict(write_path=0, prohibited_path=0)
        steps = 0
        for value in range(256):
            memory[:] = baseline
            memory[target] = value
            cpu = Simulator(memory, {'PC': pc, 'HL': target, 'SP': 0x7FFE})
            if kind == 'toggle_unless_bit4':
                # Остановка до CALL рисователя либо POP, эти внешние эффекты не подменяются локальной проверкой.
                for _ in range(5):
                    if cpu.registers[PC] in (0x9EB4, 0x9EC0):
                        break
                    cpu.run()
                    steps += 1
                end = 0x9EC0 if value & 0x10 else 0x9EB4
                expected = value if value & 0x10 else value ^ 1
                assert cpu.registers[PC] == end
                branches['prohibited_path' if value & 0x10 else 'write_path'] += 1
            else:
                cpu.run()
                steps += 1
                assert cpu.registers[PC] == pc + len(bytes.fromhex(code[pc]['hex']))
                expected = value | 1 if kind == 'set' else value & 0xFE
                branches['write_path'] += 1
            # Проверка всего остального адресного пространства и неизменности семи старших битов поля.
            assert memory[target] == expected and memory[target] & 0xFE == value & 0xFE
            assert memory[target] & 0xE0 == value & 0xE0
            memory[target] = baseline[target]
            assert bytes(memory) == baseline
        profiles.append(dict(start_PC=pc, operation_class=kind, original_Flags_values=256,
                             branches=branches, original_instruction_steps=steps))
    assert sum(row['original_instruction_steps'] for row in profiles) == 2048
    return dict(CPU_cases=1280, original_instruction_steps=2048, profiles=profiles,
                field_fixture_address=target, all_other_RAM_unchanged=True,
                bits_7_to_1_preserved=True, group_E0_preserved=True,
                original_local_opcodes_executed=True, external_renderers_not_executed=True,
                actual_game_entry_HL_values_or_global_Flags_invariant_proved=False,
                simulator_source_sha256=sha256((Path(__file__).parent/'vendor/skoolkit-10.1/skoolkit/simulator.py').read_bytes()).hexdigest())


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {entry['slot']: entry for entry in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    functions_bytes = (reports / 'Functions.json').read_bytes()
    flow, functions = json.loads(flow_bytes), json.loads(functions_bytes)
    # Проверка точной разницы реестров после публикации двух исходных RET, новые неизвестные изменения не допускаются.
    publication = inspect_delta()
    assert publication['previous_full_registries_reconstructed_byte_identically']
    assert publication['only_added_two_Station_RET_rows_and_analysis_roots']
    assert publication['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert publication['functions_sha256'] == sha256(functions_bytes).hexdigest()
    checked = 0
    active_index_stores = []
    active_byte_stores = []
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            checked += 1
            # Поиск всех абсолютных записей в активность и оба байта индекса, включая соседние слова.
            operand = absolute_operand(raw)
            if operand is not None and operand[0] == 'write':
                _, address, width = operand
                touched = {(address + index) & 65535 for index in range(width)}
                item = dict(region=group['name'], instruction=row, addresses=sorted(touched))
                if touched.intersection((0x9E7E, 0x9E7F)):
                    active_index_stores.append(item)
                if 0x9E78 in touched:
                    active_byte_stores.append(item)
    assert checked == 50959
    entry = entries[4]
    source = disk[entry['offset']:entry['offset'] + entry['length']]
    assert int.from_bytes(source[0x9E8B - 0x6000:0x9E8D - 0x6000], 'little') == 0x9A58
    assert source[0xCCA4 - 0x6000:0xCCA6 - 0x6000] == b'\x00\x00'
    activation = inspect_dispatch_activation_keys(source, flow, disk, entry)
    station = next(group['instructions'] for group in flow if group['name'] == 'Station')
    code = {row['address']: row for row in station}
    drop_frontier = drop_entry_frontier(flow, functions, code)
    local_flag_controls = check_Flags_group_writer_controls(code)
    assert [(row['region'], row['instruction']['address'], row['instruction']['operation'])
            for row in active_index_stores] == [('Station', 0xCC97, 'LD (#9E7E),DE')]
    assert [(row['region'], row['instruction']['address']) for row in active_byte_stores] == [
        ('StationBoot', 0x400F), ('Station', 0x7A11), ('Station', 0x9E87), ('Station', 0xCC94)]
    regions = {group['name']: {row['address']: row for row in group['instructions']} for group in flow}
    # Проверка значений активности, нулевые записи не назначают новый активный ключ.
    zero_setups = [('StationBoot', 0x400C), ('Station', 0x7A10), ('Station', 0x9E86)]
    assert all(regions[region][pc]['operation'] == 'XOR A' for region, pc in zero_setups)
    assert regions['StationBoot'][0x400D]['operation'] == 'OUT (#FE),A'
    assert all(row['instruction']['operation'] == 'LD (#9E78),A' for row in active_byte_stores)
    assert code[0xCC92]['operation'] == 'LD A,#FF'
    activation_operations = ['CALL #BE38', 'CALL #9E97', 'JR NZ,#CC9F', 'LD HL,#9A58',
        'LD (#9E8B),HL', 'CALL #9E77', 'LD A,#FF', 'LD (#9E78),A', 'LD (#9E7E),DE',
        'HALT', 'CALL #9EA5', 'LD A,(#9839)', 'RLA', 'LD HL,#0000', 'LD (#9E8B),HL', 'RET']
    activation_owner = next(row for row in functions if row['region'] == 'Station' and row['name'] == 'ActivateItem')
    activation_rows = [row for row in station if row['slot'] == activation_owner['slot']
                       and activation_owner['offset'] <= row['offset'] < activation_owner['end_offset']]
    assert [row['operation'] for row in activation_rows] == activation_operations
    active_origins = dict(Index_operand=0x9E7E, Active_operand=0x9E78,
        absolute_Index_writers=active_index_stores, absolute_Active_writers=active_byte_stores,
        zero_value_preparations=[dict(region=region, instruction=regions[region][pc]) for region, pc in zero_setups],
        sole_nonzero_Active_absolute_writer_PC=0xCC94, nonzero_value=0xFF,
        original_ActivateItem_body=activation_rows,
        sole_absolute_Index_writer_follows_Active_FF_without_branch=True,
        prerequisites=['original opcode and operand values, completed normal ActivateItem path',
                       'MoveItemToTail GetItemFrameBit and CloseActiveItem preserve DE under their contracts',
                       'no intervening IRQ NMI external writes or paging change'],
        all_indirect_block_stack_generated_or_unregistered_writers_excluded=False)
    assert code[0xCC21]['operation'] == 'LD (#CCA4),HL'
    assert code[0x9E8D]['operation'] == 'LD HL,#9A58'
    assert code[0x9E90]['operation'] == 'LD (#9E8B),HL'
    assert code[0xCC89]['operation'] == 'LD HL,#9A58'
    assert code[0xCC8C]['operation'] == 'LD (#9E8B),HL'
    assert code[0xCCA3]['operation'] == 'LD HL,#0000'
    assert code[0xCCA6]['operation'] == 'LD (#9E8B),HL'
    callbacks = []
    for route in activation['dispatcher_routes']:
        # Диспетчер передаёт HL=EventHandler+3, JP меняет PC, сохраняя HL.
        target = route['action_entry']
        setters = []
        for step in route['path'][:-1]:
            match = re.fullmatch(r'LD HL,#([0-9A-F]{4})', step['operation'])
            if match:
                target = int(match[1], 16)
                setters.append(step['pc'])
            else:
                assert step['operation'].startswith('JP #')
        owners = [row for row in functions if row['region'] == 'Station'
                  and row['address'] <= target < row['address'] + row['end_offset'] - row['offset']]
        assert len(owners) == 1
        owner = owners[0]
        assert not Path(owner['path']).is_absolute() and (ROOT / owner['path']).is_file()
        callbacks.append(dict(key=route['key'], installer_call_PC=route['call_site'],
            callback=target, callback_owner=owner['name'], callback_source=owner['path'],
            explicit_HL_setter_PCs=setters,
            HL_from_dispatcher_when_no_setter=not setters,
            original_instruction_path=route['path']))
    assert len(callbacks) == 23
    assert [row['key'] for row in callbacks if row['HL_from_dispatcher_when_no_setter']] == [8]
    # Проверка исходной группы popup, способной удалять ключи перед новой диспетчеризацией.
    from VerifySources import structure_symbols
    structs = structure_symbols()
    assert structs['FINTERFACEITEM'] == 16 and structs['FINTERFACEITEM.FLAGS'] == 4
    interface = source[0x90FD:0x93DD]
    assert len(interface) == 46 * 16 and source[0x93DD] == 0x80
    popup_keys = [index for index in range(46) if interface[16 * index + 4] & 0xE0 == 0x20]
    activation_keys = sorted({row['key'] for row in callbacks})
    assert popup_keys == [10, 40, 43, 44]
    assert len(activation_keys) == 23 and not set(activation_keys).intersection(popup_keys)
    # Проверка реального фильтра удаления, выбранный индекс и все другие группы сохраняются.
    popup_operations = '''LD HL,(#9CA6) | INC HL | LD B,(HL) | DEC B | RET Z | INC B | DEC HL | LD C,(HL)
INC BC | LD A,(BC) | INC BC | LD E,A | LD A,(BC) | LD D,A | PUSH HL | LD HL,#FFF0
XOR A | SBC HL,DE | JR Z,#9E40 | LD L,E | LD H,D | CALL #9EEB | LD A,(HL) | AND #E0
CP #20 | POP HL | INC HL | INC HL | JP NZ,#9E22 | CALL #C873 | JP #9E1F'''
    popup_owner = next(row for row in functions if row['region'] == 'Station' and row['name'] == 'RemoveOtherPopups')
    popup_rows = [row for row in station if row['slot'] == popup_owner['slot']
                  and popup_owner['offset'] <= row['offset'] < popup_owner['end_offset']]
    assert [row['operation'] for row in popup_rows] == [
        text.strip() for text in re.split(r'[|\n]', popup_operations) if text.strip()]
    popup_domain = dict(original_interface_file_offset=0x90FD,
        original_interface_bytes_sha256=sha256(interface).hexdigest(),
        structure_source_sha256=sha256((ROOT/'Includes/Structs/Include.inc').read_bytes()).hexdigest(),
        activation_keys=activation_keys, original_popup_group_keys=popup_keys,
        intersection=[], original_popup_filter_instructions=popup_rows,
        removal_group_mask=0xE0, removal_group_value=0x20,
        callback_installer_key_survives_popup_cleanup_if_present=True,
        assumptions=['active index belongs to one of these 23 original dispatcher routes',
                     'unique original draw list, intact wrapper indices and sentinel, length at most 46',
                     'original high group bits E0 preserved, low five Flags bits may vary',
                     'valid bank-0 code and fixed-RAM stack, no interfering IRQ or external writers'],
        all_active_index_origins_and_later_removals_exhausted=False,
        global_draw_list_bound_proved=False)
    # Отдельная проверка байтовых и словных абсолютных записей в два изменяемых операнда.
    writes = []
    for row in station:
        match = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|IX|IY|SP)', row['operation'])
        if not match:
            continue
        address = int(match[1], 16)
        width = 1 if match[2] == 'A' else 2
        if any(address <= target < address + width for target in (0x9E8B, 0x9E8C, 0xCCA4, 0xCCA5)):
            writes.append(dict(PC=row['address'], operation=row['operation'], width=width))
    assert {row['PC'] for row in writes} == {0x9E90, 0xCC21, 0xCC8C, 0xCCA6}
    assert not any(0x6C0D <= row['callback'] <= 0x6C6D for row in callbacks)
    helper = Path(__file__).parent / 'CheckActiveItem.py'
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_sha256=sha256(helper.read_bytes()).hexdigest(), original_disk_sha256=manifest['sha256'],
        absolute_memory_decoder_sha256=sha256((Path(__file__).parent/'InspectRenderHeaderAbsoluteAccesses.py').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        legacy_return_publication=publication,
        helper_registry_sha256={name: sha256((reports / name).read_bytes()).hexdigest()
                                for name in ('Symbols.json', 'ModifiedCode.json')},
        original_instructions_checked=checked, callbacks=callbacks, dispatcher_installer_paths=23,
        active_key_popup_group_exclusion=popup_domain,
        active_state_absolute_writer_origins=active_origins,
        known_Flags_writer_CPU_controls=local_flag_controls,
        draw_list_drop_entry_frontier=drop_frontier,
        explicit_callback_paths=22, preserved_dispatcher_HL_paths=1,
        Station_absolute_operand_writers=writes,
        EmptyCallback=0x9A58, Callback_operand=0x9E8B, NextCallback_operand=0xCCA4,
        original_route_and_operand_integrity_required=True,
        installation_after_normal_return_is_conditional=True,
        direct_targets_in_map_close_branch=False,
        callback_transitive_effects_and_selected_key_survival_proved=False,
        all_indirect_or_block_writers_or_game_states_proved=False,
        CPU_execution=True, CPU_scope='1280 local original Flags writer fixtures only',
        assembly_executed=False, native_execution=False)
    (reports / 'ActiveCallbackTargetsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Callback закрытия: 23 прямых пути, четыре абсолютных писателя двух операндов, цели установлены.')
    return result


if __name__ == '__main__':
    inspect()
