"""Выбор ключа и возврат callback контракта с полными страницами исходного 128.rom.

Документация: ../../../Docs/ContractMap.md#две-страницы-локального-128rom
"""
from hashlib import sha256
import json
import re

from CheckRowHighlight import ROOT, Simulator, make_context
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import get_registers, PC, SP


class ReadMemory(SliceableMemory):
    recording = False

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if self.recording and isinstance(address, int):
            if address == 1:
                self.rom_probes.append(value)
            if 0x98B0 <= address < 0x98BC:
                self.key_reads.append(address)
        return value

    def __setitem__(self, address, value):
        if self.recording:
            self.writes.append((address, value))
        super().__setitem__(address, value)


def inspect_module_ports(flow, disk, manifest):
    """Прямые переключатели станции и собственные OUT банковых модулей."""
    entries = {row['slot']: row for row in manifest['entries']}
    regions = {group['name']: {r['address']: r for r in group['instructions']} for group in flow}
    checked = 0
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked += 1

    def outputs(code):
        return [r for r in code.values() if r['operation'].startswith(('OUT ', 'OUTI', 'OUTD', 'OTIR', 'OTDR'))]

    station = regions['Station']
    pcs = sorted(station)
    constant_calls, restored_calls = [], []
    for index, pc in enumerate(pcs):
        match = re.fullmatch(r'(?:CALL|JP) (?:(?:[A-Z]+),)?#(6396|639F)', station[pc]['operation'])
        if not match:
            continue
        previous = station[pcs[index - 1]]
        assert previous['address'] + len(bytes.fromhex(previous['hex'])) == pc
        literal = re.fullmatch(r'LD A,#([0-9A-F]{2})', previous['operation'])
        if literal:
            value = int(literal[1], 16)
            assert value & 0x10
            constant_calls.append(dict(pc=pc, target=int(match[1], 16), value=value))
        else:
            assert pc == 0x9BB7 and previous['operation'] == 'POP AF'
            restored_calls.append(pc)
    assert len(constant_calls) == 111 and restored_calls == [0x9BB7]
    assert not any(outputs(regions[name]) for name in ('Map', 'Text', 'D3D'))

    # Проверка всех собственных OUT CONTROL, при возможном выборе памяти A содержит бит 4.
    control = regions['Controls']
    expected_values = {0x4010: 0x1F, 0x4014: 0x18, 0x4205: 0x18, 0x5E37: 0x11,
        0xDAE9: 0x16, 0xDAFA: 0x11, 0xDB2F: 0x16, 0xDB40: 0x10, 0xDB49: 0x11}
    control_outputs = {r['address'] for r in outputs(control)}
    assert control_outputs == set(expected_values) | {0x5E41, 0x5E47}
    for pc, value in expected_values.items():
        assert control[pc]['operation'] == 'OUT (C),A'
        previous = next(r for r in control.values()
                        if r['address'] + len(bytes.fromhex(r['hex'])) == pc)
        if previous['operation'] == 'LD BC,#7FFD':
            previous = next(r for r in control.values()
                            if r['address'] + len(bytes.fromhex(r['hex'])) == previous['address'])
        assert previous['operation'] == f'LD A,#{value:02X}' and value & 0x10

    def sequence(code, start, operations):
        for operation in operations:
            assert code[start]['operation'] == operation
            start += len(bytes.fromhex(code[start]['hex']))

    # Два собственных OUT станции адресуют память, десять принадлежат AY-ветвям ISR.
    sequence(station, 0x639F, ['PUSH BC', 'LD (#6306),A', 'LD BC,#7FFD', 'OUT (C),A'])
    sequence(station, 0x7E63, ['DI', 'LD A,#1F', 'LD BC,#7FFD', 'OUT (C),A'])
    station_ports = {0x63A6: 0x7FFD, 0x7E69: 0x7FFD}
    for first, last in ((0x9B2E, 0x9B5E), (0x9B68, 0x9B75)):
        known = {}
        for pc, row in sorted(station.items()):
            if not first <= pc < last:
                continue
            operation = row['operation']
            pair = re.fullmatch(r'LD BC,#([0-9A-F]{4})', operation)
            literal = re.fullmatch(r'LD (A|B),#([0-9A-F]{2})', operation)
            if pair:
                value = int(pair[1], 16)
                known['B'], known['C'] = value >> 8, value & 255
            elif literal:
                known[literal[1]] = int(literal[2], 16)
            elif operation in ('LD A,B', 'LD B,A'):
                destination, source = operation[3:].split(',')
                assert known[source] is not None
                known[destination] = known[source]
            elif operation == 'IN A,(C)':
                known['A'] = None
            elif operation == 'XOR A':
                known['A'] = 0
            elif operation == 'OUT (C),A':
                station_ports[pc] = known['B'] * 256 + known['C']
                assert station_ports[pc] in (0xFFFD, 0xBFFD)
            else:
                assert re.fullmatch(r'LD \(#[0-9A-F]{4}\),A', operation), (pc, operation)
    assert set(station_ports) == {r['address'] for r in outputs(station)}
    assert sum(port == 0x7FFD for port in station_ports.values()) == 2

    sequence(control, 0x5E3C, ['LD BC,#FFFD', 'LD A,#07', 'OUT (C),A',
        'LD B,#BF', 'LD A,#DB', 'OUT (C),A'])
    music = regions['Music']
    sequence(music, 0xDB7C, ['LD DE,#0E00', 'DEC D', 'LD BC,#FFFD', 'OUT (C),D',
        'LD B,#BF', 'OUT (C),E', 'JR NZ,#DB7F'])
    # Прямой проход вывода кадра, обе ветви последнего условного выхода сохраняют известные BC.
    registers = {}
    music_ports = {0xDB83: 0xFFFD, 0xDB87: 0xBFFD}
    for pc, row in sorted(music.items()):
        if not 0xE310 <= pc < 0xE37C:
            continue
        operation = row['operation']
        match = re.fullmatch(r'LD (DE|BC),#([0-9A-F]{4})', operation)
        if match:
            value = int(match[2], 16)
            registers[match[1][0]], registers[match[1][1]] = value >> 8, value & 255
        elif operation in ('LD B,D', 'LD B,E'):
            registers['B'] = registers[operation[-1]]
        elif operation.startswith('OUT '):
            music_ports[pc] = registers['B'] * 256 + registers['C']
        elif operation == 'OUTI':
            # OUTI выводит в BC с уже уменьшенным B, следующая пара заново загружает B.
            registers['B'] = (registers['B'] - 1) & 255
            music_ports[pc] = registers['B'] * 256 + registers['C']
        else:
            assert not re.match(r'(?:LD|INC|DEC|POP|RES|SET|RL|RR|SLA|SRA|SRL) (?:BC|DE|B|C|D|E)(?:,|$)', operation)
            assert operation != 'EXX'
            assert not operation.startswith(('CALL ', 'JP ', 'POP ', 'EX '))
            if operation.startswith('JR '):
                assert operation == 'JR Z,#E37C'
    assert set(music_ports) == {r['address'] for r in outputs(music)}
    assert set(music_ports.values()) == {0xFFFD, 0xBFFD, 0xBEFD}
    return dict(original_instructions_checked=checked, station_constant_selector_calls=constant_calls,
        station_restore_saved_AF_call_sites=restored_calls,
        Station_direct_OUT_ports=[dict(pc=pc, port=port) for pc, port in sorted(station_ports.items())],
        Station_memory_OUT_data_sources=[dict(pc=0x63A6, source='A входа SelectMemoryPage'),
            dict(pc=0x7E69, constant=0x1F)],
        all_Station_registered_own_OUT_sites_classified=True,
        modules_without_own_OUT=['Map', 'Text', 'D3D'],
        Controls_OUT_values_with_bit4=[dict(pc=pc, value=value) for pc, value in sorted(expected_values.items())],
        Controls_AY_OUT_ports=[dict(pc=0x5E41, port=0xFFFD), dict(pc=0x5E47, port=0xBFFD)],
        Music_OUT_ports=[dict(pc=pc, port=port) for pc, port in sorted(music_ports.items())],
        port_operand_instructions_assumed_unmodified=True,
        entry_through_literal_setup_assumed=True, arbitrary_mid_sequence_entries_excluded=False,
        ROM_internal_OUT_instructions_checked=False, all_indirect_and_generated_IO_exhausted=False,
        full_station_ROM1_invariant_proved=False, hardware_paging_lock_or_aliasing_modeled=False)


