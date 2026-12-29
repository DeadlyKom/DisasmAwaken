"""Открытие карты мышью после исходной загрузки и наблюдение реальных SP.

Документация: ../../../Docs/SecondaryPointOrder.md#достигнутый-вызов-карты-мышью
"""
from collections import Counter
from copy import deepcopy
import contextlib
from hashlib import sha256
import io
import json

from CheckAwakenBasicRun import BasicLoadMemory, BasicReadPorts
from CheckBootBankFileReads import check_intro_transition, watch_addresses
from CheckIntro import ROOT
from CheckMusic import Simulator
from CheckMapLine import points as line_points
from skoolkit.simutils import H, L, PC, SP


def observer_controls(basic, watched_banks):
    """Чтения и записи прежнего значения, отдельная память и проверка неверных верхних банков."""
    memory = BasicLoadMemory()
    memory.roms = (basic, basic)
    cpu = Simulator(memory)
    before = [bytes(bank) for bank in memory.banks]
    controls = []
    for bank in (0, 1, 2):
        memory.out7ffd(0x10 | bank)
        expected = Counter()
        with watch_addresses(cpu, watched_banks, watched_banks) as accesses:
            for operation, opcode in (('read', 0x7E), ('write', 0x77)):
                pc = basic.index(bytes((opcode,)))
                for address, target_bank in sorted(watched_banks.items()):
                    cpu.registers[PC] = pc
                    cpu.registers[H], cpu.registers[L] = address >> 8, address & 255
                    cpu.registers[0] = memory.memory[address >> 14][address & 0x3FFF]
                    cpu.run()
                    assert cpu.registers[PC] == pc + 1
                    if address < 0xC000 or bank == target_bank:
                        expected[operation, address, pc] += 1
        assert Counter(accesses) == expected
        assert [bytes(page) for page in memory.banks] == before
        controls.append(dict(upper_bank=bank, isolated_CPU_operations=2 * len(watched_banks),
                             observed_reads=sum(count for (operation, _, _), count in expected.items() if operation == 'read'),
                             observed_writes=sum(count for (operation, _, _), count in expected.items() if operation == 'write')))
    return dict(separate_memory=True, unchanged_value_writes_detected=True,
        wrong_upper_banks_excluded=True, all_RAM_preserved=True, profiles=controls)


