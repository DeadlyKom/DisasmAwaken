"""Достигнутый выход из полёта, сто шумовых кадров и первый кадр станции.

Документация: ../../../Docs/ActionNoiseExit.md#шумовое-продолжение-достигнутого-поражения
"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import argparse
import json
from pathlib import Path

import CheckActionNoiseExit as noise
import CheckReachedFlightAimKey as reached_flight
from CheckActionRecordTail import RECORDS_START, RECORD_COUNT, RECORD_SIZE, TAIL_OFFSET
from CheckActionRefreshDiskPath import RefreshProbe
from CheckAwakenBasicRun import BasicLoadMemory, BasicReadPorts
from CheckBootBankFileReads import watch_addresses
from CheckControlsLegacySectorRead import run_with_rom
from CheckMusic import Simulator, PC, SP
from CheckStationFlightCycle import run_to, payload, ENTRIES
from CheckStationMapStackOrigin import observer_controls
from skoolkit.simutils import IFF, IM, R, T


ROOT = Path(__file__).resolve().parents[3]


def continue_station(cpu, ports):
    """Исходный прямой загрузчик и первый кадр станции, без подстановки файлов."""
    memory, registers = cpu.memory, cpu.registers
    assert registers[PC] == 0x4000
    basic = bytes(memory[0:16384])
    dos = (ROOT / 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    assert sha256(dos).hexdigest() == 'e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13'
    assert sha256(ports.disk).hexdigest() == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    attempts_before = len(ports.attempts)
    controller = dict(track=ports.track, side=ports.side, sector=ports.sector,
                      cursor=ports.cursor, status=ports.status)
    cpu.set_tracer(ports)

    def set_rom(image):
        memory.memory[0] = image

    # Проверка первоначального запроса до входа в реальную службу TR-DOS.
    run_to(cpu, 0x3D13)
    assert memory.o7ffd == 0x18 and registers[SP] == 0x5FFD
    assert bytes(memory[0x5CDD:0x5CE6]) == b'STATIONFC'
    assert bytes(memory[0x5FFD:0x5FFF]) == b'\x00\x63'
    visited_dos, _ = run_with_rom(cpu, basic, dos, set_rom, 0x6300, step_limit=5500000)
    fresh = payload(4)
    assert registers[SP] == 0x5FFF and bytes(memory[0x6000:65536]) == fresh
    context = bytes(memory[0x983B:0x9A3B])
    assert context == fresh[0x383B:0x3A3B]
    station_reads = ports.attempts[attempts_before:].copy()
    first = ENTRIES[4]['offset'] // 256
    sectors = [(index // 16, index % 16 + 1) for index in range(first, first + 160)]
    following = first + 160
    assert [row for row in station_reads if row[0]] == sectors + [(following // 16, following % 16 + 1)]
    # Исходная инициализация загруженной станции продолжается до её первого кадра.
    set_rom(basic)
    run_with_rom(cpu, basic, dos, set_rom, 0x9A59, step_limit=5500000)
    cpu.run(0x9A59, 0x9A81, interrupts=True)
    assert (registers[PC], registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 0x10)
    return dict(passed=True, controller_at_loader_entry=controller,
        FDC_state_copied_from_reached_flight=True, FDC_track_not_reset=True,
        mouse_input_ports=ports.continuation_mouse_values,
        keyboard_released_after_noise_exit=True,
        dos_rom_sha256=sha256(dos).hexdigest(), TRDOS_entry_visits=dict(visited_dos),
        station_file_sector_reads=station_reads, station_data_sectors=160,
        read_ahead_sectors=1, complete_station_payload_equal=True,
        station_context_from_original_file_bytes=len(context),
        station_context_sha256=sha256(context).hexdigest(),
        all_subsequent_sector_reads=ports.attempts[attempts_before:],
        first_station_frame_completed=True, final_PC=registers[PC],
        final_SP=registers[SP], final_page=memory.o7ffd, final_T=registers[T],
        TRDOS_calls_substituted=False, files_injected=False, modeled_FDC=True,
        native_execution=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--initial-r-bit7', type=int, choices=(0, 1), default=0)
    args = parser.parse_args()
    captured = []

    def capture(cpu, event):
        # Снимок только после действительного перехода, игровые поля не задаются.
        assert not captured and cpu.registers[PC] == 0x6054
        memory = BasicLoadMemory()
        for destination, source in zip(memory.banks, cpu.memory.banks):
            destination[:] = source
        memory.roms = tuple(list(rom) for rom in cpu.memory.roms)
        memory.out7ffd(cpu.memory.o7ffd)
        continuation = Simulator(memory, config={'frame_duration': cpu.frame_duration,
                                                'int_active': cpu.int_active})
        continuation.registers[:] = cpu.registers[:]
        memory.registers = continuation.registers
        assert continuation.registers == cpu.registers
        assert all(a == b for a, b in zip(memory.banks, cpu.memory.banks))
        assert bytes(memory[0:65536]) == bytes(cpu.memory[0:65536])
        # Ответ устройства берётся у достигнутого трассировщика, не из новой AY-фикстуры.
        ay_input = cpu.tracer.read_port(cpu.registers, 0xFFFD)
        assert ay_input == 255
        # Контроллер сохраняет цилиндр, сектор, буфер и прочие исходные состояния.
        mouse_values = {port: cpu.tracer.read_port(cpu.registers, port)
                        for port in (0xFADF, 0xFBDF, 0xFFDF)}

        class StationPorts(BasicReadPorts):
            def read_port(self, registers, port, offset=0):
                if registers[PC] >= 0x4000 and port in mouse_values:
                    return mouse_values[port]
                return super().read_port(registers, port, offset)

        disk_ports = StationPorts(memory)
        for key, value in vars(cpu.tracer).items():
            if key != 'memory':
                setattr(disk_ports, key, deepcopy(value))
        assert all(getattr(disk_ports, key) == value for key, value in vars(cpu.tracer).items()
                   if key != 'memory')
        disk_ports.continuation_mouse_values = mouse_values
        captured.append((continuation, dict(event), ay_input, disk_ports))

    refresh = RefreshProbe(args.initial_r_bit7)
    loader = reached_flight.parent.check_intro_transition

    def observe_basic(*args, **kwargs):
        assert 'basic_cpu_probe' not in kwargs
        return loader(*args, **kwargs, basic_cpu_probe=refresh.attach)

    reached_flight.parent.check_intro_transition = observe_basic
    try:
        reached = reached_flight.check(steer_negative_xy=True, on_mode_exit=capture)
    finally:
        reached_flight.parent.check_intro_transition = loader
    assert reached['passed'] and len(captured) == 1
    cpu, event, ay_input, disk_ports = captured[0]
    memory, registers = cpu.memory, cpu.registers
    expected_exit = (0xA91D, 86) if args.initial_r_bit7 else (0xA95A, 106)
    assert (event['source_PC'], event['frame']) == expected_exit
    assert not refresh.events and registers[R] >> 7 == args.initial_r_bit7
    assert (registers[PC], registers[SP], memory.o7ffd, registers[IM], registers[IFF]) == (
        0x6054, 0xBFFC, 0x10, 1, 0)
    initial_registers = registers.copy()
    initial_frames = int.from_bytes(memory[0x5C78:0x5C7B], 'little')
    flight_context = bytes(memory[0x9BBD:0x9DBD])
    class ContinuationPorts(noise.NoiseMatrix):
        def __init__(self):
            super().__init__(cpu, 100)
            self.all_reads = Counter()

        def read_port(self, registers, port):
            self.all_reads[port] += 1
            if port == 0xFFFD:
                return ay_input
            return super().read_port(registers, port)

    ports = ContinuationPorts()
    cpu.set_tracer(ports)
    previous_period = noise.PERIOD
    frames, irq_paths = [], []
    tails = {RECORDS_START + RECORD_SIZE * record + offset
             for record in range(RECORD_COUNT) for offset in range(TAIL_OFFSET, RECORD_SIZE)}
    tail_banks = dict.fromkeys(tails | {address + 0x4000 for address in tails}, 2)
    tail_before = bytes(memory.banks[2][address - 0x8000] for address in sorted(tails))
    tail_events = []
    low_sp = registers[SP]
    try:
        # Сохраняется период достигнутой машины, временная фаза T не сбрасывается.
        noise.PERIOD = cpu.frame_duration
        for frame in range(1, 101):
            previous_iy = 0x5C3A if frame == 1 else next_iy
            irq_pcs = set()
            with watch_addresses(cpu, tail_banks, tail_banks) as accesses:
                seed, next_iy, frame_sp, increment = noise.irq_noise_frame(
                    cpu, previous_iy, observe_irq=irq_pcs.add)
            assert seed >> 7 == args.initial_r_bit7
            for operation, address, pc in accesses:
                tail_events.append(dict(frame=frame, operation=operation, address=address, PC=pc))
            low_sp = min(low_sp, frame_sp)
            frames.append(dict(frame=frame, seed=seed, IRQ_IY=previous_iy,
                               next_IY=next_iy, lowest_SP=frame_sp,
                               FRAMES_wrap_increment=increment))
            irq_paths.append(irq_pcs)
        run_to(cpu, 0xAAC4)
    finally:
        noise.PERIOD = previous_period
    assert ports.reads == [255] * 99 + [254]
    assert ports.space_reads > 0
    # Для AY сохраняется ответ родительской модели, остальные входы клавиатурные.
    assert all(port & 255 == 0xFE or port == 0xFFFD for port in ports.all_reads), dict(ports.all_reads)
    assert (registers[SP], memory.o7ffd, registers[IFF]) == (0xBFFC, 0x10, 0)
    final_frames = int.from_bytes(memory[0x5C78:0x5C7B], 'little')
    # Без переполнения младшего слова каждая исходная IRQ прибавляет ровно единицу.
    assert initial_frames & 65535 <= 65535 - 100
    assert final_frames == (initial_frames + 100) & 0xFFFFFF
    assert not any(row['FRAMES_wrap_increment'] for row in frames)
    assert bytes(memory[0x9BBD:0x9DBD]) == flight_context
    tail_after = bytes(memory.banks[2][address - 0x8000] for address in sorted(tails))
    assert tail_after == tail_before
    expected_tail = dict(frame=36, operation='read', address=0xA72C, PC=0x3870)
    if args.initial_r_bit7:
        assert tail_events == [expected_tail]
        assert frames[34]['seed'] == 0x95 and frames[35]['IRQ_IY'] == 0xA72B
        assert bytes(memory.roms[1][0x3870:0x3874]) == bytes.fromhex('FD CB 01 66')
        assert memory.banks[2][0x272C] == 0
    else:
        assert not tail_events
    loader = bytes(memory.banks[1][0x1CA9:0x1DA9])
    run_to(cpu, 0x4000)
    assert registers[SP] == 0xBFFC and memory.o7ffd == 0x11
    assert bytes(memory.banks[5][:256]) == loader
    paging = [value for port, value in ports.writes if port == 0x7FFD]
    assert paging == [0x11, 0x10] * 101 + [0x11]
    result = dict(passed=True, original_disk_sha256=reached['original_disk_sha256'],
        control_flow_sha256=reached['control_flow_sha256'],
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        reached_flight_producer_sha256=sha256((Path(__file__).with_name('CheckReachedFlightAimKey.py')).read_bytes()).hexdigest(),
        noise_helper_sha256=sha256((Path(__file__).with_name('CheckActionNoiseExit.py')).read_bytes()).hexdigest(),
        reached_exit=event, reached_flight_frames=reached['visited_flight_frame_starts'],
        snapshot_registers_and_all_banks_equal=True,
        initial_T=initial_registers[T], final_T=registers[T],
        initial_refresh_provenance=refresh.checkpoints,
        refresh_at_noise_entry=initial_registers[R], executed_LD_R_A_before_noise=refresh.events,
        period=cpu.frame_duration, pulse=cpu.int_active,
        ROM1_sha256=sha256(bytes(memory.roms[1])).hexdigest(),
        initial_FRAMES=initial_frames, final_FRAMES=final_frames,
        flight_context_preserved_during_noise=True,
        flight_context_sha256=sha256(flight_context).hexdigest(),
        noise_frames=frames, IRQ_instruction_PC_union=sorted(set.union(*irq_paths)),
        record_tails=dict(physical_bank=2, watched_bytes=len(tails), observed_accesses=tail_events,
            values_preserved=True, initial_sha256=sha256(tail_before).hexdigest(),
            observer_controls=observer_controls(bytes(memory.roms[1]), tail_banks)),
        lowest_SP=low_sp, general_keyboard_reads=ports.reads,
        ROM_space_reads=ports.space_reads, paging=paging,
        input_port_reads=[dict(port=port, count=count) for port, count in sorted(ports.all_reads.items())],
        AY_input_reads=ports.all_reads[0xFFFD], AY_input_value=ay_input,
        AY_reads_match_parent_constant_input_model=True,
        relocated_loader_sha256=sha256(loader).hexdigest(),
        final_PC=registers[PC], final_SP=registers[SP], final_page=memory.o7ffd,
        threshold_and_game_fields_injected=False, T_reset=False,
        IRQ_executed=True, HALT_skipped=False,
        BASIC_and_TRDOS_model_limits_same_as_parent=True,
        relocated_loader_executed=True, full_station_reload_proved=True,
        assembly_executed=False, native_execution=False)
    result['station_reload'] = continue_station(cpu, disk_ports)
    name = ('ReachedHighRefreshNoiseContinuationVerification.json' if args.initial_r_bit7
            else 'ReachedMissileNoiseContinuationVerification.json')
    target = ROOT / 'Tools/Disasm/Reports' / name
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, noise_frames=len(frames), period=cpu.frame_duration,
        initial_FRAMES=initial_frames, final_FRAMES=final_frames,
        station_frame_PC=registers[PC], station_frame_SP=registers[SP],
        station_frame_page=memory.o7ffd), ensure_ascii=False))


if __name__ == '__main__':
    main()
