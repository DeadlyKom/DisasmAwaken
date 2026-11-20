"""Успешный захват каждого рабочего слота через исходную подготовку кадра.

Документация ../../../Docs/ActionProjectedCapture.md#успешный-захват-всех-рабочих-слотов
Клавиатурный интервал ../../../Docs/ActionPairedAimLines.md#непрерывный-путь-от-клавиши-до-обработки-захваченной-записи
Нулевой запас ../../../Docs/ActionPairedAimLines.md#непрерывное-восстановление-запаса-и-захват
"""
from hashlib import sha256
import json

from CheckActionNonemptyRenderFrame import RenderStackMemory
from CheckActionParameterActivation import flat_action
from CheckArchiveEngineSource import ROOT
from CheckEffects import memory_image
from CheckControlsTextQueue import base_memory
from CheckMusic import Simulator, get_registers
from CheckScreenUpdate import PortTrace
from ReferenceActionLogRatio import EXP, LOG
from skoolkit.simutils import H, L, PC, SP, xH, xL


def check(*, apply_pending=False, natural_interval=False, keyboard_interval=False,
          regenerated_interval=False):
    assert sum((apply_pending, natural_interval, keyboard_interval, regenerated_interval)) <= 1
    keyboard_path = keyboard_interval or regenerated_interval
    flat = flat_action()
    baseline = [bytearray(0x4000) for _ in range(8)]
    for bank, start in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        baseline[bank][:] = bytes(flat[start:start + 0x4000])
    baseline[3][:] = bytes(memory_image()[0xC000:])
    if natural_interval or keyboard_path:
        baseline[1][:] = bytes(base_memory()[0xC000:])
    objects = (ROOT / 'Tools/Disasm/Extracted/Active/24_OBJECT3D.C.bin').read_bytes()
    baseline[4][:len(objects)] = objects
    baseline[2][0x1100:0x1200] = bytes(value & 255 for value in LOG)
    baseline[2][0x1200:0x1300] = bytes(value >> 8 for value in LOG)
    baseline[2][0x1300:0x1400] = bytes(EXP)
    profiles = []
    for slot in range(25):
        memory = RenderStackMemory(banks=[bank.copy() for bank in baseline], out7ffd=16)

        def put(address, value):
            memory[address], memory[address + 1] = value & 255, value >> 8

        def word(address):
            return memory[address] | memory[address + 1] << 8

        # Диагональный базис #7F и режим без проекции тела, как в проверке непустого кадра.
        memory[0x9B81], memory[0x688B] = 1, 0
        for index in range(9):
            put(0x9B00 + 2 * index, 0x7F00 if index % 4 == 0 else 0)
        for address in range(0x9B95, 0x9B98):
            memory[address] = 0
        # Одна активная запись, остальные пусты, настоящий конечный маркер остаётся на месте.
        for index in range(25):
            pointer = 0xA100 + 64 * index
            for field in range(64):
                memory[pointer + field] = 0
            put(pointer, 0x8000)
        record = 0xA100 + 64 * slot
        initial_record = record
        put(record, 0)
        put(record + 2, 0)
        put(record + 4, 0x1000)
        assert word(0xA740) == 0x8080
        if not keyboard_path:
            memory[0xE310] = 0
        else:
            # Исходный Gate остаётся закрытым, готовый запас задаётся только короткому клавиатурному профилю.
            assert memory[0xE310] == 1
            if keyboard_interval:
                memory[0x63B7], memory[0xA8BC] = 250, 2
            else:
                assert (memory[0x63B7], memory[0xA8BC], memory[0xA8B3]) == (0, 0, 0)
                assert (memory[0x63B9], memory[0xA8B5]) == (50, 20)
        memory[0x9B19], memory[0x9B1A] = 0x77, 0x2B
        put(0x635C, 0)
        put(0xBFFE, 0xA85C if keyboard_path else 0x3FFF)
        cpu = Simulator(memory)
        class QuietPorts(PortTrace):
            def __init__(self, simulator):
                super().__init__(simulator)
                self.ay_reads = []
                self.key_reads = []
                self.key_enabled = keyboard_path
            def read_port(self, registers, port, offset=0):
                if port & 0xC002 == 0xC000:
                    value = self.ay[self.outfffd] if self.outfffd < 16 else 0xFF
                    self.ay_reads.append((port, self.outfffd, value))
                    return value
                if port & 255 == 0xFE:
                    value = 0xFE if port == 0xFDFE and self.key_enabled else 0xFF
                    self.key_reads.append((port, value))
                    return value
                return 0xFF
        trace = (QuietPorts if natural_interval or keyboard_path else PortTrace)(cpu)
        cpu.set_tracer(trace)
        cpu.registers[:] = get_registers({'PC': 0xA859 if regenerated_interval else 0xA8D8 if keyboard_interval else 0xA87D if natural_interval else 0xE020,
                                         'SP': 0xBFFE, 'IY': 0x5C3A}, None, False)
        visited, boundaries = [], []
        key_path = []
        gate_enabled = False
        render_calls, budget_before_scan = 0, []
        render_active = False
        for steps in range(2000000 if regenerated_interval else 500000):
            registers = cpu.registers
            pc = registers[PC]
            if keyboard_path:
                if regenerated_interval and pc == 0xA8D8:
                    budget_before_scan.append(dict(frame=render_calls,
                        ThirdValue=memory[0xA8BC], Phase=memory[0x63B7],
                        regeneration_phase=memory[0xA8B3],
                        active_records=sum(memory[address + 1] != 0x80
                            for address in range(0xA100, 0xA740, 64))))
                if pc in (0x6F1D, 0x7317, 0x63B6, 0x63CF, 0xA85C, 0xA859, 0xA85E):
                    key_path.append(pc)
                if pc == 0x63CF:
                    assert not gate_enabled and memory[0xE310] == 1
                    cpu.run()
                    assert memory[0xE310] == 0 and memory[0xA8BC] == 0
                    gate_enabled = True
                    trace.key_enabled = False
                    continue
            action_window = memory.o7ffd & 7 == 0
            if action_window and pc == 0xE020:
                render_active = True
                if regenerated_interval:
                    render_calls += 1
                    visited, boundaries = [], []
            if regenerated_interval and action_window and pc == 0xE4A6:
                render_active = False
            if render_active and action_window and pc == 0xE0E4:
                visited.append(registers[H] * 256 + registers[L])
            if render_active and (pc == 0xAF43 or action_window and pc in (0xE14C, 0xE1B9, 0xE213, 0xE299, 0xE30F)) and visited:
                expected_record = visited[-1] if regenerated_interval else record
                assert registers[xH] * 256 + registers[xL] == expected_record, (slot, hex(pc),
                    hex(registers[xH] * 256 + registers[xL]), [hex(item) for item in visited])
                boundaries.append(pc)
            if action_window and pc == 0xE366:
                if regenerated_interval:
                    record = registers[H] * 256 + registers[L]
                    assert 0xA100 <= record < 0xA740 and (record - 0xA100) % 64 == 0
                assert registers[H] * 256 + registers[L] == record
                cpu.run()
                assert word(0x635C) == record and memory[0xE310] == 1
                break
            assert pc != 0x3FFF and not (action_window and pc == 0xE4A6
                and not (regenerated_interval and not gate_enabled)), (slot, 'Захват не достигнут', hex(pc))
            cpu.run()
        else:
            raise AssertionError(('Не достигнута запись PendingRecord', slot))
        captured_slot = (record - 0xA100) // 64
        assert visited == [0xA100 + 64 * index for index in range(captured_slot + 1)]
        assert (boundaries[-6:] if regenerated_interval else boundaries) == [0xAF43, 0xE14C, 0xE1B9, 0xE213, 0xE299, 0xE30F]
        captured_pointer = word(0x635C)
        consumer_result = {}
        if natural_interval or keyboard_path:
            # Продолжение того же CPU без замены PC/SP или PendingRecord между производителем и потребителем.
            entered_consumer = False
            previous_pc = 0xE366
            interval_calls = []
            for interval_steps in range(1000000):
                pc = cpu.registers[PC]
                if pc in (0xA880, 0xA8C8, 0xA8CF, 0xA8D2, 0xA8D5, 0xA8D8, 0xA8E0, 0xA8E8):
                    interval_calls.append(pc)
                if pc == 0x635B:
                    assert previous_pc == 0xA8E8 and not entered_consumer
                    assert word(0x635C) == captured_pointer
                    before_pool = bytes(memory[0xA100:0xA780])
                    old_flags = memory[record + 0x0C]
                    entered_consumer = True
                if entered_consumer and pc == 0xA8EB:
                    break
                assert pc not in (0x3FFF, 0x6054), (slot, 'Преждевременный выход', hex(pc))
                previous_pc = pc
                cpu.run()
            else:
                raise AssertionError(('Не достигнут естественный возврат потребителя', slot,
                                      hex(cpu.registers[PC]), hex(cpu.registers[SP]), memory.o7ffd))
            assert entered_consumer and cpu.registers[SP] == (0xBFFC if regenerated_interval else 0xBFFE)
            assert word(0x635C) == 0 and word(0xECA9) == 0xEF3B
            expected_pool = bytearray(before_pool)
            expected_pool[record - 0xA100 + 0x0B] = 0x1A
            expected_pool[record - 0xA100 + 0x0C] = old_flags | 1
            assert bytes(memory[0xA100:0xA780]) == expected_pool
            assert interval_calls == [0xA880, 0xA8C8, 0xA8CF, 0xA8D2, 0xA8D5, 0xA8D8, 0xA8E0, 0xA8E8]
            consumer_result = dict(natural_call_site=0xA8E8, natural_return=cpu.registers[PC],
                consumer_return_SP=cpu.registers[SP], interval_CPU_steps=interval_steps,
                interval_call_sites=interval_calls, captured_pointer_retained_until_consumer=True,
                PendingRecord_after=word(0x635C), LinkedIndex_after=memory[record + 0x0B],
                LinkFlags_after=memory[record + 0x0C], CursorA_after=word(0xECA9),
                AY_read_count=len(trace.ay_reads),
                pool_preserved_except_expected_consumer_fields=True)
        if apply_pending:
            # Отдельная обычная рамка потребителя, память после фактического захвата сохраняется.
            assert memory.o7ffd == 16
            before_pool = bytes(memory[0xA100:0xA780])
            old_link, old_flags = memory[record + 0x0B], memory[record + 0x0C]
            assert old_link == 0 and memory[record + 0x0A] == 0
            put(0xBFFE, 0x3FFF)
            cpu.registers[PC], cpu.registers[SP] = 0x635B, 0xBFFE
            consumer_pcs = []
            for _ in range(1000):
                if cpu.registers[PC] == 0x3FFF:
                    break
                consumer_pcs.append(cpu.registers[PC])
                cpu.run()
            else:
                raise AssertionError(('Потребитель PendingRecord не вернулся', slot))
            assert cpu.registers[SP] == 0xC000
            assert word(0x635C) == 0 and word(0xECA9) == 0xEF3B
            expected_pool = bytearray(before_pool)
            expected_pool[record - 0xA100 + 0x0B] = 0x1A
            expected_pool[record - 0xA100 + 0x0C] = old_flags | 1
            assert bytes(memory[0xA100:0xA780]) == expected_pool
            assert 0x6380 in consumer_pcs
            consumer_result = dict(PendingRecord_after=word(0x635C),
                LinkedIndex_after=memory[record + 0x0B], LinkFlags_after=memory[record + 0x0C],
                CursorA_after=word(0xECA9), real_indexed_delta_tail_executed=True,
                whole_record_pool_preserved_except_two_expected_bytes=True,
                consumer_return_PC=cpu.registers[PC], consumer_return_SP=cpu.registers[SP])
        profile = dict(slot=slot, record=record, captured_pointer=captured_pointer,
            visited_records=visited, preparation_boundaries=boundaries, CPU_steps=steps + 1,
            paging_writes=[list(item) for item in trace.writes if item[0] == 0x7FFD])
        if apply_pending or natural_interval or keyboard_path:
            profile['consumer'] = consumer_result
        if keyboard_interval:
            assert gate_enabled
            assert key_path == [0x6F1D, 0x7317, 0x63B6, 0x63CF, 0xA85C, 0xA859, 0xA85E]
            profile['key_path'] = key_path
            profile['keyboard_reads'] = trace.key_reads
        if regenerated_interval:
            assert gate_enabled and render_calls == 27
            expected_path = [0xA859, 0xA85E]
            for frame in range(1, 27):
                expected_path += [0x6F1D, 0x7317, 0x63B6]
                if frame == 26:
                    expected_path.append(0x63CF)
                expected_path += [0xA85C, 0xA859, 0xA85E]
            assert key_path == expected_path, (slot, key_path)
            assert len(budget_before_scan) == 26
            for item in budget_before_scan:
                assert item['ThirdValue'] == item['frame'] * 20 // 256
                assert item['Phase'] == (item['frame'] - 1) * 50 & 255
                assert item['regeneration_phase'] == item['frame'] * 20 & 255
            profile.update(render_calls=render_calls, budget_before_scan=budget_before_scan,
                initial_fixture_record=initial_record, captured_slot=captured_slot,
                gate_enable_frame=26, capture_frame=27, keyboard_read_count=len(trace.key_reads),
                keyboard_trace_sha256=sha256(json.dumps(trace.key_reads).encode('ascii')).hexdigest())
            # Повторяющиеся переключения страниц сохраняются счётчиком и хешем вместо большого журнала.
            paging_writes = profile.pop('paging_writes')
            profile.update(paging_write_count=len(paging_writes),
                paging_writes_sha256=sha256(json.dumps(paging_writes).encode('ascii')).hexdigest())
        profiles.append(profile)
    result = dict(passed=True, profiles=profiles, working_slot_count=25,
        original_OBJECT3D_sha256=sha256(objects).hexdigest(),
        start=0xE020, stop_after_write_at=0xE366, all_preparatory_children_executed=True,
        captured_pointer_matches_selected_slot=True,
        fixture_Gate=0, fixture_reference_xy=[0x77, 0x2B], fixture_vector=[0, 0, 0x1000],
        fixture_model_offset=0, fixture_angles=[0, 0, 0], fixture_record_other_fields_zero=True,
        fixture_scene_basis_diagonal=0x7F,
        original_end_marker_8080_retained=True,
        ApplyPendingRecordLink_executed=False, full_frame_after_capture_executed=False,
        all_geometries_and_matrices_exhausted=False, natural_enable_event_proved=False,
        CPU_execution=True, IRQ_execution=False, assembly_executed=False, native_execution=False)
    report_name = 'ActionCaptureAllRecordSlotsVerification.json'
    if apply_pending:
        result.update(ApplyPendingRecordLink_executed=True, segmented_consumer_call=True,
            consumer_entry=0x635B, consumer_return=0x3FFF,
            real_ApplyIndexedDelta_executed_for_fixture_ClassCode_0=True,
            remaining_frame_between_producer_and_consumer_executed=False,
            complete_UpdateFrame_consumer_call_context_proved=False)
        report_name = 'ActionCaptureAndApplyAllSlotsVerification.json'
    if natural_interval:
        result.pop('stop_after_write_at')
        result.update(start=0xA87D, ApplyPendingRecordLink_executed=True,
            capture_write_at=0xE366, stop=0xA8EB,
            segmented_consumer_call=False, natural_consumer_return=0xA8EB,
            remaining_frame_between_producer_and_consumer_executed=True,
            original_CONTROL_bank1_loaded=True, non_AY_input_ports_return_FF=True,
            AY_input_reads_current_register_latch=True,
            complete_UpdateFrame_entry_and_tail_executed=False,
            full_game_reachability_proved=False)
        report_name = 'ActionCaptureNaturalConsumerIntervalVerification.json'
    if keyboard_interval:
        result.pop('stop_after_write_at')
        result.pop('fixture_Gate')
        result.update(start=0xA8D8, stop=0xA8EB, capture_write_at=0xE366,
            original_initial_Gate=1, fixture_initial_ThirdValue=2, fixture_initial_Phase=250,
            fixture_initial_return=0xA85C, keyboard_port=0xFDFE, keyboard_value=0xFE,
            keyboard_released_after_Gate_write=True,
            actual_key_handler_and_line_rasterizers_executed=True,
            UpdateFrame_tail_MainLoop_and_next_frame_prefix_executed=True,
            PC_SP_and_Gate_not_replaced_between_enable_capture_and_consumer=True,
            ApplyPendingRecordLink_executed=True, original_CONTROL_bank1_loaded=True,
            natural_enable_event_proved=True, initial_budget_regeneration_executed=False,
            initial_boot_and_full_game_reachability_proved=False,
            all_geometries_and_matrices_exhausted=False)
        report_name = 'ActionKeyboardToCaptureConsumerVerification.json'
    if regenerated_interval:
        result.pop('stop_after_write_at')
        result.pop('fixture_Gate')
        result.pop('captured_pointer_matches_selected_slot')
        result.update(start=0xA859, stop=0xA8EB, capture_write_at=0xE366,
            original_initial_Gate=1, original_initial_ThirdValue=0, original_initial_Phase=0,
            original_initial_regeneration_phase=0, original_PhaseStep=50, original_regeneration_step=20,
            keyboard_port=0xFDFE, keyboard_value=0xFE, keyboard_released_after_Gate_write=True,
            actual_key_handler_and_line_rasterizers_executed=True,
            completed_frames_before_capture=26, capture_frame=27,
            original_spawn_planner_executed=True, spawned_records_not_suppressed=True,
            captured_pointer_matches_actual_current_record=True,
            captured_record_not_required_to_equal_initial_fixture_record=True,
            all_original_fixture_records_captured=all(x['record'] == x['initial_fixture_record'] for x in profiles),
            PC_SP_Gate_budget_and_phases_not_replaced_after_start=True,
            ApplyPendingRecordLink_executed=True, original_CONTROL_bank1_loaded=True,
            natural_enable_event_proved=True, initial_budget_regeneration_executed=True,
            initial_boot_and_full_game_reachability_proved=False)
        report_name = 'ActionRegeneratedKeyboardCaptureConsumerVerification.json'
    (ROOT / 'Tools/Disasm/Reports' / report_name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


if __name__ == '__main__':
    result = check()
    print('Успешный захват рабочих слотов:', result['working_slot_count'])
