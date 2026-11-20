"""Сбор груза, исходный перенос в STATIONF и две продажи на той же RAM.

Документация: ../../../Docs/CargoField.md#сбор-перенос-и-продажа-на-одной-памяти
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT
from CheckFlightKeyPaths import KeyProbe
from CheckMusic import PC, SP
from CheckOwnedCargoHighBitComposition import collect, sell_twice
from CheckStationFlightCycle import run_to, substitute_file_read
from TraceFlight import main as trace


def check():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    profiles = []
    # Проверка обычного сбора и перехода количества через 7F на одной физической памяти.
    for old in (0, 127):
        pickup, cpu = collect(old, return_cpu=True)
        memory = cpu.memory
        cargo = bytes(memory[0x9BD4:0x9C10])
        # Подготовка допустимой команды возврата, наличие оборудования и снятая задержка являются условиями стенда.
        memory[0x9C27] = 0xFE
        memory[0x7318] = 0
        saved = bytearray(memory[0x9BBD:0x9DBD])
        saved[2], saved[3] = saved[3], saved[2]
        saved[0x6A] = 0xFF
        # Исполнение реального сканера и его обработчика, замкнут только бит возврата в строке FB.
        cpu.registers[SP] = 0xBFFE
        cpu.registers[PC] = 0x6F1D
        key = KeyProbe(memory, (0xFB, 0x08))
        cpu.set_tracer(key)
        key.observe(1, memory, cpu.registers)
        run_to(cpu, 0x7606, lambda _: key.observe(1, memory, cpu.registers))
        key.observe(1, memory, cpu.registers)
        assert key.handlers == [(18, 0, 0x7606)]
        assert cpu.registers[SP] == 0xBFF4
        run_to(cpu, 0x3D13)
        assert memory[0x9C27] == 0xFF
        assert bytes(memory[0x4000:0x4200]) == saved
        assert bytes(memory[0x4017:0x4053]) == cargo
        load = substitute_file_read(cpu, 4, b'STATIONFC', 0x421F)
        run_to(cpu, 0x6300)
        assert bytes(memory[0x983B:0x9A1C]) == saved[:481]
        assert bytes(memory[0x9852:0x988E]) == cargo
        assert cpu.registers[SP] == 0x5FFF
        interrupts = dict(attempts=0, accepted=0)
        original_accept_interrupt = cpu.accept_interrupt

        def accept_interrupt(*args):
            interrupts['attempts'] += 1
            accepted = original_accept_interrupt(*args)
            interrupts['accepted'] += int(accepted)
            return accepted

        cpu.accept_interrupt = accept_interrupt
        station = trace(['--region', 'station', '--frames', '2'], boot_simulator=cpu, save_reports=False)
        cpu.accept_interrupt = original_accept_interrupt
        assert station['reason'] == 'requested_frame_entries'
        assert bytes(memory[0x9852:0x988E]) == cargo
        # Продажа использует тот же объект памяти, массив груза между фазами не подставляется.
        before_sale = bytes(memory[0x9852:0x988E])
        turns = sell_twice(pickup['result'], transferred_cpu=cpu)
        assert bytes(memory[0x9853:0x988E]) == before_sale[1:]
        profiles.append(dict(pickup=pickup, flight_cargo_hex=cargo.hex(),
            station_cargo_hex=before_sale.hex(), file_load=load, sales=turns,
            keyboard_reads=key.reads, keyboard_handlers=key.handlers,
            return_equipment_before=0xFE, return_equipment_after=0xFF,
            station_frame_entries=station['frame_entries'], station_start_loads=station['loads'],
            station_model_interrupts=interrupts,
            all_60_cargo_bytes_transferred_unchanged=True,
            sale_preserves_other_59_cargo_bytes=True, same_memory_object_used=True))
    scripts = ('CheckOwnedCargoHighBitComposition.py', 'CheckStationFlightCycle.py',
               'CheckActionTextQueueCalls.py', 'CheckScreenUpdate.py', 'TraceFlight.py', 'CheckFlightKeyPaths.py')
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_source_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
                              for name in scripts}, profiles=profiles,
        keyboard_scan_entry_forced_after_collection=True,
        keyboard_return_command_and_original_dispatch_executed=True,
        return_equipment_FE_and_zero_command_delay_prepared=True,
        full_flight_frame_between_collection_and_return_executed=False,
        original_transfer_preparation_relay_and_restore_executed=True,
        DOS_file_service_substituted=True, station_main_loop_entries=2,
        LANG_sectors_loaded_as_fixture=True, sale_event_market_price_and_credits_prepared=True,
        cargo_bytes_not_reassigned_between_collection_transfer_and_sale=True,
        all_registers_or_RAM_except_expected_changes_compared=False,
        original_bit7_game_purpose_proved=False,
        station_uses_TraceFlight_model_interrupt_schedule=True, native_IRQ_timing_proved=False,
        assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/CargoReloadSaleChainVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, profiles=len(profiles), same_memory_chain=True)))


if __name__ == '__main__':
    check()
