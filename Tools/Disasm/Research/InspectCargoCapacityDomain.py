"""Вместимость исходных кораблей и граница условного подбора 127+1.

Документация: ../../../Docs/CargoField.md#вместимость-и-граница-опыта-1271
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckIntro import ROOT
from CheckOwnedCargoHighBitComposition import collect


def absolute_capacity_writes(groups, entries, disk):
    """Прямые записи с учётом ширины, не реестр косвенных писателей."""
    sites = []
    checked = 0
    # Проверка дискового происхождения всех инструкций перед поиском записей.
    for group in groups:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked += 1
            match = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)', row['operation'])
            if not match:
                continue
            address = int(match[1], 16)
            width = 1 if match[2] == 'A' else 2
            # Поиск пересечения каждого записываемого байта с двумя контекстами Capacity.
            written = {(address + i) & 65535 for i in range(width)}
            overlap = sorted(written & {0x9851, 0x9BD3})
            if overlap:
                sites.append(dict(region=group['name'], slot=row['slot'],
                    PC=row['address'], operation=row['operation'],
                    capacity_addresses=overlap))
    assert {(r['region'], r['PC'], r['operation']) for r in sites} == {
        ('Text', 0xC681, 'LD (#9851),A'),
        ('Action', 0x6852, 'LD (#9BD2),DE')}
    action = {r['address']: r for g in groups if g['name'] == 'Action'
              for r in g['instructions']}
    # Проверка сохранения D между загрузкой пары Used/Capacity и её словной записью.
    pc = 0x6849
    for expected in ('LD DE,(#9BD2)', 'INC E', 'LD A,D', 'CP E',
                     'JR C,#6857', 'LD (#9BD2),DE'):
        row = action[pc]
        assert row['operation'] == expected, (pc, row['operation'])
        pc += len(bytes.fromhex(row['hex']))
    return dict(instructions_checked=checked, sites=sites,
        Action_6852_preserves_loaded_capacity_D=True,
        indexed_indirect_block_stack_or_generated_writes_exhausted=False,
        numeric_address_alone_does_not_prove_same_bank=True)


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    groups = json.loads(flow_bytes)
    direct_writes = absolute_capacity_writes(groups, entries, disk)
    # Проверка чувствительности доказательства к изменению D до словной записи.
    changed = json.loads(flow_bytes)
    for group in changed:
        if group['name'] == 'Action':
            next(r for r in group['instructions'] if r['address'] == 0x684D)['operation'] = 'INC D'
    try:
        absolute_capacity_writes(changed, entries, disk)
    except AssertionError:
        changed_capacity_register_rejected = True
    else:
        raise AssertionError('Изменение вместимости перед словной записью не обнаружено')

    def payload(slot):
        entry = entries[slot]
        return disk[entry['offset']:entry['offset'] + entry['length']]

    station = payload(4)
    from VerifySources import structure_symbols
    symbols = structure_symbols()
    assert symbols['FSTATIONSHIPTRADEROW'] == 5
    assert symbols['FSTATIONSHIPTRADEROW.CAPACITY'] == 0
    # Чтение физических значений подтверждённых семи корабельных строк.
    capacities = [station[0x3802 + 5 * i] for i in range(7)]
    assert capacities == [100, 90, 60, 70, 72, 80, 50]
    initial = station[0x3851]
    assert initial == 50
    saves = [dict(slot=slot, capacity=payload(slot)[0x16]) for slot in range(11, 17)]
    assert [row['capacity'] for row in saves] == [50, 50, 50, 50, 0, 50]
    # Поиск присваиваний J в оригинальном LANG, ограниченный буквальным синтаксисом сценария.
    lang = payload(5)
    assignments = [match[1].decode('ascii') for match in re.finditer(rb'=J:([^,\r]+)', lang)]
    assert assignments == ['K.t', '0']
    profiles = []
    # Проверка принятого подбора и отказа 127+1 с теми же данными при каждом табличном лимите.
    for capacity in sorted(set(capacities)):
        for old in (0, 127):
            result = collect(old, capacity=capacity)
            assert result['result'] == (1 if old == 0 else 127)
            profiles.append(dict(old=old, capacity=capacity, result=result['result'],
                current=result['current'], accepted=result['result'] != old))
    reference = collect(127, capacity=200)
    assert reference['result'] == 128
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        collection_helper_sha256=sha256((Path(__file__).parent / 'CheckOwnedCargoHighBitComposition.py').read_bytes()).hexdigest(),
        ship_rows=[dict(index=i, address=0x9802 + 5 * i, capacity=value) for i, value in enumerate(capacities)],
        initial_station_capacity=initial, original_save_capacities=saves,
        literal_LANG_J_assignments=assignments,
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        absolute_capacity_write_inspection=direct_writes,
        changed_capacity_register_negative_control_rejected=changed_capacity_register_rejected,
        known_seven_ship_purchase_capacity_domain=sorted(set(capacities)),
        maximum_of_seven_original_ship_capacities=max(capacities),
        collection_profiles=profiles, collection_CPU_cases=len(profiles) + 1,
        capacity_200_is_not_from_seven_original_ship_rows=True,
        all_capacity_writers_or_indirect_J_values_exhausted=False,
        original_table_and_valid_ship_index_assumed=True,
        pickup_fixture_uses_quantity_equal_to_used_tonnage=True,
        all_possible_cargo_tonnage_relationships_exhausted=False,
        global_high_bit_reachability_or_purpose_proved=False,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/CargoCapacityDomainInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, capacities=capacities, collection_CPU_cases=len(profiles) + 1)))


if __name__ == '__main__':
    inspect()
