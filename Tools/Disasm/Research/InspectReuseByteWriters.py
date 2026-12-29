"""Значения известных индексных писателей ReuseByte, без объявления полного графа алиасов.

Документация: ../../../Docs/ActionObjectRecords.md#индексные-писатели-reusebyte
"""
from hashlib import sha256
import json
from pathlib import Path
from CheckIntro import ROOT
from InspectFlightIndexedAccesses import inspect as flight_accesses
from InspectInterfaceFlagAccessors import memory_store_kind
from InspectActionIndexedStoreInventory import destination
from InspectActionPointerStores import clip_seen_flag_domains,clip_output_pointer_domains
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from InspectVoxelSpriteStoreDomains import inspect as voxel_store_domains
from InspectControlsStateStoreDomains import inspect as control_state_domains
from InspectControlsSpanStoreDomains import inspect as control_span_domains
from InspectControlsTextStoreDomains import inspect as control_text_domains
from InspectControlsMarkerStoreDomains import inspect as control_marker_domains
from InspectControlsGaugeStoreDomains import inspect as control_gauge_domains
from InspectControlsOverlayStoreDomains import inspect as control_overlay_domains
from InspectControlsRadarStoreDomains import inspect as control_radar_domains
from InspectControlsSmallBodyStoreDomains import inspect as control_small_body_domains
from InspectControlsCircleStoreDomains import inspect as control_circle_domains
from InspectPolygonExtraEntryWrites import inspect as polygon_extra_entry_writes


RULES={
 ('Action',0x61EB):'zero_after_XOR',
 ('Action',0x6424):'decrement_low_two_bits_preserve_upper_six',
 ('Action',0x64B9):'zero_or_10_from_temporary_B_bit7',
 ('Action',0x792B):'InitialReuse_operand_original_10_known_writers_10_00',
 ('Action',0x7AC0):'next_low_nibble_of_R',
 ('Action',0x7E7A):'next_low_nibble_of_R_optional_SET2_for_class8',
 ('Action',0xE87A):'SET_bit2_preserve_others',
 ('Action',0xE9BA):'zero_before_skip_test',
 ('Action',0xF045):'FF_after_mark_IY',
 ('Action',0xF068):'RES_bit2_preserve_others',
 ('Action',0xF39C):'FF_after_mark_IX',
 ('Controls',0xDDCC):'FF_during_flight_context_reset',
}


def inspect_indexed_value_closure():
    """Замыкает значения обычной записи по отдельным правилам индексных писателей."""
    inventory = flight_accesses()
    positions = {(row['region'], row['PC']) for row in inventory['sites']
                 if row['displacement'] == 24 and row['mode'] != 'read'}
    assert positions == set(RULES)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == inventory['original_disk_sha256'] == manifest['sha256']
    action = next(row for row in manifest['entries'] if row['slot'] == 17)
    initial = [disk[action['offset'] + 0x4118 + 0x40 * record] for record in range(26)]
    assert initial == [0] * 26
    values = set(initial) | set(range(0x10)) | {0x10, 0xFF}
    while True:
        widened = values | {old | 4 for old in values} | {old & 0xFB for old in values}
        widened |= {(old & 0xFC) | ((old & 3) - 1) for old in values if old & 3}
        if values == widened:
            break
        values = widened
    assert values == set(range(0x11)) | {0x14} | set(range(0xF8, 0x100))
    assert {value >> 5 for value in values} == {0, 7}
    return dict(initial_regular_record_values=initial, possible_value_superset=sorted(values),
                possible_top_three_bits=[0, 7],
                fully_set_top_bits_not_equal_to_skip_code=sorted(values & set(range(0xE0, 0xFF))),
                arbitrary_order_of_listed_rules_covered=True, game_reachability_of_each_value_proved=False)


