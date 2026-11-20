"""Символьные смещения чтений фазы во всех ветвях развёрнутого рисователя.

Документация: ../../../Docs/MapMarkerSprites.md#статический-домен-чтения-фазы
Ссылки на ресурсы: ../../../Docs/MapMarkerSprites.md#буквальные-ссылки-и-ложные-словные-совпадения
"""
from functools import lru_cache
from hashlib import sha256
import json
import re

from CheckIntro import ROOT


def prove(code, start):
    allowed={'LD A,(DE)','LD (DE),A','INC E','DEC E','INC D','LD A,D',
             'AND #07','LD A,E','ADD A,#20','LD E,A','SUB #08','LD D,A'}
    visited=set()

    @lru_cache(None)
    def walk(pc,offset,reads):
        row=code[pc];operation=row['operation'];visited.add(pc)
        following=pc+len(bytes.fromhex(row['hex']))
        if operation=='RET':
            assert reads==tuple(range(14)) and offset==13,(pc,offset,reads)
            return 1
        if operation=='XOR (HL)':
            reads=reads+(offset,)
        elif operation=='INC HL':
            offset+=1
        elif match:=re.fullmatch(r'(JP NZ|JR C),#([0-9A-F]{4})',operation):
            target=int(match[2],16)
            assert target>pc
            return walk(target,offset,reads)+walk(following,offset,reads)
        else:
            assert operation in allowed,('Неподдерживаемая инструкция',pc,operation)
        return walk(following,offset,reads)

    paths=walk(start,0,())
    return dict(abstract_branch_paths=paths,reachable_instruction_count=len(visited),
                memoized_states=walk.cache_info().currsize,
                resource_read_offsets=list(range(14)),return_pointer_offset=13)


def inspect_resource_references():
    """Буквальные ссылки KARTA и сырые словные совпадения адресов фазовых ресурсов."""
    from MarkerSpriteTables import RESOURCES
    from CheckMarkerSpriteResources import current_resource_bytes, current_phase_fields

    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 7)
    catalogue = disk[7 * 16:8 * 16]
    offset = (catalogue[15] * 16 + catalogue[14]) * 256
    length = int.from_bytes(catalogue[11:13], 'little')
    assert catalogue[:9] == b'KARTA   C' and (offset, length) == (entry['offset'], entry['length'])
    data = disk[offset:offset + length]
    assert data == (ROOT / (entry['path'] + '.bin')).read_bytes()
    structure = (ROOT / 'Includes/Structs/Include.inc').read_bytes()
    current_phase_fields(structure.decode('utf-8-sig'))
    resources = []
    # Сверка текущих физических экземпляров всех 48 фаз без ассемблирования и экспорта.
    for name, base in RESOURCES:
        path = 'Source/Map/Resources/Marker' + name + '.asm'
        source = (ROOT / path).read_bytes()
        original = data[base - 0xC000:base - 0xC000 + 128]
        assert current_resource_bytes(source.decode('utf-8-sig'), name, base) == original
        assert all(original[16 * phase + 14:16 * phase + 16] == bytes(2) for phase in range(8))
        resources.append(dict(name=name, base=base, source=path,
                              source_sha256=sha256(source).hexdigest(), original_sha256=sha256(original).hexdigest()))
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    region = next(row for row in json.loads(flow_bytes) if row['name'] == 'Map')
    rows, code, owners = region['instructions'], {}, {}
    for row in rows:
        assert row['slot'] == 7
        raw = bytes.fromhex(row['hex'])
        assert data[row['offset']:row['offset'] + len(raw)] == raw
        assert row['address'] == 0xC000 + row['offset']
        code[row['address']] = row
        for address in range(row['address'], row['address'] + len(raw)):
            assert address not in owners
            owners[address] = row
    literal = []
    for row in rows:
        values = [int(value, 16) for value in re.findall(r'#([0-9A-F]{4})(?![0-9A-F])', row['operation'])]
        if any(0xCDC2 <= value <= 0xD0C2 for value in values):
            literal.append((row['address'], row['operation']))
    expected = [(0xC0AC, 0xCFC3), (0xC0BA, 0xCDC3), (0xC0CE, 0xCF43),
                (0xC0E8, 0xD043), (0xC115, 0xCEC3), (0xC136, 0xCE43)]
    assert literal == [(pc, f'LD HL,#{base:04X}') for pc, base in expected]
    # Проверка всех прямых вызовов маркера, адрес ресурса устанавливается непосредственно перед CALL.
    calls = {pc for pc, row in code.items() if re.fullmatch(r'(?:CALL|JP|JR)(?: [A-Z]+,| )#C231', row['operation'])}
    assert calls == {pc + 3 for pc, base in expected}
    for pc, base in expected:
        assert code[pc + 3]['operation'] == 'CALL #C231'
    tails = {base + 16 * phase + field for name, base in RESOURCES for phase in range(8) for field in (14, 15)}
    bases = {base for name, base in RESOURCES}
    matches = []
    # Распознавание каждого сырого словного совпадения по принадлежащим ему байтам инструкций.
    for index in range(len(data) - 1):
        value = int.from_bytes(data[index:index + 2], 'little')
        if value not in tails | bases:
            continue
        address = 0xC000 + index
        assert address in owners and address + 1 in owners
        enclosing = {owners[p]['address']: owners[p] for p in (address, address + 1)}
        actual_pointer = any(address == pc + 1 and value == base for pc, base in expected)
        matches.append(dict(address=address, word=value, is_literal_marker_base=actual_pointer,
            coincides_with_tail_address=value in tails,
            instruction_fragments=[dict(pc=pc, operation=row['operation'], hex=row['hex'])
                                   for pc, row in sorted(enclosing.items())]))
    assert len(matches) == 21 and sum(row['is_literal_marker_base'] for row in matches) == 6
    assert sum(row['coincides_with_tail_address'] for row in matches) == 14
    assert [row['address'] for row in matches if not row['is_literal_marker_base'] and not row['coincides_with_tail_address']] == [0xC392]
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        KARTA_disk_offset=offset, KARTA_logical_length=length, KARTA_sha256=sha256(data).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), Map_instructions_checked=len(rows),
        current_structure_sha256=sha256(structure).hexdigest(), current_physical_phase_bytes_checked=768,
        resources=resources, literal_resource_references=expected, direct_marker_calls=sorted(calls),
        raw_word_matches=matches, raw_base_pointer_matches=7, raw_tail_word_matches=14,
        nonpointer_instruction_fragments=15, tail_bytes_preserved=96,
        split_byte_computed_or_generated_pointers_exhausted=False,
        other_bank_images_or_external_resource_copies_exhausted=False,
        global_tail_purpose_proved=False, code_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'MapMarkerReferencesInspection.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print('6 буквальных баз и 6 CALL, 15 ложных словных совпадений находятся в байтах инструкций.')
    return result


