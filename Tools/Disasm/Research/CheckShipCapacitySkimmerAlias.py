"""Косвенное чтение тоннажа CNSK через выход индекса корабельной вместимости.

Документация: ../../../Docs/StationTransportTradeTables.md
Документация: ../../../Docs/StrideFive.md
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckIntro import ROOT


def inspect_transport_literal_references(flow,disk,manifest):
    entries={row['slot']:row for row in manifest['entries']}
    references=[];checked=0
    expected={('Station',0x782B):('LD HL,#9819','packed_text_cursor'),
        ('Text',0xC5E9):('LD DE,#9803','ship_price_base'),
        ('Text',0xC5F9):('LD DE,#9802','ship_capacity_base'),
        ('Text',0xC609):('LD DE,#9806','ship_sale_field_base'),
        ('Text',0xC60F):('LD DE,#9826','skimmer_price_base'),
        ('Text',0xC615):('LD DE,#9829','skimmer_load_base'),
        ('Text',0xC8F9):('LD HL,#9829','weighted_load_skimmer_base')}
    for region in flow:
        for row in region['instructions']:
            raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)]==raw;checked+=1
            values=[int(value,16) for value in re.findall(r'#([0-9A-F]{4})',row['operation'])]
            if not any(0x9802<=value<0x9839 for value in values):continue
            operation,role=expected[region['name'],row['address']]
            assert row['operation']==operation
            references.append(dict(region=region['name'],pc=row['address'],slot=row['slot'],
                offset=row['offset'],operation=operation,role=role))
    assert {(row['region'],row['pc']) for row in references}==set(expected)
    station=next(region['instructions'] for region in flow if region['name']=='Station')
    position=next(index for index,row in enumerate(station) if row['address']==0x782B)
    cursor=station[position:position+3]
    assert [row['operation'] for row in cursor]==['LD HL,#9819','LD (#6320),HL','EXX']
    return dict(original_instructions_checked=checked,literal_references=references,
        packed_cursor_not_pointer=dict(pc=0x782B,value=0x9819,x=25,y=152,
            destination=0x6320,original_sequence=cursor),
        address_bases_found=6,other_direct_transport_literals_found=False,
        split_byte_or_computed_addresses_exhausted=False,table_pointer_data_exhausted=False,
        all_runtime_memory_accesses_exhausted=False)


def inspect_secondary_quantity_speed_aliases():
    """ReadSecondQuantity читает скорости через полный индекс, исходники игры не меняются.

    Документация: ../../../Docs/StationTransportTradeTables.md#условное-чтение-скоростей-через-lang
    """
    from CheckMissionOfferIndexedWrites import ObservedMemory, make_context
    from CheckStationFlightCycle import payload
    from CheckScreenUpdate import PortTrace, put
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import PC, SP, D, E, get_registers

    class SpeedMemory(ObservedMemory):
        def __setitem__(self, address, value):
            if self.recording:
                self.all_writes.append((address, self.registers[PC], value))
            super().__setitem__(address, value)

    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    digest=sha256(disk).hexdigest()
    assert digest=='55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entries={row['slot']:row for row in manifest['entries']}
    station,lang=payload(4),payload(5)
    for slot,data in ((4,station),(5,lang)):
        entry=entries[slot]
        assert data==disk[entry['offset']:entry['offset']+entry['length']]
    _,_,banks=make_context()
    banks=[bytearray(bank) for bank in banks]
    banks[6][:len(lang)]=lang
    targets=tuple(0x9805+5*i for i in range(11))
    memory=SpeedMemory(banks=banks,out7ffd=0x16)
    memory.observed_targets=targets
    cpu=Simulator(memory)
    ports=PortTrace(cpu)
    cpu.set_tracer(ports)
    memory.registers=cpu.registers
    symbols=json.loads((ROOT/'Tools/Disasm/Reports/Symbols.json').read_bytes())
    entry=symbols['Text.ReadSecondQuantity.Entry']
    continuation=symbols['Text.ReadSecondQuantity.ReadDirect']
    initial=get_registers({'PC':entry,'SP':0x7FFE,'IX':0xB000,'IY':0x5C3A,
                           'HL':0x1234,'DE':0x2345,'BC':0x3456},None,False)
    original_script=lang[0xCA8F-0xC000:]
    original_script=original_script[:original_script.index(0)+1]
    assert len(original_script)==1161 and b'i' not in original_script
    profiles=[]
    for target in targets:
        memory.recording=False
        original=station[target-0x6000]
        assert memory[target]==original
        number=(target-0x98F6+1)&65535
        assert len(str(number))==5 and (0x98F6+number-1)&65535==target
        text=f'{number};'.encode('ascii')
        observed_pcs=set()
        original_result=None
        for value in range(256):
            memory.recording=False
            memory[target]=value
            put(memory,0xB000,text)
            put(memory,0x7FFE,b'\xFF\x3F')
            before=[bytearray(bank) for bank in memory.banks]
            cpu.registers[:]=initial
            memory.target_reads=[]
            memory.state_writes=[]
            memory.all_writes=[]
            ports.writes=[]
            memory.recording=True
            for _ in range(1000):
                if cpu.registers[PC]==0x3FFF:
                    break
                cpu.run()
            else:
                raise AssertionError(('Не завершился читатель скорости',target,value))
            memory.recording=False
            assert memory.target_reads==[(target,0xC1DC,value)]
            observed_pcs.add(memory.target_reads[0][1])
            assert (cpu.registers[D],cpu.registers[E])==(0,value if value<128 else value^255)
            # Сохранение фактического результата читателя при исходном дисковом значении поля.
            if value==original:
                original_result=256*cpu.registers[D]+cpu.registers[E]
            assert cpu.registers[SP]==0x8000 and memory.o7ffd==0x16 and not ports.writes
            assert bytes(memory[0x7FFE:0x8000])==b'\xFF\x3F'
            assert all(address in (0xC804,0xC805) or 0x7FF6<=address<0x7FFE
                       for address,pc,written in memory.all_writes)
            operand=[(address,written) for address,pc,written in memory.all_writes
                     if address in (0xC804,0xC805)]
            assert sorted(operand)==[(0xC804,continuation&255),(0xC805,continuation>>8)]
            # Сверка восьми банков с единственными допустимыми отличиями операнда и временного стека.
            before[6][0x804:0x806]=continuation.to_bytes(2,'little')
            before[5][0x3FF6:0x3FFE]=memory.banks[5][0x3FF6:0x3FFE]
            assert memory.banks==before
        memory[target]=original
        assert original_result is not None
        profiles.append(dict(target=target,selector_number=number,original_byte=original,
                             original_byte_reader_result=original_result,
                             reader_PCs=sorted(observed_pcs),values_checked=256))
    return dict(passed=True,original_disk_sha256=digest,profiles=profiles,cases=2816,
                source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                original_MarketScript_bytes=1161,original_MarketScript_contains_i=False,
                full_eight_bank_RAM_compared=True,original_return_word_preserved=True,
                entered_at_ReadSecondQuantity_not_token_dispatch=True,
                explicit_numeric_text_and_target_values_prepared=True,
                normal_game_speed_role_or_units_proved=False,
                native_reachability_of_large_indices_proved=False,
                CPU_executed=True,interrupts_executed=False,
                assembly_executed=False,native_execution=False)


def main():
    # Проверка исходных файлов станции и LANG по полным физическим секторам.
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    sources = {}
    for slot in (4,5):
        entry = next(row for row in manifest['entries'] if row['slot'] == slot)
        sources[slot] = (ROOT/(entry['path']+'.sectors.bin')).read_bytes()
        assert sources[slot] == disk[entry['offset']:entry['offset']+entry['allocated_length']]
    # Проверка всей исходной последовательности, старший байт индекса обнуляется до расчёта.
    flow = json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    literal_references=inspect_transport_literal_references(flow,disk,manifest)
    code = [row for region in flow if region['name'] == 'Text'
            for row in region['instructions'] if 0xC5F9 <= row['address'] < 0xC609]
    expected = ['LD DE,#9802','POP HL','LD H,#00','PUSH HL','ADD HL,HL',
                'ADD HL,HL','POP BC','ADD HL,BC','ADD HL,DE','LD E,(HL)','LD D,#00','RET']
    assert [row['operation'] for row in code] == expected
    raw = b''.join(bytes.fromhex(row['hex']) for row in code)
    assert raw == sources[5][0x5F9:0x609] and len(raw) == 16
    for row in code:
        assert row['slot'] == 5
        assert sources[5][row['offset']:row['offset']+len(bytes.fromhex(row['hex']))] == bytes.fromhex(row['hex'])
    # Проверка физической границы двух пятибайтовых таблиц по действующей разметке.
    layout = json.loads((ROOT/'Tools/Disasm/Reports/SourceMap.json').read_bytes())
    ship = next(row for row in layout if row['path'] == 'Source/Station/Data/ShipTradeRows.asm')
    skimmer = next(row for row in layout if row['path'] == 'Source/Station/Data/SkimmerTradeRows.asm')
    assert (ship['slot'],ship['offset'],ship['length']) == (4,0x3802,35)
    assert (skimmer['slot'],skimmer['offset'],skimmer['length']) == (4,0x3825,20)
    assert ship['offset']+ship['length'] == skimmer['offset']
    addresses = [(0x9802+5*index)&65535 for index in range(256)]
    target_fields = {0x9825+5*index:index for index in range(4)}
    aliases = [dict(ship_index=index,address=address,skimmer_index=target_fields[address],
        field='FStationSkimmerTradeRow.TableTonnage',original_value=sources[4][address-0x6000])
        for index,address in enumerate(addresses) if address in target_fields]
    assert [row['ship_index'] for row in aliases] == [7,8,9,10]
    assert addresses[6] == 0x9820 and addresses[11] == 0x9839
    # Проверка исходных команд ещё двух читателей перед расчётом полного байтового домена индексов.
    readers = {}
    for name, start, end, base, width, operations in (
        ('Price', 0xC5E9, 0xC5F9, 0x9803, 2,
         ['LD DE,#9803','POP HL','LD H,#00','PUSH HL','ADD HL,HL','ADD HL,HL',
          'POP BC','ADD HL,BC','ADD HL,DE','LD E,(HL)','INC HL','LD D,(HL)','RET']),
        ('Capacity', 0xC5F9, 0xC609, 0x9802, 1, expected),
        ('SaleField', 0xC609, 0xC60F, 0x9806, 1, ['LD DE,#9806','JP #C5FC']),
        ('SkimmerPrice', 0xC60F, 0xC615, 0x9826, 2, ['LD DE,#9826','JP #C5EC']),
        ('SkimmerLoad', 0xC615, 0xC61B, 0x9829, 1, ['LD DE,#9829','JP #C5FC'])):
        instructions = [row for region in flow if region['name'] == 'Text'
                        for row in region['instructions'] if start <= row['address'] < end]
        assert [row['operation'] for row in instructions] == operations
        original = b''.join(bytes.fromhex(row['hex']) for row in instructions)
        assert len(original) == end-start
        assert original == sources[5][start-0xC000:end-0xC000]
        # Расчёт только адресов чтения данных, стековые обращения не входят в этот набор.
        read_addresses = {(base+5*index+byte)&65535
                          for index in range(256) for byte in range(width)}
        speed_addresses = {0x9805+5*index for index in range(11)}
        assert not read_addresses & speed_addresses
        readers[name] = dict(entry=start,base=base,width=width,byte_indices=256,
            distinct_data_read_addresses=len(read_addresses),original_hex=original.hex(),
            speed_field_intersections=[])
    # Проверка прямых входов в общие хвосты, каждый из них предварён собственной фиксированной базой.
    shared_entries = []
    for region in flow:
        for row in region['instructions']:
            match = re.fullmatch(r'(?:CALL|JP|JR|DJNZ) (?:(?:[A-Z]+),)?#([0-9A-F]{4})',row['operation'])
            if match and int(match[1],16) in (0xC5EC,0xC5FC):
                assert region['name']=='Text' and row['slot']==5
                encoded=bytes.fromhex(row['hex'])
                assert sources[5][row['offset']:row['offset']+len(encoded)]==encoded
                shared_entries.append(dict(region=region['name'],pc=row['address'],operation=row['operation']))
    assert {row['pc'] for row in shared_entries}=={0xC60C,0xC612,0xC618}
    # Проверка всех физических записей основной таблицы токенов, без поиска случайных слов в её байтах.
    token_item, = [row for row in layout if row['path']=='Source/Text/Data/TokenBindings.asm']
    assert (token_item['slot'],token_item['offset'],token_item['length'])==(5,0x935,306)
    token_raw=sources[5][0x935:0xA67]
    assert sha256(token_raw).hexdigest()==token_item['sha256']
    token_handlers=[int.from_bytes(token_raw[index+1:index+3],'little') for index in range(0,306,3)]
    assert len(token_handlers)==102 and not {0xC5EC,0xC5FC}.intersection(token_handlers)
    table_entries=[dict(record=index,handler=handler) for index,handler in enumerate(token_handlers)
                   if handler in {0xC5E9,0xC5F9,0xC609,0xC60F,0xC615}]
    assert {row['handler'] for row in table_entries}=={0xC5E9,0xC5F9,0xC609,0xC60F,0xC615}
    # Проверка двух последовательностей переноса контекста по физическим байтам STATIONF.
    functions = json.loads((ROOT/'Tools/Disasm/Reports/Functions.json').read_bytes())
    copy_evidence = []
    for path, operations in (
        ('Source/Station/PrepareFlightTransition.asm',
         ['LD HL,#983B','LD DE,#4000','LD BC,#0200','LDIR']),
        ('Source/StationExit/LoadAction.asm',
         ['LD HL,#4000','LD DE,#9BBD','LD BC,#0200','LDIR'])):
        function, = [row for row in functions if row['path'] == path]
        rows = [row for region in flow if region['name'] == function['region']
                for row in region['instructions']
                if function['offset'] <= row['offset'] < function['end_offset']]
        matches = [rows[i:i+4] for i in range(len(rows)-3)
                   if [row['operation'] for row in rows[i:i+4]] == operations]
        sequence, = matches
        for row in sequence:
            encoded = bytes.fromhex(row['hex'])
            assert row['slot'] == 4
            assert encoded == sources[4][row['offset']:row['offset']+len(encoded)]
        copy_evidence.append(dict(path=path,instructions=sequence))
    # Проверка пересечения таблицы и всех одиннадцати полей скорости с исходным окном сохранения.
    context_source = set(range(0x983B, 0x9A3B))
    transport_addresses = set(range(0x9802, 0x9839))
    speed_addresses = {0x9805+5*index for index in range(11)}
    assert not context_source & transport_addresses
    assert not context_source & speed_addresses
    transition_exclusion = dict(original_sequences=copy_evidence,
        context_source_start=0x983B,context_source_end_exclusive=0x9A3B,
        staging_start=0x4000,flight_destination_start=0x9BBD,bytes_copied=512,
        transport_start=0x9802,transport_end_exclusive=0x9839,
        speed_addresses=sorted(speed_addresses),copied_speed_addresses=[],
        entire_transport_table_excluded_from_this_source_window=True,
        other_copy_or_consumer_paths_exhausted=False)
    # Проверка подготовки секторных запросов SAVE, сама служба TR-DOS не исполняется.
    save_requests = []
    for path, command in (('Source/Station/HandleSaveSlotAction.asm', 6),
                          ('Source/Station/HandleLoadSlotAction.asm', 5)):
        function, = [row for row in functions if row['path'] == path]
        rows = [row for region in flow if region['name'] == function['region']
                for row in region['instructions']
                if function['offset'] <= row['offset'] < function['end_offset']]
        operations = ['LD HL,#983B','LD DE,(#5CEB)','LD B,#02',
                      'LD C,#'+format(command,'02X'),'CALL #3D13']
        sequence, = [rows[i:i+5] for i in range(len(rows)-4)
                     if [row['operation'] for row in rows[i:i+5]] == operations]
        for row in sequence:
            encoded = bytes.fromhex(row['hex'])
            assert row['slot'] == 4
            assert encoded == sources[4][row['offset']:row['offset']+len(encoded)]
        save_requests.append(dict(path=path,command=command,sectors=2,
            buffer_start=0x983B,buffer_end_exclusive=0x983B+2*256,
            instructions=sequence))
    # Сравнение окна подготовки SAVE с тем же блоком, который сохраняется перед полётом.
    assert all(set(range(row['buffer_start'],row['buffer_end_exclusive'])) == context_source
               for row in save_requests)
    save_exclusion = dict(requests=save_requests,speed_fields_in_transfer_buffer=[],
        transport_table_in_transfer_buffer=False,sector_bytes_assumed=256,
        trdos_or_disk_execution_performed=False,all_other_persistence_paths_exhausted=False)
    # Проверка связи с прежней моделью настоящего читателя, не подмена нового расчёта исполнением CPU.
    model_path = ROOT/'Tools/Disasm/Reports/StrideFiveVerification.json'
    model = json.loads(model_path.read_bytes())
    assert model['passed'] and model['accessor_cases']['0xc5f9'] == 65536
    for key in ('all_byte_indices','all_initial_flags','index_high_byte_discarded',
                'physical_disk_and_sector_hashes_checked','exact_CPU_write_sequence_checked'):
        assert model[key]
    result = dict(passed=True,method='original_reader_instructions_and_adjacent_physical_table_domains',
        original_disk_sha256=manifest['sha256'],reader_entry=0xC5F9,reader_original_hex=raw.hex(),
        reader_original_code_sha256=sha256(raw).hexdigest(),all_byte_indices_derived=256,
        ship_base=0x9802,ship_rows=7,skimmer_base=0x9825,skimmer_rows=4,row_stride=5,
        aliases=aliases,previous_CPU_model=model_path.relative_to(ROOT).as_posix(),
        previous_CPU_model_sha256=sha256(model_path.read_bytes()).hexdigest(),
        current_reader_has_no_table_count_check=True,
        conditional_current_reader_of_all_four_TableTonnage_proved=True,
        ordinary_ship_selection_reaches_indices_7_to_10_proved=False,
        actual_skimmer_purchase_or_capacity_use_proved=False,
        fixed_base_reader_speed_exclusion=readers,
        shared_reader_entry_inventory=dict(registered_direct_transfers=shared_entries,
            token_records_checked=102,token_table_sha256=sha256(token_raw).hexdigest(),
            fixed_base_token_entries=table_entries,token_entries_to_shared_ReadAtBase=[],
            fixed_entry_fallthroughs_checked=True,arbitrary_indirect_entries_exhausted=False,
            code_generation_and_unregistered_patches_exhausted=False),
        complete_registered_instruction_transport_literal_inventory=literal_references,
        station_to_flight_copy_speed_exclusion=transition_exclusion,
        save_slot_speed_exclusion=save_exclusion,
        speed_fields_checked=11,arbitrary_ReadAtBase_and_stack_accesses_exhausted=False,
        unknown_speed_fields_purpose_proved=False,CPU_execution_performed_by_this_check=False,
        assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ShipCapacitySkimmerAliasVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Индексы корабельного читателя 7..10 читают TableTonnage четырёх CNSK, штатная достижимость не утверждается.')


if __name__ == '__main__':
    main()