def inspect_indexed_read_decisions(sites, action):
    """Различает условие ветвления, перенос разрядов и возвращаемое значение."""
    bit_tests = {0xE51F: 4, 0xE86B: 2, 0xF02D: 4, 0xF1B5: 2, 0xF273: 3, 0xF2FC: 2}
    bit_opcodes = {0xDD, 0xFD}
    indexed_reads = {row['PC']: row for row in sites if row['mode'] == 'read'}
    assert all(row['region'] == 'Action' for row in indexed_reads.values())
    assert set(indexed_reads) == set(bit_tests) | {0x6417, 0xE9B7}
    for pc, bit in bit_tests.items():
        prefix, cb, displacement, opcode = bytes.fromhex(indexed_reads[pc]['hex'])
        assert prefix in bit_opcodes and cb == 0xCB and displacement == 0x18
        assert opcode == 0x46 + (bit << 3)
    assert [action[pc] for pc in (0xE9B7, 0xE9BA, 0xE9BE, 0xE9BF, 0xE9C1)] == [
        'LD A,(IY+#18)', 'LD (IY+#18),#00', 'INC A', 'JR Z,#E9A8', 'RET',
    ]
    values = [[low + (high << 5) for high in range(8)] for low in range(32)]
    for group in values:
        for bit in bit_tests.values():
            assert len({(value >> bit) & 1 for value in group}) == 1
        assert len({bool(value & 3) for value in group}) == 1
    skip_groups = [group for group in values if any((value + 1) & 0xFF == 0 for value in group)]
    assert skip_groups == [values[31]]
    accepted_a = [(value + 1) & 0xFF for value in values[31] if value != 0xFF]
    assert len(set(accepted_a)) == 7
    return dict(bit_test_sites=[dict(PC=pc, bit=bit) for pc, bit in bit_tests.items()],
                two_bit_counter_site=0x6417, unchanged_upper_bits_written_back=True,
                full_byte_skip_site=0xE9B7, values_checked=sum(map(len, values)),
                group_affected_by_upper_bits_for_skip=values[31],
                A_on_accept_in_that_group=accepted_a, independent_upper_bit_test_sites=[],
                computed_readers_exhausted=False, all_argument_bases_proved=False)


