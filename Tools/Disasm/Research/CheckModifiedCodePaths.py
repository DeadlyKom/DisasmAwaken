"""Связи реестра самомодификации с существующими файлами и физическими диапазонами."""
from pathlib import Path
from hashlib import sha256
import json,re
from CheckIntro import ROOT


UPPER_CODE_BANKS={('Station',4):0,('Map',7):1,('Action',17):0,('D3D',6):4,
                  ('Music',10):3,('Controls',22):1,('Controls',23):1,('Text',5):6,
                  ('Voxel',20):3,('Voxel',21):3,('Help',8):7,('ThreeD',19):0}
FIXED_TO_UPPER_BANK0_WRITERS={
    'Action':frozenset((0x605F,0x60BB,0x6379,0x6E82,0x6E95,0x6EA8,
        0x6EED,0x6EFA,0x6F07,0x7060,0x7243,0x729B,0x72AE,0x72B4,
        0x72CB,0x72EA,0x7411,0x744B,0x749F,0x7568,0x759C,0x75D7,
        0x760E,0x7632,0xA89F,0xA8FA,0xA939,0xAC4F,0xAC52,
        0xAD24,0xAD27,0xAD32,0xAD35,0xAD40,0xAD43)),
    'Station':frozenset((0x9DF8,0xBF51,0xBF56,0xBF67,0xBF6A,0xBF83)),
}
# Выбранный банк задан договором существующего входа, новые области памяти не вводятся.
BANKED_STORE_CONTEXTS={
    ('Station',0xA1D6,0xC6E3):(2,0,'ScrollWindowRows, банк 0 на входе до первого переключения'),
    ('Action',0x6D18,0xE5B0):(5,0,'ApplyObjectOffsetVector, банк 0 и отсутствие OUT у вычислителей'),
    ('Action',0x6D26,0xE5CF):(5,0,'ApplyObjectOffsetVector, банк 0 и отсутствие OUT у вычислителей'),
    ('Action',0x6D32,0xE5EA):(5,0,'ApplyObjectOffsetVector, банк 0 и отсутствие OUT у вычислителей'),
    ('Action',0xA885,0xE310):(2,0,'UpdateFrame после выбора 10 и возврата рисователя в банк 0'),
    ('Action',0xAF7A,0xD9B6):(2,0,'ComputePatchedVector, банк 0 по входному договору'),
    ('Action',0xAFB3,0xD7C4):(2,0,'ComputePatchedVector, банк 0 по входному договору'),
    ('Action',0xAFEC,0xD7A2):(2,0,'ComputePatchedVector, банк 0 по входному договору'),
    ('Action',0xEA60,0x6D39):(0,5,'AllocateLargeEffect банка 0, цель в фиксированном банке 5'),
    ('Action',0xEA6C,0x6D3D):(0,5,'AllocateLargeEffect банка 0, цель в фиксированном банке 5'),
}


def same_upper_module_bank(item):
    """Контекст исходного загруженного модуля, не доказательство произвольного игрового входа."""
    bank=UPPER_CODE_BANKS.get((item['region'],item['writer_slot']))
    target_bank=UPPER_CODE_BANKS.get((item.get('target_region',item['region']),item['target_slot']))
    if bank is not None and bank==target_bank and (
            0xC000<=item['writer']<0x10000 and 0xC000<=item['target']
            and item['target']+item['size']<=0x10000):
        return bank
    return None


def audit_document(records,text):
    """Соответствие строк документа текущему реестру, поясняющие разделы не перезаписываются."""
    pattern=r'\| (\w+) \| #([0-9A-F]{4}) \| #([0-9A-F]{4}) \| `([^`]+)` \| \[([^]]+)\]\(\.\./([^)]+)\) \|'
    actual=[]
    for line in text.splitlines():
        match=re.fullmatch(pattern,line)
        if match:
            actual.append((match[1],int(match[2],16),int(match[3],16),match[4],match[5],match[6]))
    expected=[(item['region'],item['writer'],item['target'],item['target_operation'],
               Path(item['path']).name,item['path']) for item in records]
    return dict(passed=actual==expected,document_rows=len(actual),registry_records=len(expected),
                order_operations_link_labels_and_writer_paths_checked=True)


