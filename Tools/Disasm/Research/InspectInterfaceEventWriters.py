"""Прямые писатели физических слов EventHandler с учётом банкового контекста.

Документация: ../../../Docs/ModifiedOpcodeDomains.md#прямые-писатели-eventhandler
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from StationLegacyReturnPublication import inspect_delta

ROOT=Path(__file__).resolve().parents[3]


def inspect():
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={r['slot']:r for r in manifest['entries']}
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    flow=json.loads(flow_bytes)
    # Проверка публикации только двух сохранённых RET, прежний реестр обязан восстанавливаться побайтно.
    publication=inspect_delta()
    assert publication['previous_full_registries_reconstructed_byte_identically']
    assert publication['only_added_two_Station_RET_rows_and_analysis_roots']
    assert publication['control_flow_sha256']==sha256(flow_bytes).hexdigest()
    code={g['name']:{r['address']:r for r in g['instructions']} for g in flow}
    fields={0xF0FD+16*i+j:(i,j-6) for i in range(46) for j in (6,7)}
    pattern=re.compile(r'LD \(#([0-9A-F]{4})\),(A|BC|DE|HL|SP|IX|IY)$')
    stores=[]
    candidates=[]
    checked=0
    # Проверка всех инструкций по физическим смещениям, одинаковые адреса разных банков не объединяются.
    for group in flow:
        for row in group['instructions']:
            raw=bytes.fromhex(row['hex'])
            start=entries[row['slot']]['offset']+row['offset']
            assert disk[start:start+len(raw)]==raw
            checked+=1
            match=pattern.fullmatch(row['operation'])
            if not match:
                continue
            address=int(match[1],16)
            source=match[2]
            width=1 if source=='A' else 2
            # Проверка длины записи по opcode, а не только по строке дизассемблера.
            prefixes={'A':b'\x32','HL':b'\x22','BC':b'\xed\x43','DE':b'\xed\x53',
                'SP':b'\xed\x73','IX':b'\xdd\x22','IY':b'\xfd\x22'}
            allowed=[prefixes[source]+address.to_bytes(2,'little')]
            if source=='HL':
                allowed.append(b'\xed\x63'+address.to_bytes(2,'little'))
            assert raw in allowed
            stores.append(dict(region=group['name'],writer=row['address'],target=address,size=width))
            touched=[dict(address=a,index=fields[a][0],EventHandler_byte=fields[a][1])
                for a in range(address,address+width) if a in fields]
            if touched:
                candidates.append(dict(region=group['name'],writer=row['address'],
                    target=address,size=width,operation=row['operation'],numeric_field_overlaps=touched))
    assert checked==50959 and len(stores)==2514
    assert len(candidates)==1
    candidate=candidates[0]
    assert (candidate['region'],candidate['writer'],candidate['target'],candidate['size'])==(
        'Station',0x6375,0xF144,1)
    assert candidate['numeric_field_overlaps']==[dict(address=0xF144,index=4,EventHandler_byte=1)]
    # Проверка всего помощника, он не переключает страницу и не вызывает иной код.
    helper_hex=('3af0f0','ee60','3282f3','3234f4','32c4f4','32f0f0','3244f1','3266f2',
        '321af3','3ab7f2','ee60','3244f5','3248f5','32b7f2','32bbf2','32bef1','32dbf1','c9')
    pc=0x6364
    for raw in helper_hex:
        assert code['Station'][pc]['hex']==raw
        pc+=len(bytes.fromhex(raw))
    assert pc==0x6396
    branch=re.compile(r'(?:CALL|JP|JR)(?: (?:NZ|Z|NC|C|PO|PE|P|M),| )#6364')
    callers=[(g['name'],r['address']) for g in flow for r in g['instructions']
        if branch.fullmatch(r['operation'])]
    assert callers==[('D3D',0xE0B1)] and code['D3D'][0xE0B1]['hex']=='cd6463'
    candidate.update(known_direct_caller_region='D3D',known_direct_caller=0xE0B1,
        required_window_bank=4,Station_interface_table_bank=0,
        runtime_target_in_known_context='PreviewFaceHeaders.Quad4',
        writes_Station_EventHandler_in_known_context=False,
        arbitrary_entry_with_bank0_excluded=False)
    # Поиск всех прямых входов GetItemField, включая обращение из загрузчика StationBoot.
    field_branch=re.compile(r'(?:CALL|JP|JR)(?: (?:NZ|Z|NC|C|PO|PE|P|M),| )#9EED')
    field_callers=[(g['name'],r['address']) for g in flow for r in g['instructions']
        if field_branch.fullmatch(r['operation'])]
    setups={('StationBoot',0x427D):(0x427B,10),('Station',0x7862):(0x7861,0),
        ('Station',0x78F4):(0x78F0,0),('Station',0x7E35):(0x7E33,4),
        ('Station',0x7E3F):(0x7E3D,4),('Station',0x9DED):(0x9DEC,0),
        ('Station',0xA6C5):(0xA6C4,0),('Station',0xBE2C):(0xBE2A,12),
        ('Station',0xBFAF):(0xBFAE,0),('Station',0xBFF7):(0xBFF6,0),
        ('Station',0xC28F):(0xC28E,0),('Station',0xC2E9):(0xC2E8,0),
        ('Station',0xC8A3):(0xC8A2,0),('Station',0xCBBD):(0xCBBC,0)}
    assert len(field_callers)==14 and set(field_callers)==set(setups)
    # Проверка формулы F0FD + 16 * HL + A и восстановления BC в настоящем помощнике.
    field_hex=('c5','29','29','29','29','0efd','81','4f','3ef0','ce00','47','09','b7','c1','c9')
    pc=0x9EED
    for raw in field_hex:
        assert code['Station'][pc]['hex']==raw
        pc+=len(bytes.fromhex(raw))
    assert pc==0x9EFF
    field_inputs=[]
    for region,caller in field_callers:
        load,value=setups[(region,caller)]
        rows=code[region]
        assert rows[caller]['hex']=='cded9e'
        assert rows[load]['hex']==('af' if value==0 else bytes([0x3E,value]).hex())
        pc=load+len(bytes.fromhex(rows[load]['hex']))
        # Проверка единственного промежутка, LD HL не изменяет подготовленный A.
        if pc!=caller:
            assert (region,caller,pc)==('Station',0x78F4,0x78F1)
            assert rows[pc]['hex']=='2a8d78'
            pc+=3
        assert pc==caller
        field_inputs.append(dict(region=region,call=caller,A_load=load,field_offset=value,
            transitive_memory_effects_exhausted=False))
    # Проверка двух непосредственных битовых записей только в поле Flags.
    for caller,following,raw in ((0x7E35,0x7E38,'cbc6'),(0x7E3F,0x7E42,'cb86')):
        assert code['Station'][following]['hex']==raw and following==caller+3
        item=next(r for r in field_inputs if r['region']=='Station' and r['call']==caller)
        item.update(own_following_store_field_offsets=[4],own_following_store_bit=0,
            own_following_store_changes_EventHandler=False)
    # Проверка копирования геометрии через IX без изменения указателя между четырьмя записями.
    restore_hex=('e5','dde1','dd7e08','dd7700','dd7e09','dd7701','dd7e0a','dd7702',
        'dd7e0b','dd7703','dde1','c1','e1','c9')
    pc=0xCBC0
    for raw in restore_hex:
        assert code['Station'][pc]['hex']==raw
        pc+=len(bytes.fromhex(raw))
    assert pc==0xCBE0
    restore=next(r for r in field_inputs if r['region']=='Station' and r['call']==0xCBBD)
    restore.update(own_following_store_field_offsets=[0,1,2,3],
        own_following_read_field_offsets=[8,9,10,11],own_following_store_changes_EventHandler=False,
        stack_frame_integrity_and_no_IRQ_required=True)
    # Проверка актуальности модели геометрии, модельный результат не превращается в глобальное доказательство.
    geometry_bytes=(reports/'TrackGeometryVerification.json').read_bytes()
    geometry=json.loads(geometry_bytes)
    geometry_script=ROOT/'Tools/Disasm/Research/CheckTrackGeometry.py'
    assert geometry['passed'] and geometry['original_disk_sha256']==manifest['sha256']
    assert geometry['source_script_sha256']==sha256(geometry_script.read_bytes()).hexdigest()
    assert geometry['cases']==18432 and geometry['selected_record_every_intermediate_store_checked']
    assert geometry['selected_record_store_offsets_by_action']=={'move':[0,1],'resize':[2,3],'none':[]}
    expected_geometry_writers={(0xC9C7,0):('71',5888),(0xC9C9,1):('70',5888),
        (0xCAEA,2):('73',1792),(0xCAEC,3):('72',1792)}
    assert len(geometry['selected_record_writer_cases'])==4
    for writer in geometry['selected_record_writer_cases']:
        raw,cases=expected_geometry_writers[(writer['pc'],writer['offset'])]
        assert code['Station'][writer['pc']]['hex']==raw and writer['cases']==cases
    assert geometry['selected_record_EventHandler_never_written_in_checked_profiles']
    assert not geometry['all_possible_native_inputs_and_aliases_exhausted']
    tracker=next(r for r in field_inputs if r['region']=='Station' and r['call']==0xC8A3)
    tracker.update(model_report='Tools/Disasm/Reports/TrackGeometryVerification.json',
        model_report_sha256=sha256(geometry_bytes).hexdigest(),model_cases=geometry['cases'],
        model_selected_record_store_offsets_by_action=geometry['selected_record_store_offsets_by_action'],
        model_selected_EventHandler_never_written=True,model_reexecuted_in_this_inspector=False,
        IRQ_and_arbitrary_stack_aliases_proved=False)
    report=dict(passed=True,source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        legacy_return_publication=publication,
        original_instructions_checked=checked,absolute_LD_stores_checked=len(stores),
        absolute_LD_stores_by_region=dict(Counter(r['region'] for r in stores)),
        physical_EventHandler_words=46,numeric_overlap_count=1,numeric_overlaps=candidates,
        direct_absolute_Station_table_writer_in_known_caller_context_found=False,
        GetItemField_direct_call_count=14,GetItemField_prepared_inputs=field_inputs,
        GetItemField_three_local_writer_fragments_preserve_EventHandler=True,
        GetItemField_tracker_model_evidence_current=True,
        all_indirect_stores_block_transfers_stack_and_generated_writers_exhausted=False,
        arbitrary_bank_state_or_entry_safety_proved=False,CPU_execution=False,
        assembly_executed=False,native_execution=False)
    (reports/'InterfaceEventWritersInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


if __name__=='__main__':
    result=inspect()
    print(json.dumps({k:result[k] for k in ('passed','original_instructions_checked',
        'absolute_LD_stores_checked','numeric_overlap_count',
        'direct_absolute_Station_table_writer_in_known_caller_context_found')},ensure_ascii=False))
