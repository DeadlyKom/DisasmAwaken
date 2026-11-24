"""Фаза 7B58, проверка счётчика и выбор ветви по потоку 0."""
from collections import Counter
from itertools import product
import json

from CheckActionParameterActivation import flat_action
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from CheckMusicGateTicks import Memory
from ReferenceActionFoldedRandom import step


def inspect_target_index_direct_writers(flow, disk, entries, flat):
    """Прямые индексные и абсолютные писатели с сохранением контекста оверлея."""
    import re
    from hashlib import sha256
    source_map_bytes=(ROOT/'Tools/Disasm/Reports/SourceMap.json').read_bytes()
    span=next(row for row in json.loads(source_map_bytes)
        if row['path']=='Source/Action/Data/ObjectRecords.asm')
    assert span['origin']==0xA100 and span['length']==26*64
    start=entries[span['slot']]['offset']+span['offset']
    pool=disk[start:start+span['length']]
    assert sha256(pool).hexdigest()==span['sha256']
    assert bytes(flat[0xA100:0xA780])==pool
    fields={0xA126+64*index:index for index in range(26)}
    initial_values=[pool[64*index+0x26] for index in range(26)]
    assert initial_values==[0]*26
    indexed=[];absolute=[];checked=0;stores=0
    for phase in flow:
        for row in phase['instructions']:
            raw=bytes.fromhex(row['hex'])
            position=entries[row['slot']]['offset']+row['offset']
            assert disk[position:position+len(raw)]==raw
            checked+=1
            if re.search(r'\((?:IX|IY)\+#26\)',row['operation']):
                indexed.append(dict(region=phase['name'],instruction=row))
            is_absolute=(raw[0] in (0x22,0x32) or raw[:2] in (
                b'\xdd\x22',b'\xfd\x22',b'\xed\x43',b'\xed\x53',b'\xed\x63',b'\xed\x73'))
            match=re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|BC|DE|HL|SP|IX|IY)',row['operation'])
            assert bool(match)==is_absolute
            if not match:continue
            stores+=1;address=int(match[1],16);width=1 if match[2]=='A' else 2
            overlaps=[dict(address=(address+byte)&65535,record_index=fields[(address+byte)&65535])
                for byte in range(width) if ((address+byte)&65535) in fields]
            if overlaps:absolute.append(dict(region=phase['name'],instruction=row,overlaps=overlaps))
    assert checked==50957 and stores==2514
    assert {(row['region'],row['instruction']['address']) for row in indexed}=={
        ('Action',0x7DC1),('Action',0xF0BE)}
    assert {row['instruction']['address'] for row in absolute}=={
        0x6927,0x6991,0x6A09,0x6A98,0x6B17,0x701A,0x71AD,0x7371,0x75C7}
    assert all(row['region']=='Station' and row['instruction']['operation']=='LD (#A265),HL'
        and row['overlaps']==[dict(address=0xA266,record_index=5)] for row in absolute)
    station={row['address']:row for phase in flow if phase['name']=='Station'
        for row in phase['instructions']}
    assert station[0xA264]['operation']=='CALL #0000'
    return dict(instructions_physically_checked=checked,absolute_store_positions_checked=stores,
        indexed_offset26_references=indexed,absolute_numeric_overlaps=absolute,
        station_overlap_owner_instruction=station[0xA264],
        original_index_values=initial_values,pool_sha256=span['sha256'],
        source_map_sha256=sha256(source_map_bytes).hexdigest(),
        direct_indexed_Action_writers=[0x7DC1],direct_absolute_Action_writers=[],
        station_overlaps_are_code_operand_in_another_overlay=True,
        other_index_bases_displacements_block_stack_and_computed_writers_exhausted=False)


