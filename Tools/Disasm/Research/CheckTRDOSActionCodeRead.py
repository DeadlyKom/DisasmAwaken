"""Подготовитель CODE и последующий читатель ACTION через исходную ROM TR-DOS.

Документация: ../../../Docs/ActionNewsOrdersAndJumpCost.md#чтение-action-после-подготовки-code
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckBasicIntroDiskRead import FileReadPorts, prepare_memory
from CheckActionTailRomCaseOperands import PAIRS
from CheckControlsLegacySectorRead import run_with_rom
from CheckMusic import PC, SP, IFF, Simulator
from InspectRenderHeaderAbsoluteAccesses import absolute_operand

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def inspect(*, from_game_prefix=False, through_context_restore=False):
    assert not through_context_restore or from_game_prefix
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 17)
    header = disk[17 * 16:18 * 16]
    assert header[8] == 0x43 and entry['parameter'] == 0x6000 and entry['length'] == 40960
    # Сверка игровых команд, задающих системный IY и нулевые параметры файлового запроса.
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    exit_code = {row['address']: row for group in flow if group['name'] == 'StationExit'
                 for row in group['instructions']}
    caller_setup = [exit_code[pc] for pc in (0x421E, 0x422D, 0x422E, 0x4231, 0x4233)]
    assert [row['operation'] for row in caller_setup] == [
        'LD IY,#5C3A', 'XOR A', 'LD (#5CF9),A', 'LD C,#0E', 'CALL #3D13']
    for row in caller_setup:
        start = entries[row['slot']]['offset'] + row['offset']
        raw = bytes.fromhex(row['hex'])
        assert disk[start:start + len(raw)] == raw
    skimmer_addresses = range(0x9C32, 0x9C41)
    render_header_addresses = (0x9B8D, 0x9B8E)
    render_header_tags = dict(zip(render_header_addresses, (0xA6, 0x59), strict=True))
    explicit_count = 0
    for region in flow:
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            operand = absolute_operand(raw)
            if operand is not None and operand[0] in ('read', 'write'):
                _, address, width = operand
                assert all((address + index) & 65535 not in skimmer_addresses for index in range(width))
                explicit_count += 1
    assert explicit_count == 4315
    basic_path = ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom'
    dos_path = ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'
    basic, dos = basic_path.read_bytes(), dos_path.read_bytes()
    assert sha256(dos).hexdigest() == 'e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13'
    assert dos[0x2923:0x2926] == bytes.fromhex('c32119')
    assert dos[0x198E] == 0x1A and dos[0x1943:0x1945] == bytes.fromhex('3680')
    assert dos[0x3FEC:0x3FEE] == bytes.fromhex('ED A2')
    profiles = []
    tagged_addresses = set(range(0xFF01, 0xFF08)) | {address for pair in PAIRS for address in pair}
    tags = {address: 0x80 + index for index, address in enumerate(sorted(tagged_addresses))}
    assert len(tags) == 29
    for cylinder in (0, 9):
        active = False
        events, visited, buffer_snapshots = [], set(), []
        visited_contexts = set()
        end_markers, reader_buffers, tail_writes = [], [], []
        prior_phase_tail_overwrites = []
        skimmer_overlay_events = []
        render_header_events = []
        header_inputs = []
        action_before_restore = None
        tail_loaded = False
        current_rom_sha256 = sha256(basic).hexdigest()

        class Memory(bytearray):
            def __getitem__(self, address):
                value = super().__getitem__(address)
                if active and isinstance(address, int) and 0x9C41 <= address < 0x9C88:
                    events.append(dict(kind='read', pc=cpu.registers[PC], address=address, value=value))
                if active and isinstance(address, int) and address in skimmer_addresses:
                    skimmer_overlay_events.append(dict(kind='read', pc=cpu.registers[PC], address=address, value=value))
                if active and isinstance(address, int) and address in render_header_addresses:
                    render_header_events.append(dict(kind='read', pc=cpu.registers[PC], address=address, value=value))
                return value

            def __setitem__(self, address, value):
                if active and tail_loaded and isinstance(address, int) and 0x5D25 <= address < 0x5E25:
                    tail_writes.append(dict(pc=cpu.registers[PC], address=address,
                        rom_sha256=current_rom_sha256,
                        old_value=super().__getitem__(address), value=value))
                if active and isinstance(address, int) and 0x9C41 <= address < 0x9C88:
                    events.append(dict(kind='write', pc=cpu.registers[PC], address=address, value=value))
                if active and isinstance(address, int) and address in skimmer_addresses:
                    skimmer_overlay_events.append(dict(kind='write', pc=cpu.registers[PC], address=address, value=value))
                if active and isinstance(address, int) and address in render_header_addresses:
                    render_header_events.append(dict(kind='write', pc=cpu.registers[PC], address=address,
                        previous_value=super().__getitem__(address), value=value, physical_sector=ports.attempts[-1]))
                if active and isinstance(address, int) and address in tags:
                    prior_phase_tail_overwrites.append(dict(pc=cpu.registers[PC], address=address,
                        previous_value=super().__getitem__(address), value=value))
                return super().__setitem__(address, value)

        # Подготовка системных переменных, заголовка либо исходного игрового префикса.
        memory = Memory(prepare_memory(basic))
        for address, tag in tags.items():
            memory[address] = tag
        for address, tag in render_header_tags.items():
            memory[address] = tag
        memory[0x5D06] = 9
        context = None
        if through_context_restore:
            # Подготовка сохранённого станционного блока, перестановка младших BCD-пар соответствует вылету.
            context_offset = entries[4]['offset'] + 0x383B
            context = bytearray(disk[context_offset:context_offset + 512])
            context[2], context[3] = context[3], context[2]
            memory[0x4000:0x4200] = context
        if from_game_prefix:
            prefix_offset = entries[4]['offset'] + 0x216C
            prefix = disk[prefix_offset:prefix_offset + 256]
            memory[0x4200:0x4300] = prefix
            for row in exit_code.values():
                raw = bytes.fromhex(row['hex'])
                assert bytes(memory[row['address']:row['address'] + len(raw)]) == raw
            assert bytes(memory[0x4248:0x4251]) == header[:9]
            start_pc, start_sp, stop_pc, initial_iy = 0x421E, 0x5FFE, 0x4236, 0x2468
            if through_context_restore:
                stop_pc = 0x6000
        else:
            memory[0x5CDD:0x5CED] = header
            memory[0x5CD6] = 0
            memory[0x5CF9] = 0
            memory[0x5FFA:0x5FFE] = bytes.fromhex('2329ff3f')
            start_pc, start_sp, stop_pc, initial_iy = 0x18AB, 0x5FFA, 0x3FFF, 0x5C3A
        cpu = Simulator(memory, {'PC': start_pc, 'SP': start_sp, 'IY': initial_iy,
                                 'HL': 0x1357, 'DE': 0x2468, 'BC': 0x36A5, 'AF': 0xA500})
        ports = FileReadPorts(cylinder)
        cpu.set_tracer(ports)
        original_run = cpu.run
        steps = 0

        def run(*args, **kwargs):
            nonlocal active, steps, tail_loaded, action_before_restore
            pc = cpu.registers[PC]
            assert cpu.registers[10] * 256 + cpu.registers[11] == (initial_iy if steps == 0 else 0x5C3A)
            visited.add(pc)
            visited_contexts.add((current_rom_sha256, pc))
            if pc == 0x4236:
                action_before_restore = bytes(memory[0x6000:])
            if pc == 0x18AB:
                header_inputs.append(dict(header_hex=bytes(memory[0x5CDD:0x5CED]).hex(),
                    mode=memory[0x5CD6], read_flag=memory[0x5CF9], IY=cpu.registers[10] * 256 + cpu.registers[11]))
            if pc == 0x2FE6:
                buffer_snapshots.append(bytes(memory[0x5D25:0x5E25]))
                tail_loaded = True
            if pc == 0x1943:
                end_markers.append(dict(address=cpu.registers[6] * 256 + cpu.registers[7],
                    E_LINE=int.from_bytes(memory[0x5C59:0x5C5B], 'little')))
            if pc == 0x1945:
                reader_buffers.append(bytes(memory[0x5D25:0x5E25]))
            active = True
            try:
                result = original_run(*args, **kwargs)
            finally:
                active = False
            assert cpu.registers[10] * 256 + cpu.registers[11] == 0x5C3A
            steps += 1
            return result

        cpu.run = run

        def set_rom(image):
            nonlocal current_rom_sha256
            memory[:16384] = image
            current_rom_sha256 = sha256(image).hexdigest()

        run_with_rom(cpu, basic, dos, set_rom, stop_pc, initial_dos=not from_game_prefix)
        expected = disk[entry['offset']:entry['offset'] + entry['allocated_length']]
        assert (action_before_restore if through_context_restore else bytes(memory[0x6000:])) == expected
        assert all(expected[address - 0x6000] == 0 == memory[address] for address in render_header_addresses)
        sector_number = (entry['offset'] + render_header_addresses[0] - 0x6000) // 256
        track, sector_index = divmod(sector_number, 16)
        render_header_sector = (track, sector_index + 1)
        assert render_header_events == [dict(kind='write', pc=0x3FEC, address=address, previous_value=tag,
                                            value=0, physical_sector=render_header_sector)
                                        for address, tag in render_header_tags.items()]
        initial_skimmer_bytes = expected[0x3C32:0x3C41]
        assert initial_skimmer_bytes == bytes.fromhex('C8 00 0A FF FF FE FF FE FF FE FE FE FE FE 80')
        expected_skimmer_events = [dict(kind='write', pc=0x3FEC, address=address, value=value)
                                   for address, value in zip(skimmer_addresses, initial_skimmer_bytes, strict=True)]
        if through_context_restore:
            offer_bytes = context[0x75:0x84]
            assert offer_bytes[4:12] == bytes(8)
            expected_skimmer_events.extend(dict(kind='write', pc=0x4240, address=address, value=value)
                                           for address, value in zip(skimmer_addresses, offer_bytes, strict=True))
            assert bytes(memory[0x9C32:0x9C41]) == offer_bytes
        assert skimmer_overlay_events == expected_skimmer_events
        # Успешная загрузка заменяет каждый контрольный байт прежней фазы настоящей командой INI.
        assert prior_phase_tail_overwrites == [
            dict(pc=0x3FEC, address=address, previous_value=tag, value=expected[address - 0x6000])
            for address, tag in tags.items()]
        assert all(memory[address] == expected[address - 0x6000] == 0 for address in tags)
        if through_context_restore:
            restored = bytearray(expected)
            restored[0x3BBD:0x3DBD] = context
            assert bytes(memory[0x6000:]) == restored
            assert bytes(memory[0x4000:0x4200]) == context
        first = entry['offset'] // 256
        sectors = [(index // 16, index % 16 + 1) for index in range(first, first + 161)]
        catalogue_sectors = [(0, 1), (0, 2), (0, 2)] if from_game_prefix else []
        assert ports.attempts == catalogue_sectors + sectors, ports.attempts
        next_sector = disk[entry['offset'] + entry['allocated_length']:
                           entry['offset'] + entry['allocated_length'] + 256]
        assert buffer_snapshots == [next_sector]
        # Завершающая запись 1943 ставит 80 перед E_LINE, в этой подготовке адрес лежит внутри буфера.
        assert end_markers == [dict(address=0x5D3B, E_LINE=0x5D3C)]
        end_marker_address = end_markers[0]['address']
        final_buffer = bytearray(next_sector)
        final_buffer[end_marker_address - 0x5D25] = 0x80
        assert reader_buffers == [final_buffer]
        # Восстановление конечного буфера по всем реальным записям после дополнительного чтения.
        replay = bytearray(next_sector)
        for write in tail_writes:
            index = write['address'] - 0x5D25
            assert replay[index] == write['old_value']
            replay[index] = write['value']
        assert bytes(memory[0x5D25:0x5E25]) == replay
        assert tail_writes[0] == dict(pc=0x1943, address=0x5D3B,
            rom_sha256=sha256(dos).hexdigest(),
            old_value=next_sector[0x16], value=0x80)
        if not from_game_prefix:
            assert len(tail_writes) == 1
        else:
            assert basic[0x19F7:0x19F9] == bytes.fromhex('edb0')
            assert len(tail_writes) == 27
            assert [(row['pc'], row['address'], row['value'], row['rom_sha256']) for row in tail_writes[1:]] == [
                (0x19F7, address, 0, sha256(basic).hexdigest()) for address in range(0x5D25, 0x5D3F)]
        assert cpu.registers[PC] == stop_pc and cpu.registers[SP] == (0x6000 if through_context_restore else 0x5FFE)
        assert header_inputs == [dict(header_hex=header.hex(), mode=0, read_flag=0, IY=0x5C3A)]
        if from_game_prefix:
            assert {0x421E, 0x4233, 0x3D13, 0x283C, 0x2866, 0x290F, 0x1CB3, 0x18A4} <= visited
        assert {0x18AB, 0x2923, 0x1921, 0x195C, 0x1E3D, 0x3FEC, 0x1945} <= visited
        assert len(events) == (142 if through_context_restore else 71)
        assert all(event['kind'] == 'write' and event['pc'] == 0x3FEC for event in events[:71])
        assert [event['address'] for event in events[:71]] == list(range(0x9C41, 0x9C88))
        if through_context_restore:
            assert events[71:] == [dict(kind='write', pc=0x4240, address=0x9C41 + index, value=value)
                                   for index, value in enumerate(context[0x84:0xCB])]
            assert {0x4236, 0x4240, 0x4242, 0x4245} <= visited
            assert cpu.registers[IFF] == 0
        # Проверка наблюдателя реальными ROM-командами для каждого адреса, включая запись прежнего значения.
        main_event_count = len(events)
        saved_registers, saved_memory = cpu.registers.copy(), bytes(memory)
        set_rom(dos)
        for address in range(0x9C41, 0x9C88):
            old_value = memory[address]
            cpu.registers[PC] = 0x198E
            cpu.registers[4:6] = [address >> 8, address & 255]
            count = len(events)
            active = True
            original_run()
            active = False
            assert events[count:] == [dict(kind='read', pc=0x198E, address=address, value=old_value)]
            assert cpu.registers[0] == old_value
            memory[address] = 0x80
            cpu.registers[PC] = 0x1943
            cpu.registers[6:8] = [address >> 8, address & 255]
            count = len(events)
            active = True
            original_run()
            active = False
            assert events[count:] == [dict(kind='write', pc=0x1943, address=address, value=0x80)]
            memory[address] = old_value
        del events[main_event_count:]
        cpu.registers[:] = saved_registers
        set_rom(saved_memory[:16384])
        assert bytes(memory) == saved_memory
        profiles.append(dict(initial_cylinder=cylinder, instruction_steps=steps,
            final_PC=cpu.registers[PC], final_SP=cpu.registers[SP], final_IFF=cpu.registers[IFF],
            IY_at_all_post_instruction_boundaries=0x5C3A,
            original_LD_IY_executed=from_game_prefix, CODE_preparation_inputs=header_inputs,
            initial_IY=initial_iy, start_PC=start_pc, catalogue_sectors=catalogue_sectors,
            data_sectors=ports.attempts, ACTION_destination_sectors=160,
            extra_sector_read_to_buffer_5D25=True,
            extra_sector_sha256=sha256(next_sector).hexdigest(),
            final_BASIC_end_marker_address=end_marker_address,
            E_LINE_at_reader_end=end_markers[0]['E_LINE'],
            E_LINE_after_outer_return=int.from_bytes(memory[0x5C59:0x5C5B], 'little'),
            actual_buffer_writes_after_extra_read=tail_writes,
            observer_controls=dict(addresses=71, CPU_reads=71, CPU_same_value_writes=71,
                control_registers_and_RAM_restored=True, controls_excluded_from_main_trace=True),
            original_NEWS_ORDER_events=events[:71], context_restore_NEWS_ORDER_events=events[71:],
            prior_phase_tail_overwrites=prior_phase_tail_overwrites,
            skimmer_initial_bytes_and_offer_overlay=skimmer_overlay_events,
            render_header_initialization=dict(bank=2, field_file_offsets=[address - 0x6000 for address in render_header_addresses],
                                              events=render_header_events),
            restored_context_sha256=sha256(context).hexdigest() if context is not None else None,
            original_ACTION_verified_before_context_restore=through_context_restore,
            visited_instruction_addresses=sorted(visited), loaded_ACTION_sha256=sha256(expected).hexdigest()))
        profiles[-1]['visited_instruction_contexts'] = [dict(rom_sha256=rom, pc=pc)
                                                       for rom, pc in sorted(visited_contexts)]
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_source_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
                              for name in ('CheckBasicIntroDiskRead.py', 'CheckControlsLegacySectorRead.py')},
        basic_rom_sha256=sha256(basic).hexdigest(), dos_rom_sha256=sha256(dos).hexdigest(),
        original_CODE_header_hex=header.hex(), profiles=profiles,
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        no_registered_absolute_memory_operands_to_skimmer_overlay=dict(
            target_start=0x9C32, target_end_exclusive=0x9C41, absolute_memory_operations=explicit_count),
        original_StationExit_parameter_setup=caller_setup,
        StationExit_parameter_setup_checked_statically=True,
        StationExit_parameter_setup_executed=from_game_prefix,
        original_header_preparation_and_sector_reader_executed=True,
        descriptor_mode_0_and_direct_read_flag_5CF9_0_prepared=not from_game_prefix,
        drive_format_byte_5D06_prepared=9,
        synthetic_outer_return_3FFF_and_actual_prefix_return_2923_prepared=not from_game_prefix,
        catalogue_search_and_C0E_dispatch_prologue_executed=from_game_prefix,
        game_filename_copy_executed=from_game_prefix,
        prefound_header_prepared=not from_game_prefix,
        game_context_restoration_executed=through_context_restore,
        restored_context_prepared_from_original_station_with_BCD_swap=through_context_restore,
        ACTION_entry_instruction_executed=False, disk_errors_or_all_paths_proved=False,
        CPU_execution=True, IRQ_executed=False, assembly_executed=False, native_execution=False)
    name = ('TRDOSActionContextRestoreVerification.json' if through_context_restore else
            'TRDOSActionFileRequestVerification.json' if from_game_prefix else 'TRDOSActionCodeReadVerification.json')
    (REPORTS / name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('ACTION CODE: 160 секторов в назначение и один в буфер, IY сохранён,',
          'NEWS/ORDER заменены контекстом без чтений.' if through_context_restore else
          'NEWS/ORDER только записаны INI.', 'Два профиля.')
    return result


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--from-game-prefix', action='store_true',
                        help='начать с игрового запроса имени и исполнить поиск каталога')
    parser.add_argument('--through-context-restore', action='store_true',
                        help='продолжить игровой запрос восстановлением 512 байтов до входа ACTION')
    args = parser.parse_args()
    inspect(from_game_prefix=args.from_game_prefix or args.through_context_restore,
            through_context_restore=args.through_context_restore)
