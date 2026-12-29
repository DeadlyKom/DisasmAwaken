"""Переход в полёт после выбора и успешной покупки корабля мышью.

Документация: ../../../Docs/StationTransportTradeTables.md#вылет-после-покупки-софиста
"""
from collections import Counter
from hashlib import sha256
import json
from functools import partial
import sys
from unittest.mock import patch

from CheckBootBankFileReads import run_with_rom, watch_addresses
from CheckDepartureTransportFields import FIELDS
from CheckShipRepurchaseMouseOrigin import check, ROOT
from CheckStationTradeSavedTailMouse import owner_at, word
from skoolkit.simutils import PC, SP


class StationExitReached(Exception):
    pass


def continue_to_flight(cpu, mouse, basic, dos, set_rom, *, ship=1, capacity=90):
    memory, registers = cpu.memory, cpu.registers
    assert (registers[PC], registers[SP], memory.o7ffd) == (0x9A81, 0x5FFF, 0x10)
    assert (memory[0x9849], memory[0x9851], word(memory, 0x984E)) == (ship, capacity, 0)
    watched = dict.fromkeys(FIELDS, 2)
    cells = [(x, y) for y in range(4, 192, 8) for x in range(4, 256, 8)
             if memory[0x8600 + 32 * (y // 8) + x // 8] and owner_at(memory, x, y) == 8]
    assert cells
    x, y = cells[len(cells) // 2]
    mouse.x, mouse.y = x // 2, (-y // 2) & 255
    opcodes = tuple(cpu.opcodes)
    steps = 0

    def trace(operation):
        def guarded():
            nonlocal steps
            if registers[PC] == 0x4200:
                raise StationExitReached
            steps += 1
            assert steps < 2000000, hex(registers[PC])
            return operation()

        return guarded

    frames = []
    with watch_addresses(cpu, watched, watched) as station_reads:
        cpu.opcodes[:] = [trace(operation) for operation in opcodes]
        try:
            for buttons in (255, 253, 255, 255, 255, 255) * 3:
                mouse.buttons = buttons
                mouse.release_after_samples, mouse.button_samples = None, []
                steps = 0
                try:
                    cpu.run(0x9A81, 0x9A81, interrupts=True)
                except StationExitReached:
                    frames.append(dict(buttons=buttons, PC=registers[PC], instructions=steps))
                    break
                frames.append(dict(buttons=buttons, PC=registers[PC], instructions=steps))
                assert (registers[SP], memory.o7ffd) == (0x5FFF, 0x10)
            else:
                raise AssertionError(('Не достигнут загрузчик', frames))
        finally:
            cpu.opcodes[:] = opcodes
    assert not station_reads
    passed_state = bytes(memory[0x4000:0x4200])
    assert passed_state[14:16] == bytes((ship, 255)) and passed_state[22] == capacity
    assert passed_state[19:21] == bytes(2)
    mouse.buttons = 255
    disk_reads_from = len(mouse.attempts)
    destination = dict.fromkeys((0x9BCB, 0x9BCC, 0x9BD0, 0x9BD1, 0x9BD3), 2)
    with watch_addresses(cpu, destination, destination) as load_accesses:
        run_with_rom(cpu, basic, dos, set_rom, 0x6000, step_limit=5000000)
    assert bytes(memory[0x9BBD:0x9DBD]) == passed_state
    assert all(('write', address, 0x4240) in load_accesses for address in destination)
    run_with_rom(cpu, basic, dos, set_rom, 0xA85E, step_limit=8000000)
    assert (registers[SP], memory.o7ffd) == (0xBFFC, 0x10)
    assert (memory[0x9BCB], memory[0x9BD3], word(memory, 0x9BD0)) == (ship, capacity, 0)
    initial_speed = word(memory, 0xA78F)
    assert initial_speed == 20
    speeds = []
    read_port = mouse.read_port

    def increase_speed(registers, port, offset=0):
        value = read_port(registers, port, offset)
        return value & 0xFE if port == 0x7FFE else value

    try:
        with patch.object(mouse, 'read_port', increase_speed):
            cpu.set_tracer(mouse)
            for _ in range(24):
                cpu.run(0xA85E, 0xA85E, interrupts=True)
                assert (registers[SP], memory.o7ffd) == (0xBFFC, 0x10)
                assert (memory[0x9BCB], memory[0x9BD3]) == (ship, capacity)
                speeds.append(word(memory, 0xA78F))
                assert word(memory, 0x7693) == 136
    finally:
        cpu.set_tracer(mouse)
    # При скорости 132 следующий кандидат 140 отклоняется целиком.
    assert speeds == [initial_speed + 8 * min(n, 14) for n in range(1, 25)], speeds
    return dict(passed=True, frames_to_loader=frames, launch_button_pixels=[x, y],
                station_transport_addresses_watched=FIELDS, station_transport_accesses=station_reads,
                restored_context_sha256=sha256(passed_state).hexdigest(),
                original_restore_operands=[dict(kind=kind, address=address, PC=pc, count=count)
                    for (kind, address, pc), count in sorted(Counter(load_accesses).items())],
                disk_reads=mouse.attempts[disk_reads_from:], selected_ship=ship, capacity=capacity, credits=0,
                initial_speed=initial_speed, speed_after_each_frame=speeds, speed_limit=136,
                station_launch_via_mouse=True, speed_key_via_port=True,
                PC_and_SP_assigned_by_game=True, simulated_controller_with_original_ROM=True)


if __name__ == '__main__':
    all_rows = sys.argv[1:] == ['--all-market-rows']
    assert all_rows or not sys.argv[1:]
    if all_rows:
        profiles = []
        for row, (price, capacity) in enumerate(((44000, 90), (40000, 60), (35000, 70),
                                                 (34000, 72), (27000, 80))):
            continuation = partial(continue_to_flight, ship=row + 1, capacity=capacity)
            profiles.append(check(purchase_budget=price, after_purchase=continuation, model_row=row))
        result = dict(passed=True, profiles=profiles)
        report_name = 'PurchasedMarketTransportDepartureVerification.json'
    else:
        result = check(purchase_budget=44000, after_purchase=continue_to_flight)
        report_name = 'PurchasedTransportDepartureVerification.json'
    report = ROOT / 'Tools/Disasm/Reports' / report_name
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f'Покупка и вылет через мышь, проверено кораблей: {5 if all_rows else 1}, предел скорости 136')
