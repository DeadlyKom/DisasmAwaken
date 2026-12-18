"""Явные ссылки на ORDER, станционные источники и возможные верхние псевдонимы.

Документация: ../../../Docs/ActionNewsOrdersAndJumpCost.md#явные-ссылки-на-order-и-совпадения-других-контекстов
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from CheckMapCharacterTextIdentity import constant_HL_candidates, check_constant_prefix_controls
from InspectActionRecordByte11Accesses import constant_pair_candidates
from InspectNewsBodyExplicitAccesses import inspect_index_displacements

ROOT = Path(__file__).resolve().parents[3]


def inspect_indexed_order_sources(flow, functions, code):
    contexts = {'Station':range(0x98C6,0x9906),'Action':range(0x9C48,0x9C88)}
    checked = {}
    for phase,addresses in contexts.items():
        targets = set(addresses)|{address+0x4000 for address in addresses}
        bases = {(address-displacement)&0xFFFF for address in targets for displacement in range(-128,128)}
        prefixes = {pair:constant_HL_candidates(flow,functions,bases,observed_pair=pair)
                    for pair in ('IX','IY')}
        assert not prefixes['IY']['candidates']
        expected = [('Map',0xC0F9,0x997B),('Map',0xC40F,0x9905),('Map',0xC7EA,0x9938)] if phase=='Station' else []
        assert [(hit['region'],hit['instruction_prefix'][-1]['address'],hit['value'])
                for hit in prefixes['IX']['candidates']]==expected
        checked[phase] = dict(base_count=len(bases),constant_prefixes=prefixes)

    # Границы двух штатных поисков уже выводятся из исходников, здесь сверяем их с другим диапазоном.
    lists = inspect_index_displacements(flow,functions,code)['with_original_list_end_markers']
    assert all(not set(row['checked_read_addresses']).intersection(contexts['Station']) for row in lists)
    prefix = {0xC0F9:'LD IX,#997B',0xC109:'LD E,(IX+#00)',0xC10C:'LD D,(IX+#01)',
              0xC10F:'LD C,(IX+#02)',0xC112:'LD B,(IX+#03)',0xC118:'CALL #C231',
              0xC11C:'LD BC,#0004',0xC11F:'ADD IX,BC',0xC121:'JP #C100'}
    assert all(code['Map',pc]['operation']==op for pc,op in prefix.items())
    # При отрицательном MouseOption цикл заканчивается до чтения ключа с индексом 11.
    assert code['Map',0xC0FD]['operation']=='LD HL,#99A3' and code['Map',0xC105]['operation']=='JP M,#C124'
    marker_span = [0x997B,0x997B+11*4-1]
    assert not set(range(marker_span[0],marker_span[1]+1)).intersection(contexts['Station'])
    return dict(signed_displacement_limits=[-128,127],phases=checked,
        original_bounded_list_domains=lists,marker_key_possible_span=marker_span,
        marker_domain_requires_negative_MouseOption_and_preserved_IX=True,
        runtime_derived_index_bases_exhausted=False)


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries = {e['slot']:e for e in manifest['entries']}
    targets = set(range(0x98C6,0x9906))|set(range(0x9C48,0x9C88))
    targets |= {a+0x4000 for a in targets}
    pointer_targets = targets|{a-1 for a in targets}
    assert absolute_operand(bytes.fromhex('ed43c598'))==('write',0x98C5,2)
    assert absolute_operand(bytes.fromhex('21479c'))==('immediate_word',0x9C47,0)
    assert absolute_operand(bytes.fromhex('c3489c')) is None
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {(g['name'],r['address']):r for g in flow for r in g['instructions']}
    hits,checked = [],0
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)]==raw
            checked += 1
            operand = absolute_operand(raw)
            if operand is None:
                continue
            mode,address,width = operand
            touched = ({address}&pointer_targets if mode=='immediate_word' else
                       targets.intersection((address+i)&65535 for i in range(width)))
            if not touched:
                continue
            hit = dict(region=group['name'],PC=row['address'],operation=row['operation'],
                mode=mode,address=address,width=width,numeric_addresses=sorted(touched))
            if mode=='write':
                # У каждого верхнего совпадения устанавливается содержащая целевой байт исходная команда.
                owners = [r for (phase,pc),r in code.items() if phase==group['name']
                          and pc<=address<pc+len(bytes.fromhex(r['hex']))]
                assert len(owners)==1
                owner = owners[0]
                assert address>owner['address']
                assert owner['operation'] in ('LD BC,#0000','LD A,#00','JR #D8FF')
                hit.update(context='original_overlay_instruction_operand',
                    target_instruction_PC=owner['address'],target_instruction=owner['operation'],
                    original_overlay_bank=4 if group['name']=='D3D' else 1)
            elif group['name'] in ('Text','Station'):
                assert address==0x98F6
                hit['context'] = 'station_SecondaryEquipmentData_Quantities_pointer'
            elif group['name']=='Map':
                assert address==0x9905 and row['address']==0xC40F
                hit['context'] = 'pointer_before_StoredMapPointsA_first_record_not_dereferenced_here'
            else:
                assert group['name']=='Intro' and address==0x9900
                hit['context'] = 'Intro_lookup_effect_other_phase'
            hits.append(hit)
    counts = Counter(h['region'] for h in hits)
    assert checked==50959 and counts==dict(Intro=1,Station=1,Text=5,Map=2,Controls=2,D3D=34)
    functions_bytes = (reports/'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    # Поиск точных вычисляемых HL ведётся по исходному коду, банковый владелец по числу не назначается.
    prefixes = constant_HL_candidates(flow, functions, targets)
    assert [(row['region'], row['value']) for row in prefixes['candidates']] == [
        ('Station', 0x98F6), ('Text', 0x98F6), ('Action', 0x9900)]
    coefficient = prefixes['candidates'][-1]
    assert coefficient['instruction_prefix'] == [
        dict(address=0xB044, operation='LD A,#00'),
        dict(address=0xB046, operation='LD H,#99'),
        dict(address=0xB048, operation='LD L,A')]
    # Проверка владельца и первого потребителя отличает полётную таблицу фаз от станционной копии ORDER.
    owners = [row for row in functions if row['region']=='Action'
              and row['address']<=0xB048<row['address']+row['end_offset']-row['offset']]
    assert len(owners)==1 and owners[0]['name']=='BuildObjectOffsetCoefficients'
    assert code['Action',0xB049]['operation']=='LD B,(HL)'
    assert code['Action',0xB04A]['operation']=='ADD A,#40'
    coefficient.update(owner=owners[0], first_consumer=code['Action',0xB049],
        following_phase_step=code['Action',0xB04A],
        context='Action_fixed_RAM_phase_table_not_station_ORDER_copy',
        original_zero_index_operand_is_self_modifiable=True,
        runtime_phase_table_contents_proved_by_this_inspector=False)
    # Остальные пары проверяются также на адрес перед интервалом для словных чтений.
    other_prefixes = {pair: constant_pair_candidates(flow, functions, pointer_targets, pair)
                      for pair in ('DE', 'BC')}
    other_prefixes.update({pair: constant_HL_candidates(flow, functions, pointer_targets, observed_pair=pair)
                           for pair in ('IX', 'IY')})
    expected_owners = {
        ('Intro', 0x6CC2): 'InitializeLookupEffect',
        ('Text', 0xC1FC): 'ReadSecondQuantity',
        ('Text', 0xC5AC): 'HasSecondActiveNeighbor',
        ('Text', 0xC5BB): 'ReadSkimmerEquipmentLimit',
        ('Text', 0xC8CC): 'ComputeWeightedLoad',
        ('Map', 0xC40F): 'ReadStoredMapVariant',
    }
    assert [len(other_prefixes[pair]['candidates']) for pair in ('DE', 'BC', 'IX', 'IY')] == [5, 0, 1, 0]
    direct_pointers = {(row['region'], row['PC'], row['address']) for row in hits
                       if row['mode'] == 'immediate_word'}
    confirmed_owners = {}
    for pair, analysis in other_prefixes.items():
        for candidate in analysis['candidates']:
            region = candidate['region']
            pc = candidate['instruction_prefix'][-1]['address']
            value = candidate['value']
            assert code[region, pc]['operation'] == f'LD {pair},#{value:04X}'
            assert (region, pc, value) in direct_pointers
            owner, = [item for item in functions if item['region'] == region
                      and item['address'] <= pc < item['address'] + item['end_offset'] - item['offset']]
            confirmed_owners[region, pc] = owner['name']
            candidate.update(owner=owner['name'], path=owner['path'], known_explicit_pointer=True)
    assert confirmed_owners == expected_owners
    assert [code['Map', pc]['operation'] for pc in (0xC413, 0xC41A, 0xC41C)] == [
        'LD BC,#0005', 'ADD IX,BC', 'LD A,(IX+#00)']
    # Поиск явно загружаемой старшей половины не требует знания младшего байта указателя.
    page_loads = []
    for group in flow:
        if group['name'] not in ('Action', 'ActionBoot'):
            continue
        for row in group['instructions']:
            match = re.fullmatch(r'LD ([HDB]),#(98|99|9C|D8|D9|DC)', row['operation'])
            if not match:
                continue
            owner = [item for item in functions if item['region']==group['name']
                     and item['slot']==row['slot'] and item['offset']<=row['offset']<item['end_offset']]
            assert len(owner)==1
            page = int(match[2],16)
            page_loads.append(dict(region=group['name'],instruction=row,owner=owner[0],
                loaded_register=match[1],loaded_page=page,
                immediate_pair_domain_if_low_byte_unconstrained=[256*page,256*page+255],
                own_Action_ORDER_9C48_9C87_intersection=bool(set(range(256*page,256*page+256))&set(range(0x9C48,0x9C88))),
                later_register_changes_or_indirect_access_not_proved=True))
    assert [(item['instruction']['address'],item['loaded_register'],item['loaded_page']) for item in page_loads]==[
        (0x7B83,'D',0x99),(0xB046,'H',0x99),(0xB065,'H',0x98),
        (0xC9A8,'H',0x99),(0xC9D2,'H',0x99),(0xC9FA,'H',0x98),
        (0xCB23,'H',0x98),(0xD5F9,'H',0x98),(0xE220,'H',0x98),(0xE259,'H',0x98)]
    assert not any(item['own_Action_ORDER_9C48_9C87_intersection'] for item in page_loads)
    prefix_controls = check_constant_prefix_controls()
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        decoder_sha256=sha256((Path(__file__).parent/'InspectRenderHeaderAbsoluteAccesses.py').read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_instructions_checked=checked,numeric_candidates=hits,counts_by_region=dict(counts),
        functions_sha256=sha256(functions_bytes).hexdigest(),
        constant_HL_prefixes=prefixes,constant_HL_synthetic_CPU_controls=prefix_controls,
        other_constant_pair_prefixes=other_prefixes,
        signed_displacement_index_prefixes=inspect_indexed_order_sources(flow,functions,code),
        new_computed_order_addresses_found_in_other_pair_prefixes=False,
        constant_pair_adapter_sha256=sha256((Path(__file__).parent/'InspectActionRecordByte11Accesses.py').read_bytes()).hexdigest(),
        prefix_classifier_sha256=sha256((Path(__file__).parent/'CheckMapCharacterTextIdentity.py').read_bytes()).hexdigest(),
        original_Action_immediate_high_byte_loads=page_loads,
        original_Action_high_byte_search_registers=['H','D','B'],
        original_Action_high_byte_search_pages=[0x98,0x99,0x9C,0xD8,0xD9,0xDC],
        high_bytes_from_RAM_stack_copies_or_arithmetic_exhausted=False,
        two_byte_overlaps_and_previous_byte_pointer_starts_checked=True,
        original_Action_explicit_operands_to_ORDER_or_aliases_found=False,
        actual_paging_at_overlay_writers_proved=False,
        indirect_block_stack_bytewise_and_computed_references_exhausted=False,
        own_ORDER_algorithm_or_global_unusedness_proved=False,
        CPU_execution=True,CPU_scope='20 synthetic constant-prefix controls only, game not executed',
        assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/OrderExplicitAccessesInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,instructions=result['original_instructions_checked'],
                         candidates=result['counts_by_region'])))