def inspect_external_resource_literals():
    """Литералы области маркеров вне Map, без объявления всех совпадений потребителями.

    Документация: ../../../Docs/MapMarkerSprites.md#адресные-совпадения-в-других-модулях
    """
    from collections import Counter
    reports=ROOT/'Tools/Disasm/Reports'
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    flow=json.loads((reports/'ControlFlow.json').read_bytes())
    candidates=[];checked=0
    # Проверка физического происхождения всех команд до поиска виртуальных совпадений.
    for region in flow:
        for row in region['instructions']:
            raw=bytes.fromhex(row['hex'])
            offset=entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)]==raw
            checked+=1
            if region['name']=='Map':continue
            values=[int(value,16) for value in re.findall(r'#([0-9A-F]{4})',row['operation'])]
            if any(0xCDC2<=value<0xD0C3 for value in values):
                candidates.append(dict(region=region['name'],**row))
    counts=Counter(row['region'] for row in candidates)
    assert counts==dict(Action=148,ThreeD=136,Controls=74,D3D=45,Intro=2,Station=1,Text=1)
    # Проверка редких совпадений фиксированных процедур отдельно от большого банкового кода.
    special=[row for row in candidates if row['region'] in ('Intro','Station','Text')]
    assert [(row['region'],row['address'],row['operation']) for row in special]==[
        ('Intro',0x6A5D,'CALL #CDCD'),('Intro',0x6AC4,'LD DE,#D000'),
        ('Station',0x6E92,'LD HL,#CE19'),('Text',0xC115,'LD HL,#CF18')]
    special_roles={('Intro',0x6A5D):'изменяемый CALL RunTimedEffect, CDCD заменяется до исполнения',
        ('Intro',0x6AC4):'адрес создаваемого столбцового обработчика D000, не указатель фазы маркера',
        ('Station',0x6E92):'QueuedMessageText.Entry, текст уведомления в станционном образе',
        ('Text',0xC115):'начало ресурса после MarketScript в LANG банка 6'}
    for row in special:
        row['reviewed_role']=special_roles[row['region'],row['address']]
    # Проверка банков всех двенадцати совпадений ACTION, исполненных из фиксированной RAM.
    from ActionBank4Writes import records, header_names
    writes={row['writer']:row for row in records(flow)}
    action_code={row['address']:row for region in flow if region['name']=='Action'
                 for row in region['instructions']}
    fixed_action=[row for row in candidates if row['region']=='Action' and row['address']<0xC000]
    assert len(fixed_action)==12
    fixed_qualified=[]
    for row in fixed_action:
        pc=row['address']
        if pc in (0x6B0D,0x6C86):
            assert action_code[pc-5]['operation']=='LD A,#11'
            assert action_code[pc-3]['operation']=='CALL #AB1B'
            assert row['operation']=='CALL #CEFA'
            fixed_qualified.append(dict(writer=pc,target=0xCEFA,target_bank=1,
                target_image='CONTROL',role='ProjectAndDrawBody.Entry'))
        else:
            write=writes[pc]
            assert write['target_bank']==4 and write['target_slot']==24
            fixed_qualified.append(dict(writer=pc,target=write['target'],target_bank=4,
                target_image='OBJECT3D',role=header_names()[write['target']]))
    assert Counter(row['target_bank'] for row in fixed_qualified)=={1:2,4:10}
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],
        original_instructions_physically_checked=checked,resource_address_interval=[0xCDC3,0xD0C3],
        preceding_word_overlap_address_included=0xCDC2,candidate_count=len(candidates),
        candidates_by_region=dict(counts),candidates=candidates,
        reviewed_fixed_or_nonmodule_context_candidates=special,
        fixed_action_candidates_qualified=fixed_qualified,
        fixed_action_qualification_scope='исходные селекторы, договоры загруженных CONTROL и OBJECT3D, paging не заблокирован',
        candidate_is_not_proof_of_bank1_marker_access=True,
        controls_bank1_contains_different_module_image=True,
        fixed_window_contexts_and_computed_addresses_exhausted=False,
        marker_tail_global_usage_proved=False,CPU_executed=False,
        assembly_executed=False,native_execution=False)
    (reports/'MapMarkerExternalReferencesInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,instructions=checked,candidates=len(candidates),regions=dict(counts))))


def main():
    reports=ROOT/'Tools/Disasm/Reports'
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    flow=json.loads(flow_bytes)
    functions=json.loads((reports/'Functions.json').read_bytes())
    function=next(row for row in functions if row['region']=='Map' and row['name']=='XorMapPointMarker')
    region=next(row for row in flow if row['name']=='Map')
    rows=[row for row in region['instructions'] if row['slot']==function['slot']
          and function['offset']<=row['offset']<function['end_offset']]
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    for row in rows:
        raw=bytes.fromhex(row['hex']);start=entries[row['slot']]['offset']+row['offset']
        assert disk[start:start+len(raw)]==raw
    first=next(i for i,row in enumerate(rows) if row['operation']=='LD A,(DE)')
    start=rows[first]['address']
    prefix=rows[first-9:first]
    assert [row['operation'] for row in prefix]==[
        'LD A,L','AND #07','RLCA','RLCA','RLCA','RLCA','LD L,A','LD H,#00','ADD HL,BC']
    code={row['address']:row for row in rows[first:]}
    proof=prove(code,start)
    assert proof['abstract_branch_paths']==3**6
    assert proof['reachable_instruction_count']==len(code)
    # Отрицательный контроль, дополнительное продвижение источника обязано разрушить доказательство.
    altered={pc:dict(row) for pc,row in code.items()}
    increment=next(pc for pc,row in altered.items() if row['operation']=='INC E')
    altered[increment]['operation']='INC HL'
    try:
        prove(altered,start)
    except AssertionError:
        pass
    else:
        raise AssertionError('Не обнаружено ошибочное продвижение ресурса')
    phases=[]
    for x in range(256):
        value=x&7
        for _ in range(4):value=((value<<1)|(value>>7))&255
        assert value==16*(x&7)
        phases.append(value)
    result=dict(passed=True,original_disk_sha256=manifest['sha256'],
                control_flow_sha256=sha256(flow_bytes).hexdigest(),
                function_instructions_checked=len(rows),draw_entry=start,**proof,
                phase_offsets=sorted(set(phases)),phase_selector_byte_inputs_checked=256,
                excluded_slot_offsets=[14,15],source_address_arithmetic_modulus=65536,
                arbitrary_screen_branch_outcomes_followed=True,branch_feasibility_not_required=True,
                mutated_increment_rejected=True,
                preconditions=['unchanged code','IRQ and reentry excluded',
                    'resource disjoint from bitmap code CPU stack address tables and accessed state',
                    'valid function contract'],
                symbolic_scope='draw suffix from first LD A,(DE) to RET',
                other_procedures_and_global_tail_purpose_proved=False,
                emulator_execution=False,assembly_executed=False,native_execution=False)
    (reports/'MapMarkerReadDomainVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Все ветви семистрочного рисователя: смещения чтений 0..13, хвостовые 14 и 15 не читаются.')


if __name__=='__main__':
    main()
