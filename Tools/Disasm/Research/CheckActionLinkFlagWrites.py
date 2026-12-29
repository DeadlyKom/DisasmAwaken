"""Квалифицированные писатели LinkFlags, исходные байты и все значения флагового байта.

Документация: ../../../Docs/ActionLinkFlagWrites.md
Адресные псевдонимы: ../../../Docs/ActionLinkFlagWrites.md#абсолютные-адреса-и-отдельное-событие-player
Документация: ../../../Docs/ActionObjectRecords.md
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from CheckIntro import ROOT
from CheckActionParameterActivation import flat_action
from CheckMusic import Simulator, get_registers, PC
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from SourcePresentation import instructions
from VerifySources import structure_symbols

INDIRECT = {'CreateLinkedMissileRecord': 0x613B, 'ApplyPendingRecordLink': 0x6365}
BITS = {'ActionLinkFlagsConst.BackLinkBit': 0, 'ActionArrivalConst.RocketAttackBit': 1,
        'ActionArrivalConst.RocketHitBit': 2, 'ActionLinkFlagsConst.AntimissileBit': 3}


class WriteMemory(bytearray):
    recording = False

    def __setitem__(self, address, value):
        if self.recording:
            assert isinstance(address, int)
            self.writes.append((address, value))
        super().__setitem__(address, value)


def zero_origin(rows, index):
    """Локальное доказательство A=0, между XOR и записью разрешены только сохраняющие A присваивания."""
    for previous in range(index - 1, -1, -1):
        operation = re.sub(r'\s', '', rows[previous]['operation'])
        if operation == 'XORA':
            return dict(xor_pc=rows[previous]['address'], sequential_fragment_required=True,
                        instructions_before_store=index - previous,
                        original_hex=''.join(row['hex'] for row in rows[previous:index + 1]))
        assert re.fullmatch(r'LD\(I[XY]\+#[0-9A-F]{2}\),(A|#[0-9A-F]+)', operation), operation
    raise AssertionError('Перед записью LinkFlags из A не доказан XOR A')


def instruction_operations(text):
    # Проверки адресов в исходнике не занимают байтов и не имеют строки дизассемблера.
    return [op for op in instructions(text) if op.split(maxsplit=1)[0].lower()!='assert']


def collect(disk, entries):
    flow = json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    functions = json.loads((ROOT / 'Tools/Disasm/Reports/Functions.json').read_bytes())
    views = {region['name']: region for region in flow}
    writers, readers = [], []
    # Проверка соответствия каждого символизованного операнда физическому представлению инструкции.
    for function in functions:
        text = (ROOT / function['path']).read_text(encoding='utf-8-sig')
        operations = instruction_operations(text)
        selected = [i for i, operation in enumerate(operations)
                    if 'FActionRecord.LinkFlags' in operation and not operation.startswith('LD BC,')]
        if function['name'] in INDIRECT:
            selected += [i for i, operation in enumerate(operations)
                         if operation.startswith('SET ') and '(HL)' in operation]
        if not selected:
            continue
        rows = [row for row in views[function['region']]['instructions']
                if row['slot'] == function['slot'] and function['offset'] <= row['offset'] < function['end_offset']]
        assert len(rows) == len(operations)
        # Проверка всех байтов процедуры, включая фрагменты происхождения A и адреса через HL.
        for row in rows:
            origin = entries[row['slot']]['offset'] + row['offset']
            data = bytes.fromhex(row['hex'])
            assert disk[origin:origin + len(data)] == data
        for index in selected:
            row, source = rows[index], operations[index]
            operation = re.sub(r'\s', '', row['operation'])
            item = dict(path=function['path'], function=function['name'], region=function['region'],
                pc=row['address'], slot=row['slot'], offset=row['offset'], source_operation=source,
                original_operation=row['operation'], original_hex=row['hex'])
            if match := re.fullmatch(r'SET([0-7]),\((I[XY]\+#0C|HL)\)', operation):
                bit, operand = int(match[1]), match[2]
                assert bit in (0, 1, 2, 3)
                name = re.fullmatch(r'SET\s+([A-Za-z0-9_.]+),\s*\(.+\)', source)[1]
                assert BITS[name] == bit
                if operand == 'HL':
                    assert row['address'] == INDIRECT[function['name']]
                    previous = [re.sub(r'\s', '', value['operation']) for value in rows[:index]]
                    if function['name'] == 'ApplyPendingRecordLink':
                        assert previous[-2:] == ['LDBC,#000C', 'ADDHL,BC']
                        item['address_precondition'] = 'HL_from_aligned_PendingRecord_plus_0C'
                    else:
                        assert previous[-4:] == ['CALL#E6A7', 'LDA,L', 'ADDA,#0C', 'LDL,A']
                        assert operations[index - 4] == 'CALL Action.RecordIndexToAddress.Entry'
                        item['address_precondition'] = 'RecordIndexToAddress_then_low_byte_plus_0C_without_carry'
                item.update(kind='set_bit', bit=bit, operand=operand)
                writers.append(item)
            elif match := re.fullmatch(r'LD\((I[XY])\+#0C\),(A|#00)', operation):
                item.update(kind='clear_byte', operand=match[1] + '+#0C')
                if match[2] == 'A':
                    item['A_origin'] = zero_origin(rows, index)
                    # Проверка отказа доказательства при неизвестном A и при его перезаписи после XOR.
                    origin = index - item['A_origin']['instructions_before_store']
                    for changed, replacement in ((origin, 'OR A'), (index - 1, 'LD A,#FF')):
                        altered = list(rows)
                        altered[changed] = dict(rows[changed], operation=replacement)
                        try:
                            zero_origin(altered, index)
                        except AssertionError:
                            pass
                        else:
                            raise AssertionError('Принято недоказанное нулевое A')
                    item['A_origin']['negative_controls_rejected'] = 2
                else:
                    item['literal_zero'] = True
                writers.append(item)
            else:
                assert operation in ('LDA,(IX+#0C)', 'BIT3,(IX+#0C)'), operation
                readers.append(item)
    assert len(writers) == 17 and len(readers) == 2
    assert Counter(row['kind'] for row in writers) == {'clear_byte': 10, 'set_bit': 7}
    assert sum('A_origin' in row for row in writers) == 3
    return writers, readers


def inspect_pointer_writes(reports, manifest, action, lower_targets, all_targets):
    """Пересечение с условными областями обычных косвенных записей ACTION."""
    source = reports / 'ActionPointerStoresInspection.json'
    raw = source.read_bytes()
    inventory = json.loads(raw)
    assert inventory['passed'] and inventory['original_disk_sha256'] == manifest['sha256']
    assert inventory['source_script_sha256'] == sha256(
        Path(__file__).with_name('InspectActionPointerStores.py').read_bytes()).hexdigest()
    for key, name in (('control_flow_sha256', 'ControlFlow.json'), ('source_map_sha256', 'SourceMap.json'),
                      ('modified_code_registry_sha256', 'ModifiedCode.json')):
        assert inventory[key] == sha256((reports / name).read_bytes()).hexdigest(), name
    domains = {'address', 'addresses', 'range_end_exclusive',
               'virtual_range_end_exclusive', 'addresses_modulo_64'}
    intersections, unresolved = {}, []
    for index, row in enumerate(inventory['sites']):
        pc = row['PC']
        domain = row.get('conditional_destination_domain')
        if domain is None:
            unresolved.append(dict(region=row['region'], PC=pc, source=row['source']))
            continue
        kind, = domains.intersection(domain)
        bounds = domain[kind]
        if kind == 'address':
            touched = all_targets & {bounds}
        elif kind == 'addresses':
            touched = all_targets.intersection(bounds)
        elif kind == 'addresses_modulo_64':
            assert domain['record_base_alignment'] == 64
            touched = {address for address in all_targets if address % 64 in bounds}
        else:
            lo, hi = bounds
            touched = {address for address in all_targets if lo <= address < hi}
        if touched:
            assert row['region'] == 'Action' and pc not in intersections
            intersections[pc] = dict(PC=pc, source=row['source'], certificate_site=index,
                                     possible_numeric_addresses=sorted(touched), conditional_domain=domain)
    assert set(intersections) == {0x613B, 0x6365, 0x740C, 0xEAB0}
    assert unresolved == [dict(region='Action', PC=0xD1C0, source='Source/Action/PolygonFillRows.asm')]
    assert intersections[0x613B]['possible_numeric_addresses'] == sorted(lower_targets)
    assert intersections[0x6365]['possible_numeric_addresses'] == sorted(all_targets)
    assert intersections[0x740C]['possible_numeric_addresses'] == [0xA78C]
    child = intersections[0xEAB0]
    assert child['conditional_domain']['record_offset'] == 12
    assert child['conditional_domain']['constant_value'] == 0
    assert [action[pc]['operation'] for pc in (0xEAAF, 0xEAB0)] == ['XOR A', 'LD (DE),A']
    assert len(child['possible_numeric_addresses']) == 25
    return dict(certificate_report_sha256=sha256(raw).hexdigest(), sites=len(inventory['sites']),
                excluded_under_conditions=len(inventory['sites']) - len(intersections) - len(unresolved),
                overlapping_sites=list(intersections.values()), sites_without_certificate=unresolved,
                child_uses_original_sequential_initializer=True, global_exclusion_proved=False)


def inspect_indexed_operand_domain():
    """Все индексные #0C пяти полётных областей, включая совпавшие смещения других структур."""
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    flow=json.loads(flow_bytes)
    functions=json.loads((reports/'Functions.json').read_bytes())
    regions={'Action','ActionBoot','Controls','ThreeD','Voxel'}
    other_fields={0x6DA4:'FVisualEffect.',0x6DAC:'FVisualEffect.',0xEC67:'FVisualEffect.',
                  0xE423:'FActionRenderNode.Components.Component2.Low',
                  0xE43A:'FActionRenderNode.Components.Component2.Low'}
    counts={};indexed=[];other=[];absolute_record=[];absolute_player=[];pointer_literals=[]
    record_fields={0xA100+64*index+12 for index in range(26)}
    player_field=0xA78C
    lower_targets=record_fields|{player_field}
    all_targets=lower_targets|{address+0x4000 for address in lower_targets}
    global_absolute=[];global_instruction_count=0
    for region in flow:
        is_flight=region['name'] in regions
        if is_flight:counts[region['name']]=len(region['instructions'])
        for row in region['instructions']:
            raw=bytes.fromhex(row['hex']);start=entries[row['slot']]['offset']+row['offset']
            assert disk[start:start+len(raw)]==raw
            global_instruction_count+=1
            operation=row['operation']
            if operand := absolute_operand(raw):
                mode,address,width=operand
                touched=all_targets&{(address+n)&65535 for n in range(width or 2)}
                if touched:
                    global_absolute.append(dict(region=region['name'],pc=row['address'],slot=row['slot'],
                        operation=operation,mode=mode,operand_address=address,matched_addresses=sorted(touched)))
            if not is_flight:continue
            # Поиск абсолютных обращений и непосредственных баз, PLAYER учитывается отдельно.
            if not operation.startswith(('IN ','OUT ')):
                pair=r'(?:HL|DE|BC|SP|IX|IY)'
                width=2 if re.fullmatch(r'LD '+pair+r',\(#[0-9A-F]{4}\)|LD \(#[0-9A-F]{4}\),'+pair,operation) else 1
                for match in re.finditer(r'\(#([0-9A-F]{4})\)',operation):
                    address=int(match[1],16);touched={(address+n)&65535 for n in range(width)}
                    overlap=touched&record_fields
                    if overlap:
                        absolute_record.append(dict(region=region['name'],pc=row['address'],operation=operation,
                            slot=row['slot'],offset=row['offset'],addresses=sorted(overlap),width=width))
                    if player_field in touched:
                        owner=next(f for f in functions if f['region']==region['name'] and f['slot']==row['slot']
                                   and f['offset']<=row['offset']<f['end_offset'])
                        assert 'ActionPanelEvents.Value.Flags' in (ROOT/owner['path']).read_text('utf-8')
                        absolute_player.append(dict(region=region['name'],pc=row['address'],operation=operation,
                            slot=row['slot'],offset=row['offset'],path=owner['path'],width=width,
                            context='separate_PLAYER_panel_event_flags_not_canonical_record_array'))
                immediate=re.fullmatch(r'LD '+pair+r',#([0-9A-F]{4})',operation)
                if immediate:
                    address=int(immediate[1],16)
                    targets={address,(address+1)&65535}&(record_fields|{player_field})
                    if targets:
                        owner=next(f for f in functions if f['region']==region['name'] and f['slot']==row['slot']
                                   and f['offset']<=row['offset']<f['end_offset'])
                        pointer_literals.append(dict(region=region['name'],pc=row['address'],
                            operation=operation,possible_addresses=sorted(targets),path=owner['path']))
            if not re.search(r'\(I[XY]\s*\+\s*#0C\)',row['operation']):continue
            owner=next(f for f in functions if f['region']==region['name'] and f['slot']==row['slot']
                       and f['offset']<=row['offset']<f['end_offset'])
            own_rows=[i for i in region['instructions'] if i['slot']==owner['slot']
                      and owner['offset']<=i['offset']<owner['end_offset']]
            own_operations=instruction_operations((ROOT/owner['path']).read_text('utf-8-sig'))
            assert len(own_rows)==len(own_operations)
            source=own_operations[own_rows.index(row)]
            item=dict(region=region['name'],pc=row['address'],operation=row['operation'],
                      path=owner['path'],source_operation=source)
            if row['address'] in other_fields:
                assert other_fields[row['address']] in source
                other.append(item)
            else:
                assert 'FActionRecord.LinkFlags' in source
                indexed.append(item)
    writers,readers=collect(disk,entries)
    assert sum(counts.values())==25702 and len(indexed)==17 and len(other)==5
    assert not absolute_record
    assert len(pointer_literals)==1 and pointer_literals[0]['region']=='Action'
    assert pointer_literals[0]['pc']==0x7409 and pointer_literals[0]['operation']=='LD HL,#A78C'
    assert pointer_literals[0]['possible_addresses']==[player_field]
    assert pointer_literals[0]['path']=='Source/Action/RequestAimOrCollectTarget.asm'
    pointer_literals[0]['context']='PLAYER_fixed_cost_event_in_collector'
    assert [(item['region'],item['pc'],item['operation'],item['slot']) for item in absolute_player]==[
        ('Action',0xA8EB,'LD A,(#A78C)',17),('Action',0xA8F4,'LD (#A78C),A',17),
        ('Action',0xA942,'LD (#A78C),A',17),('Action',0xA952,'LD (#A78C),A',17)]
    contexts={
        ('Station',0x9BE3): (0xA10C,'LD (WindowFillChain.State + FWindowReturnChain.Row5), HL','station_window_return_chain_row_5'),
        ('Music',0xE6B3): (0xE2CC,'LD (MusicState.SlideReloadC), A','music_bank3_channel_C_slide_reload'),
        ('Music',0xE6CE): (0xE2CC,'LD (MusicState.SlideReloadC), A','music_bank3_channel_C_slide_reload'),
        ('Action',0xE145): (0xE14C,'LD IY, .ResumeXform','render_transform_continuation_address'),
        ('Action',0xE56A): (0xE68C,'LD (ActionOffsetState.Original0), HL','render_offset_restore_operand'),
    }
    player_sites={row['pc'] for row in absolute_player+pointer_literals}
    assert {(row['region'],row['pc']) for row in global_absolute} == set(contexts)|{('Action',pc) for pc in player_sites}
    for candidate in global_absolute:
        key=candidate['region'],candidate['pc']
        if key not in contexts:
            assert candidate['operand_address']==player_field
            candidate['context']='separate_PLAYER_panel_event_flags'
            continue
        address,source_operation,context=contexts[key]
        assert candidate['operand_address']==address and candidate['matched_addresses']==[address]
        region=next(group for group in flow if group['name']==key[0])
        row=next(row for row in region['instructions'] if row['address']==key[1] and row['slot']==candidate['slot'])
        owner=next(f for f in functions if f['region']==key[0] and f['slot']==row['slot']
                   and f['offset']<=row['offset']<f['end_offset'])
        own_rows=[i for i in region['instructions'] if i['slot']==owner['slot']
                  and owner['offset']<=i['offset']<owner['end_offset']]
        own_operations=instruction_operations((ROOT/owner['path']).read_text('utf-8-sig'))
        assert len(own_rows)==len(own_operations) and own_operations[own_rows.index(row)]==source_operation
        candidate.update(context=context,path=owner['path'])
    assert {row['pc'] for row in other}==set(other_fields)
    assert {row['pc'] for row in readers}=={0xF759,0xF79D}
    action={row['address']:row for region in flow if region['name']=='Action' for row in region['instructions']}
    prefix=[action[pc] for pc in (0xF759,0xF75C,0xF75D,0xF760,0xF762)]
    assert [row['operation'] for row in prefix[:2]]==['LD A,(IX+#0C)','AND A']
    assert prefix[2]['operation'].startswith('JP Z,') and prefix[3]['operation']=='BIT 1,A'
    assert prefix[4]['operation'].startswith('JP NZ,')
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(),original_instruction_counts=counts,
        original_instructions_checked=sum(counts.values()),indexed_LinkFlags_sites=indexed,
        other_structure_indexed_0C_sites=other,explicit_readers=readers,
        qualified_writers_including_HL=len(writers),SET_read_modify_write_in_writer_set=True,
        canonical_record_field_addresses=sorted(record_fields),separate_PLAYER_flags_address=player_field,
        absolute_record_field_accesses=absolute_record,absolute_PLAYER_flags_accesses=absolute_player,
        all_registered_regions_absolute_and_immediate_alias_scan=dict(
            checked_original_instructions=global_instruction_count,high_alias_requires_bank=2,
            decoder_source_sha256=sha256(Path(__file__).with_name('InspectRenderHeaderAbsoluteAccesses.py').read_bytes()).hexdigest(),
            numerical_candidates=global_absolute,known_record_array_accesses_found=False),
        immediate_pair_pointer_candidates_to_fields_or_preceding_byte=pointer_literals,
        action_pointer_writes=inspect_pointer_writes(reports, manifest, action, lower_targets, all_targets),
        absolute_scan_word_overlap_and_16_bit_wrap_checked=True,absolute_scan_excludes_port_operands=True,
        full_byte_then_bit1_prefix=[dict(pc=row['address'],operation=row['operation']) for row in prefix],
        computed_block_stack_and_ROM_accesses_exhausted=False,generated_code_exhausted=False,
        high_bits_independent_game_roles_proved=False,CPU_executed=False,
        assembly_executed=False,native_execution=False)
    (reports/'ActionLinkFlagsIndexedOperandDomainInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('25702 инструкции, 22 индексных #0C, пять относятся к другим структурам, два явных читателя LinkFlags.')
    return report


def compare_pending_link_writers(disk, entry):
    from CheckActionArchivedFileEnd import read_space_file
    from CheckControlsArchivedHyperEffect import read_entry
    from CheckControlsAuthorDemoHyperJump import MAIN, unpack

    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    space, _ = read_space_file(archives / 'ArchiveAwakenSpace.zip')
    with ZipFile(archives / 'ArchiveAwakenAuthor.zip') as archive:
        demo = unpack(archive.read('AWAKEN_D.SCL'), MAIN)
    with ZipFile(archives / 'ArchiveAwakenSources.zip') as archive:
        origin, sp, _ = read_entry(archive.read('awk5.trd'), b'SP      C')
    assert origin == 0x6000
    start = entry['offset'] + 0x598
    current = disk[start:start + 0x25]
    fragment = bytes.fromhex('010C0009 CBC6 2B 4E361A 7DC6076F46')
    assert current[:6] == bytes.fromhex('2100007DB4C8') and current[6:6 + len(fragment)] == fragment
    assert current[-4:] == bytes.fromhex('79FE1AC8')

    # Три слова после формирования связи зависят от раскладки кода и потоков AY.
    offsets = (0x19, 0x1C, 0x1F)
    new_operands = (0x635C, 0xEF3B, 0xECA9)
    revisions = (
        ('SPACE.SCL:SPACE.C', space, 0x78CA, (0x78CB, 0xEB12, 0xE8C1)),
        ('AWAKEN_D.SCL:SPACE.C', demo, 0x6847, (0x6575, 0xF33B, 0xF0A9)),
        ('awk5.trd:SP.C', sp, 0x6598, (0x635C, 0xEF4C, 0xECBA)),
    )
    comparisons = []
    for name, image, address, old_operands in revisions:
        block = bytearray(image[address - origin:address - origin + len(current)])
        replacements = []
        for offset, old, new in zip(offsets, old_operands, new_operands):
            assert block[offset:offset + 2] == old.to_bytes(2, 'little')
            assert current[offset:offset + 2] == new.to_bytes(2, 'little')
            if old != new:
                replacements.append(dict(archived_operand=address + offset, before=old, after=new))
            block[offset:offset + 2] = new.to_bytes(2, 'little')
        assert block == current
        comparisons.append(dict(file=name, archived_storage_address=address,
            set_bit0_storage_address=address + 10, normalized_operands=replacements,
            matched_bytes=len(current), source_payload_sha256=sha256(image).hexdigest()))
    return dict(current_runtime_entry=0x635B, current_runtime_set_bit0=0x6365,
                current_file_offset=0x598, revisions=comparisons,
                historical_storage_addresses_are_not_asserted_execution_addresses=True,
                establishes_roles_of_high_bits=False)


def inspect_paired_writer_closure(original, writers):
    """Замыкание значений при последовательном выполнении противоракетной пары."""
    pair = [writer for writer in writers if writer.get('bit') == 3]
    assert len(pair) == 1 and pair[0]['pc'] == 0x727B
    assert original[0x7277:0x727F] == bytes.fromhex('DD CB 0C C6 DD CB 0C DE')
    initial_bytes = [original[0xA10C + 64 * slot] for slot in range(26)]
    assert initial_bytes == [0] * 26
    memory = WriteMemory(original)
    cpu = Simulator(memory)
    for value in range(256):
        memory[0xA10C] = value
        cpu.registers[:] = get_registers(dict(PC=0x7277, IX=0xA100, SP=0xBFFE), None, False)
        memory.writes, memory.recording = [], True
        cpu.run()
        assert cpu.registers[PC] == 0x727B
        cpu.run()
        memory.recording = False
        assert cpu.registers[PC] == 0x727F
        assert memory.writes == [(0xA10C, value | 1), (0xA10C, value | 9)]

    masks = {1 << writer['bit'] for writer in writers if writer.get('kind') == 'set_bit' and writer['bit'] != 3}
    assert masks == {1, 2, 4}

    def closure(or_masks):
        values = {0}
        while True:
            next_values = values | {value | mask for value in values for mask in or_masks}
            if next_values == values:
                return sorted(values)
            values = next_values

    values = closure(masks | {9})
    assert values == [0, 1, 2, 3, 4, 5, 6, 7, 9, 11, 13, 15]
    assert closure(masks | {8, 9}) == list(range(16))
    return dict(initial_slot_bytes=initial_bytes, includes_end_marker_as_physical_byte=True,
        consecutive_pair_pcs=[0x7277, 0x727B], pair_CPU_cases=256, independent_OR_masks=sorted(masks),
        pair_OR_mask=9, reset_value=0, closure_values=values, isolated_SET3_control_values=list(range(16)),
        isolated_entry_at_second_SET_excluded_by_precondition_only=True,
        game_reachability_of_combinations_proved=False, other_writers_excluded_by_model_only=True)


def inspect_pair_entries(disk, entries, original):
    """Проверка целей, которые могли бы пропустить первый SET или начать внутри пары."""
    reports = ROOT / 'Tools/Disasm/Reports'
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    functions_bytes = (reports / 'Functions.json').read_bytes()
    flow = json.loads(flow_bytes)
    interior = range(0x7278, 0x727F)
    operand = re.compile(r'#727[89A-E]\b')
    instruction_count = 0
    straight_line = []
    for region in flow:
        assert not any(target in interior for kind in ('roots', 'calls', 'branches') for target in region[kind])
        assert all(row.get('target') not in interior for row in region['unresolved'])
        for row in region['instructions']:
            data = bytes.fromhex(row['hex'])
            address = entries[row['slot']]['offset'] + row['offset']
            assert disk[address:address + len(data)] == data
            assert not operand.search(row['operation']), (region['name'], row)
            instruction_count += 1
            if region['name'] == 'Action' and 0x7275 <= row['address'] < 0x727F:
                straight_line.append(row)
    assert [(row['address'], row['hex']) for row in straight_line] == [
        (0x7275, 'dde1'), (0x7277, 'ddcb0cc6'), (0x727B, 'ddcb0cde')]
    assert not any(row['region'] == 'Action' and row['address'] in interior for row in json.loads(functions_bytes))

    entry = entries[17]['offset']
    table_targets = {}
    for name, address, offset, count in (('keyboard', 0x7017, 0x1254, 27),
            ('classes', 0x64F0, 0x072D, 26), ('states', 0xEF50, 0x8F50, 22)):
        data = bytes(original[address:address + count * 2])
        assert data == disk[entry + offset:entry + offset + count * 2]
        targets = [int.from_bytes(data[i:i + 2], 'little') for i in range(0, len(data), 2)]
        assert all(target not in interior for target in targets)
        table_targets[name] = targets
    assert table_targets['keyboard'].count(0x722E) == 1
    return dict(control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(), verified_instruction_count=instruction_count,
        candidate_target_interval_inclusive=[interior.start, interior.stop - 1], verified_original_predecessors=straight_line,
        direct_targets_or_registered_action_entries_in_interval=[], original_callback_table_targets=table_targets,
        computed_or_generated_targets_exhaustively_checked=False)


def main():
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {entry['slot']: entry for entry in manifest['entries']}
    assert structure_symbols()['FACTIONRECORD.LINKFLAGS'] == 12
    # Проверка четырёх именованных разрядов в фактических константах проекта.
    constants = (ROOT / 'Includes/Const/Include.inc').read_text(encoding='utf-8-sig')
    for name, expected in BITS.items():
        module, field = name.split('.')
        block = re.search(r'\bmodule\s+' + module + r'\b(.*?)\bendmodule\b', constants, re.S)[1]
        match = re.search(r'^' + field + r'\s+equ\s+#([0-9A-F]+)\b', block, re.M)
        assert match and int(match[1], 16) == expected
    writers, readers = collect(disk, entries)
    original = bytearray(flat_action())
    # Проверка наблюдателя записи отдельной реальной инструкцией CPU.
    probe = WriteMemory(original)
    probe[0x4000:0x4003] = bytes.fromhex('320ca1')
    cpu = Simulator(probe)
    cpu.registers[PC], cpu.registers[0] = 0x4000, 0x6B
    probe.writes, probe.recording = [], True
    cpu.run()
    assert probe.writes == [(0xA10C, 0x6B)]
    counts = Counter()
    # Проверка каждого исходного писателя на всех байтах и трёх физических слотах.
    for writer in writers:
        pc = writer['pc']
        data = bytes.fromhex(writer['original_hex'])
        assert original[pc:pc + len(data)] == data
        for slot in (0, 12, 24):
            base = 0xA100 + 64 * slot
            address = base + 12
            for value in range(256):
                memory = WriteMemory(original)
                memory[address] = value
                cpu = Simulator(memory)
                initial = get_registers(dict(PC=pc, HL=address, DE=0x1357, BC=0x2468,
                    AF=0x0044, IX=base, IY=base, SP=0xBFFE), None, False)
                cpu.registers[:] = initial
                memory.writes, memory.recording = [], True
                cpu.run()
                memory.recording = False
                expected = 0 if writer['kind'] == 'clear_byte' else value | (1 << writer['bit'])
                assert memory.writes == [(address, expected)] and memory[address] == expected
                assert cpu.registers[PC] == pc + len(data)
                assert all(cpu.registers[i] == initial[i] for i in (*range(15), *range(16, 24), 26, 27))
                if writer['kind'] == 'set_bit':
                    assert (expected & 0xF0) == (value & 0xF0)
                counts[writer['kind']] += 1
    assert sum(counts.values()) == 13056
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_map_sha256=sha256((ROOT / 'Tools/Disasm/Reports/SourceMap.json').read_bytes()).hexdigest(),
        qualified_writer_sites=17, named_indexed_reader_sites=2, writers=writers, readers=readers,
        bit_constants=BITS, cases=sum(counts.values()), case_counts=dict(counts),
        paired_writer_closure=inspect_paired_writer_closure(original, writers),
        paired_writer_entry_audit=inspect_pair_entries(disk, entries, original),
        pending_link_writer_lineage=compare_pending_link_writers(disk, entries[17]),
        all_256_old_flag_bytes=True, record_slots=[0, 12, 24],
        CPU_write_probe_passed=True, single_writer_exact_write_and_preserved_registers_checked=True,
        R_T_and_bus_cycle_sequence_not_independently_checked=True,
        SET_writers_preserve_high_four_bits=True, zero_writers_clear_entire_byte=True,
        three_A_writers_have_local_XOR_zero_provenance=True,
        A_zero_provenance_negative_controls_rejected=6,
        A_proof_requires_sequential_fragment_without_middle_entry_or_interference=True,
        indirect_HL_proof_requires_documented_record_base_or_index=True,
        flat_single_instruction_execution_without_banking_or_parent_calls=True,
        other_indirect_block_stack_generated_or_ROM_writers_excluded=False,
        global_runtime_writer_graph_complete=False, high_bit_native_origin_or_game_meaning_proved=False,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    target = ROOT / 'Tools/Disasm/Reports/ActionLinkFlagWritesVerification.json'
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, sites=17, cases=result['cases'], counts=dict(counts))))