def check_boot_handoff(flow, disk, manifest, banks, rom):
    """Последний выбор ROM перед EI/JP, независимо от прежней тени страницы."""
    from CheckScreenUpdate import PortTrace
    from skoolkit.simutils import IFF, IM
    entry = next(r for r in manifest['entries'] if r['slot'] == 4)
    source = disk[entry['offset']:entry['offset'] + entry['length']]
    assert source[0x306] == 1
    code = {r['address']: r for group in flow if group['name'] == 'StationBoot'
            for r in group['instructions'] if 0x429E <= r['address'] < 0x42B5}
    assert [code[pc]['operation'] for pc in sorted(code)] == ['LD A,#10', 'CALL #639F',
        'LD A,(#99B3)', 'LD (#9B62),A', 'LD HL,#993D', 'LD (#6309),HL',
        'IM 2', 'EI', 'JP #9A59']
    cases = 0
    for initial_page in (0, 0x10):
        for old_shadow in range(256):
            memory = SliceableMemory(banks=[bank.copy() for bank in banks], out7ffd=initial_page)
            memory.roms = (list(rom[:16384]), list(rom[16384:]))
            memory.out7ffd(initial_page)
            # Исполняемая копия низкого загрузчика берётся по его физическим смещениям.
            for row in code.values():
                raw = bytes.fromhex(row['hex'])
                for index, value in enumerate(source[row['offset']:row['offset'] + len(raw)]):
                    memory[row['address'] + index] = value
                assert bytes(memory[row['address']:row['address'] + len(raw)]) == raw
            memory[0x6306] = old_shadow
            cpu = Simulator(memory)
            cpu.registers[:] = get_registers({'PC': 0x429E, 'SP': 0x7FFE, 'BC': 0x36C9}, None, False)
            ports = PortTrace(cpu)
            cpu.set_tracer(ports)
            for steps in range(40):
                if cpu.registers[PC] == 0x9A59:
                    break
                cpu.run()
            else:
                raise AssertionError('Нет передачи в MainLoop')
            assert ports.writes == [(0x7FFD, 0x10)]
            assert memory.o7ffd == memory[0x6306] == 0x10 and memory[1] == 0xAF
            assert cpu.registers[SP] == 0x7FFE and cpu.registers[IFF] == 1 and cpu.registers[IM] == 2
            assert memory[0x6309:0x630B] == [0x3D, 0x99]
            cases += 1
    return dict(passed=True, cases=cases, original_shadow_in_STATIONF=1,
        entry=0x429E, stop_at_MainLoop=0x9A59, initial_hardware_pages=[0, 0x10],
        all_256_prior_shadow_bytes=True, all_outputs_equal=[[0x7FFD, 0x10]],
        final_hardware_page_and_shadow=0x10, final_ROM_probe=0xAF,
        final_IFF=1, final_IM=2, external_SP_preserved=True,
        low_bootstrap_instructions_copied_from_original_physical_offsets=True,
        loader_prefix_and_DOS_calls_executed=False, IRQ_accepted=False,
        subsequent_MainLoop_or_contract_callback_executed=False,
        hardware_paging_lock_modeled=False, unlocked_paging_assumed=True)