def direct_write_candidates(records,flow):
    """Кандидаты совпадения CPU-адресов, верхнее окно требует отдельной банковой квалификации."""
    known={(item['region'],item['writer'],item['target']) for item in records}
    from ActionBank4Writes import records as bank4_records
    bank4=bank4_records(flow)
    proved_data={(item['region'],item['writer'],item['target']):item for item in bank4}
    stored=json.loads((ROOT/'Tools/Disasm/Reports/ActionBank4DataWrites.json').read_bytes())
    assert stored==bank4
    missing=[];fixed_checked=0;upper_checked={};data_overlaps=[];qualified_checked=0
    for region in flow:
        occupied={address:instruction for instruction in region['instructions']
                  for address in range(instruction['address'],instruction['address']+len(bytes.fromhex(instruction['hex'])))}
        for instruction in region['instructions']:
            match=re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)',instruction['operation'])
            if not match:continue
            target=int(match[1],16)
            if target not in occupied:continue
            key=(region['name'],instruction['address'],target)
            if key in proved_data:
                data_overlaps.append(proved_data[key])
                continue
            size=1 if match[2]=='A' else 2
            fixed=0x4000<=instruction['address']<0xC000 and 0x4000<=target and target+size<=0xC000
            if fixed:fixed_checked+=1
            destination=occupied[target]
            item=dict(region=region['name'],writer=instruction['address'],target=target,size=size,
                writer_slot=instruction['slot'],writer_offset=instruction['offset'],
                target_slot=destination['slot'],target_offset=destination['offset']+target-destination['address'],
                target_instruction=destination['address'],target_operation=destination['operation'],
                fixed_window_pair=fixed,bank_context_qualification_required=not fixed)
            if same_upper_module_bank(item) is not None:
                upper_checked[region['name']]=upper_checked.get(region['name'],0)+1
            if key in BANKED_STORE_CONTEXTS:qualified_checked+=1
            if (region['name'],instruction['address'],target) in known:continue
            missing.append(item)
    return dict(fixed_window_pairs_checked=fixed_checked,missing_candidates=missing,
                qualified_banked_store_pairs_checked=qualified_checked,
                excluded_bank4_resource_overlaps=data_overlaps,
                same_upper_module_pairs_checked=upper_checked,
                starting_address_overlap_only=True,
                upper_window_numeric_overlap_is_not_runtime_write_proof=True)


def action_boot_fixed_writes(flow):
    """Записи перенесённого загрузчика в фиксированные операнды уже загруженного ACTION."""
    from InspectRenderHeaderAbsoluteAccesses import absolute_operand

    action=next(region['instructions'] for region in flow if region['name']=='Action')
    boot=next(region['instructions'] for region in flow if region['name']=='ActionBoot')
    occupied={
        address for item in action
        # По этим адресам исполняется оригинальный ACTION, загруженный от #6000.
        if 0x8000<=item['address']<0xC000 and item['offset']==item['address']-0x6000
        for address in range(item['address'],item['address']+len(bytes.fromhex(item['hex'])))
    }
    pairs=set()
    for instruction in boot:
        operand=absolute_operand(bytes.fromhex(instruction['hex']))
        if operand is None or operand[0]!='write':continue
        _, target, size=operand
        if occupied.intersection(range(target,target+size)):
            pairs.add((instruction['address'],target,size))
    return pairs


