"""Клавиатурный запрос после исходного загрузчика ACTION, без подстановки сцены.

Документация ../../../Docs/ActionPairedAimLines.md#параметры-после-загрузчика-action
"""
from hashlib import sha256
import json

from TraceFlight import ROOT, D, F, H, L, PC, Ports, main as trace_flight


def check():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    action = (ROOT / 'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    entry = next(row for row in manifest['entries'] if row['slot'] == 17)
    assert action == disk[entry['offset']:entry['offset'] + len(action)]
    frames, applications, handlers, enables, captures, consumers = [], [], [], [], [], []
    state = dict(held=True, gate_store_pending=False)
    read_records = {}
    capture_coordinate_entries = []
    depth_rejections = []
    expected_next_pc = None

    class Keys(Ports):
        def read_port(self, registers, port):
            if registers[PC] == 0x6F34 and port == 0xFDFE and state['held']:
                return 0xFE
            return super().read_port(registers, port)

    def observe(frame, memory, registers):
        nonlocal expected_next_pc
        pc = registers[PC]
        if expected_next_pc is not None:
            assert pc == expected_next_pc
            expected_next_pc = None
        if pc == 0xAC5D:
            assert memory.o7ffd & 7 == 0
            applications.append(dict(frame=frame,
                parameter_bytes=list(memory[address] for address in range(0x9BA4, 0x9BB3))))
        if pc == 0xA85E:
            frames.append(dict(frame=frame + 1, Phase=memory[0x63B7],
                PhaseStep=memory[0x63B9], ThirdValue=memory[0xA8BC],
                regeneration_phase=memory[0xA8B3], regeneration_step=memory[0xA8B5],
                Gate=memory[0xE310]))
        if pc == 0x63B6:
            handlers.append(dict(frame=frame, Phase_before=memory[0x63B7],
                ThirdValue_before=memory[0xA8BC]))
        if pc == 0x63CF:
            assert state['held'] and memory[0xE310] == 1
            enables.append(dict(frame=frame, Phase_after=memory[0x63B7],
                ThirdValue_after=memory[0xA8BC]))
            state.update(held=False, gate_store_pending=True)
        if state['gate_store_pending'] and pc == 0x63D2:
            assert memory[0xE310] == 0
            state['gate_store_pending'] = False
        if memory.o7ffd & 7 == 0 and pc == 0xE366:
            captures.append(dict(frame=frame))
        if memory.o7ffd & 7 == 0 and pc == 0xE0E4:
            address = registers[H] * 256 + registers[L]
            first_word = memory[address] | memory[address + 1] << 8
            read_records.setdefault(frame, []).append((address, first_word))
        if memory.o7ffd & 7 == 0 and pc == 0xE30F:
            capture_coordinate_entries.append(dict(frame=frame, Gate=memory[0xE310]))
        if memory.o7ffd & 7 == 0 and pc == 0xE1A2:
            assert bytes(memory[pc + offset] for offset in range(3)) == bytes.fromhex('FAE2E0')
            assert registers[D] & 128 and registers[F] & 128
            depth_rejections.append(dict(frame=frame, record=read_records[frame][-1][0],
                depth_high=registers[D], branch=pc, target=0xE0E2))
            expected_next_pc = 0xE0E2
        if pc == 0x635B:
            pointer = memory[0x635C] | memory[0x635D] << 8
            consumers.append(dict(frame=frame, PendingRecord=pointer))

    trace = trace_flight(['--frames', '9'], ports_factory=Keys,
        instruction_observer=observe, save_reports=False)
    assert trace['reason'] == 'requested_frame_entries'
    assert len(frames) == 9 and len(applications) == 1
    parameters = applications[0]['parameter_bytes']
    assert applications[0]['frame'] == 0 and (parameters[4], parameters[5]) == (70, 60)
    assert frames[0] == dict(frame=1, Phase=0, PhaseStep=70, ThirdValue=46,
        regeneration_phase=0, regeneration_step=60, Gate=1)
    assert handlers == [dict(frame=frame, Phase_before=(frame - 1) * 70,
        ThirdValue_before=46) for frame in range(1, 5)]
    assert enables == [dict(frame=4, Phase_after=24, ThirdValue_after=44)]
    assert frames[4]['Gate'] == 0 and frames[4]['ThirdValue'] == 44
    assert not captures and len(consumers) == 8 and all(row['PendingRecord'] == 0 for row in consumers)
    # Проверка причин отказа, неактивные слоты и один созданный объект до координатного допуска.
    expected_records = [(0xA100 + index * 64, 0x8000) for index in range(25)] + [(0xA740, 0x8080)]
    assert set(read_records) == set(range(1, 9))
    assert all(read_records[frame] == expected_records for frame in range(1, 8))
    assert read_records[8] == [(0xA100, 0)] + expected_records[1:]
    assert not capture_coordinate_entries
    assert len(depth_rejections) == 1 and depth_rejections[0]['frame'] == 8
    assert depth_rejections[0]['record'] == 0xA100 and expected_next_pc is None
    assert not state['held'] and not state['gate_store_pending']
    result = dict(passed=True, method='original_ACTION_loader_then_eight_frames_with_keyboard_input',
        original_disk_sha256=sha256(disk).hexdigest(), original_ACTION_sha256=sha256(action).hexdigest(),
        start=0x6000, stop_at_ninth_frame_entry=0xA85E,
        frames=frames, parameter_applications=applications, handlers=handlers,
        enable_events=enables, capture_events=captures, consumer_entries=consumers,
        render_record_prefixes=[dict(frame=frame, first_address=rows[0][0], stride=64,
            first_words_hex=b''.join(word.to_bytes(2, 'little') for _, word in rows).hex())
            for frame, rows in sorted(read_records.items())],
        inactive_record_prefixes_verified=199, active_record_prefixes_verified=1, end_markers_verified=8,
        depth_rejections=depth_rejections,
        capture_coordinate_entry_count=len(capture_coordinate_entries),
        no_capture_cause='inactive_slots_then_frame_8_spawned_object_rejected_by_negative_depth',
        keyboard_port=0xFDFE, keyboard_value=0xFE, keyboard_released_at_enable=True,
        memory_and_registers_not_modified_by_observer=True,
        scene_budget_and_phases_not_supplied_by_fixture=True,
        actual_parameter_application_executed=True,
        TRDOS_stub=True, original_TRDOS_ROM_executed=False,
        IRQ_acceptance_enabled_by_TraceFlight=True,
        external_ports_follow_TraceFlight_defaults=True,
        capture_success_proved=False, full_game_reachability_proved=False,
        CPU_steps=trace['steps'], disk_loads=trace['loads'],
        assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ActionBootAimRequestVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


if __name__ == '__main__':
    result = check()
    print('ACTION, запрос на кадре', result['enable_events'][0]['frame'],
          'успешных захватов', len(result['capture_events']))