def check_odd_copy_target_index_writes():
    """Индекс первой записи из уже проверенного полного префикса 128 копий.

    Документация: ../../../Docs/ActionSpawnSchedule.md#индекс-цели-при-всех-нечётных-копиях
    """
    from hashlib import sha256
    from pathlib import Path
    from CheckActionObjectStreamStorage import check_odd_entries_after_flight_boot
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entry=next(row for row in manifest['entries'] if row['slot']==17)
    source=(ROOT/'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    assert source==disk[entry['offset']:entry['offset']+0xA000]
    evidence=check_odd_entries_after_flight_boot(stop_at_record_tail=True,observe_class=True)
    assert evidence['forced_odd_input_indices'] and evidence['stop_boundary']==0xA127
    assert [row['index'] for row in evidence['cases']]==list(range(1,256,2))
    profiles=[];values=Counter()
    tail_addresses={0xA100+64*record+offset for record in range(26) for offset in range(0x27,0x40)}
    for row in evidence['cases']:
        prefix=bytes.fromhex(row['first_record_written_prefix_hex'])
        written=len(prefix)>0x26
        item=dict(copy_index=row['index'],source=row['source'],predicted_copy_bytes=row['predicted_bytes'],
            checked_copy_bytes=row['checked_bytes'],field_address=0xA126,
            field_written=written,stopped_at_first_tail_byte=row['stopped_at_first_record_tail_byte'])
        if written:
            value=prefix[0x26]
            assert row['source']+0xA126-0x9F1C<row['source']+row['predicted_bytes']
            values[value]+=1
            target=0x9B27+12*value
            item.update(value=value,source_address=row['source']+0xA126-0x9F1C,
                target_start_by_formula=target,
                record_tail_addresses_by_formula=sorted(set(range(target,target+12))&tail_addresses))
        profiles.append(item)
    result=dict(passed=True,source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        observer_script_sha256=sha256((ROOT/'Tools/Disasm/Research/CheckActionObjectStreamStorage.py').read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],profiles=profiles,original_odd_index_cases=128,
        written_field_profiles=sum(values.values()),value_counts={str(k):v for k,v in sorted(values.items())},
        source_and_field_bytes_from_checked_CPU_write_prefix=True,
        boundary=0xA127,copy_continued_past_first_tail_byte=False,
        snapshot_frame_entry=evidence['snapshot_frame_entry'],TRDOS_substituted=True,
        original_pointer_table_unchanged=True,input_indices_forced=True,
        target_address_classification_is_arithmetic_only=True,
        same_RAM_target_consumer_executed=False,natural_odd_index_proved=False,
        IRQ_execution=False,assembly_executed=False,native_execution=False)
    (reports/'ActionOddCopyWideTargetIndexVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,odd_indices=128,written_fields=sum(values.values()),
        values=sorted(values),tail_address_formula_profiles=sum(bool(row.get('record_tail_addresses_by_formula')) for row in profiles))))


