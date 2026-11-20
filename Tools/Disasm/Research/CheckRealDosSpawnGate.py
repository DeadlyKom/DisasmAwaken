"""Опкод и счётчик ACTION при загрузке через исходные BASIC и ROM TR-DOS.

Документация: ../../../Docs/ActionInputContextData.md#проверка-инициализации-через-rom-tr-dos
Переход IM: ../../../Docs/ActionObjectStreamStorage.md#один-переход-станции-через-rom-tr-dos
Использует существующие подготовительные действия станции и гиперперехода.
"""
from hashlib import sha256
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

from CheckBootBankFileReads import check_intro_transition, check_flight_transition
from CheckIntro import ROOT
from skoolkit.simutils import A, I, IM, IFF, IXh, IXl, PC, SP


def inspect(*, flight_checkpoint_observer=None):
    """Проверяет исходный сценарий, при запросе передаёт независимый снимок после 64 кадров."""
    reports = ROOT / 'Tools/Disasm/Reports'
    basic_path = 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom'
    dos_path = 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'
    basic, dos = (ROOT / basic_path).read_bytes(), (ROOT / dos_path).read_bytes()
    assert sha256(basic).hexdigest() == '8d93c3342321e9d1e51d60afcd7d15f6a7afd978c231b43435a7c0757c60b9a3'
    assert sha256(dos).hexdigest() == 'e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13'
    checkpoints, writes = [], []
    transition_points, transition_station_stores = [], []
    transition_modes = Counter()
    transition_active = False
    transition_finished = False
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    action_entry = next(row for row in manifest['entries'] if row['slot'] == 17)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    modifications = json.loads((reports / 'ModifiedCode.json').read_bytes())
    spawn11_writer = [row for row in modifications if row.get('writer') == 0xACA7
                      and row.get('region') == 'Action' and row.get('target') == 0x7DE4]
    assert len(spawn11_writer) == 1 and spawn11_writer[0]['target_slot'] == 17
    assert disk[action_entry['offset'] + 0x4CA7:action_entry['offset'] + 0x4CAA] == bytes.fromhex('32e47d')
    model_addresses = [0x9B8E] + [0xA106 + 64 * index for index in range(27)]
    model_offsets = {address & 0x3FFF: address for address in model_addresses}
    model_scope_started = model_scope_active = model_cpu_active = False
    model_frames_done = model_instructions = 0
    model_scope_writes, model_scope_points = [], []
    unresolved_offsets = [0x0C, 0x11] + list(range(0x27, 0x40))
    unresolved_targets = {0x2100 + 64 * record + offset: (record, offset)
                          for record in range(25) for offset in unresolved_offsets}
    unresolved_events, unresolved_last = {}, {}
    unresolved_snapshots = []
    opcode_body_active = False
    spawn11_parameter_writes, spawn11_assignments = [], []

    def flight(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context):
        memory = cpu.memory

        def action_high_code_present():
            return bytes(memory[address] for address in (0xA867, 0xA868, 0xA869)) == bytes.fromhex('cd587b')

        def observe_unresolved(kind, address, value):
            bank = 5 if address < 0x8000 else 2 if address < 0xC000 else memory.o7ffd & 7
            offset = address & 0x3FFF
            if bank != 2 or offset not in unresolved_targets:
                return
            record, field = unresolved_targets[offset]
            pc = cpu.registers[PC]
            code_bank = 5 if pc < 0x8000 else 2 if pc < 0xC000 else memory.o7ffd & 7
            key = kind, field, pc, code_bank
            if key not in unresolved_events:
                unresolved_events[key] = dict(count=0, values=Counter(), records=set(), contexts=set())
            event = unresolved_events[key]
            event['count'] += 1
            event['values'][value] += 1
            event['records'].add(record)
            base = 0x2100 + 64 * record
            event['contexts'].add((memory.banks[2][base + 0x12], memory.banks[2][base + 0x0A]))
            if kind == 'write':
                unresolved_last[offset] = value

        class GateWatch(type(memory)):
            def __getitem__(self, address):
                value = super().__getitem__(address)
                if model_cpu_active and isinstance(address, int) and address >= 0x4000:
                    observe_unresolved('read', address, value)
                return value

            def __setitem__(self, address, value):
                if isinstance(address, int) and address >= 0x4000:
                    if model_cpu_active:
                        observe_unresolved('write', address, value)
                    bank = 5 if address < 0x8000 else 2 if address < 0xC000 else self.o7ffd & 7
                    if opcode_body_active and bank == 5 and address & 0x3FFF == 0x3DE4:
                        writer_pc = cpu.registers[PC]
                        kind = ('ApplyParameterSet' if writer_pc == 0xACA7 else
                                'bootstrap_relocation' if writer_pc == 0x420A else
                                'ROM_transfer' if writer_pc < 0x4000 else 'other_RAM_write')
                        spawn11_parameter_writes.append(dict(pc=writer_pc, address=address,
                            value=value, page=self.o7ffd, kind=kind))
                    if (model_cpu_active and bank == 2 and address & 0x3FFF in model_offsets):
                        model_scope_writes.append(dict(frame=model_frames_done + 1, pc=cpu.registers[PC],
                            address=address, canonical_address=model_offsets[address & 0x3FFF],
                            before=self[address], value=value, page=self.o7ffd))
                    if bank == 5 and (address & 0x3FFF) in (0x288B, 0x3B60) and action_high_code_present():
                        pc = cpu.registers[PC]
                        # При частичной загрузке файла прежний высокий код ещё может оставаться в RAM.
                        kind = ('ROM_data_transfer' if pc < 0x4000 else
                                'common_relocation' if pc == 0x420A else
                                'parameter_builder' if pc == 0xDE1D and self.o7ffd & 7 == 1 else
                                'other_RAM_writer')
                        writes.append(dict(pc=pc, address=address, before=self[address], value=value,
                            page=self.o7ffd, kind=kind,
                            filename_buffer=bytes(self[0x5CDD + i] for i in range(9)).hex()))
                return super().__setitem__(address, value)

        memory.__class__ = GateWatch
        for opcode, original in enumerate(tuple(cpu.opcodes)):
            def execute(original=original):
                nonlocal transition_active, transition_finished, model_scope_started
                nonlocal model_scope_active, model_cpu_active, model_frames_done, model_instructions
                nonlocal opcode_body_active
                pc = cpu.registers[PC]
                begin = (not transition_active and not transition_finished and pc == 0x7E93
                         and bytes(memory[pc:pc + 2]) == bytes.fromhex('ed56'))
                if begin:
                    transition_points.append(dict(point='before_station_IM1', pc=pc,
                        IM=cpu.registers[IM], I=cpu.registers[I], IFF=cpu.registers[IFF]))
                if transition_active:
                    transition_modes[(cpu.registers[IM], cpu.registers[I], cpu.registers[IFF])] += 1
                    if pc in (0x9BD1, 0xA414):
                        transition_station_stores.append(dict(pc=pc, bytes=bytes(memory[pc:pc + 3]).hex()))
                    if pc == 0x4236:
                        actual = [memory[address] for address in model_addresses]
                        expected = [disk[action_entry['offset'] + address - 0x6000] for address in model_addresses]
                        assert actual == expected and all(value & 1 == 0 for value in actual)
                        transition_points.append(dict(point='AfterLoad_before_DI', pc=pc,
                            IM=cpu.registers[IM], I=cpu.registers[I], IFF=cpu.registers[IFF],
                            target_addresses=model_addresses, target_bytes=actual,
                            all_28_target_bytes_equal_original_ACTION=True))
                    if pc == 0xA82D and action_high_code_present():
                        transition_points.append(dict(point='before_StartFlight_DI', pc=pc,
                            IM=cpu.registers[IM], I=cpu.registers[I], IFF=cpu.registers[IFF]))
                        transition_active = False
                        transition_finished = True
                if pc in (0xA82D, 0xA85E) and action_high_code_present():
                    checkpoints.append(dict(pc=pc, opcode=memory[0x7B60], count=memory[0x688B],
                        page=memory.o7ffd, SP=cpu.registers[SP], IFF=cpu.registers[IFF]))
                if not model_scope_started and transition_finished and pc == 0xA85E:
                    model_scope_started = model_scope_active = True
                    model_scope_points.append(dict(point='first_frame_entry',
                        values=[memory[address] for address in model_addresses]))
                    unresolved_last.update({offset: memory.banks[2][offset] for offset in unresolved_targets})
                    unresolved_snapshots.append(bytes(unresolved_last[offset]
                        for offset in sorted(unresolved_targets)).hex())
                watched = model_scope_active
                spawn11 = None
                if watched and pc == 0x7DE3:
                    assert bytes(memory[0x7DDC:0x7DE3]) == bytes.fromhex('e6556f7ce62aa5')
                    assert memory[pc] == 0xF6 and cpu.registers[A] == 0
                    assert spawn11_parameter_writes and spawn11_parameter_writes[-1]['pc'] == 0xACA7
                    assert spawn11_parameter_writes[-1]['value'] == memory[0x7DE4]
                    spawn11 = dict(frame=model_frames_done + 1,
                        record_address=cpu.registers[IXh] * 256 + cpu.registers[IXl],
                        A_before_OR=cpu.registers[A], operand=memory[0x7DE4],
                        latest_parameter_write=dict(spawn11_parameter_writes[-1]))
                model_cpu_active = watched
                opcode_body_active = True
                try:
                    original()
                finally:
                    model_cpu_active = False
                    opcode_body_active = False
                if spawn11 is not None:
                    assert cpu.registers[A] == spawn11['operand']
                    spawn11['A_after_OR'] = cpu.registers[A]
                    spawn11_assignments.append(spawn11)
                if watched:
                    model_instructions += 1
                    if cpu.registers[PC] == 0xA85E:
                        model_frames_done += 1
                        assert cpu.registers[SP] == 0xBFFC
                        if model_frames_done == 64:
                            model_scope_active = False
                            model_scope_points.append(dict(point='after_64_complete_frames',
                                values=[memory[address] for address in model_addresses]))
                            assert all(memory.banks[2][offset] == value
                                       for offset, value in unresolved_last.items())
                            unresolved_snapshots.append(bytes(memory.banks[2][offset]
                                for offset in sorted(unresolved_targets)).hex())
                            if flight_checkpoint_observer is not None:
                                saved_banks = tuple(bytes(bank) for bank in memory.banks)
                                saved_registers = tuple(cpu.registers)
                                saved_page = memory.o7ffd
                                port_state = {key: deepcopy(value) for key, value in vars(cpu.tracer).items()
                                              if key != 'memory'}
                                flight_checkpoint_observer(dict(
                                    banks=saved_banks, registers=saved_registers, page=saved_page,
                                    roms=tuple(bytes(rom) for rom in memory.roms),
                                    selected_rom=bytes(memory.memory[0]),
                                    frame_duration=cpu.frame_duration, int_active=cpu.int_active,
                                    tracer_class=type(cpu.tracer).__module__ + '.' + type(cpu.tracer).__name__,
                                    port_state=port_state, complete_frames=64,
                                    disk_sha256=manifest['sha256']))
                                assert tuple(cpu.registers) == saved_registers and memory.o7ffd == saved_page
                                assert tuple(bytes(bank) for bank in memory.banks) == saved_banks
                if begin:
                    assert cpu.registers[IM] == 1 and cpu.registers[IFF] == 0
                    transition_active = True
            cpu.opcodes[opcode] = execute
        return check_flight_transition(cpu, ports, basic_rom, dos_rom, set_rom, mark_context=mark_context)

    underlying = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=flight)
    frame_entries = [row for row in checkpoints if row['pc'] == 0xA85E]
    initializations = [row for row in checkpoints if row['pc'] == 0xA82D]
    assert len(frame_entries) == 68 and len(initializations) == 2
    assert all(row['opcode'] == 0x3E and row['count'] == 1 for row in frame_entries)
    assert all(row['opcode'] == 0x3E and row['count'] == 0 for row in initializations)
    parameter_writes = [row for row in writes if row['kind'] == 'parameter_builder']
    assert len(parameter_writes) == 2 and all(row['value'] == 1 for row in parameter_writes)
    assert not any(row['pc'] == 0xDE07 and row['page'] & 7 == 1 for row in writes)
    assert not underlying['flight_transition']['trdos_calls_substituted']
    assert underlying['legacy_stack_returns']['returns_with_control_prefix'] == 0
    assert transition_finished and not transition_active
    assert [row['point'] for row in transition_points] == [
        'before_station_IM1', 'AfterLoad_before_DI', 'before_StartFlight_DI']
    assert all(mode == 1 for mode, i, iff in transition_modes)
    assert not transition_station_stores
    assert model_frames_done == 64 and model_scope_started and not model_scope_active
    assert len(model_scope_points) == 2
    assert len(unresolved_snapshots) == 2 and len(unresolved_targets) == 675
    assert len(spawn11_assignments) == 2 and all(row['operand'] == 0x44 for row in spawn11_assignments)
    result = dict(passed=True, source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        disk_sha256=sha256((ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest(),
        basic_rom=basic_path, basic_rom_sha256=sha256(basic).hexdigest(),
        trdos_rom=dos_path, trdos_rom_sha256=sha256(dos).hexdigest(),
        source_harness_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckBootBankFileReads.py').read_bytes()).hexdigest(),
        underlying_result_sha256=sha256(json.dumps(underlying, ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
        checkpoints=checkpoints, frame_entry_checkpoints=len(frame_entries), flight_initializations=len(initializations),
        physical_writes=writes, ROM_file_writes_not_classified_as_opcode_patches=True,
        startup_station_frames=underlying['completed_station_frames'],
        flight_frames_before_hyper=underlying['flight_transition']['flight_frames'],
        hyperjump=underlying['flight_transition']['hyperjump'],
        legacy_stack_returns=underlying['legacy_stack_returns'],
        BASIC_interpreter_and_ROM_TRDOS_executed=True,
        modelled_FDC_and_ROM_switching=True, TRDOS_calls_substituted=False,
        existing_station_purchase_and_hyperjump_preparations_used=True,
        intro_and_station_interrupt_execution_requested=True,
        first_station_to_ACTION_transition=dict(points=transition_points,
            instruction_states=[dict(IM=mode, I=i, IFF=iff, instructions=count)
                for (mode, i, iff), count in sorted(transition_modes.items())],
            instructions_observed=sum(transition_modes.values()),
            IM1_preserved_until_StartFlight=True,
            old_station_store_PC_visits=transition_station_stores,
            all_possible_loads_and_interrupt_schedules_proved=False),
        model_indices_first_64_complete_frames=dict(target_addresses=model_addresses,
            points=model_scope_points, instructions=model_instructions, complete_frames=model_frames_done,
            physical_bank_2_writes=model_scope_writes,
            write_PC_counts=[dict(pc=pc, count=count) for pc, count in
                sorted(Counter(row['pc'] for row in model_scope_writes).items())],
            same_value_write_count=sum(row['before'] == row['value'] for row in model_scope_writes),
            odd_write_count=sum(bool(row['value'] & 1) for row in model_scope_writes),
            CPU_instruction_writes_only=True, upper_bank_2_aliases_included=True,
            hardware_interrupt_entry_writes_not_claimed=True,
            disk_loading_and_python_preparation_writes_excluded=True,
            global_parity_invariant_proved=False),
        unresolved_record_fields_first_64_frames=dict(record_count=25, offsets=unresolved_offsets,
            target_bytes=675, complete_frames=model_frames_done,
            initial_bytes_hex=unresolved_snapshots[0], final_bytes_hex=unresolved_snapshots[1],
            final_values_replayed_from_initial_and_observed_writes=True,
            events=[dict(kind=kind, field_offset=field, pc=pc, code_bank=bank,
                count=event['count'], values=dict(sorted(event['values'].items())),
                records=sorted(event['records']), class_and_state_contexts=sorted(event['contexts']))
                for (kind, field, pc, bank), event in sorted(unresolved_events.items())],
            scope='memory_accesses_inside_opcode_bodies_only',
            marker_and_PLAYER_excluded=True, hardware_interrupt_entry_writes_not_claimed=True,
            all_field_roles_or_global_unused_status_proved=False),
        SpawnField11_origin=dict(parameter_operand_address=0x7DE4,
            observed_CPU_stores_at_operand_address=spawn11_parameter_writes,
            ROM_or_other_loading_stores_not_classified_as_parameter_updates=True,
            registered_writer_path=spawn11_writer[0]['path'], registered_writer_original_hex='32e47d',
            first_64_frame_OR_executions=spawn11_assignments,
            disjoint_masks_checked_against_runtime_bytes=True,
            random_result_zero_before_OR=True, RNG_stream_advancement_not_removed=True,
            all_parameter_sets_or_field_roles_proved=False),
        all_game_paths_or_opcode_02_unreachability_proved=False,
        assembly_executed=False, native_emulator_run=False)
    (reports / 'RealDosSpawnGateVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('ROM TR-DOS: две инициализации, 68 входов кадра, опкод #3E, счётчик 1')
    return result


if __name__ == '__main__':
    inspect()
