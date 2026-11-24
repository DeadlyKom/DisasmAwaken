"""Полный физический перечень блочных записей пяти полётных фаз.

Документация: ../../../Docs/ActionObjectRecords.md#блочные-писатели-полётных-фаз
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from CheckIntro import ROOT
from InspectInterfaceFlagAccessors import memory_store_kind
from InspectActionClassCodeWriters import child_DE_writer,temporary_copy_domains,object_copy_domains
from CheckPanelBlockWrites import inspect as panel_block_writes


def block_transfer(raw):
    cursor=0
    while cursor<len(raw) and raw[cursor] in (0xDD,0xFD):cursor+=1
    if len(raw)-cursor!=2 or raw[cursor]!=0xED:return None
    names={0xA0:('LDI',1,False),0xB0:('LDIR',1,True),
           0xA8:('LDD',-1,False),0xB8:('LDDR',-1,True)}
    return names.get(raw[cursor+1])


def inspect():
    folder=ROOT/'Tools/Disasm/Reports'
    inputs={name:(folder/name).read_bytes() for name in ('ControlFlow.json','Functions.json')}
    flow=json.loads(inputs['ControlFlow.json']);functions=json.loads(inputs['Functions.json'])
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256'];entries={e['slot']:e for e in manifest['entries']}
    for encoded,wanted in (('eda0',('LDI',1,False)),('edb0',('LDIR',1,True)),
        ('eda8',('LDD',-1,False)),('edb8',('LDDR',-1,True)),('ddfdedb8',('LDDR',-1,True)),
        ('eda2',None),('edb2',None),('02',None),('cb06',None)):
        assert block_transfer(bytes.fromhex(encoded))==wanted
    phases=('ActionBoot','Action','ThreeD','Voxel','Controls');sites=[];checked=Counter();ports=[]
    code={g['name']:{r['address']:r for r in g['instructions']} for g in flow if g['name'] in phases}
    # Проверка всех зарегистрированных инструкций до отбора блочных писателей.
    for group in flow:
        if group['name'] not in phases:continue
        for r in group['instructions']:
            raw=bytes.fromhex(r['hex']);off=entries[r['slot']]['offset']+r['offset']
            assert disk[off:off+len(raw)]==raw;checked[group['name']]+=1
            kind=memory_store_kind(raw);decoded=block_transfer(raw)
            if kind=='block_port_input':ports.append((group['name'],r['address']))
            assert (decoded is not None)==(kind=='block_data')
            if decoded is None:continue
            name,direction,repeat=decoded;assert r['operation']==name
            owners=[f for f in functions if f['region']==group['name'] and f['slot']==r['slot']
                    and f['offset']<=r['offset']<f['end_offset']]
            assert len(owners)==1
            sites.append(dict(region=group['name'],PC=r['address'],operation=name,slot=r['slot'],
                source=owners[0]['path'],file_offset=r['offset'],disk_offset=off,original_hex=r['hex'],
                direction=direction,repeated=repeat,destination_register='DE',source_register='HL',
                count_rule='BC if BC!=0 else 65536' if repeat else 'one byte, including initial BC=0',
                per_iteration_destination='(initial_DE+direction*i)&65535',
                original_opcode_preserved_no_IRQ_required=True,
                ordinary_entry_destination_certificate=None,global_ReuseByte_exclusion_proved=False))
    assert dict(checked)==dict(ActionBoot=260,Action=12040,ThreeD=4319,Voxel=3451,Controls=5632)
    assert not ports and len(sites)==68
    counts=Counter(s['operation'] for s in sites);assert counts==Counter(LDIR=34,LDI=33,LDDR=1)
    expected={
        ('Action',0x6078):[(0x606D,'LD DE,#8000'),(0x6070,'LD A,R'),(0x6072,'LD L,A'),
                          (0x6073,'LD H,#05'),(0x6075,'LD BC,#0C00')],
        ('Action',0xA83C):[(0xA833,'LD HL,#C000'),(0xA836,'LD DE,#4000'),(0xA839,'LD BC,#1B00')],
        ('Action',0x71BB):[(0x71B1,'LD HL,#5800'),(0x71B4,'LD DE,#5801'),
                          (0x71B7,'LD BC,#02FF'),(0x71BA,'LD (HL),L')],
        ('Action',0x71C6):[(0x71BD,'LD HL,#71CB'),(0x71C0,'LD DE,#4200'),(0x71C3,'LD BC,#0063')],
        ('Action',0x421E):[(0x4215,'LD HL,#9BBD'),(0x4218,'LD DE,#4000'),(0x421B,'LD BC,#01E1')],
        ('Action',0x4229):[(0x4220,'LD HL,#425A'),(0x4223,'LD DE,#5CDD'),(0x4226,'LD BC,#0009')],
        ('Action',0x423E):[(0x4235,'LD HL,#4000'),(0x4238,'LD DE,#9BBD'),(0x423B,'LD BC,#01E1')],
        ('Controls',0xDCED):[(0xDCE3,'LD HL,#5800'),(0xDCE6,'LD DE,#5801'),
                            (0xDCE9,'LD BC,#02FF'),(0xDCEC,'LD (HL),L')],
        ('Controls',0xDD09):[(0xDD00,'LD HL,#9BBD'),(0xDD03,'LD DE,#4000'),(0xDD06,'LD BC,#0200')],
        ('Controls',0xDD15):[(0xDD0B,'LD HL,#DD23'),(0xDD0E,'LD DE,#4200'),
                            (0xDD11,'PUSH DE'),(0xDD12,'LD BC,#0100')],
        ('Controls',0xDDAD):[(0xDDA7,'LD DE,#9B27'),(0xDDAA,'LD BC,#0048')],
        ('Controls',0xDCA4):[(0xDC9B,'LD HL,#DCA9'),(0xDC9E,'LD DE,#4000'),(0xDCA1,'LD BC,#0100')],
        ('Controls',0x4022):[(0x4019,'LD HL,#4031'),(0x401C,'LD DE,#5CDD'),(0x401F,'LD BC,#0009')],
        ('Controls',0x4214):[(0x420B,'LD HL,#4231'),(0x420E,'LD DE,#5CDD'),(0x4211,'LD BC,#0009')],
        ('Controls',0x4229):[(0x4220,'LD HL,#4000'),(0x4223,'LD DE,#983B'),(0x4226,'LD BC,#01E1')],
        ('ActionBoot',0x420A):[(0x4204,'LD DE,#6000'),(0x4207,'LD BC,#1F8F')],
        ('ActionBoot',0x421F):[(0x4216,'LD HL,#42F4'),(0x4219,'LD DE,#5CDD'),(0x421C,'LD BC,#0009')],
        ('ActionBoot',0x4240):[(0x4237,'LD HL,#42D9'),(0x423A,'LD DE,#5CDD'),(0x423D,'LD BC,#0009')],
        ('ActionBoot',0x424E):[(0x4245,'LD HL,#42D0'),(0x4248,'LD DE,#5CDD'),(0x424B,'LD BC,#0009')],
        ('ActionBoot',0x428A):[(0x4281,'LD HL,#42FD'),(0x4284,'LD DE,#5CDD'),(0x4287,'LD BC,#0009')],
        ('ActionBoot',0x42B1):[(0x42AB,'LD DE,#5CDD'),(0x42AE,'LD BC,#0009')]}
    watched={0xA118+64*i for i in range(27)};watched|={a+0x4000 for a in tuple(watched)}
    # Проверка непрерывных локальных префиксов, задающих DE и BC константами.
    for (region,pc),prefix in expected.items():
        DE=BC=None
        for index,(at,op) in enumerate(prefix):
            row=code[region][at];assert row['operation']==op
            following=prefix[index+1][0] if index+1<len(prefix) else pc
            assert at+len(bytes.fromhex(row['hex']))==following
            if op.startswith('LD DE,#'):DE=int.from_bytes(bytes.fromhex(row['hex'])[1:],'little')
            if op.startswith('LD BC,#'):BC=int.from_bytes(bytes.fromhex(row['hex'])[1:],'little')
        assert DE is not None and BC is not None and BC>0 and DE+BC<=65536
        assert not watched.intersection(range(DE,DE+BC))
        site=next(s for s in sites if s['region']==region and s['PC']==pc)
        assert site['operation']=='LDIR'
        site['ordinary_entry_destination_certificate']=dict(range_end_exclusive=[DE,DE+BC],
            DE=DE,BC=BC,prefix_start=prefix[0][0],original_contiguous_prefix=prefix,
            actual_entry_through_prefix_required=True,source_destination_and_code_accessible_required=True,
            stack_aliases_and_direct_entry_at_LDIR_excluded=True,
            all_normal_callers_and_modified_operands_proved=False)
    # Проверка обеих троек регистров EXX и наследования указателей между LDIR загрузчика.
    bootstrap=[r for pc,r in sorted(code['ActionBoot'].items()) if 0x6000<=pc<0x6043]
    pairs=[dict(HL=None,DE=None,BC=None),dict(HL=None,DE=None,BC=None)]
    active=0;cursor=0x6000;bootstrap_copies=[]
    neutral={'XOR A','OUT (#FE),A','OUT (C),A','LD A,#17','LD A,#18',
             'LD (HL),L','LD (HL),#38','LD (HL),#07','PUSH DE','RET'}
    for row in bootstrap:
        assert row['address']==cursor
        raw=bytes.fromhex(row['hex']);cursor+=len(raw);op=row['operation'];state=pairs[active]
        if op=='EXX':active^=1;continue
        if op in neutral:continue
        if op.startswith(('LD HL,#','LD DE,#','LD BC,#')):
            register=op[3:5]
            assert raw[0]=={'HL':0x21,'DE':0x11,'BC':0x01}[register] and len(raw)==3
            state[register]=int.from_bytes(raw[1:],'little');continue
        assert op=='LDIR' and raw==bytes.fromhex('edb0')
        HL,DE,BC=(state[name] for name in ('HL','DE','BC'))
        assert all(v is not None for v in (HL,DE,BC)) and BC>0
        assert HL+BC<=65536 and DE+BC<=65536
        assert not watched.intersection(range(DE,DE+BC))
        site=next(s for s in sites if s['region']=='ActionBoot' and s['PC']==row['address'])
        assert site['ordinary_entry_destination_certificate'] is None
        certificate=dict(range_end_exclusive=[DE,DE+BC],HL=HL,DE=DE,BC=BC,
            proof_family='linear_bootstrap_EXX_and_previous_LDIR_poststate',Entry=0x6000,
            active_register_set=active,original_Entry_code_no_IRQ_and_disjoint_stack_required=True,
            source_destination_accessible_and_self_modification_excluded=True,
            direct_entry_after_prefix_excluded=True,OUT_7FFD_effect_not_emulated=True)
        if DE>=0xC000:
            alias=[DE-0x4000,DE+BC-0x4000]
            assert not watched.intersection(range(*alias))
            certificate['if_bank2_selected_fixed_RAM_alias_range_end_exclusive']=alias
            certificate['unlocked_7FFD_selects_bank7_otherwise_initial_locked_bank']=True
        site['ordinary_entry_destination_certificate']=certificate
        bootstrap_copies.append(dict(PC=row['address'],HL=HL,DE=DE,BC=BC,active_register_set=active))
        state.update(HL=HL+BC,DE=DE+BC,BC=0)
    assert cursor==0x6043 and active==0 and len(bootstrap_copies)==5
    component_groups=[]
    # Проверка непрерывного назначения девяти LDI, пропуски источника не меняют DE.
    for start,end,source_kind in ((0x6A6E,0x6A86,'fixed_9B6F'),(0x6C02,0x6C19,'HL_at_prefix_entry')):
        rows=[r for pc,r in sorted(code['Action'].items()) if start<=pc<end]
        cursor=start;DE=None;source_offset=0;ordinal=0;source_offsets=[];store_PCs=[]
        for row in rows:
            assert row['address']==cursor
            raw=bytes.fromhex(row['hex']);cursor+=len(raw);op=row['operation']
            if op=='LD HL,#9B6F':
                assert raw==bytes.fromhex('216f9b') and source_kind=='fixed_9B6F';continue
            if op=='LD DE,#9B1E':
                assert raw==bytes.fromhex('111e9b') and DE is None;DE=0x9B1E;continue
            if op=='INC HL':
                assert raw==bytes.fromhex('23');source_offset+=1;continue
            assert op=='LDI' and raw==bytes.fromhex('eda0') and DE is not None
            assert DE==0x9B1E+ordinal and DE not in watched
            site=next(s for s in sites if s['region']=='Action' and s['PC']==row['address'])
            assert site['ordinary_entry_destination_certificate'] is None
            site['ordinary_entry_destination_certificate']=dict(range_end_exclusive=[DE,DE+1],
                proof_family='component_prefix_independent_single_LDI',prefix_start=start,
                ordinal=ordinal,source_kind=source_kind,source_offset=source_offset,
                input_BC_unrestricted_and_each_LDI_copies_one_byte=True,
                source_overlap_may_change_values_but_not_destination=True,
                original_contiguous_prefix_code_no_IRQ_and_accessible_RAM_required=True,
                direct_mid_prefix_entry_and_stack_aliases_excluded=True)
            store_PCs.append(row['address']);source_offsets.append(source_offset)
            ordinal+=1;DE+=1;source_offset+=1
        assert cursor==end and ordinal==9 and DE==0x9B27
        assert source_offsets==(list(range(9)) if source_kind=='fixed_9B6F' else [0,1,2,4,5,6,8,9,10])
        component_groups.append(dict(prefix_start=start,end_exclusive=end,store_PCs=store_PCs,
            destination_range_end_exclusive=[0x9B1E,0x9B27],source_kind=source_kind,
            source_offsets=source_offsets,BC_after_rule='(initial_BC-9)&65535'))
    # Проверка шести первых байтов найденной дочерней записи, поле ReuseByte не копируется.
    assert [(pc,code['Action'][pc]['operation']) for pc in (0xEA92,0xEA94,0xEA96)]==[
        (0xEA92,'LD D,IXH'),(0xEA94,'LD E,IXL'),(0xEA96,'EX DE,HL')]
    child=child_DE_writer(code['Action'])
    assert child['entry']==0xEA97 and child['aligned_game_slots_checked']==25
    bases=[0xA100+64*i for i in range(child['aligned_game_slots_checked'])]
    child_copies=[]
    for copy in child['copied_component_bytes']:
        pc=copy['pc'];offset=copy['record_offset'];assert 0<=offset<6
        addresses=[base+offset for base in bases]
        assert not watched.intersection(addresses)
        site=next(s for s in sites if s['region']=='Action' and s['PC']==pc)
        assert site['operation']=='LDI' and site['ordinary_entry_destination_certificate'] is None
        certificate=dict(addresses=addresses,record_offset=offset,
            field_path=f'Components.Component{offset//2}.'+('High' if offset%2 else 'Low'),
            proof_family='large_effect_child_DE_cursor',source_argument='IX+record_offset',
            input_BC_does_not_limit_single_LDI=True,aligned_game_slots=25,
            actual_selected_slot_in_A100_to_A700_step_40_required=True,
            original_prefix_and_child_initialization_code_no_IRQ_required=True,
            source_overlap_may_change_values_but_not_destination=True,
            global_slot_selection_mid_prefix_entries_and_stack_writes_proved=False)
        site['ordinary_entry_destination_certificate']=certificate
        child_copies.append(dict(PC=pc,record_offset=offset,field_path=certificate['field_path']))
    assert [c['record_offset'] for c in child_copies]==list(range(6))
    # Проверка только условной перенесённой копии неиспользуемой временной обёртки.
    temporary=temporary_copy_domains(code['Controls'])
    assert temporary['original_PackedLength']==0 and temporary['zero_BC_copy_bytes']==65536
    temporary_sites=[];fixed_fields=[0xA118+64*i for i in range(27)]
    for fixed in temporary['fixed_non_ClassCode_copies']:
        pc=fixed['pc'];start=fixed['destination'];end=fixed['end_exclusive'];upper=fixed['upper_bank']
        assert not any(start<=a<end for a in fixed_fields)
        if start>=0xC000:
            assert upper in (1,6) and upper!=2
        site=next(s for s in sites if s['region']=='Controls' and s['PC']==pc)
        site['conditional_relocated_copy_domain']=dict(kind='fixed_non_ReuseByte_destination',
            range_end_exclusive=[start,end],upper_bank=upper,
            fixed_relocated_wrapper_and_unlocked_original_paging_no_IRQ_required=True,
            direct_original_banked_Entry_covered=False,global_unused_status_proved=False)
        temporary_sites.append(pc)
    restore_pc=temporary['restoration_pc'];restored=[]
    for address in fixed_fields:
        source=0xC000+(address-0x8C00)
        assert 0xC000<=source<0xF400
        restored.append(dict(ReuseByte_address=address,source_bank=6,source_address=source,
            prior_backup_bank=6,prior_backup_address=source,
            separate_PLAYER_numeric_candidate=address==fixed_fields[-1],
            identity_only_if_prior_backup_and_code_preserved=True))
    site=next(s for s in sites if s['region']=='Controls' and s['PC']==restore_pc)
    site['conditional_relocated_copy_domain']=dict(kind='ReuseByte_restore_from_bank6',
        range_end_exclusive=[0x8C00,0xC000],source_range_end_exclusive=[0xC000,0xF400],
        source_bank=6,restored_fields=restored,
        fixed_relocated_wrapper_original_paging_and_backup_preserved_required=True,
        ordinary_direct_entry_or_real_temporary_module_return_proved=False)
    temporary_sites.append(restore_pc)
    for variable in temporary['variable_copies']:
        pc=variable['pc'];destination=variable['destination'];conditions=[]
        for address in fixed_fields:
            offset=(address-destination)&65535
            threshold=offset+1;assert 0<threshold<65536
            for BC in (0,threshold-1,threshold,65535):
                assert ((BC or 65536)>offset)==(BC==0 or BC>=threshold)
            conditions.append(dict(ReuseByte_address=address,iteration_index=offset,
                separate_PLAYER_numeric_candidate=address==fixed_fields[-1],
                first_nonzero_BC_that_reaches_address=threshold,zero_BC_reaches_address_in_unmodified_loop=True))
        site=next(s for s in sites if s['region']=='Controls' and s['PC']==pc)
        site['conditional_relocated_copy_domain']=dict(kind='variable_length_potential_ReuseByte_copy',
            initial_DE=destination,raw_BC_domain=[0,65535],original_PackedLength=0,
            count_rule='BC if BC!=0 else 65536',fixed_field_conditions=conditions,
            original_opcode_and_control_preserved_for_all_iterations_required=True,
            code_stack_or_saved_length_clobber_may_prevent_completion=True,
            actual_full_zero_count_copy_or_normal_invocation_proved=False)
        temporary_sites.append(pc)
    assert sorted(temporary_sites)==[0xDAF5,0xDB08,0xDB13,0xDB1B,0xDB3B,0xDB58]
    # Проверка девяти позиций копировщика для всех исходных чётных указателей OBJECT3D.
    object_copy=object_copy_domains(code['Action'],disk,entries)
    assert len(object_copy['profiles'])==128 and len(object_copy['sites'])==9
    assert max(p['bytes'] for p in object_copy['profiles'])==238
    assert max(p['end_exclusive'] for p in object_copy['profiles'])==0xA00A
    for copy in object_copy['sites']:
        start=copy['minimum_destination'];end=copy['maximum_destination']+1
        assert not watched.intersection(range(start,end))
        site=next(s for s in sites if s['region']=='Action' and s['PC']==copy['pc'])
        assert site['ordinary_entry_destination_certificate'] is None
        site['ordinary_entry_destination_certificate']=dict(range_end_exclusive=[start,end],
            proof_family='original_OBJECT3D_even_pointer_streams',distinct_destinations=copy['distinct_destinations'],
            original_pointer_table_sha256=object_copy['pointer_table_sha256'],
            original_OBJECT3D_sha256=object_copy['OBJECT3D_sha256'],
            original_Entry_even_index_original_bank4_and_unlocked_paging_required=True,
            original_code_streams_disjoint_stack_and_no_IRQ_required=True,
            incoming_BC_does_not_bound_total_stream=True,variable_LDIR_count_between_2_and_16=True,
            odd_indices_modified_streams_and_arbitrary_internal_entries_excluded=True,
            all_game_callers_preserve_even_index_proved=False)
    # Проверка трёх блочных PC распаковки PANEL на всех отображениях верхнего окна.
    panel=panel_block_writes()
    assert panel['passed'] and panel['CPU_profiles_count']==8
    assert {p['upper_bank'] for p in panel['CPU_profiles']}==set(range(8))
    for pc in (0xAB3C,0xABC0,0xABD9):
        events=[next(e for e in p['block_sites'] if e['PC']==pc) for p in panel['CPU_profiles']]
        assert all(e['executed_writes']>0 for e in events)
        assert all(0<=e['minimum_bank_offset']<=e['maximum_bank_offset']<0x1B00 for e in events)
        assert not {a-0x8000 for a in fixed_fields}.intersection(
            range(min(e['minimum_bank_offset'] for e in events),max(e['maximum_bank_offset'] for e in events)+1))
        site=next(s for s in sites if s['region']=='Action' and s['PC']==pc)
        assert site['ordinary_entry_destination_certificate'] is None
        site['ordinary_entry_destination_certificate']=dict(
            virtual_range_end_exclusive=[0xC000,0xDB00],tested_upper_banks=list(range(8)),
            proof_family='PANEL_three_block_PCs_physical_CPU_writes',
            PANEL_sha256=panel['PANEL_sha256'],source=0xC000,destination=0xC000,
            block_profiles=events,original_PANEL_original_unpacker_fixed_stack_no_IRQ_required=True,
            bank2_alias_range_end_exclusive=[0x8000,0x9B00],
            other_resources_legacy_or_temporary_callers_proved=False,
            DOS_or_whole_game_execution_included=False)
    copy_path=folder/'ReuseByteModelCopyAliasesVerification.json';copy=json.loads(copy_path.read_bytes())
    assert copy['passed'] and copy['cases_count']==128 and copy['ReuseByte_write_cases']==31
    assert copy['original_disk_sha256']==manifest['sha256']
    assert copy['control_flow_sha256']==sha256(inputs['ControlFlow.json']).hexdigest()
    assert copy['source_script_sha256']==sha256((Path(__file__).parent/'CheckActionObjectStreamStorage.py').read_bytes()).hexdigest()
    assert copy['writer_PCs']==[0xAAFC,0xAB0E]
    aliases=[c for c in copy['cases'] if c.get('first_record_ReuseByte_write') is not None]
    assert len(aliases)==31
    for pc in copy['writer_PCs']:
        site=next(s for s in sites if s['region']=='Action' and s['PC']==pc)
        site['existing_conditional_ReuseByte_alias_examples']=[dict(index=c['index'],
            first_write=c['first_record_ReuseByte_write']) for c in aliases
            if c['first_record_ReuseByte_write']['pc']==pc]
        assert site['existing_conditional_ReuseByte_alias_examples']
        site['normal_odd_ModelOffset_provenance_proved']=False
    certified=sum(s['ordinary_entry_destination_certificate'] is not None for s in sites)
    alias_sites=sum(bool(s.get('existing_conditional_ReuseByte_alias_examples')) for s in sites)
    remaining=sum(s['ordinary_entry_destination_certificate'] is None
        and not s.get('existing_conditional_ReuseByte_alias_examples')
        and not s.get('conditional_relocated_copy_domain') for s in sites)
    assert (certified,alias_sites,remaining)==(62,2,0)
    assert certified+len(temporary_sites)+remaining==68
    assert all(s['ordinary_entry_destination_certificate'] is not None for s in sites
               if s.get('existing_conditional_ReuseByte_alias_examples'))
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        decoder_crosscheck_source_sha256=sha256((Path(__file__).parent/'InspectInterfaceFlagAccessors.py').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(inputs['ControlFlow.json']).hexdigest(),
        functions_sha256=sha256(inputs['Functions.json']).hexdigest(),checked_instructions_by_phase=dict(checked),
        instruction_positions=68,operation_counts=dict(counts),
        sites_by_phase={phase:sum(s['region']==phase for s in sites) for phase in phases},
        block_input_port_sites=ports,sites=sites,
        conditional_destination_certificates=certified,sites_with_existing_alias_examples=alias_sites,
        remaining_sites_without_new_certificate_or_alias_examples=remaining,
        bootstrap_EXX_linear_copy_states=bootstrap_copies,
        all_11_ActionBoot_local_destination_domains_checked=True,
        component_copy_prefix_groups=component_groups,
        large_effect_child_component_copies=child_copies,
        child_copy_pointer_checker_sha256=sha256((Path(__file__).parent/'InspectActionClassCodeWriters.py').read_bytes()).hexdigest(),
        conditional_relocated_wrapper_domains=6,
        temporary_module_marked_unused_status_unchanged=True,
        temporary_module_normal_invocation_or_full_execution_proved=False,
        object_copy_original_even_profiles=128,object_copy_distinct_original_streams=95,
        object_copy_maximum_original_even_stream_bytes=238,
        alias_example_sites_overlap_even_index_certificates_outside_conditions=True,
        PANEL_block_domain_checker_sha256=panel['source_script_sha256'],
        PANEL_block_CPU_profiles_count=8,
        existing_alias_report_sha256=sha256(copy_path.read_bytes()).hexdigest(),existing_alias_CPU_report_rerun=False,
        CPU_executed=True,CPU_execution_scope='8_isolated_original_PANEL_profiles_all_upper_banks',
        all_block_writer_entry_contexts_proved=False,
        implicit_stack_generated_code_and_disk_DMA_included=False,
        assembly_executed=False,native_execution=False)


if __name__=='__main__':
    r=inspect()
    (ROOT/'Tools/Disasm/Reports/FlightBlockWritesInspection.json').write_text(
        json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:r[k] for k in ('instruction_positions','operation_counts','conditional_destination_certificates','sites_with_existing_alias_examples','conditional_relocated_wrapper_domains')}))
