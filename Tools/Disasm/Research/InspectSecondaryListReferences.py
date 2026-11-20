"""Входы второго списка в полном TRD и зарегистрированном коде, без вывода о недостижимости.

Документация: ../../../Docs/SecondaryEquipmentRows.md#физические-кандидаты-ссылок-на-входы
"""
from hashlib import sha256
from pathlib import Path
import json
import re

from CheckIntro import ROOT


TARGETS = {0x735F: 'ScrollSecondaryRows', 0x7386: 'SelectSecondaryRow',
           0x73D7: 'TryDrawSecondaryList', 0x73DE: 'DrawSecondaryList',
           0x73FB: 'DrawSecondaryList.RenderRows', 0x7403: 'PrintSecondaryRows'}


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert len(disk) == 655360 and sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    instructions, direct, returns = [], [], []
    for region in flow:
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            item = dict(region=region['name'], pc=row['address'], operation=row['operation'],
                        slot=row['slot'], disk_offset=start, length=len(raw))
            instructions.append(item)
            match = re.fullmatch(r'(?:CALL|JP|JR|DJNZ) (?:(?:[A-Z]+),)?#([0-9A-F]{4})', row['operation'])
            if match and int(match[1], 16) in TARGETS:
                direct.append(dict(**item, target=int(match[1], 16)))
            if row['operation'].startswith(('CALL ', 'RST ')):
                address = (row['address'] + len(raw)) & 65535
                if address in TARGETS:
                    returns.append(dict(**item, return_address=address))

    physical = []
    for address, name in TARGETS.items():
        word = address.to_bytes(2, 'little')
        hits, offset = [], disk.find(word)
        while offset != -1:
            owners = [dict(slot=row['slot'], file_offset=offset-row['offset'])
                      for row in entries.values()
                      if row['offset'] <= offset and offset+2 <= row['offset']+row['allocated_length']]
            context = [row for row in instructions
                       if row['disk_offset'] < offset+2 and offset < row['disk_offset']+row['length']]
            hits.append(dict(disk_offset=offset, allocated_file_owners=owners,
                             overlapping_registered_instructions=context,
                             executable_reference_proved=False))
            offset = disk.find(word, offset+1)
        physical.append(dict(target=address, name=name, physical_matches=len(hits), matches=hits))
    assert next(row for row in physical if row['target']==0x7386)['physical_matches']==0
    predecessors = [dict(target=target, preceding_instructions=[row for row in instructions
                    if row['region']=='Station' and row['pc']+row['length']==target])
                    for target in TARGETS]
    select_predecessor = next(row for row in predecessors if row['target']==0x7386)
    assert [(row['pc'],row['operation']) for row in select_predecessor['preceding_instructions']]==[(0x7385,'RET')]
    external = [row for row in direct if row['region']!='Station' or not 0x735F<=row['pc']<0x741E]
    assert not external and not returns
    # Проверка всех адресов блока, а не только шести именованных точек входа.
    block_start,block_end=0x735F,0x741E
    block_direct=[]
    for row in instructions:
        match=re.fullmatch(r'(?:CALL|JP|JR)(?: (?:NZ|Z|NC|C|PO|PE|P|M),| )#([0-9A-F]{4})',row['operation'])
        if match and block_start<=int(match[1],16)<block_end:
            block_direct.append(dict(**row,target=int(match[1],16)))
    numeric_other_contexts=[r for r in block_direct if r['region']!='Station']
    block_direct=[r for r in block_direct if r['region']=='Station']
    assert all(block_start<=r['pc']<block_end for r in block_direct)
    # Проверка условных диапазонов изменяемых переходов из отдельного актуального аудита.
    branch_bytes=(reports/'ModifiedBranchOperandDomainsInspection.json').read_bytes()
    branch=json.loads(branch_bytes)
    assert branch['passed'] and branch['original_disk_sha256']==manifest['sha256']
    assert branch['control_flow_sha256']==sha256(flow_bytes).hexdigest()
    assert branch['source_script_sha256']==sha256(
        (ROOT/'Tools/Disasm/Research/InspectModifiedOpcodeDomains.py').read_bytes()).hexdigest()
    assert branch['remaining_absolute_writer_intersection_count']==0
    patched_block_targets=[]
    relative_block_targets=[]
    skipped_context_returns=[]
    for site in branch['sites']:
        if site['target_region']!='Station':
            continue
        if site['kind']=='JR':
            overlap=sorted(set(range(site['all_byte_offset_target_min'],site['all_byte_offset_target_max']+1))
                &set(range(block_start,block_end)))
            if overlap:
                relative_block_targets.append(dict(writer=site['writer'],instruction=site['instruction'],targets=overlap))
            continue
        if site.get('hardware_PC_restoration_proved_for_preserved_context',False):
            skipped_context_returns.append(site['instruction'])
            continue
        assert site['actual_absolute_destination_domain_proved_here']
        domain=site.get('conditional_destination_domain')
        if domain is None:
            domain=site.get('geometry_conditioned_destination_domain')
        if domain is None:
            domain=[site['conditional_destination']]
        for target in domain:
            if block_start<=target<block_end:
                patched_block_targets.append(dict(writer_region=site['region'],writer=site['writer'],
                    instruction=site['instruction'],target=target,
                    preparation_writer_is_inside_block=(site['region']=='Station'
                        and block_start<=site['writer']<block_end)))
    assert patched_block_targets==[dict(writer_region='Station',writer=0x7371,
        instruction=0xA264,target=0x73FB,preparation_writer_is_inside_block=True)]
    assert not relative_block_targets and skipped_context_returns==[0x9C10]
    # Читаются обе физические колонки callback всех 46 исходных элементов.
    station = entries[4]['offset']
    callbacks = []
    for index in range(46):
        row = disk[station+0x90FD+16*index:station+0x910D+16*index]
        assert len(row)==16
        callbacks.append(dict(index=index, first=int.from_bytes(row[6:8], 'little'),
                              second=int.from_bytes(row[12:14], 'little')))
    assert not any(item[key] in TARGETS for item in callbacks for key in ('first','second'))
    # Инвентаризация переходов через регистры с раздельными условиями источников указателей.
    station_code=next({r['address']:r for r in g['instructions']} for g in flow if g['name']=='Station')
    register_sites=[r['pc'] for r in instructions if r['region']=='Station'
        and r['operation'] in ('JP (HL)','JP (IX)','JP (IY)')]
    assert not any(r['region'] in ('StationBoot','StationExit')
        and r['operation'] in ('JP (HL)','JP (IX)','JP (IY)') for r in instructions)
    fill_sites=list(range(0xA0A5,0xA0B4,2))
    assert set(register_sites)=={0x66D2,0x7F2F,0x9D20,0x9E09,*fill_sites}
    # Проверка вычисления HL для всех восьми продолжений заливки.
    for pc,raw in {0xA070:'3ab3ae',0xA073:'1f',0xA074:'1f',0xA075:'1f',0xA076:'e61f',
        0xA078:'d61f',0xA07A:'ed44',0xA07C:'87',0xA07D:'4f',0xA07E:'0600',
        0xA080:'21c4a0',0xA083:'09'}.items():
        assert station_code[pc]['hex']==raw
    for pc in fill_sites:
        assert station_code[pc]['hex']=='e9' and station_code[pc-1]['hex']=='4b'
    fill_domains=[dict(raw_width=value,inner_columns=value>>3,
        JP_target=0xA0C4+2*(31-(value>>3))) for value in range(256)]
    assert {r['JP_target'] for r in fill_domains}==set(range(0xA0C4,0xA103,2))
    assert all(not block_start<=r['JP_target']<block_end for r in fill_domains)
    assert 0xA102 not in station_code
    # Проверка физической таблицы направлений, входной код ограничен шестью разрядами.
    source_map_bytes=(reports/'SourceMap.json').read_bytes()
    pointer_table=next(r for r in json.loads(source_map_bytes)
        if r['path']=='Source/Station/Data/PointerDirections.asm')
    assert pointer_table['slot']==4 and pointer_table['origin']==0x66EE and pointer_table['length']==32
    start=entries[4]['offset']+pointer_table['offset']
    raw=disk[start:start+32]
    assert sha256(raw).hexdigest()==pointer_table['sha256']
    pointer_targets=[int.from_bytes(raw[i:i+2],'little') for i in range(0,32,2)]
    assert all(t in station_code and not block_start<=t<block_end for t in pointer_targets)
    pointer_prefix=[r for pc,r in station_code.items() if 0x6688<=pc<0x66BC]
    assert {r['operation'] for r in pointer_prefix}=={'LD E,A','LD HL,#66E8','XOR A',
        'LD D,A','RRC E','ADC A,A','OR (HL)','LD (HL),A','INC HL','RES 5,E','RES 6,E'}
    assert sum(r['operation']=='RRC E' for r in pointer_prefix)==7
    for pc,raw in {0x6688:'5f',0x668C:'af',0x668D:'57',0x66B8:'cbab',0x66BA:'cbb3',
        0x66BC:'21ee66',0x66BF:'19',0x66C0:'7e',0x66C1:'23',0x66C2:'66',0x66C3:'6f',
        0x66D2:'e9'}.items():
        assert station_code[pc]['hex']==raw
    pointer_offsets=[(((value>>7)|(value<<1))&255)&~0x60 for value in range(64)]
    assert set(pointer_offsets)==set(range(0,32,2))
    draw_targets=sorted({r['second'] for r in callbacks})
    event_action_targets=sorted({(r['first']+3)&65535 for r in callbacks})
    assert all(t in station_code and not block_start<=t<block_end
        for t in draw_targets+event_action_targets)
    register_domains=[dict(instruction=0x66D2,source='PointerDirections',targets=sorted(set(pointer_targets)),
        input_A_below_64_and_original_direction_table_required=True),
        dict(instruction=0x7F2F,source='MoveItemToTail selected DrawHandler',targets=draw_targets,
            valid_draw_list_derived_from_original_interface_records_required=True),
        dict(instruction=0x9D20,source='draw list handler',targets=draw_targets,
            valid_draw_list_derived_from_original_interface_records_required=True),
        dict(instruction=0x9E09,source='EventHandler plus 3',targets=event_action_targets,
            original_EventHandler_and_valid_interface_index_required=True)]
    register_domains.extend(dict(instruction=pc,source='FillWindowBody calculated row entry',
        targets=sorted({r['JP_target'] for r in fill_domains}),
        unmodified_width_preparation_and_HL_preserved_required=True,
        zero_inner_columns_target=0xA102,zero_inner_columns_valid_executable_entry_proved=False)
        for pc in fill_sites)
    # Проверка LANG, первое совпадение в трёх таблицах выбирает адрес обработчика.
    text_code=next({r['address']:r for r in g['instructions']} for g in flow if g['name']=='Text')
    for pc,raw in {0xC7B6:'dd7e00',0xC7B9:'dd23',0xC7BB:'214fca',0xC7BE:'0607',0xC7C0:'c3dac7',
        0xC7C3:'dd7e00',0xC7C6:'dd23',0xC7C8:'213aca',0xC7CB:'0607',0xC7CD:'c3dac7',
        0xC7D0:'dd7e00',0xC7D3:'dd23',0xC7D5:'2180c9',0xC7D8:'0624',0xC7DA:'cde3c7',
        0xC7DD:'23',0xC7DE:'7e',0xC7DF:'23',0xC7E0:'66',0xC7E1:'6f',0xC7E2:'e9',
        0xC7E3:'110300',0xC7E6:'19',0xC7E7:'be',0xC7E8:'c8',0xC7E9:'10fb',0xC7EB:'c31bc0'}.items():
        assert text_code[pc]['hex']==raw
    lang_dispatches=[]
    successes=misses=0
    for entry,anchor,count in ((0xC7B6,0xCA4F,7),(0xC7C3,0xCA3A,7),(0xC7D0,0xC980,36)):
        records=[]
        for index in range(count):
            address=anchor+3*(index+1)
            offset=entries[5]['offset']+address-0xC000
            raw=disk[offset:offset+3]
            assert len(raw)==3
            target=int.from_bytes(raw[1:],'little')
            assert target in text_code and not block_start<=target<block_end
            records.append(dict(address=address,symbol=raw[0],target=target))
        selected=[]
        reachable_records=set()
        for symbol in range(256):
            match=next((r for r in records if r['symbol']==symbol),None)
            if match is None:
                misses+=1
                selected.append(dict(symbol=symbol,target=0xC01B,matched=False))
            else:
                successes+=1
                reachable_records.add(match['address'])
                selected.append(dict(symbol=symbol,target=match['target'],matched=True,
                    record=match['address']))
        lang_dispatches.append(dict(entry=entry,anchor=anchor,physical_records=records,
            outcomes=selected,shadowed_records=[r for r in records if r['address'] not in reachable_records]))
    assert (successes,misses)==(49,719)
    lang_register_sites=[r['pc'] for r in instructions if r['region']=='Text'
        and r['operation'] in ('JP (HL)','JP (IX)','JP (IY)')]
    assert set(lang_register_sites)=={0xC0CE,0xC651,0xC668,0xC67F,0xC6A4,0xC6DA,0xC7E2,0xC848}
    # Привязка актуальных модельных целей без подмены полноты всех runtime-источников.
    model_evidence=[]
    model_reports={}
    for report_name,script_name in (('AssignPipelineVerification','CheckAssignPipeline'),
        ('ExpressionControlVerification','CheckExpressionControl')):
        report_path=reports/(report_name+'.json')
        report_bytes=report_path.read_bytes()
        model=json.loads(report_bytes)
        script_path=ROOT/'Tools/Disasm/Research'/(script_name+'.py')
        assert model['passed'] and model['original_disk_sha256']==manifest['sha256']
        assert model['source_script_sha256']==sha256(script_path.read_bytes()).hexdigest()
        assert not model['all_possible_expression_sources_and_stack_aliases_exhausted']
        model_reports[report_name]=model
        model_evidence.append(dict(report=report_path.relative_to(ROOT).as_posix(),
            report_sha256=sha256(report_bytes).hexdigest(),
            source_script=script_path.relative_to(ROOT).as_posix(),source_script_sha256=model['source_script_sha256'],
            model_reexecuted_in_this_inspector=False))
    assignment=model_reports['AssignPipelineVerification']
    expression=model_reports['ExpressionControlVerification']
    assert assignment['cases']==4312 and assignment['every_executed_JP_HL_observed']
    assert assignment['AssignValue_target_equals_selected_Invoke']
    assert assignment['scalar_and_indexed_Invoke_target_equals_selected_Operator']
    assert expression['observed_EmitOperator_returns']==expression['observed_CallExpression_JP_count']==1670
    assert expression['every_observed_Handler_traced_to_EmitOperator_table_selection']
    assert expression['Left_Right_and_PushExpressionWord_return_checked_at_every_observed_JP']
    assert expression['observed_jump_scope']==dict(operator_cases=1617,nested_and_chain_cases=25,
        nested_storage_profiles_included=False)
    operator_targets=[]
    for index in range(11):
        start=entries[5]['offset']+0x95F+3*(index+1)
        operator_targets.append(int.from_bytes(disk[start+1:start+3],'little'))
    assert set(expression['observed_CallExpression_targets'])==set(operator_targets)
    profile_domains=[]
    for site in assignment['register_indirect_targets']:
        pc=site['pc']
        if pc in (0xC7E2,0xC848):
            continue
        assert site['executions']>0 and text_code[pc]['hex']=='e9'
        if pc==0xC0CE:
            assert site['targets']==[0xC648,0xC65D,0xC674,0xC695,0xC6CB]
        else:
            assert set(site['targets'])==set(operator_targets)
        profile_domains.append(dict(instruction=pc,targets=site['targets'],executions=site['executions'],
            evidence='AssignPipelineVerification',all_runtime_sources_exhausted=False))
    profile_domains.append(dict(instruction=0xC848,targets=expression['observed_CallExpression_targets'],
        executions=expression['observed_CallExpression_JP_count'],evidence='ExpressionControlVerification',
        all_runtime_sources_exhausted=False))
    assert {s['instruction'] for s in profile_domains}==set(lang_register_sites)-{0xC7E2}
    assert all(t in text_code and not block_start<=t<block_end for s in profile_domains for t in s['targets'])
    # Проверка трёх разнесённых таблиц, младший и старший байты не образуют соседнее дисковое слово.
    clip_domains=[]
    codes=(0,1,2,4,5,6,8,9,10)
    prefixes=(('Map',7,0xDE00,0xD4DC,{0xD4C2:'3a33de',0xD4C5:'2f',0xD4C6:'e6f0',
        0xD4C8:'6f',0xD4C9:'3a38de',0xD4CC:'e60f',0xD4CE:'b5',0xD4CF:'6f',
        0xD4D0:'26de',0xD4D2:'5e',0xD4D3:'24',0xD4D4:'56',0xD4D5:'eb',0xD4DC:'e9'}),
        ('D3D',6,0xCC00,0xE1E1,{0xE1C9:'3a30c2',0xE1CC:'2f',0xE1CD:'e6f0',0xE1CF:'6f',0xE1D0:'3a40c2',
        0xE1D3:'e60f',0xE1D5:'b5',0xE1D6:'6f',0xE1D7:'26cc',0xE1D9:'5e',0xE1DA:'24',
        0xE1DB:'56',0xE1DC:'eb',0xE1E1:'e9'}),
        ('D3D',6,0xCC00,0xEB07,{0xEAED:'3a30c2',0xEAF0:'2f',0xEAF1:'e6f0',0xEAF3:'6f',
        0xEAF4:'3a40c2',0xEAF7:'e60f',0xEAF9:'b5',0xEAFA:'6f',0xEAFB:'26cc',
        0xEAFD:'5e',0xEAFE:'24',0xEAFF:'56',0xEB00:'eb',0xEB07:'e9'}))
    for region,slot,low_page,instruction,prefix in prefixes:
        rows=next({r['address']:r for r in g['instructions']} for g in flow if g['name']==region)
        for pc,raw in prefix.items():
            assert rows[pc]['hex']==raw
        start=entries[slot]['offset']+low_page-0xC000
        pages=disk[start:start+512]
        assert len(pages)==512
        targets=[pages[i]+256*pages[256+i] for i in range(256)]
        valid_indices=sorted({16*first+second for first in codes for second in codes})
        valid_targets=sorted({targets[i] for i in valid_indices})
        assert len(valid_indices)==81
        assert all(t in rows and not block_start<=t<block_end for t in valid_targets)
        clip_domains.append(dict(region=region,instruction=instruction,low_page=low_page,
            high_page=low_page+256,original_physical_page_bytes_sha256=sha256(pages).hexdigest(),
            valid_region_nibbles=list(codes),valid_pair_count=81,valid_indices=valid_indices,
            conditional_targets=valid_targets,actual_pre_swap_pair_reachability_not_claimed=True,
            valid_encoded_outcodes_and_original_table_bytes_required=True,
            original_all_256_indices_secondary_block_candidates=[dict(index=i,target=t)
                for i,t in enumerate(targets) if block_start<=t<block_end],
            original_all_256_indices_non_instruction_targets=[dict(index=i,target=t)
                for i,t in enumerate(targets) if t not in rows],
            table_runtime_writers_and_arbitrary_outcodes_exhausted=False))
    neighbor_register_sites=[dict(region=r['region'],instruction=r['pc'],operation=r['operation'])
        for r in instructions if r['region'] in ('Map','Help','D3D')
        and r['operation'] in ('JP (HL)','JP (IX)','JP (IY)')]
    assert {(s['region'],s['instruction']) for s in neighbor_register_sites}=={
        ('Map',0xD4DC),*(('D3D',pc) for pc in (0xD269,0xDBC3,0xDBCE,0xDBD8,0xE1E1,0xEB07,0xEC26))}
    # Проверка подготовленного продолжения преобразователя, IY не является обычным RET-адресом.
    d3d_code=next({r['address']:r for r in g['instructions']} for g in flow if g['name']=='D3D')
    transform_callers=[(r['region'],r['pc']) for r in instructions if re.fullmatch(
        r'(?:CALL|JP|JR)(?: (?:NZ|Z|NC|C|PO|PE|P|M),| )#EB7E',r['operation'])]
    assert transform_callers==[('D3D',0xED0E)]
    for pc,raw in {0xED0A:'fd2111ed',0xED0E:'c37eeb',0xED11:'eaaeec',0xEC26:'fde9'}.items():
        assert d3d_code[pc]['hex']==raw
    transform_rows=[r for pc,r in d3d_code.items() if 0xEB10<=pc<0xEC27]
    assert [(r['address'],r['operation']) for r in transform_rows if 'IY' in r['operation']]==[
        (0xEC26,'JP (IY)')]
    stores=[(r['address'],r['operation']) for r in transform_rows if re.match(r'LD \(',r['operation'])]
    assert stores==[(0xEB10,'LD (#EB7C),DE'),(0xEBB1,'LD (#DAF6),HL'),
        (0xEBEA,'LD (#DA38),HL'),(0xEC23,'LD (#DA16),HL')]
    assert not any(r['operation'].startswith(('PUSH ','CALL ','RST ','RET','EX (SP)','LDI','LDD'))
        for r in transform_rows)
    for row in transform_rows:
        target=re.fullmatch(r'(?:JP|JR)(?: (?:NZ|Z|NC|C|PO|PE|P|M),| )#([0-9A-F]{4})',row['operation'])
        if target and row['address']!=0xEB7B:
            assert 0xEB10<=int(target[1],16)<0xEC27
    multiplier_continuations=branch['D3D_multiplier_prepared_continuation_sites']
    assert len(multiplier_continuations)==9
    assert all(0xEB10<=r['destination']<0xEC27 for r in multiplier_continuations)
    transform_domain=dict(region='D3D',instruction=0xEC26,entry=0xEB7E,
        prepared_caller=0xED0E,IY_constant_load=0xED0A,conditional_target=0xED11,
        target_instruction='JP PE,#ECAE',IY_mention_sites=[0xEC26],
        original_transform_and_multiplier_instructions_checked=len(transform_rows),
        multiplier_prepared_continuation_count=9,
        original_prepared_entry_bank4_and_no_interrupts_required=True,
        arbitrary_input_IY_and_mid_entry_sources_exhausted=False)
    # Проверка сохранения HL-продолжения проектора при обоих исходах всех условных ветвей.
    vertex_callers=[(r['region'],r['pc']) for r in instructions if re.fullmatch(
        r'(?:CALL|JP|JR)(?: (?:NZ|Z|NC|C|PO|PE|P|M),| )#DA14',r['operation'])]
    expected_vertex_callers=(0xD98A,0xD9A0,0xD9AA,0xD9B7,0xD9C4,0xD9D1,0xD9DE,0xD9EB,0xD9F8,0xDA05)
    assert set(vertex_callers)=={('D3D',pc) for pc in expected_vertex_callers}
    vertex_preparations=[]
    for pc in expected_vertex_callers:
        raw=bytes.fromhex(d3d_code[pc-3]['hex'])
        assert len(raw)==3 and raw[0]==0x21
        target=int.from_bytes(raw[1:],'little')
        assert target in d3d_code and not block_start<=target<block_end
        vertex_preparations.append(dict(JP_site=pc,HL_load=pc-3,destination=target))
    vertex_targets=sorted({r['destination'] for r in vertex_preparations})
    assert len(vertex_targets)==9
    vertex_rows={pc:r for pc,r in d3d_code.items() if 0xDA14<=pc<0xDBD9}
    scale_JRs=(0xDA1F,0xDA3A,0xDAF8)
    assert all(vertex_rows[pc]['hex']=='18fe' for pc in scale_JRs)
    pending=[(0xDA14,0)]
    seen=set()
    vertex_exits=set()
    original_HL_active_operations=set()
    while pending:
        pc,active=pending.pop()
        if (pc,active) in seen:
            continue
        seen.add((pc,active))
        assert pc in vertex_rows
        row=vertex_rows[pc]
        operation=row['operation']
        following=pc+len(bytes.fromhex(row['hex']))
        if active==0:
            original_HL_active_operations.add(operation)
            assert operation in ('EXX','LD A,E','LD A,D','JP (HL)'),(pc,operation)
        if operation=='JP (HL)':
            assert active==0
            vertex_exits.add(pc)
            continue
        if operation=='EXX':
            pending.append((following,1-active))
        elif pc in scale_JRs:
            # Расчёт всех настроенных смещений 6-b, исходное FE рабочим режимом не считается.
            assert active==1
            pending.extend((following+6-b,active) for b in range(1,7))
        elif transfer:=re.fullmatch(r'(JP|JR)(?: (NZ|Z|NC|C|PO|PE|P|M),| )#([0-9A-F]{4})',operation):
            pending.append((int(transfer[3],16),active))
            if transfer[2] is not None:
                pending.append((following,active))
        else:
            assert not operation.startswith(('CALL ','RST ','RET','DJNZ ','HALT','JP ('))
            pending.append((following,active))
    assert vertex_exits=={0xDBC3,0xDBCE,0xDBD8}
    assert {pc for pc,_ in seen}==set(vertex_rows)
    vertex_domain=dict(region='D3D',entry=0xDA14,indirect_exits=sorted(vertex_exits),
        prepared_callers=vertex_preparations,conditional_targets=vertex_targets,
        instruction_register_bank_states_checked=len(seen),original_instructions_checked=len(vertex_rows),
        active_original_register_bank_operations=sorted(original_HL_active_operations),
        both_conditional_branches_followed=True,configured_scale_values=[1,2,3,4,5,6],
        preserved_original_HL_on_all_checked_paths=True,
        original_code_valid_work_SP_no_interrupts_and_prepared_callers_required=True,
        arbitrary_input_HL_and_mid_entry_sources_exhausted=False)
    # Проверка вычисляемого входа развёрнутой полосы, а не предположение о готовом HL.
    for pc,raw in {0xD259:'dd7c',0xD25B:'fd94',0xD25D:'300b',0xD25F:'87',0xD260:'5f',
        0xD261:'0a',0xD262:'a6',0xD263:'2c',0xD264:'b6',0xD265:'02',0xD266:'0c',
        0xD267:'eb',0xD268:'08',0xD269:'e9'}.items():
        assert d3d_code[pc]['hex']==raw
    byte_only_targets=set()
    carrying_pairs=0
    for left in range(256):
        for right in range(left+1,256):
            displacement=(2*((left-right)&255))&255
            byte_only_targets.add(0xD100+displacement)
            carrying_pairs+=1
    assert carrying_pairs==32640 and byte_only_targets==set(range(0xD100,0xD200,2))
    span_cases=[dict(right_minus_left=n,target=0xD100+((-2*n)&255)) for n in range(1,33)]
    span_targets=sorted({r['target'] for r in span_cases})
    assert span_targets==list(range(0xD1C0,0xD200,2))
    assert all(t in d3d_code and not block_start<=t<block_end for t in span_targets)
    for pc in range(0xD1C0,0xD1FE,2):
        assert d3d_code[pc]['hex']=='02' and d3d_code[pc+1]['hex']=='0c'
    assert d3d_code[0xD1FE]['hex']=='08'
    assert not any(block_start<=t<block_end for t in byte_only_targets)
    span_domain=dict(region='D3D',instruction=0xD269,
        required_D_at_SUB=0xD1,Carry_condition='IXH < IYH',
        all_unsigned_byte_pairs_reaching_jump=carrying_pairs,byte_only_targets=sorted(byte_only_targets),
        byte_only_targets_without_original_instruction=[t for t in sorted(byte_only_targets) if t not in d3d_code],
        bounded_span_cases=span_cases,conditional_targets=span_targets,
        bound_right_minus_left_inclusive=[1,32],actual_attainment_of_all_32_cases_proved=False,
        D1_valid_span_and_non_aliasing_bitmap_store_required=True,
        complete_geometric_source_and_all_table_writers_exhausted=False)
    bounded_clip_sites={(s['region'],s['instruction']) for s in clip_domains}|{
        ('D3D',0xEC26),('D3D',0xD269),*(('D3D',pc) for pc in vertex_exits)}

    result = dict(passed=True, source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  original_disk_sha256=manifest['sha256'], disk_bytes_checked=len(disk),
                  control_flow_sha256=sha256(flow_bytes).hexdigest(),
                  registered_instructions_checked=len(instructions), physical_word_candidates=physical,
                  registered_direct_transfers=direct, ordinary_call_return_candidates=returns,
                  external_registered_direct_transfers=external, station_preceding_instructions=predecessors,
                  whole_block_registered_direct_transfers=block_direct,
                  whole_block_numeric_transfers_in_other_contexts=numeric_other_contexts,
                  whole_block_external_registered_direct_transfer_count=0,
                  modified_branch_domain_report_sha256=sha256(branch_bytes).hexdigest(),
                  modified_branch_domain_report_reexecuted_here=False,
                  conditional_patched_branch_targets_inside_block=patched_block_targets,
                  relative_JR_any_byte_offset_intersections=relative_block_targets,
                  hardware_context_returns_not_bounded_by_this_check=skipped_context_returns,
                  dynamic_transfer_preparation_outside_block_found_in_checked_domains=False,
                  Station_register_indirect_sites=register_sites,
                  Station_register_indirect_conditional_domains=register_domains,
                  Station_register_indirect_all_runtime_sources_exhausted=False,
                  pointer_direction_source_map_sha256=sha256(source_map_bytes).hexdigest(),
                  pointer_direction_offsets_for_64_input_codes=pointer_offsets,
                  fill_row_JP_domains_for_256_raw_widths=fill_domains,
                  LANG_register_indirect_sites=lang_register_sites,
                  LANG_field_dispatch_site=0xC7E2,LANG_field_dispatch_preparations=lang_dispatches,
                  LANG_field_dispatch_input_cases=768,LANG_field_dispatch_matches=successes,
                  LANG_field_dispatch_misses_to_SkipLine=misses,
                  LANG_field_dispatch_original_tables_and_valid_dispatch_entry_required=True,
                  LANG_field_dispatch_transfers_into_secondary_block=0,
                  LANG_expression_register_sites_not_bounded_here=[pc for pc in lang_register_sites if pc!=0xC7E2],
                  LANG_expression_model_evidence=model_evidence,
                  LANG_expression_profile_domains=profile_domains,
                  LANG_expression_register_sites_without_profile_evidence=[],
                  LANG_expression_frame_and_table_runtime_writers_exhausted=False,
                  Map_and_D3D_clip_register_conditional_domains=clip_domains,
                  Map_Help_D3D_register_indirect_sites=neighbor_register_sites,
                  D3D_transform_prepared_IY_continuation=transform_domain,
                  D3D_vertex_prepared_HL_continuations=vertex_domain,
                  D3D_span_prepared_dispatch_domain=span_domain,
                  Map_Help_D3D_register_sites_not_bounded_here=[s for s in neighbor_register_sites
                      if (s['region'],s['instruction']) not in bounded_clip_sites],
                  select_entry_preceded_by_unconditional_RET=True,
                  interface_callbacks=callbacks, callback_targets_found=0,
                  physical_search_includes_service_free_deleted_and_sector_tail_bytes=True,
                  zero_literal_matches_does_not_prove_unreachable=True,
                  computed_callbacks_excluded=False, fallthrough_entries_excluded=False,
                  generated_transfers_excluded=False, alternative_bank_meanings_preserved=True,
                  source_map_changed=False, assembly_executed=False, native_execution=False)
    (reports / 'SecondaryListReferencesInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Весь TRD, зарегистрированные инструкции и 92 callback второго списка проверены.')


if __name__ == '__main__':
    main()
