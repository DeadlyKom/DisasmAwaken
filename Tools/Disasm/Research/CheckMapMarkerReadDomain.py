"""Символьные смещения чтений фазы во всех ветвях развёрнутого рисователя.

Документация: ../../../Docs/MapMarkerSprites.md#статический-домен-чтения-фазы
Ссылки на ресурсы: ../../../Docs/MapMarkerSprites.md#буквальные-ссылки-и-ложные-словные-совпадения
Табличные помощники: ../../../Docs/MapMarkerSprites.md#табличные-чтения-пяти-растровых-помощников
Охват чтений: ../../../Docs/MapMarkerSprites.md#реестр-явных-косвенных-чтений-karta
"""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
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


def inspect_station_and_action_tail_words(disk, entries, flow, source_map, objects):
    """Проверяет владельцев слов, совпавших с адресами конечных пар KARTA."""
    from collections import Counter, defaultdict
    tails = {base + phase * 16 + end for base in range(0xCDC3, 0xD0C3, 128)
             for phase in range(8) for end in (14, 15)}
    by_byte = defaultdict(set)
    for group in flow:
        for row in group['instructions']:
            for byte in range(row['offset'], row['offset'] + len(bytes.fromhex(row['hex']))):
                by_byte[row['slot'], byte].add((group['name'], row['address'], row['operation']))
    results = []
    for slot in (4, 17):
        entry = entries[slot]
        data = disk[entry['offset']:entry['offset'] + entry['length']]
        parts = [row for row in source_map if row['slot'] == slot]
        matches = []
        for offset in range(len(data) - 1):
            word = int.from_bytes(data[offset:offset + 2], 'little')
            if word not in tails:
                continue
            owner, = [row for row in parts if row['offset'] <= offset < row['offset'] + row['length']]
            if owner['kind'] == 'code':
                first, second = by_byte[slot, offset], by_byte[slot, offset + 1]
                assert first and second
                matches.append(dict(file_offset=offset, value=word, source=owner['path'],
                                    role='instruction_bytes', instruction_positions=sorted(first | second)))
                continue
            assert offset + 2 <= owner['offset'] + owner['length']
            path = owner['path']
            role = {
                'Source/Station/Resources/InitialRowLow.bin': 'screen_row_low_byte_table',
                'Source/Station/Resources/InitialColumnByte.bin': 'screen_column_byte_table',
                'Source/Station/Resources/InitialCellOwners.bin': 'cell_owner_bytes',
                'Source/Action/Data/SineTable.asm': 'sine_sample_bytes',
                'Source/Action/Data/ObjectPointers.asm': 'object3d_model_pointer',
                'Source/Action/Data/ClipTargetLowRows4F.asm': 'adjacent_clip_target_low_bytes',
            }[path]
            row = dict(file_offset=offset, value=word, source=path, role=role)
            if role == 'object3d_model_pointer':
                assert (offset - owner['offset']) % 2 == 0
                object_slot = entries[24]
                assert 0xC000 <= word < 0xC000 + object_slot['length']
                assert word in objects
                row.update(physical_target_bank=4, physical_target_slot=24, object_model=objects[word],
                           target_file_offset=word - 0xC000)
            matches.append(row)
        expected = ({'instruction_bytes': 37, 'screen_row_low_byte_table': 2,
                     'screen_column_byte_table': 1, 'cell_owner_bytes': 1} if slot == 4 else
                    {'instruction_bytes': 64, 'sine_sample_bytes': 1, 'object3d_model_pointer': 5,
                     'adjacent_clip_target_low_bytes': 1})
        counts = Counter(match['role'] for match in matches)
        assert counts == expected
        results.append(dict(slot=slot, logical_bytes=len(data), counts=dict(counts), matches=matches))
    return results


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
    source_map_raw = (reports/'SourceMap.json').read_bytes()
    from ActionModelPhysicalData import AUTHORED_PRIMARY_NAMES
    from ActionObjectPointersData import TABLE, parse
    pointer_bytes, _ = parse((ROOT / TABLE[1]).read_text('utf-8'))
    action_offset = entries[17]['offset']
    assert pointer_bytes == disk[action_offset + TABLE[2]:action_offset + TABLE[3]]
    object_pointers = {0xC000 + offset: name for offset, name in AUTHORED_PRIMARY_NAMES.items()}
    tail_words = inspect_station_and_action_tail_words(
        disk, entries, flow, json.loads(source_map_raw), object_pointers)
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],
        original_instructions_physically_checked=checked,resource_address_interval=[0xCDC3,0xD0C3],
        preceding_word_overlap_address_included=0xCDC2,candidate_count=len(candidates),
        candidates_by_region=dict(counts),candidates=candidates,
        reviewed_fixed_or_nonmodule_context_candidates=special,
        fixed_action_candidates_qualified=fixed_qualified,
        station_and_action_raw_marker_tail_words=tail_words,
        checked_source_map_sha256=sha256(source_map_raw).hexdigest(),
        fixed_action_qualification_scope='исходные селекторы, договоры загруженных CONTROL и OBJECT3D, paging не заблокирован',
        candidate_is_not_proof_of_bank1_marker_access=True,
        controls_bank1_contains_different_module_image=True,
        fixed_window_contexts_and_computed_addresses_exhausted=False,
        marker_tail_global_usage_proved=False,CPU_executed=False,
        assembly_executed=False,native_execution=False)
    (reports/'MapMarkerExternalReferencesInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,instructions=checked,candidates=len(candidates),regions=dict(counts))))


def inspect_table_helper_reads(region, functions, disk, entries):
    """Домен двенадцати табличных чтений, без вывода о возвращённых указателях."""
    prefixes = {
        'PrepareLeftRasterPoint': [
            'LD L,C','LD C,A','LD H,#EE','LD B,(HL)','INC H',
            'LD A,(HL)','INC H','LD L,C','ADD A,(HL)'],
        'PrepareRightRasterPoint': [
            'PUSH AF','LD A,B','LD (#DFB8),A','POP AF','LD L,C','LD C,A',
            'LD H,#EE','LD B,(HL)','INC H','LD A,(HL)','INC H','LD L,C','ADD A,(HL)'],
        'SeekRasterRowUp': [
            'LD C,A','LD A,C','PUSH AF','PUSH BC','LD L,A','LD H,#EE',
            'LD B,(HL)','INC H','LD A,(HL)'],
        'SeekRasterRowDown': [
            'LD C,A','LD A,C','PUSH AF','PUSH BC','LD L,A','LD H,#EE',
            'LD B,(HL)','INC H','LD A,(HL)'],
        'LookupSquare': [
            'PUSH HL','LD H,#E9','LD L,A','LD E,(HL)','INC H','LD D,(HL)'],
    }
    helpers=[]
    for name, expected in prefixes.items():
        owner=next(row for row in functions if row['region']=='Map' and row['name']==name)
        rows=sorted((row for row in region['instructions'] if row['slot']==owner['slot']
                    and owner['offset']<=row['offset']<owner['end_offset']),key=lambda row:row['offset'])
        assert [row['operation'] for row in rows[:len(expected)]]==expected
        cursor=owner['offset'];reads=[]
        # Сверка полного тела исключает незарегистрированные команды между проверенными участками.
        for index,row in enumerate(rows):
            raw=bytes.fromhex(row['hex']);position=entries[row['slot']]['offset']+row['offset']
            assert row['offset']==cursor and disk[position:position+len(raw)]==raw
            cursor+=len(raw)
            if re.search(r'\((?:HL|DE|BC|IX|IY)(?:[+-][^)]*)?\)',row['operation']):
                assert index<len(expected)
                reads.append(row)
        assert cursor==owner['end_offset']
        intervals=([[0xE900,0xEAFF]] if name=='LookupSquare' else
                   [[0xEE00,0xF0FF]] if name.startswith('Prepare') else [[0xEE00,0xEFFF]])
        helpers.append(dict(name=name,source=owner['path'],original_instructions=len(rows),
                            table_read_sites=reads,address_intervals=intervals))
    from MarkerSpriteTables import RESOURCES
    assert tuple(base for _,base in RESOURCES)==(0xCDC3,0xCE43,0xCEC3,0xCF43,0xCFC3,0xD043)
    tails={base+16*phase+offset for _,base in RESOURCES for phase in range(8) for offset in (14,15)}
    addresses={address for helper in helpers for low,high in helper['address_intervals']
               for address in range(low,high+1)}
    assert len(tails)==96 and len(addresses)==1280 and not addresses.intersection(tails)
    assert sum(len(helper['table_read_sites']) for helper in helpers)==12
    return dict(helpers=helpers,original_instructions_checked=sum(h['original_instructions'] for h in helpers),
                table_read_sites=12,possible_table_cells=len(addresses),marker_tail_overlaps=[],
                all_byte_indices_included=True,table_contents_need_not_be_valid_for_read_address_bound=True,
                CPU_stack_accesses_returned_pointers_and_callers_proved=False,
                requires_original_code_and_no_IRQ_NMI_or_external_register_changes=True)


def inspect_variant_selection_and_centre(region,functions,disk,entries):
    """Второй список селектора и центральный знак, до входа в анимационные обёртки."""
    bodies={};checked=0
    for name in ('SelectVariantResource','DrawVariantCluster'):
        owner=next(row for row in functions if row['region']=='Map' and row['name']==name)
        rows=sorted((row for row in region['instructions'] if row['slot']==owner['slot']
            and owner['offset']<=row['offset']<owner['end_offset']),key=lambda row:row['offset'])
        cursor=owner['offset']
        for row in rows:
            raw=bytes.fromhex(row['hex']);position=entries[row['slot']]['offset']+row['offset']
            assert row['offset']==cursor and disk[position:position+len(raw)]==raw
            cursor+=len(raw);checked+=1
        assert cursor==owner['end_offset'];bodies[name]=rows
    selector=bodies['SelectVariantResource']
    start=next(i for i,row in enumerate(selector) if row['operation']=='LD IX,#9938')
    expected=['LD IX,#9938','LD BC,#0005','LD DE,(#9846)','ADD IX,BC','LD A,(IX+#00)',
        'OR A','JP M,#C822','LD L,(IX+#02)','LD H,(IX+#03)','OR A','SBC HL,DE','JR NZ,#C7F5',
        'LD L,A','LD H,(IX+#01)','LD DE,(#9844)','OR A','SBC HL,DE','JR NZ,#C7F1',
        'LD A,#00','CP (IX+#04)','JR NZ,#C7F1','LD HL,#CD63','POP BC','RET','LD HL,#CD03','POP BC','RET']
    assert [row['operation'] for row in selector[start:]]==expected
    selector_sites=[row['address'] for row in selector if '(IX+' in row['operation']]
    assert len(selector_sites)==5
    # Любое отрицательное начало завершает поиск, включая FF, полный положительный префикс ограничен конечным 80.
    list_reads=set()
    for index in range(11):
        address=0x993D+5*index;list_reads.add(address)
        if index<10:list_reads.update(range(address+1,address+5))
    assert list_reads==set(range(0x993D,0x9970))
    centre=bodies['DrawVariantCluster'];foot=[row['address'] for row in centre if row['operation']=='LD A,#1C'][-1]
    prefix=['LD (#C7B6),A',"EX AF,AF'",'LD A,#04','ADD A,E','LD L,A','LD A,#04','ADD A,D','LD H,A',
        'ADD HL,HL','ADD HL,HL','ADD HL,HL','PUSH HL','EX DE,HL','LD L,D','LD H,#82',
        'LD D,(HL)','INC H','LD A,(HL)','INC H','LD L,E','OR (HL)','LD E,A','EX DE,HL']
    draw=['INC H']*4+['LD A,#1C','XOR (HL)','LD (HL),A']
    for _ in range(3):draw+=['INC H','LD A,#3E','XOR (HL)','LD (HL),A']
    tail=['INC H','LD A,L','ADD A,#20','LD L,A',f'JR C,#{foot:04X}','LD A,H','SUB #08','LD H,A',
        'LD A,#1C','XOR (HL)','LD (HL),A','POP HL','LD BC,#0603','ADD HL,BC','LD B,H','LD C,L']
    assert [row['operation'] for row in centre]==prefix+draw+tail
    table_sites=[row['address'] for row in centre if row['operation'] in ('LD D,(HL)','LD A,(HL)','OR (HL)')]
    pixel_sites=[row['address'] for row in centre if row['operation']=='XOR (HL)']
    assert len(table_sites)==3 and len(pixel_sites)==5
    from CheckRowHighlight import make_context
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import PC,H,L,SP
    _,_,banks=make_context();baseline=bytearray(65536)
    for bank,address in ((5,0x4000),(2,0x8000),(1,0xC000)):
        baseline[address:address+0x4000]=bytes(banks[bank])
    assert all(baseline[0x8200+y]==(0x40|((y&0xC0)>>3)|(y&7))
        and baseline[0x8300+y]==((y&0x38)<<2) for y in range(256))
    assert all(baseline[0x8400+x]==x>>3 for x in range(256))
    def addresses(scaled):
        y,x=scaled>>8,scaled&255
        initial=(baseline[0x8200+y]<<8)|(baseline[0x8300+y]|baseline[0x8400+x])
        high=initial>>8;low=initial&255;total=low+32
        return [((high+4+line)<<8)|low for line in range(4)]+[
            (((high+8) if total>=256 else high)<<8)|(total&255)]
    # Побайтовые прибавления четырёх биективны, полный словный сдвиг даёт 8192 разных начал.
    scaled={8*((((y+4)&255)<<8)|((x+4)&255))&65535 for y in range(256) for x in range(256)}
    assert scaled==set(range(0,65536,8))
    pixels={address for word in scaled for address in addresses(word)}
    expected_pixels={page+offset for page in range(0x4000,0x4400,256) for offset in range(32,256)}
    expected_pixels.update(range(0x4400,0x6700));expected_pixels.update(range(0x6700,0x6720))
    assert pixels==expected_pixels and len(pixels)==9888
    profiles=[]
    # Проверка обычного и неэкранного префиксов до первого анимационного обработчика.
    for origin in (0x0810,0x1BFB):
        memory=bytearray(baseline);memory[0x7000:0x7002]=bytes((0xFF,0x3F))
        word=8*(((((origin>>8)+4)&255)<<8)|(((origin&255)+4)&255))&65535
        expected_memory=bytearray(memory);expected_memory[0xC7B6]=6
        expected_memory[0x6FFE:0x7000]=word.to_bytes(2,'little')
        destinations=addresses(word)
        for address,mask in zip(destinations,(0x1C,0x3E,0x3E,0x3E,0x1C)):expected_memory[address]^=mask
        cpu=Simulator(memory,{'PC':0xC677,'SP':0x7000,'DE':origin,'AF':0x0600});observed=[]
        for steps in range(500):
            if cpu.registers[PC]==0xC6C0:break
            if cpu.registers[PC] in pixel_sites:observed.append(cpu.registers[H]*256+cpu.registers[L])
            cpu.run()
        else:raise AssertionError('Centre prefix did not reach AnimateVariant0')
        assert memory==expected_memory and observed==destinations and cpu.registers[SP]==0x7000
        base=(word+0x0603)&65535
        assert cpu.registers[H]*256+cpu.registers[L]==base
        profiles.append(dict(input_DE=origin,scaled_word=word,pixel_addresses=observed,
            CPU_steps=steps,all_RAM_compared=True,stop_before_animation=0xC6C0))
    from MarkerSpriteTables import RESOURCES
    tails={base+16*phase+offset for _,base in RESOURCES for phase in range(8) for offset in (14,15)}
    assert not (list_reads|pixels|set(range(0x8200,0x8500))).intersection(tails)
    return dict(original_instructions_checked=checked,selector_read_sites=selector_sites,
        centre_read_sites=table_sites+pixel_sites,selector_list_read_interval=[0x993D,0x996F],
        selector_negative_FF_also_terminates=True,selector_final_80_required=True,
        centre_table_read_interval=[0x8200,0x84FF],scaled_coordinate_words=8192,
        byte_origin_pairs_checked=65536,centre_pixel_cells=9888,centre_pixel_bounds=[min(pixels),max(pixels)],
        centre_CPU_profiles=profiles,marker_tail_overlaps=[],
        assumptions=['selector original Entry and preserved negative marker after ten second-list records',
            'centre original Entry, station address table formulas and instruction sequence',
            'CPU stack disjoint from centre pixel writes, no IRQ NMI external code or register changes'],
        original_SAVE5_zero_terminator_or_native_outside_bitmap_reachability_proved=False,
        selector_CPU_execution=False,CPU_execution=True,assembly_executed=False,native_execution=False)


def inspect_point_chain_reads(region,functions,disk,entries):
    """Адресные семейства цепочки при известном вызове DrawMapScene, включая HL' классификатора."""
    owner=next(row for row in functions if row['region']=='Map' and row['name']=='DrawMapPointChain')
    rows=sorted((row for row in region['instructions'] if row['slot']==owner['slot']
        and owner['offset']<=row['offset']<owner['end_offset']),key=lambda row:row['offset'])
    code={row['address']:row for row in region['instructions']};checked=set();cursor=owner['offset']
    def verify(row):
        raw=bytes.fromhex(row['hex']);position=entries[row['slot']]['offset']+row['offset']
        assert disk[position:position+len(raw)]==raw;checked.add(row['address'])
    for row in rows:
        assert row['offset']==cursor;verify(row);cursor+=len(bytes.fromhex(row['hex']))
    assert cursor==owner['end_offset']
    call_index=next(index for index,row in enumerate(region['instructions']) if row['address']==0xC148)
    caller=region['instructions'][call_index-3:call_index+1]
    assert [row['operation'] for row in caller]==['LD HL,#993D','LD DE,#9970','BIT 7,(HL)','CALL Z,#D1AC']
    for row in caller:verify(row)
    chain_calls=[row['address'] for row in region['instructions'] if re.fullmatch(r'CALL(?: [A-Z]+,| )#D1AC',row['operation'])]
    classifier_calls=[row['address'] for row in region['instructions'] if re.fullmatch(r'CALL(?: [A-Z]+,| )#D430',row['operation'])]
    assert chain_calls==[0xC148] and classifier_calls==[0xD1ED]
    prefix=['LD A,(DE)','AND #0F','RET Z','DEC A','RET Z','INC A','PUSH DE','LD DE,#F800']
    assert [row['operation'] for row in rows[:len(prefix)]]==prefix
    loop_start=len(prefix);loop_end=next(index for index,row in enumerate(rows) if row['operation']==f'JP NZ,#{rows[loop_start]["address"]:04X}')
    low=0;read_offsets=[];convert_sites=[]
    harmless={"EX AF,AF'",'LD C,A','SUB C','SBC A,C','LD (DE),A','INC DE','DEC A'}
    # Прослеживание полного HL по преобразователю одной пятибайтовой записи без подмены переносов байтов.
    for row in rows[loop_start:loop_end]:
        op=row['operation']
        if op=='INC HL':low+=1
        elif op=='DEC HL':low-=1
        elif op=='LD A,(HL)':read_offsets.append(low);convert_sites.append(row['address'])
        elif re.fullmatch(r'LD A,\(#[0-9A-F]{4}\)',op):pass
        else:assert op in harmless,op
    assert low==5 and read_offsets==[2,0,3,1]
    assert [row['operation'] for row in rows[loop_end+1:loop_end+4]]==['POP HL','EXX','CALL #D430']
    child_prefix=[code[pc] for pc in (0xD430,0xD433,0xD434,0xD435,0xD436,0xD437)]
    assert [row['operation'] for row in child_prefix]==['LD HL,#F801','XOR A',"EX AF,AF'",'EXX','LD A,(HL)','EXX']
    for row in child_prefix:verify(row)
    assert [row['operation'] for row in rows if 'IX' in row['operation'] and '(IX+' not in row['operation']]==[
        'LD IXH,#F8','LD IXL,A','LD IXL,A','PUSH IX','POP IX']
    indexed=[row for row in rows if '(IX+' in row['operation']]
    assert len(indexed)==10
    displacements=[int(re.search(r'\(IX\+#([0-9A-F]{2})\)',row['operation'])[1],16) for row in indexed]
    assert sorted(displacements)==sorted(list(range(5))*2)
    tail=['LD HL,#F900','LD A,(HL)','INC L','LD (#DE2B),A','LD A,(HL)','INC L',
        'LD (#DE2C),A','LD A,(HL)','INC L','LD (#DE2D),A','LD A,(HL)',
        'LD (#DE2E),A','JP #D2A0']
    assert [row['operation'] for row in rows[-len(tail):]]==tail
    all_reads=[row['address'] for row in rows if re.fullmatch(r'LD [A-Z]+,\((?:HL|DE|IX\+#[0-9A-F]{2})\)',row['operation'])]
    assert len(all_reads)==23
    point_addresses={0x993D+5*record+offset for record in range(15) for offset in read_offsets}
    header_addresses=set(range(0x9970,0x9980))
    index_addresses={0xF800+index+offset for index in range(256) for offset in range(5)}
    assert min(point_addresses)==0x993D and max(point_addresses)==0x9986
    assert index_addresses==set(range(0xF800,0xF904))
    from MarkerSpriteTables import RESOURCES
    tails={base+16*phase+offset for _,base in RESOURCES for phase in range(8) for offset in (14,15)}
    assert not (point_addresses|header_addresses|index_addresses).intersection(tails)
    from CheckRowHighlight import make_context
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import PC,SP
    _,_,banks=make_context();profiles=[];snapshots=[]
    # Два одинаковых N=11 и режима с различием только бита 6, остановка до классификации и растровых детей.
    for layout in (0x0B,0x4B):
        memory=bytearray(65536)
        for bank,address in ((5,0x4000),(2,0x8000),(1,0xC000)):
            memory[address:address+0x4000]=bytes(banks[bank])
        memory[0x6300:0x6304]=bytes(4)
        memory[0x993D:0x9942]=bytes(5)
        memory[0x9970]=layout
        memory[0x7000:0x7002]=bytes((0xFF,0x3F))
        expected=bytearray(memory)
        call_return=caller[-1]['address']+len(bytes.fromhex(caller[-1]['hex']))
        expected[0x6FFC:0x6FFE]=(0x9970).to_bytes(2,'little')
        expected[0x6FFE:0x7000]=call_return.to_bytes(2,'little')
        for index in range(11):
            source=0x993D+5*index;target=0xF800+5*index
            expected[target:target+4]=bytes((memory[source+2],memory[source],memory[source+3],memory[source+1]))
        cpu=Simulator(memory,{'PC':caller[0]['address'],'SP':0x7000})
        for steps in range(1000):
            if cpu.registers[PC]==0xD1ED:break
            cpu.run()
        else:raise AssertionError('Point-chain prefix did not reach classifier call')
        assert memory==expected and cpu.registers[SP]==0x6FFE
        assert cpu.registers[22:24]==[0x99,0x70] and memory[0xF835]==layout
        profiles.append(dict(Layout=layout,count=11,root_call_executed=True,
            stop_before_classifier_call=0xD1ED,descriptor_HL_alternate=0x9970,
            record10_source=0x996F,record10_Y_high_address=0xF835,
            record10_output=memory[0xF832:0xF837].hex(),CPU_steps=steps,
            all_RAM_compared=True,physical_ten_record_capacity_exceeded=True))
        snapshots.append(bytes(memory))
    differences=[address for address,(left,right) in enumerate(zip(*snapshots)) if left!=right]
    assert differences==[0x9970,0xF835]
    return dict(original_instructions_checked=len(checked),chain_read_sites=all_reads,
        classifier_descriptor_read_site=0xD436,registered_chain_callers=chain_calls,
        registered_classifier_callers=classifier_calls,input_point_base=0x993D,input_header=0x9970,
        record_component_offsets=read_offsets,record_stride=5,count_nibble_values=16,
        coordinate_read_bound=[0x993D,0x9986],header_and_index_read_bound=[0x9970,0x997F],
        indexed_record_read_bound=[0xF800,0xF903],all_256_index_bytes_included=True,
        clip_output_read_interval=[0xF900,0xF903],descriptor_address_at_D436=0x9970,
        capacity_overrun_conversion_CPU_profiles=profiles,paired_RAM_difference_addresses=differences,
        marker_tail_overlaps=[],
        assumptions=['original registered DrawMapScene call with HL=993D DE=9970',
            'original chain and classifier code, stable input header during conversion and classification',
            'BuildMapPointOutcodes preserves alternate HL as its original contract states',
            'saved HL BC and IX frames remain intact across raster and clip children',
            'child register contracts hold, no pixel writes corrupt active code frames or input arrays',
            'no IRQ NMI external writes or indirect calls outside these entry contexts'],
        index_validity_or_geometry_or_complete_native_game_proved=False,
        native_reachability_of_N11_profiles_proved=False,CPU_execution=True)


def inspect_window_and_outcode_reads(region,functions,disk,entries):
    """Фиксированные страницы настройки и сохранение H=F8 при любом пути одной итерации."""
    bodies={};checked=0
    for name in ('SetupMapRasterWindow','BuildMapPointOutcodes'):
        owner=next(row for row in functions if row['region']=='Map' and row['name']==name)
        rows=sorted((row for row in region['instructions'] if row['slot']==owner['slot']
            and owner['offset']<=row['offset']<owner['end_offset']),key=lambda row:row['offset'])
        cursor=owner['offset']
        for row in rows:
            raw=bytes.fromhex(row['hex']);position=entries[row['slot']]['offset']+row['offset']
            assert row['offset']==cursor and disk[position:position+len(raw)]==raw
            cursor+=len(raw);checked+=1
        assert cursor==owner['end_offset'];bodies[name]=rows
    window=bodies['SetupMapRasterWindow'];start=next(i for i,row in enumerate(window) if row['address']==0xD17B)
    tail=['LD C,E','LD L,H','LD H,#EE','LD D,(HL)','INC H','LD E,(HL)','LD (#DFBC),DE',
        'LD HL,#EE00','LD D,(HL)','INC H','LD E,(HL)','INC H','LD L,#00','LD (#DFBA),DE',
        'LD A,(HL)','LD (#E11A),A','LD (#E273),A','LD (#E5DC),A','LD L,C','LD A,(HL)',
        'LD (#E0F5),A','LD (#E25B),A','LD (#E5EE),A','LD (#E62C),A','RET']
    assert [row['operation'] for row in window[start:]]==tail
    window_reads=[row['address'] for row in window if row['operation'] in ('LD D,(HL)','LD E,(HL)','LD A,(HL)')]
    assert len(window_reads)==6 and all(pc>=0xD17B for pc in window_reads)
    outcodes=bodies['BuildMapPointOutcodes'];code={row['address']:row for row in outcodes}
    prefix=['LD HL,#F801','XOR A',"EX AF,AF'",'EXX','LD A,(HL)','EXX','AND #0F',
        'LD B,A','ADD A,A','ADD A,A','ADD A,B','LD B,A']
    assert [row['operation'] for row in outcodes[:len(prefix)]]==prefix
    entry=outcodes[len(prefix)]['address'];stop=next(row['address'] for row in outcodes if row['operation']=='CP B')
    stop_index=next(index for index,row in enumerate(outcodes) if row['address']==stop)
    assert [row['operation'] for row in outcodes[stop_index-2:stop_index+1]]==['LD A,L','INC L','CP B']
    no_entry={stop,outcodes[stop_index-1]['address']}
    for row in outcodes:
        jump=re.fullmatch(r'(?:JP|JR) (?:(?:[A-Z]+),)?#([0-9A-F]{4})',row['operation'])
        assert not jump or int(jump[1],16) not in no_entry
    allowed={'LD C,#00','LD A,(HL)','AND A','LD A,C','RLCA','XOR #F0','OR C',
        'LD (HL),A',"EX AF,AF'",'OR (HL)','LD A,L'}
    sites=set();writes=set();states=0
    # Обе стороны каждого условного перехода допустимы, содержимое полей и CP-порогов не фиксируется.
    for initial in range(256):
        pending=[(entry,initial)];seen=set();exits=set()
        while pending:
            pc,low=pending.pop()
            if (pc,low) in seen:continue
            seen.add((pc,low))
            if pc==stop:exits.add(low);continue
            row=code[pc];op=row['operation'];following=pc+len(bytes.fromhex(row['hex']))
            if op=='INC L':low=(low+1)&255
            elif op=='DEC L':low=(low-1)&255
            elif op in ('LD A,(HL)','OR (HL)'):sites.add(pc)
            elif op=='LD (HL),A':writes.add(pc)
            elif re.fullmatch(r'CP #[0-9A-F]{2}|SET [0-3],C',op):pass
            elif match:=re.fullmatch(r'(JP|JR) (?:(M|NZ|NC),)?#([0-9A-F]{4})',op):
                target=int(match[3],16);pending.append((target,low))
                if match[2]:pending.append((following,low))
                continue
            else:assert op in allowed,(pc,op)
            pending.append((following,low))
        assert exits=={(initial+5)&255};states+=len(seen)
    assert len(sites)==5 and len(writes)==1 and 0xD436 not in sites
    iterations=[]
    # Расчёт первого совпадения 5*k с 5*N по модулю 256, проверка выполняется после записи, а не перед ней.
    for count in range(16):
        low=1;starts=set()
        for step in range(1,257):
            starts.add(low)
            comparison=(low+4)&255;low=(low+5)&255
            if comparison==5*count:break
        assert step==(count if count else 256) and low==((1+5*count)&255)
        if count==0:assert starts==set(range(256))
        iterations.append(step)
    return dict(original_instructions_checked=checked,window_read_sites=window_reads,
        window_read_interval=[0xEE00,0xF0FF],outcode_work_read_sites=sorted(sites),
        outcode_work_write_sites=sorted(writes),outcode_work_interval=[0xF800,0xF8FF],
        one_iteration_initial_low_values=256,one_iteration_abstract_states=states,
        all_paths_preserve_H_F8_and_advance_L_by_five=True,count_iterations=iterations,
        count_zero_visits_all_low_start_values=True,
        input_descriptor_read_site_not_classified=0xD436,
        assumptions=['original Entries and instruction sequence',
            'runtime StopX and StopY change only CP operands',
            'no IRQ NMI or external register/code changes'],
        input_alternate_HL_pointer_or_global_marker_tail_unused_proved=False,CPU_execution=False)


def inspect_stored_list_reads(region,functions,disk,entries):
    """Поисковые домены и прямой подсчёт при сохранном ограничителе после десяти записей."""
    from InspectStoredMapSearchDomains import inspect
    reports=ROOT/'Tools/Disasm/Reports'
    raw=(reports/'StoredMapSearchDomainsInspection.json').read_bytes()
    proof=inspect()
    assert proof==json.loads(raw) and proof['passed'] and proof['records_before_terminator']==10
    selected=[]
    for name,count in (('ReadStoredMapVariant',5),('FindStoredMapPoint',4)):
        owner=next(row for row in functions if row['region']=='Map' and row['name']==name)
        reads=[row for row in region['instructions'] if row['slot']==owner['slot']
            and owner['offset']<=row['offset']<owner['end_offset'] and re.search(
                r'^LD [A-Z]+,\((?:IX\+#[0-9A-F]{2}|DE)\)$',row['operation'])]
        assert len(reads)==count;selected.extend(row['address'] for row in reads)
    code={row['address']:row for row in region['instructions']}
    sequence=[code[pc] for pc in (0xCA1B,0xCA1E,0xCA21,0xCA23,0xCA24,0xCA25,0xCA26,0xCA29,0xCA2B,0xCA2C)]
    assert [row['operation'] for row in sequence]==['LD HL,#993D','LD DE,#0005','LD B,#00',
        'LD A,(HL)','ADD HL,DE','INC A','JP M,#CA2E','JR Z,#CA23','INC B','JR #CA23']
    for row in sequence:
        value=bytes.fromhex(row['hex']);position=entries[row['slot']]['offset']+row['offset']
        assert disk[position:position+len(value)]==value
    # Обход возможных количества и позиции, FF пропускается, 00..7E считаются, 7F..FE останавливают проход.
    pending=[(0,0)];states=set();counts=set();read_addresses=set()
    while pending:
        index,count=pending.pop()
        if (index,count) in states:continue
        states.add((index,count));assert 0<=index<=10 and 0<=count<=index
        read_addresses.add(0x993D+5*index)
        values=(0x80,) if index==10 else range(256)
        for value in values:
            updated=(value+1)&255
            if updated&128:counts.add(count)
            elif updated==0:pending.append((index+1,count))
            else:pending.append((index+1,count+1))
    assert read_addresses==set(range(0x993D,0x9970,5)) and counts==set(range(11))
    from MarkerSpriteTables import RESOURCES
    tails={base+16*phase+offset for _,base in RESOURCES for phase in range(8) for offset in (14,15)}
    assert not read_addresses.intersection(tails)
    assert all(not set(profile['read_addresses']).intersection(tails) for profile in proof['profiles'])
    # Проверка исходного обратного шага и нижнего ограничения, выполняемого только после поиска.
    backward=[code[pc] for pc in (0xC9FB,0xC9FE,0xCA01,0xCA02,0xCA03,0xCA05,0xCA08,
        0xCA09,0xCA0C,0xCA0F,0xCA10,0xCA12,0xCA14,0xCA15,0xCA17,0xCA18)]
    assert [row['operation'] for row in backward]==[
        'LD HL,(#6309)','LD BC,#FFFB','LD A,(HL)','INC A','JR Z,#CA08',
        'JP P,#CA0C','ADD HL,BC','JP #CA01','LD DE,#993D','OR A','SBC HL,DE',
        'JR NC,#CA17','EX DE,HL','JR #CA18','ADD HL,DE','LD (#6309),HL']
    for row in backward:
        value=bytes.fromhex(row['hex']);position=entries[row['slot']]['offset']+row['offset']
        assert disk[position:position+len(value)]==value
    anchors=[]
    # Поиск физического байта B7 во всех восьми исходных блоках состояния, его сохранность условна.
    for slot in (4,11,12,13,14,15,16,17):
        state_offset=0x383B if slot==4 else 0x3BBD if slot==17 else 0
        offset=state_offset+0xB7;value=disk[entries[slot]['offset']+offset]
        assert value==0
        anchors.append(dict(slot=slot,file_offset=offset,value=value))
    # Проверка предиката остановки для всех байтов, FF после INC исключается отдельным JR Z.
    stopping=[]
    for value in range(256):
        updated=(value+1)&255
        if updated!=0 and not updated&128:stopping.append(value)
    assert stopping==list(range(0x7F))
    backward_profiles=[];backward_addresses=set()
    # Перечисление всех потенциальных мест ранней остановки до сохранного нуля для десяти входных курсоров.
    for cursor in range(0x993D,0x996B,5):
        addresses=list(range(cursor,0x98F1,-5))
        assert addresses[-1]==0x98F2 and len(addresses)<=25
        assert all(left-right==5 for left,right in zip(addresses,addresses[1:]))
        backward_addresses.update(addresses)
        backward_profiles.append(dict(initial_cursor=cursor,read_address_superset=addresses,
            maximal_read_count=len(addresses),possible_stored_cursors=sorted({max(0x993D,address) for address in addresses})))
    assert backward_addresses==set(range(0x98F2,0x996B,5)) and len(backward_addresses)==25
    assert not backward_addresses.intersection(tails)
    return dict(search_read_sites=selected,forward_count_read_sites=[0xCA23],
        conditional_backward_read_sites=[0xCA01],backward_prefix_instructions_checked=len(backward),
        backward_stopping_values=stopping,backward_original_anchor_address=0x98F2,
        backward_original_anchor_copies=anchors,backward_cursor_profiles=backward_profiles,
        backward_read_address_superset=sorted(backward_addresses),backward_maximal_read_count=25,
        backward_assumptions=['Cursor initially names one of the ten record starts 993D..996A',
            'byte 98F2 remains zero while the original backward loop runs',
            'unchanged code and stable mapped memory, no IRQ NMI reentry or external writes'],
        backward_anchor_global_preservation_proved=False,
        search_proof_report='Tools/Disasm/Reports/StoredMapSearchDomainsInspection.json',
        search_proof_report_sha256=sha256(raw).hexdigest(),search_proof_recomputed_equal=True,
        search_producer_sha256=sha256((Path(__file__).parent/'InspectStoredMapSearchDomains.py').read_bytes()).hexdigest(),
        source_search_instructions_checked=proof['original_instructions_checked'],
        search_profiles=proof['profiles'],forward_count_states=len(states),
        forward_count_read_addresses=sorted(read_addresses),forward_count_values=sorted(counts),
        marker_tail_overlaps=[],SAVE5_zero_terminators_outside_this_proof=True,
        assumptions=['original search entry points, record size five and preserved final 80 after ten records',
            'forward counting begins at CA1B after successful backward cursor normalization',
            'no IRQ NMI external code or list changes, CPU stack disjoint from data'],
        backward_cursor_search_or_global_terminator_preservation_proved=False,CPU_execution=False)


def inspect_scene_list_read_domains(region,functions,disk,entries):
    """Чтения трёх списков и курсора сцены при сохранных ограничителях."""
    rows=[row for row in region['instructions'] if 0xC0C0<=row['address']<0xC14B]
    assert len(rows)==75 and sha256('\n'.join(row['operation'] for row in rows).encode()).hexdigest()==(
        '33afc1537cc724a6db51a28b21962ac666a0472897b3f967a94ecf36f75c7faf')
    cursor=0xC0C0
    for row in rows:
        raw=bytes.fromhex(row['hex']);position=entries[row['slot']]['offset']+row['offset']
        assert row['address']==cursor and disk[position:position+len(raw)]==raw
        cursor+=len(raw)
    assert cursor==0xC14B
    cursor_sites=[0xC0C3,0xC0C9,0xC0CB,0xC0CD]
    first_sites=[0xC0D7,0xC0E0,0xC0E2,0xC0E4]
    auxiliary_sites=[0xC100,0xC109,0xC10C,0xC10F,0xC112]
    second_sites=[0xC127,0xC12E,0xC130,0xC132]
    sites=cursor_sites+first_sites+auxiliary_sites+second_sites+[0xC146]
    selected=[row['address'] for row in rows if (re.search(r'\((HL|IX\+#[0-9A-F]{2})\)',row['operation'])
        and not row['operation'].startswith('LD ('))]
    assert sorted(sites)==selected and len(sites)==18
    # Проверка различающихся предикатов трёх циклов по каждому возможному первому байту.
    first_actions={};second_actions={};auxiliary_actions={}
    for value in range(256):
        incremented=(value+1)&255
        first_actions[value]='skip' if incremented==0 else 'stop' if value&128 else 'emit'
        second_actions[value]='stop' if value&128 else 'emit'
        auxiliary_actions[value]='skip' if value==0 else 'stop' if value&128 else 'emit'
    assert [v for v,a in first_actions.items() if a=='emit']==list(range(128))
    assert [v for v,a in first_actions.items() if a=='skip']==[255]
    assert [v for v,a in first_actions.items() if a=='stop']==list(range(128,255))
    assert [v for v,a in second_actions.items() if a=='stop']==list(range(128,256))
    assert [v for v,a in auxiliary_actions.items() if a=='emit']==list(range(1,128))
    # Расчёт чтений при любом содержимом десяти записей перед сохранным маркером.
    lists=[]
    for name,base,actions,read_sites in (
        ('StoredMapPointsA',0x990A,first_actions,first_sites),
        ('StoredMapPointsB',0x993D,second_actions,second_sites)):
        addresses=set();prefixes=[]
        for index in range(11):
            start=base+5*index;addresses.add(start)
            values=range(256) if index<10 else (0x80,)
            for value in values:
                action=actions[value]
                if action=='emit':
                    assert index<10;addresses.update(range(start+1,start+4))
            prefixes.append(start)
        assert len(addresses)==41
        lists.append(dict(name=name,read_sites=read_sites,first_byte_addresses=prefixes,
            read_address_superset=sorted(addresses),terminator_address=base+50,
            terminator_value=0x80,Variant_bytes_not_read=True))
    # Расчёт параллельного обхода, код 10 может адресовать уже сами коды вместо физического Key10.
    auxiliary_codes=set();auxiliary_keys=set()
    for index in range(12):
        auxiliary_codes.add(0x99A3+index)
        values=range(256) if index<11 else (0x81,)
        for value in values:
            if auxiliary_actions[value]=='emit':
                assert index<=10;auxiliary_keys.update(range(0x997B+4*index,0x997F+4*index))
    assert auxiliary_codes==set(range(0x99A3,0x99AF))
    assert auxiliary_keys==set(range(0x997B,0x99A7))
    # Проверка физической общей границы во всех сохранённых состояниях без исправления SAVE5.
    boundaries=[]
    for slot in (4,11,12,13,14,15,16,17):
        offset=(0x383B if slot==4 else 0x3BBD if slot==17 else 0)+0x173
        value=disk[entries[slot]['offset']+offset]
        assert value==(0 if slot==15 else 0x81)
        boundaries.append(dict(slot=slot,file_offset=offset,value=value,
            negative_boundary_present=bool(value&128)))
    cursor_addresses={base+offset for base in range(0x993D,0x996B,5) for offset in range(4)}
    assert len(cursor_addresses)==40
    return dict(original_instructions_checked=len(rows),read_sites=sites,
        cursor_read_sites=cursor_sites,cursor_read_address_superset=sorted(cursor_addresses),
        cursor_first_byte_only_FF_skips_remaining_fields=True,stored_lists=lists,
        auxiliary_read_sites=auxiliary_sites,auxiliary_code_address_superset=sorted(auxiliary_codes),
        auxiliary_key_address_superset=sorted(auxiliary_keys),auxiliary_Key10_overlaps_codes=[0x99A3,0x99A6],
        auxiliary_original_boundary_copies=boundaries,chain_entry_probe_address=0x993D,
        arbitrary_record_byte_values_checked=256,
        assumptions=['Cursor names one of ten record starts 993D..996A',
            'list end markers 993C and 996F remain 80, auxiliary boundary 99AE remains negative',
            'XorMapPointMarker preserves IX and restores stack, saved loop pointers survive each call',
            'marker drawing stack and children do not overwrite lists codes or cursor, no IRQ NMI reentry or external changes'],
        SAVE5_outside_terminator_assumptions=True,global_marker_preservation_proved=False,
        intended_meaning_of_Unknown_codes_proved=False,CPU_execution=False)


def inspect_system_name_lookahead(flow,functions,disk,entries):
    """Домен скалярной проверки после LDI при исходной таблице шестнадцати префиксов."""
    bodies={}
    specifications=[('Map','BuildSystemName',51,
        'af1764bd8ee81aec8ce05160e1e0a944d2a9ae65bb430959242511b03df4b8ab'),
        ('Station','SkipLfRecords',12,'4c5d7a8620f2b276db94cd07b68f26eeb1d3b43bb1f295e9312cb62bc86d9a19')]
    # Проверка исходных тел построителя и поиска LF, включая порядок LDI перед скалярным чтением.
    for region_name,name,count,digest in specifications:
        owner=next(row for row in functions if row['region']==region_name and row['name']==name)
        region=next(row for row in flow if row['name']==region_name)
        rows=sorted((row for row in region['instructions'] if row['slot']==owner['slot']
            and owner['offset']<=row['offset']<owner['end_offset']),key=lambda row:row['offset'])
        assert len(rows)==count and sha256('\n'.join(row['operation'] for row in rows).encode()).hexdigest()==digest
        cursor=owner['offset']
        for row in rows:
            raw=bytes.fromhex(row['hex']);position=entries[row['slot']]['offset']+row['offset']
            assert row['offset']==cursor and disk[position:position+len(raw)]==raw
            cursor+=len(raw)
        assert cursor==owner['end_offset'];bodies[name]=rows
    rows=bodies['BuildSystemName']
    assert [row['operation'] for row in rows[:10]]==['LD A,E','AND #0F','EXX','LD HL,#E721',
        'CALL #A390','LD DE,#630B','LDI','LD A,(HL)','CP #0A','JR NZ,#E6B8']
    start=entries[7]['offset']+0x2721;table=disk[start:start+0x58]
    prefixes=table.split(b'\x0A')
    assert len(prefixes)==18 and prefixes[0]==prefixes[-1]==b''
    assert min(map(len,prefixes[1:-1]))==2 and max(map(len,prefixes[1:-1]))==7
    cursor=1;profiles=[];scalar=set();copied=set();scanned=set()
    # Перечисление всех префиксов и минимального остатка CPIR для каждого входного C.
    for index,prefix in enumerate(prefixes[1:-1]):
        end=cursor+len(prefix)
        assert table[end]==10 and 10 not in prefix
        search_addresses=list(range(0xE721,0xE721+cursor))
        copy_addresses=list(range(0xE721+cursor,0xE721+end))
        next_addresses=list(range(0xE722+cursor,0xE722+end))
        assert len(next_addresses)==len(prefix) and next_addresses[-1]==0xE721+end
        remaining=[]
        for c in range(256):
            # Расчёт остатка общего счётчика после поиска всех предыдущих LF без его оборачивания.
            budget=0xFF00|c
            assert len(search_addresses)<budget
            remaining.append(budget-len(search_addresses))
        scalar.update(next_addresses);copied.update(copy_addresses);scanned.update(search_addresses)
        profiles.append(dict(index=index,prefix_start=0xE721+cursor,terminator=0xE721+end,
            prefix_length=len(prefix),scalar_read_addresses=next_addresses,
            LDI_read_addresses=copy_addresses,CPIR_read_addresses=search_addresses,
            CPIR_remaining_BC_interval=[min(remaining),max(remaining)]))
        cursor=end+1
    assert cursor==len(table) and len(scalar)==len(copied)==71
    assert (min(scalar),max(scalar))==(0xE723,0xE778)
    assert (min(copied),max(copied))==(0xE722,0xE777)
    assert scanned==set(range(0xE721,0xE775))
    return dict(original_instructions_checked=sum(len(rows) for rows in bodies.values()),
        scalar_read_sites=[0xE6BA],table_address_interval=[0xE721,0xE778],
        table_sha256=sha256(table).hexdigest(),prefix_profiles=profiles,
        prefix_and_input_C_combinations_checked=16*256,scalar_read_address_union=sorted(scalar),
        LDI_source_union=sorted(copied),CPIR_source_union=sorted(scanned),
        scalar_read_includes_terminator_but_excludes_first_letter=True,
        assumptions=['original nonempty prefixes and Separator=LF throughout SkipLfRecords',
            'KARTA mapped with fixed Station SkipLfRecords available, bootstrap completed',
            'buffer and temporary CPU stack disjoint from prefixes and code, no IRQ NMI reentry or external changes'],
        arbitrary_prefix_replacement_or_separator_proved=False,CPU_execution=False)


def inspect_seed_and_dispatch_reads(region,functions,disk,entries):
    """Три чтения корня и два чтения таблицы переходов, без вывода о корректности её целей."""
    bodies={};checked=0
    for name in ('SeededSqrt16','DispatchMapClipEdge'):
        owner=next(row for row in functions if row['region']=='Map' and row['name']==name)
        rows=sorted((row for row in region['instructions'] if row['slot']==owner['slot']
            and owner['offset']<=row['offset']<owner['end_offset']),key=lambda row:row['offset'])
        cursor=owner['offset']
        for row in rows:
            raw=bytes.fromhex(row['hex']);position=entries[row['slot']]['offset']+row['offset']
            assert row['offset']==cursor and disk[position:position+len(raw)]==raw
            cursor+=len(raw);checked+=1
        assert cursor==owner['end_offset'];bodies[name]=rows
    root=bodies['SeededSqrt16']
    small=next(row['address'] for row in root if row['operation']=='EX DE,HL')
    expected=['LD A,D','AND A',f'JR Z,#{small:04X}','LD L,A','LD H,#EB','LD A,(HL)',
        'INC H','LD C,A','CPL',"EX AF,AF'",'LD B,#FF','INC BC','SLA C','RL B',
        'DEC BC','LD A,(HL)','INC H','LD H,(HL)']
    assert [row['operation'] for row in root[:len(expected)]]==expected
    root_reads=[row for row in root if row['operation'] in ('LD A,(HL)','LD H,(HL)')]
    assert root_reads==[root[index] for index in (5,15,17)]
    dispatch=bodies['DispatchMapClipEdge']
    index=next(index for index,row in enumerate(dispatch) if row['operation']=='LD H,#DE')
    assert [row['operation'] for row in dispatch[index:index+5]]==[
        'LD H,#DE','LD E,(HL)','INC H','LD D,(HL)','EX DE,HL']
    dispatch_reads=[row for row in dispatch if row['operation'] in ('LD E,(HL)','LD D,(HL)')]
    assert dispatch_reads==[dispatch[index+1],dispatch[index+3]]
    root_addresses={page*256+high for page in (0xEB,0xEC,0xED) for high in range(1,256)}
    dispatch_addresses={page*256+offset for page in (0xDE,0xDF) for offset in range(256)}
    from MarkerSpriteTables import RESOURCES
    tails={base+16*phase+offset for _,base in RESOURCES for phase in range(8) for offset in (14,15)}
    assert len(root_addresses)==765 and len(dispatch_addresses)==512
    assert not (root_addresses|dispatch_addresses).intersection(tails)
    return dict(original_instructions_checked=checked,
        root_read_sites=[row['address'] for row in root_reads],
        dispatch_read_sites=[row['address'] for row in dispatch_reads],
        root_read_intervals=[[0xEB01,0xEBFF],[0xEC01,0xECFF],[0xED01,0xEDFF]],
        zero_high_input_has_no_scalar_indirect_table_reads=True,
        root_high_indices_checked=255,dispatch_byte_indices_checked=256,
        dispatch_read_interval=[0xDE00,0xDFFF],marker_tail_overlaps=[],
        address_bound_independent_of_table_values=True,dispatch_target_validity_proved=False,
        assumptions=['original Entry and instruction sequences',
            'no entry inside lookup prefixes with arbitrary HL',
            'no IRQ NMI or external register/code modification'],CPU_execution=False)


def inspect_marker_raster_reads(marker_rows,draw_code,scene_tables):
    """Табличные и экранные чтения маркера отдельно от четырнадцати байтов его ресурса."""
    from CheckRowHighlight import make_context
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import PC,D,E,SP
    ops=[row['operation'] for row in marker_rows]
    table_index=ops.index('LD H,#EE')
    assert ops[table_index:table_index+8]==[
        'LD H,#EE','LD D,(HL)','INC H','LD A,(HL)','INC H','LD L,E','ADD A,(HL)','LD E,A']
    table_reads=[marker_rows[table_index+index]['address'] for index in (1,3,6)]
    pixel_rows=[row['address'] for row in draw_code.values() if row['operation']=='LD A,(DE)']
    pixel_rows.sort();assert len(pixel_rows)==14
    starts=pixel_rows[::2]
    draw=['LD A,(DE)','XOR (HL)','LD (DE),A','INC HL','INC E','LD A,(DE)','XOR (HL)','LD (DE),A']
    expected=[]
    for target in starts[1:]:
        expected+=draw+['INC HL','DEC E','INC D','LD A,D','AND #07',f'JP NZ,#{target:04X}',
            'LD A,E','ADD A,#20','LD E,A',f'JR C,#{target:04X}','LD A,D','SUB #08','LD D,A']
    expected+=draw+['RET']
    assert [draw_code[pc]['operation'] for pc in sorted(draw_code)]==expected
    assert scene_tables['RowHigh_values']==list(range(0x40,0x80))
    def next_row(address):
        high=(address>>8)+1;low=address&255
        if not high&7:
            total=low+32;low=total&255
            if total<256:high-=8
        return (high<<8)|low
    def addresses(start):
        result=[]
        for line in range(7):
            result.extend((start,(start&0xFF00)|((start+1)&255)))
            if line<6:start=next_row(start)
        return result
    # Перечисление расширенного множества начал D/E, условия экранного отсечения для верхней границы не нужны.
    screen={address for high in range(0x40,0x80) for low in range(256)
            for address in addresses((high<<8)|low)}
    extra={page+offset for page in range(0x8000,0x8600,256) for offset in range(33)}
    assert screen==set(range(0x4000,0x8000))|extra and len(screen)==16582
    assert max(screen)<0xCDC3
    _,_,banks=make_context();memory=bytearray(65536)
    for bank,address in ((5,0x4000),(2,0x8000),(1,0xC000)):
        memory[address:address+0x4000]=bytes(banks[bank])
    # Подготовка неэкранных таблиц настоящим построителем, затем исходный нулевой размер проходит байтовые проверки.
    memory[0x7000:0x7002]=bytes((0xFF,0x3F))
    Simulator(memory,{'PC':0xC49B,'SP':0x7000,'DE':0xEFF0}).run(stop=0x3FFF)
    memory[0x6300:0x6306]=bytes(6)
    initial_tables=bytes(memory[0x8200:0x8500])
    predicted=addresses((memory[0xEEF8]<<8)|((memory[0xEFF8]+memory[0xF0F7])&255))
    expected_memory=bytearray(memory)
    expected_memory[0x6FFA:0x7000]=bytes((0,0,0xFB,0,0xC3,0xCD))
    sprite=0xCDC3+16*7
    for offset,address in enumerate(predicted):expected_memory[address]^=memory[sprite+offset]
    cpu=Simulator(memory,{'PC':0xC231,'SP':0x7000,'HL':0xCDC3,'DE':0,'BC':0xFBFA})
    observed=[]
    for steps in range(1000):
        if cpu.registers[PC]==0x3FFF:break
        if cpu.registers[PC] in pixel_rows:observed.append(cpu.registers[D]*256+cpu.registers[E])
        cpu.run()
    else:raise AssertionError('Zero-size marker profile did not return')
    assert observed==predicted and memory==expected_memory and cpu.registers[SP]==0x7002
    changes=[dict(address=0x8200+index,before=before,after=after)
        for index,(before,after) in enumerate(zip(initial_tables,memory[0x8200:0x8500])) if before!=after]
    assert [(row['address'],row['before'],row['after']) for row in changes]==[
        (0x821D,0x45,0x44),(0x821E,0x46,0xCA),(0x841E,0x03,0x23)]
    return dict(read_sites=table_reads+pixel_rows,table_read_sites=table_reads,pixel_read_sites=pixel_rows,
        table_read_interval=[0xEE00,0xF0FF],initial_DE_superset_values=64*256,
        screen_cell_superset=len(screen),screen_read_superset_intervals=[[0x4000,0x7FFF]]+
            [[page,page+32] for page in range(0x8000,0x8600,256)],marker_tail_overlaps=[],
        zero_size_CPU_profile=dict(builder_DE=0xEFF0,OriginLow=0,OriginHigh=0,Width=0,Height=0,
            marker_FirstWord=0,marker_SecondWord=0xFBFA,resource=0xCDC3,pixel_reads=observed,
            changed_station_tables=changes,CPU_steps=steps,all_RAM_compared=True,stack=0x7000),
        assumptions=['original marker prefix suffix and preserved Map RowHigh values 40..7F',
            'no external entry inside the raster suffix with arbitrary D/E',
            'resource and active ordinary stack do not overlap raster writes',
            'no IRQ NMI code corruption or external register changes'],
        native_game_reachability_of_zero_size_profile_proved=False,
        CPU_execution=True,assembly_executed=False,native_execution=False)


def inspect_scene_sector_reads(region,functions,disk,entries):
    """Четыре секторных блока сцены и входные таблицы их подготовителя."""
    from CheckRowHighlight import make_context
    from CheckMapScreenTables import reference
    def body(name):
        owner=next(row for row in functions if row['region']=='Map' and row['name']==name)
        rows=sorted((row for row in region['instructions'] if row['slot']==owner['slot']
            and owner['offset']<=row['offset']<owner['end_offset']),key=lambda row:row['offset'])
        cursor=owner['offset']
        for row in rows:
            raw=bytes.fromhex(row['hex']);position=entries[row['slot']]['offset']+row['offset']
            assert row['offset']==cursor and disk[position:position+len(raw)]==raw
            cursor+=len(raw)
        assert cursor==owner['end_offset']
        return rows
    scene=body('DrawMapScene');builder=body('BuildMapScreenTables')
    prefix=['LD A,E','ADD A,#08','LD E,A','LD A,D','ADD A,#10','LD L,A',
        'LD H,#82','LD D,(HL)','INC H','LD A,(HL)','INC H','LD L,E','OR (HL)',
        'LD E,A','AND #1F',"EX AF,AF'",'LD A,E','AND #E0','LD E,A','LD HL,#EE00']
    assert [row['operation'] for row in builder[:len(prefix)]]==prefix
    builder_reads=[row for row in builder if row['operation'] in ('LD D,(HL)','LD A,(HL)','OR (HL)')]
    assert len(builder_reads)==3 and all(row in builder[:len(prefix)] for row in builder_reads)
    expected=['LD L,A','LD H,#EE','LD D,(HL)','INC H','LD A,(HL)','INC H',
        'LD L,B','ADD A,(HL)','LD E,A','INC H','LD A,(DE)','XOR (HL)','LD (DE),A','EXX']
    blocks=[scene[index-1:index+13] for index,row in enumerate(scene) if row['operation']=='LD H,#EE']
    assert len(blocks)==4 and all([row['operation'] for row in block]==expected for block in blocks)
    scene_reads=[row for block in blocks for row in block if row['operation'] in (
        'LD D,(HL)','LD A,(HL)','ADD A,(HL)','LD A,(DE)','XOR (HL)')]
    assert len(scene_reads)==20
    _,_,banks=make_context();memory=bytearray(65536)
    memory[0x8000:0xC000]=bytes(banks[2])
    # Сверка формул станционных страниц, после AND E0 стартовая строка не зависит от горизонтальной координаты.
    assert all(memory[0x8200+y]==(0x40|((y&0xC0)>>3)|(y&7))
        and memory[0x8300+y]==((y&0x38)<<2) for y in range(256))
    assert all(memory[0x8400+x]==x>>3 for x in range(256))
    assert all((memory[0x8300+y]|memory[0x8400+x])&0xE0==memory[0x8300+y]
        for y in range(256) for x in range(256))
    high_values=set()
    # Расчёт всех 256 исходных Y по проверенному договору построителя, без ограничения геометрии окна.
    for y in range(256):
        tables,_,_=reference(memory,0,y)
        high_values.update(tables[:256])
    assert high_values==set(range(0x40,0x80))
    from MarkerSpriteTables import RESOURCES
    tails={base+16*phase+offset for _,base in RESOURCES for phase in range(8) for offset in (14,15)}
    address_superset=set(range(0x4000,0x8000))|set(range(0x8200,0x8500))|set(range(0xEE00,0xF200))
    assert not address_superset.intersection(tails)
    return dict(original_scene_instructions_checked=len(scene),original_builder_instructions_checked=len(builder),
        read_sites=[row['address'] for row in scene_reads+builder_reads],scene_read_sites=20,builder_read_sites=3,
        sector_blocks=[[row['address'] for row in block] for block in blocks],
        builder_input_read_interval=[0x8200,0x84FF],scene_table_read_interval=[0xEE00,0xF1FF],
        RowHigh_values=sorted(high_values),row_start_independent_of_all_horizontal_inputs=True,
        initial_Y_values_checked=256,raster_address_superset=[0x4000,0x7FFF],
        raster_superset_does_not_imply_all_addresses_are_reached=True,marker_tail_overlaps=[],
        reference_source_sha256=sha256((Path(__file__).parent/'CheckMapScreenTables.py').read_bytes()).hexdigest(),
        station_initializer_source_sha256=sha256((Path(__file__).parent/'CheckRowHighlight.py').read_bytes()).hexdigest(),
        assumptions=['original station table formulas and BuildMapScreenTables reference contract',
            'scene uses the resulting four pages without intervening corruption',
            'original sector block sequence and regular entries before the table loads',
            'no IRQ NMI external register changes or code/table corruption'],
        saved_lists_cursor_reads_and_global_marker_tail_unused_proved=False,
        station_initializer_executed_in_fixture=True,scene_and_builder_CPU_execution=False)


def inspect_variant_phase_reads(region,functions,disk,entries):
    """Раздельные домены координат, таблиц, фазовых спрайтов и экранных чтений."""
    from CheckRowHighlight import make_context
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import PC,H,L,SP
    from AnimatedVariantTables import SPRITES
    owner=next(row for row in functions if row['region']=='Map' and row['name']=='XorVariantPhase')
    rows=sorted((row for row in region['instructions'] if row['slot']==owner['slot']
        and owner['offset']<=row['offset']<owner['end_offset']),key=lambda row:row['offset'])
    prefix=['INC HL','ADD A,C','LD E,A','LD A,(HL)','INC HL',"EX AF,AF'",'DEC A','RET M',
        "EX AF,AF'",'ADD A,B','LD D,A','PUSH HL','LD L,D','LD H,#82','LD D,(HL)',
        'INC H','LD A,(HL)','INC H','LD L,E','OR (HL)','LD E,A','LD A,L','AND #07',
        'ADD A,A','LD L,A','ADD A,A','ADD A,L','LD HL,#0000','ADD A,L','LD L,A',
        'LD A,H','ADC A,#00','LD H,A','EX DE,HL']
    draw=['LD A,(DE)','XOR (HL)','LD (HL),A','INC L','INC DE','LD A,(DE)','XOR (HL)','LD (HL),A']
    def advance(target):
        return ['DEC L','INC DE','INC H','LD A,H','AND #07',f'JP NZ,#{target:04X}',
            'LD A,L','ADD A,#20','LD L,A',f'JR C,#{target:04X}','LD A,H','SUB #08','LD H,A']
    assert [row['operation'] for row in rows]==prefix+draw+advance(0xC869)+draw+advance(0xC884)+draw+['POP HL','XOR A','RET']
    cursor=owner['offset']
    for row in rows:
        raw=bytes.fromhex(row['hex']);position=entries[row['slot']]['offset']+row['offset']
        assert row['offset']==cursor and disk[position:position+len(raw)]==raw
        cursor+=len(raw)
    assert cursor==owner['end_offset']
    _,source,banks=make_context()
    assert source==disk[entries[7]['offset']:entries[7]['offset']+len(source)]
    baseline=bytearray(65536)
    for bank,address in ((5,0x4000),(2,0x8000),(1,0xC000)):
        baseline[address:address+0x4000]=bytes(banks[bank])
    # Сверка всех трёх станционных адресных страниц, подготовленных исходным инициализатором в стенде.
    assert all(baseline[0x8200+y]==(0x40|((y&0xC0)>>3)|(y&7))
        and baseline[0x8300+y]==((y&0x38)<<2) for y in range(256))
    assert all(baseline[0x8400+x]==x>>3 for x in range(256))
    def next_row(hl):
        h=((hl>>8)+1)&255;l=hl&255
        if not h&7:
            total=l+32;l=total&255
            if total<256:h=(h-8)&255
        return (h<<8)|l
    def screen_addresses(x,y):
        hl=(baseline[0x8200+y]<<8)|(baseline[0x8300+y]|baseline[0x8400+x]);result=[]
        for line in range(3):
            result.extend((hl,(hl&0xFF00)|((hl+1)&255)))
            if line<2:hl=next_row(hl)
        return result
    # Расчёт полной адресной области для байтовых X,Y без предположения об отсечении.
    screen={address for y in range(256) for x in range(256) for address in screen_addresses(x,y)}
    expected_screen=set(range(0x4000,0x6000))|set(range(0x6000,0x6021))|set(range(0x6100,0x6121))
    assert screen==expected_screen and len(screen)==8258
    assert tuple(base for _,base in SPRITES)==(0xCD03,0xCD33,0xCD63,0xCD93)
    sprite={base+6*phase+offset for _,base in SPRITES for phase in range(8) for offset in range(6)}
    assert sprite==set(range(0xCD03,0xCDC3))
    assert max(screen|sprite|set(range(0xCA45,0xCD04))|set(range(0x8200,0x8500)))<0xCDC3
    screen_sites=[row['address'] for row in rows if row['operation']=='XOR (HL)']
    assert len(screen_sites)==6
    profiles=[]
    # Исполнение трёх пограничных вызовов с исходной парой пути и полным сравнением RAM.
    for x,y in ((0,189),(255,191),(255,255)):
        memory=bytearray(baseline);point=0xCC52;dx,dy=memory[point:point+2]
        memory[0xC845:0xC847]=(0xCD03).to_bytes(2,'little')
        memory[0x7FFE:0x8000]=bytes((0xFF,0x3F))
        expected=bytearray(memory);expected[0x7FFC:0x7FFE]=(point+2).to_bytes(2,'little')
        addresses=screen_addresses(x,y)
        for offset,address in enumerate(addresses):expected[address]^=memory[0xCD03+6*(x&7)+offset]
        cpu=Simulator(memory,{'PC':0xC827,'SP':0x7FFE,'HL':point,
            'BC':(((y-dy)&255)<<8)|((x-dx)&255),'AF':dx<<8,'^AF':0x0100})
        observed=[]
        for steps in range(500):
            if cpu.registers[PC]==0x3FFF:break
            if cpu.registers[PC] in screen_sites:observed.append(cpu.registers[H]*256+cpu.registers[L])
            cpu.run()
        else:raise AssertionError('XorVariantPhase did not return')
        assert memory==expected and observed==addresses and cpu.registers[SP]==0x8000
        assert cpu.registers[H]*256+cpu.registers[L]==point+2
        profiles.append(dict(X=x,Y=y,screen_reads=observed,CPU_steps=steps,all_RAM_compared=True))
    wrapper_sites=[]
    for index in range(6):
        wrapper=next(row for row in functions if row['region']=='Map' and row['name']=='AnimateVariant'+str(index))
        reads=[row['address'] for row in region['instructions'] if row['slot']==wrapper['slot']
            and wrapper['offset']<=row['offset']<wrapper['end_offset'] and row['operation']=='LD A,(HL)']
        assert len(reads)==1;wrapper_sites.extend(reads)
    own_reads=[row['address'] for row in rows if row['operation'] in (
        'LD A,(HL)','LD D,(HL)','OR (HL)','LD A,(DE)','XOR (HL)')]
    assert len(own_reads)==16
    return dict(original_instructions_checked=len(rows),read_sites=own_reads+wrapper_sites,
        own_read_sites=16,wrapper_coordinate_read_sites=wrapper_sites,
        coordinate_bound_from_original_cursor_contract=[0xCA45,0xCD03],table_read_interval=[0x8200,0x84FF],
        sprite_read_interval=[0xCD03,0xCDC2],sprite_cells=len(sprite),
        screen_read_intervals=[[0x4000,0x5FFF],[0x6000,0x6020],[0x6100,0x6120]],screen_cells=len(screen),
        marker_tail_overlaps=[],
        byte_coordinate_pairs_checked=65536,CPU_profiles=profiles,
        helper_source_sha256=sha256((Path(__file__).parent/'CheckRowHighlight.py').read_bytes()).hexdigest(),
        assumptions=['original wrapper cursor domains and XorVariantPhase instruction sequence',
            'SpriteSource is one of the four original three-row sprite bases',
            'station address tables retain the checked initialized formulas',
            'ordinary stack frames and raster writes do not corrupt active code paths or resource operands',
            'no IRQ NMI or external writes'],
        native_game_reachability_of_outside_bitmap_profiles_proved=False,
        CPU_execution=True,assembly_executed=False,native_execution=False)


def inspect_selection_band_reads(region,functions,disk,entries):
    """Экранный домен всех 33 чтений полосы при исходном рабочем диапазоне."""
    owner=next(row for row in functions if row['region']=='Map' and row['name']=='XorSelectionBand')
    rows=sorted((row for row in region['instructions'] if row['slot']==owner['slot']
        and owner['offset']<=row['offset']<owner['end_offset']),key=lambda row:row['offset'])
    prefix=['LD A,#1F','SUB B','ADD A,A','ADD A,A','LD (#C91D),A','LD B,#08',
        'LD C,L','RRC E','JR C,#C91C','LD A,#1F','XOR (HL)','LD (HL),A','INC L','JR #C91E']
    middle=['LD A,(HL)','CPL','LD (HL),A','INC L']*31
    suffix=['RRC E','JR C,#C9A2','LD A,#F8','XOR (HL)','LD (HL),A',
        'LD L,C','INC H','LD A,H','AND #07','JP NZ,#C9B4','LD A,L','ADD A,#20',
        'LD L,A','JR C,#C9B4','LD A,H','SUB #08','LD H,A','DEC B','JP NZ,#C912','RET']
    assert [row['operation'] for row in rows]==prefix+middle+suffix
    cursor=owner['offset']
    for row in rows:
        raw=bytes.fromhex(row['hex']);position=entries[row['slot']]['offset']+row['offset']
        assert row['offset']==cursor and disk[position:position+len(raw)]==raw
        cursor+=len(raw)
    assert cursor==owner['end_offset']
    modified=json.loads((ROOT/'Tools/Disasm/Reports/ModifiedCode.json').read_bytes())
    writes=[row for row in modified if row.get('target_region')=='Map'
        and row['target']<0xC9B9 and row['target']+row['size']>0xC908]
    assert len(writes)==1 and (writes[0]['writer'],writes[0]['target'],writes[0]['size'])==(0xC90D,0xC91D,1)
    # Проверка всех рабочих ширин, изменённый JR попадает только на границы четырёхбайтовых участков.
    for width in range(32):
        target=0xC91E+4*(31-width)
        assert target<=0xC99A and (0xC99A-target)//4==width
    def bitmap(y,x):return 0x4000|((y&0xC0)<<5)|((y&7)<<8)|((y&0x38)<<2)|x
    addresses=set();states=0
    # Расчёт восьми начал строки, любое сочетание ширины и краёв покрывается смещениями 0..32 внутри страницы.
    for y in range(185):
        for x in range(32):
            hl=bitmap(y,x)
            for line in range(8):
                assert hl==bitmap(y+line,x)
                addresses.update((hl&0xFF00)|((hl+offset)&255) for offset in range(33))
                states+=1
                h=((hl>>8)+1)&255;l=hl&255
                if not h&7:
                    total=l+32;l=total&255
                    if total<256:h=(h-8)&255
                hl=(h<<8)|l
            assert hl==bitmap(y+8,x)
    assert addresses==set(range(0x4000,0x5800)) and states==47360
    reads=[row['address'] for row in rows if row['operation'] in ('XOR (HL)','LD A,(HL)')]
    assert len(reads)==33
    return dict(original_instructions_checked=len(rows),read_sites=reads,registered_WidthSkip_writer=writes[0],
        initial_Y_interval=[0,184],initial_byte_X_interval=[0,31],width_values_checked=32,
        initial_screen_addresses_checked=185*32,abstract_row_states=states,
        overapproximate_low_byte_offsets=list(range(33)),read_address_interval=[0x4000,0x57FF],
        bitmap_cells=len(addresses),horizontal_low_byte_wrap_included=True,
        all_edge_masks_covered_by_address_overapproximation=True,
        final_HL_can_reach_attributes_but_is_not_dereferenced=True,
        assumptions=['original Entry with B=0..31 and valid initial bitmap coordinate Y=0..184 X=0..31',
            'only original WidthSkip update and unchanged opcode sequence',
            'CPU stack disjoint from bitmap and code, no IRQ NMI or reentry'],
        arbitrary_entry_or_invalid_width_proved=False,CPU_execution=False)


def inspect_line_read_domains(region,functions,disk,entries):
    """Адреса масок, таблиц и растровых чтений линии при экранном договоре."""
    owner=next(row for row in functions if row['region']=='Map' and row['name']=='RasterizeMapLine')
    rows=sorted((row for row in region['instructions'] if row['slot']==owner['slot']
        and owner['offset']<=row['offset']<owner['end_offset']),key=lambda row:row['offset'])
    operations=[row['operation'] for row in rows]
    # Проверка полной последовательности, доказательство ниже относится именно к четырём исходным ядрам.
    assert len(rows)==197 and sha256('\n'.join(operations).encode()).hexdigest()==(
        'eaaed6a5b750cc9b66eecb7d511234631c6bc728f75092371997c339ab69ded9')
    cursor=owner['offset']
    for row in rows:
        raw=bytes.fromhex(row['hex']);position=entries[row['slot']]['offset']+row['offset']
        assert row['offset']==cursor and disk[position:position+len(raw)]==raw
        cursor+=len(raw)
    assert cursor==owner['end_offset']
    code={row['address']:row['operation'] for row in rows}
    reads=[row['address'] for row in rows if re.search(r'\((HL|DE|BC)\)',row['operation'])
        and not row['operation'].startswith(('LD (','JP '))]
    assert reads==[0xD30D,0xD313,0xD315,0xD318,0xD337,0xD348,0xD360,
        0xD376,0xD3B3,0xD3C4,0xD3DC,0xD3F2]
    modified=json.loads((ROOT/'Tools/Disasm/Reports/ModifiedCode.json').read_bytes())
    writes=[row for row in modified if row.get('target_region')=='Map'
        and row['target']<0xD418 and row['target']+row['size']>0xD2EE]
    expected={(0xD21F,0xD306),(0xD32E,0xD338),(0xD334,0xD33B),
        (0xD36D,0xD377),(0xD373,0xD391),(0xD3AA,0xD3B4),
        (0xD3B0,0xD3B7),(0xD3E9,0xD3F3),(0xD3EF,0xD40D)}
    assert {(row['writer'],row['target']) for row in writes}==expected
    assert len(writes)==9 and all(row['size']==1 for row in writes)
    assert all(code[pc]=='NOP' for pc in (0xD338,0xD377,0xD3B4,0xD3F3))
    # Проверка физических масок, инверсия меняет условие переноса, но не адресуемую память.
    start=entries[owner['slot']]['offset']+0x1420
    assert disk[start:start+16]==bytes([0x80>>i for i in range(8)]+[255^(0x80>>i) for i in range(8)])
    def bitmap(x,y):return 0x4000|((y&0xC0)<<5)|((y&7)<<8)|((y&0x38)<<2)|(x>>3)
    row_states=column_states=0;cells=set()
    # Проверка каждого допустимого шага строки и колонки без предположения о конкретном наклоне.
    for y in range(192):
        for x in range(256):
            hl=bitmap(x,y);cells.add(hl)
            if y<191:
                h=(hl>>8)+1;l=hl&255
                if not h&7:
                    total=l+32;l=total&255
                    if total<256:h-=8
                assert (h<<8)|l==bitmap(x,y+1)
                row_states+=1
            for direction in (-1,1):
                if not 0<=x+direction<256:continue
                for inverse in (False,True):
                    mask=0x80>>(x&7)
                    if inverse:mask^=255
                    carry=bool(mask&(0x80 if direction<0 else 1))
                    rotated=(((mask<<1)|(mask>>7)) if direction<0 else ((mask>>1)|(mask<<7)))&255
                    crossing=not carry if inverse else carry
                    next_hl=(hl&0xFF00)|(((hl&255)+(direction if crossing else 0))&255)
                    expected_mask=0x80>>((x+direction)&7)
                    if inverse:expected_mask^=255
                    assert rotated==expected_mask and next_hl==bitmap(x+direction,y)
                    column_states+=1
    assert cells==set(range(0x4000,0x5800))
    return dict(original_instructions_checked=len(rows),read_sites=reads,
        mask_read_site=0xD30D,mask_address_interval=[0xD420,0xD42F],
        table_read_sites=[0xD313,0xD315,0xD318],table_address_interval=[0xEE00,0xF0FF],
        raster_read_sites=reads[4:],raster_address_interval=[0x4000,0x57FF],
        bitmap_cells=len(cells),row_transition_states=row_states,column_transition_states=column_states,
        registered_code_writes=writes,pixel_opcodes=[0xA1,0xB1,0xA9],pixel_opcodes_have_no_memory_operand=True,
        horizontal_kernels_may_read_excluded_endpoint=True,
        assumptions=['original Entry and original control flow except registered mode patches',
            'MaskOffset=20 for Set/Xor or 28 for Clear and matching Mode bytes',
            'tables map both endpoints and intermediate points into valid bitmap coordinates',
            'tables code masks and stack disjoint from raster, no IRQ NMI reentry or external corruption'],
        global_caller_input_invariant_proved=False,all_endpoint_pairs_exhausted=False,CPU_execution=False)


def inspect_arc_read_domains(region,functions,disk,entries):
    """Растровый набор на всех чтениях дуги и локальный договор строковых помощников."""
    specifications={
        'RasterizeArcEdges':(398,'3ee8536c98f75b723eab05bd9b4bf42740ca6208e0a8309899e7ab90b06f0e8a'),
        'PreviousRasterRow':(30,'ff5438a26a2903df5c4ef4f20148650dcd17cc5ddc8a5e7c8cd628a59e2c3c21'),
        'NextRasterRow':(29,'6100c94f5c0c3076a705498cda3b4d97ce3d2990102a11706bd5bd88dab0f348')}
    bodies={}
    # Проверка полных тел ядра и двух помощников по зарегистрированным инструкциям и физическим байтам.
    for name,(count,digest) in specifications.items():
        owner=next(row for row in functions if row['region']=='Map' and row['name']==name)
        rows=sorted((row for row in region['instructions'] if row['slot']==owner['slot']
            and owner['offset']<=row['offset']<owner['end_offset']),key=lambda row:row['offset'])
        assert len(rows)==count and sha256('\n'.join(row['operation'] for row in rows).encode()).hexdigest()==digest
        cursor=owner['offset']
        for row in rows:
            raw=bytes.fromhex(row['hex']);position=entries[row['slot']]['offset']+row['offset']
            assert row['offset']==cursor and disk[position:position+len(raw)]==raw
            cursor+=len(raw)
        assert cursor==owner['end_offset'];bodies[name]=rows
    code={row['address']:row for row in bodies['RasterizeArcEdges']}
    modified=json.loads((ROOT/'Tools/Disasm/Reports/ModifiedCode.json').read_bytes())
    body_positions={row['address']+offset for rows in bodies.values() for row in rows
        for offset in range(len(bytes.fromhex(row['hex'])))}
    writes=[row for row in modified if row.get('target_region')=='Map'
        and any(row['target']+offset in body_positions for offset in range(row['size']))]
    assert len(writes)==4 and all(row['size']==1 for row in writes)
    assert {(row['writer'],row['target']) for row in writes}=={
        (0xDFCC,0xE426),(0xDFCF,0xE438),(0xDFD2,0xE44F),(0xDFD5,0xE460)}
    reads=[pc for pc,row in code.items() if row['operation'] in ('LD A,(HL)','XOR (HL)')]
    assert len(reads)==16
    # Обход обеих ветвей условий, теги отличают растровый набор от счётчиков и временной разности границ.
    roots=[(0xE2AB,0),(0xE357,0),(0xE46C,0),(0xE41A,0),(0xE430,0),(0xE445,1)]
    pending=[(pc,parity,False,()) for pc,parity in roots];visited=set();read_states=set();calls=set()
    while pending:
        state=pending.pop()
        if state in visited:continue
        visited.add(state);pc,parity,dirty,saved=state
        row=code[pc];op=row['operation'];following=pc+len(bytes.fromhex(row['hex']))
        if pc in reads:
            assert parity==0 and not dirty,(pc,state)
            read_states.add(pc)
        if op=='EXX':parity^=1
        elif op=='PUSH HL':
            assert parity==0;saved=saved+(dirty,)
        elif op=='POP HL':
            assert parity==0 and saved;dirty=saved[-1];saved=saved[:-1]
        elif op=='SBC HL,DE':
            assert parity==0;dirty=True
        elif op.startswith('ADD HL,'):
            assert parity==1
        elif op.startswith('CALL '):
            assert op in ('CALL #E57E','CALL #E5AC') and parity==0 and not dirty and not saved
            calls.add(pc)
            # Продолжающаяся ветвь помощника сохраняет растровый набор, нелокальный выход не возвращается сюда.
        elif op.startswith(('LD H,','INC H','DEC H')):
            raise AssertionError(('Неучтённое изменение старшего адреса',pc,op))
        if op=='RET':
            assert not saved;continue
        target=re.fullmatch(r'(JR|JP) (?:(NZ|Z|NC|C|M|P|PE|PO),)?#([0-9A-F]{4})',op)
        if target:
            pending.append((int(target[3],16),parity,dirty,saved))
            if target[2] is None:continue
        pending.append((following,parity,dirty,saved))
    assert read_states==set(reads) and len(calls)==12 and {state[0] for state in visited}==set(code)
    def bitmap(y,column):return 0x4000|((y&0xC0)<<5)|((y&7)<<8)|((y&0x38)<<2)|column
    transitions=0;upper_aborts=lower_aborts=0
    # Расчёт всех строковых шагов при любых двух колонках одной экранной строки.
    for y in range(192):
        for left in range(32):
            for right in range(32):
                hl=bitmap(y,right);e=bitmap(y,left)&255
                # Вверх строка UpperRow проверяется до шага, при Y=0 продолжения быть не должно.
                if y==0:upper_aborts+=1
                else:
                    h=(hl>>8)-1;l=hl&255;new_e=e
                    if not (hl>>8)&7:
                        l=(l-32)&255;new_e=(e-32)&255
                        if e>=32:h+=8
                    assert (h<<8)|l==bitmap(y-1,right) and new_e==bitmap(y-1,left)&255
                    transitions+=1
                # Вниз сначала строится следующая строка, совпадение с LowerRow отменяет возврат в ядро.
                h=(hl>>8)+1;l=hl&255;new_e=e
                if not h&7:
                    new_e=(e+32)&255;total=l+32;l=total&255
                    if total<256:h-=8
                assert (h<<8)|l==bitmap(y+1,right) and new_e==bitmap(y+1,left)&255
                if y==191:lower_aborts+=1
                else:transitions+=1
    assert transitions==391168 and upper_aborts==lower_aborts==1024
    return dict(original_instructions_checked=sum(len(rows) for rows in bodies.values()),
        kernel_instructions_checked=len(code),read_sites=reads,root_entries_and_raster_parities=roots,
        abstract_control_states=len(visited),all_branch_outcomes_followed=True,
        registered_closing_mode_writes=writes,
        all_reads_use_raster_not_recurrence_or_boundary_difference=True,row_helper_call_sites=sorted(calls),
        helper_return_contract_is_conditional=True,row_transitions_checked=transitions,
        upper_boundary_abort_states=upper_aborts,lower_boundary_abort_states=lower_aborts,
        raster_read_interval_under_contract=[0x4000,0x57FF],
        assumptions=['documented raster set at each root including alternate set at CloseBothTails',
            'all returning row-helper calls receive columns of one valid screen row inside valid UpperRow/LowerRow bounds',
            'column changes retain the valid row context until the next helper call or exit',
            'only documented closing-mask patches, intact code and nonoverlapping stack, no IRQ NMI or reentry'],
        global_geometric_input_invariant_proved=False,full_arc_execution_proved=False,CPU_execution=False)


def inspect_clip_flag_reads(region,functions,disk,entries):
    """Двадцать неизменяемых блоков LD HL,SeenFlags / BIT / SET."""
    reports=ROOT/'Tools/Disasm/Reports'
    owner=next(row for row in functions if row['region']=='Map' and row['name']=='MapClipCases')
    rows=sorted((row for row in region['instructions'] if row['slot']==owner['slot']
        and owner['offset']<=row['offset']<owner['end_offset']),key=lambda row:row['offset'])
    cursor=owner['offset']
    for row in rows:
        raw=bytes.fromhex(row['hex']);position=entries[row['slot']]['offset']+row['offset']
        assert row['offset']==cursor and disk[position:position+len(raw)]==raw
        cursor+=len(raw)
    assert cursor==owner['end_offset']
    blocks=[];read_sites=set()
    for index,row in enumerate(rows):
        if row['operation']!='LD HL,#DE39':continue
        block=[row];following=index+1
        while True:
            item=rows[following];block.append(item);following+=1
            if item['operation'].startswith('SET '):break
            assert len(block)<=4
        assert len(block) in (3,4)
        bit=re.fullmatch(r'BIT ([0-3]),\(HL\)',block[1]['operation'])
        assert bit and block[-1]['operation']==f'SET {bit[1]},(HL)'
        if len(block)==4:assert re.fullmatch(r'JP NZ,#[0-9A-F]{4}',block[2]['operation'])
        interior={item['address'] for item in block[1:]}
        # Проверка всех прямых рёбер фазы, загрузку HL нельзя обойти переходом к BIT либо SET.
        for instruction in region['instructions']:
            target=re.fullmatch(r'(?:CALL|JP|JR|DJNZ) (?:(?:[A-Z]+),)?#([0-9A-F]{4})',instruction['operation'])
            assert not target or int(target[1],16) not in interior
        sites=[block[1]['address'],block[-1]['address']]
        assert not read_sites.intersection(sites);read_sites.update(sites)
        blocks.append(dict(load=row['address'],bit=int(bit[1]),read_sites=sites,
            conditional_external_jump=(block[2] if len(block)==4 else None)))
    all_reads={row['address'] for row in rows if '(HL)' in row['operation']}
    assert len(blocks)==20 and read_sites==all_reads and len(read_sites)==40
    modified_bytes=(reports/'ModifiedCode.json').read_bytes()
    first=rows[0]['address'];last=rows[-1]['address']+len(bytes.fromhex(rows[-1]['hex']))
    writers=[row for row in json.loads(modified_bytes) if row.get('target_region')=='Map'
        and row['target']<last and row['target']+row['size']>first]
    assert writers==[]
    return dict(original_instructions_checked=len(rows),blocks=blocks,read_sites=sorted(read_sites),
        read_address=0xDE39,registered_code_writes=[],modified_code_sha256=sha256(modified_bytes).hexdigest(),
        no_registered_direct_edge_bypasses_HL_load=True,
        assumptions=['original blocks and normal Case entries before their HL loads',
            'no indirect entry inside a BIT/SET block with arbitrary HL',
            'no IRQ NMI or external register or code modification'],
        global_marker_tail_unused_proved=False,CPU_execution=False)


def inspect_scalar_read_frontier(region,functions,disk,entries,table_helpers,draw_code,clip_flags,band_reads,variant_reads,scene_reads,marker_reads,lookup_reads,stored_reads,window_reads,chain_reads,selection_reads,line_reads,arc_reads,name_reads,scene_list_reads):
    """Полный учёт одной категории обращений, классификации остаются условными."""
    reports=ROOT/'Tools/Disasm/Reports'
    flow_hash=sha256((reports/'ControlFlow.json').read_bytes()).hexdigest()
    modified_hash=sha256((reports/'ModifiedCode.json').read_bytes()).hexdigest()
    dependencies={}
    for name,filename,script in (
        ('visible','NearestVisiblePointEmptyRomVerification.json','CheckNearestVisiblePoint.py'),
        ('variant','NearestMapVariantVerification.json','CheckNearestMapVariant.py')):
        raw=(reports/filename).read_bytes();report=json.loads(raw)
        assert report['passed'] and report['source_script_sha256']==sha256((Path(__file__).parent/script).read_bytes()).hexdigest()
        proof=report['selection_history_domain'] if name=='visible' else report['original_cursor_domains']
        assert proof['modified_code_sha256']==modified_hash and proof['marker_tail_overlaps']==[]
        assert (report.get('control_flow_sha256') or proof['control_flow_sha256'])==flow_hash
        dependencies[name]=dict(report='Tools/Disasm/Reports/'+filename,report_sha256=sha256(raw).hexdigest(),
            source_script_sha256=report['source_script_sha256'],assumptions=proof['assumptions'])
    classified={}
    def assign(pc,group,documentation):
        assert pc not in classified
        classified[pc]=dict(group=group,documentation_from_project_root=documentation,
            scope='conditional_on_the_documented_inputs_code_and_writer_contracts',
            global_runtime_pointer_invariant_proved=False)
    for helper in table_helpers['helpers']:
        for row in helper['table_read_sites']:
            assign(row['address'],'fixed_table_helper',
                'Docs/MapMarkerSprites.md#табличные-чтения-пяти-растровых-помощников')
    resource_reads=[pc for pc,row in draw_code.items() if row['operation']=='XOR (HL)']
    assert len(resource_reads)==14
    for pc in resource_reads:
        assign(pc,'seven_row_marker_resource',
            'Docs/MapMarkerSprites.md#статический-домен-чтения-фазы')
    for pc in clip_flags['read_sites']:
        assign(pc,'clip_corner_flag_byte','Docs/ClipCases.md#адрес-косвенных-чтений-отметок-углов')
    for pc in band_reads['read_sites']:
        assign(pc,'selection_band_bitmap','Docs/SelectionBand.md#адресная-граница-чтений-ядра-karta')
    for pc in variant_reads['read_sites']:
        assign(pc,'animated_variant_inputs_and_raster','Docs/AnimatedVariants.md#адреса-чтений-траекторий-фаз-и-растра')
    for pc in scene_reads['read_sites']:
        assign(pc,'map_scene_sector_tables_and_raster','Docs/MapScene.md#адреса-табличных-и-растровых-чтений-секторного-прохода')
    for pc in marker_reads['read_sites']:
        assign(pc,'seven_row_marker_tables_and_raster','Docs/MapPointMarker.md#адреса-таблиц-растра-и-профиль-нулевого-размера')
    for pc in lookup_reads['root_read_sites']:
        assign(pc,'seeded_root_fixed_pages','Docs/SeededRoot.md#адреса-трёх-табличных-чтений')
    for pc in lookup_reads['dispatch_read_sites']:
        assign(pc,'clip_dispatch_fixed_pages','Docs/MapClipHandlers.md#адреса-двух-чтений-обработчика')
    for pc in stored_reads['search_read_sites']:
        assign(pc,'stored_map_search_with_terminator','Docs/StoredMapPoints.md#статические-области-поиска')
    for pc in stored_reads['forward_count_read_sites']:
        assign(pc,'secondary_forward_count_with_terminator','Docs/SecondaryPointOrder.md#адреса-прямого-подсчёта-при-сохранном-ограничителе')
    for pc in stored_reads['conditional_backward_read_sites']:
        assign(pc,'secondary_backward_search_with_preserved_anchor','Docs/SecondaryPointOrder.md#граница-обратного-поиска-при-сохранном-нуле')
    for pc in window_reads['window_read_sites']:
        assign(pc,'raster_window_fixed_tables','Docs/MapRuntimeProfiles.md#адреса-шести-табличных-чтений')
    for pc in window_reads['outcode_work_read_sites']:
        assign(pc,'outcode_work_page','Docs/MapPointOutcodes.md#адресная-граница-пяти-чтений-рабочей-страницы')
    for pc in chain_reads['chain_read_sites']+[chain_reads['classifier_descriptor_read_site']]:
        assign(pc,'point_chain_registered_scene_context','Docs/MapPointChain.md#адреса-чтений-цепочки-при-вызове-из-сцены')
    for pc in selection_reads['selector_read_sites']:
        assign(pc,'variant_resource_second_list','Docs/VariantResources.md#адресная-граница-чтения-второго-списка')
    for pc in selection_reads['centre_read_sites']:
        assign(pc,'variant_centre_tables_and_pixels','Docs/AnimatedVariants.md#адреса-центральной-пятистрочной-метки')
    for pc in line_reads['read_sites']:
        assign(pc,'line_masks_tables_and_bitmap_under_screen_contract','Docs/MapLine.md#адреса-двенадцати-косвенных-чтений')
    for pc in arc_reads['read_sites']:
        assign(pc,'arc_raster_set_with_conditional_row_contract','Docs/ArcKernel.md#растровый-набор-в-шестнадцати-чтениях')
    for pc in name_reads['scalar_read_sites']:
        assign(pc,'system_name_next_prefix_byte','Docs/SystemName.md#адрес-скалярной-проверки-префикса')
    for pc in scene_list_reads['read_sites']:
        assign(pc,'scene_lists_cursor_and_codes_under_preserved_boundaries','Docs/MapScene.md#адреса-чтений-курсора-и-трёх-списков')
    def is_read(operation):
        return (bool(re.search(r'\((?:HL|DE|BC|IX|IY)(?:[+-][^)]*)?\)',operation))
                and not operation.startswith(('LD (','JP ')))
    selected_functions={}
    for name,expected in (('SelectNearestVisiblePoint',7),('UpdateMapDistanceMinimum',2)):
        owner=next(row for row in functions if row['region']=='Map' and row['name']==name)
        selected=[row for row in region['instructions'] if row['slot']==owner['slot']
                  and owner['offset']<=row['offset']<owner['end_offset'] and is_read(row['operation'])]
        assert len(selected)==expected
        selected_functions[name]=selected
    for name,selected in selected_functions.items():
        for row in selected:
            assign(row['address'],'visible_selection_history' if name=='SelectNearestVisiblePoint' else 'variant_cursor_distance',
                'Docs/NearestVisiblePoint.md#ссылки-при-последовательных-вызовах-фильтра-и-выбора'
                if name=='SelectNearestVisiblePoint' else 'Docs/NearestMapVariant.md#домены-исходных-курсоров-и-граница-чтения')
    rows=[];checked=0
    # Сверка всей зарегистрированной фазы до отбора чтений и присоединения локальных доказательств.
    for instruction in region['instructions']:
        raw=bytes.fromhex(instruction['hex']);position=entries[instruction['slot']]['offset']+instruction['offset']
        assert disk[position:position+len(raw)]==raw;checked+=1
        if not is_read(instruction['operation']):continue
        owners=[owner for owner in functions if owner['region']=='Map' and owner['slot']==instruction['slot']
                and owner['offset']<=instruction['offset']<owner['end_offset']]
        rows.append(dict(instruction=instruction,owners=[owner['path'] for owner in owners],
                         classification=classified.get(instruction['address'])))
    positions={row['instruction']['address'] for row in rows}
    assert len(positions)==len(rows)==281 and set(classified)<=positions and len(classified)==281
    remaining=[row for row in rows if row['classification'] is None]
    read_modify_write=sum(row['instruction']['operation'].startswith((
        'SET ','RES ','INC ','DEC ','RLC ','RRC ','RL ','RR ','SLA ','SRA ','SLL ','SRL ')) for row in rows)
    assert read_modify_write==20
    return dict(method='original_registered_Map_explicit_register_indirect_RAM_read_census',
        functions_sha256=sha256((reports/'Functions.json').read_bytes()).hexdigest(),
        original_instructions_physically_checked=checked,read_positions=len(rows),
        conditionally_classified_positions=len(classified),remaining_positions=len(remaining),
        positions=rows,dependency_reports=dependencies,
        read_modify_write_operations_included=True,read_modify_write_positions=read_modify_write,
        write_only_LD_and_register_indirect_JP_excluded=True,
        absolute_block_stack_IO_and_generated_code_not_in_category=True,
        all_Map_readers_or_global_marker_tail_unused_proved=False)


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
    table_helpers=inspect_table_helper_reads(region,functions,disk,entries)
    clip_flags=inspect_clip_flag_reads(region,functions,disk,entries)
    band_reads=inspect_selection_band_reads(region,functions,disk,entries)
    variant_reads=inspect_variant_phase_reads(region,functions,disk,entries)
    scene_reads=inspect_scene_sector_reads(region,functions,disk,entries)
    marker_reads=inspect_marker_raster_reads(rows,code,scene_reads)
    lookup_reads=inspect_seed_and_dispatch_reads(region,functions,disk,entries)
    stored_reads=inspect_stored_list_reads(region,functions,disk,entries)
    window_reads=inspect_window_and_outcode_reads(region,functions,disk,entries)
    chain_reads=inspect_point_chain_reads(region,functions,disk,entries)
    selection_reads=inspect_variant_selection_and_centre(region,functions,disk,entries)
    line_reads=inspect_line_read_domains(region,functions,disk,entries)
    arc_reads=inspect_arc_read_domains(region,functions,disk,entries)
    name_reads=inspect_system_name_lookahead(flow,functions,disk,entries)
    scene_list_reads=inspect_scene_list_read_domains(region,functions,disk,entries)
    read_frontier=inspect_scalar_read_frontier(region,functions,disk,entries,table_helpers,code,clip_flags,band_reads,variant_reads,scene_reads,marker_reads,lookup_reads,stored_reads,window_reads,chain_reads,selection_reads,line_reads,arc_reads,name_reads,scene_list_reads)
    result=dict(passed=True,original_disk_sha256=manifest['sha256'],
                source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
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
                table_helper_reads=table_helpers,
                clip_corner_flag_reads=clip_flags,
                selection_band_reads=band_reads,
                animated_variant_reads=variant_reads,
                scene_sector_reads=scene_reads,
                marker_raster_reads=marker_reads,
                seed_and_dispatch_reads=lookup_reads,
                stored_list_reads=stored_reads,
                window_and_outcode_reads=window_reads,
                point_chain_reads=chain_reads,
                variant_selection_and_centre=selection_reads,
                line_read_domains=line_reads,
                arc_read_domains=arc_reads,
                system_name_lookahead=name_reads,
                scene_list_read_domains=scene_list_reads,
                explicit_indirect_read_frontier=read_frontier,
                other_procedures_and_global_tail_purpose_proved=False,
                emulator_execution=True,
                CPU_model_scope='three XorVariantPhase profiles, one zero-size XorMapPointMarker profile, two N11 point-chain conversion prefixes, two centre prefixes and prepared table initializers; marker source-offset proof remains symbolic',
                assembly_executed=False,native_execution=False)
    (reports/'MapMarkerReadDomainVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Все ветви семистрочного рисователя: смещения чтений 0..13, хвостовые 14 и 15 не читаются.')


if __name__=='__main__':
    main()
