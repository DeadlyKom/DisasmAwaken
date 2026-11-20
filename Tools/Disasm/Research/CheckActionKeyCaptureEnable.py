"""Клавиатурный префикс до разрешения захвата, без подмены обработчиков.

Документация ../../../Docs/ActionPairedAimLines.md#диспетчер-клавиш-до-разрешения-захвата
"""
from hashlib import sha256
import json

from CheckActionParameterActivation import flat_action
from CheckArchiveEngineSource import ROOT
from CheckMusic import Simulator, get_registers
from CheckMusicGateTicks import Memory
from skoolkit.simutils import PC, SP


class Inputs:
    def __init__(self):
        self.reads = []

    def read_port(self, registers, port, offset=0):
        value = 0xFE if port == 0xFDFE else 0xFF
        self.reads.append((port, value))
        return value


def scan_prefix(cpu, ports):
    """Исходный префикс до восстановления рамки либо успешной записи Gate."""
    cpu.registers[:] = get_registers({'PC': 0x6F1D, 'SP': 0xBFFE}, None, False)
    ports.reads.clear()
    entered_handler = entered_child = False
    for _ in range(1000):
        pc = cpu.registers[PC]
        entered_handler |= pc == 0x7317
        entered_child |= pc == 0x63B6
        if entered_handler and pc in (0x6F28, 0x63D2):
            break
        cpu.run()
    else:
        raise AssertionError('Не достигнут возврат префикса либо запись Gate')
    assert entered_handler and entered_child
    assert ports.reads == [(port, 0xFE if port == 0xFDFE else 0xFF)
                          for port in (0xFDFE, 0xFEFE, 0xBFFE, 0xBFFE, 0x7FFE, 0x7FFE, 0xFDFE)]


