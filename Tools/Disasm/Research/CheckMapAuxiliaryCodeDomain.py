"""Все значения одного кода в исходном снимке, включая ключ за физической таблицей.

Документация: ../../../Docs/AuxiliaryMapPoints.md#полный-байтовый-домен-отдельного-кода
Константные указатели: ../../../Docs/AuxiliaryMapPoints.md#расчёт-констант-hl-для-кодов-в-двух-контекстах
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckMapScene import ROOT, marker
from CheckRowHighlight import make_context
from CheckStationFlightCycle import payload
from CheckMusic import Simulator, get_registers, PC, SP


def check_original_save_profiles():
    """Исходный цикл дополнительных точек после подстановки полного оригинального блока SAVE."""
    from SavedStateLayout import SLOTS
    reports=ROOT/'Tools/Disasm/Reports'
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    _,source,banks=make_context();assert bytes(source)==payload(7)
    map_entry=entries[7]
    assert bytes(source)==disk[map_entry['offset']:map_entry['offset']+map_entry['length']]
    memory=bytearray(65536)
    memory[0x4000:0x8000]=bytes(banks[5]);memory[0x8000:0xC000]=bytes(banks[2])
    memory[0xC000:0xC000+len(source)]=source;memory[0x7FFE:0x8000]=bytes((255,63))
    cpu=Simulator(memory)
    initial=get_registers(dict(SP=0x7FFE,HL=0x1357,DE=0,BC=0x369C,AF=0x5A5D,IX=0x2468,IY=0x5C3A),None,False)
    cpu.registers[:]=initial;cpu.run(0xC49B,0x3FFF)
    cpu.registers[:]=initial;cpu.registers[6:8]=[95,127];cpu.run(0xD0C3,0x3FFF)
    memory[0x6300:0x6306]=bytes.fromhex('fdfdffff8060')
    bitmap=bytes((index*73+19)&255 for index in range(6912))
    memory[0x4000:0x5B00]=bitmap;baseline=bytes(memory);profiles=[]
    station_entry=entries[4]
    assert baseline[0x9A49]==disk[station_entry['offset']+0x3A49]==0xFF
    for slot,name in SLOTS:
        memory[:]=baseline
        entry=entries[slot];raw=disk[entry['offset']:entry['offset']+entry['length']]
        assert len(raw)==512 and raw==payload(slot)
        memory[0x983B:0x9A3B]=raw
        codes=bytes(memory[0x99A3:0x99AF]);expected=list(bitmap);calls=[]
        for index in range(1000):
            value=memory[0x99A3+index]
            if value>=128:break
            if value:
                address=0x997B+4*index;a,b,c,d=memory[address:address+4]
                calls.append((address,a,b,c,d))
                marker(expected,source,0xCEC3,a*256+c,b*256+d,0xFFFD,0xFFFD,128,96)
        else:raise AssertionError('Не найден ограничитель в проверяемом профиле SAVE')
        stop_index=index;stop_address=0x99A3+index
        cpu.registers[:]=initial;cpu.registers[PC]=0xC0F9;observed=[]
        for step in range(30000):
            if cpu.registers[PC]==0xC124:break
            if cpu.registers[PC]==0xC231:
                r=cpu.registers;observed.append((r[8]*256+r[9],r[5],r[4],r[3],r[2]))
            cpu.run()
        else:raise AssertionError(('Не завершён цикл карты',name))
        r=cpu.registers
        assert observed==calls and memory[0x4000:0x5B00]==bytes(expected)
        assert bytes(memory[0x983B:0x9A3B])==raw and r[SP]==0x7FFE
        assert r[8]*256+r[9]==0x997B+4*stop_index and r[6]*256+r[7]==stop_address+1
        if name=='SAVE5':assert stop_index==166 and stop_address==0x9A49 and not calls
        else:assert stop_index==11 and len(calls)==8
        assert bytes(expected)==bitmap
        profiles.append(dict(slot=slot,name=name,save_sha256=sha256(raw).hexdigest(),
            initial_codes=codes[:11].hex(),adjacent_settings_value=codes[11],stop_index=stop_index,
            stop_address=stop_address,stop_value=memory[stop_address],code_bytes_examined=stop_index+1,
            marker_calls=len(calls),marker_key_addresses=[row[0] for row in calls],
            final_IX=r[8]*256+r[9],final_HL=r[6]*256+r[7],bitmap_unchanged=True,
            save_block_preserved=True))
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],map_sha256=sha256(source).hexdigest(),
        profiles=profiles,entry=0xC0F9,stop=0xC124,viewport=[128,96],origin=[0xFFFD,0xFFFD],
        original_full_512_byte_save_blocks_used=True,actual_marker_without_stubs=True,
        bitmap_attributes_marker_arguments_stop_pointers_and_save_block_checked=True,
        real_DOS_load_and_UI_not_executed=True,SAVE5_index_is_explicit_fixture=True,
        SAVE5_stop_byte_original_station_slot=4,SAVE5_stop_byte_original_station_offset=0x3A49,
        complete_map_scene_and_global_marker_field_roles_not_proved=True,
        IRQ_executed=False,assembly_executed=False,native_execution=False)
    (reports/'MapAuxiliaryOriginalSavesVerification.json').write_text(
        json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('Шесть SAVE: пять исходных ограничителей #81, SAVE5 без маркеров завершает цикл по #9A49 в подготовленном снимке.')


def check_settings_guard(memory, cpu, initial, baseline):
    """Штатные Y/N после настоящего парсера сохраняют отрицательную границу карты."""
    station = payload(4)
    flow = json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    rows = [row for region in flow if region['name']=='Station'
            for row in region['instructions'] if 0xA191<=row['address']<0xA1CD]
    assert rows and rows[0]['address']==0xA191
    # Сверка исполняемого парсера с исходными дисковыми байтами до композиционной проверки.
    for row in rows:
        raw = bytes.fromhex(row['hex'])
        assert station[row['offset']:row['offset']+len(raw)]==raw
        assert bytes(baseline[row['address']:row['address']+len(raw)])==raw
    text = bytes(baseline[0x9728:0x9736])
    assert text==b'YNYNQAOP M040\0'
    profiles = []
    for old in (0x80,0x81):
        for character, expected_guard in ((ord('N'),0x80),(ord('Y'),0x81)):
            memory[:] = baseline
            memory[0x99AE] = old
            memory[0x9728] = character
            cpu.registers[:] = initial
            # Преобразование полной 13-символьной подписи в её существующий массив настроек.
            cpu.registers[2],cpu.registers[3] = 0x97,0x28
            cpu.registers[4],cpu.registers[5] = 0x99,0xAE
            cpu.registers[PC] = 0xA191
            for _ in range(2000):
                if cpu.registers[PC]==0x3FFF:
                    break
                assert 0xA191<=cpu.registers[PC]<0xA1CD
                cpu.run()
            else:
                raise AssertionError('Парсер настроек не вернулся')
            assert cpu.registers[SP]==0x8000
            assert memory[0x99AE]==expected_guard and memory[0x99AF]==baseline[0x99AF]
            assert memory[0x997B:0x99AE]==baseline[0x997B:0x99AE]
            assert bytes(memory[0x9728:0x9736])==bytes([character])+text[1:]
            parsed_settings = bytes(memory[0x99AE:0x99C8])
            cpu.registers[:] = initial
            cpu.registers[PC] = 0xC0F9
            calls = []
            # Проверка завершения настоящего цикла тем байтом, который записал парсер настроек.
            for _ in range(30000):
                pc = cpu.registers[PC]
                if pc==0xC124:
                    break
                if pc==0xC231:
                    calls.append(cpu.registers[8]*256+cpu.registers[9])
                cpu.run()
            else:
                raise AssertionError('Цикл карты не завершился после изменения настройки')
            assert calls==[0x997B+4*k for k in range(2,10)]
            assert cpu.registers[SP]==0x7FFE
            assert cpu.registers[8]*256+cpu.registers[9]==0x99A7
            assert cpu.registers[6]*256+cpu.registers[7]==0x99AF
            assert memory[0x4000:0x5B00]==baseline[0x4000:0x5B00]
            assert bytes(memory[0x99AE:0x99C8])==parsed_settings
            assert memory[0x997B:0x99AE]==baseline[0x997B:0x99AE]
            profiles.append(dict(old_value=old,label_character=chr(character),guard=expected_guard,
                                 marker_calls=len(calls),stop_index=11))
    return dict(passed=True,cases=len(profiles),profiles=profiles,
                station_sha256=sha256(station).hexdigest(),parser_instructions_verified=len(rows),
                actual_full_label_parser_and_marker_loop=True,
                label_character_substituted=True,settings_editor_executed=False,
                other_writers_exhausted=False,native_execution=False)


def inspect_unknown_code_absolute_operands(*, include_flight_aliases=False, constant_prefixes=False):
    """Прямые байтовые и перекрывающие словные обращения к девяти неизвестным кодам."""
    import re
    assert not constant_prefixes or include_flight_aliases
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {entry['slot']: entry for entry in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    watched = set(range(0x99A5, 0x99AE))
    if include_flight_aliases:
        # Расчёт соответствующих адресов внутри перенесённого полётного снимка, а не числовая банковая коллизия.
        aliases=[dict(field='Unknown'+str(index).zfill(2),station_address=0x99A3+index,
                      action_address=0x9BBD+(0x99A3+index-0x983B)) for index in range(2,11)]
        assert [row['action_address'] for row in aliases]==list(range(0x9D27,0x9D30))
        watched.update(row['action_address'] for row in aliases)
    pair = r'(?:HL|DE|BC|SP|IX|IY)'
    counts, candidates = {}, []
    for region in json.loads(flow_bytes):
        counts[region['name']] = len(region['instructions'])
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            operation = row['operation']
            # Числовой порт не является абсолютным адресом RAM.
            if operation.startswith(('IN ', 'OUT ')):
                continue
            for match in re.finditer(r'\(#([0-9A-F]{4})\)', operation):
                address = int(match[1], 16)
                word = re.fullmatch(r'LD ' + pair + r',\(#[0-9A-F]{4}\)|LD \(#[0-9A-F]{4}\),' + pair, operation)
                width = 2 if word else 1
                touched = watched.intersection(range(address, address + width))
                if touched:
                    candidates.append(dict(region=region['name'], pc=row['address'],
                        slot=row['slot'], offset=row['offset'], operation=operation,
                        width=width, addresses=sorted(touched), bank_owner_not_inferred=True))
    from StationLegacyReturnPublication import inspect_delta
    publication = inspect_delta()
    assert publication['previous_full_registries_reconstructed_byte_identically']
    assert publication['only_added_two_Station_RET_rows_and_analysis_roots']
    assert sum(counts.values()) == 50959 and len(watched) == (18 if include_flight_aliases else 9)
    if include_flight_aliases:assert candidates==[]
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(), instruction_counts_by_region=counts,
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        legacy_return_publication=publication,
        original_instructions_checked=sum(counts.values()), watched_addresses=sorted(watched),
        absolute_operand_candidates=candidates, word_starting_before_first_field_included=True,
        computed_indexed_block_stack_and_ROM_accesses_not_excluded=True,
        generated_code_not_scanned=True, known_map_block_consumer_remains=True,
        unknown_field_roles_proved=False, all_writers_proved=False,
        code_executed=False, assembly_executed=False, native_execution=False)
    name='MapAuxiliaryUnknownCodeAbsoluteOperandsInspection'
    if include_flight_aliases:
        name='MapAuxiliaryBothContextAbsoluteOperandsInspection'
        report.update(station_to_action_field_aliases=aliases,
            pointer_load_literals_or_full_runtime_accesses_exhausted=False,
            source_interval_start=0x983B,destination_interval_start=0x9BBD)
    if constant_prefixes:
        from CheckMapCharacterTextIdentity import constant_HL_candidates, check_constant_prefix_controls
        function_bytes = (reports / 'Functions.json').read_bytes()
        # Для вычисленного слова учитывается также указатель на предыдущий байт поля.
        pointer_domain = watched | {0x99A4, 0x9D26}
        assert len(pointer_domain) == 20
        prefixes = constant_HL_candidates(json.loads(flow_bytes), json.loads(function_bytes), pointer_domain)
        assert not prefixes['candidates']
        controls = check_constant_prefix_controls()
        name = 'MapAuxiliaryCodeConstantPrefixesInspection'
        report.update(functions_sha256=sha256(function_bytes).hexdigest(),
            constant_HL_prefixes=prefixes, constant_HL_synthetic_CPU_controls=controls,
            constant_HL_pointer_domain=sorted(pointer_domain),
            prefix_classifier_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckMapCharacterTextIdentity.py').read_bytes()).hexdigest(),
            code_executed=True, CPU_scope='Synthetic constant-prefix controls only, game not executed',
            constant_prefix_scope='Exact HL constants only, including preceding-byte addresses for overlapping word accesses. Other pair registers, memory-derived pointers, branch joins, calls and runtime-modified operands are not exhausted.')
    (reports / (name+'.json')).write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(f"{sum(counts.values())} исходных инструкций, абсолютных кандидатов {len(candidates)}.")
    return report


def main():
    _,source,banks = make_context()
    assert bytes(source)==payload(7)
    memory = bytearray(65536)
    memory[0x4000:0x8000] = bytes(banks[5])
    memory[0x8000:0xC000] = bytes(banks[2])
    memory[0xC000:0xC000+len(source)] = source
    cpu = Simulator(memory)
    initial = get_registers(dict(SP=0x7FFE,HL=0x1357,DE=0,BC=0x369C,
        AF=0x5A5D,IX=0x2468,IY=0x5C3A),None,False)
    memory[0x7FFE:0x8000] = bytes.fromhex('ff3f')
    cpu.registers[:] = initial
    cpu.run(0xC49B,0x3FFF)
    cpu.registers[:] = initial
    cpu.registers[6],cpu.registers[7] = 95,127
    cpu.run(0xD0C3,0x3FFF)
    memory[0x6300:0x6306] = bytes.fromhex('fdfdffff8060')
    bitmap = bytes((i*73+19)&255 for i in range(6912))
    memory[0x4000:0x5B00] = bitmap
    baseline = memory.copy()
    original_codes = bytes(memory[0x99A3:0x99AF])
    assert original_codes==bytes([0,0]+[1]*8+[0,0x81])
    cases = outside_key_calls = 0
    outcomes = Counter()
    for position in range(11):
        for value in range(256):
            memory[:] = baseline
            memory[0x99A3+position] = value
            snapshot = bytes(memory[0x997B:0x99AF])
            expected = bytearray(bitmap)
            calls = []
            # Поиск отрицательной границы и расчёт фактически выбранных четырёхбайтовых ключей.
            for index,code in enumerate(memory[0x99A3:0x99AF]):
                if code>=128:
                    stop_index = index
                    break
                if code==0:
                    continue
                address = 0x997B+4*index
                a,b,c,d = memory[address:address+4]
                calls.append((address,a,b,c,d))
                marker(expected,source,0xCEC3,a*256+c,b*256+d,0xFFFD,0xFFFD,128,96)
            else:
                raise AssertionError('Исходный соседний 81 должен завершить проход')
            cpu.registers[:] = initial
            cpu.registers[PC] = 0xC0F9
            observed = []
            for _ in range(30000):
                pc = cpu.registers[PC]
                if pc==0xC124:
                    break
                if pc==0xC231:
                    r = cpu.registers
                    observed.append((r[8]*256+r[9],r[5],r[4],r[3],r[2]))
                cpu.run()
            else:
                raise AssertionError((position,value,'Цикл не завершился'))
            # Проверка исходных вызовов рисователя, выхода и сохранения входных данных.
            assert observed==calls,(position,value,observed,calls)
            assert cpu.registers[SP]==0x7FFE
            assert cpu.registers[8]*256+cpu.registers[9]==0x997B+4*stop_index
            assert cpu.registers[6]*256+cpu.registers[7]==0x99A4+stop_index
            assert memory[0x4000:0x5B00]==expected,(position,value,'экран')
            assert bytes(memory[0x997B:0x99AF])==snapshot,(position,value,'входные данные')
            outside_key_calls += any(address==0x99A3 for address,*_ in calls)
            outcomes['zero' if value==0 else 'positive' if value<128 else 'negative'] += 1
            cases += 1
    assert cases==2816 and outside_key_calls==127
    settings_guard = check_settings_guard(memory,cpu,initial,baseline)
    report = dict(passed=True,cases=cases,positions=11,values_per_position=256,
        code_value_counts=dict(outcomes),positive_last_code_reads_codes_as_key_cases=outside_key_calls,
        physical_map_sha256=sha256(source).hexdigest(),
        entry=0xC0F9,stop=0xC124,viewport=[128,96],origin=[0xFFFD,0xFFFD],
        actual_marker_without_stubs=True,exact_marker_arguments_and_stop_pointers=True,
        bitmap_and_attributes_compared=True,input_keys_codes_and_adjacent_guard_preserved=True,
        settings_guard_after_label_parse=settings_guard,
        full_joint_code_space_exhausted=False,global_unknown_field_roles_proved=False,
        IRQ_executed=False,assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/MapAuxiliaryCodeDomainVerification.json').write_text(
        json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--original-saves-only',action='store_true')
    parser.add_argument('--code-prefixes-only',action='store_true')
    args=parser.parse_args()
    if args.code_prefixes_only:inspect_unknown_code_absolute_operands(include_flight_aliases=True,constant_prefixes=True)
    elif args.original_saves_only:check_original_save_profiles()
    else:main()