def check_contract_close_path(flow, banks, rom):
    """Настоящие установщик, закрытие и локальный callback, с подготовленным активным элементом."""
    from CheckScreenUpdate import put, PortTrace
    code = {r['address']: r for group in flow if group['name'] == 'Station' for r in group['instructions']}
    modified = json.loads((ROOT / 'Tools/Disasm/Reports/ModifiedCode.json').read_bytes())
    mutable = {r['target'] + index for r in modified
               if r.get('target_region', r['region']) == 'Station' for index in range(r['size'])}
    # Индекс настоящей обёртки подготавливается так же, как в цикле привязки загрузчика.
    mutable.update((0x7CF9, 0x7CFA))
    profiles = []
    for page in (0, 0x10):
        memory = ReadMemory(banks=[bank.copy() for bank in banks], out7ffd=page)
        memory.roms = (list(rom[:16384]), list(rom[16384:]))
        memory.out7ffd(page)
        put(memory, 0x7CF9, [18, 0])
        # Один настоящий обработчик в подготовленном списке, код callback не подменяется.
        put(memory, 0x9CA6, [0, 0xE0])
        put(memory, 0xE000, [0xF8, 0x7C, 1, 1])
        memory[0xF0FD + 18 * 16 + 4] = 0x11
        memory[0x9E78] = 255
        put(memory, 0x9E7E, [18, 0])
        put(memory, 0x7FFE, [255, 63])
        memory[0x6306] = page
        cpu = Simulator(memory)
        cpu.registers[:] = get_registers({'PC': 0x7CBC, 'SP': 0x7FFE, 'DE': 18,
            'AF': 0x8000, 'IY': 0x5C3A}, None, False)
        ports = PortTrace(cpu)
        cpu.set_tracer(ports)

        def verify_instruction():
            pc = cpu.registers[PC]
            assert pc in code
            raw = bytes.fromhex(code[pc]['hex'])
            for index, value in enumerate(raw):
                if pc + index not in mutable:
                    assert memory[pc + index] == value, (pc, index)

        for install_steps in range(1000):
            if cpu.registers[PC] == 0x3FFF:
                break
            verify_instruction()
            cpu.run()
        else:
            raise AssertionError('Установщик callback не вернулся')
        assert memory[0x9E8B:0x9E8D] == [0xC6, 0x7C]
        assert memory[0xCCA4:0xCCA6] == [0xC6, 0x7C]
        assert cpu.registers[SP] == 0x8000
        # Новая внешняя рамка вызывает закрытие, сохраняя результаты установщика в памяти.
        put(memory, 0x7FFE, [255, 63])
        cpu.registers[SP], cpu.registers[PC] = 0x7FFE, 0x9E77
        memory.rom_probes, memory.key_reads, memory.writes = [], [], []
        memory.recording = True
        callback_entries = 0
        for close_steps in range(1000):
            pc = cpu.registers[PC]
            if pc == 0x7D14:
                break
            if pc == 0x7CC6:
                callback_entries += 1
                assert memory[0x9E78] == 0
                assert cpu.registers[0:2] == [0, 0x44]
            verify_instruction()
            cpu.run()
        else:
            raise AssertionError('Закрытие не дошло до общего центрирования')
        memory.recording = False
        key = 0x98B4 if page == 0 else 0x98B0
        probe = 1 if page == 0 else 0xAF
        assert callback_entries == 1 and memory.rom_probes == [probe, probe]
        assert memory.key_reads == list(range(key, key + 4))
        assert not ports.writes and memory.o7ffd == memory[0x6306] == page
        assert cpu.registers[SP] == 0x7FF8
        assert memory[0x9E8B:0x9E8D] == [0xC6, 0x7C]
        profiles.append(dict(initial_page=page, final_page=memory.o7ffd,
            install_instructions=install_steps, close_instructions=close_steps,
            callback_entries=callback_entries, ROM_probes=memory.rom_probes,
            key_read_addresses=memory.key_reads, OUT_count=len(ports.writes),
            callback_AF_on_entry=0x0044, SP_before_common_centering=cpu.registers[SP],
            callback_cleanup_after_return_not_yet_executed=True))
        # Первый выбор банка общего хвоста устанавливает ROM 1 до вызова кода карты.
        assert code[0x7D14]['operation'] == 'LD A,#11'
        assert code[0x7D16]['operation'] == 'CALL #639F'
        for paging_steps in range(30):
            if cpu.registers[PC] == 0x7D19:
                break
            verify_instruction()
            cpu.run()
        else:
            raise AssertionError('Общий хвост не завершил первый выбор страницы')
        assert ports.writes == [(0x7FFD, 0x11)]
        assert memory.o7ffd == memory[0x6306] == 0x11 and memory[1] == 0xAF
        assert cpu.registers[SP] == 0x7FF8
        profiles[-1]['first_common_tail_page_selection'] = dict(stop_before_map_call=0x7D19,
            instructions=paging_steps, outputs=ports.writes.copy(), final_page=0x11,
            final_ROM_probe=0xAF, callback_stack_preserved=True, map_call_executed=False)
    return dict(passed=True, profiles=profiles, source_button_index=18,
        real_installer_entry=0x7CBC, real_close_entry=0x9E77, real_callback=0x7CC6,
        stop_before_common_centering=0x7D14, renderer_wrapper=0x7CF8,
        additional_stop_after_first_common_page_selection=0x7D19,
        draw_list_fixture_address=0xE000, active_index_and_list_prepared=True,
        item_flags_fixture=0x11, graphics_suppressed_by_flag_bit4=True,
        installer_input_selector=0x80, actual_mouse_or_event_dispatch_executed=False,
        full_callback_return_or_cleanup_executed=False, full_game_frame_executed=False,
        input_page_is_prepared=True, unchanged_nonmutable_instruction_bytes_checked=True,
        all_eight_RAM_banks_independently_compared=False, IRQ_executed=False)


