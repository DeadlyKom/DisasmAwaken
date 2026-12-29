"""Явные индексные обращения со смещением 11 в исходном ACTION.

Документация: ../../../Docs/ActionObjectRecords.md#реестр-явных-индексных-обращений-со-смещением-11
"""
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'

# Классификация относится к исполняющему обработчику, не только к сохранённому StateCode.
SITES = {
    0x6124: ('CreateLinkedMissileRecord', 'write', 'признак происхождения ракеты из альтернативного A'),
    0x64A6: ('CreateCargoAndUpdateList', 'write', 'количество подбора создаваемого груза'),
    0x6DF4: ('ResumeVisualEffect', 'other_structure_read', 'FrameHeight записи FVisualEffect'),
    0x790F: ('SpawnAlternate', 'write', 'нулевая инициализация шаблонного родителя класса 12'),
    0x7A61: ('SpawnAlternate', 'write', 'порог связанной атаки для классов 0 и 6 из SpawnField11 без случайной добавки'),
    0x7DE5: ('FinishSpawnRecord', 'write', 'значение SpawnField11, маски исключают вклад результата потока 12'),
    0x7E55: ('FinishSpawnRecord', 'write_in_locally_unreachable_block', 'константа 6E после несовместимых проверок классов 6 и 7'),
    0xE8EA: ('SpawnLinkedClass9Records', 'write', 'начальный параметр 28 создаваемой связанной записи'),
    0xF212: ('HandleLinkedTargetState', 'read', 'порог сравнения для выбора связанной атаки'),
    0xF3E4: ('StepTimedLinkedOverlay', 'read', 'порог сравнения при шаге связанного состояния'),
    0xF45E: ('SpawnPeriodicClass3Record', 'write', 'начальный порог 46 создаваемого ребёнка класса 3'),
    0xF59F: ('ApproachTargetRecordAndResolve', 'read', 'ненулевой признак разрешает уведомление о потерянной цели'),
    0xF630: ('ApproachTargetRecordAndResolve', 'read', 'ненулевой признак разрешает уведомление о поражении и учёт класса'),
    0xF66A: ('StepTimedRecordDecay', 'read_modify_write', 'уменьшение таймера затухания State07'),
    0xF724: ('StartSmallRecordEffect', 'write', 'таймер 12 при переводе родителя в State07'),
}


def constant_pair_candidates(flow, functions, targets, pair):
    """Повторное использование вывода HL после взаимно однозначной замены регистров."""
    from CheckMapCharacterTextIdentity import constant_HL_candidates
    assert pair in ('DE','BC')
    mapping = dict(zip('HL'+pair,pair+'HL'))
    mapping.update({'HL':pair,pair:'HL'})
    def rename(operation):
        # Числа после # и части IXH/IYL не являются именами обычных регистров.
        return re.sub(r'(?<![#\w])(?:HL|DE|BC|[BCDEHL])\b',
            lambda match:mapping.get(match[0],match[0]),operation)
    original = {(group['name'],row['address']):row['operation']
                for group in flow for row in group['instructions']}
    renamed = [dict(group,instructions=[dict(row,operation=rename(row['operation']))
               for row in group['instructions']]) for group in flow]
    result = constant_HL_candidates(renamed,functions,targets)
    for candidate in result['candidates']:
        for row in candidate['instruction_prefix']:
            row['operation'] = original[candidate['region'],row['address']]
    result.update(method='constant_only_straight_line_pair_prefixes_by_register_permutation',
        observed_original_pair=pair,permutation=mapping,
        ADD_HL_pairs=False,EX_DE_HL=False,
        instruction_lengths_addresses_and_function_boundaries_preserved=True,
        transformed_operations_are_abstract_not_redecoded_CPU_bytes=True,
        unsupported_permuted_ADD_or_EX_forms_reset_all_facts=True,
        supported_subset_does_not_cover_all_Z80_pair_arithmetic=True)
    return result