def audit(records,source_map):
    errors=[];physical=0;path_only=0
    reports=ROOT/'Tools/Disasm/Reports'
    functions=json.loads((reports/'Functions.json').read_bytes())
    flow=json.loads((reports/'ControlFlow.json').read_bytes())
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entries={entry['slot']:entry for entry in manifest['entries']}
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    instructions={}
    for region in flow:
        for instruction in region['instructions']:
            instructions.setdefault((region['name'],instruction['address']),[]).append(instruction)
    # Подготовка рамки не меняет страницу, её зарегистрированные вызовы исполняются из банка 0 станции.
    raster_calls=[]
    for region in flow:
        for instruction in region['instructions']:
            if re.fullmatch(r'(?:CALL|JP) (?:(?:[A-Z]+),)?#BF4E',instruction['operation']):
                raster_calls.append((region['name'],instruction['address']))
    if set(raster_calls)!={('Station',0xC0A4),('Station',0xC3AB),('Station',0xC439)}:
        errors.append(dict(kind='frame_raster_bank0_callers_changed',actual=raster_calls))
    raster=next(function for function in functions if function['path']=='Source/Station/PrepareFrameRaster.asm')
    raster_body=[instruction for region in flow if region['name']=='Station' for instruction in region['instructions']
                 if instruction['slot']==raster['slot'] and raster['offset']<=instruction['offset']<raster['end_offset']]
    if any(instruction['operation'].startswith(('CALL ','OUT ','OUTI','OTIR','OTDR')) for instruction in raster_body):
        errors.append(dict(kind='frame_raster_paging_preservation_requires_review'))
    activation=[instructions[('Action',address)][0]['operation'] for address in (0xAC44,0xAC46,0xAC49)]
    if activation!=['LD A,#10','CALL #AB1B','CALL #AC5D']:
        errors.append(dict(kind='parameter_activation_bank0_selection_changed',actual=activation))
    direct=direct_write_candidates(records,flow)
    boot_pairs=action_boot_fixed_writes(flow)
    # InitializeFlight вызывает InitializeRandomStates после переноса ядра ниже #8000.
    # Проверенные записи исполняются при входе в игру, прочие совпадения требуют своей квалификации.
    expected_boot_pairs={(0x434C,0xAA9A,1),(0x4351,0xA8BC,1)}
    if boot_pairs!=expected_boot_pairs:
        errors.append(dict(kind='action_boot_fixed_write_candidates_changed',actual=sorted(boot_pairs)))
    registered_boot_pairs={(item['writer'],item['target'],item['size']) for item in records
                           if item['region']=='ActionBoot' and item.get('target_region')=='Action'
                           and 0x8000<=item['target']<0xC000}
    for writer,target,size in sorted(expected_boot_pairs-registered_boot_pairs):
        errors.append(dict(kind='unregistered_action_boot_fixed_code_writer',
                           region='ActionBoot',writer=writer,target=target,size=size))
    for writer,target,size in sorted(registered_boot_pairs-expected_boot_pairs):
        errors.append(dict(kind='unexpected_action_boot_fixed_code_writer',
                           region='ActionBoot',writer=writer,target=target,size=size))
    # Проверка исходных байтов участка, выбирающего банк 4 для изменения заголовков OBJECT3D.
    bank4_qualification=0
    for region in flow:
        if region['name']!='Action':continue
        for instruction in region['instructions']:
            if not 0xA981<=instruction['address']<0xAA8A:continue
            raw=bytes.fromhex(instruction['hex']);entry=entries[instruction['slot']]
            start=entry['offset']+instruction['offset']
            if disk[start:start+len(raw)]!=raw:
                errors.append(dict(region='Action',writer=instruction['address'],kind='bank4_qualification_bytes_differ'))
            bank4_qualification+=1
    for item in direct['missing_candidates']:
        if item['fixed_window_pair']:
            errors.append(dict(region=item['region'],writer=item['writer'],target=item['target'],
                               kind='unregistered_fixed_window_code_writer'))
        # Music описывает оригинальный MUZ1 в банке 3, оба адреса принадлежат этому модулю.
        if item['region']=='Music' and item['writer_slot']==item['target_slot']==10:
            errors.append(dict(region='Music',writer=item['writer'],target=item['target'],
                               kind='unregistered_music_bank3_code_writer'))
        if same_upper_module_bank(item) is not None:
            errors.append(dict(region=item['region'],writer=item['writer'],target=item['target'],
                               kind='unregistered_same_upper_module_code_writer'))
        if (item['region'],item['writer'],item['target']) in BANKED_STORE_CONTEXTS:
            errors.append(dict(region=item['region'],writer=item['writer'],target=item['target'],
                               kind='unregistered_qualified_banked_code_writer'))
    # Проверка полноты регистрации прямых записей в операнд рисователя прокрутки.
    scroll_writers={instruction['address'] for region in flow if region['name']=='Station'
                    for instruction in region['instructions'] if instruction['operation']=='LD (#A265),HL'}
    scroll_registered={item['writer'] for item in records if item['region']=='Station'
                       and item.get('target_region',item['region'])=='Station'
                       and item['target']==0xA265 and item['size']==2}
    for writer in sorted(scroll_writers-scroll_registered):
        errors.append(dict(region='Station',writer=writer,kind='unregistered_scroll_render_call_writer',target=0xA265))
    for writer in sorted(scroll_registered-scroll_writers):
        errors.append(dict(region='Station',writer=writer,kind='unexpected_scroll_render_call_writer',target=0xA265))
    writer_instructions=set()
    for item in records:
        # Банки фиксированных окон карты Spectrum 128 не зависят от текущего верхнего окна.
        for side in ('writer','target'):
            address=item[side]
            if 0x4000<=address<0xC000:
                expected_bank=5 if address<0x8000 else 2
                if item.get(side+'_bank')!=expected_bank:
                    errors.append(dict(region=item['region'],writer=item['writer'],field=side+'_bank',
                                       kind='wrong_or_missing_fixed_window_bank',expected=expected_bank))
        # Вход в исходный верхний модуль задаёт банк писателя, LD пишет в то же отображённое окно.
        if item['writer']>=0xC000:
            bank=UPPER_CODE_BANKS.get((item['region'],item['writer_slot']))
            if bank is None or item.get('writer_bank')!=bank:
                errors.append(dict(region=item['region'],writer=item['writer'],kind='wrong_or_missing_upper_writer_bank',expected=bank))
            if item['target']>=0xC000 and item.get('target_bank')!=bank:
                errors.append(dict(region=item['region'],writer=item['writer'],kind='wrong_or_missing_same_window_target_bank',expected=bank))
        if item['writer'] in FIXED_TO_UPPER_BANK0_WRITERS.get(item['region'],()):
            expected_slot=17 if item['region']=='Action' else 4
            if not (0x4000<=item['writer']<0xC000 and item['target']>=0xC000
                    and item['target_slot']==expected_slot and item.get('target_bank')==0):
                errors.append(dict(region=item['region'],writer=item['writer'],kind='wrong_bank0_target_context'))
        qualified=BANKED_STORE_CONTEXTS.get((item['region'],item['writer'],item['target']))
        if qualified and (item.get('writer_bank'),item.get('target_bank'))!=qualified[:2]:
            errors.append(dict(region=item['region'],writer=item['writer'],kind='wrong_qualified_banked_store_context'))
        for key in ('path','target_path'):
            if key not in item:continue
            path=ROOT/item[key]
            if not path.resolve().is_relative_to(ROOT.resolve()) or not path.is_file():
                errors.append(dict(region=item['region'],writer=item['writer'],kind='missing_or_outside_path',field=key,path=item[key]))
        # Проверка принадлежности писателя текущей процедуре и его исходных дисковых байтов.
        writers=instructions.get((item['region'],item['writer']),[])
        owners=[function for function in functions if function['region']==item['region']
                and function['address']<=item['writer']<function['address']+function['end_offset']-function['offset']]
        if len(owners)!=1 or owners[0]['path']!=item['path']:
            errors.append(dict(region=item['region'],writer=item['writer'],kind='wrong_writer_source',
                path=item['path'],expected=[function['path'] for function in owners]))
        if len(writers)!=1:
            errors.append(dict(region=item['region'],writer=item['writer'],kind='ambiguous_writer_instruction',matches=len(writers)))
        else:
            instruction=writers[0];entry=entries[instruction['slot']]
            if item.get('writer_slot')!=instruction['slot'] or item.get('writer_offset')!=instruction['offset']:
                errors.append(dict(region=item['region'],writer=item['writer'],kind='wrong_or_missing_writer_physical_context'))
            raw=bytes.fromhex(instruction['hex']);offset=instruction['offset']
            start=entry['offset']+offset
            if not (0<=offset and offset+len(raw)<=entry['allocated_length'] and disk[start:start+len(raw)]==raw):
                errors.append(dict(region=item['region'],writer=item['writer'],kind='writer_bytes_differ_from_original'))
            writer_instructions.add((item['region'],item['writer']))
        if 'target_path' not in item:continue
        if not all(key in item for key in ('target_slot','target_offset')):
            path_only+=1
            continue
        physical+=1
        matches=[row for row in source_map if row['slot']==item['target_slot']
                 and row['offset']<=item['target_offset']
                 and item['target_offset']+item['size']<=row['offset']+row['length']]
        if len(matches)!=1 or matches[0]['path']!=item['target_path']:
            errors.append(dict(region=item['region'],writer=item['writer'],kind='wrong_target_range',
                path=item['target_path'],expected=[row['path'] for row in matches]))
        # Проверка исходной инструкции цели и вычисления её физического смещения.
        targets=[row for row in instructions.get((item.get('target_region',item['region']),item['target_instruction']),[])
                 if row['slot']==item['target_slot']]
        if len(targets)!=1:
            errors.append(dict(region=item['region'],writer=item['writer'],kind='ambiguous_target_instruction',matches=len(targets)))
        else:
            target=targets[0];raw=bytes.fromhex(target['hex']);entry=entries[target['slot']]
            start=entry['offset']+target['offset']
            if disk[start:start+len(raw)]!=raw or target['operation']!=item['target_operation']:
                errors.append(dict(region=item['region'],writer=item['writer'],kind='target_instruction_differs_from_original'))
            if target['offset']+item['target']-target['address']!=item['target_offset']:
                errors.append(dict(region=item['region'],writer=item['writer'],kind='wrong_target_physical_offset'))
            if item['target']+item['size']>target['address']+len(raw) and not item.get('target_instruction_spans'):
                errors.append(dict(region=item['region'],writer=item['writer'],kind='missing_target_instruction_spans'))
        # Проверка всех инструкций, затрагиваемых записью через границу команд.
        spans=item.get('target_instruction_spans',[])
        if spans:
            covered=set()
            for span in spans:
                rows=[row for row in instructions.get((item.get('target_region',item['region']),span['address']),[])
                      if row['slot']==item['target_slot']]
                if len(rows)!=1 or any(rows[0][key]!=span[key] for key in ('address','offset','hex','operation')):
                    errors.append(dict(region=item['region'],writer=item['writer'],kind='wrong_target_instruction_span'))
                    continue
                covered.update(range(span['address'],span['address']+len(bytes.fromhex(span['hex']))))
            if not set(range(item['target'],item['target']+item['size']))<=covered:
                errors.append(dict(region=item['region'],writer=item['writer'],kind='incomplete_target_instruction_spans'))
    return dict(passed=not errors,records_checked=len(records),
                action_boot_fixed_writes_checked=len(boot_pairs),
                action_boot_fixed_writes_registered=len(registered_boot_pairs),
                direct_fixed_window_pairs_checked=direct['fixed_window_pairs_checked'],
                missing_fixed_window_code_writers=sum(item['fixed_window_pair'] for item in direct['missing_candidates']),
                missing_music_bank3_code_writers=sum(item['region']=='Music' and item['writer_slot']==item['target_slot']==10
                                                     for item in direct['missing_candidates']),
                music_bank3_entry_contract_required=True,
                same_upper_module_pairs_checked=direct['same_upper_module_pairs_checked'],
                missing_same_upper_module_code_writers=sum(same_upper_module_bank(item) is not None
                                                          for item in direct['missing_candidates']),
                remaining_banked_numeric_overlap_candidates=len(direct['missing_candidates']),
                qualified_banked_store_pairs_checked=direct['qualified_banked_store_pairs_checked'],
                excluded_bank4_resource_overlaps=len(direct['excluded_bank4_resource_overlaps']),
                bank4_qualification_instructions_physically_checked=bank4_qualification,
                scroll_render_call_writers_checked=len(scroll_writers),
                scroll_render_call_registered_writers=len(scroll_registered),
                writer_source_ranges_checked=len(records),unique_writer_instructions_checked=len(writer_instructions),
                physical_target_ranges_checked=physical,target_paths_without_physical_context=path_only,
                all_records_have_physical_target_context=physical==len(records) and path_only==0,
                all_records_have_physical_writer_context=all('writer_slot' in item and 'writer_offset' in item for item in records),
                fixed_writer_banks_checked=sum(0x4000<=item['writer']<0xC000 for item in records),
                fixed_target_banks_checked=sum(0x4000<=item['target']<0xC000 for item in records),
                writer_bank_annotations_missing=sum(item.get('writer_bank') is None for item in records),
                target_bank_annotations_missing=sum(item.get('target_bank') is None for item in records),
                all_records_have_bank_annotations=all(item.get('writer_bank') is not None and item.get('target_bank') is not None for item in records),
                fixed_to_upper_bank0_entry_contracts_required=True,
                frame_raster_direct_bank0_callers=len(raster_calls),
                multi_instruction_target_records=sum('target_instruction_spans' in item for item in records),errors=errors,
                assembly_executed=False,native_execution=False)


