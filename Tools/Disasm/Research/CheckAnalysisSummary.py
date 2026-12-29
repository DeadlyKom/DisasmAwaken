"""Сверка актуального остатка по физическим смещениям и именам полей без записи файлов.

Документация: ../../../Docs/ConformancePlan.md#основа-для-оценки-оставшейся-работы
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT/'Tools/Disasm/Reports'


def check_keyboard_bindings(read, disk, starts):
    # одинаковая маска в разных строках проверяет разные клавиши, по одному числу их не различить
    layout = {'RowCapsV':'CapsShift Z X C V', 'RowAG':'A S D F G', 'RowQT':'Q W E R T',
              'Row15':'1 2 3 4 5', 'Row06':'0 9 8 7 6', 'RowPY':'P O I U Y',
              'RowEnterH':'Enter L K J H', 'FirstPort':'Space SymbolShift M N B'}
    const=(ROOT/'Includes/Const/Include.inc').read_text('utf-8')
    def module(name):
        body=const.split('module '+name+'\n',1)[1].split('endmodule',1)[0]
        return {k:int(v,16) for k,v in re.findall(r'^(\w+)\s+equ\s+#([0-9A-F]+)',body,re.M)}
    ports,bits,masks=map(module,('KeyboardConst','KeyBit','KeyMask'))
    assert ports['Input']==254 and ports['SpaceSample']==190
    assert len(bits)==16 and len(masks)==32
    for index,(row,keys) in enumerate(layout.items()):
        assert ports[row]==((255^(1<<index))<<8)|254
        for bit,key in enumerate(keys.split()):
            assert bits.get('Key'+key,bit)==bit and masks.get('Key'+key,1<<bit)==1<<bit
    def source(name):
        return '\n'.join(l.partition(';')[0].strip() for l in
                         (ROOT/'Source'/(name+'.asm')).read_text('utf-8').splitlines())
    def check(row,key,values):
        bit=layout[row].split().index(key)
        assert values['Key'+key]==(bit if values is bits else 1<<bit)
        return bytes((ports[row]>>8,1<<bit))
    inputs=re.findall(r'HIGH\(KeyboardConst\.(\w+)\),\nKeyMask\.Key(\w+)',source('Action/Data/KeyScanInputs'))
    fighters=re.findall(r'KeyboardConst\.(\w+),\nKeyMask\.Key(\w+)',source('ArchiveEngine/Data/Fighters'))
    assert len(inputs)==27 and len(fighters)==28 and inputs[0]==inputs[-1]==('RowAG','S')
    assert {k for _,k in inputs+fighters}=={k[3:] for k in masks}
    raw=b''.join(check(row,key,masks) for row,key in inputs)
    start=starts[17]
    assert disk[start+0x3D4C:start+0x3D82]==raw
    assert disk[start+0x1288:start+0x128A]==bytes.fromhex('c9c0')
    for row,key in fighters:
        check(row,key,masks)
    scanned=[]
    for name in ('ArchiveRun/RunMenu','ArchiveStart/ScanLeftKeys','ArchiveStart/ScanRightKeys','ArchiveStart/HandleBankFrame'):
        active=None
        for line in source(name).splitlines():
            if m:=re.search(r'LD BC, KeyboardConst\.(\w+)',line):
                active=m[1]
            if m:=re.search(r'BIT KeyBit\.Key(\w+), A',line):
                check(active,m[1],bits)
                scanned.append(m[1])
    assert len(scanned)==21 and set(scanned)=={k[3:] for k in bits}
    assert read('ActionKeyDispatchPrefixVerification')['total_cases']==79616
    assert read('FighterKeyboardContractVerification')['cases']==10752
    for kind in ('Start','Run','Engine'):
        assert read('Archive'+kind+'SourceVerification')['passed']


def check_reuse_and_tail(read, digest, disk, starts):
    script = lambda name: sha256(Path(__file__).with_name(name+'.py').read_bytes()).hexdigest()
    original = sha256(disk).hexdigest()
    spawn = read('CargoParentSpawnGatesVerification')
    radar = read('ActionTailRadarAccessVerification')
    sale = read('StationShipSaleListBoundVerification')
    # У старших классов проверка идёт до потери бита 7. Для #94 и #95 адрес задают пиксельные маски.
    loop = read('ControlsRadarLoopVerification')
    assert loop['passed'] and loop['source_sha256'] == script('CheckControlsRadarLoop')
    assert loop['operands']['image_sha256'] == original and loop['operands']['instructions'] == 650
    assert loop['operands']['checked_operands'] == 117 and loop['total_cases'] == 2080
    classes = loop['full_class_selection']
    assert classes['entry'] == 0xE291 and classes['cases'] == 8192 and not classes['real_class_generation_proved']
    assert len({v['rom_sha256'] for v in classes['variants']}) == 2
    for v in classes['variants']:
        assert v['counts']['filtered'] == 32 and v['counts']['mask_pair_as_pointer'] == 256
        assert v['conditional_mask_offsets'] == [i for i in range(48) if i%6 >= 2]
        samples = {(row['class_code'],row['phase']):row['pixel_source'] for row in v['selected_examples']}
        assert samples == {(k,j):base+6*j for k,base in ((0x94,0x4080),(0x95,0x1020)) for j in range(8)}
    paths = read('ActionRecordAccessPathsVerification')
    assert paths['passed'] and paths['original_disk_sha256'] == original
    assert paths['producer_sha256'] == script('CheckActionRecordAccessPaths')
    assert paths['single_instruction_cases'] == 17004 and paths['route_steps'] == 43758
    assert paths['role_aliases'] == {'ActionRecordRole.PlayerMissile': 3, 'ActionRecordRole.CargoAmount': 1,
                                     'ActionRecordRole.AttackThreshold': 5, 'ActionRecordRole.DecayCount': 2}
    step = paths['address_stride']
    assert step['low_inputs_per_reader'] == 256 and step['ordinary_slots'] == 25
    assert step['state_steps'] == [48, 64] and step['cargo_steps'] == [64]
    assert step['physical_tail_bytes'] == 650 and not step['tail_nonuse_proved']
    assert [r['stride'] for r in step['first_cargo_violations']] == list(range(39,64))
    arrival = (ROOT/'Source/Action/ApproachTargetRecordAndResolve.asm').read_text('utf8')
    assert re.search(r'^ +OR FActionRecord[.]StateCode$', arrival, re.M)
    for result in (spawn,radar,sale):
        assert result['passed'] and result['original_disk_sha256'] == original
        assert not result['assembly_executed'] and not result['native_execution']
    assert spawn['control_flow_sha256'] == digest('ControlFlow')
    assert spawn['source_script_sha256'] == script('CheckCargoParentSpawnGates')
    # привязка разряда к физическим байтам с учётом переброски блока по #6000
    defs = (ROOT/'Includes/Const/Include.inc').read_text('utf-8').split('module ActionReuseConst\n')[1].split('endmodule')[0]
    assert re.search(r'^SpawnBlockBit +equ #02 ',defs,re.M)
    assert re.search(r'^SpawnBlockMask +equ #04 ',defs,re.M)
    layout = [(0x7E78,0x3BBB5,'cbd1','FinishSpawnRecord','SET','C'),
              (0xE86B,0x4236B,'ddcb1856','SpawnLinkedClass9Records','BIT','IX'),
              (0xE87A,0x4237A,'ddcb18d6','SpawnLinkedClass9Records','SET','IX'),
              (0xF068,0x42B68,'fdcb1896','HandleSelectedRecordProximity','RES','IY'),
              (0xF1B5,0x42CB5,'ddcb1856','HandleLinkedTargetState','BIT','IX'),
              (0xF2FC,0x42DFC,'ddcb1856','HandleLinkedPhaseState','BIT','IX')]
    action = next(t['instructions'] for t in read('ControlFlow') if t['name']=='Action')
    ins = {t['address']:t for t in action}
    for pc,off,code,name,op,reg in layout:
        assert ins[pc]['slot']==17 and starts[17]+ins[pc]['offset']==off
        assert disk[off:off+len(code)//2].hex() == ins[pc]['hex'] == code
        operand = 'C' if reg=='C' else '('+reg+' + FActionRecord.ReuseByte)'
        source = (ROOT/'Source/Action'/(name+'.asm')).read_text('utf-8')
        assert source.count(op+' ActionReuseConst.SpawnBlockBit, '+operand) == 1
    dispatch = spawn['dispatcher']
    assert dispatch['entry']==0xF729 and dispatch['cases']==2560 and spawn['total_with_dispatch']==3850
    assert [(p['state'], p['target']) for p in dispatch['pointers']]==[(2,0xF138),(5,0xF289),(16,0xF3C8)]
    for p in dispatch['pointers']:
        off = p['disk_offset']
        assert int.from_bytes(disk[off:off+2],'little') == p['target']
    groups = {(g['state'],g['reuse'],g['previous_stream11_calls']):g for g in dispatch['groups'] if g['parent_class']==8}
    for val in (1,5):
        assert groups[2,val,0]['outcomes']=={'state12':256} and groups[2,val,0]['bit_sites']['F1B5']==0
        assert groups[5,val,0]['bit_sites']['F2FC']==216
        assert groups[5,val,0]['outcomes'].get('cargo_call',0)==(216 if val==1 else 0)
    assert groups[2,1,48]['bit_sites']['E87A']==256
    # обращения к хвосту при заданных углах, отдельно с настоящей генерацией ключа и ветвлением
    assert radar['source_map_sha256']==digest('SourceMap') and radar['original_disk_offset']==starts[17]+0x9866
    for key,value in radar['scripts'].items():
        assert script(key[:-3]) == value
    assert radar['bank']==0 and radar['gap_bytes']==1777 and radar['irq_bytes']==41
    assert radar['reads']==radar['writes']==radar['exclusive_end']-radar['first']==1818
    assert (radar['positive_profiles'],radar['control_profiles'],radar['calls_per_profile'])==(3636,16,16)
    assert radar['inc_b_addresses']==list(range(0xF881,0xFF80,256))
    assert radar['generated_sector_keys']=={'3':[0x4B39,0x158C],'4':[0x4B39,0x8C82]}
    assert [r['address'] for r in radar['redirect_tests']]==[0xF866,0xF881,0xFF7F]
    for r in radar['redirect_tests']:
        a = r['address']
        assert r['original']['reads']==[[0x7B61,a,0]] and r['writer']['writes']==[[0x7B61,a,128]]
        assert r['changed']['reads']==[[0x7B61,a,128]] and r['original']['A_at_7B66']==[255]
        assert not r['changed']['A_at_7B66'] and r['changed']['count_writes'][-1]==[0x79A8,127]
    assert not radar['full_game_reachability_proved'] and not radar['original_data_purpose_proved']
    # граница продажи относится только к проверенной ветви и её исходному стеку
    assert sale['script_sha256']==script('CheckStationShipSaleListBound') and not sale['global_upper_bound_proved']
    assert sale['reference_trace_sha256']==read('StationSuffixDrawListVerification')['trace_sha256']
    assert set(sale['candidate_keys'])==set(range(46))-{1} and sale['event_suppressing_keys']==[10,40,43,44]
    assert sale['removed_in_order']==[25,30,26,27,28,29] and sale['max_keys_after_sale']==36
    assert sale['first_SP'] - 816*sale['bytes_per_recursion'] - sale['nested_stack_bytes']==0x3FFD
    assert sale['computed_frames']==817 and sale['conditional_max_list_count']==853
    assert sale['matched_checkpoints']==25 and sale['matched_trace_events']==698
    assert sale['first_unreached_disk_offset']==starts[4]+0x9A8A and sale['remaining_bytes']==1398
    # Три продолжения работают на разных положениях стека IM2, все три читают слово ПЗУ.
    assert sale['selection_by_mouse_ports'] and sale['reached_keys'] == [25, 26, 27]
    assert sale['cpu_rerun'] and len(sale['panel_profiles']) == 3
    rom = (ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    for i, branch in enumerate(sale['panel_profiles']):
        path = branch['screen_path']
        assert branch['index'] == 25+i and branch['remaining_tail_accesses'] == 0
        assert branch['copy_to_page7'] == [['write', 0xCC8E+j, 0xA5D1+2*j] for j in range(3)]
        assert path['frame'] == '8ecc'+(branch['handler']+3).to_bytes(2,'little').hex()+'0ccc0c180ccc'
        assert path['self_calls_before_IM2'] == (152, 2933, 123)[i]
        sp = 0x3FFD - 2*path['self_calls_before_IM2'] - 2
        assert path['resumed_by_ISR'][0] == int.from_bytes(rom[sp:sp+2], 'little') == (0x1028, 0x23E5, 0x7E20)[i]
        assert path['stop'] == (0x11DC, 0x11DC, 0x2078)[i]
        assert path['counts']['steps'] == (1726, 155807, 9357)[i]
        assert path['tail_bank'] == 0 and path['from_address'] == 0xFA8A and not path['remaining_tail_accesses']
    assert path['counts']['7E20'] == 280 and path['counts']['9EED'] == 279
    assert path['resumed_by_ISR'] == [0x7E20, 0x2078]
    assert disk[starts[4]+0x20CB:starts[4]+0x20CE] == bytes.fromhex('320669')


def check_record_roles_and_map(read, digest, disk, starts):
    original = sha256(disk).hexdigest()
    def script(name):
        return sha256(Path(__file__).with_name(name+'.py').read_bytes()).hexdigest()
    # сопоставляем фактические цели с исходным словом и операндом перехода
    scale = read('RecordScaleDispatchVerification')
    loop = read('St11ProjectionLoopVerification')
    overlap = read('MissionOfferTradeOverlapVerification')
    for report, name in ((scale,'CheckRecordScaleDispatch'),(loop,'CheckSt11ProjectionLoop'),
                         (overlap,'CheckMissionOfferTradeOverlap')):
        assert report['passed'] and report['original_disk_sha256']==original
        assert report['producer_sha256']==script(name) and not report['assembly_executed']
    assert scale['control_flow_sha256']==loop['control_flow_sha256']==digest('ControlFlow')
    assert scale['cases']==512 and scale['odd_targets']==57 and scale['odd_alternate_entries']==27
    residue = read('ScaleBank4ResidueVerification')
    assert residue['passed'] and residue['original_disk_sha256']==original
    assert residue['producer_sha256']==script('CheckScaleBank4Residue')
    assert all(script(k)==v for k,v in residue['dependencies'].items())
    assert not residue['original_boot']['CPU_accesses'] and not residue['continuous_gameplay_proved']
    chain=residue['conditional_chain']
    assert chain['flow_sha256']==digest('ControlFlow') and chain['overlaid_starts']==127
    assert chain['counts']==dict(dispatch=137,repeat=54,rom=39,screen=15,stack=10,paired_stack=1)
    assert residue['ranges_sha256']==digest('UnclassifiedRangeReferences')
    assert len(residue['overflows'])==11
    for item in residue['overflows']:
        if item['e'] in (9,10):
            assert item['pushes']==27951 and item['changed']==891 and item['final_pc']==200
            assert len(item['ranges'])==41 and sum(r['size'] for r in item['ranges'])==1777
        else:
            assert item['pairs']==2666 and item['final_bank']==4 and item['final_pc']==0xFFE2
    assert [v['pc'] for v in chain['targets']]==list(range(0xE51F,0xE61F))
    assert all(v['pc']==0xE59F+((6-v['e']+128)%256)-128 for v in chain['targets'])
    assert scale['distinct_overlapping_instructions']==37 and len(scale['rows'])==256
    for i,row in enumerate(scale['rows']):
        assert row['index']==i and row['e']==row['header']>>8
        assert row['shift']==(6-row['e'])&255 and row['target']==0xE59F+(row['shift']^128)-128
    assert scale['rows'][0x29]['period_pc']==[0xE59D] and scale['rows'][0x99]['second_model_index']==0xF2
    assert loop['loop']==[0xE592,0xE595,0xE597,0xE59A,0xE59D]==scale['rows'][0x1D]['period_pc'][1:]+[0xE59D]
    assert loop['no_irq']['turns']==129 and not loop['radar_reached']
    assert all(script(k)==v for k,v in loop['helpers'].items())
    assert [(r['period_T'],r['IRQs']) for r in loop['IRQ_profiles']]==[(69888,256),(70908,256)]
    assert overlap['cases']==8 and overlap['low_byte_sales']==overlap['high_byte_refusals']==4
    assert overlap['same_memory_per_profile'] and not overlap['offer_reseeded_between_deals']
    assert overlap['saved_bytes_verified_at_panel_switch']==512 and overlap['cargo_event_from_press_release']
    assert [p['affected_price_after']-p['affected_price_before'] for p in overlap['profiles']]==[256,0]*4
    assert overlap['reference_sha256']==script('CheckEquipmentRows') and overlap['redraw_window_prepared']
    assert all(p['printed_price']==p['lang_price']==p['affected_price_after'] and p['bitmap_verified']
               and not p['price_table_reloaded'] for p in overlap['profiles'])
    fields = read('OpenFieldReferencesInspection')
    roles = {r['name']:r['offset'] for r in fields['verified_equ_aliases']
             if r['physical_field']=='FActionRecord.Unknown11'}
    expected = {'ActionRecordRole.'+key:n for key,n in (
        ('AttackThreshold',5),('CargoAmount',1),('PlayerMissile',3),('DecayCount',2))}
    assert set(roles)==set(expected) and set(roles.values())=={0x11}
    physical, = (f for f in fields['fields'] if f['structure']=='FActionRecord' and f['field']=='Unknown11')
    ops = [r['code'] for r in physical['instruction_references']]
    assert len(ops)==14 and sum('FActionRecord.Unknown11' in op for op in ops)==3
    assert {key:sum(key in op for op in ops) for key in expected}==expected
    class_use = read('SpawnClassParameterUseVerification')
    assert class_use['passed'] and class_use['original_disk_sha256'] == original
    assert class_use['producer_sha256'] == script('CheckSpawnClassParameterUse')
    assert class_use['cases'] == 2816 and class_use['reads_at_F212'] == 2560
    assert class_use['bypass_at_F6BD'] == 256 and not class_use['simultaneous_stream_phases_proved']
    assert [(p['writer'], p['spawn_class']) for p in class_use['profiles']] == (
        [(0x7DE5, i) for i in range(9)] + [(0x7A61, 6), (0x7A61, 0)])
    assert all(p['F217'] + p['F222'] + p['F6BD'] == 256 for p in class_use['profiles'])
    scheduled = read('ActionScheduledThresholdVerification')
    assert scheduled['passed'] and scheduled['original_disk_sha256'] == original
    assert scheduled['producer_sha256'] == script('CheckActionScheduledThreshold')
    assert (scheduled['writer'], scheduled['reader']) == (0x7A61, 0xF212)
    assert scheduled['scenarios'] == 40960 and scheduled['observed_writes_and_reads'] == 6588
    assert scheduled['accepted_by_group_per_R'] == [6, 0, 0, 428, 2860]
    assert len(scheduled['pairs']) == 80 and scheduled['pairs_with_overlap'] == 37
    assert len(scheduled['bias_boundaries']) == 43 and scheduled['bias_scenarios'] == 172
    assert scheduled['bias_counts'] == dict(primary=86, above=66, attack=18, equal=2)
    assert not scheduled['concurrent_stream_positions_proved'] and not scheduled['full_flight']
    threshold = read('ActionParameterThresholdVerification')
    assert threshold['passed'] and threshold['source_script_sha256']==script('CheckActionParameterThreshold')
    seed = threshold['original']
    assert seed['disk_sha256']==original and disk[0x4D3B0:0x4D3B3]==bytes(seed['coefficient'])==bytes([55,2,1])
    assert [disk[i] for i in seed['template_offsets']]==seed['additions']==[0,0,0,0,60]
    params, debris = threshold['parameters'], threshold['debris']
    assert params['pairs']==80 and params['writer_prefixes']==160 and params['gate_cases']==4480
    assert params['values']==list(range(0x37,0x47))+list(range(0x73,0x83))
    assert params['low_f0_reaches_window_for_all_pairs'] and params['gate_counts']['missile']==2880
    assert not params['attack_and_missile_calls_executed'] and not threshold['all_object_classes_and_all_indirect_pointers_proved']
    assert debris['inherited_byte_preserved_through_second_allocation'] and debris['class_code']==0x14
    assert sum(g['calls']['F729'] for g in debris['groups'])==7168
    assert sum(g['previous_values'] for g in debris['groups'])==768
    assert all(g['field_reads']==g['field_writes']==0 for g in debris['groups'])
    # проверка владельца +#11 при нормальном диспетчере и после изменения счётчика через радар
    owner = read('Class12StateClosureVerification')
    assert owner['passed'] and owner['source_script_sha256']==script('CheckClass12StateClosure')
    assert owner['source']['disk_sha256']==original and owner['source']['flow_sha256']==digest('ControlFlow')
    assert owner['station_checks']['cases']==768 and owner['station_checks']['owner_byte11_accesses']==0
    assert not owner['global_closure_proven'] and len(owner['wide_overlap']['calls'])==11
    pair = read('RadarStationLifetimeVerification')
    assert pair['passed'] and pair['original_disk_sha256']==original and pair['handler_calls']==40
    assert all(script(k)==h for k,h in pair['scripts'].items())
    assert pair['unmodified_count_operand_by_harness'] and not pair['uninterrupted_gameplay_proved']
    driven, idle = pair['control_sequences']
    for seq in (driven,idle):
        assert seq['iterations']==344 and seq['keyboard_scanner_executed'] and not seq['game_frame_sequence']
        assert seq['matrix']==[[18,125,-8],[-121,-1,-3],[11,10,127]]
        assert seq['speeds']==[20,12,4,-4,-12] and seq['products']==[-1,0,-11]
        assert seq['radar']['positions_hex']=='83e081208140828b7e688480'
        scan=seq['radar']['scanner']
        assert scan['reads']==27*344 and scan['targets']['0xc0c9']==scan['targets']['0x7753']==132
        assert scan['targets']['0x76a3']==4 and not seq['angles_speed_matrix_and_count_injected']
    assert driven['angle_hash']==idle['angle_hash'] and driven['radar']['scanner']==idle['radar']['scanner']
    assert driven['gate']==2 and driven['selected']==[0xF57F] and driven['byte11_reads']==[0xF59F] and driven['freed']
    assert idle['gate']==201 and idle['selected']==[0xF51E] and not idle['byte11_reads'] and not idle['freed']
    assert driven['radar']['writes']==[[0x7B60,0x688B,128]]*2 and not idle['radar']['writes']
    direct, control = pair['profiles']
    assert direct['radar']['writes']==[[0x7B60,0x688B,128]]*2 and not control['radar']['writes']
    assert [r['speed'] for r in direct['runs'] if r['released']]==[4,12]
    assert [r['speed'] for r in direct['runs']]==list(range(-20,133,8))
    for a,b in zip(direct['runs'],control['runs'],strict=True):
        assert a['record_before']==b['record_before']==b['record_after_motion']
        assert a['speed']==b['speed'] and a['steps']==b['steps'] and not b['released']
        assert a['byte11_handler_reads']==([[0xF59F,0]] if a['released'] else [])
        if a['released']:
            after=bytes.fromhex(a['record_after_motion'])
            assert (after[10],after[12],after[17],after[18])==(8,0,0,18)
            assert after[15]==(1 if a['speed']==4 else 3)
            assert a['entry']==0xF57F and b['entry']==0xF51E
    # границы страниц Clip и фактические выборки кода из шести физических блоков рисунка
    bounds = read('MapClipMarkerTargetsVerification')
    jumps = read('MapPhase3GeneratedJumpVerification')
    for r,name in ((bounds,'CheckMapClipMarkerTargets'), (jumps,'CheckMapPhase3GeneratedJump')):
        assert r['passed'] and r['original_disk_sha256']==original and r['control_flow_sha256']==digest('ControlFlow')
        assert r['bank']==1 and not r['assembly_executed'] and r['producer_sha256']==script(name)
    assert bounds['indices_checked']==256 and bounds['functions_sha256']==digest('Functions')
    assert bounds['conditional_marker_targets']==[0xCE00,0xCF00,0xD000]
    assert all(digest(n+'Inspection')==value for n,value in bounds['evidence_sha256'].items())
    assert all(script(n)==value for n,value in jumps['helpers'].items())
    assert jumps['decoder_sha256']==sha256((ROOT/'Tools/Disasm/InspectZ80.py').read_bytes()).hexdigest()
    assert jumps['marker_paths']==6 and jumps['map_returns']==10 and not jumps['whole_UI_path_proved']
    assert len(jumps['tails_as_NOP'])==52 and jumps['skipped_JR_NZ_displacement']==0xCF41
    assert jumps['tails_as_operands']==[0xCE41,0xCF11,0xD011,0xD021,0xD041]
    symbols = read('Symbols')
    # Сверка 48 фаз из исходных шести CALL и адресов повторного употребления пропусков.
    stride = read('MapMarkerStrideVerification')
    assert stride['passed'] and stride['original_disk_sha256'] == original
    assert stride['producer_sha256'] == script('CheckMapMarkerStride')
    assert stride['slot'] == 7 and stride['bank'] == 1 and stride['call_sites'] == 6
    assert stride['raster_bits'] == 5376 and stride['gap_bits'] == 768 and stride['paired_bit_trials'] == 6144
    assert stride['original_calls'] == len(stride['scenes']) == 48 and stride['symbolic_draw_paths'] == 729
    assert not stride['other_readers_excluded'] and stride['callers_and_coordinates_prepared']
    gaps = set()
    for case in stride['scenes']:
        phase = f"MapMarkerSprites.{case['name']}.Phase{case['phase']}"
        assert symbols[phase] == case['start'] == case['disk'] - starts[7] + 0xC000
        assert case['last_HL'] == symbols[phase+'.Row6Right'] == case['start'] + 13
        assert case['gap'] == [symbols[phase+'.StrideGap'+str(i)] for i in range(2)]
        assert case['gap'] == [case['start']+14, case['start']+15]
        gaps.update(case['gap'])
    assert sorted(gaps) == stride['offsets'] and len(gaps) == 96
    assert set(jumps['tails_as_NOP'] + jumps['tails_as_operands'] + [0xCF41]) <= gaps
    dis = jumps['disassembly']
    assert len(dis)==369
    assertions = (ROOT/'Source/Files/07_KARTA.inc').read_text('utf-8')
    for key,row in dis.items():
        addr = int(key,16)
        offset = starts[7]+addr-0xC000
        assert row['disk']==offset and symbols[row['field']]==addr
        assert disk[offset:offset+len(row['code'])//2].hex()==row['code']
        if addr in (0xCE00,0xCF00,0xD000,0xD063,0xCF71,0xCEA8,0xCFA6):
            assert "assert "+row['field']+" == #"+key in assertions
    for i,pair in enumerate(jumps['pairs']):
        actual, control = pair['moved'],pair['control']
        assert actual['target']==bounds['conditional_marker_targets'][i%3] and control['target']==0xD779
        assert actual['order_after']=='2300040a' and control['order_after']=='2300050a'
        path = actual['marker']
        assert path['instructions']==len(path['pc_sequence'])==[148,129,136,148,129,139][i]
        assert path['after_SP']==(0x2082 if i%3==2 else 0x7FF0)
        assert path['after_RET']==(0xD210 if i%3==2 else 0xD4DD)
        assert {a for a in path['pc_sequence']}=={int(k,16) for k,v in dis.items() if i in v['scenes']}
        assert path['suppressed_ROM_stores']==([[0xCF0D,0x300,15,1],[0xCF57,0x2200,0xCF00,2],
                                               [0xCF5B,0x1C00,0xCF00,2]] if i%3==1 else [])


def check_port_and_disk_models(read, digest, disk, starts):
    original = sha256(disk).hexdigest()

    def script(name):
        return sha256(Path(__file__).with_name(name+'.py').read_bytes()).hexdigest()

    def model(name, producer='source_sha256', disk_field='disk_sha256'):
        row = read(name+'Verification')
        assert row['passed'] and row[disk_field] == original and row[producer] == script('Check'+name)
        assert not row['assembly_executed'] and not row['native_execution']
        return row

    # связываем команду в экранной копии с операндом в уже перенесённом ядре или в банке 2
    startup = model('StationStartContext', 'source_script_sha256', 'original_disk_sha256')
    assert startup['total_cases'] == 16 and startup['every_target_byte_written_once_per_profile']
    assert startup['TRDOS_calls_substituted'] and not startup['IRQ_executed']
    path_check = read('ModifiedCodePathsVerification')
    registry = read('ModifiedCode')
    assert path_check['passed'] and path_check['records_checked'] == len(registry)
    assert path_check['missing_station_boot_joystick_writer_probe_rejected']
    observed = startup['station_operand_writes']
    stores = [m for m in registry if m['region']=='StationBoot' and m['target_region']=='Station']
    assert len(observed) == len(stores) == path_check['station_boot_fixed_writes_registered'] == 12
    assert len({r['writer'] for r in observed}) == 12 and sum(r['size'] for r in observed) == 15
    station = disk[starts[4]:starts[4]+0xA000]
    for row in observed:
        w, t, size = row['writer'], row['target'], row['size']
        record, = (m for m in stores if m['writer']==w)
        wi = w-0x4000+0x319
        assert 0x400B <= w < 0x42B5 and 0x6322 <= t < 0xC000
        if t < 0x8000:
            assert t+size <= 0x7F8C
            ti, bank = t-0x6322+0x5CE, 5
        else:
            ti, bank = t-0x6000, 2
        assert record['target'] == t and record['size'] == size
        assert record['target_instruction'] == row['target_instruction'] == t-1
        assert record['writer_slot'] == record['target_slot'] == 4 and record['writer_bank'] == 5
        assert record['target_bank'] == row['target_bank'] == bank
        assert wi == record['writer_offset'] == row['writer_disk_offset']-starts[4]
        assert ti == record['target_offset'] == row['target_disk_offset']-starts[4]
        assert station[wi:wi+3] == bytes.fromhex(row['writer_hex']) == bytes([0x32 if size==1 else 0x22])+t.to_bytes(2,'little')
        assert station[ti-1:ti+size].hex() == row['original_code_hex']
        assert int.from_bytes(station[ti:ti+size],'little') == row['before']
        assert len(row['after_by_initial_R']) == 16
        if w == 0x421A:
            assert t == 0x6639 and set(row['after_by_initial_R']) == {0,1}
    # одинаковое число #1F имеет разные роли в пробе и в выборе устройства
    constants = (ROOT/'Includes/Const/Include.inc').read_text('utf-8')
    body = constants.split('module JoystickConst\n',1)[1].split('endmodule',1)[0]
    assert re.findall(r'^(\w+)\s+equ\s+(#\w+)',body,re.M) == [('Input','#1F'),('ProbeMask','#1F')]
    for path, expected in [('StationBoot/StartStation', ['IN A, (JoystickConst.Input)','AND JoystickConst.ProbeMask']),
                           ('Station/PollJoystick', ['IN A, (JoystickConst.Input)'])]:
        code = [s.partition(';')[0].strip() for s in (ROOT/'Source'/(path+'.asm')).read_text('utf8').splitlines()]
        assert [s for s in code if 'JoystickConst.' in s] == expected
    ports = read('AwakenPortDomainsInspection')
    assert ports['passed'] and ports['original_disk_sha256'] == original
    assert ports['producer_sha256'] == script('InspectAwakenPortDomains')
    assert ports['dependencies'] == dict(control_flow=digest('ControlFlow'), music=script('InspectMusicOutputPortDomain'))
    assert ports['synthetic_changes_rejected'] == 4 and not ports['full_disk_IO_graph']
    assert len(ports['sites']) == len({(s['phase'],s['pc']) for s in ports['sites']}) == 135
    assert [(s['pc'],s['offset']) for s in ports['sites'] if s['low']==31] == [(0x4209,0x522),(0x663C,0x8E8)]
    assert ports['legacy_conditional_OUT']['conditional_FDC_low_counts'] == {str(n):256 for n in (31,63,95,127,255)}
    assert station[0x522:0x526].hex() == 'db1fe61f' and station[0x8E8:0x8EA].hex() == 'db1f'
    joy = model('JoystickPortDispatch')
    assert joy['station_sha256'] == sha256(station).hexdigest() and joy['original_setting'] == station[0x39B0] == 128
    assert joy['early_returns'] == 31744 and joy['polls'] == 33792 and joy['equal_probe_setting_cases'] == 65536
    assert joy['original_setting_independent_polls'] == 2048 and not joy['destination_executed']
    # определяем слова независимо от трассы по байтам из STATIONF, включая соседний код
    offsets = {((j & 0x4F)<<1) | (j>>7) for j in range(256)}
    words = {k:int.from_bytes(station[0x99A+k:0x99C+k],'little') for k in offsets}
    assert len(words) == joy['distinct_words'] == 64 and len(set(words.values())) == joy['distinct_targets'] == 50
    page = {}
    for j in range(256):
        k = ((j & 0x4F)<<1) | (j>>7)
        if words[k] >> 8 == 0x3D:
            page[str(j)] = [0x66EE+k, words[k]]
    assert joy['entry_page_3D'] == page and len(page) == 8
    landing = model('JoystickRomLanding')
    assert landing['dispatch_sha256'] == digest('JoystickPortDispatchVerification')
    assert landing['completed_frames'] == 7 and landing['model_frame_ticks'] == 69888
    assert landing['independent_samples'] == 8 and landing['nested_suppressed_controls'] == 4
    paths = landing['rows']
    assert Counter((v['samples'][0],v['nested_enabled']) for v in paths) == Counter(
        (int(j),enabled) for j,(_,target) in page.items() for enabled in ([True,False] if target==0x3DD8 else [True]))
    for v in paths:
        assert v['target'] == page[str(v['samples'][0])][1] and v['new_sector_attempts'] == 0
        nested = v['target']==0x3DD8 and v['nested_enabled']
        if nested:
            assert v['samples'][1:] == [0] and v['nested']['stack'] == 0x9C27
            assert v['overwrites'] == [[0x65B0,0x3E01,0x6585],[0x63F1,0x6585,0]]
            assert (v['final_PC'],v['final_SP']) == (0,0x9C29)
        else:
            assert v['nested'] is None and not v['overwrites']
            assert (v['final_PC'],v['final_SP']) == (0x9B0F,0x9C2D)
            if v['target']==0x3D67:
                assert v['LDDR_count'] == 257
            else:
                assert v['delay_inner_steps'] == 80*255
    # одна и та же пара ПЗУ для трёх моделей, с разными начальными условиями
    saved = model('RepeatedSaveSlotDosRom','producer_sha256','original_disk_sha256')
    deleted = model('DeletedXTimeBasicEntry')
    for key, name in [('basic_rom_sha256','vendor/skoolkit-10.1/skoolkit/resources/128-1.rom'),
                      ('dos_rom_sha256','Runtime/Unreal/rom/trdos504t.rom')]:
        assert saved[key] == landing[key] == deleted[key] == sha256((ROOT/'Tools/Disasm/Research'/name).read_bytes()).hexdigest()
    assert saved['writes_in_memory_only'] and saved['same_CPU_controller_disk_and_sysvars_within_chain']
    assert not saved['row_FF_from_mouse_proved'] and not saved['synthetic_headers_from_game_proved']
    assert saved['total_transfers'] == 4*saved['repeated_chains']+2*saved['synthetic_control_chains'] == 216
    assert saved['repeated_chains'] == sum(r['chains'] for r in saved['repeated_profiles']) == 48
    for name, value in saved['model_sha256'].items():
        assert value == script(Path(name).stem)
    for row in saved['repeated_profiles']:
        assert row['first_zero'] == {'SAVE5':0,'pattern':44}.get(row['source'],1)
        assert row['last_LOAD_reads'] == [[0,1],[0,16],[0,1],[0,2]]
    headers = saved['synthetic_headers']
    assert sorted((v['coordinates_from'],v['position']) for v in headers) == [(n,p) for n in range(44,48) for p in range(3)]
    for v in headers:
        n, p = v['coordinates_from'], v['position']
        offset = 256*(16*disk[16*n+15]+disk[16*n+14])
        assert v['descriptor_index'] == (p if p < 2 else 255) and v['data_offset'] == (offset if p < 2 else 0)
    assert deleted['conditional_RUN'] and deleted['fixture_changes'] == [[0,1,90]] and disk[0] == 1
    assert deleted['fixture_sha256'] == sha256(b'Z'+disk[1:]).hexdigest()
    assert deleted['sector_count'] == 38 and deleted['accepted_im1'] == 66
    assert deleted['checkpoints'][-1] == [0x6000,0x5FE4,0x5D7D,43]
    assert not deleted['expanded_application_executed'] and deleted['decoded_bytes'] == 40960
    assert deleted['decoded_sha256'] == read('DeletedXTimeArchiveVerification')['decoded_sha256']


def check_action_and_station(read, digest, verification, storage, instructions):
    # Расхождение полей может скрываться за одинаковым числом процедур и суммой длин.
    assert verification['station_text'] == {
        'SubscriberSystemRows': dict(fields=34, labels=34, bytes=382),
        'FuelAndDeliveryLabels': dict(fields=7, labels=8, bytes=76)}
    assert verification['slot_menu'] == {
        'SaveSlotLabels': dict(rows=5, bytes=60, first=0xDE53, last_control=10),
        'LoadSlotLabels': dict(rows=5, bytes=60, first=0xDE8F, last_control=10)}
    # все семь потоков из одного и того же STATIONF, без двойного учёта исходных двоичных копий
    texts = verification['panel_records']
    assert sum(x['records'] for x in texts.values()) == 109
    assert sum(x['bytes'] for x in texts.values()) + sum(x['bytes'] for x in verification['slot_menu'].values()) == 5015
    panels = read('SaveSlotPanelsVerification')
    assert panels['passed'] and panels['five_physical_labels_each'] and panels['independent_all_body_bitmap_and_text_status']
    secondary = read('SecondaryEquipmentRowsVerification')
    assert secondary['passed'] and secondary['original_text_cases'] == 121
    assert secondary['physical_secondary_bases'][-1] == read('Symbols')['FuelAndDelivery.Entry'] == 0xF066
    # Пересчёт прямых целей и их физических соседей, включая различие #AE15 на станции и в полёте.
    import CheckActionEntryReferences as entry_refs
    original = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    entries = read('ActionEntryReferences')
    assert entries['passed'] and entries['image_sha256'] == storage['original_sha256'] == sha256(original).hexdigest()
    starts = [(original[16*s+15]*16 + original[16*s+14])*256 for s in range(original[0x8E4])]
    sizes = [original[16*s+13]*256 for s in range(len(starts))]
    check_keyboard_bindings(read, original, starts)
    check_port_and_disk_models(read, digest, original, starts)
    # первое и второе ограничения обратного поиска при смещении от начала списка
    order = read('OrderSecondStopVerification')
    assert order['passed'] and order['original_disk_sha256'] == storage['original_sha256']
    for key, name in [('producer_sha256','CheckOrderSecondStop'),('panel_model_sha256','CheckEquipmentNewsOrderWrites'),
                      ('panel_helper_sha256','CheckEquipmentSavedTail')]:
        assert order[key] == sha256(Path(__file__).with_name(name+'.py').read_bytes()).hexdigest()
    assert order['keyboard_row_mask_address'] == 0x95F0+2*95 and order['original_mask'] == original[starts[4]+0x36AE] == 191
    assert order['station_address'] == 0x988E+95 and order['level_domain_counts'] == [16]*16
    assert order['purchase_M08'] == order['sale_M09'] == order['equal_threshold_M13'] == 16
    assert not order['consecutive_gameplay_proved'] and not order['order_delivery_role_proved']
    scan = order['scan']
    assert scan['reader_PC'] == 0xCA01 and scan['cursor_starts'] == 10 and scan['cursor_after_clamp'] == 0x993D
    assert scan['prepared_counter_7F_stops_at_98F2'] == 10*127 and scan['prepared_counter_7F_stops_at_98ED'] == 10*129
    assert scan['changed_second_byte_controls_at_98E8'] == 129 and not scan['full_scan_or_render_executed']
    steps = (ROOT/'Source/Map/RefreshSecondaryPointOrder.asm').read_text('utf8')
    assert [s.split(';')[0].strip() for s in steps.splitlines() if 'FStoredMapPoint' in s.partition(';')[0]] == [
        'LD BC, -FStoredMapPoint','LD DE, FStoredMapPoint','ADD A, FStoredMapPoint']
    check_reuse_and_tail(read, digest, original, starts)
    check_record_roles_and_map(read, digest, original, starts)
    actual = entry_refs.code_check(original, starts)
    actual['word_hits'] = entry_refs.disk_check(original, starts, sizes)
    assert json.loads(json.dumps(actual)) == {key:entries[key] for key in actual}
    assert entries['instructions'] == instructions and not entries['unused_proved']
    assert entries['producer_sha256'] == sha256(Path(entry_refs.__file__).read_bytes()).hexdigest()
    indirect = entries['indirect']
    assert not indirect['matches'] and not indirect['all_register_values_and_returns_exhausted']
    assert all(digest(name)==value for name,value in indirect['inputs'].items())
    assert len(indirect['branch_operands'])==33 and indirect['keyboard_steps']==27
    assert sum(map(len,indirect['jump_sites'].values()))==21
    assert all(not any(lo<=pc<hi for lo,hi,*_ in entry_refs.RANGES)
               for group in indirect['checked_targets'].values() for pc in group)
    delta = read('ActionDeltaRatioVerification')
    assert delta['passed'] and delta['entry_AE24']['checked_cases'] == delta['total_cases'] == 8192
    assert delta['start_pc'] == 'AE15' and not delta['game_caller_executed']
    # Подготовленные сценарии отделены от обычного ввода и не убирают открытые поля.
    for name, key in [('St11RecordHeaders','source_sha256'), ('WideMotionPlayerIndexAlias','producer_sha256')]:
        witness = read(name+'Verification')
        assert witness['passed'] and witness['original_disk_sha256'] == entries['image_sha256']
        assert witness[key] == sha256(Path(__file__).with_name('Check'+name+'.py').read_bytes()).hexdigest()
    launches = read('St11RecordHeadersVerification')['launched']
    assert len(launches) == 4 and {(x['player'], x['preferred']) for x in launches} == {(0,0),(0,1),(1,0),(1,1)}
    for launch in launches:
        origin = launch['player']
        assert launch['field_writes'][0] == [0x6124,0xA2D1,origin]
        assert [(v['phase'],v['vertices'],v['displacement']) for v in launch['copies']] == [
            (0xA7,2,6-origin),(0xA9,origin,6)]
    # каждый положительный код дополнительно участвует ровно в одной из трёх координатных пар
    overlap = read('MapMarkerCoordinateOverlapVerification')
    assert overlap['passed'] and overlap['original_disk_sha256'] == storage['original_sha256']
    assert overlap['script_sha256'] == sha256(Path(__file__).with_name('CheckMapMarkerCoordinateOverlap.py').read_bytes()).hexdigest()
    for helper, value in overlap['helpers'].items():
        assert sha256(Path(__file__).with_name(helper).read_bytes()).hexdigest() == value
    assert overlap['prepared_count'] == 44 and overlap['steps'] == [-1, -32, -1]
    # исходный базис и скорость меняют только команды игры
    turn = overlap['orientation']
    assert turn['initial_IY'] == 0xA600 and turn['final_IY'] == 0xF5A2
    assert turn['page_switches'] == 72 and len(turn['controls']) == 36
    assert turn['speed_values'] == list(range(20, 133, 8)) and not turn['assigned_speed_or_coefficients']
    assert turn['coefficients'] == [-1, -125, -4] and turn['motion_components'] == [-1, -128, -4]
    assert overlap['orientation_from_handlers'] and not overlap['orientation_from_keyboard_in_full_game_proved']
    assert not overlap['ordinary_count_reachability_proved'] and not overlap['marker_entity_names_proved']
    # из загруженного полёта поступает единица, расширенная длина задана отдельно
    docked = overlap['docking_profile']
    assert (docked['original_count'], docked['prepared_count']) == (1, 44)
    assert docked['station_interrupts'] and docked['map_opened_by_mouse'] and docked['file_reads_substituted']
    assert [v['speed'] for v in docked['stages']] == [124,132]
    assert sum(v['passes'] * v['steps'][1] for v in docked['stages']) == -32 * 1026
    seen = docked['observed']
    assert seen['irq_entries'] == 52 and seen['view'] == 'a91e384b9860'
    assert seen['codes'] == '0000030501010305010140010180' and seen['end_address'] == 0x99B0
    assert seen['skipped_by_high_byte'] == len(seen['calls']) == 11 and seen['diamond_reads'] == 0
    assert len(seen['reads']) == 58 and [r['key'] for r in seen['calls'][-3:]] == [0x99A3,0x99A7,0x99AB]
    assert {(s['passes'], s['sector']) for s in overlap['snapshots']} == {
        (n, sector) for n in (1025, 1026) for sector in (None, 0, 1)}
    assert all(s['marker_calls'] == 11 and s['code_and_key_reads'] == 58 for s in overlap['snapshots'])
    symbols = read('Symbols')
    slot = original[4*16:5*16]
    origin = 256 * (16 * slot[15] + slot[14])
    for i, pair in zip(range(2, 10), overlap['positive_code_controls'], strict=True):
        assert pair['index'] == i and pair['marker_index'] == 10 + i//4
        assert pair['station_address'] == symbols[f'MapAuxiliaryCodes.State.Unknown{i:02}'] == 0x99A3 + i
        assert pair['disk_offset'] == origin + pair['station_address'] - 0x6000
        assert pair['action_address'] == symbols['ActionContextMapAndOptions.Codes00'] + i
        assert pair['read_pc'] == 0xC109 + 3*(i%4)
        assert pair['coordinate_difference'] == [[256,0],[0,256],[1,0],[0,1]][i%4]
        assert pair['before']['resource_reads'] == 14 and pair['after']['resource_reads'] == (0 if i%4 < 2 else 14)
    motion = read('WideMotionPlayerIndexAliasVerification')['motion_and_docking']
    assert not motion['actual_game_reachability'] and motion['trade_events_and_selected_row_prepared']
    assert (len(motion['offer_profiles']),len(motion['trade_profiles'])) == (22,9)
    observed_bytes = {a for row in motion['offer_profiles'] for a,_ in row['reads']}
    assert observed_bytes == {0x98B4,0x98B5,0x98B9,0x98BA}
    for row in motion['trade_profiles']:
        assert [tx['event'] for tx in row['trade']] == [2,1]
        observed_bytes.update(a for tx in row['trade'] for _,a,_ in tx['reads'] if 0x98B4<=a<0x98BC)
    assert sorted(observed_bytes) == motion['offer_bytes_read'] == list(range(0x98B4,0x98BC))
    # Сверка меток, реальных срезов и разрешающих байтов отдельно от достижимости команды ПЗУ.
    from InspectActionTailNoiseReachability import verify_noise_layout
    layout = read('ActionTailPhysicalPartitionInspection')
    rom = read('ActionTailRomCaseOperandsVerification')
    assert layout['source_map_sha256'] == digest('SourceMap')
    assert rom['candidate_inventory_sha256'] == digest('ActionTailNoiseReachabilityInspection')
    assert rom['original_game_operands']['control_flow_sha256'] == digest('ControlFlow')
    assert layout['original_disk_sha256'] == rom['original_disk_sha256'] == storage['original_sha256']
    assert layout['passed'] and rom['passed'] and rom['total_cases'] == 49152
    irq = layout['IRQ_boundaries']
    seeds = {int(k):v for k,v in irq['initial_R_to_IY'].items()}
    hits = {int(k):{int(d):rs for d,rs in v.items()} for k,v in irq['R_by_address_and_IY_offset'].items()}
    labels = verify_noise_layout(layout['parts'],seeds,hits,(ROOT/'Source/Files/17_ACTION.inc').read_text('utf-8'),
                                 (ROOT/'Includes/Const/Include.inc').read_text('utf-8'))
    assert labels == irq['physical_labels']
    pairs = {(labels['Flags'+name[4:]],addr) for name,addr in irq['conditional_labels_in_gaps'].items()}
    assert len(pairs) == 12 and pairs == {(p['keyboard_flag_address'],p['case_bit_address']) for p in rom['pairs']}


def check_resource_examples(table, groups, assigned):
    # пять строк обзора должны совпадать со своими физическими областями на диске
    names = ('bank_screen_strips', 'scene1_pixel_planes', 'embedded_author_notes',
             'allocated_sector_suffixes', 'news_and_order_records')
    by_name = {item['name']:item for item in groups}
    assert len(by_name) == len(groups)
    lines = table.split('| Группа | Байтов |', 1)[1].split('В пяти показанных группах', 1)[0]
    rows = [line.split('|')[2].strip() for line in lines.splitlines() if line.startswith('| [')]
    assert len(rows) == len(names)
    example = set()
    for name, number in zip(names, rows):
        item = by_name[name]
        positions = {start + offset for block in item['original_disk_ranges']
                     for start in (block['disk_offset'],) for offset in range(block['bytes'])}
        assert len(positions) == int(number) == item['physical_bytes']
        assert positions <= assigned and example.isdisjoint(positions)
        example.update(positions)
    # остаток учитывает только те группы и адреса, которые не вошли в обзор
    rest = set(by_name).difference(names)
    assert len(assigned - example) == sum(by_name[k]['physical_bytes'] for k in rest)
    assert f"В пяти показанных группах {len(example)} байтов из общего объёма {len(assigned)} байт." in table
    assert f"Остальные {len(rest)} групп занимают {len(assigned - example)} байт." in table


def inspect():
    def raw(name):
        return (REPORTS/(name+'.json')).read_bytes()

    def read(name):
        return json.loads(raw(name))

    def digest(name):
        return sha256(raw(name)).hexdigest()

    from CheckFunctionBindings import check_functions
    bindings = check_functions()
    source_map = read('SourceMap')
    functions = read('Functions')
    verification = read('SourceVerification')
    audit = read('ConformanceAudit')
    inventory = read('Inventory')
    counts, lengths = Counter(), Counter()
    for row in source_map:
        counts[row['kind']] += 1
        lengths[row['kind']] += row['length']
    assert counts == inventory['ranges_by_kind'] and lengths == inventory['physical_bytes_by_kind']
    # Сверяем также границы процедур, чтобы одинаковое число файлов не скрыло замену одного тела другим.
    mapped = Counter((r['slot'], r['path'], r['offset'], r['length']) for r in source_map if r['kind']=='code')
    described = Counter((r['slot'], r['path'], r['offset'], r['end_offset']-r['offset']) for r in functions)
    assert mapped == described and len(functions) == inventory['fragments'] == audit['registered_functions']
    assert Counter(f['semantic_status'] for f in functions) == Counter(
        described=inventory['described'], unknown=inventory['unknown'])
    instructions = sum(len(area['instructions']) for area in read('ControlFlow'))
    assert verification['passed'] and instructions == verification['instruction_count'] == inventory['instructions']
    assert (bindings['functions'],bindings['instructions'])==(len(functions),instructions)
    assert verification['covered_bytes'] == lengths.total()
    assert not audit['findings']

    fields = read('OpenFieldReferencesInspection')
    field_names = {(f['structure'], f['field']) for f in fields['fields']}
    assert field_names == {(f['structure'], f['field']) for f in audit['structure_fields_with_unresolved_annotations']}
    assert len(field_names) == fields['open_fields'] == len(fields['fields'])
    by_type = Counter(name for name, _ in field_names)
    assert by_type == audit['structure_unresolved_annotation_counts']
    observed = read('OpenFieldCoverageInspection')
    assert observed['passed'] and observed['inputs']['OpenFieldReferencesInspection.json'] == digest('OpenFieldReferencesInspection')
    assert {e['field'] for e in observed['fields']} == {'.'.join(pair) for pair in field_names}
    groups = read('ResourceSemanticLimits')
    ranges = read('UnclassifiedRangeReferences')
    storage = fields['original_storage']
    check_action_and_station(read, digest, verification, storage, instructions)
    for report in (groups, ranges, storage):
        assert report['source_map_sha256'] == digest('SourceMap')
    assert groups['passed'] and ranges['passed']
    # Объединяем адреса оригинального диска, включая семь физических копий одного смещения сохранения.
    def offsets(rows, base, size):
        physical = set()
        for row in rows:
            addresses = range(row[base], row[base]+row[size])
            assert physical.isdisjoint(addresses)
            physical.update(addresses)
        return physical

    assigned = offsets((r for group in groups['groups'] for r in group['original_disk_ranges']), 'disk_offset', 'bytes')
    pending = offsets(ranges['entries'], 'original_disk_offset', 'length')
    bound = {p for f in fields['fields'] for row in f['disk_instances']
             for p in range(row['disk_offset'], row['disk_offset']+row['width'])}
    assert pending.isdisjoint(assigned | bound)
    assert len(pending) == ranges['unclassified_bytes'] == lengths['unclassified']
    assert len(assigned) == groups['classified_format_or_extent_bytes_with_unproved_game_use']
    assert len(bound) == storage['unique_bound_disk_bytes']
    union = storage['open_storage_union']
    assert len(bound & assigned) == union['field_bytes_in_resources']
    assert len(pending | assigned | bound) == union['unique_disk_bytes']
    assert counts['unclassified'] == len(ranges['entries']) == ranges['ranges']
    assert len(groups['groups']) == groups['groups_with_unproved_game_use']
    per_slot = Counter()
    for row in ranges['entries']:
        per_slot[row['slot']] += row['length']
    routes = read('LoadFileRangeCoverageInspection')['open_storage_routes']
    for report, expected in routes['report_sha256'].items():
        assert digest(report) == expected
    assert sum(routes['all_unique_bytes'].values()) == union['unique_disk_bytes']

    def document(name):
        return re.sub(r'(\d)[ \u00a0\u202f](?=\d{3}\b)', r'\1', (ROOT/name).read_text('utf-8'))

    # Проверяем одну разметку для действующих профилей до и после переноса ядра.
    initial = read('UnclassifiedInitialAccessesCurrent')
    relocated = read('RelocatedUnclassifiedAccesses')
    for data in (initial, relocated):
        assert data['passed'] and data['source_map_sha256'] == digest('SourceMap')
    assert initial['original_disk_sha256'] == storage['original_sha256']
    assert relocated['real_core_relocations_verified']
    for name, key in (('CheckUnclassifiedInitialAccesses', 'producer_sha256'),
                      ('TraceFlight', 'trace_harness_sha256'), ('CheckInitialZeroTailAccesses', 'CPU_observer_sha256')):
        assert initial[key] == sha256(Path(__file__).with_name(name+'.py').read_bytes()).hexdigest()
    control = initial['cargo_scale_control']
    assert (control['first_address'], control['code_bank'], control['pc'], control['reads']) == (0x94FA, 6, 0xC88F, 30)
    assert Counter(bytes.fromhex(control['initial_codes'])) == Counter({0: 21, 1: 3, 2: 6})
    tables = document('Docs/UnclassifiedRanges.md')
    assert f"Число диапазонов {len(ranges['entries'])}, объём {len(pending)} " in tables
    section = tables.split('## Начальные обращения при текущей разметке', 1)[1].split('\n## ', 1)[0]
    assert digest('SourceMap') in section
    for slot, profile, caption in ((4, 'station', 'STATIONF, начало #6300'), (17, 'flight', 'ACTION, начало #6000')):
        rows = [item for item in ranges['entries'] if item['slot'] == slot]
        byte_count = sum(item['length'] for item in rows)
        start, end = initial['profiles'][profile], relocated['profiles'][profile]
        assert start['frame_entries'] == end['frame_entries']
        assert start['checked_bytes'] == end['watched_addresses'] == byte_count
        assert start['checked_ranges'] == len(rows) and not start['touched_ranges'] and not end['accesses']
        assert f"| {caption} | {start['frame_entries']} | {len(rows)} | {byte_count} | 0 |" in section
    assert set(per_slot) == {4, 17}
    assert f"все {len(ranges['entries'])} диапазона, {len(pending)} " in section
    # Проверка каждого из двух станционных байтов и шести дисковых копий по полному физическому адресу.
    copies = ranges['classified_equipment_copies']
    group, = (g for g in groups['groups'] if g['name'] == 'station_conditional_equipment_quantity')
    assert group['equipment_proof_sha256'] == digest('EquipmentSavedTailVerification')
    physical = {(c['slot'], c['file_offset'], c['disk_offset']) for c in group['original_disk_ranges']}
    assert copies['physical_ranges'] == len(physical) == 14
    assert {row['save_offset'] for row in copies['records']} == {0xCC, 0xCE}
    assert {(c['slot'], c['file_offset'], c['disk_offset']) for row in copies['records']
            for c in row['copies']} == physical
    assert {(c['slot'], c['offset'], c['disk_offset']) for c in read('EquipmentSavedTailVerification')['copies']} == physical

    # После изменения разметки повторяем сверку шести слотов и трёх операций переноса на каждый слот.
    layout = read('SavedStateLayoutVerification')
    transfer = read('SavedUnknownByteTransfersVerification')
    for evidence in (layout, transfer):
        assert evidence['passed'] and evidence['source_map_sha256'] == digest('SourceMap')
        assert evidence['original_disk_sha256'] == storage['original_sha256']
    assert layout['compared_published_sources'] and layout['unclassified_bytes_per_slot'] == 0
    assert layout['total_cases'] == transfer['SAVE_files_checked'] == 6
    assert transfer['ROM_transfers_executed'] == transfer['quantity_ranges_checked'] == 18
    assert transfer['quantity_physical_bytes_checked'] == 24 and transfer['original_disk_file_unchanged']
    assert transfer['producer_sha256'] == sha256(Path(__file__).with_name('CheckSavedUnknownByteTransfers.py').read_bytes()).hexdigest()
    for helper, checksum in transfer['helper_sha256'].items():
        assert sha256(Path(__file__).with_name(helper).read_bytes()).hexdigest() == checksum
    assert {s['slot'] for s in layout['slots']} == {s['slot'] for s in transfer['profiles']} == set(range(11, 17))
    for slot in transfer['profiles']:
        assert slot['full_512_byte_block_verified']
        assert [f['file_offset'] for f in slot['quantity_alias_bytes']] == [0xC9, 0xCA, 0xCC, 0xCE]
        assert all(f['original'] == f['loaded'] and f['stored'] == f['reloaded'] for f in slot['quantity_alias_bytes'])

    # Сверяем временную модель с тем же набором сделок, без переноса условного IRQ в обычные кадры.
    timing = read('EquipmentHoverTimingVerification')
    assert timing['passed'] and timing['original_disk_sha256'] == storage['original_sha256']
    assert timing['comparison_profiles_sha256'] == group['equipment_proof_sha256']
    assert timing['producer_sha256'] == sha256(Path(__file__).with_name('CheckEquipmentHoverTiming.py').read_bytes()).hexdigest()
    assert not timing['forced_interrupts_during_measurement'] and not timing['watched_offer_and_tail_accesses']
    assert len(timing['samples']) == 11 and timing['additional_frames'] == 106
    assert all(row['first_T'] < row['previous_row_T'] < row['second_T'] and
               row['second_T'] - row['first_T'] == 7084 and row['pointer_Y'] == [28, 28] and
               row['next_pointer_Y'] == 26 and row['selected'] == 0 for row in timing['samples'])

    # В план входят исторические строки. Сверяем только последнюю строку сравнительной таблицы.
    plan = document('Docs/ConformancePlan.md')
    # В таблице каждой структуре должна соответствовать ровно одна строка с фактическим числом полей.
    current = plan.split('## Текущие открытые группы полей', 1)[1].split('Всего ', 1)[0]
    rows = re.findall(r'^\| (F\w+) \| (\d+) \|', current, re.M)
    assert len(rows) == len(by_type) and {k:int(n) for k,n in rows} == by_type
    number = len(field_names)
    noun = 'полей'
    if number % 100 not in (11, 12, 13, 14):
        if number % 10 == 1:
            noun = 'поле'
        elif number % 10 in (2, 3, 4):
            noun = 'поля'
    assert f"Всего {number} {noun} в {len(by_type)} структурах." in plan
    assert re.search(rf"для {len(field_names)} полей сохранен[аоы] {storage['bound_disk_instances']} ", plan)
    assert f"Найдено {fields['named_instruction_references']} именованных упоминаний" in plan
    last = plan.split('### Основа для оценки оставшейся работы', 1)[1].split('Из исходных', 1)[0]
    latest = [s for s in last.splitlines() if s.startswith('| ')][-1]
    assert [int(v) for v in re.findall(r'\d+', latest.split('|', 2)[2])] == [
        len(field_names), counts['unclassified'], len(pending), len(groups['groups']), len(assigned)]
    summary = document('README.md').split('## Текущее состояние', 1)[1].split('## ', 1)[0]
    assert f'В {len(field_names)} полях из {len(by_type)} структур' in summary
    assert f"В {counts['unclassified']} неразмеченных диапазонах остаётся {len(pending)} " in summary
    assert f"перечисляет {len(groups['groups'])} группы" in summary
    assert list(map(int, re.findall(r'\d+', summary.split('В их числе ', 1)[1].split('.', 1)[0]))) == [
        per_slot[17], per_slot[4]]
    validation = document('Docs/Validation.md').split('## Наблюдение открытых полей', 1)[0]
    for key in (instructions, len(functions), lengths.total(), len(pending), len(assigned),
                audit['comment_case_checked'], audit['right_comment_columns_checked']):
        assert re.search(rf'\b{key}\b', validation), key
    assert f"в текущем аудите {number} {noun}" in validation
    file_counts = re.search(r'В проверку вошли (\d+) текстов\S+ файл\S* и (\d+) бинарн\S+ файл', validation)
    assert file_counts and tuple(map(int, file_counts.groups())) == (audit['included_text_files'], audit['included_binary_files'])
    # В основной статистике наблюдений нет контрольных чтений уже разобранных полей.
    for key, profile in observed['profiles'].items():
        if key == 'Save':
            continue
        data = [profile[k] for k in ('fields','bindings','original_bytes','watched_bytes','reads','writes')]
        assert f"CheckOpenField{key}.py) | " + ' | '.join(map(str, data)) + ' |' in plan
    table = document('Docs/ResourceSemanticLimits.md')
    parts = sum(len(g['original_disk_ranges']) for g in groups['groups'])
    assert parts == groups['original_disjoint_ranges_checked'] and f'У {parts} исходных диапазонов' in table
    # сверка знаменателей для процентов, каждый отмеченный байт или слово входит в число простых полей
    simple = audit['physical_primitive_structure_fields_alignment_checked']
    lines = {path:(ROOT/path).read_text('utf8').splitlines() for path in {f['path'] for f in fields['fields']}}
    for f in fields['fields']:
        source = lines[f['path']][f['line']-1].split(';')[0]
        assert re.match(re.escape(f['field'])+r'\s+(?:db|dw|ds|text)\b',source,re.I)
    total = verification['covered_bytes']
    for count, denominator in ((simple-number,simple),(total-len(pending),total)):
        fraction = format(100*count/denominator,'.2f').replace('.',',')
        assert f'{count} из {denominator}' in plan and fraction+' %' in plan
    check_resource_examples(table, groups['groups'], assigned)
    assert f"| Всего | {len(assigned)} | {len(bound)} | {len(pending)} | {len(bound & assigned)} | {union['unique_disk_bytes']} |" in table
    return dict(functions=len(functions), instructions=instructions, fields=len(field_names), structures=len(by_type),
                ranges=ranges['ranges'], unclassified_bytes=len(pending), groups=len(groups['groups']),
                grouped_bytes=len(assigned), unique_bytes=union['unique_disk_bytes'])


if __name__ == '__main__':
    print(inspect())
