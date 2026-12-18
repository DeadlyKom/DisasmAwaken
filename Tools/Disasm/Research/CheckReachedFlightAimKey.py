"""Клавиша A в достигнутом после ROM-загрузки полёте.

Документация: ../../../Docs/ActionPairedAimLines.md#удержание-a-после-достигнутого-вылета
"""
from collections import Counter
import argparse
from hashlib import sha256
import json
from pathlib import Path

import CheckMouseDepartureObjectGlyphs as parent
from CheckMusic import PC, SP, Simulator, get_registers
from skoolkit.simutils import D, E, xH, xL

ROOT = Path(__file__).resolve().parents[3]


class FlightModeExit(Exception):
    pass


def check(*, steer_negative_xy=False, on_mode_exit=None, observe_laser_reserve=False):
    original_ports = parent.BasicReadPorts
    original_transition = parent.check_intro_transition
    original_run_with_rom = parent.run_with_rom
    active = False
    key_reads, entries, capture_inputs = Counter(), Counter(), Counter()
    unknown11_events = Counter()
    panel_event_accesses = []
    player_status_writes, status_adjust_entries = [], []
    queue_offsets = Counter()
    queue_hole_events = Counter()
    queue_control_events = Counter()
    queue_control_summary = {}
    queue_holes = {0x8F00+14*node+field for node in range(18) for field in (1,2)}
    queue_before = queue_memory = None
    captures, gate_writes, consumer_results = [], [], []
    pending_capture = active_consumer = None
    frame = 0
    reserve_updates, reserve_draws = [], []
    key_values = {0xFDFE:0xFC, 0xBFFE:0xFB} if steer_negative_xy else {0xFDFE:0xFE}
    flow_bytes = (ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    noise_branches = {r['address']:r for g in json.loads(flow_bytes) if g['name']=='Action'
                      for r in g['instructions'] if r['operation'] in ('JP C,#6054','JP NC,#6054')}
    assert set(noise_branches) == {0xA88D,0xA895,0xA8A7,0xA91D,0xA95A}
    mode_exit = None

    class AimPorts(original_ports):
        def read_port(self, registers, port, offset=0):
            if active and registers[PC] == 0x6F34 and port & 255 == 0xFE:
                value = key_values.get(port, 0xFF)
                key_reads[port, value] += 1
                return value
            return super().read_port(registers, port, offset)

    def run_with_rom(*args, **kwargs):
        nonlocal active, queue_before, queue_memory
        result = original_run_with_rom(*args, **kwargs)
        cpu = args[0]
        if cpu.registers[PC] == 0xA85E and cpu.memory.o7ffd == 0x10:
            queue_memory = cpu.memory
            queue_before = bytes(queue_memory.banks[2][a-0x8000] for a in sorted(queue_holes))
            active = True
        return result

    def transition(*args, **kwargs):
        original_probe = kwargs['cpu_probe']

        def probe(cpu):
            original_probe(cpu)
            previous_memory_class = cpu.memory.__class__

            def record_field_event(memory, mode, address, value):
                if not getattr(memory,'_aim_observer_executing',False) or not isinstance(address,int):
                    return
                control = getattr(memory,'_aim_observer_control',False)
                if not active and not control:
                    return
                registers = memory._aim_observer_registers
                canonical = address
                if address >= 0xC000:
                    if memory.o7ffd & 7 != 2:
                        return
                    canonical -= 0x4000
                if 0x8F00 <= canonical < 0x8FFC:
                    if control:
                        queue_control_events[mode,registers[PC],address,canonical,value] += 1
                        return
                    queue_offsets[mode,(canonical-0x8F00)%14] += 1
                    if canonical in queue_holes:
                        queue_hole_events[frame,mode,registers[PC],canonical,value] += 1
                    return
                if canonical == 0x9BCD and mode == 'write':
                    ix = registers[8] << 8 | registers[9]
                    sp = registers[SP]
                    bank = memory.banks[2]
                    return_address = (bank[sp-0x8000] | bank[sp-0x8000+1] << 8
                                      if 0x8000 <= sp < 0xBFFF else None)
                    player_status_writes.append(dict(frame=frame,PC=registers[PC],
                        before=bank[0x1BCD],after=value,IX=ix,SP=sp,return_address=return_address))
                    return
                if canonical == 0xA78C:
                    ix = registers[8] << 8 | registers[9]
                    iy = registers[10] << 8 | registers[11]
                    old = memory.banks[2][0x278C]
                    panel_event_accesses.append(dict(sequence=len(panel_event_accesses),
                        frame=frame,mode=mode,PC=registers[PC],value=value,
                        value_before_operation=old,IX=ix,IY=iy,
                        first_gauge=memory.banks[2][0x2794]))
                    return
                if not 0xA111 <= canonical <= 0xA751 or (canonical-0xA111) % 64:
                    return
                base = canonical-0x11
                bank = memory.banks[2]
                unknown11_events[(frame, mode, canonical, registers[PC], value,
                    bank[base-0x8000+0x12], bank[base-0x8000+0x0A])] += 1

            class FieldMemory(previous_memory_class):
                def __getitem__(self, address):
                    value = super().__getitem__(address)
                    record_field_event(self, 'read', address, value)
                    return value

                def __setitem__(self, address, value):
                    record_field_event(self, 'write', address, value)
                    super().__setitem__(address, value)

            cpu.memory.__class__ = FieldMemory
            cpu.memory._aim_observer_registers = cpu.registers
            cpu.memory._aim_observer_executing = False
            control_memory = parent.BasicLoadMemory()
            control_memory.__class__ = FieldMemory
            control_memory._aim_observer_control = True
            control_memory[0x4000],control_memory[0x4001] = 0x7E,0x77
            control_cpu = Simulator(control_memory)
            control_memory._aim_observer_registers = control_cpu.registers
            for profile,page,upper in (('fixed',0,False),('alias',2,True),('wrong_bank',0,True)):
                control_memory.out7ffd(0x10|page)
                count_before = sum(queue_control_events.values())
                for index,canonical in enumerate(sorted(queue_holes)):
                    address = canonical+0x4000 if upper else canonical
                    value = (index*73+17)&255
                    control_memory[address] = value
                    control_cpu.registers[:] = get_registers(dict(PC=0x4000,HL=address),None,False)
                    control_memory._aim_observer_executing = True
                    try:
                        control_cpu.run()
                        control_cpu.run()
                    finally:
                        control_memory._aim_observer_executing = False
                    assert control_memory[address] == value
                observed = sum(queue_control_events.values())-count_before
                assert observed == (0 if profile=='wrong_bank' else 72)
                queue_control_summary[profile] = dict(executed_CPU_instructions=72,observed_accesses=observed)
            assert {key[3] for key in queue_control_events} == queue_holes
            assert all(pc==(0x4000 if mode=='read' else 0x4001)
                       for mode,pc,_,_,_ in queue_control_events)
            for opcode, operation in enumerate(tuple(cpu.opcodes)):
                def execute(operation=operation):
                    nonlocal frame, pending_capture, active_consumer
                    gate_event = noise_event = capture_event = None
                    if active and cpu.memory.o7ffd & 7 == 0:
                        pc = cpu.registers[PC]
                        if pc == 0xA85E:
                            frame += 1
                        if observe_laser_reserve and pc in (0x63C6, 0xA8C2, 0x6639):
                            memory, registers = cpu.memory, cpu.registers
                            value = memory.banks[2][0x28BC]
                            if pc == 0x6639:
                                if (registers[6] << 8 | registers[7]) == 0x5121:
                                    assert registers[0] == value
                                    reserve_draws.append(dict(frame=frame, value=value))
                            else:
                                required = value - 2 if pc == 0x63C6 else value + 1
                                assert registers[0] == required
                                reserve_updates.append(dict(frame=frame, PC=pc, before=value, after=required))
                        if pc == 0x638C:
                            ix = cpu.registers[8] << 8 | cpu.registers[9]
                            status_adjust_entries.append(dict(frame=frame,C=cpu.registers[3],
                                IX=ix,TemplateMode=cpu.memory[0x9B83],
                                old_status=cpu.memory[0x9BCD]))
                        if pc in (0x7317, 0x63B6, 0x63CF, 0xE366, 0x635B, 0x770D, 0x7753):
                            entries[pc] += 1
                        if pc == 0xE366:
                            record = cpu.registers[6] << 8 | cpu.registers[7]
                            assert pending_capture is None
                            captures.append(record)
                            capture_event = dict(frame=frame, record=record)
                        if pc == 0x635B:
                            memory = cpu.memory
                            record = memory[0x635C] | memory[0x635D] << 8
                            if record:
                                assert pending_capture == dict(frame=frame, record=record)
                                assert active_consumer is None
                                assert 0xA100 <= record < 0xA740 and record % 64 == 0
                                sp = cpu.registers[SP]
                                assert (memory[sp] | memory[(sp+1)&65535] << 8) == 0xA8EB
                                active_consumer = dict(frame=frame, record=record,
                                    entry_SP=sp, class_code=memory[record+0x12],
                                    component0=memory[record] | memory[record+1] << 8,
                                    old_LinkedIndex=memory[record+0x0B],
                                    old_LinkFlags=memory[record+0x0C],
                                    old_player_status=memory[0x9BCD],
                                    pool=bytes(memory[0xA100:0xA780]))
                        if pc == 0xA8EB and active_consumer is not None:
                            memory = cpu.memory
                            row = active_consumer
                            record = row['record']
                            expected_pool = bytearray(row.pop('pool'))
                            expected_pool[record-0xA100+0x0B] = 0x1A
                            expected_pool[record-0xA100+0x0C] = row['old_LinkFlags'] | 1
                            assert bytes(memory[0xA100:0xA780]) == expected_pool
                            assert cpu.registers[SP] == (row['entry_SP']+2)&65535
                            assert memory[0x635C] == memory[0x635D] == 0
                            assert (memory[0xECA9] | memory[0xECAA] << 8) == 0xEF3B
                            row.update(return_PC=pc, return_SP=cpu.registers[SP],
                                new_LinkedIndex=memory[record+0x0B],
                                new_LinkFlags=memory[record+0x0C],
                                new_player_status=memory[0x9BCD],
                                pool_preserved_except_two_link_fields=True,
                                PendingRecord_after=0, CursorA_after=0xEF3B)
                            consumer_results.append(row)
                            active_consumer = pending_capture = None
                        if pc == 0xE30F:
                            memory = cpu.memory
                            word = lambda address: memory[address] | memory[address+1] << 8
                            capture_inputs[(memory[0xE310],
                                cpu.registers[xH] << 8 | cpu.registers[xL],
                                cpu.registers[D] << 8 | cpu.registers[E],
                                word(0xE33A), word(0xE331),
                                memory[0x9B19], memory[0x9B1A])] += 1
                        if pc == 0x63CF:
                            assert cpu.registers[0] == 0
                            gate_event = dict(frame=frame, before=cpu.memory[0xE310])
                        if steer_negative_xy and pc in noise_branches:
                            raw = bytes.fromhex(noise_branches[pc]['hex'])
                            assert bytes(cpu.memory[pc:pc+len(raw)]) == raw
                            noise_event = dict(frame=frame, source_PC=pc,
                                operation=noise_branches[pc]['operation'], F=cpu.registers[1],
                                SP=cpu.registers[SP], page=cpu.memory.o7ffd,
                                threshold_6693=cpu.memory[0x6693], threshold_6682=cpu.memory[0x6682],
                                first_gauge=cpu.memory[0xA794], near_flag=cpu.memory[0xE507])
                    cpu.memory._aim_observer_executing = True
                    try:
                        operation()
                    finally:
                        cpu.memory._aim_observer_executing = False
                    if capture_event is not None:
                        memory = cpu.memory
                        assert (memory[0x635C] | memory[0x635D] << 8) == capture_event['record']
                        pending_capture = capture_event
                    if noise_event is not None and cpu.registers[PC] == 0x6054:
                        carry = bool(noise_event['F'] & 1)
                        assert carry == noise_event['operation'].startswith('JP C,')
                        assert cpu.registers[SP] == noise_event['SP']
                        noise_event.update(target_PC=0x6054,
                            branch_condition_confirmed=True, noise_body_executed=False)
                        if on_mode_exit is not None:
                            on_mode_exit(cpu, noise_event)
                        raise FlightModeExit(noise_event)
                    if gate_event is not None:
                        gate_event['after'] = cpu.memory[0xE310]
                        assert gate_event['before'] == 1 and gate_event['after'] == 0
                        gate_writes.append(gate_event)
                cpu.opcodes[opcode] = execute

        kwargs['cpu_probe'] = probe
        return original_transition(*args, **kwargs)

    try:
        parent.BasicReadPorts = AimPorts
        parent.run_with_rom = run_with_rom
        parent.check_intro_transition = transition
        try:
            result = parent.inspect(frames=256, watch_record_fields=True)
        except FlightModeExit as exit:
            assert steer_negative_xy
            mode_exit = exit.args[0]
            result = None
    finally:
        parent.BasicReadPorts = original_ports
        parent.run_with_rom = original_run_with_rom
        parent.check_intro_transition = original_transition
    assert active and key_reads[0xFDFE, key_values[0xFDFE]] > 0
    assert entries[0x7317] and entries[0x63B6]
    assert (mode_exit is not None or frame == 256) and len(gate_writes) == entries[0x63CF]
    assert result is None if mode_exit is not None else result['passed']
    assert pending_capture is active_consumer is None
    assert len(consumer_results) == len(captures)
    if result is not None:
        observed = Counter()
        for (_, mode, address, pc, value, _, _), count in unknown11_events.items():
            observed[mode, address, pc, value] += count
        expected = Counter({(r['mode'],r['address'],r['PC'],r['value']):r['count']
            for r in result['record_field_accesses'] if r['field']=='Unknown11'})
        assert observed == expected
    if steer_negative_xy:
        assert entries[0x770D] and entries[0x7753]
    queue_after = bytes(queue_memory.banks[2][a-0x8000] for a in sorted(queue_holes))
    assert queue_before is not None and queue_offsets['read',0] and queue_offsets['write',0]
    inputs = []
    for (gate, record, y, x, limit, aim_x, aim_y), count in sorted(capture_inputs.items()):
        signed8 = lambda value: value-256 if value & 128 else value
        absolute16 = lambda value: (-value)&65535 if value & 32768 else value
        distance_y = absolute16((y+signed8((0x2B-aim_y)&255))&65535)
        distance_x = absolute16((x+signed8((0x77-aim_x)&255))&65535)
        inputs.append(dict(Gate=gate, record=record, projected_Y=y, projected_X=x,
            Limit=limit, aim_X=aim_x, aim_Y=aim_y, count=count,
            Y_distance=distance_y, X_distance=distance_x,
            Y_within_limit=distance_y <= limit, X_within_limit=distance_x <= limit,
            both_with_open_Gate=gate == 0 and distance_y <= limit and distance_x <= limit))
    assert sum(r['count'] for r in inputs if r['both_with_open_Gate']) == len(captures)
    if observe_laser_reserve:
        assert not steer_negative_xy and mode_exit is None and frame == 256
        spends = [row['frame'] for row in reserve_updates if row['PC'] == 0x63C6]
        assert spends == [row['frame'] for row in gate_writes]
        recharges = sum(row['PC'] == 0xA8C2 for row in reserve_updates)
        assert recharges
        current = 46
        for update in reserve_updates:
            assert current == update['before'], update
            current = update['after']
            assert 0 <= current <= 46
        final_updates = {row['frame']: row['after'] for row in reserve_updates}
        assert len(reserve_draws) == len({row['frame'] for row in reserve_draws})
        actual_draws = {row['frame']: row['value'] for row in reserve_draws}
        assert actual_draws == final_updates
        return dict(passed=True, original_disk_sha256=sha256((ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest(),
                    completed_frames=frame, initial_reserve=46, final_reserve=current,
                    shots=len(spends), recharges=recharges, panel_draws=len(reserve_draws),
                    reserve_updates=reserve_updates, reserve_draws=reserve_draws,
                    reserve_address=0xA8BC, panel_target=0x5121, laser_key_port=0xFDFE,
                    gate_opened_on_every_spend=True, frame_draw_received_last_updated_value=True,
                    hardware_input_only=True, assembly_executed=False, native_execution=False)
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_producer_sha256=sha256(Path(parent.__file__).read_bytes()).hexdigest(),
        input_changed_only_after_reached_flight=True,
        held_key_port_values=[dict(port=p,value=v) for p,v in sorted(key_values.items())],
        steer_negative_xy=steer_negative_xy,
        original_disk_sha256=sha256((ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        visited_flight_frame_starts=frame,
        completed_256_frame_parent_verification=mode_exit is None,
        mode_exit=mode_exit,
        keyboard_PC=0x6F34, keyboard_reads=[dict(port=p, value=v, count=n)
            for (p,v),n in sorted(key_reads.items())],
        observed_entries=[dict(PC=p, count=n) for p,n in sorted(entries.items())],
        captured_bases=captures, gate_writes=gate_writes,
        capture_input_profiles=inputs,
        capture_consumer_intervals=consumer_results,
        Unknown11_actual_CPU_events=[dict(frame=f,mode=m,address=a,PC=p,value=v,
            class_before_operation=c,state_before_operation=s,count=n)
            for (f,m,a,p,v,c,s),n in sorted(unknown11_events.items())],
        Unknown11_observer_matches_parent_when_parent_completes=result is not None,
        panel_event_actual_CPU_accesses=panel_event_accesses,
        player_status_actual_CPU_writes=player_status_writes,
        player_status_AdjustMode_entries=status_adjust_entries,
        render_queue_byte_access_totals=[dict(mode=m,node_offset=o,count=n)
            for (m,o),n in sorted(queue_offsets.items())],
        render_queue_skipped_byte_events=[dict(frame=f,mode=m,PC=p,address=a,value=v,count=n)
            for (f,m,p,a,v),n in sorted(queue_hole_events.items())],
        render_queue_skipped_addresses=sorted(queue_holes),
        render_queue_skipped_before=queue_before.hex(),render_queue_skipped_after=queue_after.hex(),
        render_queue_skipped_bytes_unchanged=queue_before==queue_after,
        render_queue_observer_separate_CPU_controls=queue_control_summary,
        hardware_IRQ_PC_pushes_outside_CPU_opcodes_observed=False,
        initial_game_fields_or_registers_assigned=False,
        all_other_input_sequences_or_native_execution_proved=False,
        source_result=result, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    options = parser.add_mutually_exclusive_group()
    options.add_argument('--steer-negative-xy', action='store_true')
    options.add_argument('--laser-reserve', action='store_true')
    args = parser.parse_args()
    result = check(steer_negative_xy=args.steer_negative_xy, observe_laser_reserve=args.laser_reserve)
    if args.laser_reserve:
        filename = 'ReachedFlightLaserReserveVerification.json'
        summary = {key: result[key] for key in ('passed', 'completed_frames', 'shots', 'recharges', 'panel_draws')}
    else:
        filename = ('ReachedFlightAimNegativeXYVerification.json' if args.steer_negative_xy
                    else 'ReachedFlightAimKeyVerification.json')
        summary = dict(passed=True, entries=result['observed_entries'], captured_bases=result['captured_bases'])
    (ROOT/'Tools/Disasm/Reports'/filename).write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(summary))
