"""Формулы пяти режимов и буквальное поведение всех исходных пар C0/C1.

Документация: ../../../Docs/PreviewEdgeMaskPages.md#источники-индекса-в-исходных-моделях
"""
import json
import re
from collections import Counter
from hashlib import sha256

from ProbePreviewPolygon import ROOT, context, execute
from PreviewEdgeRasterOracle import address
from PreviewPolygonOracle import PATTERNS


def inspect_original_model_mode_domain():
    """Исходные грани по всем 22 указателям и замыкание известного переключателя, без сборки."""
    from PreviewModelGroups import records
    from PreviewFaceFillFacts import QUADS, TRIANGLES
    from PreviewEdgeMaskPages import parse, TABLES
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    data=(ROOT/'Tools/Disasm/Extracted/Active/06_D3D.C.bin').read_bytes()
    start=entries[6]['offset']
    assert data==disk[start:start+len(data)]
    literals,_=parse((ROOT/'Source/D3D/Data/PreviewEdgeMasks.asm').read_text('utf-8'),0xC000,TABLES[0][2])
    assert literals==data[:512]
    headers={};roots=[]
    for index in range(0,44,2):
        model=records(data,index)
        cursor=model['terminator']-0xC000+1
        first=cursor
        for _ in range(1000):
            header=data[cursor]
            if header==0:break
            count=header & 15
            assert count>0 and cursor+count<len(data)
            headers[0xC000+cursor]=header
            cursor+=count+1
        else:raise AssertionError('Нет ограничителя потока модели')
        roots.append(dict(index=index,model=model['pointer'],stream=0xC000+first,end=0xC000+cursor))
    faces={address:header for address,header in headers.items() if not header & 128}
    modes=Counter(header>>4 for header in faces.values())
    assert len(headers)==223 and len(faces)==219 and set(modes)==set(range(5))
    # Порядок команд переключателя подтверждает широковещательные записи от двух опорных заголовков.
    flow=json.loads((reports/'ControlFlow.json').read_bytes())
    code={row['address']:row for region in flow if region['name']=='Station' for row in region['instructions']}
    operations=[]
    for group,write_order in ((QUADS,QUADS[1:4]+QUADS[:1]+QUADS[4:]),
                              (TRIANGLES,TRIANGLES[1:3]+TRIANGLES[:1]+TRIANGLES[3:])):
        operations.extend([f'LD A,(#{group[0]:04X})','XOR #60'])
        operations.extend(f'LD (#{address:04X}),A' for address in write_order)
    operations.append('RET')
    pc=0x6364
    for operation in operations:
        row=code[pc];raw=bytes.fromhex(row['hex'])
        assert row['operation']==operation
        start=entries[row['slot']]['offset']+row['offset']
        assert disk[start:start+len(raw)]==raw
        pc+=len(raw)
    selected=tuple(QUADS)+tuple(TRIANGLES)
    current=tuple(faces[address] for address in selected)
    states=[]
    while current not in states:
        states.append(current)
        assert all(header>>4<=4 for header in current)
        current=(current[0]^0x60,)*len(QUADS)+(current[len(QUADS)]^0x60,)*len(TRIANGLES)
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],D3D_sha256=sha256(data).hexdigest(),
        current_mask_source_literals_matched=512,model_pointer_roots=roots,
        distinct_streams=len({row['stream'] for row in roots}),physical_primitive_headers=len(headers),
        physical_faces=len(faces),physical_polylines=len(headers)-len(faces),
        original_face_fill_mode_counts=dict(sorted(modes.items())),
        original_catalogue_has_modes_5_to_7=False,toggle_entry=0x6364,toggle_end_exclusive=pc,
        original_toggle_instructions_checked=len(operations),toggle_header_addresses=list(selected),
        reachable_toggle_header_states=[list(state) for state in states],
        toggle_closure_has_modes_5_to_7=False,all_other_writers_or_indirect_calls_exhausted=False,
        modes_5_to_7_globally_unreachable_proved=False,irregular_mask_original_purpose_proved=False,
        CPU_executed=False,assembly_executed=False,native_execution=False)
    (reports/'PreviewOriginalModelFillModeDomainInspection.json').write_text(
        json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(roots=len(roots),streams=report['distinct_streams'],faces=len(faces),
                         modes=dict(modes),toggle_states=len(states)),indent=2))
    return report


def inspect_direct_primitive_header_writers():
    """Прямые абсолютные записи в адреса заголовков, без смешения банков и косвенных путей.

    Документация: ../../../Docs/PreviewEdgeMaskPages.md#прямые-записи-в-заголовки-примитивов
    """
    from PreviewModelGroups import records
    from PreviewFaceFillFacts import QUADS, TRIANGLES
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    entry = entries[6]
    data = disk[entry['offset']:entry['offset'] + entry['length']]
    headers = {}
    # Поиск всех физических заголовков по исходным указателям и длинам записей.
    for index in range(0, 44, 2):
        cursor = records(data, index)['terminator'] - 0xC000 + 1
        for _ in range(1000):
            value = data[cursor]
            if not value:
                break
            count = value & 15
            assert count and cursor + count < len(data)
            headers[0xC000 + cursor] = value
            cursor += count + 1
        else:
            raise AssertionError('Нет ограничителя потока модели')
    assert len(headers) == 223
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    candidates = []
    instruction_count = direct_store_count = 0
    # Сверка каждого исследуемого opcode с диском до декодирования адреса записи.
    for region in flow:
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert raw and disk[start:start + len(raw)] == raw
            instruction_count += 1
            target = None
            size = 2
            if raw[0] in (0x32, 0x22):
                assert len(raw) == 3
                target = int.from_bytes(raw[1:3], 'little')
                size = 1 if raw[0] == 0x32 else 2
            elif (len(raw) == 4 and
                  ((raw[0] == 0xED and raw[1] in (0x43, 0x53, 0x63, 0x73)) or
                   (raw[0] in (0xDD, 0xFD) and raw[1] == 0x22))):
                target = int.from_bytes(raw[2:4], 'little')
            if target is None:
                continue
            direct_store_count += 1
            # Проверка каждого записываемого байта, включая старший байт слова и переход FFFF.
            overlap = [address for offset in range(size)
                       if (address := (target + offset) & 0xFFFF) in headers]
            if overlap:
                candidates.append(dict(region=region['name'], writer=row['address'],
                    operation=row['operation'], hex=row['hex'], slot=row['slot'],
                    file_offset=row['offset'], target=target, size=size,
                    overlapping_header_addresses=overlap))
    toggle = [row for row in candidates
              if row['region'] == 'Station' and 0x6364 <= row['writer'] < 0x6395]
    assert len(toggle) == 13
    assert {row['target'] for row in toggle} == set(QUADS + TRIANGLES)
    others = [row for row in candidates if row not in toggle]
    assert {(row['region'], row['writer']) for row in others} == {
        ('Action', 0xE77E), ('Action', 0xF093)}
    patches = json.loads((reports / 'ModifiedCode.json').read_bytes())
    # Проверка отдельного банкового контекста совпадений по реестру и договорам исходников.
    for row in others:
        matches = [patch for patch in patches
                   if patch['region'] == row['region'] and patch['writer'] == row['writer']
                   and patch['target'] == row['target']]
        assert len(matches) == 1
        patch = matches[0]
        assert patch['writer_bank'] == patch['target_bank'] == 0
        source = (ROOT / patch['path']).read_text('utf-8')
        assert 'ACTION банка 0' in source
        row.update(ordinary_writer_bank=0, ordinary_target_bank=0,
                   source_contract=patch['path'],
                   ordinary_target_role='самомодифицируемый операнд ACTION, не заголовок D3D банка 4')
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        original_instructions_physically_checked=instruction_count,
        absolute_store_instructions=direct_store_count, primitive_headers=len(headers),
        candidates=candidates, known_bank4_toggle_writers=len(toggle),
        other_candidates=others,
        scope='LD (nn),A/HL/BC/DE/SP/IX/IY в зарегистрированных исходных инструкциях. Совпадение виртуального адреса само по себе не доказывает банк 4.',
        indirect_block_stack_generated_or_modified_operand_writes_exhausted=False,
        modes_5_to_7_globally_unreachable_proved=False,
        CPU_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'PreviewPrimitiveHeaderDirectWritersInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