def check_odd_copy_target_reader_chain():
    """Полная копия 23 и подготовленный читатель на той же RAM без замены поля.

    Документация: ../../../Docs/ActionSpawnSchedule.md#копия-23-и-чтение-цели-на-той-же-ram
    """
    from hashlib import sha256
    from pathlib import Path
    from CheckActionObjectStreamStorage import TrackedStorage,put,trace_flight,packet
    from CheckScreenUpdate import PortTrace
    from CheckWideTargetRecordTailReads import READ_SITES,STORES
    from skoolkit.simutils import H,L,IYh,IYl,IXh,IXl
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    source=(ROOT/'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    start=entries[17]['offset'];assert source==disk[start:start+len(source)]
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    code={row['address']:row for phase in json.loads(flow_bytes) if phase['name']=='Action'
        for row in phase['instructions']}
    class ChainStorage(TrackedStorage):
        registers=None
        read_target=False
        def __getitem__(self,address):
            value=super().__getitem__(address)
            if (self.recording and self.read_target and isinstance(address,int)
                    and self.registers[PC] in READ_SITES and 0xA31F<=address<0xA32B):
                self.target_reads.append(dict(PC=self.registers[PC],address=address,value=value))
            return value
        def __setitem__(self,address,value):
            if self.recording and address==0xA126:
                self.index_writes.append(dict(PC=self.registers[PC],address=address,value=value,
                    source_address=self.registers[H]*256+self.registers[L]))
            super().__setitem__(address,value)
    memory=ChainStorage(out7ffd=0x10);put(memory,0x6000,source)
    boot=Simulator(memory,{'PC':0x6000,'SP':0x5FFF,'IY':0x5C3A})
    flight=trace_flight(['--frames','2'],boot_simulator=boot,save_reports=False)
    assert flight['reason']=='requested_frame_entries' and boot.registers[PC]==0xA85E
    memory.out7ffd(0x14);snapshot=bytes(memory[0:0x10000]);memory.out7ffd(0x10)
    pointer=snapshot[0x9E23]|snapshot[0x9E24]<<8
    raw,_,_=packet(snapshot,pointer)
    assert len(raw)==704 and 0x9F1C+len(raw)<0xAAE2
    put(memory,0x5FFE,(0xFF,0x3F))
    cpu=Simulator(memory,{'PC':0xAAE2,'SP':0x5FFE,'HL':0x23},config={'fast_ldir':False,'fast_djnz':False})
    memory.registers=cpu.registers;memory.index_writes=[];memory.target_reads=[]
    memory.targets=set(range(0x9F1C,0x9F1C+len(raw)));memory.written=set();memory.old_reads=[]
    memory.writes=[];memory.recording=True
    ports=PortTrace(cpu);cpu.set_tracer(ports)
    def execute(stop,limit):
        for _ in range(limit):
            pc=cpu.registers[PC]
            if pc==stop:return
            row=code[pc];op=bytes.fromhex(row['hex'])
            position=entries[row['slot']]['offset']+row['offset']
            assert disk[position:position+len(op)]==op==bytes(memory[pc:pc+len(op)])
            cpu.run()
        raise AssertionError(('copy_target_chain_limit',stop,cpu.registers[PC]))
    execute(0x3FFF,10000);memory.recording=False
    assert cpu.registers[SP]==0x6000 and memory.o7ffd==0x10
    assert bytes(memory[0x9F1C:0x9F1C+len(raw)])==raw
    assert memory.written==memory.targets and not memory.old_reads
    assert len(memory.index_writes)==1
    index_write=memory.index_writes[0]
    assert {k:index_write[k] for k in ('address','value','source_address')}==dict(
        address=0xA126,value=0xAA,source_address=0x47CE),index_write
    assert code[index_write['PC']]['operation'] in ('LDI','LDIR')
    assert ports.writes==[(0x7FFD,0x14),(0x7FFD,0x10)]
    # Подготовка только входа читателя, скопированное поле и вся RAM сохраняются.
    before=[bytearray(bank) for bank in memory.banks]
    values=bytes(memory[0xA31F:0xA32B])
    cpu.registers[PC]=0xF0BE;cpu.registers[SP]=0x5FFE
    cpu.registers[IXh]=0xA1;cpu.registers[IXl]=0
    memory.read_target=True;memory.writes=[];memory.recording=True
    execute(0x7EF0,1000);memory.recording=False
    assert [(row['PC'],row['address']) for row in memory.target_reads]==list(zip(READ_SITES,range(0xA31F,0xA32B)))
    assert bytes(row['value'] for row in memory.target_reads)==values
    expected=[(5,0x1FFC,0xD0),(5,0x1FFD,0xF0)]
    for address,offset in STORES:
        expected.extend((5,(address+byte)&0x3FFF,values[offset+byte]) for byte in (0,1))
    assert Counter(memory.writes)==Counter(expected)
    for bank,offset,value in expected:before[bank][offset]=value
    assert all(bytes(bank)==bytes(wanted) for bank,wanted in zip(memory.banks,before))
    assert memory[0xA126]==0xAA and cpu.registers[SP]==0x5FFC
    assert cpu.registers[IYh]*256+cpu.registers[IYl]==0xA31F
    result=dict(passed=True,source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        forced_copy_index=0x23,source_pointer=pointer,copy_bytes=len(raw),copy_return_SP=0x6000,
        dependency_script_sha256={name:sha256((ROOT/'Tools/Disasm/Research'/name).read_bytes()).hexdigest()
            for name in ('CheckActionObjectStreamStorage.py','CheckWideTargetRecordTailReads.py')},
        index_writes=memory.index_writes,target_reads=memory.target_reads,
        tail_reads=[row for row in memory.target_reads if 0xA327<=row['address']<=0xA32A],
        consumer_entry=0xF0BE,stop_before=0x7EF0,selected_target=0xA31F,
        all_eight_banks_compared_after_reader=True,same_CPU_and_RAM_after_copy=True,
        fields_or_target_bytes_replaced=False,reader_PC_SP_IX_prepared=True,
        full_copy_return_checked=True,geometry_and_native_record_state_dispatch_not_executed=True,
        natural_odd_index_proved=False,TRDOS_substituted=True,IRQ_execution=False,
        assembly_executed=False,native_execution=False)
    (reports/'ActionOddCopyWideTargetReaderChainVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,copy_bytes=len(raw),index=0xAA,target=0xA31F,
        target_reads=len(memory.target_reads),tail_reads=len(result['tail_reads']))))