def check():
    original = flat_action()
    assert (original[0x7318], original[0x63B7], original[0x63B9], original[0xE310]) == (0, 0, 50, 1)
    assert original[0x9D58:0x9D5A] == [0xFD, 1]
    assert original[0x7023:0x7025] == [0x17, 0x73]
    assert original[0x731A:0x731D] == list(bytes.fromhex('CAB663'))
    assert original[0x63BE] == 0x3A
    third_address = original[0x63BF] | original[0x63C0] << 8
    profiles = []
    for third in range(256):
        memory = Memory(original)
        memory[third_address] = third
        memory[0xBFFE:0xC000] = [0xFF, 0x3F]
        cpu = Simulator(memory)
        ports = Inputs()
        cpu.set_tracer(ports)
        calls = []
        for request in range(1, 7):
            scan_prefix(cpu, ports)
            enabled = request == 6 and third >= 2
            assert memory[0x63B7] == (50 * request) & 255
            assert memory[0xE310] == (0 if enabled else 1)
            assert memory[third_address] == third - (2 if enabled else 0)
            assert cpu.registers[PC] == (0x63D2 if enabled else 0x6F28)
            assert cpu.registers[SP] == (0xBFF4 if enabled else 0xBFFE)
            calls.append(dict(request=request, phase=memory[0x63B7], Gate=memory[0xE310],
                              stop=cpu.registers[PC], SP=cpu.registers[SP]))
        profiles.append(dict(initial_ThirdValue=third, final_ThirdValue=memory[third_address],
                             capture_enabled=third >= 2))
    result = dict(passed=True, profiles=profiles, input_port=0xFDFE, input_mask=1,
        input_value=0xFE, handler_index=6, original_handler_address=0x7317,
        original_child_address=0x63B6, original_Mode=0, original_Phase=0, original_PhaseStep=50,
        original_Gate=1, ThirdValue_address=third_address, original_ThirdValue=original[third_address],
        initial_ThirdValue_varied_by_fixture=True, ThirdValue_profiles=256, dispatcher_prefix_calls=1536,
        actual_Gate_enable_writes=254, original_zero_budget_does_not_enable_capture=True,
        shared_phase_after_requests=[row['phase'] for row in calls], enable_request=6,
        rejected_initial_ThirdValues=[0, 1], enabled_initial_ThirdValue_inclusive=[2, 255],
        stop_before_line_rasterization=True, early_returns_restore_actual_scan_frame=True,
        original_handler_and_child_instructions_executed=True,
        new_scan_register_frame_supplied_each_request=True,
        parameter_activation_and_full_keyboard_scan_executed=False,
        full_game_reachability_proved=False, CPU_execution=True, IRQ_execution=False,
        assembly_executed=False, native_execution=False,
        current_Action_image_sha256=sha256(bytes(original)).hexdigest())
    (ROOT / 'Tools/Disasm/Reports/ActionKeyCaptureEnableVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


def check_regeneration_sequence():
    """Восстановление из нуля, ../../../Docs/ActionPairedAimLines.md#восстановление-запаса-перед-запросом."""
    original = flat_action()
    assert (original[0xA8B3], original[0xA8B5], original[0xA8BC]) == (0, 20, 0)
    assert (original[0x7318], original[0x63B7], original[0x63B9], original[0xE310]) == (0, 0, 50, 1)
    memory = Memory(original)
    memory[0xBFFE:0xC000] = [0xFF, 0x3F]
    cpu = Simulator(memory)
    ports = Inputs()
    cpu.set_tracer(ports)
    iterations = []
    for iteration in range(1, 27):
        # Исполнение исходных порогов кадра и восстановления, остановка до UpdateObjects.
        cpu.registers[:] = get_registers({'PC': 0xA883, 'SP': 0xBFFE}, None, False)
        for _ in range(1000):
            if cpu.registers[PC] == 0xA8C8:
                break
            assert cpu.registers[PC] != 0x6054, 'Исходные пороги направили выполнение в шумовой выход'
            cpu.run()
        else:
            raise AssertionError('Не достигнут конец участка восстановления')
        expected_budget = (20 * iteration) // 256
        assert memory[0xA8B3] == (20 * iteration) & 255
        assert memory[0xA8BC] == expected_budget
        assert memory[0xE310] == 1
        before_request = memory[0xA8BC]
        scan_prefix(cpu, ports)
        enabled = iteration == 26
        assert memory[0x63B7] == (50 * iteration) & 255
        assert memory[0xE310] == (0 if enabled else 1)
        assert memory[0xA8BC] == expected_budget - (2 if enabled else 0)
        assert cpu.registers[PC] == (0x63D2 if enabled else 0x6F28)
        iterations.append(dict(iteration=iteration, regeneration_phase=memory[0xA8B3],
            request_phase=memory[0x63B7], ThirdValue_before_request=before_request,
            ThirdValue_after_request=memory[0xA8BC], Gate=memory[0xE310]))
    result = dict(passed=True, iterations=iterations, initial_ThirdValue=0,
        initial_Phase=0, initial_regeneration_phase=0, original_request_step=50,
        original_regeneration_step=20, ThirdValue_directly_assigned_by_fixture=False,
        Gate_directly_assigned_by_fixture=False, first_enable_iteration=26,
        real_UpdateFrame_thresholds_and_regeneration_executed=True,
        real_keyboard_dispatcher_handler_and_child_executed=True,
        segmented_execution=True, segments=[[0xA883, 0xA8C8], [0x6F1D, 0x6F28, 0x63D2]],
        omitted_UpdateObjects_motion_and_remaining_frame=True,
        parameter_activation_and_step_changes_exhausted=False,
        full_game_reachability_proved=False, CPU_execution=True,
        IRQ_execution=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ActionRegeneratedCaptureEnableVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


if __name__ == '__main__':
    report = check()
    print('Префиксов диспетчера:', report['dispatcher_prefix_calls'],
          'записей Gate=0:', report['actual_Gate_enable_writes'])
