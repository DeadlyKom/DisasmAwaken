"""Домены переключателей opcode, условия режимов отделены от доказанных писателей.

Документация: ../../../Docs/ModifiedOpcodeDomains.md
"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re

from InspectZ80 import ROOT,decoder


def music_e_rearm_domains(rows,mutations):
    """Семь копий E после LD DE,0618 до обратного EXX рабочего комплекта."""
    root,stop=0xDE2B,0xDF85
    part={pc:r for pc,r in rows.items() if root<=pc<stop}
    assert len(part)==144 and part[root]['operation']=='LD DE,#0618'
    assert rows[stop]['operation']=='EXX'
    expected={0xDE93:(0xDE90,0xDDDC),0xDEAB:(0xDEA3,0xE64E),
        0xDEB6:(0xDEAE,0xE659),0xDF21:(0xDF1E,0xDDFC),
        0xDF39:(0xDF31,0xE69F),0xDF44:(0xDF3C,0xE6AA),0xDF7C:(0xDF6B,0xDB9C)}
    successors={}
    predecessors={pc:set() for pc in (*part,stop)}
    # Проверка сохранения E всеми командами участка, при исходных допустимых переключениях opcode.
    for pc,row in part.items():
        op=row['operation']
        assert op.split()[0] in {'LD','JR','CPL','DEC','OR','XOR'}
        if pc!=root:
            assert not re.match(r'LD (?:D|E|DE),|DEC (?:D|E|DE)$',op),(hex(pc),op)
        next_pc=pc+len(bytes.fromhex(row['hex']))
        destinations={next_pc}
        branch=re.fullmatch(r'JR(?: [A-Z]+,| )#([0-9A-F]{4})',op)
        if branch:
            # Оба продолжения также покрывают переключение JR в двухбайтовое LD B,n.
            destinations.add(int(branch[1],16))
        assert destinations<=part.keys()|{stop}
        successors[pc]=destinations
        for destination in destinations:
            predecessors[destination].add(pc)
    pending=[root]
    visited=set()
    while pending:
        pc=pending.pop()
        if pc==stop or pc in visited:
            continue
        visited.add(pc)
        pending.extend(successors[pc])
    sites=[]
    for writer,(target,constant_writer) in expected.items():
        assert writer in visited
        assert rows[writer-1]['operation']=='LD A,E' and bytes.fromhex(rows[writer-1]['hex'])==b'\x7B'
        assert predecessors[writer]=={writer-1}
        assert rows[writer]['operation']==f'LD (#{target:04X}),A'
        offset=target-0xDB00
        touching=[m for m in mutations if m.get('target_slot')==10
                  and m['target_offset']<=offset<m['target_offset']+m['size']]
        assert {(m['region'],m['writer'],m['target'],m['size']) for m in touching}=={
            ('Music',writer,target,1),('Music',constant_writer,target,1)}
        assert rows[constant_writer-2]['operation']=='LD A,#06'
        assert rows[constant_writer]['operation']==f'LD (#{target:04X}),A'
        raw=bytes.fromhex(rows[target]['hex'])
        assert len(raw)==2 and raw[0]==0x18
        sites.append(dict(region='Music',writer=writer,target=target,
            frame_root=root,frame_stop_before=stop,value_from_E=0x18,
            constant_writer=constant_writer,registered_target_writer_count=2,
            guarded_target_opcode_domain=[0x06,0x18],data_memory_store_created=False))
    return dict(root=root,stop_before=stop,original_instructions=144,visited_instructions=len(visited),
        all_branch_outcomes_included=True,source_E=0x18,sites=sites,
        correct_staging_opcode_forms_and_original_instruction_lengths_required=True,
        entry_through_root_and_no_external_E_change_required=True,
        arbitrary_middle_entries_unregistered_writes_and_IRQ_exhausted=False)


def music_marker_copy_domains(rows,mutations):
    """Сохранение области маркеров короткими EXX-участками и их конечное копирование."""
    starts={0xE3F4:'H',0xE416:'B',0xE42A:'B',0xE484:'B',0xE4A1:'H',
        0xE4C3:'B',0xE4D7:'B',0xE538:'B',0xE61F:'E',0xE643:'E',0xE670:'E',0xE694:'E'}
    islands=[]
    for start,register in starts.items():
        assert [rows[start+i]['operation'] for i in range(3)]==['EXX',f'LD {register},D','EXX']
        assert all(len(bytes.fromhex(rows[start+i]['hex']))==1 for i in range(3))
        islands.append(dict(start=start,register=register,source='alternate_D',
            alternate_D_unchanged=True,copy_value_if_alternate_D_06=6))
    # Проверка всех EXX в области декодеров и их командных обработчиков.
    exx={pc for pc,row in rows.items() if 0xE3BF<=pc<0xE6B4 and row['operation']=='EXX'}
    assert exx=={start+i for start in starts for i in (0,2)}
    assert rows[0xDF83]['operation']=='LD H,E' and rows[0xDF84]['operation']=='LD B,E'
    assert rows[0xDF85]['operation']=='EXX'
    assert rows[0xE38A]['operation']=='LD DE,#0618'
    assert rows[0xE38D]['operation']=='LD H,E' and rows[0xE38E]['operation']=='LD B,E'
    assert rows[0xE38F]['operation']=='EXX'
    assert rows[0xDFD6]['operation']=='EXX' and rows[0xE3AC]['operation']=='EXX'
    marker_states=set(product((6,24),repeat=3))
    transfers=0
    # Проверка замкнутости восьми состояний маркеров относительно всех двенадцати копий D'=06.
    for state in marker_states:
        for register in starts.values():
            changed=list(state)
            changed[('B','H','E').index(register)]=6
            assert tuple(changed) in marker_states
            transfers+=1
    assert len(marker_states)==8 and transfers==96
    configurations={0xDFD8:(0xDE61,'B'),0xDFDC:(0xDE31,'H'),0xDFE0:(0xDE72,'E'),
        0xE3AE:(0xDEEF,'B'),0xE3B2:(0xDEBF,'H'),0xE3B6:(0xDF00,'E')}
    sites=[]
    for writer,(target,register) in configurations.items():
        assert rows[writer-1]['operation']==f'LD A,{register}'
        assert rows[writer]['operation']==f'LD (#{target:04X}),A'
        raw=bytes.fromhex(rows[target]['hex'])
        assert len(raw)==2 and raw[0]==0x18
        offset=target-0xDB00
        touching=[r for r in mutations if r.get('target_slot')==10
                  and r['target_offset']<=offset<r['target_offset']+r['size']]
        assert len(touching)==1 and touching[0]['region']=='Music' and touching[0]['writer']==writer
        variants=[]
        for value in (0x06,0x18):
            flat=[0]*65536
            flat[target:target+2]=raw
            flat[target]=value
            instruction,*_=decoder(flat).disassemble(target,target+1,'h')
            assert len(instruction.bytes)==2
            assert instruction.operation.startswith('LD B,' if value==6 else 'JR ')
            variants.append(dict(opcode=value,operation=instruction.operation))
        sites.append(dict(region='Music',writer=writer,target=target,source_register=register,
            conditional_marker_domain=[6,24],variants=variants,creates_data_memory_store=False))
    return dict(marker_islands=islands,marker_island_instructions=36,sites=sites,
        abstract_marker_states=8,single_island_abstract_transfers=transfers,
        initial_marker_values_required=[0x18],alternate_D_required=6,
        repeated_listed_islands_preserve_marker_domain=[6,24],
        all_EXX_in_decoder_span_accounted_for=True,
        full_decoder_deferred_stack_and_arbitrary_handler_closure_proved=False,
        entry_through_balanced_islands_and_final_control_EXX_required=True,
        other_commands_required_to_preserve_alternate_pairs=True,
        unsupported_stream_handlers_external_writes_and_IRQ_exhausted=False)


def intro_opcode_domains(rows,mutations):
    """Двухкомандная заплатка развёртки и замена CALL хвостовым JP."""
    expected={0x67F1:'LD A,#00',0x67F3:'ADD A,#80',0x67F5:'LD (#67F2),A',
        0x67F8:'LD HL,#0000',0x67FB:'JR NZ,#67FF',0x67FD:'LD H,#14',
        0x67FF:'LD (#6839),HL',0x6839:'NOP',0x683A:'NOP',
        0x6DB7:'LD A,#C3',0x6DB9:'LD (#6BDA),A',0x6BDA:'CALL #6BE3'}
    # Проверка всех команд, от которых зависит вычисляемое значение заплатки.
    for pc,operation in expected.items():
        assert rows[pc]['operation']==operation,(hex(pc),rows[pc]['operation'])
    registrations=[r for r in mutations if r['region']=='Intro' and r['target']==r['target_instruction']]
    assert {(r['writer'],r['target'],r['size']) for r in registrations}=={
        (0x67FF,0x6839,2),(0x6DB9,0x6BDA,1)}
    # Точная область значений для всех байтов исходной фазы, без предположения только 00/80.
    words={0x1400 if ((phase+0x80)&255)==0 else 0 for phase in range(256)}
    assert words=={0,0x1400}
    variants=[]
    for word in sorted(words):
        flat=[0]*65536
        flat[0x6839:0x683B]=word.to_bytes(2,'little')
        decoded=decoder(flat).disassemble(0x6839,0x683B,'h')
        operations=[instruction.operation for instruction in decoded]
        assert operations==['NOP','INC D' if word else 'NOP']
        assert sum(len(instruction.bytes) for instruction in decoded)==2
        variants.append(dict(word=word,bytes=word.to_bytes(2,'little').hex(),operations=operations))
    raw=bytes.fromhex(rows[0x6BDA]['hex'])
    assert raw==bytes.fromhex('cde36b')
    flat=[0]*65536
    flat[0x6BDA:0x6BDD]=raw
    flat[0x6BDA]=0xC3
    decoded,*_=decoder(flat).disassemble(0x6BDA,0x6BDB,'h')
    assert decoded.operation=='JP #6BE3' and bytes(decoded.bytes)==bytes.fromhex('c3e36b')
    return dict(original_operations_checked=len(expected),phase_byte_domain_size=256,
        sites=[dict(region='Intro',writer=0x67FF,target=0x6839,size=2,
                    original_instruction_count=2,variants=variants,
                    value_1400_requires_original_phase=0x80,new_memory_store_created=False),
               dict(region='Intro',writer=0x6DB9,target=0x6BDA,size=1,opcode=0xC3,
                    original_operation='CALL #6BE3',patched_operation='JP #6BE3',
                    target_address_unchanged=True,CPU_return_push_removed=True,new_memory_store_created=False)],
        entry_through_checked_value_preparation_required=True,
        all_other_writers_middle_entries_and_IRQ_exhausted=False,
        full_interlaced_frame_or_mirrored_phase_not_executed=True)


def station_cursor_overlay(codes,mutations,disk_hash):
    """Первоначальный код bootstrap и последующее поле курсора по одному адресу."""
    registrations=[r for r in mutations if r['region']=='StationBoot' and r['writer']==0x42AC]
    assert len(registrations)==1
    record=registrations[0]
    assert record['target']==record['target_instruction']==0x6309 and record['size']==2
    assert record['target_operation']=='LD (HL),L'
    boot=codes['StationBoot']
    assert boot[0x6309]['operation']=='LD (HL),L' and boot[0x630A]['operation']=='LDIR'
    assert boot[0x42A9]['operation']=='LD HL,#993D'
    assert boot[0x42AC]['operation']=='LD (#6309),HL'
    assert boot[0x42B2]['operation']=='JP #9A59'
    assert codes['Map'][0xC0C0]['operation']=='LD HL,(#6309)'
    assert codes['Map'][0xC9FB]['operation']=='LD HL,(#6309)'
    # Cursor объявлен во вложенном Map.inc. Читаем только подключённые исходники переменных.
    from SourcePresentation import structure_source_lines
    variables = '\n'.join(line for _, line in structure_source_lines(ROOT/'Includes/Variables/Include.inc'))
    assert re.search(r'module SecondaryPointState\s+Cursor\s+equ #6309\b',variables)
    path=ROOT/'Tools/Disasm/Reports/StationCursorRuntimeOverlayVerification.json'
    model_bytes=path.read_bytes()
    model=json.loads(model_bytes)
    assert model['passed'] and model['total_cases']==16
    assert model['original_disk_sha256']==disk_hash
    assert model['source_script_sha256']==sha256(
        (ROOT/'Tools/Disasm/Research/CheckStationStartContext.py').read_bytes()).hexdigest()
    assert model['secondary_cursor_word_address']==0x6309 and model['secondary_cursor_word_value']==0x993D
    assert model['secondary_cursor_RAM_word_compared_in_every_profile']
    return dict(region='StationBoot',writer=0x42AC,target=0x6309,size=2,
        original_snapshot_operation='LD (HL),L',runtime_target_kind='state_word',
        runtime_symbol='SecondaryPointState.Cursor',runtime_value=0x993D,
        is_opcode_change_in_checked_startup_phase=False,
        startup_model_report='Tools/Disasm/Reports/StationCursorRuntimeOverlayVerification.json',
        startup_model_report_sha256=sha256(model_bytes).hexdigest(),model_reexecuted_in_static_scan=False,
        original_ModifiedCode_record_preserved=True,
        arbitrary_bootstrap_reexecution_and_other_phases_proved=False)


def inspect():
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={r['slot']:r for r in manifest['entries']}
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    code={}
    checked=0
    # Проверка оригинальных машинных байтов до разбора реестра самомодификации.
    for group in json.loads(flow_bytes):
        code[group['name']]={r['address']:r for r in group['instructions']}
        for row in group['instructions']:
            raw=bytes.fromhex(row['hex'])
            start=entries[row['slot']]['offset']+row['offset']
            assert disk[start:start+len(raw)]==raw
            checked+=1
    modified_bytes=(reports/'ModifiedCode.json').read_bytes()
    mutations=json.loads(modified_bytes)
    opcode_start=[r for r in mutations if r['target']==r['target_instruction']]
    assert len(opcode_start)==88
    # Поиск последующих opcode во всех байтах диапазонов, включая границы соседних исходных команд.
    later_opcode_positions={}
    for region,rows in code.items():
        for row in rows.values():
            raw=bytes.fromhex(row['hex'])
            if raw[0] not in (0xCB,0xED,0xDD,0xFD):
                continue
            positions=(1,3) if raw[0] in (0xDD,0xFD) and len(raw)>1 and raw[1]==0xCB else (1,)
            for position in positions:
                if position<len(raw):
                    later_opcode_positions[(region,row['address']+position)]=row
    later_opcode_sites=[]
    for mutation in mutations:
        for target_byte in range(mutation['target'],mutation['target']+mutation['size']):
            row=later_opcode_positions.get((mutation.get('target_region'),target_byte))
            if row is not None:
                later_opcode_sites.append(dict(region=mutation['region'],writer=mutation['writer'],
                    target_region=mutation['target_region'],target_byte=target_byte,
                    instruction=row['address'],original_hex=row['hex'],original_operation=row['operation']))
    assert {(r['region'],r['writer'],r['target_byte']) for r in later_opcode_sites}=={
        ('Intro',0x6766,0x678E),('Voxel',0xEE67,0xF905)}
    assert len(later_opcode_sites)==2
    families={'Action':('DrawLinearLine',0x8D4E),
              'ThreeD':('DrawLinearLine',0x8D4E),
              'D3D':('RasterizePreviewEdge',0xC26F),
              'Map':('RasterizeMapLine',0xDE3C)}
    line_sites=[]
    covered=set()
    for mutation in opcode_start:
        region=mutation['region']
        if region not in families:
            continue
        name,mode=families[region]
        if Path(mutation['path']).stem!=name:
            continue
        assert mutation['size']==1 and mutation['target_region']==region
        writer,target=mutation['writer'],mutation['target']
        rows=code[region]
        load=rows[writer-3]
        match=re.fullmatch(r'LD A,\(#([0-9A-F]{4})\)',load['operation'])
        assert match
        source=int(match[1],16)
        assert rows[writer]['operation']==f'LD (#{target:04X}),A'
        assert len(bytes.fromhex(load['hex']))==3
        old=rows[target]
        raw=bytes.fromhex(old['hex'])
        if source==mode:
            assert old['operation']=='NOP' and raw==b'\0'
            values={0xA1:'AND C',0xB1:'OR C',0xA9:'XOR C'}
            role='pixel_register_ALU'
        else:
            assert source==mode+1 and raw[0]==0x38 and len(raw)==2
            assert old['operation'].startswith('JR C,')
            destination=(target+2+int.from_bytes(raw[1:],'little',signed=True))&65535
            values={0x30:f'JR NC,#{destination:04X}',0x38:f'JR C,#{destination:04X}'}
            role='byte_cross_conditional_branch'
        decoded=[]
        # Декодирование каждого разрешённого opcode при неизменных остальных байтах команды.
        for value,expected in values.items():
            flat=[0]*65536
            flat[target:target+len(raw)]=raw
            flat[target]=value
            instruction,*_=decoder(flat).disassemble(target,target+1,'h')
            assert instruction.operation==expected and len(instruction.bytes)==len(raw)
            assert bytes(instruction.bytes)[1:]==raw[1:]
            decoded.append(dict(opcode=value,operation=instruction.operation))
        line_sites.append(dict(region=region,writer=writer,target=target,path=mutation['path'],
            mode_source=source,role=role,values=decoded,
            data_address_operand_created=False,instruction_length_preserved=True))
        covered.add((region,writer,target))
    assert Counter(r['region'] for r in line_sites)==Counter({r:8 for r in families})
    assert Counter(r['role'] for r in line_sites)==Counter(pixel_register_ALU=16,byte_cross_conditional_branch=16)
    constant_writers={0xDB9C:0x06,0xDDDC:0x06,0xDDFC:0x06,0xDE25:0xC3,
        0xE3F1:0x2F,0xE49E:0x2F,0xE64E:0x06,0xE659:0x06,0xE69F:0x06,0xE6AA:0x06}
    constant_sites=[]
    music_code=code['Music']
    for mutation in opcode_start:
        if mutation['region']!='Music' or mutation['writer'] not in constant_writers:
            continue
        writer,target=mutation['writer'],mutation['target']
        value=constant_writers[writer]
        assert mutation['size']==1 and mutation['target_region']=='Music'
        # Проверка смежной загрузки константы, не абстрактного значения A из другой ветви.
        load=music_code[writer-2]
        assert load['operation']==f'LD A,#{value:02X}' and bytes.fromhex(load['hex'])==bytes([0x3E,value])
        assert music_code[writer]['operation']==f'LD (#{target:04X}),A'
        row=music_code[target]
        raw=bytes.fromhex(row['hex'])
        flat=[0]*65536
        flat[target:target+len(raw)]=raw
        flat[target]=value
        decoded,*_=decoder(flat).disassemble(target,target+1,'h')
        if value==0x06:
            assert raw[0]==0x18 and len(raw)==2
            expected=f'LD B,#{raw[1]:02X}'
        elif value==0xC3:
            assert raw[0]==0xC3 and len(raw)==3
            expected=row['operation']
        else:
            assert value==0x2F and raw==b'\x2F'
            expected='CPL'
        assert decoded.operation==expected and len(decoded.bytes)==len(raw)
        assert bytes(decoded.bytes)[1:]==raw[1:]
        constant_sites.append(dict(region='Music',writer=writer,target=target,path=mutation['path'],
            immediate_load=writer-2,constant_opcode=value,original_operation=row['operation'],
            patched_operation=decoded.operation,instruction_length_preserved=True,
            creates_data_memory_store=False,
            entry_through_immediate_load_required=True))
        covered.add(('Music',writer,target))
    assert len(constant_sites)==10
    e_rearm=music_e_rearm_domains(music_code,mutations)
    # Проверка обнаружения промежуточной перезаписи E при сохранении размера команды.
    changed_music=dict(music_code)
    probe=next(pc for pc,row in music_code.items() if 0xDE2B<pc<0xDF85 and row['operation']=='LD A,#00')
    changed_music[probe]=dict(music_code[probe],operation='LD E,#19')
    try:
        music_e_rearm_domains(changed_music,mutations)
    except AssertionError:
        E_overwrite_rejected=True
    else:
        raise AssertionError('Перезапись E перед восстановлением opcode не обнаружена')
    for site in e_rearm['sites']:
        covered.add(('Music',site['writer'],site['target']))
    marker_copies=music_marker_copy_domains(music_code,mutations)
    for site in marker_copies['sites']:
        covered.add(('Music',site['writer'],site['target']))
    music_path=reports/'MusicResetOpcodeDomainVerification.json'
    music_bytes=music_path.read_bytes()
    music=json.loads(music_bytes)
    assert music['passed'] and music['cases']==512 and music['opcode_domain']==[1,0x22]
    assert music['original_disk_sha256']==manifest['sha256']
    assert music['control_flow_sha256']==sha256(flow_bytes).hexdigest()
    assert music['modified_code_sha256']==sha256(modified_bytes).hexdigest()
    assert music['source_script_sha256']==sha256(
        (ROOT/'Tools/Disasm/Research/InspectWideCountDirectWriter.py').read_bytes()).hexdigest()
    for profile in music['profiles']:
        covered.add(('Music',profile['writer'],profile['target']))
    tick_bytes=(reports/'MusicTickEntryOpcodeVerification.json').read_bytes()
    tick=json.loads(tick_bytes)
    assert tick['passed'] and tick['phase_cases']==256 and tick['writer_value']==1
    assert tick['original_disk_sha256']==manifest['sha256']
    assert tick['control_flow_sha256']==sha256(flow_bytes).hexdigest()
    assert tick['modified_code_sha256']==sha256(modified_bytes).hexdigest()
    assert tick['source_script_sha256']==sha256(
        (ROOT/'Tools/Disasm/Research/CheckMusicTickEntryOpcode.py').read_bytes()).hexdigest()
    assert tick['registered_entry_opcode_writer_sites']==[0xDE25,0xE3BB]
    assert len([r for r in opcode_start if r['region']=='Music' and r['writer']==0xE3BB and r['target']==0xDE1F])==1
    covered.add(('Music',0xE3BB,0xDE1F))
    intro=intro_opcode_domains(code['Intro'],mutations)
    for site in intro['sites']:
        covered.add(('Intro',site['writer'],site['target']))
    cursor_overlay=station_cursor_overlay(code,mutations,manifest['sha256'])
    covered.add(('StationBoot',cursor_overlay['writer'],cursor_overlay['target']))
    # Проверка актуальности модели свёртки opcode и условной косвенной записи.
    spawn_bytes=(reports/'SpawnGateOpcodeVerification.json').read_bytes()
    spawn=json.loads(spawn_bytes)
    assert spawn['passed'] and spawn['selector_cases']==8 and spawn['schedule_calls']==8
    assert spawn['selector_opcode_domain']==[1,2,3,4,5,6,7,0xC9]
    assert spawn['original_disk_sha256']==manifest['sha256']
    assert spawn['control_flow_sha256']==sha256(flow_bytes).hexdigest()
    assert spawn['source_script_sha256']==sha256(
        (ROOT/'Tools/Disasm/Research/CheckSpawnGateOpcode.py').read_bytes()).hexdigest()
    assert spawn['write_PC']==0x7B60 and spawn['caller_BC_fixture']==0x688B
    assert spawn['wide_count_written_value']==0x80 and spawn['write_physical_bank']==5
    assert spawn['all_eight_RAM_banks_and_write_events_compared']
    assert not spawn['natural_caller_BC_and_full_ResetFlightContext_or_scheduler_body_proved']
    assert len([r for r in opcode_start if r['region']=='Controls' and r['writer']==0xDE07
        and r['target']==0x7B60 and r['target_region']=='Action' and r['size']==1])==1
    assert code['Controls'][0xDE07]['operation']=='LD (#7B60),A'
    covered.add(('Controls',0xDE07,0x7B60))
    # Проверка двух константных переключателей конца строки и всех зарегистрированных писателей этого байта.
    text_writers=[r for r in mutations if r['target_slot']==4
        and r['target_offset']<=0x5D4F<r['target_offset']+r['size']]
    assert {(r['region'],r['writer']) for r in text_writers}=={('Station',0xC30C),('Station',0xC343)}
    text_sites=[]
    assert code['Station'][0xBD4F]['hex']=='c308bd'
    for writer,value,operation,length in ((0xC30C,0xC9,'RET',1),(0xC343,0xC3,'JP #BD08',3)):
        assert code['Station'][writer-2]['hex']==bytes([0x3E,value]).hex()
        assert code['Station'][writer]['hex']=='324fbd'
        flat=[0]*65536
        flat[0xBD4F:0xBD52]=bytes([value,0x08,0xBD])
        instruction,*_=decoder(flat).disassemble(0xBD4F,0xBD50,'h')
        assert instruction.operation==operation and len(instruction.bytes)==length
        text_sites.append(dict(writer=writer,target=0xBD4F,opcode=value,operation=operation,
            instruction_length=length,entry_through_immediate_load_required=True,
            remaining_JP_operand_bytes_preserved=True,CPU_stack_return_read=(value==0xC9)))
        covered.add(('Station',writer,0xBD4F))
    # Проверка переключателя выходного Carry и сохранения AF вокруг записи opcode.
    repaint_writers=[r for r in mutations if r['target_slot']==4
        and r['target_offset']<=0x6C17<r['target_offset']+r['size']]
    assert {(r['region'],r['writer']) for r in repaint_writers}=={('Station',0xCBE5),('Station',0xCBEE)}
    repaint_sites=[]
    assert code['Station'][0xCC17]['hex']=='37' and code['Station'][0xCC18]['hex']=='c9'
    assert code['Station'][0xCC16]['hex']=='d8'
    for writer,value,operation in ((0xCBE5,0xA7,'AND A'),(0xCBEE,0x37,'SCF')):
        assert code['Station'][writer-3]['hex']=='08'
        assert code['Station'][writer-2]['hex']==bytes([0x3E,value]).hex()
        assert code['Station'][writer]['hex']=='3217cc'
        assert code['Station'][writer+3]['hex']=='08'
        flat=[0]*65536
        flat[0xCC17]=value
        instruction,*_=decoder(flat).disassemble(0xCC17,0xCC18,'h')
        assert instruction.operation==operation and len(instruction.bytes)==1
        repaint_sites.append(dict(writer=writer,target=0xCC17,opcode=value,operation=operation,
            output_Carry=int(value==0x37),instruction_length_preserved=True,
            creates_data_memory_store=False,AF_restored_by_paired_EX_AF=True,
            reached_only_if_preceding_RET_C_not_taken=True))
        covered.add(('Station',writer,0xCC17))
    # Проверка переноса бита режима в Carry и обеих ветвей подготовки четырёх JR.
    map_rows=code['Map']
    expected_prefix={0xDFC3:'3e00',0xDFC5:'1f',0xDFC6:'3e38',0xDFC8:'3802',0xDFCA:'3e30'}
    for pc,raw in expected_prefix.items():
        assert map_rows[pc]['hex']==raw
    arc_sites=[]
    for writer,target in ((0xDFCC,0xE426),(0xDFCF,0xE438),(0xDFD2,0xE44F),(0xDFD5,0xE460)):
        assert map_rows[writer]['hex']==(bytes([0x32])+target.to_bytes(2,'little')).hex()
        raw=bytes.fromhex(map_rows[target]['hex'])
        assert len(raw)==2 and raw[0]==0x38
        destination=(target+2+int.from_bytes(raw[1:],'little',signed=True))&65535
        decoded=[]
        for value,condition in ((0x30,'NC'),(0x38,'C')):
            flat=[0]*65536
            flat[target:target+2]=bytes([value,raw[1]])
            instruction,*_=decoder(flat).disassemble(target,target+1,'h')
            assert instruction.operation==f'JR {condition},#{destination:04X}'
            assert len(instruction.bytes)==2
            decoded.append(dict(opcode=value,operation=instruction.operation))
        matches=[r for r in opcode_start if r['region']=='Map' and r['writer']==writer and r['target']==target]
        assert len(matches)==1 and matches[0]['size']==1
        arc_sites.append(dict(writer=writer,target=target,values=decoded,
            destination=destination,fallthrough=target+2,instruction_length_preserved=True,
            entry_through_mode_RRA_required=True,mode_bit0_set_opcode=0x38,mode_bit0_clear_opcode=0x30,
            creates_data_memory_store=False))
        covered.add(('Map',writer,target))
    # Проверка чётности левого края и двух условий использования маски спрайта.
    voxel_rows=code['Voxel']
    for pc,raw in {0xED26:'cb3b',0xED28:'3e30',0xED2A:'3004',0xED2C:'0c',
        0xED2D:'0c',0xED2E:'3e38',0xED30:'324aee',0xEE46:'09',
        0xEE47:'2221f9',0xEE4A:'3007'}.items():
        assert voxel_rows[pc]['hex']==raw
    voxel_sites=[]
    for value,condition in ((0x30,'NC'),(0x38,'C')):
        flat=[0]*65536
        flat[0xEE4A:0xEE4C]=bytes([value,7])
        instruction,*_=decoder(flat).disassemble(0xEE4A,0xEE4B,'h')
        assert instruction.operation==f'JR {condition},#EE53' and len(instruction.bytes)==2
        voxel_sites.append(dict(opcode=value,operation=instruction.operation,
            left_edge_bit0=int(value==0x38),destination=0xEE53,fallthrough=0xEE4C))
    assert len([r for r in opcode_start if r['region']=='Voxel' and r['writer']==0xED30
        and r['target']==0xEE4A and r['size']==1])==1
    covered.add(('Voxel',0xED30,0xEE4A))
    # Проверка выбора направления по первому opcode и двух последовательных серий трёх слов.
    action_rows=code['Action']
    for pc,raw in {0x7640:'3a756e',0x7643:'a7',0x7644:'281d',
        0x7646:'210000',0x7663:'21ed44'}.items():
        assert action_rows[pc]['hex']==raw
    view_sites=[]
    for index,target in enumerate((0x6E75,0x6E88,0x6E9B)):
        assert action_rows[target]['hex']==action_rows[target+1]['hex']=='00'
        assert action_rows[target+2]['hex']=='ed5b8fa7'
        writers=(0x7649+3*index,0x7666+3*index)
        offset=next(r['target_offset'] for r in opcode_start if r['region']=='Action'
            and r['writer']==writers[0] and r['target']==target)
        overlaps=[r for r in mutations if r['target_slot']==17
            and r['target_offset']<offset+2 and offset<r['target_offset']+r['size']]
        assert {(r['region'],r['writer']) for r in overlaps}=={('Action',w) for w in writers}
        for writer,value in zip(writers,(0,0x44ED)):
            assert action_rows[writer]['hex']==(bytes([0x22])+target.to_bytes(2,'little')).hex()
            matches=[r for r in opcode_start if r['region']=='Action' and r['writer']==writer
                and r['target']==target and r['size']==2]
            assert len(matches)==1
            flat=[0]*65536
            flat[target:target+2]=value.to_bytes(2,'little')
            instruction,*_=decoder(flat).disassemble(target,target+1,'h')
            if value:
                assert instruction.operation=='NEG' and len(instruction.bytes)==2
                operations=['NEG']
            else:
                second,*_=decoder(flat).disassemble(target+1,target+2,'h')
                assert instruction.operation==second.operation=='NOP'
                assert len(instruction.bytes)==len(second.bytes)==1
                operations=['NOP','NOP']
            view_sites.append(dict(writer=writer,target=target,word=value,operations=operations,
                span_bytes=2,next_original_instruction=target+2,creates_data_memory_store=False,
                preparation_has_no_call_between_load_and_store=True))
            covered.add(('Action',writer,target))
    # Проверка двух сходящихся ветвей, загрузки opcode находятся после вызовов очереди.
    for pc,raw in {0x756B:'3a726e',0x756E:'fe3a',0x7570:'280c',
        0x757A:'3e3a',0x757C:'180a',0x7586:'3ec9',0x7588:'32726e',
        0x6E72:'3ad8cb'}.items():
        assert action_rows[pc]['hex']==raw
    free_flight_writers=[r for r in mutations if r['target_slot']==17
        and r['target_offset']<=0x10AF<r['target_offset']+r['size']]
    assert {(r['region'],r['writer']) for r in free_flight_writers}=={('Action',0x7588)}
    free_flight_values=[]
    for value,operation,length in ((0x3A,'LD A,(#CBD8)',3),(0xC9,'RET',1)):
        flat=[0]*65536
        flat[0x6E72:0x6E75]=bytes([value,0xD8,0xCB])
        instruction,*_=decoder(flat).disassemble(0x6E72,0x6E73,'h')
        assert instruction.operation==operation and len(instruction.bytes)==length
        free_flight_values.append(dict(opcode=value,operation=operation,instruction_length=length,
            CPU_stack_return_read=(value==0xC9),absolute_data_read=(value==0x3A)))
    assert len([r for r in opcode_start if r['region']=='Action' and r['writer']==0x7588
        and r['target']==0x6E72 and r['size']==1])==1
    covered.add(('Action',0x7588,0x6E72))
    # Проверка одноразового отключения настроечного перехода мыши.
    station_rows=code['Station']
    for pc,raw in {0x659F:'210000',0x65A2:'22c765',0x65A5:'dde1',
        0x65C7:'18c5',0x65C9:'1f'}.items():
        assert station_rows[pc]['hex']==raw
    mouse_mutations=[r for r in opcode_start if r['region']=='Station' and r['writer']==0x65A2
        and r['target']==0x65C7 and r['size']==2]
    assert len(mouse_mutations)==1
    mouse_offset=mouse_mutations[0]['target_offset']
    mouse_overlaps=[r for r in mutations if r['target_slot']==4
        and r['target_offset']<mouse_offset+2 and mouse_offset<r['target_offset']+r['size']]
    assert {(r['region'],r['writer']) for r in mouse_overlaps}=={('Station',0x65A2)}
    for displacement in (0,1):
        flat=[0]*65536
        instruction,*_=decoder(flat).disassemble(0x65C7+displacement,0x65C8+displacement,'h')
        assert instruction.operation=='NOP' and len(instruction.bytes)==1
    assert (0x65C9+int.from_bytes(b'\xC5','little',signed=True))&65535==0x658E
    covered.add(('Station',0x65A2,0x65C7))
    # Проверка согласованной трёхбайтовой подмены ядра глифа и восстановления его границ.
    for pc,raw in {0xAD3B:'3ec3',0xAD3D:'32d5ae',0xAD40:'1114b5',0xAD43:'ed53d6ae',
        0xAD9A:'3e68',0xAD9C:'32d5ae',0xAD9F:'114826',0xADA2:'ed53d6ae',
        0xAED5:'68',0xAED6:'48',0xAED7:'2682'}.items():
        assert station_rows[pc]['hex']==raw
    glyph_patch_sites=[]
    for writer,target,size,value in ((0xAD3D,0xAED5,1,0xC3),(0xAD43,0xAED6,2,0xB514),
        (0xAD9C,0xAED5,1,0x68),(0xADA2,0xAED6,2,0x2648)):
        matches=[r for r in opcode_start if r['region']=='Station' and r['writer']==writer
            and r['target']==target and r['size']==size]
        assert len(matches)==1
        glyph_patch_sites.append(dict(writer=writer,target=target,size=size,value=value,
            part_of_coordinated_three_byte_patch=True))
        covered.add(('Station',writer,target))
    glyph_offset=next(r['target_offset'] for r in opcode_start if r['region']=='Station'
        and r['writer']==0xAD3D and r['target']==0xAED5)
    glyph_overlaps=[r for r in mutations if r['target_slot']==4
        and r['target_offset']<glyph_offset+3 and glyph_offset<r['target_offset']+r['size']]
    assert {(r['region'],r['writer']) for r in glyph_overlaps}=={
        ('Station',0xAD3D),('Station',0xAD43),('Station',0xAD9C),('Station',0xADA2)}
    flat=[0]*65536
    flat[0xAED5:0xAED9]=bytes.fromhex('c314b582')
    instruction,*_=decoder(flat).disassemble(0xAED5,0xAED6,'h')
    assert instruction.operation=='JP #B514' and len(instruction.bytes)==3
    flat[0xAED5:0xAED9]=bytes.fromhex('68482682')
    for pc,operation,length in ((0xAED5,'LD L,B',1),(0xAED6,'LD C,B',1),(0xAED7,'LD H,#82',2)):
        instruction,*_=decoder(flat).disassemble(pc,pc+1,'h')
        assert instruction.operation==operation and len(instruction.bytes)==length
    # Проверка опасного промежуточного JP до записи его двухбайтового адреса.
    flat[0xAED5]=0xC3
    instruction,*_=decoder(flat).disassemble(0xAED5,0xAED6,'h')
    assert instruction.operation=='JP #2648'
    # Проверка восстановления настоящих записей краёв и их отключения нулевыми opcode.
    for pc,raw in {0xBF4E:'21722c',0xBF51:'227cc1',0xBF54:'3e71',0xBF56:'32bcc1',
        0xBF66:'af',0xBF67:'327cc1',0xBF6A:'327dc1',0xBF82:'af',0xBF83:'32bcc1',
        0xC17B:'7d',0xC17C:'72',0xC17D:'2c',0xC17E:'1800',
        0xC1BC:'71',0xC1BD:'6f',0xC1BE:'24',0xC1BF:'c9'}.items():
        assert station_rows[pc]['hex']==raw
    frame_sites=[]
    for writer,target,size,value in ((0xBF51,0xC17C,2,0x2C72),(0xBF56,0xC1BC,1,0x71),
        (0xBF67,0xC17C,1,0),(0xBF6A,0xC17D,1,0),(0xBF83,0xC1BC,1,0)):
        matches=[r for r in opcode_start if r['region']=='Station' and r['writer']==writer
            and r['target']==target and r['size']==size]
        assert len(matches)==1
        frame_sites.append(dict(writer=writer,target=target,size=size,value=value,
            enables_original_indirect_store=(writer in (0xBF51,0xBF56)),
            indirect_store_address_register='HL',absolute_destination_bound_proved_here=False))
        covered.add(('Station',writer,target))
    for target,length,writers in ((0xC17C,2,{0xBF51,0xBF67,0xBF6A}),
        (0xC1BC,1,{0xBF56,0xBF83})):
        offset=next(r['target_offset'] for r in opcode_start if r['region']=='Station'
            and r['target']==target and r['writer'] in writers)
        overlaps=[r for r in mutations if r['target_slot']==4
            and r['target_offset']<offset+length and offset<r['target_offset']+r['size']]
        assert {(r['region'],r['writer']) for r in overlaps}=={('Station',w) for w in writers}
    for value,operation in ((0,'NOP'),(0x72,'LD (HL),D'),(0x2C,'INC L'),(0x71,'LD (HL),C')):
        flat=[0]*65536
        flat[0xC17C]=value
        instruction,*_=decoder(flat).disassemble(0xC17C,0xC17D,'h')
        assert instruction.operation==operation and len(instruction.bytes)==1
    remaining=[r for r in opcode_start if (r['region'],r['writer'],r['target']) not in covered]
    assert len(covered)==88 and not remaining
    assert not any(r['region']=='Music' for r in remaining)
    # Проверка выбора RES/SET пятого бита C без изменения CB-префикса и флагов.
    for pc,raw in {0xEE5A:'1f',0xEE5B:'26c3',0xEE5D:'3ea9',0xEE5F:'3806',
        0xEE61:'cbe9',0xEE63:'26c0',0xEE65:'3ee9',0xEE67:'3205f9',0xF904:'cbe9'}.items():
        assert voxel_rows[pc]['hex']==raw
    voxel_half_values=[]
    for value,operation in ((0xA9,'RES 5,C'),(0xE9,'SET 5,C')):
        flat=[0]*65536
        flat[0xF904:0xF906]=bytes([0xCB,value])
        instruction,*_=decoder(flat).disassemble(0xF904,0xF905,'h')
        assert instruction.operation==operation and len(instruction.bytes)==2
        voxel_half_values.append(dict(second_opcode=value,operation=operation,
            skip_group_bit0=int(value==0xA9),palette_page=0xC3 if value==0xA9 else 0xC0))
    # Проверка обоих исходных вызывающих построитель таблицы и сохранения A до записи второго opcode.
    intro_rows=code['Intro']
    for pc,raw in {0x6638:'3e6f',0x663A:'216366',0x663D:'cd6367',
        0x6D8D:'3e2c',0x6D8F:'fd2ec0',0x6D92:'cd6367',
        0x6763:'228667',0x6766:'328e67',0x678D:'fd6f'}.items():
        assert intro_rows[pc]['hex']==raw
    intro_lookup_callers=[(region,row['address']) for region,rows in code.items() for row in rows.values()
        if re.fullmatch(r'(?:CALL|JP)(?: (?:NZ|Z|NC|C|PO|PE|P|M),| )#6763',row['operation'])]
    assert set(intro_lookup_callers)=={('Intro',0x663D),('Intro',0x6D92)}
    intro_lookup_values=[]
    for value,operation in ((0x6F,'LD IYL,A'),(0x2C,'INC IYL')):
        flat=[0]*65536
        flat[0x678D:0x678F]=bytes([0xFD,value])
        instruction,*_=decoder(flat).disassemble(0x678D,0x678E,'h')
        assert instruction.operation==operation and len(instruction.bytes)==2
        intro_lookup_values.append(dict(second_opcode=value,operation=operation,
            changes_flags_except_Carry=(value==0x2C),creates_data_memory_store=False))
    later_remaining=[]
    report=dict(passed=True,source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        modified_code_sha256=sha256(modified_bytes).hexdigest(),original_instructions_checked=checked,
        registrations_matching_original_instruction_start=88,
        runtime_data_overlay_sites=[cursor_overlay],runtime_data_overlay_site_count=1,
        conditional_line_mode_sites=line_sites,conditional_line_mode_site_count=32,
        line_mode_domain_assumed_not_proved_for_all_writers=True,
        line_mutations_create_no_new_memory_stores_under_valid_modes=True,
        music_constant_fragment_sites=constant_sites,music_constant_fragment_site_count=10,
        all_target_opcode_writers_or_external_middle_entries_exhausted=False,
        music_E_rearm_domains=e_rearm,music_E_rearm_site_count=7,
        music_E_overwrite_negative_control_rejected=E_overwrite_rejected,
        music_marker_copy_domains=marker_copies,music_marker_copy_site_count=6,
        music_model_report_sha256=sha256(music_bytes).hexdigest(),music_model_reexecuted=False,
        music_verified_writer_sites=2,remaining_opcode_start_sites=remaining,
        music_tick_entry_site_count=1,music_tick_entry_report_sha256=sha256(tick_bytes).hexdigest(),
        music_tick_entry_model_reexecuted=False,
        all_26_Music_opcode_start_registrations_accounted_for=True,
        intro_opcode_domains=intro,intro_opcode_site_count=2,
        spawn_gate_opcode_site_count=1,spawn_gate_model_report_sha256=sha256(spawn_bytes).hexdigest(),
        spawn_gate_model_reexecuted=False,spawn_gate_opcode_domain=spawn['selector_opcode_domain'],
        spawn_gate_conditional_indirect_store=dict(PC=0x7B60,BC_fixture=0x688B,value=0x80,bank=5,
            natural_caller_BC_proved=False),
        station_text_line_end_sites=text_sites,station_text_line_end_site_count=2,
        station_text_registered_writers_exhausted=True,
        station_repaint_exit_sites=repaint_sites,station_repaint_exit_site_count=2,
        station_repaint_registered_writers_exhausted=True,
        map_arc_branch_sites=arc_sites,map_arc_branch_site_count=4,
        map_arc_mode_bit0_domain_proved_for_prepared_prefix=True,
        voxel_sprite_parity_site_count=1,voxel_sprite_parity_values=voxel_sites,
        voxel_sprite_parity_writer=0xED30,voxel_sprite_parity_target=0xEE4A,
        voxel_sprite_parity_creates_data_memory_store=False,
        voxel_sprite_parity_entry_through_SRL_E_required=True,
        action_view_direction_sites=view_sites,action_view_direction_site_count=6,
        action_view_direction_registered_pair_writers_exhausted=True,
        action_free_flight_site_count=1,action_free_flight_values=free_flight_values,
        action_free_flight_writer=0x7588,action_free_flight_target=0x6E72,
        action_free_flight_registered_opcode_writers_exhausted=True,
        action_free_flight_creates_data_memory_store=False,
        station_mouse_setup_site_count=1,station_mouse_setup_writer=0x65A2,
        station_mouse_setup_target=0x65C7,station_mouse_setup_original_jump=0x658E,
        station_mouse_setup_patched_continuation=0x65C9,
        station_mouse_setup_registered_pair_writers_exhausted=True,
        station_mouse_setup_creates_data_memory_store=False,
        station_skip_glyph_patch_sites=glyph_patch_sites,station_skip_glyph_patch_site_count=4,
        station_skip_glyph_patch_installed_jump=0xB514,
        station_skip_glyph_patch_intermediate_install_jump=0x2648,
        station_skip_glyph_patch_original_four_bytes='68482682',
        station_skip_glyph_patch_installed_four_bytes='c314b582',
        station_skip_glyph_patch_execution_between_writes_excluded_by_precondition=True,
        station_skip_glyph_patch_registered_writers_exhausted=True,
        station_frame_edge_sites=frame_sites,station_frame_edge_site_count=5,
        station_frame_edge_registered_writers_exhausted=True,
        station_frame_edge_indirect_destination_domain_proved_here=False,
        selected_opcode_start_registrations_categorized=True,
        remaining_opcode_start_count=0,
        registered_mutation_ranges_scanned_for_later_prefix_opcodes=len(mutations),
        later_prefix_opcode_sites=later_opcode_sites,later_prefix_opcode_site_count=2,
        later_prefix_opcode_remaining_sites=later_remaining,later_prefix_opcode_remaining_count=0,
        voxel_row_half_second_opcode_site_count=1,voxel_row_half_second_opcode_values=voxel_half_values,
        voxel_row_half_second_opcode_creates_memory_store=False,
        intro_lookup_second_opcode_site_count=1,intro_lookup_second_opcode_values=intro_lookup_values,
        intro_lookup_direct_callers=intro_lookup_callers,
        initial_snapshot_later_prefix_opcode_registrations_categorized=True,
        mutations_to_later_prefix_opcode_bytes_or_cross_instruction_bytes_exhausted=False,
        whole_modified_code_semantics_complete=False,CPU_execution=False,
        assembly_executed=False,native_execution=False)
    (reports/'ModifiedOpcodeDomainsInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


def attach_action_vertex_branches(reports, sites, base):
    """Связь писателей только банка 0 с выполненными переходами подготовленных кадров."""
    hashes = {}

    def load(name):
        raw = (reports/(name+'Verification.json')).read_bytes()
        model = json.loads(raw)
        assert model['passed'] and model['original_disk_sha256'] == base['original_disk_sha256']
        assert model['source_sha256'] == sha256(Path(__file__).with_name('Check'+name+'.py').read_bytes()).hexdigest()
        assert not model['assembly_executed'] and not model['native_execution']
        hashes[name] = sha256(raw).hexdigest()
        return model

    survey = load('St11PhaseBranches')
    decrement = load('ActionTailVertexDecrement')
    via_stack = load('ActionTailVertexReturn')
    assert survey['control_flow_sha256'] == base['control_flow_sha256']
    assert survey['basis_sha256'] == sha256((reports/'St11PhaseCopyVerification.json').read_bytes()).hexdigest()
    assert via_stack['physical_fields']['helper_sha256'] == decrement['source_sha256']
    assert via_stack['physical_fields']['source_map_sha256'] == sha256((reports/'SourceMap.json').read_bytes()).hexdigest()
    groups = {}
    for writer, pc in survey['written_pairs']:
        # Совпадающие по адресу записи ThreeD относятся к другой загрузке.
        site, = (row for row in sites if row['region'] == 'Action' and row['writer'] == writer)
        assert site['instruction'] == pc and site['operand_bytes_overwritten'] == [pc+1]
        assert site['kind'] == 'JR' and site['original_hex'] == '18fe'
        groups[pc] = site
    assert sorted(groups) == [0xD7AB, 0xD7C6, 0xD9B8]
    counts = Counter()
    branches = []
    phases = survey['phases']
    assert len(phases) == 256
    for index, row in enumerate(phases):
        assert index == row['phase']
        if row['stop'] == 'copy_overwrites_entry':
            continue
        displacement = ((6 - row['exponent'] + 128) % 256) - 128
        assert row['displacement'] == displacement
        for pc, target in zip(sorted(groups), row['targets'], strict=True):
            assert target[0] == pc + 2 + displacement
            counts[pc] += 1
        if row['stop'] == 'first_depth_branch':
            assert row['depth_target'] == row['targets'][0][0]
            assert row['byte_on_arrival'] == bytes.fromhex(row['entry']['raw'])[0]
            branches.append(row)
    assert len(branches) == 225 and sum(counts.values()) == survey['stores'] == 753
    for pc, site in groups.items():
        site['prepared_frames_with_operand_write'] = counts[pc]
    # В сводном переборе исполнена первая команда глубины. Остальные адреса требуют отдельной трассы.
    groups[0xD7AB].update(first_depth_branches=len(branches),
        phase_self_jumps=[row['phase'] for row in branches if row['depth_target'] == 0xD7AB],
        changed_target_opcodes=[dict(phase=row['phase'], pc=row['depth_target'], writes=row['target_writes'],
                                     instruction=row['entry']['operation']) for row in branches if row['target_writes']])
    for profile in decrement['profiles']:
        pc, target = profile['branch_pc'], profile['dec_pc']
        phase = phases[profile['phase1']]
        assert phase['exponent'] == profile['exponent'] and target == pc + 2 + phase['displacement']
        groups[pc].setdefault('conditional_DEC_HL', []).append(
            dict(phase1=profile['phase1'], phase2=profile['phase2'], entry=target,
                 bank0_decrements=profile['bank0_decrements']))
    assert phases[0x99]['depth_target'] == 0xD79F
    assert via_stack['trial']['first_pc'] == 0xF869
    groups[0xD7AB]['conditional_RET'] = dict(entry=0xD79F, stack=0x8E04,
        original_scene_destination=phases[0x99]['entry']['next_pc'],
        reordered_objects_destination=via_stack['trial']['first_pc'])
    return dict(bank=0, slot=17, proof_sha256=hashes, conditions_prepared=True,
                other_banks_or_all_game_inputs_checked=False)


def inspect_branch_operand_domains():
    """Пересечения с исходными операндами не доказывают действующую команду в каждой фазе.

    Документация: ../../../Docs/ModifiedOpcodeDomains.md#изменяемые-операнды-переходов
    """
    base=inspect()
    reports=ROOT/'Tools/Disasm/Reports'
    flow=json.loads((reports/'ControlFlow.json').read_bytes())
    mutations=json.loads((reports/'ModifiedCode.json').read_bytes())
    positions={}
    for group in flow:
        for row in group['instructions']:
            if not re.fullmatch(r'(?:CALL|JP|JR)(?: (?:NZ|Z|NC|C|PO|PE|P|M),| )#[0-9A-F]{4}',row['operation']):
                continue
            raw=bytes.fromhex(row['hex'])
            for displacement in range(1,len(raw)):
                positions[(group['name'],row['address']+displacement)]=row
    sites=[]
    for mutation in mutations:
        touched={}
        for address in range(mutation['target'],mutation['target']+mutation['size']):
            row=positions.get((mutation.get('target_region'),address))
            if row is not None:
                touched.setdefault(row['address'],(row,[]))[1].append(address)
        for pc,(row,addresses) in touched.items():
            kind=row['operation'].split()[0]
            site=dict(region=mutation['region'],writer=mutation['writer'],writer_path=mutation['path'],
                target_region=mutation['target_region'],instruction=pc,original_hex=row['hex'],
                original_operation=row['operation'],kind=kind,operand_bytes_overwritten=addresses,
                same_write_overwrites_original_opcode=(mutation['target']<=pc<mutation['target']+mutation['size']),
                original_opcode_and_instruction_entry_required_for_domain=True)
            if kind=='JR':
                # Расчёт всех относительных целей без предположения о реальном значении записанного смещения.
                targets={(pc+2+(value if value<128 else value-256))&65535 for value in range(256)}
                assert len(targets)==256
                assert all(target>=0x4000 for target in targets)
                site.update(all_byte_offset_target_min=min(targets),all_byte_offset_target_max=max(targets),
                    all_byte_offset_target_count=256,direct_ROM_target_possible_under_original_JR=False)
            else:
                site.update(actual_absolute_destination_domain_proved_here=False,
                    ROM_destination_excluded_here=False)
            sites.append(site)
    # Проверка девяти константных писателей RenderCall, исходный нулевой адрес до подготовки допустимым не объявляется.
    station_rows=next({r['address']:r for r in g['instructions']} for g in flow if g['name']=='Station')
    render_targets={0x6927:(0x6952,'PrintModelDescription.Entry'),0x6991:(0x69CF,'PrintHelpLine.Entry'),
        0x6A09:(0x6A6C,'DrawHelpContents.RenderTitles'),0x6A98:(0x6ADE,'PrintEquipmentInfo.Entry'),
        0x6B17:(0x6BB6,'DrawEnvironmentPanel.RenderRows'),0x701A:(0x708E,'DrawTradePanel.DrawColumns'),
        0x71AD:(0x7244,'DrawEquipmentList.RenderRows'),0x7371:(0x73FB,'DrawSecondaryList.RenderRows'),
        0x75C7:(0x7648,'DrawGameSettings.RenderRows')}
    render_sites=[r for r in sites if r['target_region']=='Station' and r['instruction']==0xA264]
    assert {r['writer'] for r in render_sites}==set(render_targets) and len(render_sites)==9
    assert station_rows[0xA264]['hex']=='cd0000'
    for site in render_sites:
        writer=site['writer']
        target,symbol=render_targets[writer]
        assert site['region']=='Station' and site['operand_bytes_overwritten']==[0xA265,0xA266]
        assert not site['same_write_overwrites_original_opcode']
        assert station_rows[writer-3]['hex']==(bytes([0x21])+target.to_bytes(2,'little')).hex()
        assert station_rows[writer]['hex']=='2265a2' and target in station_rows and 0x4000<=target<0x8000
        site.update(actual_absolute_destination_domain_proved_here=True,ROM_destination_excluded_here=True,
            conditional_destination=target,conditional_destination_symbol='Station.'+symbol,
            entry_through_immediate_HL_load_required=True,other_writers_and_external_changes_excluded_by_precondition=True)
    first=next(r for r in mutations if r['region']=='Station' and r['writer']==0x6927 and r['target']==0xA265)
    offset=first['target_offset']
    overlaps=[r for r in mutations if r['target_slot']==4
        and r['target_offset']<offset+2 and offset<r['target_offset']+r['size']]
    assert {(r['region'],r['writer']) for r in overlaps}=={('Station',w) for w in render_targets}
    # Проверка режимов полосовой рамки, включая изменяемый источник верхнего CALL.
    mode_bytes={0xCCAF:'11c0c1',0xCCB2:'3ab499',0xCCB5:'1f',0xCCB6:'381c',
        0xCCBC:'11cfc1',0xCCCF:'ed5395c0',0xCCD3:'c9',0xCCD4:'11c0c1',
        0xCCDF:'ed5395c0',0xCCE7:'11edc1',0xCCF2:'c9',
        0xC093:'1f',0xC094:'21c0c1',0xC097:'3003',0xC099:'21cfc1',0xC09C:'22cac0'}
    for pc,raw in mode_bytes.items():
        assert station_rows[pc]['hex']==raw
    band_writers={0xCCB8:(0xC0F1,0xC1C0),0xCCBF:(0xC13D,0xC1CF),0xCCC3:(0xC0F7,0xC1CF),
        0xCCC7:(0xC0FE,0xC1CF),0xCCCB:(0xC143,0xC1CF),0xCCD7:(0xC0FE,0xC1C0),
        0xCCDB:(0xC143,0xC1C0),0xCCE3:(0xC0F1,0xC1C0),0xCCEA:(0xC13D,0xC1ED),
        0xCCEE:(0xC0F7,0xC1ED)}
    for writer,(instruction,destination) in band_writers.items():
        assert station_rows[writer]['hex']==(bytes.fromhex('ed53')+(instruction+1).to_bytes(2,'little')).hex()
        # Проверка отсутствия изменения DE после нужной константы до соответствующей записи.
        load=0xCCAF if writer==0xCCB8 else 0xCCBC if writer<0xCCD4 else 0xCCD4 if writer<0xCCE7 else 0xCCE7
        assert station_rows[load]['hex']==(bytes([0x11])+destination.to_bytes(2,'little')).hex()
        for pc,row in station_rows.items():
            if load<pc<writer:
                assert row['operation'].startswith('LD (#') or (load==0xCCAF and pc in (0xCCB2,0xCCB5,0xCCB6))
        matching=[r for r in sites if r['region']=='Station' and r['writer']==writer and r['instruction']==instruction]
        assert len(matching)==1
        assert station_rows[instruction]['hex'].startswith('cd')
        assert matching[0]['operand_bytes_overwritten']==[instruction+1,instruction+2]
        assert not matching[0]['same_write_overwrites_original_opcode']
        matching[0].update(actual_absolute_destination_domain_proved_here=True,ROM_destination_excluded_here=True,
            conditional_destination=destination,entry_through_band_mode_constant_load_required=True)
    # Оба зарегистрированных писателя BandDefault получают DE из проверенных выше констант.
    default_mutations=[r for r in mutations if r['target_region']=='Station' and r['target']==0xC095]
    assert {(r['region'],r['writer'],r['size']) for r in default_mutations}=={
        ('Station',0xCCCF,2),('Station',0xCCDF,2)}
    default_offset=default_mutations[0]['target_offset']
    default_overlaps=[r for r in mutations if r['target_slot']==4
        and r['target_offset']<default_offset+2 and default_offset<r['target_offset']+r['size']]
    assert {(r['region'],r['writer']) for r in default_overlaps}=={('Station',0xCCCF),('Station',0xCCDF)}
    matching=[r for r in sites if r['region']=='Station' and r['writer']==0xC09C and r['instruction']==0xC0C9]
    assert len(matching)==1
    matching[0].update(actual_absolute_destination_domain_proved_here=True,ROM_destination_excluded_here=True,
        conditional_destination_domain=[0xC1C0,0xC1CF],valid_BandDefault_mode_required=True,
        source_operand_registered_writers=[0xCCCF,0xCCDF])
    # Проверка временной цели RET для регистрации центрируемого элемента и фиксированного восстановления.
    for pc,raw in {0xC2CC:'21dec2',0xC2CF:'22f9c2',0xC2D7:'21aebe',
        0xC2DA:'22f9c2',0xC2DE:'c9',0xC2F8:'cdaebe'}.items():
        assert station_rows[pc]['hex']==raw
    owner_sites=[r for r in sites if r['target_region']=='Station' and r['instruction']==0xC2F8]
    assert len(owner_sites)==2 and {r['writer'] for r in owner_sites}=={0xC2CF,0xC2DA}
    for site in owner_sites:
        destination=0xC2DE if site['writer']==0xC2CF else 0xBEAE
        assert site['region']=='Station' and site['operand_bytes_overwritten']==[0xC2F9,0xC2FA]
        assert not site['same_write_overwrites_original_opcode'] and destination in station_rows
        site.update(actual_absolute_destination_domain_proved_here=True,ROM_destination_excluded_here=True,
            conditional_destination=destination,entry_through_immediate_HL_load_required=True,
            bank0_required=True,temporary_call_to_real_RET=(destination==0xC2DE))
    owner_mutation=next(r for r in mutations if r['region']=='Station' and r['writer']==0xC2CF)
    offset=owner_mutation['target_offset']
    owner_overlaps=[r for r in mutations if r['target_slot']==4
        and r['target_offset']<offset+2 and offset<r['target_offset']+r['size']]
    assert {(r['region'],r['writer']) for r in owner_overlaps}=={('Station',0xC2CF),('Station',0xC2DA)}
    # Проверка пустой цели и двух геометрически выбираемых периодических обработчиков Station.
    assert station_rows[0x9A58]['hex']=='c9'
    assert station_rows[0x9A88]['hex']==station_rows[0x9A8F]['hex']=='cd589a'
    periodic_constants=(0x6783,0x6849,0x6C6A,0x784B,0xA773,0xA784,0xAA69)
    periodic_domains={writer:[0x9A58] for writer in periodic_constants}
    periodic_domains.update({0x6891:[0x9A58,0x68EA],0x78A6:[0x9A58,0x78D6]})
    for writer in periodic_constants:
        assert station_rows[writer-3]['hex']=='21589a'
        assert station_rows[writer]['hex']=='22899a'
    for writer,destination in ((0x6891,0x68EA),(0x78A6,0x78D6)):
        assert station_rows[writer-8]['hex']=='21589a'
        assert station_rows[writer-5]['hex']=='3003'
        assert station_rows[writer-3]['hex']==(bytes([0x21])+destination.to_bytes(2,'little')).hex()
        assert station_rows[writer]['hex']=='22899a' and destination in station_rows
    periodic_sites=[r for r in sites if r['target_region']=='Station' and r['instruction']==0x9A88]
    assert len(periodic_sites)==9 and {r['writer'] for r in periodic_sites}==set(periodic_domains)
    for site in periodic_sites:
        assert site['region']=='Station' and site['operand_bytes_overwritten']==[0x9A89,0x9A8A]
        assert not site['same_write_overwrites_original_opcode']
        site.update(actual_absolute_destination_domain_proved_here=True,ROM_destination_excluded_here=True,
            conditional_destination_domain=periodic_domains[site['writer']],
            entry_through_periodic_callback_preparation_required=True)
    assert station_rows[0x9A92]['hex']=='21589a' and station_rows[0x9A95]['hex']=='22909a'
    hover_reset=[r for r in sites if r['region']=='Station' and r['writer']==0x9A95 and r['instruction']==0x9A8F]
    assert len(hover_reset)==1 and hover_reset[0]['operand_bytes_overwritten']==[0x9A90,0x9A91]
    assert not hover_reset[0]['same_write_overwrites_original_opcode']
    hover_reset[0].update(actual_absolute_destination_domain_proved_here=True,ROM_destination_excluded_here=True,
        conditional_destination=0x9A58,entry_through_hover_reset_load_required=True)
    # Проверка источника отложенного hover, содержимое указателя здесь не ограничивается.
    for pc,raw in {0x6485:'dd6e06',0x6488:'dd6607',0x648B:'dd228d9a',0x648F:'22909a'}.items():
        assert station_rows[pc]['hex']==raw
    hover_dynamic=[r for r in sites if r['region']=='Station' and r['writer']==0x648F and r['instruction']==0x9A8F]
    assert len(hover_dynamic)==1
    hover_dynamic[0].update(pointer_source_index_register='IX',pointer_source_field_offsets=[6,7],
        full_interface_record_pointer_domain_proved=False)
    for target,expected_writers in ((0x9A89,set(periodic_domains)),(0x9A90,{0x648F,0x9A95})):
        reference=next(r for r in mutations if r['region']=='Station' and r['target']==target)
        offset=reference['target_offset']
        overlaps=[r for r in mutations if r['target_slot']==4
            and r['target_offset']<offset+2 and offset<r['target_offset']+r['size']]
        assert {(r['region'],r['writer']) for r in overlaps}=={('Station',w) for w in expected_writers}
    # Проверка двух CALL возврата точек, выбор определяется Sign байтовой разности, не входным Carry.
    controls_rows=next({r['address']:r for r in g['instructions']} for g in flow if g['name']=='Controls')
    for pc,raw in {0xCC63:'7d',0xCC64:'d640',0xCC66:'2116ce',0xCC69:'f26fcc',
        0xCC6C:'215dce',0xCC6F:'2231cd',0xCC72:'22fccd',
        0xCD30:'cd16ce',0xCDFB:'cd16ce'}.items():
        assert controls_rows[pc]['hex']==raw
    respawn_sites=[r for r in sites if r['region']=='Controls' and r['writer'] in (0xCC6F,0xCC72)]
    assert len(respawn_sites)==2
    for site in respawn_sites:
        instruction=0xCD30 if site['writer']==0xCC6F else 0xCDFB
        assert site['target_region']=='Controls' and site['instruction']==instruction
        assert site['operand_bytes_overwritten']==[instruction+1,instruction+2]
        assert not site['same_write_overwrites_original_opcode']
        site.update(actual_absolute_destination_domain_proved_here=True,ROM_destination_excluded_here=True,
            conditional_destination_domain=[0xCE16,0xCE5D],physical_bank_required=1,
            entry_through_SUB_0x40_and_HL_selection_required=True)
        mutation=next(r for r in mutations if r['region']=='Controls' and r['writer']==site['writer'])
        offset=mutation['target_offset']
        overlaps=[r for r in mutations if r['target_slot']==mutation['target_slot']
            and r['target_offset']<offset+2 and offset<r['target_offset']+r['size']]
        assert {(r['region'],r['writer']) for r in overlaps}=={('Controls',site['writer'])}
    respawn_selector=[dict(input_L=value,result=(value-0x40)&255,
        destination=0xCE5D if ((value-0x40)&0x80) else 0xCE16) for value in range(256)]
    assert Counter(r['destination'] for r in respawn_selector)=={0xCE16:128,0xCE5D:128}
    # Проверка младшего байта JP двух копий заливки, неизменный старший байт не заменяет геометрический договор.
    polygon_domains=[]
    for region in ('Action','ThreeD'):
        rows=next({r['address']:r for r in g['instructions']} for g in flow if g['name']==region)
        for pc,raw in {0xD234:'fd94',0xD236:'300e',0xD238:'87',0xD239:'3244d2',0xD243:'c300d1'}.items():
            assert rows[pc]['hex']==raw
        matching=[r for r in sites if r['region']==region and r['writer']==0xD239 and r['instruction']==0xD243]
        assert len(matching)==1 and matching[0]['target_region']==region
        assert matching[0]['operand_bytes_overwritten']==[0xD244]
        assert not matching[0]['same_write_overwrites_original_opcode']
        all_targets=sorted({0xD100+((value*2)&255) for value in range(256)})
        geometry_targets=sorted({0xD100+((-2*distance)&255) for distance in range(1,32)})
        assert all_targets==list(range(0xD100,0xD200,2))
        assert geometry_targets==list(range(0xD1C2,0xD200,2))
        assert all(target in rows for target in geometry_targets)
        mutation=next(r for r in mutations if r['region']==region and r['writer']==0xD239)
        offset=mutation['target_offset']
        overlaps=[r for r in mutations if r['target_slot']==mutation['target_slot']
            and r['target_offset']<offset+2 and offset<r['target_offset']+r['size']]
        assert {(r['region'],r['writer']) for r in overlaps}=={(region,0xD239)}
        matching[0].update(actual_absolute_destination_domain_proved_here=True,ROM_destination_excluded_here=True,
            byte_only_destination_domain=all_targets,geometry_conditioned_destination_domain=geometry_targets,
            original_JP_opcode_and_high_byte_0xD1_required=True,
            byte_only_domain_not_all_valid_raster_entries=True,
            geometry_requires_ordered_byte_columns_0_to_31=True)
        polygon_domains.append(dict(region=region,all_byte_targets=all_targets,geometry_targets=geometry_targets))
    # Повторная статическая проверка домена строкового JP спрайта, полный растеризатор не исполняется.
    from InspectVoxelSpriteRowEntries import inspect as inspect_sprite_row_entries
    sprite_entries=inspect_sprite_row_entries()
    assert sprite_entries['passed'] and sprite_entries['dynamic_targets']==64
    assert sprite_entries['visible_horizontal_intervals']==2080
    assert sprite_entries['original_disk_sha256']==base['original_disk_sha256']
    assert sprite_entries['control_flow_sha256']==base['control_flow_sha256']
    saved_sprite_bytes=(reports/'VoxelSpriteRowEntriesInspection.json').read_bytes()
    assert sprite_entries==json.loads(saved_sprite_bytes)
    sprite_targets=sorted({r[key] for r in sprite_entries['targets'] for key in ('even_entry','odd_entry')})
    assert len(sprite_targets)==64 and all(0xC000<=target<=0xFFFF for target in sprite_targets)
    sprite_sites=[r for r in sites if r['region']=='Voxel' and r['writer']==0xEE53 and r['instruction']==0xEE77]
    assert len(sprite_sites)==1 and sprite_sites[0]['operand_bytes_overwritten']==[0xEE78,0xEE79]
    assert not sprite_sites[0]['same_write_overwrites_original_opcode']
    sprite_sites[0].update(actual_absolute_destination_domain_proved_here=True,ROM_destination_excluded_here=True,
        geometry_conditioned_destination_domain=sprite_targets,physical_bank_required=3,
        requires_valid_visible_bounds_and_original_preparation=True,
        full_raster_or_arbitrary_SMC_proved=False)
    sprite_mutation=next(r for r in mutations if r['region']=='Voxel' and r['writer']==0xEE53)
    offset=sprite_mutation['target_offset']
    overlaps=[r for r in mutations if r['target_slot']==sprite_mutation['target_slot']
        and r['target_offset']<offset+2 and offset<r['target_offset']+r['size']]
    assert {(r['region'],r['writer']) for r in overlaps}=={('Voxel',0xEE53)}
    # Проверка переходного возврата D3D, DE не является произвольно ограниченным внутри умножителя.
    d3d_rows=next({r['address']:r for r in g['instructions']} for g in flow if g['name']=='D3D')
    assert d3d_rows[0xEB10]['hex']=='ed537ceb' and d3d_rows[0xEB7B]['hex']=='c30000'
    multiply_callers=[(g['name'],r['address']) for g in flow for r in g['instructions']
        if re.fullmatch(r'(?:CALL|JP|JR)(?: (?:NZ|Z|NC|C|PO|PE|P|M),| )#EB10',r['operation'])]
    expected_callers=(0xEB88,0xEB96,0xEBA9,0xEBBF,0xEBCE,0xEBE2,0xEBF8,0xEC07,0xEC1B)
    assert set(multiply_callers)=={('D3D',pc) for pc in expected_callers} and len(multiply_callers)==9
    continuation_sites=[]
    for pc in expected_callers:
        destination=pc+3
        assert d3d_rows[pc]['hex']=='c310eb'
        assert d3d_rows[pc-3]['hex']==(bytes([0x11])+destination.to_bytes(2,'little')).hex()
        assert destination in d3d_rows
        continuation_sites.append(dict(JP_site=pc,DE_constant_load=pc-3,destination=destination))
    multiply_sites=[r for r in sites if r['region']=='D3D' and r['writer']==0xEB10 and r['instruction']==0xEB7B]
    assert len(multiply_sites)==1 and multiply_sites[0]['operand_bytes_overwritten']==[0xEB7C,0xEB7D]
    assert not multiply_sites[0]['same_write_overwrites_original_opcode']
    multiply_sites[0].update(actual_absolute_destination_domain_proved_here=True,ROM_destination_excluded_here=True,
        conditional_destination_domain=[pc+3 for pc in expected_callers],
        only_registered_prepared_direct_callers_assumed=True,physical_bank_required=4,
        input_DE_unrestricted_outside_registered_callers=True,CPU_stack_return_not_consumed=True)
    multiply_mutation=next(r for r in mutations if r['region']=='D3D' and r['writer']==0xEB10)
    offset=multiply_mutation['target_offset']
    overlaps=[r for r in mutations if r['target_slot']==multiply_mutation['target_slot']
        and r['target_offset']<offset+2 and offset<r['target_offset']+r['size']]
    assert {(r['region'],r['writer']) for r in overlaps}=={('D3D',0xEB10)}
    # Проверка возврата ISR к аппаратному PC, конечный список адресов здесь не выдумывается.
    irq_bytes={0x9AEA:'f3',0x9AEB:'ed730d9c',0x9AEF:'31439c',0x9BBA:'2a0d9c',
        0x9BBD:'5e',0x9BBE:'23',0x9BBF:'56',0x9BC0:'23',0x9BC1:'220d9c',
        0x9BC4:'ed53119c',0x9C0C:'310000',0x9C0F:'fb',0x9C10:'c30000'}
    for pc,raw in irq_bytes.items():
        assert station_rows[pc]['hex']==raw
    irq_sites=[r for r in sites if r['region']=='Station' and r['writer']==0x9BC4 and r['instruction']==0x9C10]
    assert len(irq_sites)==1 and irq_sites[0]['operand_bytes_overwritten']==[0x9C11,0x9C12]
    assert not irq_sites[0]['same_write_overwrites_original_opcode']
    irq_sites[0].update(hardware_PC_restoration_proved_for_preserved_context=True,
        destination_source='little_endian_word_at_hardware_interrupt_stack_pointer',
        captured_SP_operand=0x9C0D,restored_SP_delta=2,exit_sequence='LD SP,saved_SP_plus_2; EI; JP saved_PC',
        finite_runtime_target_set_proved=False,ROM_destination_excluded_here=False,
        hardware_PC_must_survive_child_calls_and_stack_repair=True,
        source_is_interrupt_resume_PC_not_new_callback_selection=True)
    irq_mutation=next(r for r in mutations if r['region']=='Station' and r['writer']==0x9BC4)
    offset=irq_mutation['target_offset']
    overlaps=[r for r in mutations if r['target_slot']==4
        and r['target_offset']<offset+2 and offset<r['target_offset']+r['size']]
    assert {(r['region'],r['writer']) for r in overlaps}=={('Station',0x9BC4)}
    # Проверка продолжения без суффикса LANG, путь через DispatchToken сюда не подменяется.
    text_rows=next({r['address']:r for r in g['instructions']} for g in flow if g['name']=='Text')
    assert text_rows[0xC7EE]['hex']=='2204c8' and text_rows[0xC803]['hex']=='c30000'
    suffix_callers=(0xC1D5,0xC1F9,0xC217,0xC237,0xC27A,0xC29C,0xC2C8,
        0xC2E3,0xC2FD,0xC317,0xC38F,0xC3A5,0xC3BB,0xC3D1)
    actual_callers=[(g['name'],r['address']) for g in flow for r in g['instructions']
        if re.fullmatch(r'(?:CALL|JP|JR)(?: (?:NZ|Z|NC|C|PO|PE|P|M),| )#C7EE',r['operation'])]
    assert set(actual_callers)=={('Text',pc) for pc in suffix_callers} and len(actual_callers)==14
    suffix_continuations=[]
    for pc in suffix_callers:
        assert text_rows[pc]['hex']=='c3eec7'
        assert text_rows[pc-3]['hex']==(bytes([0x21])+(pc+3).to_bytes(2,'little')).hex()
        assert pc+3 in text_rows
        suffix_continuations.append(dict(JP_site=pc,HL_constant_load=pc-3,destination=pc+3))
    suffix_sites=[r for r in sites if r['region']=='Text' and r['writer']==0xC7EE and r['instruction']==0xC803]
    assert len(suffix_sites)==1 and suffix_sites[0]['operand_bytes_overwritten']==[0xC804,0xC805]
    assert not suffix_sites[0]['same_write_overwrites_original_opcode']
    suffix_sites[0].update(actual_absolute_destination_domain_proved_here=True,ROM_destination_excluded_here=True,
        conditional_destination_domain=[pc+3 for pc in suffix_callers],
        only_registered_prepared_direct_callers_assumed=True,
        input_HL_unrestricted_outside_registered_callers=True,
        suffix_dispatch_path_is_separate=True)
    suffix_mutation=next(r for r in mutations if r['region']=='Text' and r['writer']==0xC7EE)
    offset=suffix_mutation['target_offset']
    overlaps=[r for r in mutations if r['target_slot']==suffix_mutation['target_slot']
        and r['target_offset']<offset+2 and offset<r['target_offset']+r['size']]
    assert {(r['region'],r['writer']) for r in overlaps}=={('Text',0xC7EE)}
    # Проверка двух участков маршрута глифа, нулевой AfterWrap не считается исполняемой целью.
    from InspectGlyphPixelWriteDomain import inspect as inspect_glyph_routes
    glyph_routes=inspect_glyph_routes()
    assert glyph_routes['passed'] and glyph_routes['physical_routes']==128
    assert glyph_routes['origin_cases']==47360 and glyph_routes['kernel_instructions_checked']==2722
    assert glyph_routes['original_disk_sha256']==base['original_disk_sha256']
    assert glyph_routes['control_flow_sha256']==base['control_flow_sha256']
    glyph_report_bytes=(reports/'GlyphPixelWriteDomainInspection.json').read_bytes()
    assert glyph_routes==json.loads(glyph_report_bytes)
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entry=next(r for r in manifest['entries'] if r['slot']==4)
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    route_data=disk[entry['offset']+0x3200:entry['offset']+0x3400]
    assert len(route_data)==512
    glyph_entries=[]
    glyph_targets=set()
    for index in range(128):
        first=int.from_bytes(route_data[4*index:4*index+2],'little')
        second=int.from_bytes(route_data[4*index+2:4*index+4],'little')
        phase=index&7
        assert first in station_rows and first>=0x4000
        assert (second==0)==(phase==0)
        if phase:
            assert second in station_rows and second>=0x4000
            glyph_targets.add(second)
        glyph_targets.add(first)
        glyph_entries.append(dict(index=index,phase=phase,first=first,after_wrap=second,
            after_wrap_executed=(phase!=0)))
    for pc,raw in {0xAEFF:'4e',0xAF00:'2c',0xAF01:'46',0xAF02:'2c',
        0xAF03:'a7',0xAF04:'ed430aaf',0xAF08:'d9',0xAF09:'c30000'}.items():
        assert station_rows[pc]['hex']==raw
    glyph_sites=[r for r in sites if r['region']=='Station' and r['writer']==0xAF04 and r['instruction']==0xAF09]
    assert len(glyph_sites)==1 and glyph_sites[0]['operand_bytes_overwritten']==[0xAF0A,0xAF0B]
    glyph_sites[0].update(actual_absolute_destination_domain_proved_here=True,ROM_destination_excluded_here=True,
        geometry_conditioned_destination_domain=sorted(glyph_targets),
        original_routes_valid_setup_and_FGlyphFrame_required=True,
        zero_AfterWrap_excluded_only_by_phase_and_kernel_protocol=True)
    glyph_mutation=next(r for r in mutations if r['region']=='Station' and r['writer']==0xAF04)
    offset=glyph_mutation['target_offset']
    overlaps=[r for r in mutations if r['target_slot']==4
        and r['target_offset']<offset+2 and offset<r['target_offset']+r['size']]
    assert {(r['region'],r['writer']) for r in overlaps}=={('Station',0xAF04)}
    # Проверка подготовленного обработчика вступления, одинаковый адрес Station не считается входом Intro.
    intro_rows=next({r['address']:r for r in g['instructions']} for g in flow if g['name']=='Intro')
    for pc,raw in {0x65A7:'012c01',0x65AA:'211e66',0x65AD:'cd4b6a',
        0x6A4B:'225e6a',0x6A5D:'cdcdcd'}.items():
        assert intro_rows[pc]['hex']==raw
    timed_callers=[(g['name'],r['address']) for g in flow for r in g['instructions']
        if re.fullmatch(r'(?:CALL|JP|JR)(?: (?:NZ|Z|NC|C|PO|PE|P|M),| )#6A4B',r['operation'])]
    assert set(timed_callers)=={('Intro',0x65AD),('Station',0x69DD)} and len(timed_callers)==2
    assert intro_rows[0x6A4B]['slot']==3 and station_rows[0x6A4B]['slot']==4
    assert 0x661E in intro_rows
    timed_sites=[r for r in sites if r['region']=='Intro' and r['writer']==0x6A4B and r['instruction']==0x6A5D]
    assert len(timed_sites)==1 and timed_sites[0]['operand_bytes_overwritten']==[0x6A5E,0x6A5F]
    assert not timed_sites[0]['same_write_overwrites_original_opcode']
    timed_sites[0].update(actual_absolute_destination_domain_proved_here=True,ROM_destination_excluded_here=True,
        conditional_destination=0x661E,conditional_destination_symbol='Intro.DrawFinalTextureFrame.Entry',
        only_original_Intro_context_and_prepared_caller_0x65AD_assumed=True,
        same_numeric_Station_target_is_different_code=True,
        input_HL_unrestricted_outside_prepared_Intro_caller=True)
    timed_mutation=next(r for r in mutations if r['region']=='Intro' and r['writer']==0x6A4B)
    offset=timed_mutation['target_offset']
    overlaps=[r for r in mutations if r['target_slot']==timed_mutation['target_slot']
        and r['target_offset']<offset+2 and offset<r['target_offset']+r['size']]
    assert {(r['region'],r['writer']) for r in overlaps}=={('Intro',0x6A4B)}
    # Проверка двух фиксированных сбросов callback закрытия и отдельного переноса NextCallback.
    for pc,raw in {0x9E8A:'cd589a',0x9E8D:'21589a',0x9E90:'228b9e',
        0xCC89:'21589a',0xCC8C:'228b9e',0xCCA3:'210000',0xCCA6:'228b9e',0xCC21:'22a4cc'}.items():
        assert station_rows[pc]['hex']==raw
    close_sites=[r for r in sites if r['target_region']=='Station' and r['instruction']==0x9E8A]
    assert len(close_sites)==3 and {r['writer'] for r in close_sites}=={0x9E90,0xCC8C,0xCCA6}
    for site in close_sites:
        assert site['region']=='Station' and site['operand_bytes_overwritten']==[0x9E8B,0x9E8C]
        assert not site['same_write_overwrites_original_opcode']
        if site['writer'] in (0x9E90,0xCC8C):
            site.update(actual_absolute_destination_domain_proved_here=True,ROM_destination_excluded_here=True,
                conditional_destination=0x9A58,entry_through_immediate_HL_load_required=True,
                close_callback_disable_or_post_return_reset=True)
        else:
            site.update(source_operand=0xCCA4,source_operand_writer=0xCC21,
                source_operand_receives_external_HL=True,full_NextCallback_domain_proved=False)
    for target,expected in ((0x9E8B,{0x9E90,0xCC8C,0xCCA6}),(0xCCA4,{0xCC21})):
        reference=next(r for r in mutations if r['region']=='Station' and r['target']==target)
        offset=reference['target_offset']
        overlaps=[r for r in mutations if r['target_slot']==4
            and r['target_offset']<offset+2 and offset<r['target_offset']+r['size']]
        assert {(r['region'],r['writer']) for r in overlaps}=={('Station',pc) for pc in expected}
    # Проверка всех зарегистрированных прямых вызовов активатора в контексте Station.
    activation_callers=(0x79C3,0x7A21,0x7A61,0x7A8E,0x7AAA,0x7AC0,0x7B17,0x7B31,
        0x7B4C,0x7B5D,0x7BBC,0x7C60,0x7C8A,0x7CC2,0x7D04,0x7D30,0x7D5F,
        0x7D83,0x7DA5,0x7DC1,0x7DED,0x7E56,0xAA39)
    activation_references=[(g['name'],r['address'],r['operation']) for g in flow for r in g['instructions']
        if re.fullmatch(r'(?:CALL|JP|JR)(?: (?:NZ|Z|NC|C|PO|PE|P|M),| )#CC21',r['operation'])]
    assert {(region,pc) for region,pc,_ in activation_references}==(
        {('Station',pc) for pc in activation_callers}
        |{(region,pc) for region in ('Action','ThreeD') for pc in (0xCC18,0xCC1D)})
    prepared_callbacks=[]
    for pc in activation_callers:
        assert station_rows[pc]['hex']=='cd21cc'
        if pc==0x7E56:
            continue
        raw=bytes.fromhex(station_rows[pc-3]['hex'])
        assert len(raw)==3 and raw[0]==0x21
        target=int.from_bytes(raw[1:],'little')
        assert target in station_rows
        prepared_callbacks.append(dict(call=pc,HL_load=pc-3,destination=target))
    # Проверка исключения, диспетчер передаёт тот же HL, через который делает JP (HL).
    dispatch_bytes={0x9DEC:'af',0x9DED:'cded9e',0x9DF0:'e5',0x9DF1:'dde1',
        0x9DF3:'23',0x9DF4:'23',0x9DF5:'23',0x9DF6:'23',0x9DF7:'7e',0x9DF8:'3220ca',
        0x9DFB:'23',0x9DFC:'23',0x9DFD:'7e',0x9DFE:'23',0x9DFF:'66',0x9E00:'6f',
        0x9E01:'23',0x9E02:'23',0x9E03:'23',0x9E04:'f1',0x9E05:'3d',
        0x9E06:'323998',0x9E09:'e9',0x7E53:'c3567e',0x7E56:'cd21cc'}
    for pc,raw in dispatch_bytes.items():
        assert station_rows[pc]['hex']==raw
    # Проверка арифметики адреса записи, поле ноль и индекс 8 задают Item08 по F17D.
    for pc,raw in {0x9EED:'c5',0x9EEE:'29',0x9EEF:'29',0x9EF0:'29',0x9EF1:'29',
        0x9EF2:'0efd',0x9EF4:'81',0x9EF5:'4f',0x9EF6:'3ef0',0x9EF8:'ce00',
        0x9EFA:'47',0x9EFB:'09',0x9EFC:'b7',0x9EFD:'c1',0x9EFE:'c9'}.items():
        assert station_rows[pc]['hex']==raw
    source_map_bytes=(reports/'SourceMap.json').read_bytes()
    item_table=next(r for r in json.loads(source_map_bytes)
        if r['path']=='Source/Station/Data/InterfaceItems.asm')
    assert item_table['slot']==4 and item_table['origin']==0xF0FD and item_table['length']>=9*16
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    station_entry=next(r for r in manifest['entries'] if r['slot']==4)
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    start=station_entry['offset']+item_table['offset']
    table_bytes=disk[start:start+item_table['length']]
    assert sha256(table_bytes).hexdigest()==item_table['sha256']
    assert int.from_bytes(table_bytes[8*16+6:8*16+8],'little')==0x7E53
    flight_references=[(g['name'],r['address']) for g in flow for r in g['instructions']
        if re.fullmatch(r'(?:CALL|JP|JR)(?: (?:NZ|Z|NC|C|PO|PE|P|M),| )#(?:7E53|7E56)',r['operation'])]
    assert flight_references==[('Station',0x7E53)]
    prepared_callbacks.append(dict(call=0x7E56,destination=0x7E56,
        required_entry='DispatchInterfaceEvent.JP_HL',dispatch=0x9E09,
        original_item_index=8,original_EventHandler=0x7E53,EventHandler_action_offset=3))
    callback_domain=sorted({r['destination'] for r in prepared_callbacks})
    assert len(prepared_callbacks)==23 and len(callback_domain)==23
    next_site=next(r for r in close_sites if r['writer']==0xCCA6)
    next_site.update(actual_absolute_destination_domain_proved_here=True,ROM_destination_excluded_here=True,
        conditional_destination_domain=callback_domain,
        registered_Station_callers_and_dispatch_origin_for_7E56_required=True,
        initial_zero_NextCallback_not_accepted_as_prepared=True,
        all_indirect_entries_and_runtime_pointer_writers_exhausted=False)
    # Проверка переноса EventHandler только для верхнего рисователя и разрешённых Flags.
    for pc,raw in {0x6469:'dde1',0x646B:'11fcff',0x646E:'dd19',0x6470:'cd52cb',
        0x6473:'dd5e0c',0x6476:'dd560d',0x6479:'b7',0x647A:'ed52',0x647C:'2014',
        0x647E:'dd7e04',0x6481:'e6c0',0x6483:'200d',0x6485:'dd6e06',
        0x6488:'dd6607',0x648B:'dd228d9a',0x648F:'22909a'}.items():
        assert station_rows[pc]['hex']==raw
    assert item_table['length']==46*16+1 and table_bytes[-1]==0x80
    function_bytes=(reports/'Functions.json').read_bytes()
    station_functions={r['address']:r for r in json.loads(function_bytes) if r['region']=='Station'}
    hover_items=[]
    for index in range(46):
        # Чтение физического слова обработчика без подмены адресом действия Handler+3.
        item=table_bytes[index*16:(index+1)*16]
        target=int.from_bytes(item[6:8],'little')
        assert target in station_rows and target in station_functions and target>=0x4000
        function=station_functions[target]
        row=station_rows[target]
        assert (function['slot'],function['offset'])==(row['slot'],row['offset'])
        hover_items.append(dict(index=index,record=0xF0FD+index*16,
            original_flags=item[4],original_flags_allow_callback=(item[4]&0xC0)==0,
            EventHandler=target,function=function['name'],path=function['path']))
    hover_domain=sorted({r['EventHandler'] for r in hover_items})
    initial_hover_domain=sorted({r['EventHandler'] for r in hover_items if r['original_flags_allow_callback']})
    assert len(hover_domain)==46 and len(initial_hover_domain)==21
    hover_site=next(r for r in sites if r['region']=='Station' and r['writer']==0x648F)
    assert hover_site['instruction']==0x9A8F and not hover_site['same_write_overwrites_original_opcode']
    assert hover_site['operand_bytes_overwritten']==[0x9A90,0x9A91]
    hover_site.update(actual_absolute_destination_domain_proved_here=True,ROM_destination_excluded_here=True,
        conditional_destination_domain=hover_domain,
        original_flags_eligible_destination_domain=initial_hover_domain,
        IX_is_valid_FInterfaceItem_record_required=True,original_EventHandler_words_required=True,
        matching_last_DrawHandler_and_Flags_C0_clear_required=True,
        all_runtime_table_field_writers_and_indirect_aliases_exhausted=False,
        original_flags_allow_does_not_prove_actual_callback_execution=True)
    absolute_remaining=[r for r in sites if r['kind'] in ('JP','CALL')
        and not r['actual_absolute_destination_domain_proved_here']
        and not r.get('hardware_PC_restoration_proved_for_preserved_context',False)]
    assert len(absolute_remaining)==0
    vertex_proofs = attach_action_vertex_branches(reports, sites, base)
    counts=Counter(r['kind'] for r in sites)
    unique={(r['target_region'],r['instruction']) for r in sites}
    report=dict(passed=True,source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=base['original_disk_sha256'],control_flow_sha256=base['control_flow_sha256'],
        modified_code_sha256=base['modified_code_sha256'],original_instructions_checked=base['original_instructions_checked'],
        registered_mutations_scanned=len(mutations),writer_instruction_intersections=len(sites),
        unique_initial_branch_instructions=len(unique),writer_intersections_by_kind=dict(counts),sites=sites,
        Station_RenderCall_constant_writer_count=9,Station_RenderCall_registered_operand_writers_exhausted=True,
        Station_RenderCall_initial_unprepared_zero_target_safe_proved=False,
        Station_band_pattern_writer_count=11,Station_BandDefault_domain=[0xC1C0,0xC1CF],
        Station_centered_owner_writer_count=2,Station_centered_owner_target_domain=[0xC2DE,0xBEAE],
        Station_periodic_preparation_writer_count=9,Station_hover_reset_writer_count=1,
        Station_periodic_destination_domain=[0x9A58,0x68EA,0x78D6],
        Station_hover_dynamic_pointer_domain_proved=False,
        Station_hover_original_table_items=hover_items,
        Station_hover_original_table_destination_domain=hover_domain,
        Station_hover_original_flags_eligible_destination_domain=initial_hover_domain,
        Station_hover_functions_sha256=sha256(function_bytes).hexdigest(),
        Controls_point_respawn_writer_count=2,Controls_point_respawn_selector_cases=respawn_selector,
        polygon_low_byte_JP_writer_count=2,polygon_low_byte_JP_domains=polygon_domains,
        Voxel_sprite_row_entry_writer_count=1,Voxel_sprite_row_entry_target_count=64,
        Voxel_sprite_row_entry_visible_intervals=2080,Voxel_sprite_row_entry_static_helper_reexecuted=True,
        Voxel_sprite_row_entry_helper_sha256=sha256(
            (ROOT/'Tools/Disasm/Research/InspectVoxelSpriteRowEntries.py').read_bytes()).hexdigest(),
        Voxel_sprite_row_entry_report_sha256=sha256(saved_sprite_bytes).hexdigest(),
        D3D_multiplier_continuation_writer_count=1,D3D_multiplier_prepared_continuation_sites=continuation_sites,
        context_return_classified_without_finite_target_domain_count=1,
        context_return_sites=irq_sites,
        Text_field_suffix_default_writer_count=1,Text_field_suffix_prepared_continuations=suffix_continuations,
        Station_glyph_route_writer_count=1,Station_glyph_physical_routes=glyph_entries,
        Station_glyph_nonzero_target_count=len(glyph_targets),Station_glyph_address_helper_reexecuted=True,
        Station_glyph_address_helper_sha256=sha256(
            (ROOT/'Tools/Disasm/Research/InspectGlyphPixelWriteDomain.py').read_bytes()).hexdigest(),
        Station_glyph_address_report_sha256=sha256(glyph_report_bytes).hexdigest(),
        Intro_timed_effect_writer_count=1,Intro_timed_effect_prepared_target=0x661E,
        Intro_timed_effect_same_numeric_target_contexts=timed_callers,
        Station_close_callback_constant_reset_writer_count=2,
        Station_close_callback_NextCallback_domain_proved=False,
        Station_close_callback_prepared_callers=prepared_callbacks,
        Station_close_callback_prepared_destination_domain=callback_domain,
        Station_close_callback_original_Item08_checked=True,
        Station_close_callback_source_map_sha256=sha256(source_map_bytes).hexdigest(),
        Station_close_callback_same_numeric_other_contexts=[dict(region=region,address=pc,operation=op)
            for region,pc,op in activation_references if region!='Station'],
        remaining_absolute_writer_intersections=absolute_remaining,remaining_absolute_writer_intersection_count=0,
        all_mutation_bytes_scanned_including_cross_instruction_writes=True,
        all_relative_JR_destinations_in_RAM_under_original_opcode=True,
        instruction_entry_opcode_preservation_and_runtime_phase_assumed=True,
        global_indirect_control_flow_or_BANK_unreachability_proved=False,
        CPU_execution=False,assembly_executed=False,native_execution=False)
    report['Action_vertex_phase_models'] = vertex_proofs
    (reports/'ModifiedBranchOperandDomainsInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


if __name__=='__main__':
    result=inspect()
    print(json.dumps(dict(passed=True,line_sites=result['conditional_line_mode_site_count'],
        music_sites=result['music_verified_writer_sites'],music_constant_sites=result['music_constant_fragment_site_count'],
        music_E_sites=result['music_E_rearm_site_count'],
        music_marker_sites=result['music_marker_copy_site_count'],
        music_tick_entry_sites=result['music_tick_entry_site_count'],
        intro_sites=result['intro_opcode_site_count'],
        runtime_data_overlays=result['runtime_data_overlay_site_count'],
        spawn_gate_sites=result['spawn_gate_opcode_site_count'],
        station_text_sites=result['station_text_line_end_site_count'],
        station_repaint_sites=result['station_repaint_exit_site_count'],
        map_arc_sites=result['map_arc_branch_site_count'],
        voxel_parity_sites=result['voxel_sprite_parity_site_count'],
        action_view_sites=result['action_view_direction_site_count'],
        action_free_flight_sites=result['action_free_flight_site_count'],
        station_mouse_sites=result['station_mouse_setup_site_count'],
        station_skip_glyph_sites=result['station_skip_glyph_patch_site_count'],
        station_frame_sites=result['station_frame_edge_site_count'],
        later_prefix_sites=result['later_prefix_opcode_site_count'],
        later_prefix_remaining=result['later_prefix_opcode_remaining_count'],
        remaining=result['remaining_opcode_start_count'])))
