"""Переменная часть десяти моделей предпросмотра после групп вершин."""
from collections import Counter
import json
from pathlib import Path
import re
import sys

from ActionModelPhysicalData import parse as parse_records
from CheckIntro import ROOT
from PreviewModelGroupTables import tables as model_groups


def tables(data):
    groups = model_groups(data)
    streams = []
    for index, model in enumerate(groups):
        start = model['end']
        end = groups[index + 1]['start'] if index + 1 < len(groups) else 0x3581
        count = sum(values[0].bit_count() for _, values in model['groups'])
        cursor = start
        records = []
        while cursor < end and data[cursor]:
            header = data[cursor]
            line = bool(header & 128)
            size = header & 15
            assert size >= (2 if line else 3) and (line or (header >> 4) <= 4)
            following = cursor + size + 1
            assert following < end
            assert all(value % 5 == 0 and value // 5 < count for value in data[cursor + 1:following])
            records.append(dict(offset=cursor, size=size, header=header, line=line))
            cursor = following
        assert records and cursor + 1 == end and data[cursor] == 0
        name = model['name']
        streams.append(dict(name=name, start=start, end=end, records=records, vertices=count,
                            module='PreviewPrimitives' + name,
                            path='Source/D3D/Data/ModelPrimitives/' + name + '.asm'))
    return streams


def parse(text, stream):
    raw, labels = parse_records(text.replace('module ' + stream['module'], 'module ActionModels'))
    return raw, {name.replace('ActionModels.', stream['module'] + '.', 1): address
                 for name, address in labels.items()}


def render(data, stream):
    start = stream['start']
    end = stream['end']
    lines = ['                module ' + stream['module'],
             '                ; Документация [грани и линии моделей](../../../../Docs/PreviewModelPrimitiveStreams.md)',
             f'                assert $ == #{0xC000 + start:04X}']
    labels = {}
    for index, record in enumerate(stream['records']):
        name = f'Primitive{index:02X}'
        offset, size = record['offset'], record['size']
        labels[stream['module'] + '.' + name] = 0xC000 + offset
        lines.append((name + ':').ljust(16) + f'FActionModelPrimitive{size} {{')
        header = 'Header, код линии и число точек' if record['line'] else 'Header, режим заполнения и число точек'
        fields = (header, *(f'Vertex{i}, байтовое смещение точки на странице C6' for i in range(size)))
        for number, (value, field) in enumerate(zip(data[offset:offset + size + 1], fields)):
            code = f'                    #{value:02X}' + (',' if number < size else '')
            lines.append(code.ljust(80) + '; ' + field)
        lines.append('                }')
    lines.extend(('                db #00'.ljust(80) + '; нулевой заголовок завершает поток',
                  f'                assert $ == #{0xC000 + end:04X}', '                endmodule', ''))
    text = '\n'.join(lines)
    assert parse(text, stream) == (data[start:end], labels)
    return text, labels


def check(data, frame_report):
    streams = tables(data)
    assert len(streams) == 10
    assert frame_report['all_13_headers_consumed_by_face_parsers'] and frame_report['all_cases_returned']
    sizes = Counter()
    headers = {}
    fill_modes = Counter()
    for stream in streams:
        render(data, stream)
        for record in stream['records']:
            headers[record['offset'] + 0xC000] = record
            sizes['lines' if record['line'] else 'faces'] += 1
            if not record['line']:
                fill_modes[record['header'] >> 4] += 1
    for address in (0xF0F0, 0xF382, 0xF434, 0xF4C4, 0xF144, 0xF266, 0xF31A):
        assert headers[address]['size'] == 4 and not headers[address]['line']
    for address in (0xF2B7, 0xF544, 0xF548, 0xF2BB, 0xF1BE, 0xF1DB):
        assert headers[address]['size'] == 3 and not headers[address]['line']
    assert sizes == {'faces': 219, 'lines': 4}
    # Два опорных заголовка TogglePreviewFaceFill сохраняют число вершин.
    toggle_sources = [headers[address]['header'] for address in (0xF0F0, 0xF2B7)]
    assert toggle_sources == [0x24, 0x23]
    toggled = [value ^ 0x60 for value in toggle_sources]
    assert toggled == [0x44, 0x43] and [value ^ 0x60 for value in toggled] == toggle_sources
    return dict(passed=True, stream_count=len(streams), **sizes,
                physical_bytes=sum(s['end'] - s['start'] for s in streams),
                verified_mutated_headers=13, vertex_bounds_checked=True,
                original_face_fill_modes=dict(sorted(fill_modes.items())),
                original_toggle_source_headers=toggle_sources, toggled_source_headers=toggled,
                original_bytes_round_trip=True, assembly_executed=False, native_execution=False)


def inspect_fill_domain():
    """Замкнутость исходных режимов при штатном переключателе и локальных областях записи."""
    from hashlib import sha256
    from CheckPreviewFaceFill import QUADS, TRIANGLES
    from CheckPreviewStateDirectWriters import absolute_store, inspect_indirect_domains
    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entries = {row['slot']:row for row in manifest['entries']}
    data = (ROOT/(entries[6]['path']+'.sectors.bin')).read_bytes()
    assert data == disk[entries[6]['offset']:entries[6]['offset']+len(data)]
    streams = tables(data)
    headers = {0xC000+record['offset']:record['header'] for stream in streams
               for record in stream['records'] if not record['line']}
    assert len(headers) == 219 and set(QUADS+TRIANGLES) <= headers.keys()
    # Построение орбиты всех заголовков при широковещательной записи двух опорных значений.
    initial = headers.copy()
    states = []
    seen = {}
    while tuple(sorted(headers.items())) not in seen:
        signature = tuple(sorted(headers.items()))
        seen[signature] = len(states)
        states.append(headers.copy())
        quad = headers[0xF0F0]^0x60
        triangle = headers[0xF2B7]^0x60
        for address in QUADS:
            headers[address] = quad
        for address in TRIANGLES:
            headers[address] = triangle
    assert len(states) == 3 and seen[tuple(sorted(headers.items()))] == 1
    assert all(set(value>>4 for value in state.values()) <= set(range(5)) for state in states)
    assert all(state[address]&15 == initial[address]&15 for state in states for address in initial)
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    from StationLegacyReturnPublication import inspect_delta
    publication = inspect_delta()
    allowed_flow_hashes = {sha256(flow_bytes).hexdigest(), publication['previous_control_flow_sha256']}
    # Проверка точного алгоритма переключателя, а не только множества его адресов записи.
    station = next(region['instructions'] for region in flow if region['name'] == 'Station')
    switch = [row for row in station if 0x6364 <= row['address'] < 0x6396]
    expected_switch = ['LD A,(#F0F0)','XOR #60',
                       *[f'LD (#{address:04X}),A' for address in QUADS],
                       'LD A,(#F2B7)','XOR #60',
                       *[f'LD (#{address:04X}),A' for address in TRIANGLES],'RET']
    assert [row['operation'] for row in switch] == expected_switch
    assert sum(len(bytes.fromhex(row['hex'])) for row in switch) == 50
    header_writers = []
    mode_writers = []
    # Проверка непосредственных записей текущего D3D и фиксированного станционного кода.
    for region in flow:
        if region['name'] not in ('D3D','Station'):
            continue
        instructions = region['instructions']
        for index,row in enumerate(instructions):
            raw = bytes.fromhex(row['hex'])
            base = entries[row['slot']]['offset']+row['offset']
            assert disk[base:base+len(raw)] == raw
            store = absolute_store(raw)
            if not store:
                continue
            address,size = store
            touched = sorted(set(range(address,address+size))&initial.keys())
            if touched:
                assert region['name'] == 'Station' and size == 1 and row['operation'] == f'LD (#{address:04X}),A'
                header_writers.append(dict(pc=row['address'],target=address,operation=row['operation']))
            if address <= 0xC23B < address+size:
                assert region['name'] == 'D3D' and size == 1
                chain = instructions[index-7:index+1]
                assert [r['operation'] for r in chain] == ['LD A,(HL)','INC HL',*(['RRCA']*4),'AND #07','LD (#C23B),A']
                assert all(a['address']+len(bytes.fromhex(a['hex'])) == b['address'] for a,b in zip(chain,chain[1:]))
                mode_writers.append(dict(pc=row['address'],header_read=chain[0]['address'],formula='(header >> 4) AND 7'))
    assert {row['target'] for row in header_writers} == set(QUADS+TRIANGLES) and len(header_writers) == 13
    assert [row['pc'] for row in mode_writers] == [0xDC0E,0xDD6A]
    # Сопоставление заголовков со всеми 97 локально ограниченными косвенными писателями D3D.
    domains = inspect_indirect_domains()
    for site in domains['sites']:
        low,high = site['domain_inclusive']
        assert not any(low <= address <= high for address in (*initial,0xC23B)),site
    # Поиск всех прямых выходов D3D в фиксированное станционное ядро.
    expected_external = {0x6322:'BuildSpriteLineTable',0x6364:'TogglePreviewFaceFill',
                         0xA36E:'PrintAfterCR',0xA380:'SkipCrRecords',0xA390:'SkipLfRecords',
                         0xA82D:'CountTextRows',0xA843:'PrintFromRow',0xBD08:'PrintText'}
    transfers = []
    mutable_returns = []
    for region in flow:
        if region['name'] != 'D3D':
            continue
        for row in region['instructions']:
            match = re.fullmatch(r'(CALL|JP|JR|DJNZ) (?:[A-Z]+,)?#([0-9A-F]{4})',row['operation'])
            if not match or int(match[2],16) >= 0xC000:
                continue
            target = int(match[2],16)
            if target == 0:
                assert row['address'] == 0xEB7B and row['operation'] == 'JP #0000'
                mutable_returns.append(row['address'])
            else:
                assert target in expected_external and match[1] == 'CALL'
                transfers.append(dict(pc=row['address'],target=target,name=expected_external[target]))
    assert {row['target'] for row in transfers} == set(expected_external) and len(transfers) == 10
    assert mutable_returns == [0xEB7B]
    functions = json.loads((reports/'Functions.json').read_bytes())
    assert all(any(row['region']=='Station' and row['address']==address and row['name']==name
                   for row in functions) for address,name in expected_external.items())
    # Проверка точного тела пропускателей, CPIR только читает память, записи стека отделены.
    cr = [row['operation'] for row in station if 0xA380 <= row['address'] < 0xA390]
    lf = [row['operation'] for row in station if 0xA390 <= row['address'] < 0xA3A1]
    assert cr == ['PUSH AF','LD A,#0D','LD (#A397),A','POP AF','CALL #A390',
                  'LD A,#0A','LD (#A397),A','RET']
    assert lf == ['PUSH DE','PUSH BC','INC A','LD E,A','LD B,#FF','LD A,#0A','CPIR',
                  'DEC E','JP NZ,#A398','POP BC','POP DE','RET']
    table_path = reports/'SpriteLineTableVerification.json'
    table_proof = json.loads(table_path.read_bytes())
    assert table_proof['passed'] and table_proof['cases'] == 65536
    assert table_proof['full_memory_compared'] and table_proof['all_768_table_bytes_compared']
    assert table_proof['independent_extended_ula_formula']
    modified_path = reports/'ModifiedCode.json'
    modified = json.loads(modified_path.read_bytes())
    assert any(row.get('target_region')=='D3D' and row['writer']==0xEB10
               and row['target']==0xEB7C and row['size']==2 for row in modified)
    dry_path = reports/'PreviewDryTextWritesInspection.json'
    dry = json.loads(dry_path.read_bytes())
    assert dry['passed'] and dry['original_disk_sha256'] == sha256(disk).hexdigest()
    assert dry['control_flow_sha256'] in allowed_flow_hashes
    assert dry['entry'] == 0xA82D and not dry['indirect_or_block_stores_reached']
    assert dry['kernel_original_on_every_external_return']
    assert dry['nonstack_written_addresses'] == [0x6320,0x6321,0xAD4E,0xAED5,0xAED6,0xAED7]
    text_path = reports/'D3DTextChainWritesInspection.json'
    text = json.loads(text_path.read_bytes())
    assert text['passed'] and text['original_disk_sha256']==sha256(disk).hexdigest()
    assert text['control_flow_sha256'] in allowed_flow_hashes
    assert {row['name'] for row in text['profiles']}=={'PrintAfterCR','PrintFromRow','PrintText'}
    for profile in text['profiles']:
        assert not profile['nonstack_bank4_window_written'] and not profile['own_indirect_or_block_writes_reached']
        assert profile['kernel_original_on_every_external_return']
        assert profile['pixel_write_domain_inclusive']==[0x4000,0x57FF]
        assert not set(profile['fixed_nonstack_written_addresses'])&(set(initial)|{0xC23B})
    external_scope = dict(direct_transfer_sites=transfers,distinct_station_targets=8,
        mutable_return_sites_excluded_from_external_calls=mutable_returns,
        mutable_return_operand=[0xEB7C,0xEB7D],mutable_return_writer=0xEB10,
        local_nonstack_write_domains={'BuildSpriteLineTable':[0xC900,0xCBFF],
                                     'SkipCrRecords':[0xA397,0xA397],
                                     'SkipLfRecords':None,
                                     'CountTextRows':[0x6320,0xAED7]},
        CountTextRows_exact_nonstack_addresses=dry['nonstack_written_addresses'],
        CountTextRows_stack_bytes_below_entry_SP=dry['maximum_stack_bytes_below_entry_SP'],
        allowed_header_writer='TogglePreviewFaceFill',
        print_chain_write_profiles=text['profiles'],remaining_print_chains=[],
        all_eight_helpers_nonstack_domains_closed_under_contracts=True,
        source_and_call_contracts_required=True,implicit_stack_writes_excluded=False,
        reused_evidence_sha256={table_path.relative_to(ROOT).as_posix():sha256(table_path.read_bytes()).hexdigest(),
                               modified_path.relative_to(ROOT).as_posix():sha256(modified_path.read_bytes()).hexdigest(),
                               dry_path.relative_to(ROOT).as_posix():sha256(dry_path.read_bytes()).hexdigest(),
                               text_path.relative_to(ROOT).as_posix():sha256(text_path.read_bytes()).hexdigest()})
    report = dict(passed=True,method='conditional_original_header_orbit_and_writer_domains_without_CPU',
        original_disk_sha256=sha256(disk).hexdigest(),control_flow_sha256=sha256(flow_bytes).hexdigest(),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        indirect_domain_classifier_sha256=sha256((ROOT/'Tools/Disasm/Research/CheckPreviewStateDirectWriters.py').read_bytes()).hexdigest(),
        legacy_return_publication=publication,
        models=len(streams),face_headers=len(initial),global_header_states=len(states),cycle_entry=1,cycle_period=2,
        mode_counts_by_state=[dict(sorted(Counter(value>>4 for value in state.values()).items())) for state in states],
        preserved_vertex_counts=True,mode_values_in_profile=[0,1,2,3,4],mode_5_6_7_selected_in_profile=False,
        direct_header_writers=header_writers,direct_fill_mode_writers=mode_writers,
        direct_writer_regions_checked=['Station','D3D'],exact_50_byte_switch_checked=True,
        conditional_indirect_writer_sites=len(domains['sites']),
        reused_writer_proofs=domains['reused_report_sha256'],
        external_station_call_scope=external_scope,
        assumptions=['Выбран один из исходных потоков моделей, указатели и индексы не повреждены',
                     'Каждая команда выполняется с установленным банковым контекстом и неизменённым кодом',
                     'Выполнены условия всех локальных областей записи, включая окно заливки и допустимые индексы цен',
                     'Выполнены контракты всех восьми внешних станционных помощников и их внутренних глифовых процедур',
                     'Заголовки, указатели и C23B не меняются неявным стеком, IRQ или иными неохваченными писателями',
                     'В обработчики не входят после подготовки указателя или после чтения заголовка'],
        global_unused_classification_proved=False,unknown_field_classification_changed=False,
        CPU_executed=False,assembly_executed=False,native_execution=False)
    (reports/'PreviewFillModeDomainInspection.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


if __name__ == '__main__' and '--fill-domain' in sys.argv:
    result = inspect_fill_domain()
    print(json.dumps({key:result[key] for key in ('passed','face_headers','global_header_states','mode_counts_by_state','conditional_indirect_writer_sites')},indent=2))
elif __name__ == '__main__':
    reports = ROOT / 'Tools/Disasm/Reports'
    report = check((ROOT / 'Tools/Disasm/Extracted/Active/06_D3D.C.bin').read_bytes(),
                   json.loads((reports / 'D3DFrameProbe.json').read_bytes()))
    output = json.dumps(report, indent=2) + '\n'
    (reports / 'PreviewModelPrimitiveStreamsVerification.json').write_text(output, 'utf-8')
    print(output, end='')
