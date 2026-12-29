"""Поля Price при подборе осколка или другого класса и повторном выбросе."""

import json

from CheckActionParameterActivation import flat_action
from CheckActionTextQueueCalls import Memory, Ports
from CheckControlsTextQueue import base_memory
from CheckFlightKeyPaths import KeyProbe
from CheckIntro import ROOT
from CheckMusic import Simulator, get_registers
from CheckScreenUpdate import put
from CheckStationFlightCycle import run_to, substitute_file_read
from skoolkit.simutils import A, E, R, PC, SP


CARGO = 0x9BD4
RECORD = 0xA100


def flight_machine(class_code):
    image = flat_action()
    banks = [bytearray(0x4000) for _ in range(8)]
    for bank, address in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        banks[bank][:] = image[address:address + 0x4000]
    banks[1][:] = base_memory()[0xC000:]
    memory = Memory(banks=banks, out7ffd=0x10)
    cpu = Simulator(memory)
    cpu.set_tracer(Ports(memory))
    put(memory, CARGO, bytes(60))
    put(memory, CARGO - 2, (0, 40))
    put(memory, RECORD, bytes(64))
    memory[RECORD + 10], memory[RECORD + 18] = 4, class_code
    for address in range(RECORD + 64, 0xA740, 64):
        put(memory, address, (0, 0x80))
        memory[address + 24] = 0
    memory[0x7318], memory[0x9B1B] = 1, 0
    return cpu


def invoke(cpu, entry, *, refresh=0, observer=None):
    put(cpu.memory, 0xBFFE, (0xFF, 0x3F))
    cpu.registers[:] = get_registers(dict(PC=entry, SP=0xBFFE), None, False)
    cpu.registers[R] = refresh
    run_to(cpu, 0x3FFF, observer)
    assert cpu.registers[SP] == 0xC000 and cpu.memory.o7ffd == 0x10


def pickup(cpu, kind, refresh):
    memory = cpu.memory
    events = []

    def observe(pc):
        if pc in (0x73C4, 0x73D2):
            events.append((pc, cpu.registers[A], cpu.registers[E]))

    invoke(cpu, 0x7317, refresh=refresh, observer=observe)
    assert len(events) == 2 and events[0][0] == 0x73C4
    amount = (events[0][1] & 7) + 1
    assert events[1] == (0x73D2, amount, kind)
    assert bytes(memory[CARGO:CARGO + 60]) == bytes(kind) + bytes((amount,)) + bytes(59 - kind)
    assert memory[CARGO - 2] == amount
    assert bytes(memory[RECORD:RECORD + 2]) == b'\x00\x80'
    return amount


def eject(cpu, kind, amount):
    memory = cpu.memory
    assert memory[0xA85F] == 0
    invoke(cpu, 0x7594)
    assert bytes(memory[CARGO:CARGO + 60]) == bytes(60)
    assert memory[CARGO - 2] == amount
    assert memory[RECORD + 18] == 0x13 and memory[RECORD + 10] == 4
    assert memory[RECORD + 0x11] == amount and memory[RECORD + 0x23] == kind


def transfer(cpu, kind, amount):
    memory = cpu.memory
    memory[0x9C27], memory[0x7318], memory[0xA85F] = 0xFE, 0, 0
    cargo = bytes(memory[CARGO:CARGO + 60])
    cpu.registers[SP], cpu.registers[PC] = 0xBFFE, 0x6F1D
    key = KeyProbe(memory, (0xFB, 0x08))
    cpu.set_tracer(key)
    key.observe(1, memory, cpu.registers)
    run_to(cpu, 0x7606, lambda _: key.observe(1, memory, cpu.registers))
    key.observe(1, memory, cpu.registers)
    assert key.handlers == [(18, 0, 0x7606)]
    run_to(cpu, 0x3D13)
    assert bytes(memory[0x4017:0x4053]) == cargo
    load = substitute_file_read(cpu, 4, b'STATIONFC', 0x421F)
    run_to(cpu, 0x6300)
    assert bytes(memory[0x9852:0x988E]) == cargo
    assert memory[0x9852 + kind] == amount
    return load


def inspect():
    profiles = []
    for class_code, kind in ((0x10, 0x0F), (0x14, 0x1B)):
        amounts = []
        for refresh in range(8):
            cpu = flight_machine(class_code)
            amount = pickup(cpu, kind, refresh)
            eject(cpu, kind, amount)
            amounts.append(amount)
        assert sorted(amounts) == list(range(1, 9))
        cpu = flight_machine(class_code)
        carried = pickup(cpu, kind, 0)
        load = transfer(cpu, kind, carried)
        profiles.append(dict(class_code=class_code, pickup_kind=kind, row=kind // 2,
                             action_price=CARGO + kind, station_price=0x9852 + kind,
                             amounts_ejected=amounts, amount_carried=carried, station_load=load))
    return dict(passed=True, profiles=profiles, prepared_close_objects=True,
                prepared_target_and_tractor_mode=True, ejection_handler_called_directly=True,
                return_uses_keyboard_scanner=True, return_equipment_prepared=True,
                trdos_file_service_substituted=True, cpu_irq_executed=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/FallbackCargoPricePathsVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены нечётные поля подбора, повторный выброс и перенос в STATIONF')