def check_pair_controls():
    """Сравнение предсказанных DE/BC с исходными командами CPU в отдельной RAM."""
    from InspectZ80 import decoder
    from CheckMusic import Simulator, get_registers, PC, SP
    from skoolkit.simutils import D, E, B, C
    controls = []
    fixtures = {
        'DE':(('split','16A11E11',True),('copy_A','3EA1571E11',True),
              ('increment','1110A113',True),('decrement','1112A11B',True),
              ('call_cuts_facts','16A1CD10601E11',False),
              ('branch_cuts_facts','16A118001E11',False),
              ('RAM_not_propagated','ED5B1060',False),
              ('EX_not_inferred','2111A1EB',False),
              ('carry_not_inferred','16A13E1037CE005F',False),
              ('hex_literal_not_renamed','16DE1E11',True)),
        'BC':(('split','06A10E11',True),('copy_A','3EA1470E11',True),
              ('increment','0110A103',True),('decrement','0112A10B',True),
              ('call_cuts_facts','06A1CD10600E11',False),
              ('branch_cuts_facts','06A118000E11',False),
              ('RAM_not_propagated','ED4B1060',False),
              ('carry_not_inferred','06A13E1037CE004F',False),
              ('hex_literal_not_renamed','06BC0E11',True))}
    for pair,examples in fixtures.items():
        for name,encoded,expected_hit in examples:
            raw = bytes.fromhex(encoded)
            memory = bytearray(65536)
            memory[0x6000:0x6000+len(raw)] = raw
            memory[0x6010:0x6012] = b'\xC9\x00' if name=='call_cuts_facts' else b'\x11\xA1'
            target = int(pair+'11',16) if name=='hex_literal_not_renamed' else 0xA111
            rows = [dict(address=row.address,operation=row.operation,hex=row.bytes.hex())
                    for row in decoder(memory).disassemble(0x6000,0x6000+len(raw),'h')]
            result = constant_pair_candidates([dict(name='Synthetic',instructions=rows)],[],{target},pair)
            assert bool(result['candidates'])==expected_hit,(pair,name,result)
            predictions = {row['instruction_prefix'][-1]['address']:row['value'] for row in result['candidates']}
            cpu = Simulator(memory)
            cpu.registers[:] = get_registers({'PC':0x6000,'SP':0x7FFE},None,False)
            high,low = (D,E) if pair=='DE' else (B,C)
            observed = {}
            for steps in range(24):
                pc = cpu.registers[PC]
                if pc==0x6000+len(raw):
                    break
                assert 0x6000<=pc<0x6000+len(raw) or pc==0x6010 and name=='call_cuts_facts'
                cpu.run()
                if pc in predictions:
                    value = 256*cpu.registers[high]+cpu.registers[low]
                    assert value==predictions[pc],(pair,name,pc,value)
                    observed[pc] = value
            else:
                raise AssertionError(('control did not finish',pair,name))
            assert observed==predictions
            assert 256*cpu.registers[high]+cpu.registers[low]==target,(pair,name)
            controls.append(dict(pair=pair,name=name,original_bytes_hex=encoded,
                predicted_candidate=expected_hit,final_CPU_value=target,CPU_steps=steps))
    return controls