def inspect_clip_appender_write_pages():
    """Все локальные ветви пяти добавителей, H неизвестен на входе и после CALL.

    Документация: ../../../Docs/PreviewEdgeMaskPages.md#косвенные-записи-добавителей-точек
    """
    import re
    names = ('AppendPreviewClipTopIntersection', 'AppendPreviewClipBottomIntersection',
             'AppendPreviewClipLeftIntersection', 'AppendPreviewClipRightIntersection',
             'AppendPreviewClipPoint')
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    source_map = json.loads((reports / 'SourceMap.json').read_bytes())
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    instructions = [row for region in flow if region['name'] == 'D3D'
                    for row in region['instructions']]
    functions = []
    for name in names:
        path = 'Source/D3D/' + name + '.asm'
        owners = [row for row in source_map if row['path'] == path and row['kind'] == 'code']
        assert len(owners) == 1
        owner = owners[0]
        code = {row['address']: row for row in instructions
                if row['slot'] == owner['slot'] and
                owner['offset'] <= row['offset'] < owner['offset'] + owner['length']}
        assert code
        for row in code.values():
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
        pending = [(min(code), None)]
        visited = set()
        stores = {}
        # Обход обеих сторон каждого условия без предположений о флагах и младшем адресе.
        while pending:
            pc, high = pending.pop()
            if (pc, high) in visited:
                continue
            visited.add((pc, high))
            assert pc in code
            row = code[pc]
            operation = row['operation']
            if operation.startswith('LD (HL),'):
                assert high == 0xC8, (name, hex(pc), high)
                stores[pc] = dict(address=pc, operation=operation, high_byte=high)
            # Неизвестные результаты помощников и арифметики не переносятся в доказанный H.
            if operation.startswith('LD H,#'):
                high = int(operation[6:], 16)
            elif (operation.startswith(('CALL ', 'LD HL,', 'LD H,', 'ADD HL,', 'SBC HL,')) or
                  operation in ('EX DE,HL', 'EXX', 'POP HL', 'INC HL', 'DEC HL', 'INC H', 'DEC H')):
                high = None
            elif not (operation.startswith(('LD ', 'CP ', 'JR ', 'JP ', 'RET', 'AND ', 'OR ')) or
                      operation in ('EX AF,AF\'', 'INC L', 'DEC L')):
                raise AssertionError(('Неучтённая операция', name, operation))
            if operation == 'RET':
                continue
            next_pc = pc + len(bytes.fromhex(row['hex']))
            branch = re.fullmatch(r'(JR|JP) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', operation)
            if branch:
                target = int(branch[3], 16)
                assert target in code
                pending.append((target, high))
                if branch[2] is None:
                    continue
            assert next_pc in code
            pending.append((next_pc, high))
        assert {pc for pc, _ in visited} == set(code)
        expected = {pc for pc, row in code.items() if row['operation'].startswith('LD (HL),')}
        assert set(stores) == expected
        functions.append(dict(path=path, entry=min(code), original_instructions=len(code),
                              stores=list(stores.values()), all_local_instructions_reached=True))
    report = dict(passed=True, original_disk_sha256=manifest['sha256'], functions=functions,
        original_instructions_physically_checked=sum(row['original_instructions'] for row in functions),
        indirect_store_sites=sum(len(row['stores']) for row in functions),
        own_indirect_store_domain_inclusive=[0xC800, 0xC8FF],
        high_unknown_at_entry_and_after_calls=True, conditional_branches_both_followed=True,
        arbitrary_low_byte_and_wrap_preserve_page=True,
        scope='Собственные LD (HL),r/n пяти процедур при входе с начала и обычном возврате CALL. Побочные записи помощников, CPU-стека, IRQ, изменённые инструкции и входы в середину не включены.',
        all_D3D_indirect_writes_exhausted=False, assembly_executed=False, native_execution=False)
    (reports / 'PreviewClipAppenderWritePagesInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(instructions=report['original_instructions_physically_checked'],
                         stores=report['indirect_store_sites'], page='C8'), indent=2))
    return report