def check_complete_contract_close(banks, rom, *, release_frame=False):
    """Возврат настоящего callback через карту и очистку активного элемента."""
    from ProbeShipPreviewCallbacks import Fixture, put
    from CheckMapViewCenter import reference as center
    profiles = []
    for page in (0, 0x10):
        for info in (False, True):
            for matched in (False, True):
                for alternative in (bytes(4), bytes.fromhex('384BF34A')):
                    fixture = Fixture(banks, page=page)
                    memory, registers = fixture.memory, fixture.sim.registers
                    memory.roms = (list(rom[:16384]), list(rom[16384:]))
                    memory.out7ffd(page)
                    put(memory, 0x6DA9, (11, 0))
                    put(memory, 0xF1AD, (1, 1, 12, 12, 6, 0))
                    put(memory, 0x7690, (19, 0))
                    put(memory, 0xF22D, (16, 0, 16, 24, 6, 13))
                    put(memory, 0x6300, (0, 0, 0, 0, 80, 72))
                    put(memory, 0x983F, (0x70, 0x70, 0x70, 0x70, 0))
                    put(memory, 0x98B4, alternative)
                    offer_words = bytes(memory[0x98B4:0x98BC])
                    key = alternative if page == 0 else bytes(memory[0x98B0:0x98B4])
                    put(memory, 0x990A, bytes((255, 0, 0, 0, 0)) * 10 + bytes((128,)))
                    put(memory, 0x993D, bytes((255, 0, 0, 0, 0)) * 10 + bytes((128,)))
                    if matched:
                        put(memory, 0x990A, key + bytes((5,)))
                    memory[0x99A3], memory[0x99B4], memory[0x988E] = 128, 1, 0
                    memory[0x78D7] = 0xA7
                    # Подготовленное активное состояние кнопки с настоящей обёрткой и списком.
                    put(memory, 0x7CF9, (18, 0))
                    memory[0xF0FD + 18 * 16 + 4] = 0x11
                    draw_list = bytes((0xF8, 0x7C)) + (bytes((0x8F, 0x76)) if info else b'') + bytes((1, 1))
                    put(memory, 0xF3DE, draw_list)
                    memory[0x9E78] = 255
                    put(memory, 0x9E7E, (18, 0))
                    registers[0:2], registers[4:6] = [128, 0], [0, 18]
                    fixture.run(0x7CBC)
                    assert fixture.wakes == 0 and memory[0x9E8B:0x9E8D] == [0xC6, 0x7C]
                    put(memory, 0x7FFE, (255, 63))
                    registers[SP] = 0x7FFE
                    saved_context = (registers[6:8], registers[4:6])
                    hits = []
                    close_entries = 0

                    def observe(active, pc):
                        nonlocal saved_context, close_entries
                        if pc == 0x9E77:
                            close_entries += 1
                            if release_frame:
                                assert registers[3] == 0 and registers[4] == 1
                            saved_context = (registers[6:8], registers[4:6])
                        elif pc == 0x7CC6:
                            assert memory[0x9E78] == 0 and registers[0:2] == [0, 0x44]
                            assert memory.o7ffd == page
                            hits.append(pc)
                        elif pc == 0x7D14:
                            assert registers[4:8] == [key[1], key[0], key[3], key[2]]
                            hits.append(pc)
                        elif pc == 0x9E8D:
                            assert memory.o7ffd == 0x10 and memory[0x9E8B:0x9E8D] == [0xC6, 0x7C]
                            hits.append(pc)

                    if release_frame:
                        # Уже активная кнопка, прежний код нажатия 1 и текущие отпущенные устройства.
                        memory[0x9AD0], memory[0x9A82] = 1, 1
                        registers[PC] = 0x9A81
                        for frame_steps in range(1200000):
                            pc = registers[PC]
                            if pc == 0x9A81 and frame_steps:
                                break
                            observe(fixture, pc)
                            if memory[pc] == 0x76:
                                fixture.wake(pc)
                            else:
                                fixture.sim.run()
                        else:
                            raise AssertionError('Кадр отпускания не вернулся к Frame')
                        assert memory[0x9AD0] == 0
                    else:
                        fixture.run(0x9E77, observe)
                    first, second = int.from_bytes(key[:2], 'little'), int.from_bytes(key[2:], 'little')
                    x, y = ((first & 255) << 8) | (second & 255), (first & 0xFF00) | (second >> 8)
                    cx, cy, _ = center(x, y, 80, 72)
                    assert hits == [0x7CC6, 0x7D14, 0x9E8D]
                    assert close_entries == 1
                    assert bytes(memory[0x9844:0x9849]) == key + bytes((5 if matched else 0,))
                    assert memory[0x6300:0x6304] == [cx & 255, cy & 255, cx >> 8, cy >> 8]
                    assert (registers[6:8], registers[4:6]) == saved_context
                    assert memory[0x9E8B:0x9E8D] == [0x58, 0x9A] and memory[0x9E78] == 0
                    assert memory.o7ffd == memory[0x6306] == 0x10 and memory[1] == 0xAF
                    assert registers[SP] == (0x7FFE if release_frame else 0x8000)
                    assert fixture.wakes == 2 + int(info) + int(release_frame)
                    assert bytes(memory[0x98B4:0x98BC]) == offer_words and memory[0x98BF] == 1
                    profiles.append(dict(initial_page=page, information_panel=info, stored_key_match=matched,
                        prepared_alternative_key=alternative.hex(), actual_selected_key=key.hex(),
                        Variant=5 if matched else 0, independent_map_origin=[cx, cy],
                        actual_IM2_at_HALT=fixture.wakes, final_page=0x10,
                        active_cleared=True, callback_cleared=True,
                        close_return_and_HL_DE_preserved=True,
                        external_return_executed=not release_frame,
                        station_Frame_stack_preserved=release_frame,
                        release_frame_instructions=frame_steps if release_frame else None))
    assert len(profiles) == 16
    return dict(passed=True, cases=len(profiles), profiles=profiles,
        real_IM2_count=sum(p['actual_IM2_at_HALT'] for p in profiles),
        full_callback_and_close_return_executed=True, original_map_redraw_executed=True,
        independent_center_coordinates=True, independent_whole_bitmap=False,
        prepared_active_item_and_list=True, mouse_and_event_dispatch_executed=False,
        mouse_device_poll_in_ISR_executed=release_frame,
        interface_event_dispatch_executed=False,
        full_pointer_hit_test_and_press_sequence_executed=False,
        station_release_frame_executed=release_frame,
        current_input_from_original_pollers_and_merge=release_frame,
        prepared_previous_action=1 if release_frame else None,
        prepared_EventEnabled=1 if release_frame else None,
        stop_at_next_Frame=0x9A81 if release_frame else None,
        arbitrary_asynchronous_IRQ_timing_modeled=False,
        first_alternative_key_is_fixture_in_nonzero_cases=True,
        full_unknown_word_writer_graph_proved=False, input_page_is_fixture=True,
        IRQ_only_at_HALT=True, music_disabled=True, ROM_instructions_executed=False,
        native_execution=False, assembly_executed=False)