def check(*, add_route_point=False, second_route_point=False, fill_route=False,
          layout_high_bits=0, observe_frame=None, observe_dotb_alias=False, publish=True):
    assert not second_route_point or add_route_point
    assert not fill_route or second_route_point
    assert layout_high_bits in (0, 0x40, 0x80, 0xC0)
    if layout_high_bits:
        assert not publish
    reports = ROOT / 'Tools/Disasm/Reports'
    basic_path = 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom'
    dos_path = 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'
    basic, dos = (ROOT / basic_path).read_bytes(), (ROOT / dos_path).read_bytes()
    assert sha256(basic).hexdigest() == '8d93c3342321e9d1e51d60afcd7d15f6a7afd978c231b43435a7c0757c60b9a3'
    assert sha256(dos).hexdigest() == 'e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13'
    symbols_bytes = (reports / 'Symbols.json').read_bytes()
    symbols = json.loads(symbols_bytes)
    tails = {symbols['MapMarkerSprites.' + name + '.Phase0'] + 16 * phase + byte
        for name in ('Selected', 'Secondary', 'ActiveAux', 'Cursor', 'Primary', 'Stored')
        for phase in range(8) for byte in (14, 15)}
    assert len(tails) == 96
    watched_banks = {address: 1 for address in tails}
    watched_banks.update({0x9970: 2, 0xD970: 2})
    controls = observer_controls(basic, watched_banks)
    active, stage, steps = False, 0, 0
    dotb_alias_dispatches = Counter()
    if observe_dotb_alias:
        from CheckStationFlightCycle import payload

        assert not publish
        map_data = payload(7)
        definitions = {row['address']: bytes.fromhex(row['hex'])
                       for group in json.loads((reports / 'ControlFlow.json').read_bytes()) if group['name'] == 'Map'
                       for row in group['instructions'] if 0xC546 <= row['address'] < 0xC600}
        assert definitions and all(code == map_data[pc - 0xC000:pc - 0xC000 + len(code)]
                                   for pc, code in definitions.items())
    entries, call_sites, frames, chain_decisions = [], [], [], []
    line_checks, active_line = [], None
    capacity_selections, capacity_additions = [], []
    capacity_limit_attempt = {}
    targets = {(5, 0x6D58): 'DrawMapPanelContents', (1, 0xC000): 'DrawMapScene'}
    targets.update({(5, symbols['Station.HandleSecondaryPointToggle.Action']): 'HandleSecondaryPointToggle',
                    (5, symbols['Station.ToggleSecondaryMapPoint.Entry']): 'ToggleSecondaryMapPoint',
                    (1, symbols['Map.RefreshSecondaryPointOrder.Entry']): 'RefreshSecondaryPointOrder',
                    (1, symbols['Map.DrawMapPointChain.Entry']): 'DrawMapPointChain',
                    (5, symbols['Station.SelectMapPointAndRefresh.Entry']): 'SelectMapPointAndRefresh',
                    (1, symbols['Map.RasterizeMapLine.Entry']): 'RasterizeMapLine'})

    def probe(cpu):
        for opcode, operation in enumerate(tuple(cpu.opcodes)):
            def execute(operation=operation):
                nonlocal steps, active_line
                chain_decision = None
                if active:
                    steps += 1
                    assert steps < 4000000, ('input_frame_limit', stage, cpu.registers[PC])
                    pc, sp = cpu.registers[PC], cpu.registers[SP]
                    bank = 5 if pc < 0x8000 else 2 if pc < 0xC000 else cpu.memory.o7ffd & 7
                    if observe_dotb_alias and bank == 1 and 0xC546 <= pc < 0xC600:
                        code = definitions[pc]
                        image = cpu.memory.banks[1]
                        current = bytes(image[pc - 0xC000:pc - 0xC000 + len(code)])
                        dotb_alias_dispatches[stage, pc, current.hex()] += 1
                    assert not 0x3D00 <= pc < 0x3E00, ('unexpected_DOS_entry', pc)
                    if (bank, pc) in targets:
                        entries.append(dict(stage=stage, name=targets[bank, pc], PC=pc, SP=sp,
                            return_address=cpu.memory[sp] + 256 * cpu.memory[sp + 1]))
                        if targets[bank, pc] == 'RasterizeMapLine':
                            entries[-1].update(Start=list(cpu.memory[0xDE2B:0xDE2D]),
                                Finish=list(cpu.memory[0xDE2D:0xDE2F]),
                                Mode=list(cpu.memory[0xDE3C:0xDE3E]), MaskOffset=cpu.memory[0xD306])
                            assert active_line is None
                            assert entries[-1]['Mode'] == [0xA9, 0x38] and entries[-1]['MaskOffset'] == 0x20
                            assert list(cpu.memory.banks[0][0x31AD:0x31B1]) == [11, 0, 21, 15]
                            assert [cpu.memory[address] for address in (0xEE00, 0xEF00, 0xF000, 0xF100)] == [0x40, 0x40, 12, 0x80]
                            # Расчёт ожидаемого XOR независимым координатным алгоритмом, снимки не меняют память игры.
                            before = bytes(cpu.memory.banks[5][:6912])
                            expected = bytearray(before)
                            pixels = line_points(tuple(entries[-1]['Start']), tuple(entries[-1]['Finish']))
                            for x, y in pixels:
                                screen_x, screen_y = x + 96, y + 16
                                assert 0 <= screen_x < 256 and 0 <= screen_y < 192
                                offset = ((screen_y & 0xC0) << 5) | ((screen_y & 7) << 8) | ((screen_y & 0x38) << 2) | (screen_x >> 3)
                                expected[offset] ^= 128 >> (screen_x & 7)
                            active_line = dict(stage=stage, SP=sp, return_address=entries[-1]['return_address'],
                                before=before, expected=bytes(expected), pixels=len(pixels),
                                entry_step=steps, ISR_entries=0)
                    if active_line is not None and (bank, pc) == (2, 0x9AEA):
                        active_line['ISR_entries'] += 1
                    if (bank, pc) == (5, 0x6D98):
                        call_sites.append(dict(stage=stage, SP=sp))
                    if (bank, pc) == (1, 0xC148):
                        assert bytes(cpu.memory[0xC146:pc]) == bytes.fromhex('cb7e')
                        assert bytes(cpu.memory[pc:pc + 3]) == bytes.fromhex('ccacd1')
                        assert 256 * cpu.registers[H] + cpu.registers[L] == 0x993D
                        chain_decision = dict(stage=stage, secondary_first_byte=cpu.memory[0x993D],
                                              Z=bool(cpu.registers[1] & 0x40))
                operation()
                if active_line is not None and cpu.registers[PC] == active_line['return_address'] and cpu.registers[SP] == active_line['SP'] + 2:
                    after = bytes(cpu.memory.banks[5][:6912])
                    assert after == active_line['expected'], 'reached route edge differs from independent pixel oracle'
                    assert after[6144:] == active_line['before'][6144:]
                    changed_bytes = sum(a != b for a, b in zip(active_line['before'][:6144], after[:6144]))
                    changed_bits = sum((a ^ b).bit_count() for a, b in zip(active_line['before'][:6144], after[:6144]))
                    assert changed_bits == active_line['pixels']
                    line_checks.append(dict(stage=active_line['stage'], CPU_steps=steps - active_line['entry_step'] + 1,
                        SP=active_line['SP'], returned_SP=cpu.registers[SP], return_address=cpu.registers[PC],
                        screen_origin=[96, 16], pixel_operations=active_line['pixels'], changed_bitmap_bytes=changed_bytes,
                        changed_bitmap_bits=changed_bits, compared_bitmap_bytes=6144, compared_attribute_bytes=768,
                        before_sha256=sha256(active_line['before']).hexdigest(), after_sha256=sha256(after).hexdigest(),
                        expected_sha256=sha256(active_line['expected']).hexdigest(), ISR_entries=active_line['ISR_entries'],
                        exact_full_screen_match=True, attributes_preserved=True))
                    active_line = None
                if chain_decision is not None:
                    chain_decision['next_PC'] = cpu.registers[PC]
                    chain_decisions.append(chain_decision)
            cpu.opcodes[opcode] = execute

    def stop_at_station(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context):
        nonlocal active, stage, steps
        assert not mark_context
        memory = cpu.memory
        geometry = list(memory[0xF12D:0xF131])
        assert geometry == [2, 19, 4, 2], ('actual_map_button_geometry', geometry)

        class MousePorts(BasicReadPorts):
            buttons = 255
            x, y = 16, 176

            def read_port(self, registers, port, offset=0):
                if registers[PC] >= 0x4000:
                    if port == 0xFADF:
                        return self.buttons
                    if port == 0xFBDF:
                        return self.x
                    if port == 0xFFDF:
                        return self.y
                return super().read_port(registers, port, offset)

        mouse = MousePorts(memory)
        for key, value in vars(ports).items():
            if key != 'memory':
                setattr(mouse, key, deepcopy(value))
        cpu.set_tracer(mouse)
        disk_reads_before = len(mouse.attempts)
        tail_values = bytes(memory.banks[1][address & 0x3FFF] for address in sorted(tails))
        if layout_high_bits:
            assert memory.banks[2][0x1970] == 0x22
            memory.banks[2][0x1970] |= layout_high_bits
        active = True
        segments = 22 if fill_route else 4 if second_route_point else 2 if add_route_point else 1
        buttons_by_stage = (255, 253, 255, 255, 255, 255) * segments
        for stage, buttons in enumerate(buttons_by_stage, 1):
            if add_route_point and stage == 7:
                assert list(memory[0xF1CD:0xF1D1]) == [16, 15, 5, 2]
                mouse.x, mouse.y = 74, 192
            if second_route_point and stage == 13:
                assert list(memory[0xF1AD:0xF1B1]) == [11, 0, 21, 15]
                mouse.x, mouse.y = 60, 236
            if second_route_point and stage == 19:
                assert list(memory[0x9844:0x9849]) != list(memory[0x993D:0x9942]), 'selection did not change'
                mouse.x, mouse.y = 74, 192
            if fill_route and stage >= 25:
                candidate, phase = divmod(stage - 25, 12)
                if phase == 0:
                    visible_index = (0, 2, 3, 4, 5, 7, 8, 9, 11)[candidate]
                    offset = 2 * visible_index
                    assert memory.banks[1][0x3701 + offset] != 0
                    x, y = memory.banks[1][0x3600 + offset:0x3602 + offset]
                    screen_x, screen_y = (96 + x) & 254, (16 + y) & 254
                    mouse.x, mouse.y = screen_x // 2, (-screen_y // 2) & 255
                    capacity_selections.append(dict(stage=stage, visible_index=visible_index,
                        local_coordinates=[x, y], pointer=[screen_x, screen_y], ports=[mouse.x, mouse.y]))
                if phase == 6:
                    mouse.x, mouse.y = 74, 192
                    if candidate == 8:
                        existing = [list(memory[0x993D + 5 * index:0x9942 + 5 * index]) for index in range(10)]
                        selected = list(memory[0x9844:0x9849])
                        assert selected[:4] not in [row[:4] for row in existing]
                        capacity_limit_attempt.update(selected_point=selected,
                            original_records_and_layout=list(memory[0x993D:0x9971]))
            mouse.buttons, steps = buttons, 0
            layout_before = memory[0x9970]
            with watch_addresses(cpu, watched_banks, watched_banks) as accesses:
                cpu.run(0x9A81, 0x9A81, interrupts=True)
            counted = Counter(accesses)
            tail_accesses = [(operation, address, pc) for operation, address, pc in accesses if address in tails]
            assert not tail_accesses, ('marker_tail_access', stage, tail_accesses[:8])
            assert bytes(memory.banks[1][address & 0x3FFF] for address in sorted(tails)) == tail_values
            assert cpu.registers[SP] == 0x5FFF and memory.o7ffd == 0x10
            expected_pointer = [(2 * mouse.x) & 255, (-2 * mouse.y) & 255]
            assert list(memory[0x6307:0x6309]) == expected_pointer
            if fill_route and stage >= 25 and (stage - 25) % 12 == 8:
                count = 3 + (stage - 25) // 12
                if count <= 10:
                    records = [bytes(memory[0x993D + 5 * index:0x9942 + 5 * index]) for index in range(count)]
                    assert memory[0x9970] == layout_high_bits | 0x20 | count
                    assert len({row[:4] for row in records}) == count
                    assert records[-1] == bytes(memory[0x9844:0x9849])
                    assert memory[0x996F] == 0x80
                    capacity_additions.append(dict(stage=stage, count=count, Layout=memory[0x9970],
                        records=[list(row) for row in records], terminator=memory[0x996F]))
                else:
                    assert count == 11 and stage == 129
                    assert list(memory[0x993D:0x9971]) == capacity_limit_attempt['original_records_and_layout']
                    assert any(row['name'] == 'ToggleSecondaryMapPoint' and row['stage'] == stage for row in entries)
                    capacity_limit_attempt.update(stage=stage, Layout=memory[0x9970],
                        ten_records_terminator_and_layout_unchanged=True, actual_toggle_handler_reached=True)
            frames.append(dict(stage=stage, buttons=buttons, instructions=steps,
                SP=cpu.registers[SP], page=memory.o7ffd,
                pointer=list(memory[0x6307:0x6309]),
                Layout_before=layout_before, Layout_after=memory[0x9970],
                selected_point=list(memory[0x9844:0x9849]),
                secondary_first_point=list(memory[0x993D:0x9942]),
                secondary_second_point=list(memory[0x9942:0x9947]),
                Layout_accesses=[dict(operation=operation, address=address, PC=pc, count=count)
                    for (operation, address, pc), count in sorted(counted.items())],
                marker_tail_accesses=len(tail_accesses), marker_tail_bytes_preserved=True,
                panel_calls=sum(row['name'] == 'DrawMapPanelContents' for row in entries),
                scene_calls=sum(row['name'] == 'DrawMapScene' for row in entries)))
            if observe_frame is not None:
                observe_frame(stage, cpu)
        active = False
        assert len(mouse.attempts) == disk_reads_before
        scenes = [row for row in entries if row['name'] == 'DrawMapScene']
        panels = [row for row in entries if row['name'] == 'DrawMapPanelContents']
        assert scenes and len(scenes) == len(call_sites), ('map_scene_not_reached', frames, entries)
        assert len(panels) == len(scenes)
        if not add_route_point:
            assert len(scenes) == 1
        else:
            assert any(row['name'] == 'ToggleSecondaryMapPoint' for row in entries), ('route_toggle_not_reached', entries)
        assert panels[0]['SP'] == 0x5FF9 and scenes[0]['SP'] == 0x5FF7
        assert panels[0]['stage'] == scenes[0]['stage'] == 4
        for scene, call in zip(scenes, call_sites):
            assert scene['stage'] == call['stage'] and scene['SP'] == call['SP'] - 2
            assert scene['return_address'] == 0x6D9B
        visible = []
        if second_route_point:
            # Чтение построенного игрой списка из физического банка карты, текущее окно уже возвращено к станции.
            map_bank = memory.banks[1]
            for offset in range(0, 256, 2):
                low, high = map_bank[0x3700 + offset:0x3702 + offset]
                if not high:
                    break
                source = 256 * high + low
                assert 0xF200 <= source < 0xF600 and not source & 1
                x, y = map_bank[0x3600 + offset:0x3602 + offset]
                assert x < memory[0x6304] and y < memory[0x6305]
                visible.append(dict(index=offset // 2, X=x, Y=y, sector_word_address=source))
            assert len(visible) == len({(row['X'], row['Y']) for row in visible}) == 29
        return dict(PC=cpu.registers[PC], SP=cpu.registers[SP], page=memory.o7ffd,
                    map_button_geometry=geometry, reached_visible_points=visible,
                    reached_viewport_size=list(memory[0x6304:0x6306]) if second_route_point else None,
                    visible_points_read_from_physical_bank=1 if second_route_point else None)

    with contextlib.redirect_stdout(io.StringIO()):
        underlying = check_intro_transition(basic, dos, 0, mark_context=False,
            cpu_probe=probe, flight_check=stop_at_station)
    assert chain_decisions[0] == dict(stage=4, secondary_first_byte=0xFF, Z=False, next_PC=0xC14B)
    if not add_route_point:
        assert len(chain_decisions) == 1
    else:
        assert chain_decisions[:2] == [dict(stage=4, secondary_first_byte=0xFF, Z=False, next_PC=0xC14B),
            dict(stage=9, secondary_first_byte=0x38, Z=True, next_PC=0xD1AC)]
        if not second_route_point:
            assert len(chain_decisions) == 2
        changed = frames[8]
        assert changed['selected_point'] == changed['secondary_first_point'] == [0x38, 0x4B, 0xF3, 0x4A, 0]
        assert changed['Layout_before'] == (layout_high_bits | 0x22)
        assert changed['Layout_after'] == (layout_high_bits | 0x21)
        assert changed['Layout_accesses'] == [
            dict(operation='read', address=0x9970, PC=0xCA2E, count=1),
            dict(operation='read', address=0x9970, PC=0xD1AC, count=1),
            dict(operation='write', address=0x9970, PC=0xCA34, count=1)]
        assert all(frame['Layout_after'] == (layout_high_bits | 0x21) for frame in frames[8:20])
        if second_route_point:
            assert frames[20]['Layout_before'] == (layout_high_bits | 0x21)
            assert frames[20]['Layout_after'] == (layout_high_bits | 0x22)
            assert frames[20]['secondary_first_point'] != frames[20]['secondary_second_point']
            assert frames[20]['secondary_second_point'] == frames[20]['selected_point']
            assert frames[20]['secondary_second_point'] == [0x38, 0x4B, 0xC3, 0x36, 0]
            assert all(frame['Layout_after'] == (layout_high_bits | 0x22) for frame in frames[20:32])
            assert any(row['name'] == 'SelectMapPointAndRefresh' for row in entries)
            lines = [row for row in entries if row['name'] == 'RasterizeMapLine']
            assert lines and lines[0]['stage'] == 21
            if not fill_route:
                assert len(lines) == 1
            assert lines[0]['Start'] == [76, 48] and lines[0]['Finish'] == [28, 28]
            assert lines[0]['Mode'] == [0xA9, 0x38] and lines[0]['MaskOffset'] == 0x20
            assert len(line_checks) == len(lines) and active_line is None
            if fill_route:
                assert [row['count'] for row in capacity_additions] == list(range(3, 11))
                assert frames[-1]['Layout_after'] == (layout_high_bits | 0x2A)
                assert capacity_limit_attempt['ten_records_terminator_and_layout_unchanged']
    result = dict(passed=True, producer_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckStationMapStackOrigin.py').read_bytes()).hexdigest(),
        loader_harness_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckBootBankFileReads.py').read_bytes()).hexdigest(),
        original_disk_sha256=sha256((ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest(),
        basic_rom=basic_path, basic_rom_sha256=sha256(basic).hexdigest(),
        trdos_rom=dos_path, trdos_rom_sha256=sha256(dos).hexdigest(),
        underlying_result_sha256=sha256(json.dumps(underlying, sort_keys=True).encode()).hexdigest(),
        baseline_station_frames=7, add_route_point_profile=add_route_point,
        second_route_point_profile=second_route_point,
        fill_route_profile=fill_route, capacity_selections=capacity_selections,
        capacity_additions=capacity_additions,
        capacity_limit_attempt=capacity_limit_attempt,
        input_frames=frames, observed_entries=entries,
        observed_scene_CALL_sites=call_sites, final_station=underlying['flight_transition'],
        secondary_chain_CALL_decisions=chain_decisions,
        observed_panel_SP=0x5FF9, observed_scene_SP=0x5FF7,
        observed_panel_scene_call_envelope=[0x5FDF, 0x5FF8],
        fixed_stack_summary_scope='first map opening call only, additional entries retain their own SP values',
        reached_line_pixel_verification=line_checks,
        line_oracle_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckMapLine.py').read_bytes()).hexdigest(),
        line_screen_snapshots_are_read_only_observations=True,
        envelope_uses_separate_conditional_symbolic_stack_contract=True,
        mouse_ports=dict(open_map=dict(X=16, Y=176, buttons=[255, 253, 255, 255, 255, 255]),
            route_toggle=dict(X=74, Y=192, buttons=[255, 253, 255, 255, 255, 255]) if add_route_point else None,
            second_selection=dict(X=60, Y=236) if second_route_point else None),
        symbols_sha256=sha256(symbols_bytes).hexdigest(),
        marker_tail_CPU_addresses=sorted(tails), physical_marker_tail_bank=1,
        Layout_CPU_addresses=[0x9970, 0xD970], physical_Layout_bank=2,
        physical_access_observer_controls=controls,
        observer_active_only_during_CPU_steps=True,
        direct_host_writes_to_bank_arrays_not_observed=True,
        all_marker_tail_readers_or_writers_proved=False,
        input_ports_only_changed=True, SP_or_callback_or_map_items_not_assigned_by_observer=True,
        trdos_calls_substituted=False, all_map_callers_or_IRQ_schedules_proved=False,
        CPU_execution=True, assembly_executed=False, native_execution=False)
    report_name = ('StationMapRouteCapacityVerification.json' if fill_route else
        'StationMapRouteEdgeVerification.json' if second_route_point else
        'StationMapRoutePointVerification.json' if add_route_point else 'StationMapStackOriginVerification.json')
    if publish:
        (reports / report_name).write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if observe_dotb_alias:
        assert dotb_alias_dispatches
        modified = json.loads((reports / 'ModifiedCode.json').read_bytes())
        changes = {}
        for _, pc, current in dotb_alias_dispatches:
            original = definitions[pc]
            actual = bytes.fromhex(current)
            if actual == original:
                continue
            assert actual[0] == original[0]
            for offset, (before, after) in enumerate(zip(original, actual, strict=True)):
                if before != after:
                    address = pc + offset
                    writers = [entry['writer'] for entry in modified if entry['region'] == 'Map'
                               and entry['target'] <= address < entry['target'] + entry['size']]
                    assert writers, (pc, address)
                    changes[address] = sorted(set(writers))
        result['dotb_alias_in_bank1'] = dict(start=0xC546, end_exclusive=0xC600,
            registry_writers_for_changed_operand_bytes=changes,
            instruction_dispatches=[dict(frame=stage, PC=pc, original=definitions[pc].hex(),
                                         executed=current, count=count)
                                    for (stage, pc, current), count in sorted(dotb_alias_dispatches.items())])
    print(json.dumps(dict(passed=True, entries=entries, final=result['final_station'])))
    return result


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--add-route-point', action='store_true')
    parser.add_argument('--second-route-point', action='store_true')
    parser.add_argument('--fill-route', action='store_true')
    parser.add_argument('--dotb-alias', action='store_true')
    args = parser.parse_args()
    result = check(add_route_point=args.add_route_point or args.second_route_point or args.fill_route,
                   second_route_point=args.second_route_point or args.fill_route, fill_route=args.fill_route,
                   observe_dotb_alias=args.dotb_alias, publish=not args.dotb_alias)
    if args.dotb_alias:
        report = dict(passed=result['passed'], original_disk_sha256=result['original_disk_sha256'],
                      input_frames=len(result['input_frames']), physical_bank=1,
                      **result['dotb_alias_in_bank1'], assembly_executed=False, native_execution=False)
        (ROOT / 'Tools/Disasm/Reports/MapDotBufferAliasExecution.json').write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
