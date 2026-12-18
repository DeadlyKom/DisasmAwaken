"""Буквальные обращения к возможным псевдонимам хвостов объектов в окне банка 2.

Документация: ../../../Docs/ActionObjectRecords.md#верхнее-окно-и-буквальные-псевдонимы-хвостов
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectRenderHeaderAbsoluteAccesses import absolute_operand

ROOT = Path(__file__).resolve().parents[3]


def inspect_other_regions(flow, disk, entries, action, upper_targets, flight_regions, patches):
    watched = upper_targets|{a-0x4000 for a in upper_targets}
    patch_by_writer = {(row['region'], row['writer_slot'], row['writer'], row['target']):row
                       for row in patches}
    matched, counts = [], Counter()
    for group in flow:
        region = group['name']
        if region in flight_regions:
            continue
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)] == raw
            counts[region] += 1
            operand = absolute_operand(raw)
            if operand is None:
                continue
            mode, address, width = operand
            touched = sorted(watched.intersection(
                (address+i)&0xFFFF for i in range(width or 2)))
            if not touched:
                continue
            pc = row['address']
            item = dict(region=region, PC=pc, operation=row['operation'], operand_kind=mode,
                        address=address, width=width, matched_addresses=touched)
            if pc >= 0xC000:
                bank2_bytes = action[pc-0xA000:pc-0xA000+len(raw)]
                assert raw != bank2_bytes
                item.update(initial_bank2_opcode_bytes=bank2_bytes.hex(), original_opcode_bytes=raw.hex())
            if mode == 'write':
                patch = patch_by_writer[region,row['slot'],pc,address]
                assert patch['size']==width and patch['target_offset'] is not None
                target_start = entries[patch['target_slot']]['offset']+patch['target_offset']
                item.update(registered_patch_bank=patch['target_bank'], registered_patch_path=patch['target_path'],
                            registered_patch_operation=patch['target_operation'],
                            bytes_before_patch=disk[target_start:target_start+width].hex())
            matched.append(item)
    assert Counter((row['region'],row['operand_kind']) for row in matched) == {
        ('Station','write'):11,('Station','immediate_word'):2,('Help','immediate_word'):1,
        ('Map','write'):10,('D3D','write'):9,('Music','write'):61,
        ('Music','read'):4,('Music','immediate_word'):2}
    assert {(row['address'],row['registered_patch_bank'],row['registered_patch_operation'])
            for row in matched if row['address']<0xC000} == {
        (0xA235,2,'LD DE,#0000'),(0xA437,2,'LD A,#00'),(0xA43C,2,'LD A,#00')}
    assert {(row['region'],row['registered_patch_bank']) for row in matched
            if row['address']>=0xC000 and row['operand_kind']=='write'} == {('Map',1),('Music',3),('D3D',4)}
    assert [(row['PC'],row['operation']) for row in matched if row['address']>=0xC000 and row['PC']<0xC000
            ] == [(0x7593,'LD HL,#E32E')]
    return dict(instruction_counts=dict(counts), numerical_candidates=matched,
                upper_window_code_candidates=sum(row['PC']>=0xC000 for row in matched),
                registered_initial_bank2_upper_code_matches=0)


def inspect_departure_handoff(reports, entry, action, original_disk_hash, station_candidates):
    # Используем сохранённую проверку ROM от нажатия кнопки до первой инструкции ACTION.
    report_bytes = (reports/'DepartureMouseOriginVerification.json').read_bytes()
    result = json.loads(report_bytes)
    producer = Path(__file__).with_name('CheckDepartureMouseOrigin.py')
    assert result['passed'] and result['original_disk_sha256']==original_disk_hash
    assert result['producer_sha256']==sha256(producer.read_bytes()).hexdigest()
    for name,digest in result['dependency_sha256'].items():
        assert sha256(producer.with_name(name).read_bytes()).hexdigest()==digest
    for name,digest in result['ROM_sha256'].items():
        assert sha256((ROOT/name).read_bytes()).hexdigest()==digest
    assert not result['trdos_calls_substituted'] and not result['ACTION_bootstrap_or_flight_frames_executed']
    departure = result['departure']
    assert departure['ACTION_loaded'] and departure['full_ACTION_and_context_compared']
    assert (departure['PC'],departure['SP'],departure['page'])==(0x6000,0x6000,0x18)
    first_sector = entry['offset']//256
    assert departure['action_sectors']==[[i//16,i%16+1]
        for i in range(first_sector,first_sector+entry['sector_count']+1)]
    assert departure['extra_next_file_sector_destination']==[0x5D25]

    addresses = sorted({address for row in station_candidates if row['address']<0xC000
                        for address in row['matched_addresses']})
    assert addresses==[0xA235,0xA236,0xA437,0xA43C]
    assert all(0x9DBD<=address<0xC000 for address in addresses)
    symbols = json.loads((reports/'Symbols.json').read_bytes())
    fields = []
    for address in addresses:
        record_index, field_offset = divmod(address-0xA100,64)
        file_offset = address-0x6000
        assert 0<=record_index<26 and 0x27<=field_offset<0x40
        assert action[file_offset]==0
        field_symbol = f'ActionObjectRecords.Record{record_index:02X}.Unknown{field_offset:02X}'
        assert symbols[field_symbol]==address
        fields.append(dict(address=address,record_index=record_index,field_offset=field_offset,
            field_symbol=field_symbol,ACTION_file_offset=file_offset,
            original_disk_offset=entry['offset']+file_offset,value=0))
    return dict(model_report_sha256=sha256(report_bytes).hexdigest(),
        source_ACTION_slot=entry['slot'], overlaid_context_range=[0x9BBD,0x9DBC],
        ACTION_entry=departure['PC'], port_7ffd=departure['page'], fixed_RAM_bank=2,
        affected_bytes_at_handoff=fields, post_entry_lifetime_proved=False, model_reexecuted=False)


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries = {e['slot']:e for e in manifest['entries']}
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    action = disk[entries[17]['offset']:entries[17]['offset']+entries[17]['length']]
    assert len(action)==0xA000
    targets = {0xE100+64*i+j for i in range(26) for j in range(0x27,0x40)}
    previous = {0xE126+64*i for i in range(26)}
    pairs = r'(?:HL|DE|BC|SP|IX|IY)'
    accesses, pointers = [],[]
    counts = Counter()
    phases = {'ActionBoot','Action','Controls','ThreeD','Voxel'}
    flow = json.loads(flow_bytes)
    for group in flow:
        if group['name'] not in phases:
            continue
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)]==raw
            counts[group['name']] += 1
            operation = row['operation']
            if operation.startswith(('IN ','OUT ')):
                continue
            width = 2 if re.fullmatch(r'LD '+pairs+r',\(#[0-9A-F]{4}\)|LD \(#[0-9A-F]{4}\),'+pairs,operation) else 1
            # Проверка обоих байтов абсолютного словного обращения, включая начало перед хвостом.
            for match in re.finditer(r'\(#([0-9A-F]{4})\)',operation):
                address = int(match[1],16)
                touched = sorted(targets.intersection(range(address,address+width)))
                if not touched:
                    continue
                item = dict(region=group['name'],PC=row['address'],operation=operation,width=width,
                    possible_fixed_addresses=[a-0x4000 for a in touched],required_target_bank=2)
                if row['address']>=0xC000:
                    # Сравнение с исходным содержимым фиксированного банка, доступным по этому же PC в окне банка 2.
                    bank2_offset = row['address']-0xC000+0x2000
                    mirror = action[bank2_offset:bank2_offset+len(raw)]
                    item.update(initial_bank2_opcode_bytes=mirror.hex(),original_opcode_bytes=raw.hex(),
                                original_instruction_matches_initial_bank2=mirror==raw)
                else:
                    item['code_below_switchable_window'] = True
                accesses.append(item)
            match = re.fullmatch(r'LD '+pairs+r',#([0-9A-F]{4})',operation)
            if match and int(match[1],16) in targets|previous:
                pointers.append(dict(region=group['name'],PC=row['address'],operation=operation,
                                     required_target_bank=2))
    assert sum(counts.values())==25702 and len(targets)==650
    upper = [row for row in accesses if row['PC']>=0xC000]
    patches_bytes = (reports/'ModifiedCode.json').read_bytes()
    other_regions = inspect_other_regions(flow,disk,entries,action,targets,phases,json.loads(patches_bytes))
    handoff = inspect_departure_handoff(reports,entries[17],action,manifest['sha256'],
                                         other_regions['numerical_candidates'])
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_instructions_checked=dict(counts),absolute_access_candidates=accesses,
        immediate_pointer_candidates=pointers,possible_alias_bytes=len(targets),
        fixed_code_candidates=len(accesses)-len(upper),upper_code_candidates=len(upper),
        upper_candidates_with_different_initial_bank2_opcodes=sum(
            not row['original_instruction_matches_initial_bank2'] for row in upper),
        other_regions=other_regions,modified_code_sha256=sha256(patches_bytes).hexdigest(),
        original_UI_departure_handoff=handoff,
        initial_fixed_bank2_bytes_from_ACTION_load=True,
        current_runtime_bank2_modifications_or_paging_at_candidates_proved=False,
        numeric_alias_does_not_prove_actual_object_tail_access=True,
        indirect_indexed_block_stack_and_ROM_accesses_exhausted=False,
        complete_tail_usage_graph_proved=False,CPU_execution=False,assembly_executed=False)


if __name__=='__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/ActionRecordTailBankAliasesInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('fixed_code_candidates','upper_code_candidates',
        'upper_candidates_with_different_initial_bank2_opcodes')}))