def inspect_noise_index_field_aliases():
    """Адреса четырёх известных смещений ROM IRQ при IY из конца шумового растра.

    Документация: ../../../Docs/ActionSpawnSchedule.md#шумовой-растр-и-поля-индексов
    """
    from hashlib import sha256
    from pathlib import Path
    from CheckActionNoiseExit import ROM48,ROM128
    from VerifySources import structure_symbols
    reports=ROOT/'Tools/Disasm/Reports'
    symbols=structure_symbols()
    assert symbols['FACTIONRECORD']==64
    assert symbols['FACTIONRECORD.MODELOFFSET']==6 and symbols['FACTIONRECORD.WIDETARGETINDEX']==0x26
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    flow_bytes=(reports/'ControlFlow.json').read_bytes();flow=json.loads(flow_bytes)
    rows={phase['name']:{row['address']:row for row in phase['instructions']} for phase in flow}
    checked=[]
    def check(region,pc,operation):
        row=rows[region][pc];assert row['operation']==operation
        raw=bytes.fromhex(row['hex']);start=entries[row['slot']]['offset']+row['offset']
        assert disk[start:start+len(raw)]==raw
        checked.append(dict(region=region,instruction=row))
    for pc,operation in ((0x6070,'LD A,R'),(0x6072,'LD L,A'),(0x6073,'LD H,#05'),
        (0x6075,'LD BC,#0C00'),(0x6078,'LDIR')):check('Action',pc,operation)
    copy_entries=[(phase['name'],row['address']) for phase in flow for row in phase['instructions']
        if row['operation'] in ('CALL #AAE2','JP #AAE2')]
    assert set(copy_entries)=={('Action',0xD5CD),('ThreeD',0xD5CD)}
    for region in ('Action','ThreeD'):
        for pc,operation in ((0xD5C9,'LD A,(#9B8E)'),(0xD5CC,'LD L,A'),(0xD5CD,'CALL #AAE2')):
            check(region,pc,operation)
    offsets=(1,7,0x30,0x40)
    fields={0xA100+64*record+field:(record,name) for record in range(26)
        for field,name in ((6,'ModelOffset'),(0x26,'WideTargetIndex'))}
    roms=[];cases=0
    for path in (ROM48,*ROM128):
        raw=Path(path).read_bytes();profiles=[]
        for refresh_value in range(256):
            source=0x500+refresh_value+0xC00-2
            iy=int.from_bytes(raw[source:source+2],'little')
            addresses=[(iy+offset)&65535 for offset in offsets]
            assert not set(addresses).intersection(fields)
            profiles.append(dict(R=refresh_value,last_word_source=source,IY=iy,
                indexed_addresses=addresses))
            cases+=len(offsets)
        if Path(path).name in ('48.rom','128-1.rom'):
            assert profiles[0x95]['IY']==0xA72B
            assert profiles[0x95]['indexed_addresses'][0]==0xA72C
        roms.append(dict(name=Path(path).name,sha256=sha256(raw).hexdigest(),profiles=profiles))
    assert cases==3072 and len(fields)==52
    result=dict(passed=True,source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        checked_original_prefixes=checked,registered_direct_copy_entries=copy_entries,
        ROMs=roms,offsets=list(offsets),checked_indexed_addresses=cases,
        record_fields_checked=52,field_overlaps=[],CPU_execution=False,
        assumptions=['IY equals the last two bytes of the 3072-byte ROM noise copy',
            'source ROM and both last raster bytes remain unchanged until the viewport copy',
            'only the four named IY displacements, not every ROM memory access'],
        known_tail_alias_95_A72C_control_checked=True,
        original_noise_R_is_not_a_direct_OBJECT3D_index=True,
        other_ROM_accesses_IRQ_paths_or_native_state_exhausted=False,
        global_model_parity_or_target_index_bound_proved=False,
        assembly_executed=False,native_execution=False)
    (reports/'ActionNoiseModelIndexAliasesInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,ROMs=3,indexed_addresses=cases,checked_fields=52,overlaps=0)))


def check_target_index_range():
    """Исходный участок после потока 5 до вызова шага либо общего завершения.

    Документация: ../../../Docs/ActionSpawnSchedule.md#диапазон-записываемого-индекса-широкой-цели
    """
    from hashlib import sha256
    from pathlib import Path
    from VerifySources import structure_symbols
    reports=ROOT/'Tools/Disasm/Reports'
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    flow=json.loads(flow_bytes)
    code={row['address']:row for phase in flow if phase['name']=='Action'
        for row in phase['instructions'] if 0x7DAE<=row['address']<0x7DD1}
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    flat=flat_action()
    for row in code.values():
        raw=bytes.fromhex(row['hex'])
        start=entries[row['slot']]['offset']+row['offset']
        assert disk[start:start+len(raw)]==raw
        assert bytes(flat[row['address']:row['address']+len(raw)])==raw
    assert code[0x7DAF]['operation']=='AND #07'
    assert code[0x7DC1]['operation']=='LD (IX+#26),A'
    assert structure_symbols()['FACTIONRECORD.WIDETARGETINDEX']==0x26
    direct_writers=inspect_target_index_direct_writers(flow,disk,entries,flat)
    memory=Memory(flat);sim=Simulator(memory,config={'fast_djnz':False})
    output=0xA100+0x26
    generated=Counter();preserved=set();per_count={};cases=0
    for count in range(256):
        selected_values=set()
        for random_low in range(256):
            memory.recording=False
            old=random_low^count
            memory[0x688B]=count;memory[output]=old
            sim.registers[:]=get_registers({'PC':0x7DAE,'SP':0xBFFE,'IX':0xA100,
                'IY':0x1234,'HL':0xA500|random_low,'DE':0x5678,'BC':0x9ABC,
                'AF':((random_low*37+count)&255)*256+((count*13+random_low)&255),
                'R':(random_low+count)&255},None,False)
            memory.writes=[];memory.recording=True
            for _ in range(100):
                pc=sim.registers[PC]
                if pc in (0x7DD1,0x7DD4):break
                row=code[pc];raw=bytes.fromhex(row['hex'])
                assert bytes(memory[pc:pc+len(raw)])==raw
                sim.run()
            else:raise AssertionError(('target_index_loop',count,random_low))
            memory.recording=False
            assert sim.registers[SP]==0xBFFE
            if count==0:
                assert sim.registers[PC]==0x7DD4 and memory.writes==[] and memory[output]==old
                preserved.add(old)
            else:
                candidate=random_low&7
                expected=next(candidate//(2**power) for power in range(4)
                    if candidate//(2**power)<count)
                assert sim.registers[PC]==0x7DD1
                assert memory.writes==[(output,expected)] and memory[output]==expected
                assert sim.registers[10]*256+sim.registers[11]==0x9B27+12*expected
                assert 0<=expected<=7 and expected<count
                generated[expected]+=1;selected_values.add(expected)
            cases+=1
        per_count[count]=sorted(selected_values)
    assert cases==65536 and set(generated)==set(range(8)) and preserved==set(range(256))
    assert all(per_count[count]==list(range(min(count,8))) for count in range(1,256))
    result=dict(passed=True,source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        direct_writer_census=direct_writers,
        cases=cases,entry=0x7DAE,stop_before_step_call=0x7DD1,zero_count_stop=0x7DD4,
        generated_index_counts={str(k):v for k,v in sorted(generated.items())},
        indices_by_count={str(k):v for k,v in per_count.items()},
        zero_count_preserved_values=sorted(preserved),
        recorded_write_address=output,generated_target_address_interval=[0x9B27,0x9B7B],
        all_recorded_writes_checked=True,stack_not_written=True,
        random_word_generator_not_executed=True,step_and_finish_not_executed=True,
        all_other_writers_or_initial_values_exhausted=False,
        record_tail_unused_or_global_index_bound_proved=False,
        IRQ_execution=False,assembly_executed=False,native_execution=False)
    (reports/'ActionSpawnWideTargetIndexVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,cases=cases,generated_indices=sorted(generated),
        zero_count_preserves_all_256_previous_values=True)))


