"""Явные SET/RES 7 памяти и XOR 80, их владельцы и связь с грузовой пометкой.

Документация: ../../../Docs/CargoField.md#явные-команды-изменения-бита-7
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectInterfaceFlagAccessors import station_store_census, market_generation_scalar_domains

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    groups = json.loads(flow_bytes)
    candidates = []
    expanded_sites = []
    absolute_reads = []
    absolute_writes = []
    arrays = (('station', 0x9852, 0x988E), ('flight', 0x9BD4, 0x9C10))
    widths = dict(A=1, HL=2, DE=2, BC=2, SP=2, IX=2, IY=2)
    checked = 0
    # Поиск точно заданного класса команд, с проверкой каждой инструкции по TRD.
    for group in groups:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked += 1
            # Проверка всех байтов словной абсолютной операции, включая соседний начальный адрес.
            store = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)', row['operation'])
            load = re.fullmatch(r'LD (A|HL|DE|BC|SP|IX|IY),\(#([0-9A-F]{4})\)', row['operation'])
            if store or load:
                address = int(store[1] if store else load[2], 16)
                register = store[2] if store else load[1]
                for array, first, end in arrays:
                    overlap = [((address + i) & 65535) for i in range(widths[register])
                               if first <= ((address + i) & 65535) < end]
                    if not overlap:
                        continue
                    owners = [f for f in functions if f['region'] == group['name'] and f['slot'] == row['slot']
                              and f['offset'] <= row['offset'] < f['end_offset']]
                    assert len(owners) == 1
                    site = dict(region=group['name'], PC=row['address'], slot=row['slot'], offset=row['offset'],
                        operation=row['operation'], function=owners[0]['name'], numeric_array=array,
                        address=address, overlapping_bytes=overlap)
                    (absolute_writes if store else absolute_reads).append(site)
            explicit_memory = row['operation'].startswith(('SET 7,(', 'RES 7,(')) or row['operation'] == 'XOR #80'
            expanded = row['operation'].startswith(('SET 7,', 'RES 7,')) or row['operation'] in (
                'XOR #80', 'OR #80', 'AND #7F', 'AND #80')
            if not expanded:
                continue
            owners = [f for f in functions if f['region'] == group['name'] and f['slot'] == row['slot']
                      and f['offset'] <= row['offset'] < f['end_offset']]
            assert len(owners) == 1
            site = dict(region=group['name'], PC=row['address'], slot=row['slot'],
                offset=row['offset'], operation=row['operation'], function=owners[0]['name'])
            expanded_sites.append(site)
            if explicit_memory:
                candidates.append(site)
    assert {(r['region'], r['PC']) for r in candidates} == {
        ('Station', 0xA9B9), ('Action', 0x6245),
        ('Controls', 0xE497), ('Controls', 0xE4A1), ('Controls', 0xE4AA)}
    code = {g['name']: {r['address']: r for r in g['instructions']} for g in groups}
    # Проверка адресов генератора рынка относительно обоих физических грузовых массивов.
    station_census=station_store_census(groups,functions)
    cargo_addresses=set(range(0x9852,0x988E))|set(range(0x9BD4,0x9C10))
    market_domains=market_generation_scalar_domains(code['Station'],station_census,cargo_addresses)
    market_write_addresses=market_domains['possible_store_addresses']
    assert market_write_addresses['A9BD']==list(range(0x9555,0x958B,2))

    def sequence(region, start, expected):
        for operation in expected:
            row = code[region][start]
            assert row['operation'] == operation, (region, start, operation)
            start += len(bytes.fromhex(row['hex']))

    # Проверка источника и потребителя XOR, этот фрагмент формирует маску, а не инвертирует груз.
    sequence('Station', 0xA9B6, ['LD A,(#A9A9)', 'XOR #80', 'AND (HL)', 'OR D', 'LD (HL),A'])
    sequence('Action', 0x6245, ['XOR #80', 'LD (IX+#17),A', 'RET'])
    # Проверка собственного грузового писателя, он сохраняет прежний старший бит.
    sequence('Text', 0xC6A5, ['POP HL', 'LD A,D', 'OR A', 'JR Z,#C6AC',
        'LD E,#7F', 'LD A,E', 'AND #7F', 'LD E,A', 'LD A,(HL)', 'AND #80', 'OR E', 'LD (HL),A', 'RET'])
    # Проверка упаковки вида создаваемого груза и снятия временного старшего бита перед публикацией.
    sequence('Action', 0x6432, ['LD L,A', 'CP #05', 'JR NC,#6439', 'SET 7,L',
        'LD A,H', 'AND #70', 'RRCA', 'RRCA', 'RRCA', 'RRCA', 'INC A', 'LD B,L'])
    sequence('Action', 0x64B2, ['BIT 7,B', 'LD A,#10', 'JR NZ,#64B9', 'XOR A',
        'LD (IY+#18),A', 'RES 7,B', 'LD (IY+#23),B'])
    from VerifySources import structure_symbols
    symbols = structure_symbols()
    assert symbols['FACTIONRECORD.REUSEBYTE'] == 0x18
    assert symbols['FACTIONRECORD.PICKUPKIND'] == 0x23
    # Проверка конкретных абсолютных писателей, адрес 9C0D в станции относится к другому контексту.
    assert {(r['region'], r['PC']) for r in absolute_writes} == {
        ('Station', 0x6F00), ('Station', 0x6F11), ('Station', 0x6F70),
        ('Station', 0x6FA6), ('Station', 0xAB1D), ('Station', 0x9AEB), ('Station', 0x9BC1)}
    mission_quantity_sites = [r['PC'] for r in absolute_writes
                              if r['numeric_array'] == 'station' and r['address'] == 0x9852]
    assert sorted(mission_quantity_sites) == [0x6F00, 0x6F70, 0x6FA6, 0xAB1D]
    sequence('Text', 0xC679, ['LD HL,(#9851)', 'LD H,#00', 'EX DE,HL', 'JP (HL)'])
    sequence('Station', 0x7F80, ['LD BC,(#9851)', 'LD B,#00', 'CALL #BBBE'])
    sequence('Station', 0x6FA5, ['XOR A', 'LD (#9852),A', 'JP #6F73'])
    # Расчёт трёх неизменных экранных адресов из исходной линейной последовательности.
    sequence('Controls', 0xE491, ['LD HL,#572C', 'SET 0,(HL)', 'INC L', 'SET 7,(HL)', 'SET 6,(HL)',
        'LD HL,#504C', 'SET 0,(HL)', 'INC L', 'SET 7,(HL)', 'SET 6,(HL)',
        'INC H', 'DEC L', 'SET 0,(HL)', 'INC L', 'SET 7,(HL)', 'SET 6,(HL)', 'JP #E4B7'])
    interpretations = {
        ('Station', 0xA9B9): dict(role='MarketState.MarkMode_XOR_80_mask_before_merge',
            output_formula='((MarkMode XOR 128) AND old_HL_byte) OR D',
            writes_through_HL=True, market_row_context_required=True,
            normal_entry_store_A9BD_addresses=market_write_addresses['A9BD'],
            normal_entry_saved_frames_and_counter_exclude_owned_cargo=True,
            arbitrary_HL_cannot_alias_owned_cargo_proved=False),
        ('Action', 0x6245): dict(role='phase_timer_direction_toggle',
            target='IX+FActionRecord.PhaseMoveTimer', displacement=0x17,
            valid_object_record_pointer_required=True),
        ('Controls', 0xE497): dict(role='radar_center_bitmap_pixel', target_address=0x572D),
        ('Controls', 0xE4A1): dict(role='radar_center_bitmap_pixel', target_address=0x504D),
        ('Controls', 0xE4AA): dict(role='radar_center_bitmap_pixel', target_address=0x514D),
    }
    for candidate in candidates:
        candidate.update(interpretations[candidate['region'], candidate['PC']])
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        market_domain_helper_sha256=sha256((Path(__file__).parent/'InspectInterfaceFlagAccessors.py').read_bytes()).hexdigest(),
        market_generation_owned_cargo_exclusion=dict(
            original_body_sha256=market_domains['original_body_sha256'],
            covered_site_count=market_domains['covered_site_count'],
            possible_store_addresses=market_write_addresses,
            generation_scalar_write_events=market_domains['generation_scalar_write_events'],
            assumptions=market_domains['assumptions'],
            station_owned_cargo_range_end_exclusive=[0x9852,0x988E],
            flight_owned_cargo_range_end_exclusive=[0x9BD4,0x9C10],
            arbitrary_mid_entry_HL_or_other_writers_exhausted=False),
        original_instructions_checked=checked, candidate_count=len(candidates), candidates=candidates,
        expanded_bit_operation_sites=expanded_sites,
        expanded_opcode_search_scope=['SET 7,register_or_memory', 'RES 7,register_or_memory',
            'XOR immediate 80', 'OR immediate 80', 'AND immediate 7F', 'AND immediate 80'],
        expanded_sites_are_candidates_not_complete_writer_provenance=True,
        LANG_store_C6A5_preserves_old_bit_7=True,
        LANG_store_formula='(old_byte AND 128) OR ((127 if D_nonzero else E) AND 127)',
        cargo_creation_temporary_bit_consumed_by_IY_18_and_cleared_before_IY_23=True,
        cargo_creation_target_fields=['FActionRecord.ReuseByte', 'FActionRecord.PickupKind'],
        numeric_array_absolute_reads=absolute_reads, numeric_array_absolute_writes=absolute_writes,
        numeric_overlap_does_not_prove_runtime_cargo_access=True,
        direct_station_QuantityAndMark_store_sites=sorted(mission_quantity_sites),
        direct_flight_array_absolute_stores_in_Action_or_Controls=0,
        Station_9C0D_overlaps_flight_address_range_but_is_Interrupt_saved_SP=True,
        Text_C679_reads_first_quantity_as_neighbor_then_zeroes_H=True,
        Station_7F80_reads_first_quantity_as_neighbor_then_zeroes_B=True,
        opcode_search_scope=['SET 7,(memory)', 'RES 7,(memory)', 'XOR immediate 80'],
        registered_RES_7_memory_sites=0,
        other_immediates_arithmetic_block_stack_and_generated_writes_exhausted=False,
        all_owned_cargo_mark_writers_exhausted=False, owned_cargo_high_bit_game_purpose_proved=False,
        CPU_execution=False, IRQ_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'CargoMarkBitOperationsInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, original_instructions_checked=checked,
        candidate_count=len(candidates), expanded_sites=len(expanded_sites))))


if __name__ == '__main__':
    inspect()