def inspect():
    inventory=flight_accesses()
    all_sites=[s for s in inventory['sites'] if s['displacement']==24]
    writers=[s for s in all_sites if s['mode']!='read']
    assert len(all_sites)==20 and len(writers)==12
    assert {(s['region'],s['PC']) for s in writers}==set(RULES)
    flow_path=ROOT/'Tools/Disasm/Reports/ControlFlow.json'
    code={g['name']:g['instructions'] for g in json.loads(flow_path.read_bytes())}
    for row in writers:
        row['value_rule']=RULES[row['region'],row['PC']]
        rows=code[row['region']];i=next(i for i,r in enumerate(rows) if r['address']==row['PC'])
        row['context']=[dict(PC=r['address'],operation=r['operation']) for r in rows[max(0,i-5):i+2]]
        assert 'FActionRecord.ReuseByte' in (ROOT/row['source']).read_text(encoding='utf-8')
    action={r['address']:r['operation'] for r in code['Action']}
    assert [action[pc] for pc in (0x7AB8,0x7ABA,0x7ABC,0x7ABD,0x7ABF,0x7AC0)]==[
        'LD A,R','AND #0F','INC A','AND #0F','LD B,A','LD (IX+#18),B']
    assert [action[pc] for pc in (0x6417,0x641A,0x641B,0x641D,0x641E,0x641F,0x6420,0x6421,0x6423,0x6424)]==[
        'LD A,(IX+#18)','LD C,A','AND #03','RET Z','DEC A','LD B,A','LD A,C','AND #FC','OR B','LD (IX+#18),A']
    assert action[0x61EA]=='XOR A'
    assert [action[pc] for pc in (0x64B2,0x64B4,0x64B6,0x64B8,0x64B9)]==[
        'BIT 7,B','LD A,#10','JR NZ,#64B9','XOR A','LD (IY+#18),A']
    assert action[0x7874]=='LD A,#10' and action[0x7876]=='LD (#792E),A'
    zero=max(pc for pc,op in action.items() if pc<0x792F and op=='XOR A')
    zero_tail=[op for pc,op in sorted(action.items()) if zero<pc<0x792F]
    assert all(op.startswith('LD (IY+') for op in zero_tail)
    assert action[0x792F]=='LD (#792E),A'
    # Проверяем свойства разрядов числовых правил для каждого входного байта, это не CPU-прогон.
    for old in range(256):
        if old&3:
            changed=(old&252)|((old&3)-1)
            assert changed&252==old&252
        assert ((old|4)&0xE0)==(old&0xE0)
        assert ((old&251)&0xE0)==(old&0xE0)
        assert (((old&15)+1)&15)<=15
    modified_path=ROOT/'Tools/Disasm/Reports/ModifiedCode.json'
    patches=[p for p in json.loads(modified_path.read_bytes()) if p.get('target_region',p['region'])=='Action'
             and p['target']<=0x792E<p['target']+p['size']]
    assert {(p['writer'],p['target'],p['size']) for p in patches}=={(0x7876,0x792E,1),(0x792F,0x792E,1)}
    # Учитываем также полный маркер и отдельный числовой индекс PLAYER, не назначая ему тип обычного слота.
    fields=[0xA100+64*i+24 for i in range(26)]
    player=0xA780+24
    watched=set(fields)|{player}
    upper={a+0x4000 for a in watched}
    targets=watched|upper
    starts=targets|{a-1 for a in targets}
    literals=[]
    for phase in inventory['checked_instructions_by_phase']:
        for row in code[phase]:
            decoded=absolute_operand(bytes.fromhex(row['hex']))
            if decoded is None:continue
            mode,address,width=decoded
            touched=sorted(targets.intersection(range(address,address+width)))
            if mode=='immediate_word':
                if address not in starts:continue
            elif not touched:continue
            literals.append(dict(region=phase,PC=row['address'],hex=row['hex'],operation=row['operation'],
                mode=mode,encoded_address=address,width=width,touched_field_addresses=touched,
                upper_window_numeric_candidate=address>=0xC000))
    assert len(literals)==1
    candidate=literals[0]
    assert (candidate['region'],candidate['PC'],candidate['mode'],candidate['encoded_address'],candidate['width'])==(
        'Action',0xE584,'write',0xE698,2)
    patch=[p for p in json.loads(modified_path.read_bytes()) if p['region']=='Action' and p['writer']==0xE584]
    assert len(patch)==1 and patch[0]['target']==0xE698 and patch[0]['target_bank']==0 and patch[0]['size']==2
    assert patch[0]['target_path']=='Source/Action/RestoreHalvedOffsets.asm'
    assert action[0xE697]=='LD HL,#0000'
    candidate.update(qualified_target_bank=0,numeric_fixed_bank2_alias=0xA698,
        fixed_alias_pool_slot=0x16,target_is_code_operand=True,
        target_source=patch[0]['target_path'],original_Action_bank0_execution_required=True,
        copied_code_arbitrary_paging_and_IRQ_contexts_excluded=False,
        fixed_ReuseByte_written_in_qualified_context=False)
    scale_path=ROOT/'Tools/Disasm/Reports/ActionRecordScaleVerification.json'
    scale=json.loads(scale_path.read_bytes())
    assert scale['passed'] and scale['total_cases']==32768 and scale['all_physical_ram_bytes_proved']
    # Переносим только адресные следствия прежних условных сертификатов, не снимая их предусловий.
    pointer_path=ROOT/'Tools/Disasm/Reports/ActionPointerStoresInspection.json'
    pointer=json.loads(pointer_path.read_bytes())
    assert pointer['passed'] and pointer['nonindexed_indirect_sites']==151
    assert pointer['original_disk_sha256']==inventory['original_disk_sha256']
    for key,name in (('control_flow_sha256','ControlFlow.json'),('source_map_sha256','SourceMap.json'),
                     ('indexed_store_report_sha256','ActionIndexedStoreInventoryInspection.json'),
                     ('modified_code_registry_sha256','ModifiedCode.json')):
        path=ROOT/'Tools/Disasm/Reports'/name
        assert sha256(path.read_bytes()).hexdigest()==pointer[key],(key,name)
    assert pointer['source_script_sha256']==sha256((Path(__file__).parent/'InspectActionPointerStores.py').read_bytes()).hexdigest()
    for name,digest in pointer['helper_source_sha256'].items():
        assert sha256((Path(__file__).parent/name).read_bytes()).hexdigest()==digest,name
    pointer_rows=[]
    for index,row in enumerate(pointer['sites']):
        domain=row.get('conditional_destination_domain')
        result=dict(region=row['region'],PC=row['PC'],operation=row['operation'],source=row['source'],
            source_certificate_site_index=index,excluded_unconditionally=False)
        if domain is None:
            result.update(excluded_under_source_conditions=False,reason='no_conditional_address_certificate')
            pointer_rows.append(result);continue
        possible=set();kinds=[]
        for name in ('addresses','address','range_end_exclusive','virtual_range_end_exclusive','addresses_modulo_64'):
            if name not in domain:continue
            kinds.append(name);bound=domain[name]
            if name=='addresses':possible.update(targets.intersection(bound))
            elif name=='address':possible.update(targets.intersection({bound}))
            elif name=='addresses_modulo_64':
                assert domain['record_base_alignment']==64
                possible.update(a for a in targets if a%64 in bound)
            else:
                assert len(bound)==2 and all(isinstance(a,int) for a in bound)
                possible.update(a for a in targets if bound[0]<=a<bound[1])
        assert kinds and not possible,(row,sorted(possible))
        result.update(excluded_under_source_conditions=True,source_bound_kinds=kinds,
            fixed_and_upper_numeric_targets_checked=True,
            source_conditions_preserved=True,
            source_conditional_domain_sha256=sha256(json.dumps(domain,sort_keys=True,ensure_ascii=False).encode()).hexdigest())
        pointer_rows.append(result)
    excluded=sum(r['excluded_under_source_conditions'] for r in pointer_rows)
    assert excluded==150
    unqualified=[r for r in pointer_rows if not r['excluded_under_source_conditions']]
    assert [(r['region'],r['PC']) for r in unqualified]==[('Action',0xD1C0)]
    # Отдельно строим полный физический перечень обычных указателей трёх остальных полётных фаз.
    functions_path=ROOT/'Tools/Disasm/Reports/Functions.json'
    functions=json.loads(functions_path.read_bytes())
    flow=json.loads(flow_path.read_bytes());other=[]
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entries={r['slot']:r for r in manifest['entries']}
    checked_other=0
    for group in flow:
        if group['name'] not in ('ThreeD','Voxel','Controls'):continue
        for row in group['instructions']:
            raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)]==raw;checked_other+=1
            if memory_store_kind(raw)!='indirect_data' or destination(raw) is not None:continue
            owners=[f for f in functions if f['region']==group['name'] and f['slot']==row['slot']
                    and f['offset']<=row['offset']<f['end_offset']]
            assert len(owners)==1
            other.append(dict(region=group['name'],PC=row['address'],operation=row['operation'],
                original_hex=row['hex'],source=owners[0]['path'],slot=row['slot'],file_offset=row['offset']))
    assert checked_other==13402 and len(other)==552
    third={r['address']:r for r in code['ThreeD']}
    third_sites=[r for r in other if r['region']=='ThreeD']
    seen=clip_seen_flag_domains(third,third_sites,module='ThreeD')
    outputs=clip_output_pointer_domains(third,third_sites,module='ThreeD')
    assert len(seen)==20 and len(outputs)==22 and set(seen).isdisjoint(outputs)
    for row in other:
        domain=({**seen,**outputs}.get(row['PC']) if row['region']=='ThreeD' else None)
        row['conditional_ReuseByte_exclusion']=domain is not None
        row['excluded_unconditionally']=False
        if domain is not None:
            bound=domain.get('range_end_exclusive')
            possible=({domain['address']} if bound is None else set(range(*bound)))
            assert not targets.intersection(possible)
            row['conditional_destination_domain']=domain
            row['original_pointer_prefix_and_no_IRQ_required']=True
            row['all_callers_and_mid_prefix_entries_proved']=False
    assert sum(r['conditional_ReuseByte_exclusion'] for r in other)==42
    # Переносим ещё 50 локальных сертификатов только после совпадения всей процедуры, адресов и исходных байтов.
    peer_bodies=[];parent_sites={r['PC']:r for r in pointer['sites'] if r['region']=='Action'}
    peer_names=('PolygonFillRows','RenderClippedRecords','RenderInsideRecords','DrawLinearLine','ClassifyProjectedVertices')
    for name in peer_names:
        bodies=[];paths=[]
        for phase in ('Action','ThreeD'):
            owners=[f for f in functions if f['region']==phase and f['name']==name]
            assert len(owners)==1;owner=owners[0];paths.append(owner['path'])
            body=[r for r in code[phase] if r['slot']==owner['slot'] and owner['offset']<=r['offset']<owner['end_offset']]
            bodies.append([(r['address'],r['hex']) for r in body])
        assert bodies[0]==bodies[1] and bodies[0],name
        signature=b''.join(pc.to_bytes(2,'little')+bytes.fromhex(raw) for pc,raw in bodies[0])
        peer_bodies.append(dict(procedure=name,Action_source=paths[0],ThreeD_source=paths[1],
            original_instruction_positions=len(bodies[0]),address_and_byte_signature_sha256=sha256(signature).hexdigest()))
    assert sum(r['original_instruction_positions'] for r in peer_bodies)==701
    inherited=0
    for row in other:
        if row['region']!='ThreeD' or row['conditional_ReuseByte_exclusion']:continue
        if row['source'].split('/')[-1].removesuffix('.asm') not in peer_names:continue
        parent=parent_sites[row['PC']]
        assert parent['operation']==row['operation'] and parent['original_hex']==row['original_hex']
        domain=parent.get('conditional_destination_domain')
        row['same_original_procedure_addresses_and_bytes_as_Action']=True
        if domain is None:
            assert row['PC']==0xD1C0
            continue
        possible=set();kinds=[]
        for name in ('addresses','address','range_end_exclusive','virtual_range_end_exclusive'):
            if name not in domain:continue
            kinds.append(name);bound=domain[name]
            if name=='addresses':possible.update(bound)
            elif name=='address':possible.add(bound)
            else:possible.update(range(*bound))
        assert kinds and not targets.intersection(possible)
        row['conditional_ReuseByte_exclusion']=True
        row['conditional_destination_domain']=domain
        row['Action_source_address_certificate_conditions_preserved']=True
        row['all_ThreeD_callers_satisfy_source_conditions_proved']=False
        inherited+=1
    assert inherited==50
    assert sum(r['conditional_ReuseByte_exclusion'] for r in other)==92
    voxel=voxel_store_domains()
    assert voxel['passed'] and voxel['pixel_writer_sites']==256 and voxel['mask_writer_sites']==2
    matched=set()
    for row in other:
        if row['region']!='Voxel':continue
        domain=voxel['store_domains'][row['PC']]
        if 'addresses' in domain:possible=set(domain['addresses'])
        else:possible=set(range(*domain['range_end_exclusive']))
        assert not targets.intersection(possible)
        assert not row['conditional_ReuseByte_exclusion']
        row['conditional_ReuseByte_exclusion']=True
        row['conditional_destination_domain']=domain
        matched.add(row['PC'])
    assert matched==set(voxel['store_domains']) and len(matched)==258
    assert sum(r['conditional_ReuseByte_exclusion'] for r in other)==350
    control_state=control_state_domains()
    assert control_state['passed'] and len(control_state['store_domains'])==23
    matched_control=set()
    for row in other:
        if row['region']!='Controls' or row['PC'] not in control_state['store_domains']:continue
        domain=control_state['store_domains'][row['PC']]
        possible=set(domain['addresses']) if 'addresses' in domain else set(range(*domain['range_end_exclusive']))
        assert not targets.intersection(possible) and not row['conditional_ReuseByte_exclusion']
        row['conditional_ReuseByte_exclusion']=True
        row['conditional_destination_domain']=domain
        matched_control.add(row['PC'])
    assert matched_control==set(control_state['store_domains'])
    assert sum(r['conditional_ReuseByte_exclusion'] for r in other)==373
    control_spans=control_span_domains()
    assert control_spans['passed'] and len(control_spans['store_domains'])==61
    matched_spans=set()
    for row in other:
        if row['region']!='Controls' or row['PC'] not in control_spans['store_domains']:continue
        domain=control_spans['store_domains'][row['PC']]
        assert not targets.intersection(range(*domain['range_end_exclusive']))
        assert not row['conditional_ReuseByte_exclusion']
        row['conditional_ReuseByte_exclusion']=True
        row['conditional_destination_domain']=domain
        matched_spans.add(row['PC'])
    assert matched_spans==set(control_spans['store_domains'])
    assert sum(r['conditional_ReuseByte_exclusion'] for r in other)==434
    control_text=control_text_domains()
    assert control_text['passed'] and len(control_text['store_domains'])==21
    matched_text=set()
    for row in other:
        if row['region']!='Controls' or row['PC'] not in control_text['store_domains']:continue
        domain=control_text['store_domains'][row['PC']]
        possible=set(domain['addresses']) if 'addresses' in domain else set(range(*domain['range_end_exclusive']))
        assert not targets.intersection(possible) and not row['conditional_ReuseByte_exclusion']
        row['conditional_ReuseByte_exclusion']=True
        row['conditional_destination_domain']=domain
        matched_text.add(row['PC'])
    assert matched_text==set(control_text['store_domains'])
    assert sum(r['conditional_ReuseByte_exclusion'] for r in other)==455
    control_marker=control_marker_domains()
    assert control_marker['passed'] and len(control_marker['store_domains'])==11
    matched_marker=set()
    for row in other:
        if row['region']!='Controls' or row['PC'] not in control_marker['store_domains']:continue
        domain=control_marker['store_domains'][row['PC']]
        assert not targets.intersection(range(*domain['range_end_exclusive']))
        assert not row['conditional_ReuseByte_exclusion']
        row['conditional_ReuseByte_exclusion']=True
        row['conditional_destination_domain']=domain
        row['ReuseByte_aliases_outside_destination_conditions']=[a for a in control_marker['alias_positions_and_store_events'] if a['PC']==row['PC']]
        matched_marker.add(row['PC'])
    assert matched_marker==set(control_marker['store_domains'])
    assert sum(r['conditional_ReuseByte_exclusion'] for r in other)==466
    control_gauge=control_gauge_domains()
    assert control_gauge['passed'] and len(control_gauge['store_domains'])==18
    matched_gauge=set()
    for row in other:
        if row['region']!='Controls' or row['PC'] not in control_gauge['store_domains']:continue
        domain=control_gauge['store_domains'][row['PC']]
        assert not targets.intersection(range(*domain['range_end_exclusive']))
        assert not row['conditional_ReuseByte_exclusion']
        row['conditional_ReuseByte_exclusion']=True
        row['conditional_destination_domain']=domain
        row['ReuseByte_aliases_outside_destination_conditions']=[
            p for p in control_gauge['alias_CPU_profiles'] if p['ReuseByte_write']['PC']==row['PC']]
        matched_gauge.add(row['PC'])
    assert matched_gauge==set(control_gauge['store_domains'])
    assert sum(r['conditional_ReuseByte_exclusion'] for r in other)==484
    control_overlay=control_overlay_domains()
    assert control_overlay['passed'] and len(control_overlay['store_domains'])==23
    matched_overlay=set()
    for row in other:
        if row['region']!='Controls' or row['PC'] not in control_overlay['store_domains']:continue
        domain=control_overlay['store_domains'][row['PC']]
        assert not targets.intersection(range(*domain['range_end_exclusive']))
        assert not row['conditional_ReuseByte_exclusion']
        row['conditional_ReuseByte_exclusion']=True
        row['conditional_destination_domain']=domain
        matched_overlay.add(row['PC'])
    assert matched_overlay==set(control_overlay['store_domains'])
    assert sum(r['conditional_ReuseByte_exclusion'] for r in other)==507
    control_radar=control_radar_domains()
    assert control_radar['passed'] and len(control_radar['store_domains'])==17
    matched_radar=set()
    for row in other:
        if row['region']!='Controls' or row['PC'] not in control_radar['store_domains']:continue
        domain=control_radar['store_domains'][row['PC']]
        assert not targets.intersection(range(*domain['range_end_exclusive']))
        assert not row['conditional_ReuseByte_exclusion']
        row['conditional_ReuseByte_exclusion']=True
        row['conditional_destination_domain']=domain
        matched_radar.add(row['PC'])
    assert matched_radar==set(control_radar['store_domains'])
    assert sum(r['conditional_ReuseByte_exclusion'] for r in other)==524
    control_small=control_small_body_domains()
    assert control_small['passed'] and len(control_small['store_domains'])==8
    matched_small=set()
    for row in other:
        if row['region']!='Controls' or row['PC'] not in control_small['store_domains']:continue
        domain=control_small['store_domains'][row['PC']]
        assert all(not targets.intersection(range(a,b)) for a,b in domain['ranges_end_exclusive'])
        assert not row['conditional_ReuseByte_exclusion']
        row['conditional_ReuseByte_exclusion']=True
        row['conditional_destination_domain']=domain
        matched_small.add(row['PC'])
    assert matched_small==set(control_small['store_domains'])
    assert sum(r['conditional_ReuseByte_exclusion'] for r in other)==532
    control_circle=control_circle_domains()
    assert control_circle['passed'] and len(control_circle['store_domains'])==18
    matched_circle=set()
    for row in other:
        if row['region']!='Controls' or row['PC'] not in control_circle['store_domains']:continue
        domain=control_circle['store_domains'][row['PC']]
        assert not targets.intersection(range(*domain['range_end_exclusive']))
        assert not row['conditional_ReuseByte_exclusion']
        row['conditional_ReuseByte_exclusion']=True
        row['conditional_destination_domain']=domain
        row['ReuseByte_aliases_outside_destination_conditions']=[
            example for example in control_circle['ReuseByte_alias_CPU_examples']
            if any(w['PC']==row['PC'] for w in example['ReuseByte_writes'])]
        matched_circle.add(row['PC'])
    assert matched_circle==set(control_circle['store_domains'])
    assert sum(r['conditional_ReuseByte_exclusion'] for r in other)==550
    # Проверка создания первого нулевого атрибута до перекрывающегося LDIR.
    station_prefix=[r for r in code['Controls'] if 0xDCE3<=r['address']<=0xDCEC]
    assert [(r['address'],r['operation'],r['hex']) for r in station_prefix]==[
        (0xDCE3,'LD HL,#5800','210058'),(0xDCE6,'LD DE,#5801','110158'),
        (0xDCE9,'LD BC,#02FF','01ff02'),(0xDCEC,'LD (HL),L','75')]
    station_HL=int.from_bytes(bytes.fromhex(station_prefix[0]['hex'])[1:],'little')
    assert station_HL==0x5800 and station_HL not in targets
    station=next(r for r in other if r['region']=='Controls' and r['PC']==0xDCEC)
    assert station['source']=='Source/Controls/PrepareStationReload.asm'
    assert not station['conditional_ReuseByte_exclusion']
    station['conditional_ReuseByte_exclusion']=True
    station['conditional_destination_domain']=dict(range_end_exclusive=[station_HL,station_HL+1],
        proof_family='station_attribute_seed_from_original_entry',Entry=0xDCE3,writer_PC=0xDCEC,
        value=station_HL&255,incoming_registers_unrestricted=True,
        original_bank1_code_Entry_and_no_IRQ_required=True,
        direct_entry_at_writer_and_modified_code_excluded=True,
        following_LDIR_or_implicit_stack_writes_included=False)
    assert sum(r['conditional_ReuseByte_exclusion'] for r in other)==551
    extra_entry=polygon_extra_entry_writes()
    assert extra_entry['passed'] and extra_entry['CPU_profiles_count']==144952
    extra_sites=[r for r in pointer_rows if r['region']=='Action' and r['PC']==0xD1C0]
    extra_sites += [r for r in other if r['region']=='ThreeD' and r['PC']==0xD1C0]
    assert len(extra_sites)==2
    for row in extra_sites:
        proof=next(p for p in extra_entry['regions'] if p['region']==row['region'])
        row['exact_unrestricted_entry_address_relation']=dict(address='BC',value='A',
            writer_PC=0xD1C0,first_instruction_only=True,
            source_script_sha256=extra_entry['source_script_sha256'],
            all_BC_CPU_profiles=proof['all_BC_single_instruction_CPU_profiles'],
            all_fixed_field_values_CPU_profiles=proof['all_field_value_CPU_profiles'],
            ReuseByte_direct_entry_witnesses=proof['ReuseByte_witnesses'],
            numeric_upper_alias_is_not_physical_bank_identity=True,
            normal_entry_provenance_proved=False,conditional_exclusion_created=False)
    return dict(passed=True,original_disk_sha256=inventory['original_disk_sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        indexed_decoder_script_sha256=inventory['source_script_sha256'],
        input_report_sha256=inventory['input_report_sha256'],
        checked_instructions_by_phase=inventory['checked_instructions_by_phase'],
        all_indexed_memory_positions=inventory['indexed_memory_instruction_positions'],
        displacement_18_sites=20,displacement_18_writers=12,read_only_sites=8,
        writers=writers,InitialReuse_registered_writers=patches,
        canonical_fixed_field_addresses=fields,separate_PLAYER_numeric_address=player,
        indexed_writer_value_closure=inspect_indexed_value_closure(),
        indexed_reader_decisions=inspect_indexed_read_decisions(all_sites, action),
        PLAYER_field_type_not_inferred_from_pool_structure=True,
        upper_bank2_numeric_alias_addresses=sorted(upper),
        absolute_and_immediate_word_candidates=literals,
        fixed_field_absolute_accesses_and_immediate_pointers=[],
        registered_upper_candidate_modification=patch,
        existing_scale_CPU_report_sha256=sha256(scale_path.read_bytes()).hexdigest(),
        existing_scale_CPU_report_rerun=False,
        word_starting_before_field_included=True,
        absolute_decoder_source_sha256=sha256((Path(__file__).parent/'InspectRenderHeaderAbsoluteAccesses.py').read_bytes()).hexdigest(),
        numeric_upper_address_is_not_physical_bank_identity=True,
        ordinary_pointer_source_report_sha256=sha256(pointer_path.read_bytes()).hexdigest(),
        ordinary_pointer_stores_queried=151,ordinary_pointer_stores_excluded_under_existing_conditions=150,
        ordinary_pointer_stores_without_address_certificate=1,ordinary_pointer_query_results=pointer_rows,
        ordinary_pointer_conditions_proved_for_whole_game=False,
        remaining_three_phases_instructions_checked=checked_other,
        remaining_three_phases_nonindexed_indirect_stores=len(other),
        remaining_three_phases_requalified_clip_stores=42,
        remaining_three_phases_requalified_Voxel_stores=258,
        remaining_three_phases_original_byte_identical_ThreeD_procedures=peer_bodies,
        remaining_three_phases_requalified_identical_ThreeD_stores=50,
        remaining_three_phases_requalified_Controls_state_stores=23,
        remaining_three_phases_total_conditional_exclusions=sum(r["conditional_ReuseByte_exclusion"] for r in other),
        remaining_three_phases_without_new_certificate=sum(not r["conditional_ReuseByte_exclusion"] for r in other),
        Controls_state_domain_checker_sha256=control_state["source_script_sha256"],
        remaining_three_phases_requalified_Controls_span_stores=61,
        Controls_span_domain_checker_sha256=control_spans["source_script_sha256"],
        remaining_three_phases_requalified_Controls_text_stores=21,
        Controls_text_domain_checker_sha256=control_text["source_script_sha256"],
        remaining_three_phases_requalified_Controls_marker_stores=11,
        Controls_marker_domain_checker_sha256=control_marker["source_script_sha256"],
        Controls_marker_alias_positions_count=16,
        remaining_three_phases_requalified_Controls_gauge_stores=18,
        Controls_gauge_domain_checker_sha256=control_gauge['source_script_sha256'],
        Controls_gauge_alias_CPU_profiles_count=256,
        remaining_three_phases_requalified_Controls_overlay_stores=23,
        Controls_overlay_domain_checker_sha256=control_overlay['source_script_sha256'],
        Controls_overlay_CPU_profiles_count=control_overlay['CPU_profiles_count'],
        remaining_three_phases_requalified_Controls_radar_stores=17,
        Controls_radar_domain_checker_sha256=control_radar['source_script_sha256'],
        Controls_radar_CPU_profiles_count=control_radar['CPU_profiles_count'],
        remaining_three_phases_requalified_Controls_small_body_stores=8,
        Controls_small_body_domain_checker_sha256=control_small['source_script_sha256'],
        Controls_small_body_CPU_profiles_count=control_small['CPU_profiles_count'],
        remaining_three_phases_requalified_Controls_circle_stores=18,
        Controls_circle_domain_checker_sha256=control_circle['source_script_sha256'],
        Controls_circle_alias_CPU_profiles_count=3,
        remaining_three_phases_requalified_Controls_station_prepare_stores=1,
        Controls_station_prepare_prefix=station_prefix,
        Controls_station_prepare_CPU_rerun=False,
        unqualified_polygon_extra_entry_exact_relations=2,
        Polygon_extra_entry_checker_sha256=extra_entry['source_script_sha256'],
        Polygon_extra_entry_CPU_profiles_count=extra_entry['CPU_profiles_count'],
        Voxel_store_domain_checker_sha256=voxel["source_script_sha256"],
        remaining_three_phases_store_sites=other,
        functions_report_sha256=sha256(functions_path.read_bytes()).hexdigest(),
        arithmetic_rule_byte_profiles=256,CPU_execution=True,
        CPU_execution_scope='22_marker_Position_profiles_256_gauge_alias_profiles_73192_overlay_profiles_370525_radar_profiles_65934_small_body_profiles_3_circle_alias_profiles_and_144952_polygon_extra_entry_profiles',
        initialized_values_union_excluding_preserving_writers=list(range(16))+[16,255],
        rules_for_registered_original_code_and_declared_record_bases=True,
        upper_three_bits_not_created_by_low_counter_or_bit2_operations=True,
        FF_is_full_skip_code_not_independent_upper_bit_flags=True,
        full_HL_DE_BC_SP_block_copy_and_generated_writer_graph_closed=False,
        all_runtime_index_bases_and_modified_operands_proved=False,
        bits_7_6_5_globally_unused_proved=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    r=inspect()
    (ROOT/'Tools/Disasm/Reports/ReuseByteIndexedWritersInspection.json').write_text(
        json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:r[k] for k in ('displacement_18_sites','displacement_18_writers','read_only_sites')}))
    print(json.dumps(r['absolute_and_immediate_word_candidates']))