def inspect_clip_seen_flag_store_domain():
    """Перечень явных косвенных записей D3D и точная цель двадцати SET в отсекателе."""
    import re
    from PreviewModelGroups import records
    from CheckPreviewClipTablePages import CODES

    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 6)
    data = disk[entry['offset']:entry['offset'] + entry['length']]
    flow_raw = (reports / 'ControlFlow.json').read_bytes()
    flow = next(region['instructions'] for region in json.loads(flow_raw) if region['name'] == 'D3D')
    functions_raw = (reports / 'Functions.json').read_bytes()
    functions = [row for row in json.loads(functions_raw) if row['region'] == 'D3D']
    inventory = {}
    for row in flow:
        raw = bytes.fromhex(row['hex'])
        assert row['slot'] == 6 and data[row['offset']:row['offset'] + len(raw)] == raw
        operation = row['operation']
        writes = (re.match(r'LD \((?:HL|DE|BC|I[XY])', operation)
                  or re.match(r'(?:SET|RES) .*,\(', operation)
                  or re.match(r'(?:INC|DEC|RL|RLC|RR|RRC|SLA|SRA|SLL|SRL) \(', operation)
                  or operation in ('LDI', 'LDIR', 'LDD', 'LDDR', 'RLD', 'RRD', 'INI', 'INIR', 'IND', 'INDR'))
        if writes:
            owner, = [fn for fn in functions if fn['offset'] <= row['offset'] < fn['end_offset']]
            inventory.setdefault(owner['name'], []).append(dict(pc=row['address'], operation=operation))
    assert len(flow) == 4086 and len(inventory) == 15 and sum(map(len, inventory.values())) == 97
    # Поиск заголовков всех исходных потоков, служебный SeenFlags не должен с ними совпадать.
    headers = set()
    for index in range(0, 44, 2):
        cursor = records(data, index)['terminator'] - 0xC000 + 1
        while data[cursor]:
            headers.add(0xC000 + cursor)
            count = data[cursor] & 15
            assert count > 0
            cursor += count + 1
    assert len(headers) == 223 and 0xC24F not in headers
    stores = []
    protected = set()
    for index, row in enumerate(flow):
        match = re.fullmatch(r'SET ([0-3]),\(HL\)', row['operation'])
        if not match:
            continue
        load = next(i for i in range(index - 1, index - 4, -1)
                    if flow[i]['operation'] == 'LD HL,#C24F')
        sequence = flow[load:index + 1]
        assert sequence[1]['operation'] == 'BIT ' + match[1] + ',(HL)'
        assert len(sequence) in (3, 4)
        if len(sequence) == 4:
            assert re.fullmatch(r'JP NZ,#[0-9A-F]{4}', sequence[2]['operation'])
        for before, after in zip(sequence, sequence[1:]):
            assert before['address'] + len(bytes.fromhex(before['hex'])) == after['address']
        # Запрещённые обходы включают входы в операнды команд, а не только их начала.
        protected.update(range(sequence[0]['address'] + 1, row['address'] + len(bytes.fromhex(row['hex']))))
        stores.append(dict(pc=row['address'], bit=int(match[1]), target=0xC24F,
                           pointer_load=sequence[0]['address'], local_operations=[r['operation'] for r in sequence]))
    assert len(stores) == 20 and Counter(row['bit'] for row in stores) == {0: 5, 1: 5, 2: 5, 3: 5}
    # Проверка прямых управляющих переходов всего D3D на обход обязательной загрузки HL.
    for row in flow:
        if re.match(r'(?:JR|JP|CALL|DJNZ) ', row['operation']):
            target = re.search(r'#([0-9A-F]{4})$', row['operation'])
            assert not target or int(target[1], 16) not in protected
    targets = {data[0xC00 + first * 16 + second] + 256 * data[0xD00 + first * 16 + second]
               for first in CODES for second in CODES}
    assert len(targets) == 71 and not targets.intersection(protected)
    result = dict(passed=True, original_disk_sha256=manifest['sha256'], D3D_sha256=sha256(data).hexdigest(),
                  control_flow_sha256=sha256(flow_raw).hexdigest(), functions_sha256=sha256(functions_raw).hexdigest(),
                  original_instructions_checked=len(flow), explicit_indirect_or_block_write_inventory=inventory,
                  inventory_sites=97, inventory_functions=15, seen_flag_stores=stores, seen_flag_target=0xC24F,
                  primitive_headers_checked=223, target_is_not_primitive_header=True,
                  target_is_not_mask_page=True, normal_dispatch_targets_checked=len(targets),
                  direct_D3D_control_targets_and_original_normal_dispatch_do_not_bypass_pointer_load=True,
                  instruction_operand_entries_included_in_bypass_check=True,
                  inventory_excludes_absolute_stores_implicit_stack_and_generated_or_modified_code=True,
                  arbitrary_external_or_nonstandard_table_entries_not_proved=True,
                  other_77_indirect_sites_not_proved_by_this_SeenFlags_check=True,
                  global_modes_5_to_7_unreachability_proved=False,
                  CPU_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'PreviewClipSeenFlagStoreDomainInspection.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return result


def inspect_edge_raster_write_domain(*, read_domains=False, write=True):
    """Консервативная область восьми пиксельных записей при подготовленных таблицах."""
    from CheckMusic import Simulator, PC, SP
    from pathlib import Path

    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 6)
    data = disk[entry['offset']:entry['offset'] + entry['length']]
    code_hash = sha256(data[0x1E1C:0x1F46]).hexdigest()
    # Фиксация всей версии алгоритма, включая исходные места его самомодификации.
    assert code_hash == '11e8a22f0f016e58e6ae630e2a86911303ea5bc1305d619741af8c511a007c9b'
    flow_raw = (reports / 'ControlFlow.json').read_bytes()
    rows = [row for region in json.loads(flow_raw) if region['name'] == 'D3D'
            for row in region['instructions'] if 0xDE1C <= row['address'] < 0xDF46]
    for row in rows:
        raw = bytes.fromhex(row['hex'])
        assert data[row['offset']:row['offset'] + len(raw)] == raw
    stores = [row['address'] for row in rows if row['operation'] == 'LD (HL),A']
    assert stores == [0xDE72, 0xDE74, 0xDE7C, 0xDEA6, 0xDEEE, 0xDEF0, 0xDEF8, 0xDF22]
    pixel_read_sites = [0xDE65, 0xDE76, 0xDE8E, 0xDEA4, 0xDEE1, 0xDEF2, 0xDF0A, 0xDF20]
    by_pc = {row['address']: row for row in rows}
    assert all(by_pc[pc]['operation'] == 'LD A,(HL)' for pc in pixel_read_sites)
    assert [by_pc[pc]['operation'] for pc in (0xDE30, 0xDE31, 0xDE33, 0xDE35, 0xDE36,
        0xDE38, 0xDE3A, 0xDE3B, 0xDE3D, 0xDE3E, 0xDE3F, 0xDE41, 0xDE42, 0xDE43,
        0xDE44, 0xDE45, 0xDE46)] == ['LD A,L', 'AND #07', 'ADD A,#00', 'LD C,A', 'LD A,#CD',
        'ADC A,#00', 'LD B,A', 'LD A,(BC)', 'LD C,L', 'LD L,H', 'LD H,#C9', 'LD B,(HL)',
        'INC H', 'LD A,(HL)', 'INC H', 'LD L,C', 'ADD A,(HL)']
    # Максимум старшего байта в полном домене таблиц BuildSpriteLineTable.
    initial_highs = set()
    for origin in range(256):
        for index in range(256):
            y = origin + index
            address = 0x4000 + 2048 * (y // 64) + 256 * (y & 7) + 32 * ((y // 8) & 7)
            initial_highs.add(address >> 8)
    assert initial_highs == set(range(0x40, 0x80))

    def potential(high, low):
        return 64 * ((high - 0x40) // 8) + (high & 7) + 8 * (low >> 5)

    # За проход длиной не более 255 возможно не более 32 изменений байтовой колонки.
    # Они однонаправлены, младшие пять бит L пересекают границу не более одного раза.
    maximum_initial_potential = max(potential(high, low) for high in initial_highs for low in range(256))
    maximum_potential = maximum_initial_potential + 255 + 56
    maximum_high = 0x40 + 8 * (maximum_potential // 64) + 7
    assert (maximum_initial_potential, maximum_potential, maximum_high) == (511, 822, 0xA7)
    memory = bytearray(65536)
    memory[0xC000:0xC000 + len(data)] = data
    cpu = Simulator(memory)
    kernels = ((0xDE7D, 0xDE8E), (0xDEA7, 0xDEB8), (0xDEF9, 0xDF0A), (0xDF23, 0xDF34))
    cases = 0
    # Исполнение всех четырёх исходных переходов строки на полном заявленном диапазоне HL.
    for start, stop in kernels:
        for high in range(0x40, maximum_high + 1):
            for low in range(256):
                cpu.registers[6:8] = [high, low]
                cpu.run(start=start, stop=stop)
                actual_high, actual_low = cpu.registers[6:8]
                assert cpu.registers[PC] == stop
                assert potential(actual_high, actual_low) == potential(high, low) + 1
                cases += 1
    column_cases = 0
    for high in range(0x40, maximum_high + 1):
        for low in range(256):
            before = potential(high, low)
            for direction in (-1, 1):
                after = potential(high, (low + direction) & 255)
                delta = after - before
                assert delta in (-56, -8, 0, 8, 56)
                if low & 31 != (31 if direction > 0 else 0):
                    assert delta == 0
                column_cases += 1
    assert cases == 106496 and column_cases == 53248
    # Полные граничные проходы проверяют связь счётчиков растеризатора с арифметической границей.
    class PixelMemory(bytearray):
        registers = None

        def __getitem__(self, address):
            value = super().__getitem__(address)
            if read_domains and isinstance(address, int) and self.registers is not None:
                pc = self.registers[PC]
                if pc in pixel_read_sites and address == self.registers[6] * 256 + self.registers[7]:
                    assert 0x4000 <= address <= (maximum_high << 8) | 255
                    self.pixel_reads.append((pc, address))
                elif pc in (0xDE3B, 0xDE46) and address != pc:
                    low, high = (0xCDB0, 0xCDBF) if pc == 0xDE3B else (0xCB00, 0xCBFF)
                    assert low <= address <= high
                    self.table_reads.append((pc, address))
            return value

        def __setitem__(self, address, value):
            if isinstance(address, int) and self.registers is not None and self.registers[PC] in stores:
                assert 0x4000 <= address <= (maximum_high << 8) | 255
                self.pixel_writes.append((self.registers[PC], address))
            super().__setitem__(address, value)

    traced = PixelMemory(memory)
    full_cpu = Simulator(traced)
    initial_registers = full_cpu.registers.copy()
    baseline = bytes(traced)
    endpoints = (((0, 0), (255, 255)), ((255, 255), (0, 0)),
                 ((0, 255), (255, 0)), ((255, 0), (0, 255)),
                 ((0, 0), (1, 255)), ((1, 255), (0, 0)),
                 ((0, 255), (1, 0)), ((1, 0), (0, 255)),
                 ((0, 0), (255, 1)), ((255, 1), (0, 0)),
                 ((0, 1), (255, 0)), ((255, 0), (0, 1)))
    full_cases = 0
    observed_sites, observed_addresses = set(), set()
    observed_read_sites, observed_read_addresses, observed_table_sites = set(), set(), set()
    total_pixel_reads = total_table_reads = 0
    max_rows = max_columns = max_boundaries = 0
    for origin in (0, 127, 255):
        for pixel, boundary, offset in ((0xA9, 0x38, 0xB0), (0xB1, 0x38, 0xB0), (0xA1, 0x30, 0xB8)):
            for first, second in endpoints:
                traced.registers = None
                traced[:] = baseline
                # Таблицы заданы подтверждённой формулой, отдельный вызов построителя здесь не исполняется.
                for index in range(256):
                    y = origin + index
                    address = 0x4000 + 2048 * (y // 64) + 256 * (y & 7) + 32 * ((y // 8) & 7)
                    traced[0xC900 + index], traced[0xCA00 + index] = address >> 8, address & 255
                    traced[0xCB00 + index] = 31 + index // 8
                traced[0xC26F], traced[0xC270], traced[0xDE34] = pixel, boundary, offset
                traced[0xC24B:0xC24F] = bytes((first[1], first[0], second[1], second[0]))
                traced[0xBFFE:0xC000] = bytes((255, 63))
                full_cpu.registers[:] = initial_registers
                full_cpu.registers[PC] = 0xDE1C
                full_cpu.registers[SP] = 0xBFFE
                traced.pixel_writes = []
                traced.pixel_reads, traced.table_reads = [], []
                traced.registers = full_cpu.registers
                row_updates = column_updates = boundaries = 0
                for _ in range(20000):
                    pc = full_cpu.registers[PC]
                    if pc == 0x3FFF:
                        break
                    if pc in (0xDE7D, 0xDEA7, 0xDEF9, 0xDF23):
                        row_updates += 1
                    if pc in (0xDE75, 0xDEC5, 0xDEF1, 0xDF41):
                        column_updates += 1
                        boundaries += (full_cpu.registers[7] & 31) == (0 if pc in (0xDE75, 0xDEC5) else 31)
                    full_cpu.run()
                else:
                    raise AssertionError('Граничный проход растеризатора не завершился')
                assert row_updates <= 255 and column_updates <= 32 and boundaries <= 1
                assert traced.pixel_writes
                observed_sites.update(pc for pc, _ in traced.pixel_writes)
                observed_addresses.update(address for _, address in traced.pixel_writes)
                if read_domains:
                    observed_read_sites.update(pc for pc, _ in traced.pixel_reads)
                    observed_read_addresses.update(address for _, address in traced.pixel_reads)
                    observed_table_sites.update(pc for pc, _ in traced.table_reads)
                    total_pixel_reads += len(traced.pixel_reads)
                    total_table_reads += len(traced.table_reads)
                max_rows, max_columns, max_boundaries = max(max_rows, row_updates), max(max_columns, column_updates), max(max_boundaries, boundaries)
                full_cases += 1
    assert full_cases == 108 and observed_sites == set(stores)
    result = dict(passed=True, original_disk_sha256=manifest['sha256'], raster_original_code_sha256=code_hash,
                  control_flow_sha256=sha256(flow_raw).hexdigest(), pixel_store_sites=stores,
                  canonical_row_table_origins_and_indices_checked=65536,
                  initial_pointer_high_range_inclusive=[0x40, 0x7F], arbitrary_initial_pointer_low=True,
                  maximum_loop_iterations=255, maximum_byte_column_updates=32,
                  maximum_low_five_bit_column_boundary_crossings=1,
                  potential_formula='64*((H-64) DIV 8)+(H AND 7)+8*(L DIV 32)',
                  maximum_initial_potential=maximum_initial_potential, maximum_potential=maximum_potential,
                  row_step_kernels=[dict(start=start, stop=stop) for start, stop in kernels],
                  real_CPU_row_step_cases=cases, mathematical_column_step_cases=column_cases,
                  complete_edge_boundary_profiles=full_cases, all_eight_pixel_sites_observed=True,
                  complete_edge_observed_store_range=[min(observed_addresses), max(observed_addresses)],
                  complete_edge_maximum_row_steps=max_rows, complete_edge_maximum_byte_column_updates=max_columns,
                  complete_edge_maximum_low_five_bit_column_boundary_crossings=max_boundaries,
                  complete_edge_tables_supplied_by_formula=True,
                  conservative_store_addresses_inclusive=[0x4000, (maximum_high << 8) | 255],
                  pixel_stores_cannot_reach_C000_FFFF_under_preconditions=True,
                  preconditions=['canonical BuildSpriteLineTable output', 'unchanged raster code apart from valid XOR/OR/AND opcode pairs',
                                 'ordinary entry with byte-coordinate endpoints', 'no interfering interrupts or external code changes'],
                  all_endpoint_combinations_CPU_executed=False, complete_raster_or_bitmap_proof=False,
                  offscreen_writes_may_corrupt_fixed_RAM_or_return_stack=True,
                  normal_offscreen_return_or_native_game_safety_proved=False,
                  assembly_executed=False, native_execution=False)
    if read_domains:
        assert observed_read_sites == set(pixel_read_sites) and observed_table_sites == {0xDE3B, 0xDE46}
        result.update(producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
            simulator_sha256=sha256((ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/simulator.py').read_bytes()).hexdigest(),
            pixel_read_sites=pixel_read_sites, all_eight_pixel_read_sites_observed=True,
            complete_edge_observed_read_range=[min(observed_read_addresses), max(observed_read_addresses)],
            complete_edge_observed_pixel_reads=total_pixel_reads, complete_edge_observed_table_reads=total_table_reads,
            conservative_read_addresses_inclusive=[0x4000, (maximum_high << 8) | 255],
            table_read_domains={'DE3B': [0xCDB0, 0xCDBF], 'DE46': [0xCB00, 0xCBFF]},
            read_domains_follow_same_pointer_steps_including_reads_after_last_store=True,
            read_observation_scope='108 boundary CPU profiles with original raster and formula-supplied tables')
    if write:
        name = 'PreviewEdgeRasterReadDomainInspection.json' if read_domains else 'PreviewEdgeRasterWriteDomainInspection.json'
        (reports / name).write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return result


def inspect_polygon_mask_aliases():
    """Условные обращения общей колонки к двум байтам масок при вертикальном схлопывании."""
    from ProbePreviewPolygon import Simulator
    from CheckMusic import PC
    from CheckPreviewCoordinateMultiply import Memory
    from CheckPreviewPolygon import PolygonRefresh
    from PreviewPolygonOracle import screen_rows
    from PreviewModelGroups import records
    from PreviewEdgeMaskPages import parse, TABLES

    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 6)
    data = disk[entry['offset']:entry['offset'] + entry['length']]
    masks, labels = parse((ROOT / 'Source/D3D/Data/PreviewEdgeMasks.asm').read_text('utf-8'), 0xC000, TABLES[0][2])
    assert masks == data[:512]
    assert labels['PreviewEdgeMasks.Even2.RightOr7'] == 0xC05F
    assert labels['PreviewEdgeMasks.Odd2.RightOr7'] == 0xC15F
    vertices = ((0, 255), (191, 255), (191, 255))
    expected_addresses = [base + 31 for _, _, _, base, _ in screen_rows(vertices, 0)]
    headers = set()
    for index in range(0, 44, 2):
        cursor = records(data, index)['terminator'] - 0xC000 + 1
        while data[cursor]:
            headers.add(0xC000 + cursor)
            cursor += (data[cursor] & 15) + 1
    assert len(headers) == 223

    class AliasMemory(Memory):
        registers = None

        def __getitem__(self, address):
            value = super().__getitem__(address)
            if isinstance(address, int) and self.registers is not None:
                if self.registers[PC] == 0xD276 and address == self.registers[2] * 256 + self.registers[3]:
                    self.pixel_reads.append((address, value))
            return value

        def __setitem__(self, address, value):
            if isinstance(address, int) and self.registers is not None:
                if self.registers[PC] == 0xD279 and address == self.registers[2] * 256 + self.registers[3]:
                    assert value == list.__getitem__(self, address)
                    self.pixel_writes.append((address, value))
            super().__setitem__(address, value)

    profiles = []
    for mode in range(5):
        # Исходный построитель таблиц исполняется заново, затем его память копируется в наблюдатель.
        prepared, _, initial = context()
        memory = AliasMemory(prepared)
        assert bytes(memory[0xC000:0xC200]) == data[:512]
        assert bytes(memory[0xD1C0:0xD518]) == data[0x11C0:0x1518]
        cpu = Simulator(memory)
        memory.registers = cpu.registers
        memory.pixel_reads, memory.pixel_writes = [], []
        refresh = PolygonRefresh(memory)
        immutable = {address: data[address - 0xC000] for address in range(0xD1C0, 0xD518)
                     if address not in refresh.operands}
        refresh.start(initial[15])
        steps = execute(memory, cpu, initial, vertices, mode, refresh=refresh)
        reads, writes = memory.pixel_reads, memory.pixel_writes
        assert [address for address, _ in reads] == expected_addresses
        assert writes == [(address, value) for address, value in reads if address >= 0x4000]
        upper = [(address, value) for address, value in writes if address >= 0xC000]
        aliases = [(address, value) for address, value in upper if address < 0xC200]
        assert len(reads) == 191 and len(upper) == 88
        assert [address for address, _ in aliases] == [0xC05F, 0xC15F]
        assert not headers.intersection(address for address, _ in upper)
        assert bytes(memory[0xC000:0xC200]) == data[:512]
        assert all(list.__getitem__(memory, address) == value for address, value in immutable.items())
        profiles.append(dict(mode=mode, instructions=steps, pixel_reads=len(reads),
                             actual_RAM_pixel_writes=len(writes), bank4_pixel_writes=len(upper),
                             mask_aliases=[dict(address=address, value=value) for address, value in aliases],
                             bank4_pixel_write_range=[min(address for address, _ in upper), max(address for address, _ in upper)],
                             all_actual_pixel_writes_preserve_previous_byte=True,
                             original_mask_pages_preserved=True, original_code_immutable_bytes_preserved=True,
                             ordinary_CPU_stack_restored=True))
    result = dict(passed=True, original_disk_sha256=manifest['sha256'], D3D_sha256=sha256(data).hexdigest(),
                  prepared_vertices_row_column=vertices, profiles=profiles,
                  source_of_vertices='explicit_zero_area_test_contour_not_an_original_model_trace',
                  table_preparation='original_BuildSpriteLineTable_with_zero_resulting_origin',
                  common_edge_read_PC=0xD276, common_edge_store_PC=0xD279,
                  named_mask_source_bytes_matched=512,
                  physical_mask_fields=[dict(address=0xC05F, instance='Even2', field='RightOr7'),
                                        dict(address=0xC15F, instance='Odd2', field='RightOr7')],
                  expected_pointer_sequence_from_independent_screen_rows=True,
                  primitive_headers_checked=223, primitive_header_writes_in_these_profiles=0,
                  CPU_uses_flat_bank4_image_without_page_switching=True,
                  literal_modes_5_to_7_not_executed=True,
                  natural_game_reachability_or_intended_mask_field_role_proved=False,
                  IRQ_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'PreviewPolygonMaskAliasesVerification.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return result


def inspect_face_and_classifier_write_pages():
    """Локальные области пяти косвенных записей без ограничения младшего байта.

    Документация: ../../../Docs/PreviewEdgeMaskPages.md#косвенные-записи-проходов-граней-и-классификатора
    """
    import re
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow = next(row['instructions'] for row in json.loads((reports / 'ControlFlow.json').read_bytes())
                if row['name'] == 'D3D')
    source_map = json.loads((reports / 'SourceMap.json').read_bytes())
    names = dict(RenderPreviewClippedFaces=('DE', 0xC8, 2),
                 RenderPreviewInsideFaces=('DE', 0xC8, 2),
                 ClassifyPreviewVertices=('HL', 0xC6, 1))
    results = []
    for name, (pair, expected_high, expected_stores) in names.items():
        path = 'Source/D3D/' + name + '.asm'
        owners = [row for row in source_map if row['path'] == path and row['kind'] == 'code']
        assert len(owners) == 1
        owner = owners[0]
        code = {row['address']: row for row in flow if row['slot'] == owner['slot']
                and owner['offset'] <= row['offset'] < owner['offset'] + owner['length']}
        for row in code.values():
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
        pending = [(min(code), None)]
        visited, stores, exits = set(), {}, set()
        high_register = pair[0]
        while pending:
            pc, high = pending.pop()
            if (pc, high) in visited:
                continue
            visited.add((pc, high))
            operation = code[pc]['operation']
            if operation.startswith('LD (' + pair + '),'):
                assert high == expected_high, (name, hex(pc), high)
                stores[pc] = dict(address=pc, operation=operation, high_byte=high)
            # Расчёт известной страницы только по буквальной загрузке пары или её старшего регистра.
            literal_pair = re.fullmatch('LD ' + pair + r',#([0-9A-F]{4})', operation)
            literal_high = re.fullmatch('LD ' + high_register + r',#([0-9A-F]{2})', operation)
            if literal_pair:
                high = int(literal_pair[1], 16) >> 8
            elif literal_high:
                high = int(literal_high[1], 16)
            elif operation.startswith(('CALL ', 'LD ' + pair + ',', 'LD ' + high_register + ',')):
                high = None
            elif (operation in ('EX DE,HL', 'EXX', 'POP ' + pair, 'INC ' + pair,
                                'DEC ' + pair, 'INC ' + high_register, 'DEC ' + high_register)
                  or re.match(r'(ADD|ADC|SBC) ' + pair + ',', operation)
                  or operation.startswith(('LDI', 'LDD', 'CPI', 'CPD', 'INI', 'IND', 'OUTI', 'OUTD'))):
                high = None
            else:
                # Проверка отсутствия иных команд, способных изменить отслеживаемый старший байт.
                assert not re.fullmatch(r'(?:SET|RES) \d+,' + high_register, operation), operation
                assert not re.fullmatch(r'(?:RL|RLC|RR|RRC|SLA|SRA|SRL|SLL) ' + high_register, operation), operation
            if operation == 'RET' or operation in ('JP (HL)', 'JP (IX)', 'JP (IY)'):
                continue
            next_pc = pc + len(bytes.fromhex(code[pc]['hex']))
            branch = re.fullmatch(r'(JR|JP) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', operation)
            if branch:
                target = int(branch[3], 16)
                if target in code:
                    pending.append((target, high))
                else:
                    exits.add(target)
                if branch[2] is None:
                    continue
            # Условный RET рассматривается также по пути продолжения, флаги не предполагаются.
            if next_pc in code:
                pending.append((next_pc, high))
            else:
                exits.add(next_pc)
        expected = {pc for pc, row in code.items() if row['operation'].startswith('LD (' + pair + '),')}
        assert set(stores) == expected and len(stores) == expected_stores
        assert {pc for pc, _ in visited} == set(code), (name, set(code) - {pc for pc, _ in visited})
        results.append(dict(path=path, entry=min(code), pointer_pair=pair,
            original_instructions=len(code), stores=sorted(stores.values(), key=lambda row: row['address']),
            own_store_domain_inclusive=[expected_high << 8, (expected_high << 8) + 255],
            external_continuations=sorted(exits), all_local_instructions_reached=True))
    report = dict(passed=True, original_disk_sha256=manifest['sha256'], functions=results,
        original_instructions_physically_checked=sum(row['original_instructions'] for row in results),
        indirect_store_sites=sum(len(row['stores']) for row in results),
        high_unknown_at_entry_and_after_calls=True, conditional_branches_both_followed=True,
        arbitrary_low_byte_and_wrap_preserve_page=True,
        scope='Собственные LD (DE),A двух проходов граней и LD (HL),A классификатора при входе с начала. CALL возвращается обычно, его результаты страницы не предполагаются. Записи помощников, CPU-стека, IRQ, продолжений вне файла и изменённых инструкций не включены.',
        all_D3D_indirect_writes_exhausted=False, assembly_executed=False, native_execution=False)
    (reports / 'PreviewFaceAndClassifierWritePagesInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(instructions=report['original_instructions_physically_checked'],
                         stores=report['indirect_store_sites'], pages=['C8', 'C6'])))
    return report


def inspect_main_mask_window_writers(main, current):
    """Различает генератор таблицы и двусторонний перенос окна #8C00."""
    from CheckMusic import Simulator

    restore = bytes.fromhex('D9 3E 1F ED 79 D9 21 00 DB 11 00 60 01 00 20 ED B0 11 00 8C 01 00 05 ED B0')
    save = bytes.fromhex('01 FD 7F 3E 1F ED 79 D9 21 00 60 11 00 DB 01 00 20 ED B0 21 00 8C 01 00 05 ED B0')
    origin = 0x6000
    assert main[0x9FB1 - origin:0x9FC9 + 1 - origin] == restore
    assert main[0xA070 - origin:0xA08A + 1 - origin] == save
    assert main[0x293:0x2D3] == bytes.fromhex(
        '21 00 8C AF 5F 57 77 24 36 F0 25 2C 72 24 77 25 08 E5 D5 11 E9 74 '
        '4D CB 39 CB 1A AF 21 AA B8 D9 67 6F 06 10 D9 29 8F ED 52 99 30 02 '
        '19 89 D9 3F CB 15 CB 14 10 EE D1 08 19 88 EB E1 2C 20 CD C9')
    outcomes = []
    for input_b in (0, 1, 0x80, 0xFF):
        memory = bytearray(65536)
        memory[origin:origin + len(main)] = main
        memory[0x5FFE:0x6000] = b'\xFF\x3F'
        simulator = Simulator(memory, {'PC': 0x6293, 'SP': 0x5FFE, 'BC': input_b << 8})
        simulator.run(0x6293, 0x3FFF)
        expected = bytearray(512)
        expected[0x100] = 0xF0
        total = 0
        for index in range(1, 256):
            expected[index] = (total >> 8) & 0xFF
            expected[0x100 + index] = total >> 16
            quotient = (0xB8AA << 16) // ((index << 15) + 0x3AE9)
            total = (total + quotient) & 0xFFFFFF
        assert memory[0x8C00:0x8E00] == expected and expected != current
        outcomes.append(dict(input_B=input_b, table_sha256=sha256(expected).hexdigest(),
                             different_bytes_from_mask_table=sum(a != b for a, b in zip(expected, current, strict=True))))
    return dict(generated_window=dict(entry=0x6293, formula_profiles=outcomes, bytes=512),
                bank7_copy=dict(page_value=0x1F, saved_fixed_start=0x8C00, saved_bank_window_start=0xFB00,
                                bytes=0x500, restore_LDIR=0x9FC8, save_LDIR=0xA089),
                bank7_saved_contents_or_runtime_path_to_page_proved=False)


def inspect_page_mask_bindings(current):
    """Сопоставляет физические базы масок PAGE, MAIN, SPACE и D3D."""
    from zipfile import ZipFile
    from CheckActionArchivedFileEnd import read_space_file
    from CheckActionLogRatio import compare_archive_table_path
    from CheckMissionOfferArchivePresence import iter_packed_streams
    from CheckStationFlightCycle import payload

    archive_dir = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    editions = []
    for name, member, page_offset, main_offset in (
        ('ArchiveAwakenAuthor.zip', 'AWAKEN_D.SCL', 0x21236, 0x24636),
        ('ArchiveCity53.zip', 'CITY53.SCL', 0x324F1, 0x358F1),
    ):
        with ZipFile(archive_dir / name) as archive:
            image = archive.read(member)
        selected = {offset: stream for offset, codec, stream in iter_packed_streams(image)
                    if offset in (page_offset, main_offset) and codec == 'HR'}
        page, main = selected[page_offset], selected[main_offset]
        for offset, header in ((page_offset, b'PAGE    C\x00\xC0\x3A\x35'),
                               (main_offset, b'SPACE   C\x00\x60\x88\x9F')):
            end = offset + int.from_bytes(image[offset + 4:offset + 6], 'little')
            assert image[end:end + 13] == header
        editions.append(dict(member=member, page_offset=page_offset, main_offset=main_offset,
                             page_sha256=sha256(page).hexdigest(), main_sha256=sha256(main).hexdigest()))
    assert len({(row['page_sha256'], row['main_sha256']) for row in editions}) == 1
    assert (len(page), len(main)) == (0x353A, 0x9F88)
    assert page[0x1A71:0x1A82] == bytes.fromhex('16 D6 26 8C 3A 30 D7 ED 73 6A D7 31 E0 FF C3 2B D7')
    assert main[0x7C71:0x7C82] == bytes.fromhex('16 D8 26 98 3A 30 D9 ED 73 6A D9 31 E0 FF C3 2B D9')
    assert payload(6)[0x14CE:0x14DF] == bytes.fromhex('16 D1 26 C0 3A 3F D2 ED 73 7E D2 31 E0 FF C3 3A D2')
    page_edge = bytes.fromhex('DD 7D 6F DD 7C 4F FD 94 30 0B 07 5F 0A A6 2C B6')
    assert page[0x173B:0x174B] == main[0x792B + 0x10:0x792B + 0x20] == page_edge
    assert main[0x2C00:0x2E00] == bytes(512)
    assert main[0x3800:0x3A00] == current and current not in page
    space, _ = read_space_file(archive_dir / 'ArchiveAwakenSpace.zip')
    assert space[0x2C00:0x2E00] == current
    return dict(editions=editions, first_page_setup=[
        dict(region='PAGE.C', pc=0xDA73, mask_base=0x8C00, next_pc=0xD72B),
        dict(region='MAIN', pc=0xDC73, mask_base=0x9800, next_pc=0xD92B),
        dict(region='D3D', pc=0xD4D0, mask_base=0xC000, next_pc=0xD23A)],
        main_at_8C00_zero_bytes=512, main_full_masks_address=0x9800,
        separate_SPACE_SCL_full_masks_address=0x8C00, full_mask_block_in_PAGE=False,
        main_fixed_window_writers=inspect_main_mask_window_writers(main, current),
        log_table_consumers=[
            dict(region='MAIN', **compare_archive_table_path(main, 0x6000, 0x6293, 0x6259, 0xD529, 0x8C, 0x91)),
            dict(region='PAGE.C', **compare_archive_table_path(page, 0xC000, 0xE79C, 0xE762, 0xD2A0, 0x96, 0x95))],
        observed_runtime_RAM_binding=False)


def inspect_s3d_mask_pages(archived_disk, current):
    """Архивные маски S3D.C до перехода к D9000.dat."""
    from CheckControlsArchivedHyperEffect import read_entry
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import get_registers

    origin, old, _ = read_entry(archived_disk, b'S3D.C   C')
    assert origin == 0xC000 and len(old) == 0x3F17
    masks = old[:512]
    expected = bytearray()
    regular_patterns = ((0, 0x88, 0xAA, 0xEE, 0xFF), (0, 0x22, 0x55, 0xBB, 0xFF))
    for patterns in regular_patterns:
        for phase in range(8):
            left = 0xFF ^ (0xFF >> phase)
            right = left ^ 0xFF
            for keep in (left, right):
                for pattern in patterns:
                    expected.extend((keep, pattern & (0xFF ^ keep)))
                expected.extend(b'\x00\xff' * 3)
    assert masks == expected
    assert old[0x10AD:0x10B3] == bytes.fromhex('26C0ED7364CD')
    assert old[0x0D3C:0x0D41] == bytes.fromhex('0AA62CB602')
    assert old[0x0D48:0x0D56] == bytes.fromhex('7EFD5D6BB62C5F2FA66F0AA3B502')

    memory = bytearray(65536)
    memory[origin:origin + len(old)] = old
    cpu = Simulator(memory)
    separate_cases = shared_cases = 0
    screen = 0x4800
    for page in (0xC0, 0xC1):
        for phase in range(8):
            for mode in range(5, 8):
                left = (page << 8) + phase * 32 + 2 * mode
                cpu.registers[:] = get_registers(dict(BC=screen, HL=left), None, False)
                initial = cpu.registers[:]
                for value in range(256):
                    memory[screen] = value
                    cpu.registers[:] = initial
                    cpu.run(start=0xCD3C, stop=0xCD41)
                    assert memory[screen] == 0xFF
                    separate_cases += 1
                for right_phase in range(8):
                    right = right_phase * 32 + 16 + 2 * mode
                    cpu.registers[:] = get_registers(dict(BC=screen, HL=left, IY=right), None, False)
                    initial = cpu.registers[:]
                    for value in range(256):
                        memory[screen] = value
                        cpu.registers[:] = initial
                        cpu.run(start=0xCD48, stop=0xCD56)
                        assert memory[screen] == 0xFF
                        shared_cases += 1
    assert memory[origin:origin + len(old)] == old
    extra = {offset for offset in range(len(masks)) if offset % 16 >= 10}
    changed = {offset for offset, (before, after) in enumerate(zip(masks, current, strict=True)) if before != after}
    assert len(changed & extra) == 127 and len(changed - extra) == 150
    return dict(file='awk2.trd:S3D.C', origin=origin, sha256=sha256(old).hexdigest(),
                mask_pages_sha256=sha256(masks).hexdigest(), regular_pairs=160,
                follows_geometrical_storage_formula=True, extra_pairs=96, extra_pair_hex='00ff',
                extra_pair_data_difference_bytes=len(changed & extra), regular_difference_bytes=len(changed - extra),
                page_setup=0xD0AD, separate_left_cases=separate_cases, shared_cases=shared_cases,
                original_indices_5_6_7_reachable_in_archive_game_proved=False,
                current_authored_choice_of_extra_indices_proved=False)


def inspect_archived_mask_images():
    """Происхождение полного блока D9000, различия архивных редакций не исправляют оригинал."""
    from zipfile import ZipFile
    from ArchivedSourceInventory import ARCHIVE,load_sources
    archive_hash=sha256(ARCHIVE.read_bytes()).hexdigest()
    assert archive_hash=='d3a9efb3b7d4dbd9a2c44f5ed4d43801723a2a9f6393e7266c7ebb57c6c3647b'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    current=disk[entries[6]['offset']:entries[6]['offset']+512]
    assert current==disk[entries[17]['offset']+0x2C00:entries[17]['offset']+0x2E00]
    regular={offset for offset in range(512) if offset%16<10}
    extra=set(range(512))-regular
    assert len(regular)==320 and len(extra)==192
    images=[];plus=None
    with ZipFile(ARCHIVE) as archive:
        s3d_masks = inspect_s3d_mask_pages(archive.read('awk2.trd'), current)
        for member in archive.namelist():
            if not member.lower().endswith('.trd'):continue
            archived_disk=archive.read(member)
            for slot in range(128):
                header=archived_disk[slot*16:(slot+1)*16]
                if b'9000' not in header[:8]:continue
                length=int.from_bytes(header[11:13],'little')
                start=(header[15]*16+header[14])*256
                raw=archived_disk[start:start+length]
                assert len(raw)==512
                differences={offset for offset in range(512) if raw[offset]!=current[offset]}
                images.append(dict(member=member,slot=slot,catalog_header_hex=header.hex(),
                    sha256=sha256(raw).hexdigest(),different_bytes=len(differences),
                    regular_differences=len(differences & regular),extra_differences=len(differences & extra),
                    extra_nonzero_bytes=sum(raw[offset]!=0 for offset in extra)))
                if member=='awk2.trd' and slot==30:plus=raw
    exact=[(row['member'],row['slot']) for row in images if row['different_bytes']==0]
    assert exact==[('awk1.trd',9),('awk6.trd',20)] and len(images)==5
    assert plus is not None and all(plus[offset]==current[offset] for offset in regular)
    assert all(plus[offset]==0 for offset in extra)
    assert sum(current[offset]!=0 for offset in extra)==79
    sources,_,_=load_sources(ARCHIVE)
    source=next(row for row in sources if row['member']=='awk1.trd' and row['slot']==49)
    lines=source['content'].split(b'\r')
    assert lines[4]==b'\x06\x8c\x05m"D9000.dat"'
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],archive_sha256=archive_hash,
        current_mask_sha256=sha256(current).hexdigest(),current_D3D_and_ACTION_pages_identical=True,
        mask_bytes=512,regular_mode_bytes=320,extra_mode_bytes=192,original_extra_nonzero_bytes=79,
        archived_images=images,source_include=dict(member=source['member'],slot=source['slot'],
            line=5,raw_line_hex=lines[4].hex(),source_sha256=sha256(source['content']).hexdigest()),
        archived_page_bindings=inspect_page_mask_bindings(current),
        archived_S3D_mask_pages=s3d_masks,
        plus_variant_preserves_all_regular_bytes=True,plus_variant_has_all_extra_bytes_zero=True,
        plus_variant_applied_to_current_project=False,extra_byte_original_purpose_proved=False,
        global_extra_mode_unusedness_proved=False,assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/PreviewArchivedMaskImagesInspection.json').write_text(
        json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('D9000.dat совпал побайтно, D9000+ сохраняет 320 регулярных байтов и обнуляет 192 дополнительных.')
    return report


def inspect_archived_mask_inverter():
    """Числовая модель авторского INVTAB3D и полное совпадение двух архивных образов."""
    from zipfile import ZipFile
    from ArchivedSourceInventory import ARCHIVE,load_sources
    digest=sha256(ARCHIVE.read_bytes()).hexdigest()
    assert digest=='d3a9efb3b7d4dbd9a2c44f5ed4d43801723a2a9f6393e7266c7ebb57c6c3647b'
    with ZipFile(ARCHIVE) as archive:
        def read(member,slot):
            disk=archive.read(member);header=disk[slot*16:(slot+1)*16]
            start=(header[15]*16+header[14])*256
            return disk[start:start+int.from_bytes(header[11:13],'little')]
        source_image=read('awk2.trd',30)
        expected=read('awk2.trd',31)
        second_copy=read('awk4.trd',26)
    assert len(source_image)==len(expected)==512 and expected==second_copy
    sources,_,_=load_sources(ARCHIVE)
    source=next(row for row in sources if row['member']=='awk4.trd' and row['slot']==45)
    lines=[line.strip().decode('ascii') for line in source['content'].split(b'\r')[1:] if line.strip()]
    assert lines==['ORG #8000','LD HL,#9000','LD B,#80','M1',
        'LD A,(HL):CPL:LD C,A:INC L','LD A,(HL):CPL:AND C:LD (HL),A',
        'DEC L:INC H','LD A,(HL):CPL:LD C,A:INC L',
        'LD A,(HL):CPL:AND C:LD (HL),A','INC L:DEC H','DJNZ M1','RET',
        'ORG #9000','INCB "D9000+"']
    # Независимая формула каждой пары, первый байт сохраняется.
    wanted=bytearray(source_image)
    for offset in range(0,512,2):wanted[offset+1]=(~source_image[offset+1]) & (~source_image[offset]) & 255
    # Адресный проход исходного алгоритма, INC L не переносит бит в H.
    actual=bytearray(source_image);h,l=0x90,0;writes=[]
    for _ in range(128):
        for page in (0x90,0x91):
            assert h==page
            offset=((h<<8)|l)-0x9000
            keep_complement=actual[offset]^255
            l=(l+1)&255
            address=(h<<8)|l
            offset=address-0x9000
            actual[offset]=(actual[offset]^255)&keep_complement
            writes.append(address)
            if page==0x90:l=(l-1)&255;h=(h+1)&255
            else:l=(l+1)&255;h=(h-1)&255
    assert actual==wanted==expected and (h,l)==(0x90,0)
    assert set(writes)==set(range(0x9001,0x9200,2)) and len(writes)==256
    assert all(expected[offset:offset+2]==b'\x00\xff' for offset in range(0,512,2) if offset%16>=10)
    report=dict(passed=True,archive_sha256=digest,
        inverter_source=dict(member=source['member'],slot=source['slot'],name=source['name'],
                             sha256=sha256(source['content']).hexdigest(),source_lines=lines),
        input_image=dict(member='awk2.trd',slot=30,sha256=sha256(source_image).hexdigest()),
        output_image=dict(member='awk2.trd',slot=31,sha256=sha256(expected).hexdigest()),
        same_output_copy=dict(member='awk4.trd',slot=26),processed_pairs=256,
        write_addresses_in_source_order=writes,first_pair_byte_preserved=True,
        pair_formula='OrNew = (OrOld XOR FF) AND (AndOld XOR FF)',
        full_512_byte_output_matches=True,all_extra_pairs_in_output_are_00_FF=True,
        numeric_source_model_executed=True,compiled_Z80_utility_executed=False,
        historical_execution_of_utility_proved=False,current_D9000_dat_generated_by_this_utility_proved=False,
        current_game_bytes_changed=False,assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/PreviewArchivedMaskInverterInspection.json').write_text(
        json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('INVTAB3D, 256 пар, результат всех 512 байтов совпал с двумя архивными D9000.C.')
    return report


def inspect_archived_extra_pattern_occurrences():
    """Совпадения характерных дополнительных последовательностей во всех байтах шести TRD."""
    from zipfile import ZipFile
    from ArchivedSourceInventory import ARCHIVE
    archive_hash=sha256(ARCHIVE.read_bytes()).hexdigest()
    assert archive_hash=='d3a9efb3b7d4dbd9a2c44f5ed4d43801723a2a9f6393e7266c7ebb57c6c3647b'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entry=next(row for row in manifest['entries'] if row['slot']==6)
    block=disk[entry['offset']:entry['offset']+512]
    patterns=[(offset,block[offset:offset+6]) for offset in range(10,256,16)
              if sum(value!=0 for value in block[offset:offset+6])>=4]
    assert len(patterns)==13 and len({raw for _,raw in patterns})==13
    copies=[];other=[];counts=[]
    with ZipFile(ARCHIVE) as archive:
        for member in archive.namelist():
            if not member.lower().endswith('.trd'):continue
            data=archive.read(member);starts=set();hits=0
            for offset,pattern in patterns:
                position=data.find(pattern)
                while position>=0:
                    hits+=1;start=position-offset
                    if start>=0 and data[start:start+512]==block:starts.add(start)
                    else:other.append(dict(member=member,disk_offset=position,pattern_offset=offset))
                    position=data.find(pattern,position+1)
            counts.append(dict(member=member,bytes_scanned=len(data),pattern_hits=hits,whole_mask_copies=len(starts)))
            for start in sorted(starts):
                owners=[]
                for slot in range(128):
                    header=data[slot*16:(slot+1)*16]
                    if header[0]==0:continue
                    first=(header[15]*16+header[14])*256
                    length=int.from_bytes(header[11:13],'little')
                    if first<=start and start+512<=first+length:
                        owners.append(dict(slot=slot,name=header[:8].decode('cp866'),type=chr(header[8]),
                                           deleted=header[0]==1,file_offset=start-first))
                assert owners
                copies.append(dict(member=member,disk_offset=start,owners=owners))
    assert len(counts)==6 and len(copies)==5 and sum(row['pattern_hits'] for row in counts)==65 and not other
    report=dict(passed=True,archive_sha256=archive_hash,original_disk_sha256=manifest['sha256'],
        current_mask_sha256=sha256(block).hexdigest(),patterns=[dict(offset=o,hex=p.hex()) for o,p in patterns],
        raw_TRD_scans=counts,whole_mask_copies=copies,matches_outside_whole_mask_copies=other,
        deleted_catalogue_owners_included=True,all_192_extra_bytes_searched_as_patterns=False,
        six_byte_words_interpreted_as_addresses=False,extra_byte_original_purpose_proved=False,
        current_game_consumer_graph_proved=False,assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/PreviewArchivedExtraPatternOccurrencesInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(copies,ensure_ascii=False,indent=2))
    return report


def inspect_extra_mask_word_sequence():
    """Поиск ряда первых слов дополнительных пар при разных шагах записи."""
    from zipfile import ZipFile
    from CheckMissionOfferArchivePresence import find_all, iter_packed_streams
    from CheckStationFlightCycle import DISK, payload

    block = payload(6)[:512]
    offsets = range(0x0A, 0xDA, 0x10)
    words = [block[offset:offset + 2] for offset in offsets]
    values = [int.from_bytes(word, 'little') for word in words]
    physical_records = [block[offset:offset + 6] for offset in offsets]
    assert len(set(physical_records)) == len(physical_records) == 13
    triples = [tuple(int.from_bytes(record[index:index + 2], 'little') for index in (0, 2, 4))
               for record in physical_records]
    assert [middle for _, middle, _ in triples] == [0x4000] * 3 + [0xC000] * 6 + [0x4000] * 4
    assert [last for _, _, last in triples[3:9]] == [0x9CA8, 0x9CAC, 0x9CB4] * 2
    assert block[0xDA:0xE0] == bytes.fromhex('FFFF00000000')
    grid_indices = (0, 10, 20, 1, 6, 11, 15, 18, 23)
    assert values[:9] == [0x7390 + 90 * index for index in grid_indices]
    assert all((value - 0x7390) % 90 for value in values[9:])
    pattern = words[:len(grid_indices)]

    def scan(data):
        for start in find_all(data, pattern[0]):
            for stride in range(2, 65):
                if all(data[start + stride * index:start + stride * index + 2] == word
                       for index, word in enumerate(pattern[1:], 1)):
                    yield start, stride

    word_set = set(pattern)

    def scan_permuted(data):
        # Опорное слово может стоять на любом из девяти мест.
        for anchor in find_all(data, pattern[0]):
            for stride in range(2, 65):
                for index in range(len(pattern)):
                    start = anchor - stride * index
                    end = start + stride * (len(pattern) - 1) + 2
                    if start < 0 or end > len(data) or data[start:start + 2] not in word_set:
                        continue
                    words = [data[position:position + 2] for position in range(start, end - 1, stride)]
                    if set(words) == word_set:
                        yield start, stride

    controls = []
    for stride in (2, 6, 16, 64):
        sample = b''.join(word + b'\xA5' * (stride - 2) for word in pattern)
        assert list(scan(sample)) == [(0, stride)]
        changed = bytearray(sample)
        changed[stride * 4] ^= 1
        assert not list(scan(changed))
        controls.append(stride)
    reordered = b'\xA5'.join(reversed(physical_records))
    for index, record in enumerate(reversed(physical_records)):
        assert list(find_all(reordered, record)) == [index * 7]
    assert not list(scan(reordered))
    permuted_sample = b''.join(word + b'\x31' * 5 for word in reversed(pattern))
    assert list(scan_permuted(permuted_sample)) == [(0, 7)]
    assert not list(scan(permuted_sample))
    changed = bytearray(permuted_sample)
    changed[14:16] = changed[7:9]
    assert not list(scan_permuted(bytes(changed)))

    images = [('original.trd', DISK)]
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    for path in sorted(archives.glob('*.zip')):
        with ZipFile(path) as archive:
            images.extend((name, archive.read(name)) for name in archive.namelist()
                          if name.lower().endswith(('.trd', '.scl')))
    matches = []
    permuted_matches = []
    record_matches = []
    packed_streams = 0
    for name, image in images:
        for offset, codec, data in [(None, None, image), *iter_packed_streams(image)]:
            packed_streams += codec is not None
            for start, stride in scan(data):
                assert stride == 16 and start >= 10 and data[start - 10:start + 502] == block
                matches.append(dict(member=name, packed_offset=offset, codec=codec,
                                    word_sequence_offset=start, stride=stride))
            for start, stride in scan_permuted(data):
                permuted_matches.append(dict(member=name, packed_offset=offset, codec=codec,
                                             word_sequence_offset=start, stride=stride))
            for record_offset, record in zip(offsets, physical_records, strict=True):
                for position in find_all(data, record):
                    block_start = position - record_offset
                    record_matches.append(dict(member=name, packed_offset=offset, codec=codec,
                                               record_offset=record_offset, position=position,
                                               full_mask_block=block_start >= 0
                                               and data[block_start:block_start + 512] == block))
    assert (len(images), packed_streams, len(matches)) == (12, 144, 16)
    assert permuted_matches == matches, permuted_matches
    assert record_matches and all(match['full_mask_block'] for match in record_matches)
    assert len(record_matches) == len(matches) * len(physical_records)
    report = dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                  mask_sha256=sha256(block).hexdigest(), first_word_offsets=list(offsets),
                  first_word_values=values, grid_base=0x7390, grid_step=90,
                  grid_indices=grid_indices, images=len(images), decoded_streams=packed_streams,
                  searched_strides=[2, 64], positive_and_negative_controls=controls,
                  matches=matches, match_outside_full_mask_block=False,
                  any_order_search=dict(match_count=len(permuted_matches),
                      matches_identical_to_ordered_search=True,
                      reversed_stride_seven_control_passed=True, duplicate_word_control_rejected=True),
                  three_word_fragments=[
                      dict(offset=offset, bytes_hex=record.hex(), words=fields)
                      for offset, record, fields in zip(offsets, physical_records, triples, strict=True)],
                  following_six_bytes=dict(offset=0xDA, hex=block[0xDA:0xE0].hex()),
                  full_six_byte_fragment_occurrences=record_matches,
                  reordered_noncontiguous_fragments_control_passed=True,
                  complete_fragment_matches_outside_mask_copy=False,
                  word_semantics_established=False, assembly_executed=False)
    (ROOT / 'Tools/Disasm/Reports/PreviewExtraMaskWordSequenceInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return report


def inspect_extra_mask_word_operands():
    """Девять слов с общим шагом и их буквальные совпадения в исходном коде."""
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    mask_offset = entries[6]['offset']
    positions = range(0x0A, 0x9A, 0x10)
    words = [int.from_bytes(disk[mask_offset + offset:mask_offset + offset + 2], 'little')
             for offset in positions]
    assert words == [0x7390 + 90 * index for index in (0, 10, 20, 1, 6, 11, 15, 18, 23)]
    extra_words = {}
    fillers = {0, 0xFFFF, 0x4000, 0xC000}
    for half in range(0, 512, 16):
        for offset in range(half + 10, half + 16, 2):
            value = int.from_bytes(disk[mask_offset + offset:mask_offset + offset + 2], 'little')
            if value not in fillers:
                extra_words.setdefault(value, []).append(offset)
    assert len(extra_words) == 29

    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    matches = []
    checked = 0
    for region in flow:
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked += 1
            operands = {int(word, 16) for word in re.findall(r'#([0-9A-Fa-f]{4})\b', row['operation'])}
            for value in sorted(operands.intersection(extra_words)):
                matches.append(dict(region=region['name'], PC=row['address'], operand=value,
                                    instruction=row['operation'], original_disk_offset=offset, hex=raw.hex(),
                                    mask_word_offsets=extra_words[value]))

    assert [(row['region'], row['PC'], row['instruction']) for row in matches] == [
        ('Station', 0x633A, 'LD HL,#C900'), ('Station', 0x78A3, 'LD HL,#78D6'),
        ('Station', 0x79E1, 'JR Z,#79E4'), ('Text', 0xC1CF, 'CALL #C900'),
        ('Text', 0xC296, 'CALL #C900'), ('Controls', 0xD8E5, 'JR NC,#D8F0')]
    symbols = json.loads((reports / 'Symbols.json').read_bytes())
    declarations = (ROOT / 'Includes/Variables/Include.inc').read_text(encoding='utf-8')
    row_high = re.search(r'^ +module PreviewLineTable\nRowHigh +equ #([0-9A-F]{4})\b', declarations, re.M)
    assert row_high
    symbols['PreviewLineTable.RowHigh'] = int(row_high[1], 16)
    roles = (
        ('PreviewLineTable.RowHigh', 'screen_row_address_table'),
        ('Station.UpdateVariantPanel.Entry', 'periodic_variant_panel_callback'),
        ('Station.ConfirmShipModelTrade.SelectCategory', 'ship_trade_category_branch'),
        ('Text.GetEquipIndex.Entry', 'equipment_index_reader'),
        ('Text.GetEquipIndex.Entry', 'equipment_index_reader'),
        ('Controls.RightClippedCircleCore.Entry.PushSpan', 'circle_byte_span'),
    )
    for row, (symbol, role) in zip(matches, roles):
        assert symbols[symbol] == row['operand']
        row.update(target=symbol, target_role=role)

    code_positions = {}
    for name in ('Station', 'Action'):
        region = next(region for region in flow if region['name'] == name)
        owners = {}
        for instruction in region['instructions']:
            start = instruction['address']
            size = len(bytes.fromhex(instruction['hex']))
            for value in words:
                if start <= value < start + size:
                    assert value not in owners
                    owners[value] = dict(word=value, instruction_address=start, offset_in_instruction=value - start,
                                         operation=instruction['operation'], slot=instruction['slot'],
                                         file_offset=instruction['offset'], instruction_hex=instruction['hex'])
        assert set(owners) == set(words)
        assert any(row['offset_in_instruction'] > 0 for row in owners.values())
        code_positions[name] = [owners[value] for value in words]

    report = dict(passed=True, original_disk_sha256=manifest['sha256'], original_instructions_checked=checked,
                  mask_offsets=list(positions), words=words,
                  matches=[row for row in matches if row['operand'] in words],
                  fixed_address_code_positions=code_positions,
                  full_additional_word_scope=dict(excluded_values=sorted(fillers),
                     word_positions=extra_words, matches=matches),
                  D3D_immediate_matches=sum(row['region'] == 'D3D' for row in matches),
                  computed_targets_not_excluded=True,
                  word_semantics_established=False, assembly_executed=False, native_execution=False)
    (reports / 'PreviewExtraMaskWordOperandsInspection.json').write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report


def main():
    memory, simulator, initial = context()
    raw = (ROOT / 'Tools/Disasm/Extracted/Active/06_D3D.C.bin').read_bytes()[:512]
    assert bytes(memory[0xC000:0xC200]) == raw

    def mask(parity, column, mode, right):
        offset = parity * 256 + (column & 7) * 32 + mode * 2 + 16 * right
        return tuple(raw[offset:offset + 2])

    for parity in range(2):
        for mode, (first, delta) in enumerate(PATTERNS[:5]):
            pattern = first ^ (delta if parity else 0)
            for column in range(8):
                assert mask(parity, column, mode, False) == (
                    (255 << (8 - column)) & 255, pattern & (255 >> column))
                assert mask(parity, column, mode, True) == (
                    255 >> column, pattern & ((255 << (8 - column)) & 255))

    # У каждого бита три возможных действия: сбросить, оставить или установить.
    # Для общего байта сведены только допустимые пары фаз левого и правого края.
    edge_effects = Counter()
    for parity in range(2):
        for mode in range(8):
            for left_phase in range(8):
                left_keep, left_set = mask(parity, left_phase, mode, False)
                right_keep, right_set = mask(parity, left_phase, mode, True)
                left_outside = (255 << (8 - left_phase)) & 255
                right_outside = 255 >> left_phase
                for kind, keep, set_bits, outside in (
                        ('left', left_keep, left_set, left_outside),
                        ('right', right_keep, right_set, right_outside)):
                    edge_effects[mode, kind, 'cases'] += 1
                    edge_effects[mode, kind, 'outside_set_bits'] += (outside & set_bits).bit_count()
                    edge_effects[mode, kind, 'outside_clear_bits'] += (outside & ~(keep | set_bits)).bit_count()
                for right_phase in range(left_phase, 8):
                    right_keep, right_set = mask(parity, right_phase, mode, True)
                    keep = left_keep | right_keep
                    set_bits = right_set & ~keep
                    outside = left_outside | (255 >> right_phase)
                    edge_effects[mode, 'shared', 'cases'] += 1
                    edge_effects[mode, 'shared', 'outside_set_bits'] += (outside & set_bits).bit_count()
                    edge_effects[mode, 'shared', 'outside_clear_bits'] += (outside & ~(keep | set_bits)).bit_count()
    assert all(not edge_effects[mode, kind, name] for mode in range(5)
               for kind in ('left', 'right', 'shared') for name in ('outside_set_bits', 'outside_clear_bits'))

    cases = 0
    effects_outside_span = 0
    for mode, (first, delta) in enumerate(PATTERNS):
        for left_phase in range(8):
            for right_phase in range(8):
                for same in (False, True):
                    if same and right_phase < left_phase:
                        continue
                    left = 16 + left_phase
                    right = (16 if same else 40) + right_phase
                    vertices = ((3, left), (3, right), (5, right), (5, left))
                    for pattern_seed in (0, 255, 85):
                        before = bytes((pattern_seed,)) * 6144
                        expected = bytearray(before)
                        for parity in range(2):
                            y = 3 + parity
                            low = address(y, left) - 0x4000
                            high = address(y, right) - 0x4000
                            left_keep, left_set = mask(parity, left, mode, False)
                            right_keep, right_set = mask(parity, right, mode, True)
                            pattern = first ^ (delta if parity else 0)
                            if same:
                                keep = left_keep | right_keep
                                expected[low] = (before[low] & keep) | (right_set & ~keep)
                            else:
                                expected[low] = (before[low] & left_keep) | left_set
                                expected[low + 1:high] = bytes((pattern,)) * (high - low - 1)
                                expected[high] = (before[high] & right_keep) | right_set
                            for column in range((left // 8) * 8, (right // 8 + 1) * 8):
                                if left <= column < right:
                                    continue
                                pointer = address(y, column) - 0x4000
                                if (before[pointer] ^ expected[pointer]) & (128 >> (column & 7)):
                                    assert mode >= 5
                                    effects_outside_span += 1
                        memory.recording = False
                        memory[0x4000:0x5800] = before
                        execute(memory, simulator, initial, vertices, mode)
                        assert bytes(memory[0x4000:0x5800]) == expected, (mode, left, right, pattern_seed)
                        cases += 1
    assert cases == 2400 and effects_outside_span > 0
    report = dict(passed=True, cases=cases, literal_pairs=256, regular_pairs=160, irregular_pairs=96,
                  all_mode_indices_and_edge_pixel_phases=True, both_mask_pages_per_contour=True,
                  same_byte_and_separate_edges=True, changed_bits_outside_span=effects_outside_span,
                  outside_span_by_mode=[dict(mode=mode, edge=kind, cases=edge_effects[mode, kind, 'cases'],
                     force_set=edge_effects[mode, kind, 'outside_set_bits'],
                     force_clear=edge_effects[mode, kind, 'outside_clear_bits'])
                     for mode in range(8) for kind in ('left', 'right', 'shared')],
                  original_bitmap_and_literal_masks_agree=True, normal_game_use_of_modes_5_to_7_proved=False,
                  assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/PreviewEdgeMaskPagesVerification.json').write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