def check_zero_probe(memory, cpu, port_value):
    # Наблюдение фиксированного числа оборотов исходной петли при неизменном нулевом пробнике.
    before_banks = [bytearray(bank) for bank in memory.banks]
    rom_before = tuple(bytes(rom) for rom in memory.roms)
    cpu.registers[:] = get_registers({'PC': 0x7CC6, 'SP': 0x7FFE}, None, False)
    memory.rom_probes, memory.key_reads, memory.writes = [], [], []
    memory.recording = True
    for _ in range(3 + 5 * 64):
        cpu.run()
    memory.recording = False
    assert memory.rom_probes == [0] * 64 and not memory.key_reads
    assert memory.writes == [(0x98BF, 1)]
    before_banks[2][0x18BF] = 1
    assert [bytes(bank) for bank in before_banks] == [bytes(bank) for bank in memory.banks]
    assert tuple(bytes(rom) for rom in memory.roms) == rom_before
    assert cpu.registers[PC] == 0x7CCE and cpu.registers[SP] == 0x7FFE
    assert cpu.registers[6] * 256 + cpu.registers[7] == 0x99A3 + 64
    assert memory.o7ffd == port_value
    return dict(prepared_7ffd=port_value, actual_probe=0, iterations=64,
                key_reads=0, final_pc=0x7CCE, saved_cursor=0x99A3, working_cursor=0x99A3 + 64,
                exact_write_sequence_checked=True, all_eight_RAM_banks_compared=True,
                full_ROM_image_unchanged=True, stopped_by_observer=True)


