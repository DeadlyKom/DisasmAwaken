"""Базы создателей, обработчиков цели и сводка всех позиций записи через IY.

Документация: ../../../Docs/ActionWideVectorState.md#база-связанных-дочерних-записей
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectModelOffsetAbsoluteStores import overlaps

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    action = next(group for group in json.loads(flow_bytes) if group['name'] == 'Action')
    code = {row['address']: row for row in action['instructions']}
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = {row['name']: row for row in json.loads(functions_bytes) if row['region'] == 'Action'}
    checked = []

    def body(name):
        owner = functions[name]
        pc = owner['address']
        stop = pc + owner['end_offset'] - owner['offset']
        result = {}
        while pc < stop:
            row = code[pc]
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            result[pc] = row
            checked.append(pc)
            pc += len(raw)
        assert pc == stop
        return result

    # Проверка всех путей поиска, адрес меняется только прибавлением 40 к исходному A0C0.
    search = body('FindReusableRecord')
    assert [row['operation'] for row in search.values()] == [
        'LD IY,#A0C0', 'LD DE,#0040', 'ADD IY,DE', 'LD A,(IY+#01)', 'CP #80',
        'JR NZ,#E9A8', 'LD A,(IY+#00)', 'CP #80', 'RET Z', 'LD A,(IY+#18)',
        'LD (IY+#18),#00', 'INC A', 'JR Z,#E9A8', 'RET']
    converter = body('RecordAddressToIndex')
    assert [row['operation'] for row in converter.values()] == [
        'LD A,H', 'SUB #A1', 'SLA L', 'RLA', 'SLA L', 'RLA', 'RET']
    parent = body('SpawnLinkedClass9Records')
    census_bytes = (reports / 'WideTargetIndexedStoresInspection.json').read_bytes()
    census = json.loads(census_bytes)
    assert census['passed'] and census['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert census['original_disk_sha256'] == manifest['sha256']
    assert census['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/InspectWideTargetIndexedStores.py').read_bytes()).hexdigest()
    sites = [row for row in census['sites'] if row['source'] == functions['SpawnLinkedClass9Records']['path']
             and row['index_register'] == 'IY']
    assert len(sites) == 24 and all(row['index_register'] == 'IY' for row in sites)
    # Проверка всех локальных ветвей, первый и повторный поиск должны предшествовать каждой записи.
    preserving_calls = {'CALL #E6C7'}
    invalidating_calls = {'CALL #EBBF'}
    aligning_calls = {'CALL #E9A1'}

    def qualify(rows, store_sites, stop=None, exits=()):
        stores = {row['PC']: row for row in store_sites}
        pending = [(min(rows), False)]
        seen = set()
        qualified = set()
        while pending:
            pc, aligned = pending.pop()
            if pc == stop or pc in exits or (pc, aligned) in seen:
                continue
            seen.add((pc, aligned))
            row = rows[pc]
            op = row['operation']
            assert not op.startswith(('LD IY', 'INC IY', 'DEC IY', 'ADD IY', 'POP IY', 'EX (SP),IY'))
            if pc in stores:
                assert aligned, (pc, 'Запись достижима без доказанного выравнивания')
                qualified.add(pc)
            next_pc = pc + len(bytes.fromhex(row['hex']))
            if op.startswith('CALL '):
                assert op in invalidating_calls | aligning_calls | preserving_calls, (pc, op)
                if op == 'CALL #F03D':
                    assert aligned, (pc, 'Пометка слота требует установленной базы')
                aligned = True if op in aligning_calls else False if op in invalidating_calls else aligned
            if op == 'RET':
                continue
            match = re.fullmatch(r'(?:JP|JR) (?:(\w+),)?#([0-9A-F]{4})', op)
            if match:
                pending.append((int(match[2], 16), aligned))
                if match[1] is None:
                    continue
            else:
                assert not op.startswith(('JP ', 'JR ', 'DJNZ ', 'RST '))
            pending.append((next_pc, aligned))
        assert qualified == set(stores)
        return len(seen)

    states = qualify(parent, sites)
    # Проверка префикса ракеты до завершения всех индексных записей, последующие вызовы сюда не входят.
    missile = body('CreateLinkedMissileRecord')
    missile_sites = [row for row in census['sites']
                     if row['source'] == functions['CreateLinkedMissileRecord']['path']
                     and row['index_register'] == 'IY']
    assert len(missile_sites) == 19
    last_store = missile[max(row['PC'] for row in missile_sites)]
    missile_stop = last_store['address'] + len(bytes.fromhex(last_store['hex']))
    assert missile_stop == 0x6133
    missile_states = qualify(missile, missile_sites, missile_stop)
    # Проверка сохранения IY простыми дочерними процедурами, все их ветви остаются внутри тела.
    for name in ('RecordIndexToAddress', 'ClassifyCoordinateRegion', 'StepFoldedRandom'):
        child = body(name)
        for row in child.values():
            op = row['operation']
            assert 'IY' not in op and not op.startswith(('CALL ', 'RST '))
            branch = re.fullmatch(r'(?:JP|JR|DJNZ) (?:(?:\w+),)?#([0-9A-F]{4})', op)
            if branch:
                assert int(branch[1], 16) in child
            else:
                assert not op.startswith(('JP ', 'JR ', 'DJNZ '))
    assert [row['operation'] for row in body('NextRandomWord8').values()] == [
        'EXX', 'LD HL,#EBE1', 'JP #EC08']
    # Проверка реальной рамки обёртки, вывод о восстановлении действует при договорах её детей.
    wrapper = body('TransformVectorTransposed')
    assert [row['operation'] for row in wrapper.values()] == [
        'PUSH IX', 'PUSH IY', 'LD (#AF48),HL', 'LD (#AF56),DE', 'LD (#AF69),BC',
        'CALL #AD1D', 'LD (#AD08),SP', 'LD IY,#AD07', 'JP #AF43',
        'LD SP,#0000', 'CALL #AD1D', 'LD HL,(#D9B6)', 'LD DE,(#D7C4)',
        'LD BC,(#D7A2)', 'POP IY', 'POP IX', 'RET']
    preserving_calls.update({'CALL #E6A7', 'CALL #6E2B', 'CALL #EBA3', 'CALL #ACEA'})
    additional = []
    additional_sites = []
    for name, expected_count in (('CreateCargoAndUpdateList', 19),
                                 ('CreateBoostDebrisRecord', 19),
                                 ('SpawnPeriodicClass3Record', 22)):
        rows = body(name)
        group_sites = [row for row in census['sites'] if row['source'] == functions[name]['path']
                       and row['index_register'] == 'IY']
        assert len(group_sites) == expected_count
        last = rows[max(row['PC'] for row in group_sites)]
        stop = last['address'] + len(bytes.fromhex(last['hex']))
        states_count = qualify(rows, group_sites, stop, exits=(0xF572,) if name == 'SpawnPeriodicClass3Record' else ())
        additional_sites.extend(group_sites)
        additional.append(dict(function=name, entry=min(rows), stop_before=stop,
            qualified_sites=group_sites, qualified_count=expected_count, local_CFG_states=states_count,
            exits_without_further_local_writes=[0xF572] if name == 'SpawnPeriodicClass3Record' else [],
            vector_wrapper_child_contracts_required=name == 'CreateBoostDebrisRecord'))
    # Проверка пометки отвергнутого слота, вложенный вызов не заменяет IY.
    marker = body('MarkIYRecordForReuse')
    assert [row['operation'] for row in marker.values()] == [
        'LD (IY+#01),#80', 'LD (IY+#00),#00', 'LD (IY+#18),#FF', 'RET']
    preserving_calls.add('CALL #F03D')
    # Настроечные вызовы перед поиском не используются как доказательство выравнивания.
    invalidating_calls.update({'CALL #AB1B', 'CALL #DE9A'})
    alternate = body('SpawnAlternate')
    alternate_sites = [row for row in census['sites']
                       if row['source'] == functions['SpawnAlternate']['path']
                       and row['index_register'] == 'IY']
    assert len(alternate_sites) == 26
    alternate_states = qualify(alternate, alternate_sites, 0x794B, exits=(0x799B,))
    additional_sites.extend(alternate_sites)
    additional.append(dict(function='SpawnAlternate', entry=0x7859, stop_before=0x794B,
        qualified_sites=alternate_sites, qualified_count=26, local_CFG_states=alternate_states,
        exits_without_further_local_writes=[0x799B], alternative_IX_creation_branch_covered=False,
        discarded_slot_call_preserves_IY=True, repeat_path_reenters_search_at=0x78A1))
    # Проверка реального преобразования всех байтовых индексов в адреса с шагом 40.
    assert [row['operation'] for row in body('RecordIndexToAddress').values()] == [
        'LD L,#00', 'SRL A', 'RR L', 'SRL A', 'RR L', 'ADD A,#A1', 'LD H,A', 'RET']
    selected_addresses = []
    for index in range(256):
        a, low = index, 0
        for _ in range(2):
            carry = a & 1
            a >>= 1
            low = (low >> 1) | (carry << 7)
        address = (((a + 0xA1) & 255) << 8) | low
        assert address == (0xA100 + index * 64) & 65535 and address % 64 == 0
        selected_addresses.append(address)
    assert [row['operation'] for row in body('SelectRecordByIndex').values()] == [
        'PUSH HL', 'CALL #E6A7', 'PUSH HL', 'POP IY', 'POP HL', 'RET']
    assert [row['operation'] for row in body('NextActiveRecord').values()] == [
        'ADD IY,BC', 'LD A,(IY+#01)', 'CP #80', 'RET NZ', 'LD A,(IY+#00)',
        'CP #80', 'JP NZ,#E6D1', 'RET']
    assert [row['operation'] for row in body('FindRecordByCode').values()] == [
        'LD IY,#A0C0', 'LD BC,#0040', 'CALL #E6D1', 'RET Z',
        'LD A,(IY+#12)', 'CP D', 'JP NZ,#E994', 'INC A', 'RET']
    assert [row['operation'] for row in body('RecordIXToIndex').values()] == [
        'PUSH HL', 'PUSH IX', 'POP HL', 'CALL #E6C7', 'POP HL', 'RET']
    # Проверка листовых детей, чтение полей через IY не заменяет сам индексный регистр.
    for name in ('MaxRecordDeltaHigh', 'ApproachWordAndAccumulate', 'MarkRecordForReuse'):
        child = body(name)
        for row in child.values():
            op = row['operation']
            assert not op.startswith(('LD IY', 'ADD IY', 'INC IY', 'DEC IY', 'POP IY', 'EX (SP),IY', 'CALL ', 'RST '))
            branch = re.fullmatch(r'(?:JP|JR|DJNZ) (?:(?:\w+),)?#([0-9A-F]{4})', op)
            if branch:
                assert int(branch[1], 16) in child
            else:
                assert not op.startswith(('JP ', 'JR ', 'DJNZ '))
    # Проверка подготовки изменяемого указателя до условного отказа чтения компонентов.
    prepare = body('PrepareLinkedRecordContext')
    assert [row['operation'] for row in prepare.values()][:8] == [
        'LD A,(IX+#0B)', 'INC A', 'JR NZ,#E76C', 'LD HL,#A780',
        'JR #E770', 'DEC A', 'CALL #E6A7', 'LD (#E796),HL']
    linked = body('LoadLinkedRecordVectors')
    index_writes = [row['operation'] for row in linked.values()
                    if row['operation'].startswith(('LD IY', 'ADD IY', 'INC IY', 'DEC IY', 'POP IY', 'EX (SP),IY'))]
    assert index_writes == ['LD IY,#0000', 'LD IY,#A780']
    assert not any(row['operation'].startswith(('CALL ', 'RST ')) for row in linked.values())
    for row in linked.values():
        branch = re.fullmatch(r'(?:JP|JR) (?:(?:\w+),)?#([0-9A-F]{4})', row['operation'])
        if branch:
            assert int(branch[1], 16) in linked
    modified_bytes = (reports / 'ModifiedCode.json').read_bytes()
    pointer_mutations = [row for row in json.loads(modified_bytes)
                         if row.get('target_slot') == 17 and
                         {0x8796, 0x8797}.intersection(range(row['target_offset'], row['target_offset'] + row['size']))]
    assert len(pointer_mutations) == 1
    assert (pointer_mutations[0]['region'], pointer_mutations[0]['writer'],
            pointer_mutations[0]['target'], pointer_mutations[0]['size']) == ('Action', 0xE770, 0xE796, 2)
    absolute_pointer_writers = []
    for group in json.loads(flow_bytes):
        for row in group['instructions']:
            if hits := overlaps(row['operation'], {0xE796, 0xE797}):
                raw = bytes.fromhex(row['hex'])
                offset = entries[row['slot']]['offset'] + row['offset']
                assert disk[offset:offset + len(raw)] == raw
                absolute_pointer_writers.append(dict(phase=group['name'], PC=row['address'],
                    operation=row['operation'], touched_bytes=[address for _, address in hits]))
    assert absolute_pointer_writers == [dict(phase='Action', PC=0xE770,
        operation='LD (#E796),HL', touched_bytes=[0xE796, 0xE797])]
    aligning_calls.update({'CALL #E69E', 'CALL #E98D', 'CALL #E794'})
    preserving_calls.update({'CALL #E6B5', 'CALL #EAE9', 'CALL #6311', 'CALL #F394'})
    invalidating_calls.add('CALL #6040')
    selected_groups = []
    selected_sites = []
    for name, expected_count, exits in (
            ('HandleSelectedRecordProximity', 1, (0xE97C, 0xF06F)),
            ('ApplyPreferredToClass18', 3, ()),
            ('ApproachTargetRecordAndResolve', 4, (0xF65E,)),
            ('CheckAndToggleLinkedOverlay', 2, ())):
        rows = body(name)
        group_sites = [row for row in census['sites'] if row['source'] == functions[name]['path']
                       and row['index_register'] == 'IY']
        assert len(group_sites) == expected_count
        last = rows[max(row['PC'] for row in group_sites)]
        stop = last['address'] + len(bytes.fromhex(last['hex']))
        states_count = qualify(rows, group_sites, stop, exits=exits)
        selected_sites.extend(group_sites)
        selected_groups.append(dict(function=name, entry=min(rows), stop_before=stop,
            qualified_sites=group_sites, qualified_count=expected_count,
            local_CFG_states=states_count, external_exits_before_later_local_stores=list(exits)))
    # Проверка остальных прямых вызывающих пометки слота, произвольный внешний IY здесь не предполагается.
    assert [row['operation'] for row in body('ReleaseBoostDebrisRecords').values()] == [
        'LD D,#14', 'CALL #E98D', 'RET Z', 'CALL #F03D', 'JR #6172']
    assert [row['operation'] for row in body('ReleaseStationPartsOrRestoreOffsets').values()] == [
        'LD A,(IX+#12)', 'CP #12', 'JR NZ,#E685', 'XOR A', 'LD (#9B83),A',
        'LD (#9B82),A', 'LD IY,#A0C0', 'LD BC,#0040', 'CALL #E6D1',
        'RET Z', 'LD A,(IY+#12)', 'CP #12', 'JR NZ,#E674', 'CALL #F03D', 'JP #E674']
    proximity = body('HandleLinkedRecordProximity')
    assert [row['operation'] for row in proximity.values() if row['address'] <= 0xF031] == [
        'LD A,(IX+#0B)', 'CALL #E6A7', 'INC L', 'LD A,(HL)', 'CP #80', 'JR Z,#F003',
        'LD A,L', 'ADD A,#11', 'LD L,A', 'LD C,(HL)', 'SUB #12', 'LD L,A',
        'LD A,C', 'CP #13', 'JR NZ,#F003', 'PUSH HL', 'POP IY', 'CALL #EAE9',
        'CP #01', 'JP NC,#F365', 'BIT 4,(IY+#18)', 'CALL #F03D']
    for address in selected_addresses:
        incremented_low = ((address & 255) + 1) & 255
        restored_low = (((incremented_low + 0x11) & 255) - 0x12) & 255
        assert restored_low == address & 255
    direct_marker_calls = [pc for pc, row in code.items() if '#F03D' in row['operation']]
    assert sorted(direct_marker_calls) == [0x6178, 0x7946, 0xE67F, 0xF031]
    assert all(code[pc]['operation'] == 'CALL #F03D' for pc in direct_marker_calls)
    helper_sites = [row for row in census['sites'] if row['source'] in {
        functions['MarkIYRecordForReuse']['path'], functions['FindReusableRecord']['path']}]
    assert len(helper_sites) == 4 and {row['PC'] for row in helper_sites} == {0xF03D, 0xF041, 0xF045, 0xE9BA}
    # Расчёт всех адресов при любом выровненном IY, включая переход по модулю 65536.
    targets = set(census['fixed_and_upper_alias_targets'])
    for base in range(0, 65536, 64):
        addresses = {(base + row['signed_displacement']) & 65535
                     for row in sites + missile_sites + additional_sites + selected_sites + helper_sites}
        assert not targets.intersection(addresses)
    assert any(0xA101 + row['signed_displacement'] == 0xA126 for row in sites)
    # Сопоставление с полным реестром IY, наличие условий не превращается в глобальное исключение записи.
    action_sites = sites + missile_sites + additional_sites + selected_sites + helper_sites
    classified = {(row['phase'], row['PC']) for row in action_sites}
    assert len(classified) == 143
    dependencies = {}
    retained = {}
    for stem in ('Control', 'Voxel', 'Motion'):
        report_name = f'WideTarget{stem}BasesInspection.json'
        report_bytes = (reports / report_name).read_bytes()
        report = json.loads(report_bytes)
        assert report['passed'] and report['original_disk_sha256'] == manifest['sha256']
        assert report['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
        assert report['indexed_census_sha256'] == sha256(census_bytes).hexdigest()
        assert report['producer_sha256'] == sha256((ROOT / f'Tools/Disasm/Research/InspectWideTarget{stem}Bases.py').read_bytes()).hexdigest()
        dependencies[stem] = sha256(report_bytes).hexdigest()
        retained[stem] = report
    assert retained['Voxel']['effect_pool_report_sha256'] == dependencies['Control']
    iy_census = {(row['phase'], row['PC']) for row in census['sites'] if row['index_register'] == 'IY'}
    for group in retained['Control']['groups']:
        classified.update((group['phase'], pc) for pc in group['sites'] if (group['phase'], pc) in iy_census)
    for row in retained['Voxel']['qualified_indexed_store_positions']:
        classified.add((row['phase'], row['PC']))
    motion_sites = retained['Motion']['indexed_store_positions']
    assert len(motion_sites) == 12 and retained['Motion']['conditional_count_domain'] == list(range(7))
    assert retained['Motion']['retained_conditional_count_writer']['continuous_execution_from_this_write_to_motion_store_proved_under_prepared_context']
    assert len(classified) == 164
    classified.update((row['phase'], row['PC']) for row in motion_sites)
    assert classified == iy_census and len(iy_census) == 176
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(), indexed_census_sha256=sha256(census_bytes).hexdigest(),
        original_instruction_count=len(checked), local_CFG_states=states, qualified_sites=sites,
        qualified_count=24, aligned_bases_exhausted=1024, alignment=64,
        missile_prefix=dict(entry=0x60E8, stop_before=missile_stop,
            qualified_sites=missile_sites, qualified_count=19, local_CFG_states=missile_states,
            subsequent_record_conversion_and_link_stores_covered=False),
        additional_creators=additional, total_qualified_IY_store_positions=129,
        selected_target_handlers=selected_groups, selected_target_qualified_count=10,
        total_creator_and_selected_target_IY_store_positions=139,
        all_byte_index_addresses=selected_addresses,
        marker_direct_call_sites=sorted(direct_marker_calls), helper_qualified_sites=helper_sites,
        marker_arbitrary_indirect_entries_or_external_IY_proved=False,
        all_IY_inventory=dict(total_positions=176, conditionally_disjoint_nonmotion_positions=164,
            motion_positions_with_count_contract=12, remaining_positions=[],
            known_conditional_CPU_overlap_in_motion=True, dependency_report_sha256=dependencies,
            per_group_preconditions_required=True, global_noninterference_proved=False),
        linked_pointer=dict(address=0xE796, size=2, bank=0, writer=0xE770,
            direct_LD_writers=absolute_pointer_writers, registered_mutations=pointer_mutations,
            modified_code_sha256=sha256(modified_bytes).hexdigest(),
            overlap_helper_sha256=sha256((ROOT / 'Tools/Disasm/Research/InspectModelOffsetAbsoluteStores.py').read_bytes()).hexdigest(),
            prepared_pointer_values_aligned=True, FF_special_address=0xA780,
            special_link_1A_ignores_prepared_pointer=True,
            indirect_block_stack_unregistered_writers_excluded=False),
        vector_wrapper_scope='Original wrapper and normal child contracts, not a new proof of every child path',
        no_finite_search_limit_assumed=True, terminal_marker_preservation_not_required_for_alignment=True,
        assumptions=['Normal entry at E86B for class-9 children or 60E8 for missile, original code and calls, no IRQ or reentrant register corruption',
                     'For additional creators, normal public entries and original Action bank 0',
                     'For selected-target handlers, normal public entries and original child call/return contracts',
                     'For linked overlay, RecordPointer retains PrepareLinkedRecordContext result, or special link 1A selects A780',
                     'Search returns normally, record/stack writes do not corrupt executing code or return frames',
                     'For boost debris, SwapCodePatchWords and ComputePatchedVector honor their existing contracts, saved stack and SavedSP remain intact'],
        arbitrary_internal_entries_covered=False, valid_record_pool_membership_proved=False,
        all_other_index_bases_or_global_WideTargetIndex_domain_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/WideTargetChildBasesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('WideTargetIndex: all 176 IY positions classified conditionally, 12 motion positions retain the count/overlap distinction')
