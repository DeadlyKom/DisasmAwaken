"""Продолжение достигнутого через ROM состояния полёта до кадра 256.

Документация: ../../../Docs/ActionObjectRecords.md
"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import contextlib
import io
import json

from CheckRealDosSpawnGate import inspect as load_checkpoint
from CheckAwakenBasicRun import BasicReadPorts
from CheckIntro import ROOT
from CheckMusic import Simulator
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simutils import A, F, H, L, IXh, IXl, PC, SP


def capture_checkpoint():
    """Получает независимое достигнутое состояние и результат его загрузочного сценария."""
    snapshots = []
    with contextlib.redirect_stdout(io.StringIO()):
        parent = load_checkpoint(flight_checkpoint_observer=snapshots.append)
    assert len(snapshots) == 1 and parent['passed']
    return snapshots[0], parent


def inspect(total_frames=256, *, aim_input=False, mine_input=False, checkpoint=None, trace_candidate_links=False):
    assert not (aim_input and mine_input)
    assert not mine_input or checkpoint is not None
    assert total_frames >= 96 if aim_input else total_frames > 64
    saved, parent = capture_checkpoint() if checkpoint is None else checkpoint
    assert parent['passed'] and saved['disk_sha256'] == parent['disk_sha256']
    assert saved['tracer_class'] == 'CheckAwakenBasicRun.BasicReadPorts'
    assert saved['registers'][PC] == 0xA85E and saved['registers'][SP] == 0xBFFC
    origin_model = saved.get('origin_model_path', 'Tools/Disasm/Research/CheckRealDosSpawnGate.py')
    origin_report = saved.get('origin_report_path', 'Tools/Disasm/Reports/RealDosSpawnGateVerification.json')
    # Проверка происхождения снимка, профиль мины допускается только после исходной покупки.
    if mine_input:
        assert origin_model == 'Tools/Disasm/Research/CheckMinePurchaseFlight.py'
        assert saved['banks'][2][0x1C14] == 1
    offsets = [0x0C, 0x11] + list(range(0x27, 0x40))
    targets = {0x2100 + 64 * record + offset: (record, offset)
               for record in range(25) for offset in offsets}
    model_targets = {0x1B8E} | {0x2106 + 64 * record for record in range(27)}
    events, model_writes = {}, Counter()
    candidate_events, state02_entries, state02_gates = {}, Counter(), Counter()
    candidate_queries = Counter()
    candidate_conversions, candidate_results, alias_reads, link_stores = Counter(), Counter(), Counter(), Counter()
    field11_choices, overlay_returns, missile_window = Counter(), Counter(), Counter()
    later_missile_checks = Counter()
    player_panel_events = Counter()
    candidate_last = {offset: saved['banks'][2][offset] for offset in range(0x201C, 0x2027)}
    previous_pc = None
    missile_window_from_field11 = False
    active = False
    frames = 64
    instruction_count = frame_instructions = accepted_interrupts = 0
    last_values = {offset: saved['banks'][2][offset] for offset in targets}

    def record_context():
        ix = cpu.registers[IXh] * 256 + cpu.registers[IXl]
        if 0xA100 <= ix < 0xA740 and (ix - 0xA100) % 64 == 0:
            base = ix & 0x3FFF
            return ix, memory.banks[2][base + 0x12], memory.banks[2][base + 0x0A], memory.banks[2][base + 0x0B]
        return ix, -1, -1, -1

    def observe(kind, address, value):
        if not active or not isinstance(address, int) or address < 0x4000:
            return
        bank = 5 if address < 0x8000 else 2 if address < 0xC000 else memory.o7ffd & 7
        if bank != 2:
            return
        offset = address & 0x3FFF
        if trace_candidate_links:
            pc = cpu.registers[PC]
            code_bank = 5 if pc < 0x8000 else 2 if pc < 0xC000 else memory.o7ffd & 7
            if 0x278C <= offset < 0x2795:
                player_panel_events[kind,address,pc,code_bank,value] += 1
            if kind == 'read' and 0x2E80 <= offset < 0x2EC0:
                alias_reads[(pc, code_bank, 0x8000 + offset, value)] += 1
            if kind == 'write' and 0x210B <= offset <= 0x270B and (offset - 0x210B) % 64 == 0:
                link_stores[(pc, code_bank, (offset - 0x210B) // 64, value)] += 1
        if kind == 'write' and offset in model_targets:
            model_writes[value] += 1
        if offset in candidate_last:
            pc = cpu.registers[PC]
            code_bank = 5 if pc < 0x8000 else 2 if pc < 0xC000 else memory.o7ffd & 7
            event = candidate_events.setdefault((kind, pc, code_bank),
                dict(count=0, values=Counter(), addresses=Counter(), contexts=set()))
            event['count'] += 1
            event['values'][value] += 1
            event['addresses'][0x8000 + offset] += 1
            event['contexts'].add(record_context())
            if kind == 'write':
                candidate_last[offset] = value
        if offset not in targets:
            return
        record, field = targets[offset]
        pc = cpu.registers[PC]
        code_bank = 5 if pc < 0x8000 else 2 if pc < 0xC000 else memory.o7ffd & 7
        key = kind, field, pc, code_bank
        event = events.setdefault(key, dict(count=0, values=Counter(), records=set(), contexts=set()))
        event['count'] += 1
        event['values'][value] += 1
        event['records'].add(record)
        base = 0x2100 + 64 * record
        event['contexts'].add((memory.banks[2][base + 0x12], memory.banks[2][base + 0x0A]))
        if kind == 'write':
            last_values[offset] = value

    class ObservedMemory(SliceableMemory):
        def __getitem__(self, address):
            value = super().__getitem__(address)
            observe('read', address, value)
            return value

        def __setitem__(self, address, value):
            observe('write', address, value)
            super().__setitem__(address, value)

    memory = ObservedMemory(banks=[bytearray(bank) for bank in saved['banks']], out7ffd=saved['page'])
    memory.roms = tuple(bytearray(rom) for rom in saved['roms'])
    memory.out7ffd(saved['page'])
    memory.memory[0] = bytearray(saved['selected_rom'])
    memory.watched_accesses = []
    initial_alias = bytes(memory.banks[2][0x2E80:0x2EC0]).hex()
    symbols = json.loads((ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes())
    watched_names = ('Action.ToggleTargetRequest.Entry', 'Action.RequestAimOrCollectTarget.Entry',
                     'Action.RequestPairedAimLines.Entry', 'Action.DrawLinearLine.DrawPacked',
                     'Action.ToggleTargetRequest.ToggleRequest',
                     'Action.RequestPairedAimLines.SetX', 'Action.RequestPairedAimLines.SetY',
                     'Action.HandleLinkedTargetState.Entry', 'Action.HandleLinkedTargetState.CheckListGate',
                     'Action.HandleLinkedTargetState.CheckLinked', 'Action.HandleLinkedTargetState.RefreshClass',
                     'Action.CheckCandidateListReady.Entry', 'Action.FindNearestListedRecord.Entry',
                     'Action.EjectMine.Entry', 'Action.CreateCargoAndUpdateList.SpawnPrepared')
    entry_keys = {(symbols[name], 5 if symbols[name] < 0x8000 else 2 if symbols[name] < 0xC000 else 0): name
                  for name in watched_names}
    entry_visits = Counter()
    key_bindings = {}
    for index, command, target in ((10, 'target_request', watched_names[0]), (6, 'laser', watched_names[1]),
                                   (0x16, 'eject_mine', 'Action.EjectMine.Entry')):
        row, mask = memory[0x9D4C + 2 * index:0x9D4E + 2 * index]
        assert mask and mask & (mask - 1) == 0 and (row ^ 255).bit_count() == 1
        pointer = int.from_bytes(bytes(memory[0x7017 + 2 * index:0x7019 + 2 * index]), 'little')
        assert pointer == symbols[target]
        key_bindings[command] = dict(index=index, row=row, mask=mask, handler=pointer)
    initial_key_tables = bytes(memory[0x9D4C:0x9D82]), bytes(memory[0x7017:0x704B])
    request_values = [dict(frame=64, value=memory[0xAA8E])]
    mine_values = [dict(frame=64, value=memory[0x9C14])]
    cpu = Simulator(memory, config=dict(frame_duration=saved['frame_duration'], int_active=saved['int_active']))
    cpu.registers[:] = saved['registers']
    class ContinuationPorts(BasicReadPorts):
        def read_port(self, registers, port, offset=0):
            if (aim_input or mine_input) and port & 255 == 0xFE:
                current_frame = frames + 1
                command = ('eject_mine' if mine_input and current_frame == 65 else
                           'target_request' if aim_input and current_frame == 65 else
                           'laser' if aim_input and 66 <= current_frame <= 96 else None)
                value = 255
                if command is not None:
                    binding = key_bindings[command]
                    if not (port >> 8) & (binding['row'] ^ 255):
                        value &= binding['mask'] ^ 255
                return value
            return super().read_port(registers, port, offset)

    ports = ContinuationPorts(memory)
    for key, value in saved['port_state'].items():
        setattr(ports, key, deepcopy(value))
    assert ports.watched_sector is None
    cpu.set_tracer(ports)
    initial_disk_reads = len(ports.attempts)
    original_interrupt = cpu.accept_interrupt

    def interrupt(*args, **kwargs):
        nonlocal accepted_interrupts
        accepted = original_interrupt(*args, **kwargs)
        accepted_interrupts += bool(accepted)
        return accepted

    cpu.accept_interrupt = interrupt
    for opcode, operation in enumerate(tuple(cpu.opcodes)):
        def execute(operation=operation):
            nonlocal active, instruction_count, frame_instructions, previous_pc
            nonlocal missile_window_from_field11
            pc = cpu.registers[PC]
            bank = 5 if pc < 0x8000 else 2 if pc < 0xC000 else memory.o7ffd & 7
            if (pc, bank) in entry_keys:
                entry_visits[entry_keys[pc, bank]] += 1
            if trace_candidate_links and bank == 0:
                if pc == 0xE9D6:
                    code = cpu.registers[A]
                    candidate_conversions[('before_call', code, -1, *record_context())] += 1
                elif pc == 0xE9D9:
                    address = cpu.registers[H] * 256 + cpu.registers[L]
                    candidate_conversions[('after_call', -1, address, *record_context())] += 1
                elif pc == 0xE9FD:
                    candidate_results[(memory[0xE9FE], *record_context())] += 1
            if bank == 0 and pc == 0xF138:
                state02_entries[record_context()] += 1
            if bank == 0 and pc == 0xF142:
                from_cp = previous_pc == 0xF140
                operand = memory[0xF141] if from_cp and memory[0xF140] == 0xFE else -1
                assert not from_cp or operand >= 0
                if from_cp:
                    assert bool(cpu.registers[F] & 1) == (cpu.registers[A] < operand)
                state02_gates[(*record_context(), cpu.registers[A], bool(cpu.registers[F] & 1),
                               from_cp, operand)] += 1
            if bank == 0 and pc == 0xEA15:
                candidate_queries[record_context()] += 1
            # Проверка границы, новое обращение к DOS требует отдельного продолжения с автоподключением ROM.
            assert not 0x3D00 <= pc < 0x3E00, ('DOS entry after checkpoint', hex(pc), frames)
            instruction_count += 1
            frame_instructions += 1
            assert frame_instructions < 3000000, ('frame instruction limit', frames, hex(pc))
            active = True
            try:
                operation()
            finally:
                active = False
            if trace_candidate_links and bank == 0:
                next_pc = cpu.registers[PC]
                if pc == 0xF215:
                    ix, cls, state, link = record_context()
                    assert previous_pc == 0xF212 and cls>=0
                    threshold = memory.banks[2][ix-0x8000+0x11]
                    sample = cpu.registers[A]
                    assert sample == cpu.registers[L]
                    carry = bool(cpu.registers[F] & 1)
                    assert carry == (sample<threshold)
                    assert next_pc == (0xF217 if carry else 0xF222)
                    field11_choices[ix,cls,state,link,threshold,sample,next_pc] += 1
                elif pc == 0xF21A:
                    carry = bool(cpu.registers[F] & 1)
                    assert next_pc == (0xF21C if carry else 0xF21F)
                    overlay_returns[carry,next_pc] += 1
                elif pc == 0xF222:
                    missile_window_from_field11 = previous_pc == 0xF215
                elif pc == 0xF224 and missile_window_from_field11:
                    sample = cpu.registers[A]
                    assert next_pc == (0xF227 if sample==0xF0 else 0xF0F8)
                    missile_window[sample,next_pc] += 1
                    missile_window_from_field11 = next_pc == 0xF227
                elif missile_window_from_field11 and pc in (0xF22A,0xF232,0xF239,0xF23C):
                    later_missile_checks[pc,cpu.registers[A],next_pc] += 1
                    if next_pc==0xF0F8 or pc==0xF23C:
                        missile_window_from_field11 = False
            previous_pc = pc
        cpu.opcodes[opcode] = execute
    for frame in range(65, total_frames + 1):
        frame_instructions = 0
        cpu.run(0xA85E, 0xA85E, interrupts=True)
        frames = frame
        if frame in (65, 66, 96, total_frames):
            request_values.append(dict(frame=frame, value=memory[0xAA8E]))
            mine_values.append(dict(frame=frame, value=memory[0x9C14]))
        assert cpu.registers[SP] == 0xBFFC and memory.o7ffd == 0x10
        assert all(memory.banks[2][offset] == value for offset, value in last_values.items())
        assert all(memory.banks[2][offset] == value for offset, value in candidate_last.items())
    assert len(ports.attempts) == initial_disk_reads
    assert (bytes(memory[0x9D4C:0x9D82]), bytes(memory[0x7017:0x704B])) == initial_key_tables
    panel_start = bytes(saved['banks'][2][0x278C:0x2795])
    panel_end = bytes(memory.banks[2][0x278C:0x2795])
    if trace_candidate_links:
        written_addresses = {address & 0x3FFF for kind,address,_,_,_ in player_panel_events if kind=='write'}
        assert all(before==after or 0x278C+index in written_addresses
                   for index,(before,after) in enumerate(zip(panel_start,panel_end,strict=True)))
    result = dict(passed=True, checkpoint_complete_frames=64, final_complete_frames=frames,
        additional_complete_frames=frames - 64, continuation_instructions=instruction_count,
        checkpoint_RAM_sha256=sha256(b''.join(saved['banks'])).hexdigest(),
        checkpoint_registers=list(saved['registers']), final_registers=list(cpu.registers),
        original_disk_sha256=saved['disk_sha256'],
        source_script_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckRealDosFlightContinuation.py').read_bytes()).hexdigest(),
        checkpoint_model_path=origin_model, checkpoint_report_path=origin_report,
        checkpoint_model_sha256=sha256((ROOT / origin_model).read_bytes()).hexdigest(),
        checkpoint_report_sha256=sha256((ROOT / origin_report).read_bytes()).hexdigest(),
        events=[dict(kind=kind, field_offset=field, pc=pc, code_bank=bank,
            count=event['count'], values=dict(sorted(event['values'].items())), records=sorted(event['records']),
            class_and_state_contexts=sorted(event['contexts']))
            for (kind, field, pc, bank), event in sorted(events.items())],
        final_target_bytes_match_initial_and_observed_writes=True,
        model_write_values=dict(sorted(model_writes.items())),
        odd_model_writes=sum(count for value, count in model_writes.items() if value & 1),
        accepted_interrupts=accepted_interrupts, timed_interrupts_requested=True,
        input_profile='eject_mine' if mine_input else 'target_then_laser' if aim_input else 'idle', key_bindings=key_bindings,
        input_schedule=([dict(first_frame=65, last_frame=65, command='target_request'),
                         dict(first_frame=66, last_frame=96, command='laser')] if aim_input else
                        [dict(first_frame=65, last_frame=65, command='eject_mine')] if mine_input else []),
        watched_entry_visits={name: entry_visits[name] for name in watched_names},
        target_request_values=request_values,
        mine_stock_values=mine_values,
        final_records=[dict(index=index, ClassCode=memory.banks[2][base + 0x12],
            StateCode=memory.banks[2][base + 0x0A], LinkedIndex=memory.banks[2][base + 0x0B],
            LinkFlags=memory.banks[2][base + 0x0C], Unknown11=memory.banks[2][base + 0x11])
            for index in range(25) for base in (0x2100 + 64 * index,)],
        keyboard_condition_and_pointer_tables_unchanged=True,
        candidate_list=dict(initial_hex=bytes(saved['banks'][2][0x201C:0x2027]).hex(),
            final_hex=bytes(memory.banks[2][0x201C:0x2027]).hex(),
            final_bytes_replayed_from_observed_writes=True,
            events=[dict(kind=kind, pc=pc, code_bank=bank, count=event['count'],
                values=dict(sorted(event['values'].items())), addresses=dict(sorted(event['addresses'].items())),
                record_contexts=sorted(event['contexts']))
                for (kind, pc, bank), event in sorted(candidate_events.items())]),
        state02_entry_contexts=[dict(IX=ix, ClassCode=cls, StateCode=state, LinkedIndex=link, count=count)
            for (ix, cls, state, link), count in sorted(state02_entries.items())],
        state02_gate_contexts=[dict(IX=ix, ClassCode=cls, StateCode=state, LinkedIndex=link,
            A=value, Carry=carry, preceding_instruction_F140_CP=from_cp,
            compare_operand=operand, count=count)
            for (ix, cls, state, link, value, carry, from_cp, operand), count in sorted(state02_gates.items())],
        candidate_query_contexts=[dict(IX=ix, ClassCode=cls, StateCode=state, LinkedIndex=link, count=count)
            for (ix, cls, state, link), count in sorted(candidate_queries.items())],
        field11_branch_trace=dict(enabled=trace_candidate_links,
            comparisons=[dict(IX=ix,ClassCode=cls,StateCode=state,LinkedIndex=link,
                threshold=threshold,random_L=sample,next_PC=next_pc,count=count)
                for (ix,cls,state,link,threshold,sample,next_pc),count in sorted(field11_choices.items())],
            linked_overlay_returns=[dict(carry=carry,next_PC=next_pc,count=count)
                for (carry,next_pc),count in sorted(overlay_returns.items())],
            initial_missile_window_test=[dict(random_L=sample,next_PC=next_pc,count=count)
                for (sample,next_pc),count in sorted(missile_window.items())],
            later_missile_window_checks=[dict(PC=pc,A=a,next_PC=next_pc,count=count)
                for (pc,a,next_pc),count in sorted(later_missile_checks.items())]),
        player_panel_trace=dict(enabled=trace_candidate_links,physical_bank=2,
            before_hex=panel_start.hex(),after_hex=panel_end.hex(),
            accesses=[dict(operation=kind,address=address,PC=pc,code_bank=bank,value=value,count=count)
                      for (kind,address,pc,bank,value),count in sorted(player_panel_events.items())]),
        candidate_indirection=dict(enabled=trace_candidate_links,
            alias_base=0xAE80, initial_alias_hex=initial_alias,
            final_alias_hex=bytes(memory.banks[2][0x2E80:0x2EC0]).hex(),
            conversions=[dict(phase=phase, input_code=code, result_address=address,
                IX=ix, ClassCode=cls, StateCode=state, LinkedIndex=link, count=count)
                for (phase, code, address, ix, cls, state, link), count in sorted(candidate_conversions.items())],
            selection_results=[dict(chosen_index=chosen, IX=ix, ClassCode=cls, StateCode=state,
                LinkedIndex=link, count=count)
                for (chosen, ix, cls, state, link), count in sorted(candidate_results.items())],
            alias_reads=[dict(pc=pc, code_bank=bank, address=address, value=value, count=count)
                for (pc, bank, address, value), count in sorted(alias_reads.items())],
            linked_index_stores=[dict(pc=pc, code_bank=bank, record_index=index, value=value, count=count)
                for (pc, bank, index, value), count in sorted(link_stores.items())]),
        checkpoint_controller_state_restored=True,
        same_checkpoint_port_model_and_state_restored=not (aim_input or mine_input), new_disk_reads=0,
        game_fields_prepared_after_checkpoint=False,
        observation_scope='opcode_body_memory_accesses', hardware_interrupt_entry_writes_not_claimed=True,
        all_game_paths_and_field_roles_proved=False, assembly_executed=False, native_execution=False)
    mine_checkpoint = origin_model == 'Tools/Disasm/Research/CheckMinePurchaseFlight.py'
    report_name = (f'RealDosMine{"Eject" if mine_input else "Idle"}Continuation{total_frames}Verification.json' if mine_checkpoint else
                   f'RealDosAimContinuation{total_frames}Verification.json' if aim_input else
                   'RealDosFlightContinuationVerification.json' if total_frames == 256 else
                   f'RealDosFlightContinuation{total_frames}Verification.json')
    (ROOT / 'Tools/Disasm/Reports' / report_name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(frames=frames, instructions=instruction_count, event_groups=len(events),
        odd_model_writes=result['odd_model_writes'], accepted_interrupts=accepted_interrupts)))
    return result


if __name__ == '__main__':
    inspect()
