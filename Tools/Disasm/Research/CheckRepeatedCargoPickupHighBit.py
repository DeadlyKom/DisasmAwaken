"""Последовательные подборы вида 18 при исходном правиле 80 и вместимости 50.

Документация: ../../../Docs/CargoField.md#последовательный-подбор-вида-18
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT
from CheckMusic import PC, SP, get_registers
from CheckOwnedCargoHighBitComposition import collect
from CheckScreenUpdate import put


def check():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    kind = 18
    address = 0x9BD4 + kind
    pickup, cpu = collect(0, capacity=50, kind=kind, current=0, empty_cargo=True, return_cpu=True)
    memory = cpu.memory
    assert pickup['original_rule_byte'] == 0x80
    assert pickup['result'] == 1 and pickup['current'] == 0
    milestones = [dict(pickups=1, raw_quantity=1, used_tonnage=0)]
    # Исполнение последовательных подборов, груз и тоннаж между ними не подставляются.
    for number in range(2, 202):
        put(memory, 0xA100, bytes(6))
        for offset, value in ((10, 4), (17, 1), (18, 0x13), (24, 0), (35, kind)):
            memory[0xA100 + offset] = value
        memory[0x9B1B] = 0
        put(memory, 0xBFFE, [255, 63])
        cpu.registers[:] = get_registers(dict(PC=0x7317, SP=0xBFFE, IX=0xABCD, IY=0x5C3A), None, False)
        for _ in range(7000):
            if cpu.registers[PC] == 0x3FFF:
                break
            cpu.run()
        else:
            raise AssertionError(('pickup_step_limit', number))
        accepted = number <= 200
        assert memory[address] == min(number, 200)
        assert memory[0x9BD2:0x9BD4] == [0, 50]
        assert bytes(memory[0xA100:0xA102]) == (b'\0\x80' if accepted else b'\0\0')
        assert memory[0x9B1B] == 0xFF and cpu.registers[SP] == 0xC000
        other = bytes(memory[0x9BD4:address]) + bytes(memory[address + 1:0x9C10])
        assert other == bytes(59)
        if number in (127, 128, 129, 200, 201):
            milestones.append(dict(pickups=number, raw_quantity=memory[address],
                used_tonnage=memory[0x9BD2], accepted=accepted))
    station_entry = next(e for e in manifest['entries'] if e['slot'] == 4)
    row = kind // 2
    scale = disk[station_entry['offset'] + 0x34FA + row]
    assert scale == 0 and kind % 2 == 0
    assert disk[station_entry['offset'] + 0x3802 + 5 * 6] == 50
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        collection_helper_sha256=sha256((Path(__file__).parent / 'CheckOwnedCargoHighBitComposition.py').read_bytes()).hexdigest(),
        pickup_kind=kind, original_rule_byte=0x80, flight_target=address,
        corresponding_station_row=row, station_quantity_address=0x9852 + 2 * row,
        station_original_weight_scale=scale, original_ship_6_capacity=50,
        initial_cargo_all_60_bytes_zero=True, initial_used_tonnage=0,
        real_collection_executions=201, milestones=milestones,
        first_bit7_after_pickup=128, maximum_accepted_raw_quantity=200,
        pickup_201_rejected_without_quantity_change=True,
        other_59_cargo_bytes_remain_zero=True, cargo_not_reassigned_between_pickups=True,
        each_near_class13_container_and_target_prepared=True,
        original_container_spawn_or_natural_kind18_source_executed=False,
        original_tractor_rule_unmodified=True,
        global_native_high_bit_reachability_or_purpose_proved=False,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/RepeatedCargoPickupHighBitVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, collection_executions=201, first_bit7=128, capacity=50)))


if __name__ == '__main__':
    check()