def check_model_table_rows():
    flat = flat_action()
    table = 0x7AC6
    detached = 0x7B48
    first_record = 0xA100
    profiles = []
    for code, substituted in (*((code, False) for code in range(10)), (9, True)):
        memory = Memory(flat.copy())
        word_address = table + 2 * code
        if substituted:
            memory[word_address:word_address + 2] = [detached & 0xFF, detached >> 8]
        pointer = memory[word_address] | memory[word_address + 1] << 8
        sim = Simulator(memory)
        pairs = []
        for variant in range(8):
            initial = get_registers({'PC': 0x7BDB, 'SP': 0xBFFE, 'IX': first_record,
                                     'BC': code, 'R': (variant - 13) & 7}, None, False)
            sim.registers[:] = initial
            address = pointer + 2 * variant
            model, parameter = memory[address:address + 2]
            memory.writes = []
            memory.recording = True
            sim.run(0x7BDB, 0x7BF5)
            assert sim.registers[6] * 256 + sim.registers[7] == address
            sim.run(0x7BF5, 0x7BFE)
            memory.recording = False
            assert sim.registers[SP] == 0xBFFE
            assert memory.writes == [(first_record + 0x12, code),
                                     (first_record + 6, model), (first_record + 0x0F, parameter)]
            pairs.append((model, parameter))
        profiles.append(dict(class_code=code, pointer=pointer, pointer_substituted=substituted, pairs=pairs))
    assert profiles[-2]['pointer'] == 0x6440 and profiles[-1]['pointer'] == detached
    assert all(not model & 1 for model, _ in profiles[-1]['pairs'])
    return dict(total_cases=len(profiles) * 8, profiles=profiles,
                original_reader_executed=True, detached_game_selection_proved=False)