def check_local_rom_keys(banks, rom, probe_pages, rows, disk, entry):
    profiles = []
    for port_value, probe in probe_pages:
        memory = ReadMemory(banks=[bank.copy() for bank in banks], out7ffd=port_value)
        # Подготовка двух полных ROM, байт пробника не подменяется отдельно.
        memory.roms = (list(rom[:16384]), list(rom[16384:]))
        memory.out7ffd(port_value)
        for row in rows:
            raw = bytes.fromhex(row['hex'])
            offset = entry['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            assert bytes(memory[row['address']:row['address'] + len(raw)]) == raw
        assert memory[1] == probe
        assert memory[0x7CCC:0x7CCE] == [0xA3, 0x99]
        cpu = Simulator(memory)
        if probe == 0:
            profiles.append(check_zero_probe(memory, cpu, port_value))
            continue
        for invocation in (1, 2):
            previous_cursor = int.from_bytes(bytes(memory[0x7CCC:0x7CCE]), 'little')
            cursor = 0x99A3 if probe & 128 else (previous_cursor + 1) & 65535
            key = (0x98B0 + 4 * (cursor - 0x99A3)) & 65535
            expected_key = bytes(memory[key:key + 4])
            before_banks = [bytes(bank) for bank in memory.banks]
            cpu.registers[:] = get_registers({'PC': 0x7CC6, 'SP': 0x7FFE, 'IY': 0x5C3A,
                'HL': 0x1357, 'DE': 0x247A, 'BC': 0x36C9, 'AF': 0x5A5D}, None, False)
            memory.rom_probes, memory.key_reads, memory.writes = [], [], []
            memory.recording = True
            for steps in range(100):
                if cpu.registers[PC] == 0x7D14:
                    break
                cpu.run()
            else:
                raise AssertionError('Нет выхода к общему хвосту центрирования')
            memory.recording = False
            assert memory.rom_probes == [probe, probe]
            assert memory.key_reads == list(range(key, key + 4))
            assert memory.writes == [(0x98BF, 1), (0x7CCC, cursor & 255), (0x7CCD, cursor >> 8)]
            assert cpu.registers[4] * 256 + cpu.registers[5] == int.from_bytes(expected_key[:2], 'little')
            assert cpu.registers[6] * 256 + cpu.registers[7] == int.from_bytes(expected_key[2:], 'little')
            assert cpu.registers[SP] == 0x7FFE and memory.o7ffd == port_value
            expected_banks = [bytearray(bank) for bank in before_banks]
            for address, value in memory.writes:
                bank = 5 if address < 0x8000 else 2 if address < 0xC000 else port_value & 7
                expected_banks[bank][address & 0x3FFF] = value
            assert all(bytes(actual) == bytes(expected) for actual, expected in zip(memory.banks, expected_banks))
            assert bytes(memory.roms[0]) + bytes(memory.roms[1]) == rom
            profiles.append(dict(prepared_7ffd=port_value, invocation=invocation,
                ROM_page=(port_value >> 4) & 1, actual_probe=probe, saved_cursor=cursor,
                key_start=key, key_bytes=expected_key.hex(), instructions=steps,
                exact_ROM_and_key_read_sequence_checked=True, exact_write_sequence_checked=True,
                all_eight_RAM_banks_compared=True, full_ROM_image_unchanged=True))
    return profiles


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    rom_path = ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/128.rom'
    rom = rom_path.read_bytes()
    assert len(rom) == 32768
    assert sha256(rom).hexdigest() == 'c1ff621d7910105d4ee45c31e9fd8fd0d79a545c78b66c69a562ee1ffbae8d72'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(r for r in manifest['entries'] if r['slot'] == 4)
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    rows = [r for g in flow if g['name'] == 'Station' for r in g['instructions']
            if 0x7CC6 <= r['address'] < 0x7CF8]
    assert len(rows) == 28
    _, _, banks = make_context()
    profiles = check_local_rom_keys(banks, rom, ((0x10, 0xAF), (0x00, 0x01)), rows, disk, entry)
    alternate_path = rom_path.with_name('plus2a.rom')
    alternate = alternate_path.read_bytes()
    assert len(alternate) == 65536
    alternate_sha256 = sha256(alternate).hexdigest()
    assert alternate_sha256 == 'ee8218fa43ecb672ed45370114294228213a82318c6d1b007ec86bee3293d1f2'
    alternate_profiles = check_local_rom_keys(
        banks, alternate[0x4000:0xC000], ((0x00, 0x79), (0x10, 0x00)), rows, disk, entry)
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(), original_local_instructions_checked=len(rows),
        ROM_path=rom_path.relative_to(ROOT).as_posix(), ROM_sha256=sha256(rom).hexdigest(),
        ROM_page_size=16384, ROM_probe_offsets=[1, 16385], profiles=profiles,
        alternate_ROM_pages=dict(path=alternate_path.relative_to(ROOT).as_posix(), sha256=alternate_sha256,
            physical_page_offsets=[0x4000, 0x8000], profiles=alternate_profiles,
            assigned_to_two_page_model_without_machine_boot=True),
        full_ROM_pages_used_without_probe_patch=True, cursor_and_memory_retained_between_two_calls=True,
        page_selection_is_prepared_fixture=True, native_game_page_selection_at_callback_proved=False,
        local_ROM_probe_profiles_stop_before_common_centering_tail=0x7D14,
        local_ROM_probe_profiles_full_map_drawing_executed=False,
        local_ROM_probe_profiles_IRQ_executed=False,
        ROM_instructions_executed=False, CPU_execution=True,
        intended_unknown_word_roles_proved=False, assembly_executed=False, native_execution=False)
    report['module_port_inventory'] = inspect_module_ports(flow, disk, manifest)
    report['boot_ROM_handoff'] = check_boot_handoff(flow, disk, manifest, banks, rom)
    report['contract_install_and_close'] = check_contract_close_path(flow, banks, rom)
    report['complete_contract_close'] = check_complete_contract_close(banks, rom)
    report['station_release_frame'] = check_complete_contract_close(banks, rom, release_frame=True)
    report['full_map_drawing_executed'] = True
    report['IRQ_executed'] = True
    report['IRQ_scope'] = 'только IM2 в HALT сценариев complete_contract_close и station_release_frame'
    (reports / 'ContractMapRomPagesVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, local_ROM_profiles=len(profiles),
        boot_handoff_cases=report['boot_ROM_handoff']['cases'],
        complete_close_cases=report['complete_contract_close']['cases'],
        complete_close_IM2_count=report['complete_contract_close']['real_IM2_count'],
        release_frames=report['station_release_frame']['cases'],
        release_frame_IM2_count=report['station_release_frame']['real_IM2_count']), ensure_ascii=False))


if __name__ == '__main__':
    check()
