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
from skoolkit.simutils import A, C, D, E, F, H, L, IXh, IXl, IYh, IYl, xH, xL

ROOT = Path(__file__).resolve().parents[3]


class FlightModeExit(Exception):
    pass


def check(*, steer_negative_xy=False, on_mode_exit=None, observe_laser_reserve=False, antimissile=False,
          observe_object_reserve=False):
    assert not antimissile or steer_negative_xy
    flight_frames = 110 if antimissile else 256
    original_ports = parent.BasicReadPorts
    original_transition = parent.check_intro_transition
    original_run_with_rom = parent.run_with_rom
    active = False
    key_reads, entries, capture_inputs = Counter(), Counter(), Counter()
    unknown11_events = Counter()
    panel_event_accesses = []
    player_open_fields = (0xA78D, 0xA78E, 0xA791, 0xA793)
    player_panel_fields = {*player_open_fields, 0xA786, 0xA792}
    player_panel_accesses, player_panel_controls = Counter(), Counter()
    player_panel_before = None
    news_order = range(0x9C41, 0x9C88)
    news_order_accesses, news_order_controls = Counter(), Counter()
    news_order_before = None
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
    missile_origin_events = []
    antimissile_events, antimissile_reads = [], []
    defensive_key_accepted = False
    missile_record_writes = []
    object_reserve_events, object_reserve_controls = [], Counter()
    reserve_offsets = {0x13: 'EffectReserve', 0x22: 'ReserveCeiling'}
    reserve_bases = (0xA100, 0xA180, 0xA1C0)
    reserve_fields = {base + offset: (base, field) for base in reserve_bases
                      for offset, field in reserve_offsets.items()} if observe_object_reserve else {}
    missile_record_fields = {base + offset: (base, field)
                             for base in (0xA180, 0xA1C0)
                             for offset, field in ((0x0A, 'StateCode'), (0x0B, 'LinkedIndex'),
                                 (0x0C, 'LinkFlags'), (0x11, 'Unknown11'), (0x12, 'ClassCode'),
                                 (0x14, 'MissileDelay'), (0x17, 'PhaseMoveTimer'),
                                 (0x18, 'ReuseByte'), (0x19, 'TimedResumeCode'))}
    missile_record_fields[0xA10D] = (0xA100, 'Phase0OrLink')
    missile_history_PCs = (0x7906, 0xF76F, 0xF45E, 0xF462, 0xF46E, 0xF47D, 0x62BB, 0x62C4,
                           0x62C7, 0xF3A5, 0xF3BD, 0xF3C1, 0xF3CC, 0x6113, 0x6127)
    key_values = {0xFDFE:0xFC, 0xBFFE:0xFB} if steer_negative_xy else {0xFDFE:0xFE}
    flow_bytes = (ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    action_code = next(group['instructions'] for group in json.loads(flow_bytes) if group['name'] == 'Action')
    noise_branches = {r['address']:r for r in action_code if r['operation'] in ('JP C,#6054','JP NC,#6054')}
    assert set(noise_branches) == {0xA88D,0xA895,0xA8A7,0xA91D,0xA95A}
    missile_addresses = (0xF212, 0xF3E3, 0xF3E4, 0xF222, 0xF23C, 0xF249,
                         0xF24F, 0xF255, 0x6124, 0x6144, 0xF630)
    missile_sites = {r['address']: r for r in action_code if r['address'] in missile_addresses}
    defense_addresses = (0x722E, 0x7277, 0x727B, 0xF792, 0xF799, 0xF79B, 0xF7A3,
                         0xF7AB, 0xF7B5, 0xF7B8, 0xF7BC, 0xF394, 0xF7BF)
    defense_sites = {r['address']: r for r in action_code if r['address'] in defense_addresses} if antimissile else {}
    if steer_negative_xy:
        disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
        manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
        assert sha256(disk).hexdigest() == manifest['sha256'] and len(missile_sites) == len(missile_addresses)
        assert not antimissile or len(defense_sites) == len(defense_addresses)
        slots = {r['slot']: r['offset'] for r in manifest['entries']}
        for site in (*missile_sites.values(), *defense_sites.values(),
                     *(r for r in action_code if r['address'] in missile_history_PCs)):
            raw = bytes.fromhex(site['hex'])
            offset = slots[site['slot']] + site['offset']
            assert disk[offset:offset + len(raw)] == raw
    mode_exit = None

    class AimPorts(original_ports):
        def read_port(self, registers, port, offset=0):
            if active and registers[PC] == 0x6F34 and port & 255 == 0xFE:
                value = key_values.get(port, 0xFF)
                if antimissile and not defensive_key_accepted and port == 0xFBFE:
                    memory = self.memory
                    if (memory[0xA1C1] != 0x80 and memory[0xA1D2] == 0x11 and memory[0xA1CF] == 0x1A
                            and memory[0xA85F] == 0):
                        value &= 0xFE
                        antimissile_reads.append(frame)
                key_reads[port, value] += 1
                return value
            return super().read_port(registers, port, offset)

    def run_with_rom(*args, **kwargs):
        nonlocal active, queue_before, queue_memory, player_panel_before, news_order_before
        result = original_run_with_rom(*args, **kwargs)
        cpu = args[0]
        if cpu.registers[PC] == 0xA85E and cpu.memory.o7ffd == 0x10:
            queue_memory = cpu.memory
            queue_before = bytes(queue_memory.banks[2][a-0x8000] for a in sorted(queue_holes))
            player_panel_before = bytes(queue_memory.banks[2][a - 0x8000] for a in player_open_fields)
            news_order_before = bytes(queue_memory.banks[2][news_order.start - 0x8000:news_order.stop - 0x8000])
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
                if canonical in reserve_fields:
                    base, field = reserve_fields[canonical]
                    if control:
                        object_reserve_controls[mode, registers[PC], address, canonical] += 1
                    else:
                        bank = memory.banks[2]
                        offset = base - 0x8000
                        object_reserve_events.append(dict(frame=frame, address=canonical, actual_address=address,
                            record=base, field=field, operation=mode, PC=registers[PC], page=memory.o7ffd,
                            class_code=bank[offset + 0x12], state_code=bank[offset + 0x0A],
                            link_flags=bank[offset + 0x0C], ceiling=bank[offset + 0x22],
                            before=bank[canonical - 0x8000], value=value))
                    return
                if canonical in player_panel_fields:
                    if control:
                        player_panel_controls[mode, registers[PC], address, canonical] += 1
                    else:
                        player_panel_accesses[frame, mode, registers[PC], address, canonical, value] += 1
                    return
                if canonical in news_order:
                    if control:
                        news_order_controls[mode, registers[PC], address, canonical] += 1
                    else:
                        news_order_accesses[frame, mode, registers[PC], address, canonical] += 1
                    return
                if 0x8F00 <= canonical < 0x8FFC:
                    if control:
                        queue_control_events[mode,registers[PC],address,canonical,value] += 1
                        return
                    queue_offsets[mode,(canonical-0x8F00)%14] += 1
                    if canonical in queue_holes:
                        queue_hole_events[frame,mode,registers[PC],canonical,value] += 1
                    return
                if steer_negative_xy and not control and mode == 'write' and canonical in missile_record_fields:
                    base, field = missile_record_fields[canonical]
                    event = dict(frame=frame, PC=registers[PC], page=memory.o7ffd,
                        record=base, field=field, before=memory.banks[2][canonical - 0x8000], after=value,
                        IX=registers[IXh] << 8 | registers[IXl], IY=registers[IYh] << 8 | registers[IYl])
                    if event['PC'] == 0xF47D and canonical == 0xA18B and event['IX'] == 0xA100:
                        event['parent_Phase0OrLink'] = memory.banks[2][0x210D]
                    missile_record_writes.append(event)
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
                for index,canonical in enumerate(sorted(queue_holes | player_panel_fields | set(news_order) | reserve_fields.keys())):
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
            assert player_panel_controls == Counter(
                (mode, pc, address + offset, address)
                for address in player_panel_fields for offset in (0, 0x4000)
                for mode, pc in (('read', 0x4000), ('write', 0x4001)))
            assert object_reserve_controls == Counter(
                (mode, pc, address + offset, address)
                for address in reserve_fields for offset in (0, 0x4000)
                for mode, pc in (('read', 0x4000), ('write', 0x4001)))
            assert news_order_controls == Counter(
                (mode, pc, address + offset, address)
                for address in news_order for offset in (0, 0x4000)
                for mode, pc in (('read', 0x4000), ('write', 0x4001)))
            for opcode, operation in enumerate(tuple(cpu.opcodes)):
                def execute(operation=operation):
                    nonlocal frame, pending_capture, active_consumer, defensive_key_accepted
                    gate_event = noise_event = capture_event = missile_event = defense_event = None
                    if active and cpu.memory.o7ffd & 7 == 0:
                        pc = cpu.registers[PC]
                        if pc == 0xA85E:
                            frame += 1
                        if pc in defense_sites:
                            memory, registers = cpu.memory, cpu.registers
                            ix = registers[IXh] << 8 | registers[IXl]
                            if pc == 0x722E:
                                assert memory[0xA85F] == 0 and antimissile_reads
                                defensive_key_accepted = True
                            if ix == 0xA1C0 or pc == 0x722E:
                                raw = bytes.fromhex(defense_sites[pc]['hex'])
                                assert bytes(memory[pc:pc + len(raw)]) == raw
                                defense_event = dict(frame=frame, PC=pc, IX=ix, delay=memory[0xA85F],
                                    rocket_flags=memory[0xA1CC], rocket_target=memory[0xA1CF],
                                    rocket_link=memory[0xA1CB], rocket_reserve=memory[0xA1D3],
                                    rocket_component_high=memory[0xA1C1], A=registers[A], C=registers[C],
                                    other_link_limit=memory[0xF798], equipment=list(memory[0x9C1A:0x9C1C]))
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
                        if steer_negative_xy and pc in missile_sites:
                            memory, registers = cpu.memory, cpu.registers
                            raw = bytes.fromhex(missile_sites[pc]['hex'])
                            assert bytes(memory[pc:pc + len(raw)]) == raw
                            ix = registers[IXh] << 8 | registers[IXl]
                            iy = registers[IYh] << 8 | registers[IYl]
                            sp = registers[SP]
                            missile_event = dict(frame=frame, PC=pc, IX=ix, IY=iy,
                                A=registers[A], HL=registers[H] << 8 | registers[L],
                                caller_word=memory[sp] | memory[(sp + 1) & 0xFFFF] << 8,
                                class_code=memory[(ix + 0x12) & 0xFFFF],
                                state_code=memory[(ix + 0x0A) & 0xFFFF],
                                value11=memory[(ix + 0x11) & 0xFFFF],
                                link=memory[(ix + 0x0B) & 0xFFFF],
                                missile_delay=memory[(ix + 0x14) & 0xFFFF])
                            if pc == 0xF3E3:
                                missile_event['Stream0'] = bytes(memory[0xEBDE:0xEBE1]).hex()
                            if pc == 0x6144 and registers[F] & 1:
                                missile_event['child'] = dict(ClassCode=memory[iy + 0x12],
                                    StateCode=memory[iy + 0x0A], source_index=memory[iy + 0x0D],
                                    target_index=memory[iy + 0x0F], value11=memory[iy + 0x11])
                    cpu.memory._aim_observer_executing = True
                    try:
                        operation()
                    finally:
                        cpu.memory._aim_observer_executing = False
                    if defense_event is not None:
                        defense_event.update(next_PC=cpu.registers[PC], F_after=cpu.registers[F],
                                             A_after=cpu.registers[A], flags_after=cpu.memory[0xA1CC],
                                             component_high_after=cpu.memory[0xA1C1])
                        antimissile_events.append(defense_event)
                    if missile_event is not None:
                        missile_event.update(next_PC=cpu.registers[PC], F_after=cpu.registers[F])
                        if missile_event['PC'] == 0x6124:
                            missile_event['new_child_value11'] = cpu.memory[(missile_event['IY'] + 0x11) & 0xFFFF]
                        if missile_event['PC'] == 0xF249:
                            missile_event['new_missile_delay'] = cpu.memory[(missile_event['IX'] + 0x14) & 0xFFFF]
                        missile_origin_events.append(missile_event)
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
            result = parent.inspect(frames=flight_frames, watch_record_fields=True)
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
    assert (mode_exit is not None or frame == flight_frames) and len(gate_writes) == entries[0x63CF]
    assert result is None if mode_exit is not None else result['passed']
    assert pending_capture is active_consumer is None
    player_panel_after = bytes(queue_memory.banks[2][a - 0x8000] for a in player_open_fields)
    news_order_after = bytes(queue_memory.banks[2][news_order.start - 0x8000:news_order.stop - 0x8000])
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
        assert news_order_before == news_order_after and not news_order_accesses
        if antimissile:
            assert mode_exit is None and frame == 110 and antimissile_reads == [95, 95]
            assert [event['PC'] for event in antimissile_events] == [0x722E, 0x7277, 0x727B,
                0xF792, 0xF799, 0xF7B5, 0xF7B8, 0xF7BC, 0xF394, 0xF7BF]
            _, request, mode, _, branch, _, subtraction, _, release, clear = antimissile_events
            assert (request['frame'], request['rocket_flags'], request['flags_after']) == (95, 0, 1)
            assert (mode['frame'], mode['rocket_flags'], mode['flags_after'], mode['rocket_target'], mode['rocket_link']) == (
                    95, 1, 9, 0x1A, 0)
            assert (branch['equipment'], branch['C'], branch['other_link_limit'], branch['next_PC']) == (
                    [255, 255], 0x17, 0x17, 0xF7B5)
            assert (subtraction['A'], subtraction['A_after'], subtraction['F_after'] & 1) == (0x0A, 0xF3, 1)
            assert release['frame'] == 96 and release['component_high_after'] == 0x80
            assert clear['flags_after'] == 0
            assert not any(row['PC'] == 0xF630 and row['IX'] == 0xA1C0 for row in missile_origin_events)
            baseline_bytes = (ROOT / 'Tools/Disasm/Reports/ReachedFlightAimNegativeXYVerification.json').read_bytes()
            baseline = json.loads(baseline_bytes)
            assert baseline['passed'] and baseline['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
            assert (baseline['mode_exit']['source_PC'], baseline['mode_exit']['frame']) == (0xA95A, 106)
            before_activation = [row for row in missile_origin_events if row['frame'] <= 95]
            assert before_activation == [row for row in baseline['missile_origin_events'] if row['frame'] <= 95]
        if not antimissile and mode_exit is not None and (mode_exit['source_PC'], mode_exit['frame']) == (0xA95A, 106):
            assert player_panel_before == player_panel_after == bytes(4)
            assert player_panel_accesses == {
                (106, 'read', 0xEA29, 0xA792, 0xA792, 0xFF): 1,
                (106, 'read', 0xEA37, 0xA786, 0xA786, 0): 1,
                (106, 'read', 0xEA6F, 0xA792, 0xA792, 0xFF): 1,
            }
            launch = [row for row in missile_origin_events if row['frame'] == 95]
            assert [row['PC'] for row in launch] == [0xF3E3, 0xF3E4, 0xF222, 0xF23C, 0xF255, 0x6124, 0x6144, 0xF249]
            random_return, comparison, window, call, creator, write, child_return, cooldown = launch
            assert random_return['HL'] == comparison['HL'] == window['HL'] == call['HL'] == 0xEFF0
            assert random_return['Stream0'].startswith('f0ef') and comparison['F_after'] & 1 == 0
            assert (comparison['IX'], comparison['class_code'], comparison['state_code'],
                    comparison['value11'], comparison['link'], comparison['missile_delay']) == (
                    0xA180, 3, 0x10, 0x46, 0x1A, 0)
            assert creator['caller_word'] == child_return['next_PC'] == 0xF23F
            assert write['IY'] == child_return['IY'] == 0xA1C0 and write['new_child_value11'] == 0
            assert child_return['child'] == dict(ClassCode=0x11, StateCode=8, source_index=2,
                                                  target_index=0x1A, value11=0)
            assert (cooldown['HL'], cooldown['missile_delay'], cooldown['A'], cooldown['new_missile_delay']) == (
                    0xF283, 0, 0x1E, 0x1E)
            impact, = [row for row in missile_origin_events if row['PC'] == 0xF630]
            assert (impact['frame'], impact['IX'], impact['IY'], impact['value11']) == (106, 0xA1C0, 0xA780, 0)
            shooter = [row for row in missile_record_writes if row['record'] == 0xA180]

            def writes(rows, field):
                return [(row['frame'], row['PC'], row['before'], row['after']) for row in rows
                        if row['field'] == field]

            first_capture = consumer_results[0]
            assert (first_capture['frame'], first_capture['record'], first_capture['new_LinkedIndex'],
                    first_capture['new_LinkFlags']) == (38, 0xA100, 0x1A, 1)
            parent_record = [row for row in missile_record_writes if row['record'] == 0xA100 and row['frame'] <= 60]
            assert writes(parent_record, 'Phase0OrLink') == [(8, 0x7906, 0, 0),
                                                             (39, 0xF76F, 0, 0x1A), (43, 0xF76F, 0x1A, 0x1A)]
            assert writes(shooter, 'ClassCode') == [(60, 0xF46E, 0, 3)]
            assert writes(shooter, 'LinkedIndex') == [(60, 0xF47D, 0, 0x1A)]
            inherited, = [row for row in shooter if row['field'] == 'LinkedIndex']
            assert inherited['parent_Phase0OrLink'] == inherited['after']
            assert writes(shooter, 'Unknown11') == [(60, 0xF45E, 0, 0x46)]
            assert writes(shooter, 'TimedResumeCode') == [(60, 0x62BB, 0, 2)]
            assert writes(shooter, 'StateCode') == [(60, 0xF462, 0, 2), (60, 0x62C7, 2, 0x11),
                                                    (67, 0xF3C1, 0x11, 0x10)]
            expected_timers = [(60, 0x62C4, 0, 7)]
            expected_timers.extend((frame, 0xF3A5, 68 - frame, 67 - frame) for frame in range(61, 68))
            expected_timers.append((67, 0xF3BD, 0, 70))
            expected_timers.extend((frame, 0xF3CC, 138 - frame, 137 - frame) for frame in range(68, 107))
            assert writes(shooter, 'PhaseMoveTimer') == expected_timers
            child = [row for row in missile_record_writes if row['record'] == 0xA1C0]
            assert writes(child, 'StateCode') == [(95, 0x6113, 0, 8)]
            assert writes(child, 'ClassCode') == [(95, 0x6127, 0, 0x11)]
            assert writes(child, 'Unknown11') == [(95, 0x6124, 0, 0)]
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
    if observe_object_reserve:
        assert steer_negative_xy and mode_exit is not None
        baseline_path = ROOT / 'Tools/Disasm/Reports/ReachedFlightAimNegativeXYVerification.json'
        baseline = json.loads(baseline_path.read_bytes())
        assert mode_exit == baseline['mode_exit']
        assert consumer_results == baseline['capture_consumer_intervals']
        assert missile_origin_events == baseline['missile_origin_events']
        assert object_reserve_events and len(object_reserve_controls) == 24
        field_sites = Counter((event['record'], event['operation'], event['PC']) for event in object_reserve_events)
        assert field_sites == {
            (0xA100, 'write', 0x7919): 1, (0xA180, 'write', 0xF480): 1,
            (0xA180, 'read', 0xF74A): 47, (0xA180, 'read', 0xF74F): 47,
            (0xA180, 'write', 0xF756): 47, (0xA180, 'read', 0xF181): 1,
            (0xA1C0, 'write', 0x612B): 1,
        }
        changes = [event for event in object_reserve_events if event['PC'] == 0xF756]
        assert [(event['frame'], event['before'], event['value'], event['ceiling']) for event in changes] == [
            (number, number + 40, number + 41, 0) for number in range(60, 107)]
        return dict(passed=True, original_disk_sha256=baseline['original_disk_sha256'],
                    control_flow_sha256=sha256(flow_bytes).hexdigest(),
                    through_frame=frame, mode_exit=mode_exit,
                    observed_records=list(reserve_bases), physical_bank=2,
                    CPU_control_events=sum(object_reserve_controls.values()),
                    verified_access_sites=[dict(record=record, operation=operation, PC=pc, count=count)
                                           for (record, operation, pc), count in sorted(field_sites.items())],
                    keyboard_and_exit_match_reference=True, field_events=object_reserve_events,
                    hardware_input_only=True, assembly_executed=False, native_execution=False)
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_producer_sha256=sha256(Path(parent.__file__).read_bytes()).hexdigest(),
        input_changed_only_after_reached_flight=True,
        held_key_port_values=[dict(port=p,value=v) for p,v in sorted(key_values.items())],
        steer_negative_xy=steer_negative_xy,
        original_disk_sha256=sha256((ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        visited_flight_frame_starts=frame,
        completed_256_frame_parent_verification=mode_exit is None and flight_frames == 256,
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
        news_and_order=dict(bank=2, start=news_order.start, end_exclusive=news_order.stop,
            upper_aliases=[news_order.start + 0x4000, news_order.stop + 0x4000],
            before=news_order_before.hex(), after=news_order_after.hex(),
            separate_CPU_control_events=sum(news_order_controls.values()),
            accesses=[dict(frame=f, mode=m, PC=p, CPU_address=address, canonical_address=canonical, count=n)
                      for (f, m, p, address, canonical), n in sorted(news_order_accesses.items())]),
        player_panel_fields=dict(bank=2, unresolved_addresses=player_open_fields,
            upper_aliases=[address + 0x4000 for address in player_open_fields],
            before=player_panel_before.hex(), after=player_panel_after.hex(),
            separate_CPU_control_events=sum(player_panel_controls.values()),
            separate_CPU_control_wrong_upper_bank_ignored=True,
            accesses=[dict(frame=f, mode=m, PC=p, CPU_address=address,
                           canonical_address=canonical, value=v, count=n)
                      for (f, m, p, address, canonical, v), n in sorted(player_panel_accesses.items())]),
        render_queue_byte_access_totals=[dict(mode=m,node_offset=o,count=n)
            for (m,o),n in sorted(queue_offsets.items())],
        render_queue_skipped_byte_events=[dict(frame=f,mode=m,PC=p,address=a,value=v,count=n)
            for (f,m,p,a,v),n in sorted(queue_hole_events.items())],
        render_queue_skipped_addresses=sorted(queue_holes),
        render_queue_skipped_before=queue_before.hex(),render_queue_skipped_after=queue_after.hex(),
        render_queue_skipped_bytes_unchanged=queue_before==queue_after,
        render_queue_observer_separate_CPU_controls=queue_control_summary,
        hardware_IRQ_PC_pushes_outside_CPU_opcodes_observed=False,
        **({'missile_origin_events': missile_origin_events, 'missile_record_writes': missile_record_writes}
           if steer_negative_xy else {}),
        **({'antimissile_key_read_frames': antimissile_reads, 'antimissile_events': antimissile_events,
            'antimissile_control_report_sha256': sha256(baseline_bytes).hexdigest(),
            'unarmed_launch_prefix_identical_to_control': True}
           if antimissile else {}),
        initial_game_fields_or_registers_assigned=False,
        all_other_input_sequences_or_native_execution_proved=False,
        source_result=result, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    options = parser.add_mutually_exclusive_group()
    options.add_argument('--steer-negative-xy', action='store_true')
    options.add_argument('--laser-reserve', action='store_true')
    options.add_argument('--antimissile', action='store_true')
    options.add_argument('--object-reserve', action='store_true')
    args = parser.parse_args()
    result = check(steer_negative_xy=args.steer_negative_xy or args.antimissile or args.object_reserve,
                   observe_laser_reserve=args.laser_reserve, antimissile=args.antimissile,
                   observe_object_reserve=args.object_reserve)
    if args.laser_reserve:
        filename = 'ReachedFlightLaserReserveVerification.json'
        summary = {key: result[key] for key in ('passed', 'completed_frames', 'shots', 'recharges', 'panel_draws')}
    elif args.object_reserve:
        filename = 'ReachedFlightObjectReserveVerification.json'
        summary = dict(passed=True, fields=len(result['field_events']), through_frame=result['through_frame'])
    else:
        filename = ('ReachedAntimissileCommandVerification.json' if args.antimissile else
                    'ReachedFlightAimNegativeXYVerification.json' if args.steer_negative_xy
                    else 'ReachedFlightAimKeyVerification.json')
        summary = dict(passed=True, entries=result['observed_entries'], captured_bases=result['captured_bases'])
    (ROOT/'Tools/Disasm/Reports'/filename).write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(summary))