def inspect_absolute_and_constant_accesses(flow, functions, entries, disk, symbols):
    """Поле 11 всех физических записей, абсолютные слова и точные константы HL."""
    from InspectRenderHeaderAbsoluteAccesses import absolute_operand
    from CheckMapCharacterTextIdentity import constant_HL_candidates
    watched = {0xA111+64*index for index in range(26)}
    hits, checked = [], 0
    # Проверка слова учитывает предыдущий байт, второй байт может попасть в поле 11.
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            position = entries[row['slot']]['offset']+row['offset']
            assert disk[position:position+len(raw)] == raw
            checked += 1
            operand = absolute_operand(raw)
            if operand is None:
                continue
            mode, address, width = operand
            touched = ({address}&watched if mode=='immediate_word' else
                       watched.intersection((address+byte)&65535 for byte in range(width)))
            if touched:
                hits.append(dict(region=group['name'],instruction=row,mode=mode,
                    operand_address=address,width=width,watched_addresses=sorted(touched)))
    assert checked==50959 and len(hits)==1
    hit = hits[0]
    assert (hit['region'],hit['instruction']['address'],hit['mode'],hit['operand_address'],hit['width']) == (
        'Station',0x9BEF,'write',0xA110,2)
    assert hit['watched_addresses']==[0xA111]
    station = {row['address']:row for group in flow if group['name']=='Station' for row in group['instructions']}
    assert station[0x9BEC]['operation']=='LD HL,#A0B2'
    assert station[0x9BEF]['operation']=='LD (#A110),HL'
    assert symbols['FWINDOWRETURNCHAIN.ROW7']==14 and symbols['FWINDOWRETURNCHAIN']==20
    source_map_bytes = (REPORTS/'SourceMap.json').read_bytes()
    target = next(row for row in json.loads(source_map_bytes)
                  if row['path']=='Source/Station/Data/WindowFillChain.asm')
    assert (target['slot'],target['origin'],target['length'])==(4,0xA102,20)
    assert target['origin']+symbols['FWINDOWRETURNCHAIN.ROW7']==0xA110
    start = entries[4]['offset']+target['offset']+symbols['FWINDOWRETURNCHAIN.ROW7']
    assert disk[start:start+2]==bytes.fromhex('b2a0')
    # Проверка разных физических владельцев не подменяется общим CPU-адресом A111.
    interrupt_path = ROOT/'Source/Station/Interrupt.asm'
    assert 'LD (WindowFillChain.State + FWindowReturnChain.Row7), HL' in interrupt_path.read_text('utf-8')
    hit.update(value_setup=station[0x9BEC],station_target_source=target,
        station_target_field='FWindowReturnChain.Row7',station_word_value=0xA0B2,
        phase='Station_Interrupt_and_WindowFillChain_not_loaded_Action_object_record',
        station_interrupt_code_and_Station_data_phase_required=True,
        asynchronous_execution_during_phase_replacement_excluded=False)
    prefixes = constant_HL_candidates(flow,functions,watched)
    assert not prefixes['candidates'] and prefixes['supported_instruction_positions']==16588
    other_pairs = {pair:constant_pair_candidates(flow,functions,watched,pair) for pair in ('DE','BC')}
    assert all(not result['candidates'] for result in other_pairs.values())
    controls = check_pair_controls()
    return dict(original_instructions_checked=checked,watched_field_addresses=sorted(watched),
        absolute_and_immediate_candidates=hits,constant_HL_prefixes=prefixes,
        constant_DE_BC_prefixes=other_pairs,original_CPU_pair_controls=controls,
        CPU_execution_scope='synthetic_pair_controls_only_not_game_paths',
        source_map_sha256=sha256(source_map_bytes).hexdigest(),
        station_interrupt_source_sha256=sha256(interrupt_path.read_bytes()).hexdigest(),
        target_source_sha256=sha256((ROOT/target['path']).read_bytes()).hexdigest(),
        classifier_sha256={name:sha256((Path(__file__).parent/name).read_bytes()).hexdigest()
            for name in ('InspectRenderHeaderAbsoluteAccesses.py','CheckMapCharacterTextIdentity.py')},
        original_Action_absolute_operand_to_field_found=False,
        all_indexed_computed_block_stack_or_generated_accesses_exhausted=False,
        global_Unknown11_role_complete=False,CPU_execution=True)


def inspect_literal_index_bases(flow, flight, disk_hash, flow_hash):
    """Сопоставляет прямые базы с фактически закодированными смещениями полётных фаз."""
    fixed = {0xA111 + 64 * index for index in range(26)}
    watched = fixed | {address + 0x4000 for address in fixed}
    encoded_offsets = {register: {row['displacement'] for row in flight['sites'] if row['register'] == register}
                       for register in ('IX', 'IY')}
    candidates = []
    for group in flow:
        for row in group['instructions']:
            if match := re.fullmatch(r'LD (IX|IY),#([0-9A-F]{4})', row['operation']):
                base = int(match[2], 16)
                offsets = {address - base for address in watched if -128 <= address - base <= 127}
                if offsets:
                    candidates.append(dict(region=group['name'], instruction=row, register=match[1], base=base,
                                           signed_offsets=sorted(offsets),
                                           encoded_offsets=sorted(offsets & encoded_offsets[match[1]])))
    assert len(candidates) == 18
    counts = {base: sum(row['base'] == base for row in candidates)
              for base in (0xA0C0, 0xA780, 0xA783, 0xE14C)}
    assert counts == {0xA0C0: 11, 0xA780: 3, 0xA783: 3, 0xE14C: 1}
    viable, = [candidate for candidate in candidates if candidate['encoded_offsets']]
    assert (viable['region'], viable['instruction']['address'], viable['register'], viable['encoded_offsets']) == (
        'Action', 0xE145, 'IY', [5])
    related = REPORTS / 'MapCharacterTextIdentityVerification.json'
    related_raw = related.read_bytes()
    text_inventory = json.loads(related_raw)
    assert text_inventory['control_flow_sha256'] == flow_hash
    assert text_inventory['original_disk_sha256'] == disk_hash
    continuation, = text_inventory['full_current_text_address_inventory']['immediate_signed_index_base_candidates']
    assert continuation['row'] == viable['instruction']
    assert continuation['vector_IY_exit']['operation'] == 'JP (IY)'
    assert continuation['continuation_used_as_code_target'] and not continuation['indexed_text_consumer_on_this_route']
    viable.update(numeric_upper_alias=0xE151, equivalent_fixed_address=0xA151,
                  direct_base_used_as_projection_continuation=True)
    return dict(candidates=candidates, counted_by_base=counts,
                projection_evidence_path=related.relative_to(ROOT).as_posix(),
                projection_evidence_sha256=sha256(related_raw).hexdigest(),
                scope='unchanged_immediate_bases_and_original_flight_index_displacements',
                subsequent_pointer_arithmetic_or_patch_writers_excluded=False)