def main():
    reports=ROOT/'Tools/Disasm/Reports'
    records=json.loads((reports/'ModifiedCode.json').read_text('utf-8'))
    source_map=json.loads((reports/'SourceMap.json').read_text('utf-8'))
    result=audit(records,source_map)
    # Проверка чувствительности к ошибочному, но существующему пути внутри проекта, только в памяти.
    index=next(i for i,item in enumerate(records) if 'target_path' in item and 'target_offset' in item and 'target_slot' in item)
    probe=[dict(item) for item in records]
    probe[index]['target_path']='Source/Basic/ReadIntroSectors.asm'
    rejected=audit(probe,source_map)
    assert not rejected['passed'] and any(error['kind']=='wrong_target_range' for error in rejected['errors'])
    result['existing_but_wrong_target_path_probe_rejected']=True
    # Проверка чувствительности к существующему, но неверному файлу писателя, только в памяти.
    writer_probe=[dict(item) for item in records]
    writer_probe[index]['path']='Source/Basic/ReadIntroSectors.asm'
    rejected_writer=audit(writer_probe,source_map)
    assert not rejected_writer['passed'] and any(error['kind']=='wrong_writer_source' for error in rejected_writer['errors'])
    result['existing_but_wrong_writer_path_probe_rejected']=True
    offset_probe=[dict(item) for item in records]
    offset_probe[index]['writer_offset']+=1
    rejected_offset=audit(offset_probe,source_map)
    assert not rejected_offset['passed'] and any(error['kind']=='wrong_or_missing_writer_physical_context'
                                               for error in rejected_offset['errors'])
    result['wrong_writer_physical_offset_probe_rejected']=True
    spans_index=next(i for i,item in enumerate(records) if 'target_instruction_spans' in item)
    spans_probe=[dict(item) for item in records]
    del spans_probe[spans_index]['target_instruction_spans']
    rejected_spans=audit(spans_probe,source_map)
    assert not rejected_spans['passed'] and any(error['kind']=='missing_target_instruction_spans'
                                              for error in rejected_spans['errors'])
    result['missing_multi_instruction_target_probe_rejected']=True
    # Подмена известного банка фиксированной цели обнаруживается независимо от существования файла.
    bank_index=next(i for i,item in enumerate(records) if 0x4000<=item['target']<0xC000)
    bank_probe=[dict(item) for item in records]
    bank_probe[bank_index]['target_bank']=4
    rejected_bank=audit(bank_probe,source_map)
    assert not rejected_bank['passed'] and any(error['kind']=='wrong_or_missing_fixed_window_bank'
                                             for error in rejected_bank['errors'])
    result['wrong_fixed_window_bank_probe_rejected']=True
    upper_bank_index=next(i for i,item in enumerate(records) if item['region']=='Text' and item['writer']>=0xC000)
    upper_bank_probe=[dict(item) for item in records]
    upper_bank_probe[upper_bank_index]['writer_bank']=0
    rejected_upper_bank=audit(upper_bank_probe,source_map)
    assert not rejected_upper_bank['passed'] and any(error['kind']=='wrong_or_missing_upper_writer_bank'
                                                    for error in rejected_upper_bank['errors'])
    result['wrong_upper_module_writer_bank_probe_rejected']=True
    target_bank_index=next(i for i,item in enumerate(records) if item['region']=='Action' and item['writer']==0x6E82)
    target_bank_probe=[dict(item) for item in records]
    target_bank_probe[target_bank_index]['target_bank']=1
    rejected_target_bank=audit(target_bank_probe,source_map)
    assert not rejected_target_bank['passed'] and any(error['kind']=='wrong_bank0_target_context'
                                                    for error in rejected_target_bank['errors'])
    result['wrong_fixed_to_upper_target_bank_probe_rejected']=True
    qualified_bank_index=next(i for i,item in enumerate(records) if item['region']=='Action' and item['writer']==0x6D18)
    qualified_bank_probe=[dict(item) for item in records]
    qualified_bank_probe[qualified_bank_index]['target_bank']=1
    rejected_qualified_bank=audit(qualified_bank_probe,source_map)
    assert not rejected_qualified_bank['passed'] and any(error['kind']=='wrong_qualified_banked_store_context'
                                                        for error in rejected_qualified_bank['errors'])
    result['wrong_qualified_banked_store_context_probe_rejected']=True
    # Проверка чувствительности к пропуску реального писателя, только на копии реестра в памяти.
    missing_probe=[item for item in records if not (item['region']=='Station'
                   and item['writer']==0x6927 and item['target']==0xA265)]
    rejected_missing=audit(missing_probe,source_map)
    assert not rejected_missing['passed'] and any(error['kind']=='unregistered_scroll_render_call_writer'
                                                  for error in rejected_missing['errors'])
    result['missing_scroll_render_call_writer_probe_rejected']=True
    assert any(error['kind']=='unregistered_fixed_window_code_writer' for error in rejected_missing['errors'])
    result['missing_fixed_window_writer_probe_rejected']=True
    boot_probe=[item for item in records if not (item['region']=='ActionBoot'
                and item['writer']==0x434C and item['target']==0xAA9A)]
    rejected_boot=audit(boot_probe,source_map)
    assert not rejected_boot['passed'] and any(error['kind']=='unregistered_action_boot_fixed_code_writer'
                                              for error in rejected_boot['errors'])
    result['missing_action_boot_fixed_writer_probe_rejected']=True
    # Проверка чувствительности к пропуску писателя музыкального банка, без изменения реестра на диске.
    music_probe=[item for item in records if not (item['region']=='Music'
                 and item['writer']==0xDE4E and item['target']==0xE0BB)]
    rejected_music=audit(music_probe,source_map)
    assert not rejected_music['passed'] and any(error['kind']=='unregistered_music_bank3_code_writer'
                                               for error in rejected_music['errors'])
    result['missing_music_bank3_writer_probe_rejected']=True
    upper_probe=[item for item in records if not (item['region']=='Map'
                 and item['writer']==0xC390 and item['target']==0xC3D0)]
    rejected_upper=audit(upper_probe,source_map)
    assert not rejected_upper['passed'] and any(error['kind']=='unregistered_same_upper_module_code_writer'
                                               for error in rejected_upper['errors'])
    result['missing_same_upper_module_writer_probe_rejected']=True
    qualified_probe=[item for item in records if not (item['region']=='Action'
                     and item['writer']==0x6D18 and item['target']==0xE5B0)]
    rejected_qualified=audit(qualified_probe,source_map)
    assert not rejected_qualified['passed'] and any(error['kind']=='unregistered_qualified_banked_code_writer'
                                                  for error in rejected_qualified['errors'])
    result['missing_qualified_banked_writer_probe_rejected']=True
    # Проверка таблицы документа и чувствительности к подмене существующей ссылки.
    text=(ROOT/'Docs/ModifiedCode.md').read_text('utf-8')
    document=audit_document(records,text)
    assert document['passed'],document
    original_link=f"(../{records[0]['path']})"
    assert original_link in text
    changed=text.replace(original_link,'(../Source/Basic/ReadIntroSectors.asm)',1)
    assert not audit_document(records,changed)['passed']
    result['document_verification']=document
    result['wrong_document_writer_link_probe_rejected']=True
    flow=json.loads((reports/'ControlFlow.json').read_bytes())
    candidates=direct_write_candidates(records,flow)
    candidates.update(method='static_same_region_absolute_store_overlap',
        control_flow_sha256=sha256((reports/'ControlFlow.json').read_bytes()).hexdigest(),
        modified_code_sha256=sha256((reports/'ModifiedCode.json').read_bytes()).hexdigest(),
        original_disk_sha256=sha256((ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest(),
        indirect_writes_and_cross_region_targets_exhausted=False,CPU_executed=False,assembly_executed=False)
    (reports/'DirectCodeWriteCandidates.json').write_text(json.dumps(candidates,indent=2)+'\n',encoding='utf-8')
    (reports/'ModifiedCodePathsVerification.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))
    assert result['passed']


if __name__=='__main__':main()
