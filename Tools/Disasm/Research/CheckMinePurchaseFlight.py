"""Покупка одной мины исходным LANG и вылет на исходном корабле 6.

Документация: ../../../Docs/ActionObjectRecords.md
"""
from copy import deepcopy
from hashlib import sha256
import json

from CheckBootBankFileReads import check_intro_transition
from CheckControlsLegacySectorRead import run_with_rom
from CheckStationFlightCycle import purchase_equipment
from CheckIntro import ROOT
from skoolkit.simutils import PC, SP


def inspect(*, flight_checkpoint_observer=None):
    reports = ROOT / 'Tools/Disasm/Reports'
    basic_path = 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom'
    dos_path = 'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'
    basic, dos = (ROOT / basic_path).read_bytes(), (ROOT / dos_path).read_bytes()
    assert sha256(basic).hexdigest() == '8d93c3342321e9d1e51d60afcd7d15f6a7afd978c231b43435a7c0757c60b9a3'
    assert sha256(dos).hexdigest() == 'e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13'
    receipt = {}

    def flight(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context):
        assert not mark_context
        memory, registers = cpu.memory, cpu.registers
        receipt.update(ship=memory[0x9849], credits_before=int.from_bytes(bytes(memory[0x984E:0x9850]), 'little'),
            mines_before=memory[0x9892], price=int.from_bytes(bytes(memory[0x959A:0x959C]), 'little'))
        assert receipt == dict(ship=6, credits_before=2000, mines_before=0, price=20)
        # Покупка исполняет исходный LANG, подготовка выбора строки остаётся в существующем стенде торговли.
        messages, remaining = purchase_equipment(cpu, 4)
        receipt.update(messages=messages, credits_after=remaining, mines_after=memory[0x9892])
        assert messages == [] and remaining == 1980 and memory[0x9892] == 1
        assert memory[0x9849] == 6
        # Переход начинается с существующего внутреннего входа BeginTransition, корабль и деньги не подменяются.
        cpu.set_tracer(ports)
        registers[PC] = 0x7E5A
        run_with_rom(cpu, basic_rom, dos_rom, set_rom, 0xA82D, step_limit=10000000)
        set_rom(basic_rom)
        cpu.run(0xA82D, 0xA85E, interrupts=True)
        assert memory[0x9BCB] == 6 and memory[0x9C14] == 1
        credits = int.from_bytes(bytes(memory[0x9BD0:0x9BD2]), 'little')
        assert credits == 1980
        for _ in range(64):
            cpu.run(0xA85E, 0xA85E, interrupts=True)
            assert registers[SP] == 0xBFFC and memory.o7ffd == 0x10
        assert memory[0x9BCB] == 6 and memory[0x9C14] == 1
        if flight_checkpoint_observer is not None:
            banks, regs = tuple(bytes(bank) for bank in memory.banks), tuple(registers)
            flight_checkpoint_observer(dict(banks=banks, registers=regs, page=memory.o7ffd,
                roms=tuple(bytes(rom) for rom in memory.roms), selected_rom=bytes(memory.memory[0]),
                frame_duration=cpu.frame_duration, int_active=cpu.int_active,
                tracer_class=type(cpu.tracer).__module__ + '.' + type(cpu.tracer).__name__,
                port_state={key: deepcopy(value) for key, value in vars(cpu.tracer).items() if key != 'memory'},
                complete_frames=64, disk_sha256=sha256((ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest(),
                origin_model_path='Tools/Disasm/Research/CheckMinePurchaseFlight.py',
                origin_report_path='Tools/Disasm/Reports/MinePurchaseFlightVerification.json'))
            assert tuple(registers) == regs and tuple(bytes(bank) for bank in memory.banks) == banks
        return dict(ship=memory[0x9BCB], credits_after_transfer=credits,
            mines_after_64_frames=memory[0x9C14], complete_frames=64,
            final_PC=registers[PC], final_SP=registers[SP], final_page=memory.o7ffd,
            trdos_calls_substituted=False, return_system_purchase_fixture_used=False)

    underlying = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=flight)
    result = dict(passed=True, disk_sha256=sha256((ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest(),
        script_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckMinePurchaseFlight.py').read_bytes()).hexdigest(),
        loader_harness_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckBootBankFileReads.py').read_bytes()).hexdigest(),
        trading_harness_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckStationFlightCycle.py').read_bytes()).hexdigest(),
        basic_rom=basic_path, basic_rom_sha256=sha256(basic).hexdigest(),
        trdos_rom=dos_path, trdos_rom_sha256=sha256(dos).hexdigest(),
        purchase=receipt, flight=underlying['flight_transition'],
        underlying_result_sha256=sha256(json.dumps(underlying, sort_keys=True).encode()).hexdigest(),
        original_ship_and_starting_credits_used=True, mine_stock_not_assigned_by_fixture=True,
        trade_event_and_departure_entry_prepared=True, full_mouse_UI_path_proved=False,
        all_interrupt_schedules_or_game_paths_proved=False,
        assembly_executed=False, native_execution=False)
    (reports / 'MinePurchaseFlightVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(purchase=receipt, flight=result['flight']), ensure_ascii=False))
    return result


if __name__ == '__main__':
    inspect()