def inspect_high_nibble_reader_equivalence():
    """Сравнение полного контекста известных читателей, без объявления всего графа доступа закрытым."""
    domain = inspect_indexed_operand_domain()
    flat = bytearray(flat_action())
    flow = json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    code = {row['address']:row for region in flow if region['name'] == 'Action'
            for row in region['instructions']}
    required = {0xF759:'LD A,(IX+#0C)',0xF75C:'AND A',0xF75D:'JP Z,#F843',
                0xF760:'BIT 1,A',0xF762:'JP NZ,#F7C6',0xF765:'LD A,(IX+#12)',
                0xF768:'CP #12',0xF7C6:'LD A,(IX+#12)',0xF7C9:'CP #12',
                0xF79D:'BIT 3,(IX+#0C)'}
    for pc,operation in required.items():
        assert code[pc]['operation'] == operation
        data = bytes.fromhex(code[pc]['hex'])
        assert flat[pc:pc+len(data)] == data
    cpu = Simulator(flat)
    initial = get_registers(dict(SP=0xBFFE,IX=0xA100,HL=0x369C,DE=0x247A,
                                 BC=0x1357,AF=0x5ACF,IY=0x5C3A),None,False)
    barriers = {0xF843,0xF76A,0xF7CB}

    def prefix(flags,kind):
        flat[0xA10C],flat[0xA112] = flags,kind
        cpu.registers[:] = initial
        r = cpu.registers
        r[PC] = 0xF759
        path = []
        for _ in range(16):
            if r[PC] in barriers:
                return tuple(r),tuple(path)
            path.append(r[PC]);cpu.run()
        raise AssertionError('Префикс выбора связи не достиг границы сравнения')

    # Создание опорных контекстов, старшая тетрада заменена одним признаком ненулевости.
    reference = {(flags,kind):prefix(flags,kind) for flags in range(32) for kind in range(256)}
    outcomes = Counter()
    # Проверка всех флаговых байтов и классов до перезаписи зависимых A и F.
    for flags in range(256):
        folded = (flags & 15) | (16 if flags & 0xF0 else 0)
        for kind in range(256):
            actual = prefix(flags,kind)
            assert actual == reference[folded,kind],(flags,kind,folded)
            outcomes[hex(actual[0][PC])] += 1
    # Проверка, что нулевая и ненулевая старшие тетрады действительно различают путь.
    assert prefix(0,0)[0][PC] == 0xF843
    assert prefix(16,0)[0][PC] == 0xF76A

    bit_cases = 0
    indices = list(range(25))+[26]
    # Проверка отдельного BIT 3, включая сохранение Carry и индексные биты F от адреса.
    for index in indices:
        record = 0xA100+64*index
        target = record+12
        for flags in range(256):
            for carry in (0,1):
                flat[target] = flags
                cpu.registers[:] = initial
                r = cpu.registers
                r[8],r[9] = record >> 8,record & 255
                r[1] = (initial[1] & 254) | carry
                r[PC] = 0xF79D
                before = tuple(r)
                cpu.run()
                expected_f = ((target >> 8) & 0x28) | 0x10 | (0 if flags & 8 else 0x44) | carry
                assert r[PC] == 0xF7A1 and r[1] == expected_f
                assert all(r[i] == before[i] for i in (*range(0,1),*range(2,15),*range(16,24),26,27))
                bit_cases += 1
    result = dict(passed=True,original_disk_sha256=domain['original_disk_sha256'],
                  source_instruction_certificate=[dict(pc=pc,operation=op) for pc,op in required.items()],
                  original_instruction_domain_report='Tools/Disasm/Reports/ActionLinkFlagsIndexedOperandDomainInspection.json',
                  explicit_reader_sites=[0xF759,0xF79D],prefix_reference_cases=len(reference),
                  prefix_comparison_cases=65536,prefix_gate_outcomes=dict(outcomes),
                  prefix_barriers=sorted(barriers),all_model_registers_and_executed_PC_paths_compared=True,
                  high_nibble_fold='(flags & 0F) | (10 if flags & F0 else 00)',
                  zero_and_nonzero_high_nibble_can_choose_different_paths=True,
                  separate_BIT3_cases=bit_cases,separate_BIT3_address_indices=indices,
                  separate_BIT3_exact_F_including_Carry_and_indexed_address_bits=True,
                  assumptions=['Начало префикса F759 или отдельная команда F79D, исходные команды сохранены',
                               'Код и входные байты не меняются внешним исполнителем, IRQ и NMI не вмешиваются'],
                  conclusion='В известных индексных читателях старшая тетрада различается только по ненулевости, зависимые A и F уничтожены до указанных границ',
                  limitations=['Эквивалентность префикса не означает равенства исходного байта в памяти или всей игры',
                               'Косвенные, блоковые, стековые, ROM и создаваемые читатели не исчерпаны',
                               'Индекс 26 отдельно проверяет физический адрес PLAYER, не доказывает вызов префикса на PLAYER',
                               'Не установлены источник старших битов и отдельный игровой замысел',
                               'После границ F76A, F7CB и F843 код в этой серии не исполняется',
                               'R и T сравниваются между модельными профилями, независимое аппаратное время не проверяется',
                               'Сборка и нативная игра не выполнялись'])
    (ROOT/'Tools/Disasm/Reports/ActionLinkFlagsHighNibbleReadersVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return result


if __name__ == '__main__':
    main()
