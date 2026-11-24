"""Проверенные блочные назначения относительно тени страницы и её прежний opcode.

Документация: ../../../Docs/ContractMap.md#фиксированные-блочные-записи-и-прежний-опкод-по-6306
"""
from hashlib import sha256
import json
from pathlib import Path

from InspectStationFixedBlockIndexWrites import FIXED,physical
from StationLegacyReturnPublication import inspect_delta

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    parent_bytes = (reports/'StationFixedBlockIndexWritesCurrentInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    for name,key in (('ControlFlow.json','control_flow_sha256'),('Functions.json','functions_sha256'),
                     ('ModifiedCode.json','modified_code_sha256')):
        assert sha256((reports/name).read_bytes()).hexdigest()==parent[key]
    producer = Path(__file__).parent/'InspectStationFixedBlockIndexWrites.py'
    assert sha256(producer.read_bytes()).hexdigest()==parent['source_script_sha256']
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']==parent['original_disk_sha256']
    entries = {e['slot']:e for e in manifest['entries']}
    flow = json.loads((reports/'ControlFlow.json').read_bytes())
    code = {(g['name'],r['address']):r for g in flow for r in g['instructions']}

    def original(row):
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset']+row['offset']
        assert disk[offset:offset+len(raw)]==raw
        return raw

    # Проверка полного текущего перечня блочных команд, а не только выбранных 23 назначений.
    block_sites = {(g['name'],r['address']) for g in flow if g['name'] in ('StationBoot','Station')
                   for r in g['instructions'] if r['operation'] in ('LDI','LDIR','LDD','LDDR')}
    assert block_sites=={(r['region'],r['PC']) for r in parent['block_inventory']}
    for key in block_sites:
        original(code[key])
    fixed = {(r['region'],r['PC']):r for r in parent['fixed_LDIR_sites']}
    assert set(fixed)==set(FIXED) and len(fixed)==23
    results = []
    for key,(destination,count) in FIXED.items():
        item = fixed[key]
        assert (item['destination'],item['length'])==(destination,count)
        assert code[key]['operation']=='LDIR'
        # Проверка исходных DE и BC, условие выполнения их подготовки наследуется явно.
        for register,pc,value in (('DE',item['DE_setup'],destination),('BC',item['BC_setup'],count)):
            row = code[key[0],pc]
            original(row)
            assert row['operation']==f'LD {register},#{value:04X}'
        intersections = []
        for bank in range(8):
            hits = [address for address in range(destination,destination+count)
                    if physical(address,bank)==(5,0x2306)]
            if hits:
                intersections.append(dict(upper_bank=bank,addresses=hits))
        assert not intersections
        results.append(dict(region=key[0],PC=key[1],destination=destination,length=count,
            intersections=intersections,fresh_original_source_required=item['fresh_original_source_required']))
    # Проверка второго назначения исходного байта 01, это opcode загрузки BC в свежем STATIONF.
    row = code['StationBoot',0x6306]
    assert row['offset']==0x306 and row['operation']=='LD BC,#02FF'
    assert original(row)==bytes.fromhex('01ff02')
    # Проверка подготовки и полного развёрнутого блока копирования старого экрана.
    for pc,wanted in ((0xA4A7,'LD A,#17'),(0xA4A9,'CALL #639F'),(0xA4AC,'LD HL,#4000'),
                      (0xA4AF,'LD DE,#C000'),(0xA4B2,'LD BC,#1B00'),(0xA6B5,'JP PE,#A4B5')):
        row = code['Station',pc]
        original(row)
        assert row['operation']==wanted
    expanded = [('Station',0xA4B5+2*i) for i in range(256)]
    assert set(expanded)<=block_sites and not set(expanded)&set(FIXED)
    for key in expanded:
        assert code[key]['operation']=='LDI' and original(code[key])==bytes.fromhex('eda0')
    modified = json.loads((reports/'ModifiedCode.json').read_bytes())
    protected_offsets = {code['Station',pc]['offset']+i
        for pc in range(0xA4AC,0xA6B6) if ('Station',pc) in code
        for i in range(len(bytes.fromhex(code['Station',pc]['hex'])))}
    registered_changes = [m for m in modified if m['target_slot']==4 and protected_offsets.intersection(
        range(m['target_offset'],m['target_offset']+m['size']))]
    assert not registered_changes
    # Последний LDI каждого блока определяет PE по ненулевому BC, счётчик заканчивается через 27 блоков.
    assert 0x1B00==27*256 and 0xC000+0x1B00==0xDB00
    for bank in range(8):
        assert all(physical(address,bank)!=(5,0x2306) for address in range(0xC000,0xDB00))
    # Проверка полного поиска до двух сдвигов, HL или IX продвигаются ровно на два за указатель.
    shift_prefixes = {
        0xBE38:['PUSH DE','PUSH BC','PUSH HL','LD HL,(#9CA6)','LD C,(HL)','INC HL',
            'LD B,(HL)','DEC B','JR Z,#BE7F','INC B','INC HL','INC BC','LD A,(BC)',
            'CP E','JP NZ,#BE3E','INC BC','LD A,(BC)','CP D','JP NZ,#BE3E','DEC BC',
            'DEC BC','PUSH HL','PUSH DE','PUSH BC','LD D,H','LD E,L','DEC DE','DEC DE',
            'LD BC,#0080','LDIR'],
        0xCB1C:['PUSH IX','PUSH HL','PUSH DE','PUSH BC','LD IX,(#9CA6)','LD L,(IX+#00)',
            'LD A,(IX+#01)','DEC A','JR Z,#CB4C','INC A','LD H,A','INC HL','LD A,(HL)',
            'INC HL','LD H,(HL)','LD L,A','INC IX','INC IX','OR A','SBC HL,DE',
            'JR NZ,#CB25','PUSH IX','POP DE','LD H,D','LD L,E','DEC DE','DEC DE',
            'LD BC,#0080','LDIR']}
    shift_offsets = set()
    for pc,operations in shift_prefixes.items():
        for wanted in operations:
            row = code['Station',pc]
            body = original(row)
            assert row['operation']==wanted
            shift_offsets.update(range(row['offset'],row['offset']+len(body)))
            pc += len(body)
    shift_mutations = [m for m in modified if m['target_slot']==4 and shift_offsets.intersection(
        range(m['target_offset'],m['target_offset']+m['size']))]
    assert not shift_mutations
    shift_sites = {('Station',0xBE5E),('Station',0xCB48)}
    assert shift_sites<=block_sites and not shift_sites&(set(FIXED)|set(expanded))
    for position in range(46):
        destination = 0xF3DE+2*position
        for bank in range(8):
            assert all(physical(address,bank)!=(5,0x2306)
                       for address in range(destination,destination+128))
    # Повторная привязка локальных тел старого доказательства списка B без изменения исторического отчёта.
    point_bounds_bytes = (reports/'SecondaryPointEditBoundsInspection.json').read_bytes()
    point_bounds = json.loads(point_bounds_bytes)
    assert point_bounds['original_disk_sha256']==manifest['sha256']
    point_producer = Path(__file__).parent/'InspectSecondaryPointEditBounds.py'
    assert sha256(point_producer.read_bytes()).hexdigest()==point_bounds['source_script_sha256']
    start = entries[4]['offset']+0x393D
    assert disk[start:start+51]==bytes([0xFF])*50+bytes([0x80])
    functions = json.loads((reports/'Functions.json').read_bytes())
    for body in point_bounds['bodies']:
        assert sha256((ROOT/body['path']).read_bytes()).hexdigest()==body['source_sha256']
        owner, = [f for f in functions if f['region']=='Station' and f['path']==body['path']]
        rows = [r for (phase,pc),r in code.items() if phase=='Station' and r['slot']==owner['slot']
                and owner['offset']<=r['offset']<owner['end_offset']]
        assert [dict(PC=r['address'],operation=r['operation']) for r in rows]==body['original_operations']
        for row in rows:
            original(row)
    # Проверка ранних обходов переноса при соседнем конце или немедленной свободной позиции.
    assert code['Station',0x7BE5]['operation']=='JR Z,#7C03'
    assert code['Station',0x7C2F]['operation']=='JP M,#7C44'
    point_sites = {('Station',0x7C00),('Station',0x7C42)}
    assert point_sites<=block_sites and not point_sites&(set(FIXED)|set(expanded)|shift_sites)
    insertion_lengths,deletion_lengths = set(),set()
    zero_deletions = 0
    assert len(point_bounds['insertion_shifts'])==165 and len(point_bounds['deletion_shifts'])==55
    assert {(g['end'],g['cursor'],g['hole']) for g in point_bounds['insertion_shifts']}=={
        (0x993D+5*n,0x993D+5*k,0x993D+5*j)
        for n in range(1,11) for k in range(n) for j in range(k+1,n)}
    assert {(g['end'],g['removed']) for g in point_bounds['deletion_shifts']}=={
        (0x993D+5*n,0x993D+5*k) for n in range(1,11) for k in range(n)}
    for item in point_bounds['insertion_shifts']:
        assert item['length']==item['hole']-item['cursor']>0
        assert item['destination']==[item['cursor']+5,item['hole']+4]
        assert 0x993D<=item['destination'][0]<=item['destination'][1]<0x996F
        if item['hole']>item['cursor']+5:
            insertion_lengths.add(item['length'])
    for item in point_bounds['deletion_shifts']:
        assert item['length']==item['end']-(item['removed']+5)>=0
        if item['length']==0:
            assert item['destination'] is None and item['end']==item['removed']+5
            zero_deletions += 1
            continue
        assert item['destination']==[item['removed'],item['end']-6]
        assert 0x993D<=item['destination'][0]<=item['destination'][1]<0x996F
        deletion_lengths.add(item['length'])
    assert insertion_lengths==set(range(10,46,5)) and deletion_lengths==set(range(5,46,5))
    assert zero_deletions==10
    assert all(physical(address,bank)!=(5,0x2306)
               for bank in range(8) for address in range(0x993D,0x996F))
    # Проверка собственных переносов группировки и продвижения IX перед ними.
    rebuild_owner, = [f for f in functions if f['region']=='Station' and f['name']=='RebuildInterface']
    rebuild_rows = [r for (phase,pc),r in code.items() if phase=='Station'
                    and rebuild_owner['offset']<=r['offset']<rebuild_owner['end_offset']]
    for row in rebuild_rows:
        original(row)
    rebuild_expected = {
        0x9CA5:'LD HL,#F3DE',0x9CB1:'PUSH HL',0x9CB2:'POP IX',
        0x9CB9:'CP (IX+#01)',0x9CBC:'JR Z,#9D0F',
        0x9CC0:'CP (IX+#03)',0x9CC3:'JR Z,#9D0F',
        0x9CDA:'INC IX',0x9CDC:'INC IX',0x9CDE:'JR NZ,#9CBE',
        0x9CE1:'LD HL,(#9CA6)',0x9CE4:'LD BC,#007F',0x9CE7:'ADD HL,BC',
        0x9CE8:'LD D,H',0x9CE9:'LD E,L',0x9CEA:'INC DE',0x9CEB:'INC DE',
        0x9CEC:'LD BC,#0080',0x9CEF:'LDDR',0x9CF8:'PUSH IX',0x9CFA:'POP HL',
        0x9CFB:'LD D,H',0x9CFC:'LD E,L',0x9CFD:'INC HL',0x9CFE:'INC HL',
        0x9CFF:'LD BC,#0080',0x9D02:'LDIR',0x9D0C:'JP #9CBE'}
    for pc,wanted in rebuild_expected.items():
        assert code['Station',pc]['operation']==wanted
    rebuild_sites = {('Station',0x9CEF),('Station',0x9D02)}
    assert rebuild_sites<=block_sites and not rebuild_sites&(set(FIXED)|set(expanded)|shift_sites|point_sites)
    rebuild_offsets = {row['offset']+i for row in rebuild_rows for i in range(len(bytes.fromhex(row['hex'])))}
    rebuild_changes = [m for m in modified if m['target_slot']==4 and rebuild_offsets.intersection(
        range(m['target_offset'],m['target_offset']+m['size']))]
    # HeadOperand и Hidden могут меняться, их доступность не подменяет условие фиксированной головы.
    assert all(m['target'] in (0x9CA6,0x9CAA) for m in rebuild_changes)
    rebuild_destinations = set(range(0xF3E0,0xF460))
    rebuild_geometries = 0
    for count in range(64):
        for position in range(max(0,count-1)):
            ix_after = 0xF3DE+2*(position+1)
            rebuild_destinations.update(range(ix_after,ix_after+128))
            rebuild_geometries += 1
    assert rebuild_geometries==1953 and max(rebuild_destinations)==0xF4D9
    assert all(physical(address,bank)!=(5,0x2306)
               for bank in range(8) for address in rebuild_destinations)
    # Проверка применимости полного старого CPU-перебора указателя к неизменённым локальным телам.
    pointer_bytes = (reports/'PointerIrqWriteDomainsVerification.json').read_bytes()
    pointer = json.loads(pointer_bytes)
    delta = inspect_delta()
    assert pointer['control_flow_sha256']==delta['previous_control_flow_sha256']
    assert pointer['original_disk_sha256']==manifest['sha256']
    assert sha256((Path(__file__).parent/'CheckPointerIrqWriteDomains.py').read_bytes()).hexdigest()==pointer['producer_sha256']
    for path,checksum in {**pointer['source_sha256'],**pointer['dependencies_sha256']}.items():
        assert sha256((ROOT/path).read_bytes()).hexdigest()==checksum
    assert pointer['coordinate_shape_cases']==147456
    pointer_sites = {('Station',pc) for pc in (0x64DE,0x64E0,0x655B,0x655D)}
    assert pointer_sites<=block_sites and not pointer_sites&(set(FIXED)|set(expanded)|shift_sites|point_sites|rebuild_sites)
    for pc in range(0x6496,0x6575):
        if ('Station',pc) in code:
            original(code['Station',pc])
    pointer_domains = []
    assert {item['PC'] for item in pointer['sites']}=={0x64DE,0x64E0,0x6510,0x652A,0x6531,0x655B,0x655D}
    for item in pointer['sites']:
        pc = item['PC']
        assert item['writes']>0 and item['first']<=item['last']<0x8000
        assert all(physical(address,0)!=(5,0x2306) for address in range(item['first'],item['last']+1))
        if ('Station',pc) in pointer_sites:
            assert code['Station',pc]['operation']=='LDI'
        pointer_domains.append(dict(PC=pc,first=item['first'],last=item['last'],
            writes=item['writes'],shadow_intersection=False))
    # Проверка прежнего отчёта и свежего расчёта всех адресов четырёх LDI иконки.
    icon_bytes = (reports/'WindowIconBoundIndicesVerification.json').read_bytes()
    icon = json.loads(icon_bytes)
    assert icon['control_flow_sha256']==delta['previous_control_flow_sha256']
    assert icon['original_disk_sha256']==manifest['sha256']
    assert sha256((Path(__file__).parent/'CheckWindowIconBoundIndices.py').read_bytes()).hexdigest()==icon['source_script_sha256']
    icon_owner, = [f for f in functions if f['region']=='Station' and f['name']=='CopyWindowIcon']
    icon_rows = [r for (phase,pc),r in code.items() if phase=='Station'
                 and icon_owner['offset']<=r['offset']<icon_owner['end_offset']]
    for row in icon_rows:
        original(row)
    icon_operations = ['PUSH HL','LD A,(#AEC7)','ADD A,#05','LD L,A','LD A,(#AEBB)',
        'ADD A,#05','LD E,A','LD H,#82','LD D,(HL)','INC H','LD A,(HL)','INC H',
        'LD L,E','ADD A,(HL)','LD E,A','POP HL','LD A,#20',"EX AF,AF'",'LD A,E',
        'LDI','LDI','LDI','LDI','LD E,A','INC D','LD A,D','AND #07','JP NZ,#A055',
        'LD A,E','ADD A,#20','LD E,A','JR C,#A055','LD A,D','SUB #08','LD D,A',
        "EX AF,AF'",'DEC A','JP NZ,#A039','RET']
    assert [r['operation'] for r in icon_rows]==icon_operations
    icon_offsets = {r['offset']+i for r in icon_rows for i in range(len(bytes.fromhex(r['hex'])))}
    assert not any(m['target_slot']==4 and icon_offsets.intersection(
        range(m['target_offset'],m['target_offset']+m['size'])) for m in modified)
    icon_sites = {('Station',pc) for pc in (0xA03B,0xA03D,0xA03F,0xA041)}
    assert icon_sites<=block_sites and not icon_sites&(set(FIXED)|set(expanded)|shift_sites|point_sites|rebuild_sites|pointer_sites)
    icon_destinations = set()
    icon_overflows = icon_attribute_cases = icon_beyond_attribute_cases = 0
    icon_right = {(p['x'],p['y']):p for p in icon['right_edge_profiles']}
    assert set(icon_right)=={(27,y) for y in range(20)}
    for y in range(20):
        for x in range(28):
            row_y = 8*(y+1)
            address = 0x4000|((row_y&7)<<8)|((row_y&0x38)<<2)|((row_y&0xC0)<<5)|(x+1)
            destinations = []
            overflow = False
            for _ in range(32):
                destinations.extend(range(address,address+4))
                after = address+4
                overflow |= after>>8!=address>>8
                high,low = ((after>>8)+1)&255,address&255
                if high&7==0:
                    low += 32
                    if low<=255:
                        high = (high-8)&255
                    low &= 255
                address = 256*high+low
            assert len(destinations)==128
            if x==27:
                assert destinations==icon_right[x,y]['destinations']
            icon_destinations.update(destinations)
            icon_overflows += overflow
            icon_attribute_cases += any(a>=0x5800 for a in destinations)
            icon_beyond_attribute_cases += any(a>=0x5B00 for a in destinations)
    icon_envelope = [min(icon_destinations),max(icon_destinations)]
    assert icon_envelope==icon['destination_envelope']==[0x4021,0x5B1F]
    assert (icon_overflows,icon_attribute_cases,icon_beyond_attribute_cases)==(9,1,1)
    assert all(physical(a,0)!=(5,0x2306) for a in icon_destinations)
    # Текущий независимый CPU-отчёт распаковки всех исходных станционных фонов.
    unpack_bytes = (reports/'BackdropPageShadowVerification.json').read_bytes()
    unpack = json.loads(unpack_bytes)
    assert unpack['producer_sha256']==sha256((Path(__file__).parent/'CheckBackdropPageShadow.py').read_bytes()).hexdigest()
    assert unpack['control_flow_sha256']==parent['control_flow_sha256']
    assert unpack['original_disk_sha256']==manifest['sha256']
    assert unpack['screens_sha256']==sha256((reports/'Screens.json').read_bytes()).hexdigest()
    for path,checksum in unpack['dependencies_sha256'].items():
        assert sha256((Path(__file__).parent/path).read_bytes()).hexdigest()==checksum
    assert len(unpack['profiles'])==16 and unpack['prepared_source_and_destination']==0xC000
    unpack_sites = {('Station',pc) for pc in unpack['block_sites']}
    previously_covered = set(FIXED)|set(expanded)|shift_sites|point_sites|rebuild_sites|pointer_sites|icon_sites
    assert block_sites-previously_covered==unpack_sites
    for domain in unpack['domains']:
        assert domain['writes']>0
        assert 0xC000<=domain['first']<=domain['last']<=0xDAFF
        assert all(physical(address,bank)!=(5,0x2306) for bank in range(8)
                   for address in range(domain['first'],domain['last']+1))
    covered_sites = previously_covered|unpack_sites
    assert covered_sites==block_sites and len(covered_sites)==296
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],parent_report_sha256=sha256(parent_bytes).hexdigest(),
        parent_producer_sha256=parent['source_script_sha256'],control_flow_sha256=parent['control_flow_sha256'],
        fixed_ranges=results,upper_RAM_bank_domain=list(range(8)),shadow_physical_bank=5,
        shadow_physical_offset=0x2306,block_inventory_sites=len(block_sites),
        excluded_fixed_LDIR_sites=23,excluded_unrolled_LDI_sites=256,
        excluded_bounded_draw_shift_LDIR_sites=2,
        excluded_bounded_secondary_point_shift_sites=2,
        excluded_bounded_rebuild_shift_sites=2,
        excluded_valid_pointer_LDI_sites=4,
        excluded_valid_icon_LDI_sites=4,
        excluded_original_backdrop_block_sites=3,
        original_backdrops=dict(current_CPU_report_sha256=sha256(unpack_bytes).hexdigest(),
            producer_and_dependency_hashes_checked=True,current_control_flow_hash_checked=True,
            original_stream_count=16,source_and_output=0xC000,CPU_page=0x13,
            block_sites=unpack['block_sites'],scalar_sites=unpack['scalar_sites'],
            own_data_domains=unpack['domains'],scalar_writers_also_disjoint=5,
            all_eight_upper_bank_aliases_checked=True,
            current_CPU_report_also_compares_shadow=True,
            full_boot_order_disk_read_or_IRQ_not_reproduced=True,
            arbitrary_streams_destinations_or_indirect_entries_not_proved=True),
        conditional_block_inventory_complete=True,
        icon_bounds=dict(parent_report_sha256=sha256(icon_bytes).hexdigest(),
            historical_control_flow_sha256=icon['control_flow_sha256'],
            exact_two_RET_delta_checked=True,producer_hash_checked=True,
            all_original_body_instructions_rechecked=True,new_address_calculation_positions=560,
            evaluated_LDI_assignments=71680,destination_envelope=icon_envelope,
            all_20_historical_right_edge_sequences_match=True,low_byte_overflow_profiles=icon_overflows,
            beyond_attribute_profiles=icon_beyond_attribute_cases,
            X_0_27_Y_0_19_and_original_screen_tables_and_inset_geometry_required=True,
            source_stack_IRQ_or_arbitrary_window_inputs_not_proved=True,
            historical_CPU_dependencies_not_recertified=True,new_CPU_execution=False),
        pointer_domains=dict(parent_report_sha256=sha256(pointer_bytes).hexdigest(),
            historical_control_flow_sha256=pointer['control_flow_sha256'],
            current_flow_delta_producer_sha256=delta['producer_sha256'],
            exact_two_RET_delta_checked=True,producer_sources_and_dependencies_unchanged=True,
            original_local_instruction_bytes_rechecked=True,historical_report_not_rewritten=True,
            coordinate_shape_cases=147456,known_store_domains=pointer_domains,
            other_scalar_pointer_store_sites_also_disjoint=3,
            original_tables_X_0_255_Y_0_191_valid_background_and_saved_rows_required=True,
            owner_callback_stack_and_full_IRQ_execution_not_proved=True,
            new_CPU_execution=False),
        rebuild_shifts=dict(PCs=[0x9CEF,0x9D02],required_head=0xF3DE,maximum_pointer_count=63,
            LDDR_destination=[0xF3E0,0xF45F],LDIR_geometry_count=rebuild_geometries,
            maximum_LDIR_written_address=0xF4D9,unmodified_copy_setup_required=True,
            registered_body_mutations=rebuild_changes,other_index_bytes_not_proved_disjoint=True,
            caller_list_and_head_invariant_for_all_paths_proved=False,
            stack_wrapper_and_drawing_writes_not_included=True),
        secondary_point_bounds=dict(parent_report_sha256=sha256(point_bounds_bytes).hexdigest(),
            historical_control_flow_sha256=point_bounds['control_flow_sha256'],
            local_body_operations_and_source_hashes_rechecked=True,
            complete_geometric_profile_sets_rechecked=True,original_51_list_bytes_rechecked=True,
            historical_report_not_rewritten=True,PCs=[0x7C00,0x7C42],
            base=0x993D,required_physical_end=0x996F,maximum_slots=10,
            insertion_profiles=len(point_bounds['insertion_shifts']),
            actual_LDDR_length_domain=sorted(insertion_lengths),
            deletion_profiles=len(point_bounds['deletion_shifts']),
            actual_LDIR_length_domain=sorted(deletion_lengths),
            zero_deletion_lengths_skip_LDIR=zero_deletions,
            original_preconditions=point_bounds['preconditions'],
            unmodified_edit_commands_required=True,
            caller_cursor_and_end_invariant_for_all_paths_proved=False),
        draw_shift_bounds=dict(PCs=[0xBE5E,0xCB48],required_list_base=0xF3DE,
            required_maximum_pointer_count=46,matched_zero_based_positions=[0,45],
            destination_formula='F3DE+2*k',length=128,maximum_last_written_address=0xF4B7,
            maximum_last_read_address=0xF4B9,registered_prefix_mutations=shift_mutations,
            source_of_each_shift_is_destination_plus_two=True,
            original_scan_and_transfer_prefixes_checked=True,
            unmodified_prefixes_and_preserved_pointer_context_required=True,
            list_bound_or_base_invariant_for_all_callers_proved=False,
            other_own_pointer_or_stack_writes_not_included=True),
        covered_block_sites=len(covered_sites),other_block_sites=len(block_sites-covered_sites),
        remaining_block_inventory=[r for r in parent['block_inventory']
                                   if (r['region'],r['PC']) not in covered_sites],
        BeginScreenUpdate_copy=dict(first_LDI=0xA4B5,last_LDI=0xA6B3,repeat_JP=0xA6B5,
            initial_DE=0xC000,initial_BC=0x1B00,blocks=27,destination_end_exclusive=0xDB00,
            registered_setup_and_loop_mutations=registered_changes,
            own_LDI_only_not_stack_selector_or_SuspendPointer_writes=True,
            full_setup_entry_and_register_preservation_required=True),
        bootstrap_shadow_byte_original_opcode=dict(PC=0x6306,slot=4,file_offset=0x306,
            hex='01ff02',operation='LD BC,#02FF',later_role='StationState.CurrentPage'),
        verified_setup_must_execute_before_LDIR=True,
        inherited_immediate_operand_mutation_limits_preserved=True,
        all_other_indirect_or_stack_writes_excluded=False,
        full_station_ROM1_invariant_proved=False,CPU_execution=False,assembly_executed=False)


if __name__=='__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/StationShadowBlockRangesInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,fixed_disjoint=result['excluded_fixed_LDIR_sites'],
        unrolled_disjoint=result['excluded_unrolled_LDI_sites'],
        list_shifts_disjoint=result['excluded_bounded_draw_shift_LDIR_sites'],
        point_shifts_disjoint=result['excluded_bounded_secondary_point_shift_sites'],
        rebuild_shifts_disjoint=result['excluded_bounded_rebuild_shift_sites'],
        pointer_LDI_disjoint=result['excluded_valid_pointer_LDI_sites'],
        icon_LDI_disjoint=result['excluded_valid_icon_LDI_sites'],
        backdrop_blocks_disjoint=result['excluded_original_backdrop_block_sites'],remaining_blocks=result['other_block_sites'])))