def inspect_copy_index_domain():
    """Область индексов копии из исходных классов 0..8 и условного класса 9."""
    from hashlib import sha256
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    flat=flat_action()
    # Проверка инструкций выборки и физического источника всех читаемых пар.
    checked=0;near_operations=[]
    flow=json.loads((reports/'ControlFlow.json').read_bytes())
    for region in flow:
        if region['name']!='Action':continue
        for row in region['instructions']:
            selector=0x7BDB<=row['address']<0x7BFE
            near_prefix=0xE1A0<=row['address']<0xE1B2
            if not (selector or near_prefix):continue
            raw=bytes.fromhex(row['hex']);start=entries[row['slot']]['offset']+row['offset']
            assert bytes(flat[row['address']:row['address']+len(raw)])==raw==disk[start:start+len(raw)]
            checked+=int(selector)
            if near_prefix:near_operations.append(row['operation'])
    assert checked==22
    assert near_operations==['LD A,D','AND A','JP M,#E0E2','CP #1F','LD A,(#9B8E)',
                             'JP P,#E1B2','ADD A,#02','LD (#9B8E),A']
    # Ядро перенесено из файлового смещения #023D в #6000, оба источника ниже внутри ядра.
    def verify_transferred(address,length):
        assert 0x6000<=address and address+length<=0x7F8F
        offset=address-0x6000+0x23D
        assert bytes(flat[address:address+length])==disk[entries[17]['offset']+offset:entries[17]['offset']+offset+length]
    verify_transferred(0x7AC6,20)
    result=check_model_table_rows()
    profiles=[row for row in result['profiles'] if not row['pointer_substituted']]
    for row in profiles:
        pointer=row['pointer']
        verify_transferred(pointer,16)
    ordinary={model for row in profiles if row['class_code']<9 for model,_ in row['pairs']}
    class9={model for model,_ in profiles[9]['pairs']}
    odd=sorted(value for value in class9 if value&1)
    near=sorted((value+2)&255 for value in odd)
    assert odd==[0x11,0xA1,0xDD] and near==[0x13,0xA3,0xDF]
    assert all(not value&1 for value in ordinary)
    assert 0x3D not in ordinary|class9|{(value+2)&255 for value in ordinary|class9}
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],instruction_sites_checked=checked,
        real_reader_profiles=len(profiles)*8,substituted_pointer_control_profiles=8,
        near_prefix_instruction_sites_checked=len(near_operations),ordinary_classes=list(range(9)),
        ordinary_ModelOffset_values=sorted(ordinary),forced_class9_pair_pointer=profiles[9]['pointer'],
        forced_class9_ModelOffset_values=sorted(class9),forced_class9_odd_values=odd,
        odd_values_after_near_model_addition=near,index_3D_in_this_source_domain=False,
        near_addition_rule_source='ObjectCopyIndexPreparationVerification.json',
        unchanged_original_pointer_words_and_pairs_checked=True,
        unrelated_writers_or_natural_class9_entry_excluded=False,
        assembly_executed=False,native_execution=False)
    (reports/'ActionSpawnCopyIndexDomainInspection.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))
    return report


def main():
    memory = Memory(flat_action())
    memory[0xBFFE:0xC000] = [255, 63]
    sim = Simulator(memory)
    outcomes = Counter()
    for phase, counter, limit in product(range(256), range(256), (0, 0xFD, 255)):
        seed = (phase * 109 + counter * 73 + limit * 281) & 65535
        fold = (phase ^ counter) & 255
        memory[0x7B59], memory[0x7B61], memory[0x7B6B] = phase, counter, limit
        memory[0xEBDE:0xEBE1] = [seed & 255, seed >> 8, fold]
        writes = [(0x7B59, (phase >> 1) | ((phase & 1) << 7))]
        target, stack, path = 0x3FFF, 0xC000, 'even_return'
        if phase & 1:
            stack = 0xBFFE
            if 1 <= counter <= 128:
                target, path = 0x79A8, 'countdown'
            else:
                value = step(seed, fold)
                target, path = (0x794B, 'fallback') if value['word'] & 255 < limit else (0x7B6F, 'allocate')
        sim.registers[:] = get_registers({'PC': 0x7B58, 'SP': 0xBFFE}, None, False)
        memory.writes = []
        memory.recording = True
        for _ in range(100):
            if sim.registers[PC] in (0x3FFF, 0x79A8, 0x794B, 0x7B6F):
                break
            sim.run()
        memory.recording = False
        context = (phase, counter, limit, path)
        assert sim.registers[PC] == target and sim.registers[SP] == stack, context
        if path in ('fallback', 'allocate'):
            assert memory[0xEBDE:0xEBE1] == [value['word'] & 255, value['word'] >> 8, value['fold']], context
            assert all(address in (0x7B59, 0xEBDE, 0xEBDF, 0xEBE0, 0xBFFA, 0xBFFB, 0xBFFC, 0xBFFD)
                       for address, _ in memory.writes), context
            assert memory.writes[:1] == writes
        else:
            assert memory.writes == writes, context
        outcomes[path] += 1
    report = dict(passed=True, total_cases=outcomes.total(), outcomes=dict(outcomes),
                  physical_model_rows=check_model_table_rows(),
                  all_phase_and_countdown_bytes=True, stops_before_record_selection=True, assembly_executed=False)
    payload = json.dumps(report, indent=2) + '\n'
    (ROOT / 'Tools/Disasm/Reports/ActionSpawnScheduleVerification.json').write_text(payload, encoding='utf-8')
    print(payload)


if __name__ == '__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--target-index-only',action='store_true')
    group.add_argument('--target-index-copy-writes',action='store_true')
    group.add_argument('--target-index-copy-chain',action='store_true')
    group.add_argument('--target-index-noise-aliases',action='store_true')
    args=parser.parse_args()
    if args.target_index_noise_aliases:
        inspect_noise_index_field_aliases()
    elif args.target_index_copy_chain:
        check_odd_copy_target_reader_chain()
    elif args.target_index_copy_writes:
        check_odd_copy_target_index_writes()
    elif args.target_index_only:
        check_target_index_range()
    else:
        main()
