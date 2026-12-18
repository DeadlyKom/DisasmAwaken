"""Позиции записи KARTA и граница цикла смещений StoredMapOrder.

Документация: ../../../Docs/SecondaryPointOrder.md#косвенные-писатели-layout
"""
from collections import Counter, deque
from hashlib import sha256
import inspect as python_inspect
import json
from pathlib import Path
import re

from InspectInterfaceFlagAccessors import memory_store_kind
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from CheckMapCharacterTextIdentity import constant_HL_candidates

ROOT = Path(__file__).resolve().parents[3]


def inspect_layout_address_operands(flow, functions, entries, disk):
    fixed = {0x9970,0x9CF2}
    assert 0x9BBD+(0x9970-0x983B)==0x9CF2
    targets = fixed|{address+0x4000 for address in fixed}
    candidates = []
    checked = 0
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)] == raw
            checked += 1
            operand = absolute_operand(raw)
            if operand is None:
                continue
            mode,address,width = operand
            if targets.intersection((address+i)&0xFFFF for i in range(width or 2)):
                candidates.append(dict(region=group['name'],PC=row['address'],operation=row['operation'],mode=mode,target=address))
    assert [(row['region'],row['PC'],row['mode'],row['target']) for row in candidates]==[
        ('Map',0xC143,'immediate_word',0x9970),('Map',0xCA2E,'read',0x9970),('Map',0xCA34,'write',0x9970)]

    bases = {(address-displacement)&0xFFFF for address in targets for displacement in range(-128,128)}
    prefixes = {pair:constant_HL_candidates(flow,functions,bases,observed_pair=pair)['candidates']
                for pair in ('IX','IY')}
    assert not prefixes['IY']
    assert [(row['region'],row['instruction_prefix'][-1]['address'],row['value']) for row in prefixes['IX']]==[
        ('Map',0xC0F9,0x997B),('Map',0xC40F,0x9905),('Map',0xC7EA,0x9938),
        ('Action',0x6F1D,0x9D4C),('Controls',0xDA3A,0xD990)]

    code = {(group['name'],row['address']):row['operation'] for group in flow for row in group['instructions']}
    assert [code['Action',pc] for pc in (0x6F1D,0x6F24,0x6F28,0x6F29,0x6F2B,0x6F2E,0x6F30,0x6F36)]==[
        'LD IX,#9D4C','LD L,#1C','DEC L','JR Z,#6F55','LD B,(IX+#00)','INC IX','INC IX','AND (IX-#01)']
    key_table = set(range(0x9D4C,0x9D4C+2*(0x1C-1)))
    assert not targets.intersection(key_table) and max(key_table)==0x9D81
    assert code['Controls',0xDA5F]=='LD A,(IX+#00)'
    return dict(original_instructions_checked=checked, station_and_Action_fixed_and_mirror_addresses=sorted(targets),
        direct_operand_candidates=candidates,signed_index_displacements=[-128,127],constant_index_prefixes=prefixes,
        Action_key_table=dict(address_interval=[min(key_table),max(key_table)],original_pair_stride=2,
                              requires_restored_IX_and_counter_at_callback_return=True),
        Controls_row_masks=dict(bank=1,first_row=0xD990,read_PC=0xDA5F),
        runtime_derived_index_bases_exhausted=False)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    code = {row['address']: row for group in flow if group['name'] == 'Map'
            for row in group['instructions']}
    targets = {0x9970, 0xD970}
    absolute = re.compile(r'LD \(#([0-9A-F]{4})\),(A|BC|DE|HL|SP|IX|IY)$')
    sites, direct_hits = [], []
    # Проверка всех размеченных инструкций KARTA по фактическому дисковому размещению.
    for pc, row in sorted(code.items()):
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        kind = memory_store_kind(raw)
        if kind:
            sites.append(dict(PC=pc, kind=kind, operation=row['operation']))
        if kind == 'absolute_data':
            match = absolute.fullmatch(row['operation'])
            assert match, row
            width = 1 if match[2] == 'A' else 2
            if {(int(match[1], 16) + i) & 65535 for i in range(width)} & targets:
                direct_hits.append(pc)
    assert direct_hits == [0xCA34]
    expected = {
        0xCA37: 'LD A,B', 0xCA38: 'AND A', 0xCA39: 'RET Z',
        0xCA3A: 'LD HL,#9971', 0xCA3D: 'XOR A', 0xCA3E: 'LD (HL),A',
        0xCA3F: 'INC HL', 0xCA40: 'ADD A,#05', 0xCA42: 'DJNZ #CA3E', 0xCA44: 'RET'}
    assert all(code[pc]['operation'] == operation for pc, operation in expected.items())
    # Расчёт адресов всех записей цикла для полного байтового диапазона счётчика.
    profiles = []
    for count in range(256):
        destinations = range(0x9971, 0x9971 + count)
        assert not targets.intersection(destinations)
        profiles.append(dict(count=count, writes=count,
            last_destination=None if not count else 0x9970 + count))
    indirect = [row for row in sites if row['kind'] in ('indirect_data', 'block_data', 'block_port_input')]
    excluded = [row for row in indirect if row['PC'] == 0xCA3E]
    assert len(excluded) == 1

    def sequence(start, operations, instruction_map=None):
        instruction_map = code if instruction_map is None else instruction_map
        for operation in operations:
            row = instruction_map[start]
            assert row['operation'] == operation, (start, row['operation'], operation)
            raw = bytes.fromhex(row['hex'])
            disk_offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[disk_offset:disk_offset + len(raw)] == raw
            start += len(bytes.fromhex(row['hex']))

    def function_sites(name):
        owners = [row for row in functions if row['region'] == 'Map'
                  and row['path'] == 'Source/Map/' + name + '.asm']
        assert len(owners) == 1
        owner = owners[0]
        return [row for row in indirect if code[row['PC']]['slot'] == owner['slot']
                and owner['offset'] <= code[row['PC']]['offset'] < owner['end_offset']]

    table_domains = []

    def table_domain(name, expected_sites, pages, conditions):
        rows = function_sites(name)
        assert {row['PC'] for row in rows} == set(expected_sites)
        addresses = {page * 256 + low for page in pages for low in range(256)}
        assert not targets.intersection(addresses)
        table_domains.append(dict(function=name, sites=rows, destination_pages=list(pages),
            destination_interval=[min(addresses), max(addresses)], assumptions=conditions))
        excluded.extend(rows)

    # Проверка реальных четырёх установок страниц перед прямым вызовом секторного построителя.
    for pc, page in ((0xC452, 0xF2), (0xC45A, 0xF3), (0xC462, 0xF5), (0xC46A, 0xF4)):
        sequence(pc, [f'LD HL,#{page:02X}00', 'CALL #C474'])
    sequence(0xC48D, ['EXX', 'LD (HL),A', 'INC L', 'EXX', 'LD A,D',
                      'EXX', 'LD (HL),A', 'INC L', 'JP NZ,#C47F'])
    table_domain('BuildMapSectorTable', [0xC48E, 0xC493], range(0xF2, 0xF6),
        ['Original quadrant caller loads HL=F200,F300,F500,F400 with L=0',
         'Generator works in the other EXX set, output H stays unchanged, only L advances',
         'Original code, correct EXX context and stack remain intact, no intervening IRQ'])

    # Проверка переключения четырёх выходных страниц экранных таблиц.
    sequence(0xC4B3, ['LD HL,#EE00', 'LD (HL),D', 'INC H', 'LD (HL),E', 'DEC H'])
    sequence(0xC4CB, ['INC L', 'JR NZ,#C4B6', 'INC H', 'INC H',
                      'LD A,#80', "EX AF,AF'", 'LD B,#08', 'LD (HL),A',
                      "EX AF,AF'", 'INC H', 'LD (HL),A', 'RRCA', 'DEC H'])
    table_domain('BuildMapScreenTables', [0xC4B6, 0xC4B8, 0xC4D5, 0xC4D8], range(0xEE, 0xF2),
        ['Normal entry and original loops, row pointer pages EE/EF and column pages F0/F1',
         'INC L wraps inside each page, original H and L remain intact across loop bodies'])

    # Проверка сохранения указателя F6xx четырьмя участками принятой видимой точки.
    sequence(0xC4EA, ['LD HL,#F600', 'EXX'])
    visible_sites = []
    for first, negate in ((0xC530, False), (0xC563, False), (0xC595, True), (0xC5D1, True)):
        prefix = ['LD (HL),A', 'INC L', "EX AF,AF'"]
        if negate:
            prefix.append('NEG')
        operations = prefix + ['LD (HL),A', 'EX DE,HL', 'LD HL,#FFFE', 'ADD HL,SP',
            'EX DE,HL', 'INC H', 'LD (HL),D', 'DEC L', 'LD (HL),E',
            'INC L', 'INC L', 'DEC H', 'EXX']
        sequence(first, operations)
        pc = first
        for operation in operations:
            if operation.startswith('LD (HL),'):
                visible_sites.append(pc)
            pc += len(bytes.fromhex(code[pc]['hex']))
    sequence(0xC5B0, ['EXX', 'INC H', 'INC L', 'LD (HL),#00'])
    visible_sites.append(0xC5B3)
    # Расчёт всех возможных младших указателей, оборачивание L не переносится в H.
    for low in range(256):
        destinations = {0xF600 + low, 0xF600 + ((low + 1) & 255),
                        0xF700 + low, 0xF700 + ((low + 1) & 255)}
        assert not targets.intersection(destinations)
    table_domain('BuildVisibleMapPoints', visible_sites, (0xF6, 0xF7),
        ['Normal entry initializes output HL=F600 before EXX, output pointer context is preserved',
         'Four accepted-point bodies restore output HL after SP-2 calculation and keep H=F6',
         'Pointer stores and final terminator temporarily use H=F7, byte L wraps without carry',
         'HALT wakeup, stack, original code and EXX context are valid, no register corruption by IRQ'])
    # Проверка двух ранних выходов и исходного начала последовательности преобразованных точек.
    sequence(0xD1AC, ['LD A,(DE)', 'AND #0F', 'RET Z', 'DEC A', 'RET Z',
                      'INC A', 'PUSH DE', 'LD DE,#F800'])
    chain_stores = [0xD1C0, 0xD1CA, 0xD1D5, 0xD1DF]
    assert [code[pc]['operation'] for pc in chain_stores] == ['LD (DE),A'] * 4
    assert [code[pc]['operation'] for pc in (0xD1C1, 0xD1CB, 0xD1D6, 0xD1E0, 0xD1E1)] == ['INC DE'] * 5
    sequence(0xD1E6, ["EX AF,AF'", 'DEC A', 'JP NZ,#D1B7'])
    chain_profiles = []
    for count in range(2, 16):
        destinations = {0xF800 + 5 * index + field for index in range(count) for field in range(4)}
        assert not targets.intersection(destinations)
        chain_profiles.append(dict(count=count, minimum=min(destinations), maximum=max(destinations)))
    table_domain('DrawMapPointChain', chain_stores, (0xF8,),
        ['Normal entry masks N with 0F, N=0 or 1 returns before stores, other counts are 2..15',
         'DE starts F800, each iteration writes four bytes and advances DE five times',
         'EX AF preserves iteration count, original code and working registers remain intact'])

    # Проверка страницы кодов отсечения, все продвижения выполняются только через L.
    sequence(0xD430, ['LD HL,#F801'])
    assert code[0xD47E]['operation'] == 'LD (HL),A'
    outcode_owner = next(row for row in functions if row['region'] == 'Map'
                         and row['path'] == 'Source/Map/BuildMapPointOutcodes.asm')
    outcode_operations = [row['operation'] for row in code.values()
        if outcode_owner['offset'] <= row['offset'] < outcode_owner['end_offset']
        and row['slot'] == outcode_owner['slot']]
    assert [operation for operation in outcode_operations
            if operation.startswith(('LD HL,', 'LD H,', 'INC H', 'DEC H', 'ADD HL,', 'EX DE,HL'))] == ['LD HL,#F801']
    table_domain('BuildMapPointOutcodes', [0xD47E], (0xF8,),
        ['Normal entry initializes H=F8, coordinate and code cursor changes use only L',
         'EXX restores the output register set after reading the header, code and registers remain intact'])

    # Проверка каждого фиксированного адреса флагов перед угловым SET.
    clip_rows = function_sites('MapClipCases')
    assert len(clip_rows) == 20
    ordered = sorted(code)
    allowed_tests = {f'BIT {bit},(HL)' for bit in range(4)}
    allowed_tests |= {f'JP NZ,#{address:04X}' for address in (0xDAB0, 0xDABB, 0xDAC6, 0xDAD1)}
    for row in clip_rows:
        index = ordered.index(row['PC'])
        prefix = [code[pc]['operation'] for pc in ordered[max(0, index - 4):index]]
        start = max(i for i, operation in enumerate(prefix) if operation == 'LD HL,#DE39')
        assert all(operation in allowed_tests for operation in prefix[start + 1:])
        assert re.fullmatch(r'SET [0-3],\(HL\)', row['operation'])
    table_domain('MapClipCases', [row['PC'] for row in clip_rows], (0xDE,),
        ['Each SET is reached through its checked LD HL,DE39 and non-modifying BIT/JP tests',
         'A taken conditional jump leaves the prefix, arbitrary entries after LD HL are excluded'])

    # Проверка пар записи в страницу F9, включая оборачивание байтового курсора.
    append_counts = dict(AppendTopClipIntersection=4, AppendBottomClipIntersection=4,
        AppendLeftClipIntersection=6, AppendRightClipIntersection=6, AppendSecondClipPoint=2)
    for name, count in append_counts.items():
        rows = function_sites(name)
        assert len(rows) == count and count % 2 == 0
        for first, second in zip(rows[::2], rows[1::2]):
            assert code[first['PC'] - 2]['operation'] == 'LD H,#F9'
            sequence(first['PC'], [first['operation'], 'INC L', second['operation']])
        table_domain(name, [row['PC'] for row in rows], (0xF9,),
            ['Each pair executes its immediate LD H,F9 prefix, byte L may have any value',
             'INC L keeps H unchanged even at L=FF, no intervening corruption of pointer or code'])
    # Проверка вычисляемого входа в развёрнутое ядро подсветки и восстановления начала строки.
    sequence(0xC908, ['LD A,#1F', 'SUB B', 'ADD A,A', 'ADD A,A',
        'LD (#C91D),A', 'LD B,#08', 'LD C,L', 'RRC E', 'JR C,#C91C',
        'LD A,#1F', 'XOR (HL)', 'LD (HL),A', 'INC L', 'JR #C91E'])
    band_sites = [0xC91A]
    for index in range(31):
        start = 0xC91E + 4 * index
        sequence(start, ['LD A,(HL)', 'CPL', 'LD (HL),A', 'INC L'])
        band_sites.append(start + 2)
    sequence(0xC99A, ['RRC E', 'JR C,#C9A2', 'LD A,#F8', 'XOR (HL)', 'LD (HL),A'])
    band_sites.append(0xC9A1)
    sequence(0xC9A2, ['LD L,C', 'INC H', 'LD A,H', 'AND #07', 'JP NZ,#C9B4',
        'LD A,L', 'ADD A,#20', 'LD L,A', 'JR C,#C9B4', 'LD A,H', 'SUB #08',
        'LD H,A', 'DEC B', 'JP NZ,#C912', 'RET'])
    # Расчёт фактического шага адреса для каждого из восьми записываемых экранных рядов.
    band_profiles = 0
    for y in range(185):
        for column in range(32):
            address = 0x4000 | ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | column
            for row in range(8):
                high, low = address >> 8, address & 255
                expected_y = y + row
                expected = 0x4000 | ((expected_y & 0xC0) << 5) | ((expected_y & 7) << 8) | ((expected_y & 0x38) << 2) | column
                assert address == expected and 0x40 <= high <= 0x57
                assert all(high * 256 + byte not in targets for byte in range(256))
                high += 1
                if not high & 7:
                    advanced = low + 32
                    low = advanced & 255
                    if advanced < 256:
                        high -= 8
                address = high * 256 + low
            band_profiles += 1
    assert band_profiles == 5920
    table_domain('XorSelectionBand', band_sites, range(0x40, 0x58),
        ['Normal entry uses bitmap address Y=0..184 and byte column 0..31, width B=0..31',
         'WidthSkip is 4*(31-B), selects an aligned unrolled entry, edge flags may have any value',
         'All body pointer changes use L, saved C restores row start before screen-row step',
         'Eight original row iterations, no reentry or interfering modification of code and registers'])
    # Проверка исходного генератора станционных адресов строк, дисковое содержимое таблицами не считается.
    boot = {row['address']: row for group in flow if group['name'] == 'StationBoot'
            for row in group['instructions']}
    sequence(0x41B7, ['LD HL,#8200', 'LD DE,#4000', 'LD (HL),D', 'INC H',
        'LD (HL),E', 'DEC H', 'INC D', 'LD A,D', 'AND #07', 'JP NZ,#41D2',
        'LD A,E', 'ADD A,#20', 'LD E,A', 'JR C,#41D2', 'LD A,D', 'SUB #08',
        'LD D,A', 'INC L', 'JR NZ,#41BD', 'INC H', 'INC H', 'XOR A', 'LD B,#08',
        'LD (HL),A', 'INC L', 'DJNZ #41DA', 'INC A', 'CP #20', 'JR C,#41D8'], boot)

    def next_screen_row(high, low):
        high = (high + 1) & 255
        if not high & 7:
            advanced = low + 32
            low = advanced & 255
            if advanced < 256:
                high = (high - 8) & 255
        return high, low

    high, low = 0x40, 0
    station_rows = []
    for y in range(256):
        station_rows.append((high, low))
        high, low = next_screen_row(high, low)
    assert {high for high, _ in station_rows} == set(range(0x40, 0x60))
    # Расчёт старших байтов всех 256 строк карты для каждого исходного вертикального смещения.
    map_row_highs = set()
    for high, low in station_rows:
        for index in range(256):
            map_row_highs.add(high)
            high, low = next_screen_row(high, low)
    assert min(map_row_highs) == 0x40 and max(map_row_highs) == 0x7F
    sequence(0xC266, ['LD H,#EE', 'LD D,(HL)', 'INC H', 'LD A,(HL)',
        'INC H', 'LD L,E', 'ADD A,(HL)', 'LD E,A'])
    marker_sites = []
    for index in range(7):
        first = 0xC27C + 27 * index
        sequence(first, ['LD (DE),A', 'INC HL', 'INC E', 'LD A,(DE)',
                         'XOR (HL)', 'LD (DE),A'])
        marker_sites.extend((first, first + 5))
        if index < 6:
            next_load = first + 25
            sequence(first + 6, ['INC HL', 'DEC E', 'INC D', 'LD A,D', 'AND #07',
                f'JP NZ,#{next_load:04X}', 'LD A,E', 'ADD A,#20', 'LD E,A',
                f'JR C,#{next_load:04X}', 'LD A,D', 'SUB #08', 'LD D,A'])
    # Расчёт широкого адресного покрытия, обе колонки сохраняют старший байт при INC E.
    marker_highs = set()
    for first_high in map_row_highs:
        for first_low in range(256):
            high, low = first_high, first_low
            for row in range(7):
                marker_highs.add(high)
                assert high * 256 + low not in targets
                assert high * 256 + ((low + 1) & 255) not in targets
                high, low = next_screen_row(high, low)
    table_domain('XorMapPointMarker', marker_sites, range(min(marker_highs), max(marker_highs) + 1),
        ['Station tables were generated by the checked boot loop, map row tables by BuildMapScreenTables',
         'Original generated RowHigh values are 40..7F, adding the column does not propagate carry into D',
         'Seven original row bodies and byte INC E, no corruption of prepared tables, code or registers',
         'This broad range excludes Layout but does not prove that out-of-screen drawing is safe'])

    # Проверка прямого обращения вариантов к станционным таблицам и пятистрочного центра.
    sequence(0xC688, ['LD L,D', 'LD H,#82', 'LD D,(HL)', 'INC H', 'LD A,(HL)',
        'INC H', 'LD L,E', 'OR (HL)', 'LD E,A', 'EX DE,HL', 'INC H', 'INC H', 'INC H', 'INC H'])
    cluster_sites = [0xC69A, 0xC69F, 0xC6A4, 0xC6A9, 0xC6B8]
    assert all(code[pc]['operation'] == 'LD (HL),A' for pc in cluster_sites)
    assert all(code[pc]['operation'] == 'INC H' for pc in (0xC69B, 0xC6A0, 0xC6A5, 0xC6AA))
    sequence(0xC6AB, ['LD A,L', 'ADD A,#20', 'LD L,A', 'JR C,#C6B5',
        'LD A,H', 'SUB #08', 'LD H,A', 'LD A,#1C', 'XOR (HL)', 'LD (HL),A'])
    table_domain('DrawVariantCluster', cluster_sites, range(0x40, 0x68),
        ['Original station RowHigh values are 40..5F, initial four INC H and four row increments add at most eight',
         'Only SUB 08 can reduce that high byte, all indices and low-byte values may vary',
         'Normal checked prefix and original tables, live pointer and code remain intact'])

    # Проверка трёхстрочной фазы, источник ресурса отделён от растрового адреса обменом DE/HL.
    sequence(0xC833, ['LD L,D', 'LD H,#82', 'LD D,(HL)', 'INC H', 'LD A,(HL)',
        'INC H', 'LD L,E', 'OR (HL)', 'LD E,A'])
    assert code[0xC84D]['operation'] == 'EX DE,HL'
    phase_sites = [0xC850, 0xC855, 0xC86B, 0xC870, 0xC886, 0xC88B]
    for first in phase_sites[::2]:
        sequence(first, ['LD (HL),A', 'INC L', 'INC DE', 'LD A,(DE)', 'XOR (HL)', 'LD (HL),A'])
    for start, next_load in ((0xC856, 0xC869), (0xC871, 0xC884)):
        sequence(start, ['DEC L', 'INC DE', 'INC H', 'LD A,H', 'AND #07',
            f'JP NZ,#{next_load:04X}', 'LD A,L', 'ADD A,#20', 'LD L,A',
            f'JR C,#{next_load:04X}', 'LD A,H', 'SUB #08', 'LD H,A'])
    table_domain('XorVariantPhase', phase_sites, range(0x40, 0x62),
        ['Original station RowHigh values are 40..5F, each of two row changes increments H at most once',
         'Second column uses INC L, no carry into H, row restoration uses DEC L',
         'Source computation and EX DE,HL preserve raster DE until the checked exchange',
         'Normal checked prefix and original tables, live pointers and code remain intact'])
    # Проверка источника префиксов и реального фиксированного начала выходного буфера.
    prefix_start = entries[7]['offset'] + 0x2721
    prefix_data = disk[prefix_start:prefix_start + 88]
    prefixes = prefix_data.split(b'\x0a')
    assert len(prefixes) == 18 and prefixes[0] == prefixes[-1] == b''
    assert all(prefixes[1:-1]) and max(map(len, prefixes[1:-1])) == 7
    sequence(0xE6AB, ['LD A,E', 'AND #0F', 'EXX', 'LD HL,#E721',
        'CALL #A390', 'LD DE,#630B', 'LDI', 'LD A,(HL)', 'CP #0A', 'JR NZ,#E6B8'])
    sequence(0xE6BF, ['LD A,#2D', 'LD (DE),A', 'INC DE', 'EXX'])
    sequence(0xE6CD, ['CALL #E6F6', 'LD A,#2F', 'LD (DE),A', 'INC DE', 'EXX'])
    sequence(0xE6DE, ['CALL #E6F6', 'LD A,#2D', 'LD (DE),A', 'INC DE', 'EXX'])
    sequence(0xE6EF, ['EXX', 'LD (DE),A', 'INC DE', 'LD A,#0A', 'LD (DE),A', 'RET'])
    decimal_callers = [pc for pc, row in code.items()
        if row['operation'].startswith(('CALL ', 'JP ')) and row['operation'].endswith('#E6F6')]
    assert decimal_callers == [0xE6CD, 0xE6DE]
    # Проверка исходных циклов сотен и десятков, нулевые десятки пропускаются и после сотен.
    sequence(0xE6F6, ['LD B,#FF', 'INC B', 'SUB #64', 'JR NC,#E6F8',
        'ADD A,#64', 'LD C,A', 'LD A,B', 'OR A', 'JR Z,#E708', 'ADD A,#30',
        'LD (DE),A', 'INC DE', 'LD A,C', 'LD B,#FF', 'INC B', 'SUB #0A',
        'JR NC,#E70B', 'ADD A,#0A', 'LD C,A', 'LD A,B', 'OR A', 'JR Z,#E71B',
        'ADD A,#30', 'LD (DE),A', 'INC DE', 'LD A,C', 'ADD A,#30',
        'LD (DE),A', 'INC DE', 'RET'])
    # Расчёт верхней границы записи при всех входных байтах каждого числового поля.
    decimal_lengths = {value: 1 + int(value // 100 != 0) + int((value % 100) // 10 != 0)
                       for value in range(256)}
    assert set(decimal_lengths.values()) == {1, 2, 3}
    maximum_name_bytes = max(map(len, prefixes[1:-1])) + 2 * max(decimal_lengths.values()) + 5
    assert maximum_name_bytes == 18
    name_destinations = set(range(0x630B, 0x630B + maximum_name_bytes))
    assert not targets.intersection(name_destinations)
    table_domain('BuildSystemName', [0xE6B8, 0xE6C1, 0xE6D2, 0xE6E3, 0xE6F0, 0xE6F4], (0x63,),
        ['Normal entry selects one of the 16 original LF-terminated prefixes, SkipLfRecords Separator=LF',
         'DE starts 630B, prefix length is at most 7, two decimal groups write at most 3 each, five other bytes',
         'Original EXX register context, helper contracts, source strings and stack remain intact',
         'Full write envelope is 630B..631C, last LF is written without further INC DE'])
    table_domain('AppendCompactDecimal', [0xE706, 0xE719, 0xE71E], (0x63,),
        ['Called from the two checked BuildSystemName call sites with its bounded buffer cursor',
         'Any input byte writes 1..3 digits and increments DE exactly once per byte',
         'Arbitrary external or indirect callers with another DE are not excluded'])
    # Проверка четырёх XOR-точек секторных списков, адрес назначения берётся из таблиц карты.
    scene_sites = []
    for start in (0xC193, 0xC1C0, 0xC1EE, 0xC21D):
        operations = ['LD H,#EE', 'LD D,(HL)', 'INC H', 'LD A,(HL)',
            'INC H', 'LD L,B', 'ADD A,(HL)', 'LD E,A', 'INC H',
            'LD A,(DE)', 'XOR (HL)', 'LD (DE),A']
        sequence(start, operations)
        pc = start
        for operation in operations:
            if operation == 'LD (DE),A':
                scene_sites.append(pc)
            pc += len(bytes.fromhex(code[pc]['hex']))
    assert scene_sites == [0xC19F, 0xC1CC, 0xC1FA, 0xC229]
    table_domain('DrawMapScene', scene_sites, range(min(map_row_highs), max(map_row_highs) + 1),
        ['Checked point-drawing prefixes use the original generated MapScreenTables',
         'D is loaded from RowHigh in page EE, range 40..7F, ADD of low bytes changes only E',
         'Mask lookup in page F1 affects the pixel value, not DE, no row step occurs before the store',
         'Table preparation, register context and original prefix remain intact, no interfering IRQ',
         'Other callees and stack writes of the scene are not excluded by these four point stores'])
    # Проверка порядка концов и табличного адреса начальной точки рисователя отрезка.
    sequence(0xD2EE, ['LD HL,(#DE2B)', 'LD DE,(#DE2D)', 'OR A', 'SBC HL,DE',
        'RET Z', 'ADD HL,DE', 'LD A,D', 'SUB H', 'JR NC,#D301', 'EX DE,HL', 'NEG', 'LD D,A'])
    sequence(0xD30F, ['LD C,L', 'LD L,H', 'LD H,#EE', 'LD B,(HL)', 'INC H',
        'LD A,(HL)', 'INC H', 'LD L,C', 'ADD A,(HL)', 'LD L,A', 'LD H,B'])
    line_sites = [0xD344, 0xD346, 0xD34E, 0xD378, 0xD3C0, 0xD3C2, 0xD3CA, 0xD3F4]
    assert all(code[pc]['operation'] == 'LD (HL),A' for pc in line_sites)
    # Проверка четырёх одинаковых шагов строки и побайтовых переходов между колонками.
    for start, finish in ((0xD34F, 0xD360), (0xD379, 0xD38A),
                          (0xD3CB, 0xD3DC), (0xD3F5, 0xD406)):
        sequence(start, ['INC H', 'LD A,H', 'AND #07', f'JP NZ,#{finish:04X}',
            'LD A,L', 'ADD A,#20', 'LD L,A', f'JR C,#{finish:04X}', 'LD A,H', 'SUB #08', 'LD H,A'])
    assert [code[pc]['operation'] for pc in (0xD347, 0xD397, 0xD3C3, 0xD413)] == ['DEC L', 'DEC L', 'INC L', 'INC L']
    # Проверка мест подстановки режима, допустимые однобайтовые операции не превращают их в новые записи.
    for start, pixel, cross in ((0xD32B, 0xD338, 0xD33B), (0xD36A, 0xD377, 0xD391),
                                 (0xD3A7, 0xD3B4, 0xD3B7), (0xD3E6, 0xD3F3, 0xD40D)):
        sequence(start, ['LD A,(#DE3C)', f'LD (#{pixel:04X}),A',
            'LD A,(#DE3D)', f'LD (#{cross:04X}),A'])
        assert code[pixel]['operation'] == 'NOP'
        assert code[cross]['operation'].startswith('JR C,')
    mask_start = entries[7]['offset'] + 0x1420
    masks = disk[mask_start:mask_start + 16]
    assert masks[:8] == bytes(128 >> index for index in range(8))
    assert masks[8:] == bytes(255 ^ value for value in masks[:8])
    # Расчёт индукционного шага для всех экранных строк, после которых ещё возможна запись.
    line_row_steps = 0
    for y in range(191):
        for column in range(32):
            address = 0x4000 | ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | column
            high, low = next_screen_row(address >> 8, address & 255)
            next_y = y + 1
            expected = 0x4000 | ((next_y & 0xC0) << 5) | ((next_y & 7) << 8) | ((next_y & 0x38) << 2) | column
            assert high * 256 + low == expected
            line_row_steps += 1
    assert line_row_steps == 6112
    table_domain('RasterizeMapLine', line_sites, range(0x40, 0x58),
        ['Original generated map tables map both endpoints and every intermediate coordinate into bitmap',
         'Normal entry orders endpoints by increasing Y, Bresenham steps stay between endpoints',
         'MaskOffset=20 with Mode=38B1/38A9, or MaskOffset=28 with Mode=30A1, original mask tables',
         'Patched pixel opcode is OR C, XOR C or AND C, byte-cross opcode is the matching JR C/NC',
         'Only byte L changes at horizontal crossings, checked screen-row steps preserve bitmap within the coordinate contract',
         'Code, prepared tables and working registers remain intact, arbitrary coordinates or corrupted modes not covered'])
    # Проверка направления строк, нормализации адреса и нелокальных выходов на границах дуги.
    sequence(0xE57E, ['PUSH HL', 'LD A,L', 'AND #E0', 'LD L,A', 'LD A,E',
        'LD DE,(#DFBA)', 'OR A', 'SBC HL,DE', 'LD E,A', 'POP HL', 'JR Z,#E5A5',
        'LD A,H', 'DEC H', 'AND #07', 'JP NZ,#E5A4', 'LD A,L', 'SUB #20',
        'LD L,A', 'LD A,E', 'SUB #20', 'LD E,A', 'JR C,#E5A4', 'LD A,H',
        'ADD A,#08', 'LD H,A', 'RET', 'POP AF', 'LD SP,(#DFB4)', 'POP AF', 'RET'])
    sequence(0xE5AC, ['INC H', 'LD A,H', 'AND #07', 'JP NZ,#E5C1', 'LD A,E',
        'ADD A,#20', 'LD E,A', 'LD A,L', 'ADD A,#20', 'LD L,A', 'JR C,#E5C1',
        'LD A,H', 'SUB #08', 'LD H,A', 'PUSH HL', 'LD A,L', 'AND #E0', 'LD L,A',
        'LD A,E', 'LD DE,(#DFBC)', 'OR A', 'SBC HL,DE', 'LD E,A', 'POP HL',
        'RET NZ', 'POP AF', 'LD SP,(#DFB4)', 'POP AF', 'RET'])
    # Расчёт обратного шага для каждой пары строк bitmap и всех колонок.
    arc_previous_steps = 0
    for y in range(1, 192):
        for column in range(32):
            address = 0x4000 | ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | column
            old_high, low = address >> 8, address & 255
            high = old_high - 1
            if not old_high & 7:
                old_low = low
                low = (low - 32) & 255
                if old_low >= 32:
                    high += 8
            previous_y = y - 1
            expected = 0x4000 | ((previous_y & 0xC0) << 5) | ((previous_y & 7) << 8) | ((previous_y & 0x38) << 2) | column
            assert high * 256 + low == expected
            arc_previous_steps += 1
    assert arc_previous_steps == 6112
    # Проверка нижней границы за bitmap, строка 192 служит только условием выхода.
    for column in range(32):
        high, low = next_screen_row(0x57, 0xE0 + column)
        assert high * 256 + low == 0x5800 + column
    # Проверка контекста EXX на полном графе исходного ядра, обе ветви каждого условия включены.
    arc_owner = next(row for row in functions if row['region'] == 'Map'
                    and row['path'] == 'Source/Map/RasterizeArcEdges.asm')
    arc = {pc: row for pc, row in code.items() if row['slot'] == arc_owner['slot']
           and arc_owner['offset'] <= row['offset'] < arc_owner['end_offset']}
    roots = [(0xE2AB, 0), (0xE357, 0), (0xE46C, 0),
             (0xE41A, 0), (0xE430, 0), (0xE445, 1)]
    queue = deque(roots)
    states, store_contexts, error_contexts, helper_calls = set(), {}, {}, set()
    while queue:
        pc, context = queue.popleft()
        if (pc, context) in states:
            continue
        states.add((pc, context))
        row = arc[pc]
        operation = row['operation']
        after = pc + len(bytes.fromhex(row['hex']))
        if operation == 'LD (HL),A':
            store_contexts.setdefault(pc, set()).add(context)
        if operation.startswith('ADD HL,'):
            error_contexts.setdefault(pc, set()).add(context)
        if operation.startswith(('LD H,', 'INC H', 'DEC H', 'LD HL,', 'EX DE,HL')):
            raise AssertionError(('unexpected raster pointer mutation', pc, operation))
        if operation.startswith('CALL '):
            match = re.fullmatch(r'CALL #([0-9A-F]{4})', operation)
            assert match and int(match[1], 16) in (0xE57E, 0xE5AC)
            helper_calls.add((pc, int(match[1], 16)))
        if operation == 'EXX':
            context ^= 1
        branch = re.fullmatch(r'(?:JP|JR|DJNZ) (?:[A-Z]+,)?#([0-9A-F]{4})', operation)
        if branch:
            target = int(branch[1], 16)
            assert target in arc
            queue.append((target, context))
            if ',' not in operation and not operation.startswith('DJNZ'):
                continue
        if operation == 'RET':
            continue
        if after in arc:
            queue.append((after, context))
    arc_sites = sorted(store_contexts)
    assert len(states) == 404 and len(arc_sites) == 12
    assert all(contexts == {0} for contexts in store_contexts.values())
    assert error_contexts and all(contexts == {1} for contexts in error_contexts.values())
    for pc in (0xE426, 0xE438, 0xE44F, 0xE460):
        assert code[pc]['operation'].startswith('JR C,')
    table_domain('RasterizeArcEdges', arc_sites, range(0x40, 0x58),
        ['Six checked roots use their documented raster EXX context, CloseBothTails receives it in the alternate set',
         'Initial edge addresses are bitmap, both edge columns stay in the same normalized raster row',
         'UpperRow and LowerRow encode valid top/bottom rows with 0<=top<bottom<=192',
         'Horizontal clipping keeps both edges in their row, previous step exits before leaving top, next exits on bottom',
         'Closing JR opcodes are 30 or 38, all other code and helper EXX contracts remain intact',
         'Special return frame, RasterStack and ordinary PUSH/POP pairs remain valid, no IRQ or external corruption',
         'Call-return edges conservatively include normal helper return, nonlocal exits produce no later raster stores here'])
    assert len(excluded) == 162 and len({row['PC'] for row in excluded}) == 162
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        store_classifier_sha256=sha256(python_inspect.getsource(memory_store_kind).encode('utf-8')).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(),
        phase='Map', physical_target_bank=2, target_CPU_addresses=sorted(targets),
        original_instructions_checked=len(code), store_kind_counts=dict(Counter(row['kind'] for row in sites)),
        store_sites=sites, direct_absolute_overlaps=direct_hits,
        registered_address_operands=inspect_layout_address_operands(flow,functions,entries,disk),
        excluded_indirect_sites=excluded, offset_loop_count_profiles=profiles,
        offset_loop_destination_interval=[0x9971, 0x9A6F],
        table_destination_domains=table_domains,
        point_chain_destination_profiles=chain_profiles,
        selection_band_start_profiles=band_profiles, selection_band_rows_per_profile=8,
        selection_band_low_byte_domain_per_row=256,
        station_generated_row_high_interval=[0x40, 0x5F],
        map_generated_row_high_interval=[min(map_row_highs), max(map_row_highs)],
        marker_destination_high_interval=[min(marker_highs), max(marker_highs)],
        system_prefix_lengths=[len(value) for value in prefixes[1:-1]],
        compact_decimal_input_bytes_checked=len(decimal_lengths),
        compact_decimal_direct_Map_callers=decimal_callers,
        system_name_write_interval=[min(name_destinations), max(name_destinations)],
        line_bitmap_row_steps_checked=line_row_steps,
        line_mode_and_mask_pairs=[[0x38B1, 0x20], [0x38A9, 0x20], [0x30A1, 0x28]],
        arc_previous_bitmap_row_steps_checked=arc_previous_steps,
        arc_bottom_192_exit_columns_checked=32,
        arc_EXX_graph_roots=[dict(PC=pc, initial_context=context) for pc, context in roots],
        arc_EXX_graph_states=len(states),
        arc_store_contexts={f'{pc:04X}': sorted(contexts) for pc, contexts in sorted(store_contexts.items())},
        arc_error_add_contexts={f'{pc:04X}': sorted(contexts) for pc, contexts in sorted(error_contexts.items())},
        arc_helper_calls=[dict(PC=pc, target=target) for pc, target in sorted(helper_calls)],
        remaining_indirect_sites=[row for row in indirect if row['PC'] not in {item['PC'] for item in excluded}],
        all_registered_Map_indirect_block_sites_conditionally_accounted_for=True,
        assumptions=['Normal entry through CA37 and original contiguous prefix through CA44',
                     'B, HL, opcode and stack remain intact, no intervening IRQ or external writer'],
        stack_sites_enumerated_but_domains_not_proved=True,
        other_phases_or_generated_code_exhausted=False, all_Layout_writers_proved=False,
        high_bits_6_7_purpose_proved=False, CPU_execution=False,
        assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/MapLayoutWriteDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Map Layout: direct', result['direct_absolute_overlaps'],
          'indirect excluded', len(result['excluded_indirect_sites']),
          'remaining', len(result['remaining_indirect_sites']))