def byte11_operand(pc, operation, source):
    # физическое смещение одинаково, допустимое имя выбирается по точке обращения
    names = {0xF66A:'DecayCount', 0xF724:'DecayCount', 0x6124:'PlayerMissile',
             0xF59F:'PlayerMissile', 0xF630:'PlayerMissile', 0x64A6:'CargoAmount',
             0xE8EA:'AttackThreshold', 0xF212:'AttackThreshold', 0xF3E4:'AttackThreshold',
             0xF45E:'AttackThreshold', 0x7A61:'AttackThreshold'}
    if pc in (0x6DF4,0xEC7A):
        name='FVisualEffect.FrameHeight'
    elif pc in names:
        name='ActionRecordRole.'+names[pc]
        text=(ROOT/'Includes/Const/Include.inc').read_text('utf-8')
        block=text.split('module ActionRecordRole\n')[1].split('endmodule')[0]
        assert re.search(r'^'+names[pc]+r' +equ +FActionRecord\.Unknown11 ',block,re.M)
    else:
        assert pc in (0x790F,0x7DE5,0x7E55)
        name='FActionRecord.Unknown11'
    reg=re.search(r'\((I[XY])\s*\+\s*#11\)',operation)[1]
    indexed=re.compile(r'\('+reg+r'\s*\+\s*'+re.escape(name)+r'\)')
    assert any(indexed.search(line.partition(';')[0]) for line in source.splitlines()), (pc,name)
    return name


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    functions_bytes = (REPORTS / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    flow = json.loads(flow_bytes)
    action = next(row for row in flow if row['name'] == 'Action')
    sites, source_hashes = [], {}
    for row in action['instructions']:
        # Сверка всех зарегистрированных команд ACTION с исходными физическими байтами TRD.
        raw = bytes.fromhex(row['hex'])
        start = entries[row['slot']]['offset'] + row['offset']
        assert disk[start:start + len(raw)] == raw
        if not re.search(r'\(I[XY]\+#11\)', row['operation']):
            continue
        owner = [fn for fn in functions if fn['region'] == 'Action' and fn['slot'] == row['slot']
                 and fn['offset'] <= row['offset'] < fn['end_offset']]
        assert len(owner) == 1
        name, kind, role = SITES[row['address']]
        assert owner[0]['name'] == name
        source = ROOT / owner[0]['path']
        source_hashes[owner[0]['path']] = sha256(source.read_bytes()).hexdigest()
        # Проверка физически именованного поля в текущем исходнике владельца.
        field = 'FVisualEffect.FrameHeight' if kind == 'other_structure_read' else 'FActionRecord.Unknown11'
        operand = byte11_operand(row['address'], row['operation'], source.read_text('utf-8'))
        sites.append(dict(pc=row['address'], operation=row['operation'], original_hex=row['hex'],
            slot=row['slot'], offset=row['offset'], function=name, source=owner[0]['path'],
            field=field, source_operand=operand, kind=kind, local_role=role,
            entry_and_index_pointer_contract_required=True))
    assert {row['pc'] for row in sites} == set(SITES)
    code = {row['address']: row for row in action['instructions']}
    spawn_parameter_store = [code[pc] for pc in (
        0x7DD8, 0x7DDB, 0x7DDC, 0x7DDE, 0x7DDF, 0x7DE0, 0x7DE2, 0x7DE3, 0x7DE5
    )]
    assert bytes.fromhex(' '.join(row['hex'] for row in spawn_parameter_store)) == bytes.fromhex(
        'CD C6 EB 7D E6 55 6F 7C E6 2A A5 F6 20 DD 77 11'
    )
    low_mask = int(code[0x7DDC]['hex'][2:], 16)
    high_mask = int(code[0x7DE0]['hex'][2:], 16)
    assert low_mask & high_mask == 0
    guard = [code[pc] for pc in (0x7E42, 0x7E45, 0x7E47, 0x7E49, 0x7E4B)]
    # Проверка несовместимых последовательных условий без изменения A между сравнениями.
    assert [row['operation'] for row in guard] == [
        'LD A,(IX+#12)', 'CP #06', 'JR NZ,#7E5D', 'CP #07', 'JR NZ,#7E5D']
    assert not any(value == 6 and value == 7 for value in range(256))
    # Проверка вычисляемого адреса количества груза, который отсутствует в индексной выборке выше.
    from VerifySources import structure_symbols
    symbols = structure_symbols()
    fields = {name: symbols[name.upper()] for name in (
        'FActionRecord', 'FActionRecord.ClassCode', 'FActionRecord.PickupKind', 'FActionRecord.Unknown11')}
    assert (fields['FActionRecord'], fields['FActionRecord.ClassCode'],
            fields['FActionRecord.PickupKind'], fields['FActionRecord.Unknown11']) == (64, 18, 35, 17)
    amount_prefix = [code[pc] for pc in (0x73B1, 0x73B2, 0x73B4, 0x73B5, 0x73B6, 0x73B8)]
    amount_body = [code[pc] for pc in (0x73C9, 0x73CA, 0x73CC, 0x73CD, 0x73CE, 0x73D0, 0x73D1)]
    assert [row['operation'] for row in amount_prefix] == [
        'LD A,L', 'ADD A,#12', 'LD L,A', 'LD A,(HL)', 'CP #13', 'JR Z,#73C9']
    assert [row['operation'] for row in amount_body] == [
        'LD A,L', 'ADD A,#11', 'LD L,A', 'LD E,(HL)', 'ADD A,#EE', 'LD L,A', 'LD A,(HL)']
    records_path = ROOT / 'Source/Action/Data/ObjectRecords.asm'
    records_text = records_path.read_text('utf-8')
    labels = re.findall(r'^(\w+):\s+FActionRecord\s*\{', records_text, re.M)
    assert labels == [f'Record{index:02X}' for index in range(25)] + ['EndMarker']
    quantity_domains = []
    for index in range(26):
        base = 0xA100 + 64 * index
        high, low = base & 0xFF00, base & 255
        class_address = high | ((low + 0x12) & 255)
        kind_address = high | (((class_address & 255) + 0x11) & 255)
        amount_address = high | (((kind_address & 255) + 0xEE) & 255)
        assert class_address == base + fields['FActionRecord.ClassCode']
        assert kind_address == base + fields['FActionRecord.PickupKind']
        assert amount_address == base + fields['FActionRecord.Unknown11']
        quantity_domains.append(dict(index=index, physical_label=labels[index], base=base, class_address=class_address,
            kind_address=kind_address, amount_address=amount_address))
    # Поиск той же формы операнда во всех зарегистрированных полётных фазах.
    from InspectFlightIndexedAccesses import inspect as inspect_flight
    flight = inspect_flight()
    cross_phase = [row for row in flight['sites'] if row['displacement'] == 0x11]
    assert len(cross_phase) == 16
    assert {(row['region'], row['PC']) for row in cross_phase} == {
        ('Action', pc) for pc in SITES} | {('Voxel', 0xEC7A)}
    voxel = next(group for group in json.loads(flow_bytes) if group['name'] == 'Voxel')
    voxel_code = {row['address']: row for row in voxel['instructions']}
    # Проверка границы обычного списка эффектов, а не предположение по одному смещению 11.
    assert code[0x6CF7]['operation'] == 'LD IY,#A783'
    assert [voxel_code[pc]['operation'] for pc in (0xEC33, 0xEC36, 0xEC38, 0xEC3B, 0xEC3C, 0xEC3D)] == [
        'LD BC,#0012', 'ADD IY,BC', 'LD A,(IY+#07)', 'AND A', 'RET M', 'JR NZ,#EC36']
    assert voxel_code[0xEC7A]['operation'] == 'LD (IY+#11),#00'
    assert symbols['FVISUALEFFECT'] == 18 and symbols['FVISUALEFFECT.FRAMEHEIGHT'] == 17
    effect_bases = [0xA795 + 18 * index for index in range(8)]
    effect_height_addresses = [base + 17 for base in effect_bases]
    stop_state = 0xA795 + 18 * 8 + 7
    assert stop_state == 0xA82C
    assert disk[entries[17]['offset'] + stop_state - 0x6000] == 255
    assert not set(effect_height_addresses) & {row['amount_address'] for row in quantity_domains}
    effect_source = 'Source/Voxel/AllocateEffect.asm'
    assert 'FVisualEffect.FrameHeight' in (ROOT / effect_source).read_text('utf-8')
    source_hashes[effect_source] = sha256((ROOT / effect_source).read_bytes()).hexdigest()
    absolute_accesses = inspect_absolute_and_constant_accesses(flow,functions,entries,disk,symbols)
    literal_index_bases = inspect_literal_index_bases(flow, flight, manifest['sha256'], sha256(flow_bytes).hexdigest())
    kinds = {kind: sum(row['kind'] == kind for row in sites) for _, kind, _ in SITES.values()}
    result = dict(passed=True, method='original_ACTION_index_displacement_11_inventory',
        original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        owner_source_sha256=source_hashes,
        original_ACTION_instructions_checked=len(action['instructions']),
        explicit_index_sites=len(sites), object_record_sites=14,
        literal_index_base_inspection=literal_index_bases,
        absolute_and_constant_field_address_inspection=absolute_accesses,
        other_structure_sites=1, counts_by_kind=kinds, sites=sites,
        flight_phase_displacement_11=dict(instructions_checked=flight['checked_instructions_by_phase'],
            sites=cross_phase, total_sites=16, object_record_form_sites=14,
            other_structure_form_sites=2,
            inventory_producer_sha256=flight['source_script_sha256'],
            voxel_height_writer=dict(pc=0xEC7A, code_bank=3, data_bank=2, field='FVisualEffect.FrameHeight',
                ordinary_wrapper_pc=0x6CF7, initial_IY=0xA783, effect_bases=effect_bases,
                height_addresses=effect_height_addresses, state_terminator=stop_state,
                original_state_terminator=255, object_quantity_addresses_disjoint=True,
                normal_wrapper_entry_and_negative_terminator_preserved_required=True,
                other_IY_inputs_corrupted_terminator_and_mid_entries_not_excluded=True)),
        finish_spawn_parameter_store=dict(instructions=spawn_parameter_store,
            low_mask=low_mask, high_mask=high_mask, mask_intersection=low_mask & high_mask,
            original_parameter=0x20, parameter_operand=0x7DE4, random_result_affects_stored_byte=False),
        local_dead_store_guard=guard, local_dead_store_requires_same_A_equal_6_and_7=True,
        computed_cargo_quantity_read=dict(class_prefix=amount_prefix, amount_body=amount_body,
            kind_read_pc=0x73CD, quantity_read_pc=0x73D1, required_class=0x13,
            domains_for_26_aligned_records=quantity_domains, whole_byte_read_without_mask=True,
            valid_target_record_base_before_73B1_required=True,
            actual_callers_and_target_selection_not_executed=True),
        structure_source_sha256=sha256((ROOT / 'Includes/Structs/ActionObjectRecord.inc').read_bytes()).hexdigest(),
        object_records_source_sha256=sha256(records_path.read_bytes()).hexdigest(),
        record_pointer_domains_not_proved_by_numeric_displacement=True,
        computed_HL_DE_BC_shifted_index_block_stack_ROM_and_generated_accesses_not_exhausted=True,
        locally_unreachable_block_not_global_entry_exclusion=True,
        global_field_role_complete=False, field_renamed=False,
        CPU_execution=True,CPU_execution_scope='synthetic_DE_BC_constant_prefix_controls_only',
        assembly_executed=False, native_execution=False)
    (REPORTS / 'ActionRecordByte11AccessesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('15 индексных мест, 14 для FActionRecord и одно для FVisualEffect.FrameHeight.')
    print('Все полётные фазы: 16 мест, дополнительный писатель Voxel EC7A задаёт FrameHeight эффекта.')
    return result


if __name__ == '__main__':
    inspect()
