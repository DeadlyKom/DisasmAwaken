"""Переход от архивного флага очереди к полю режима в ACTION.

Документация: ../../../Docs/ActionRenderHeaderPhysicalData.md#формирование-режима-и-бит-7-в-машинных-редакциях
"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
import re
from zipfile import ZipFile

from ArchivedSourceInventory import load_sources
from CheckActionArchivedFileEnd import read_space_file
from CheckControlsArchivedHyperEffect import read_entry
from CheckControlsAuthorDemoHyperJump import MAIN, unpack
from CheckMissionOfferArchivePresence import iter_packed_streams
from CheckMusic import PC, SP, Simulator, get_registers
from CheckStationFlightCycle import DISK, ROOT, payload
from CheckMapCharacterTextIdentity import constant_HL_candidates
from InspectActionRecordByte11Accesses import constant_pair_candidates
from InspectFlightIndexedAccesses import indexed_access
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from PreviewModelGroups import records
from PreviewSceneTables import MODEL_NAMES
from skoolkit.simutils import A, B, F


def inspect_page_model_table(page):
    from CheckActionObjectCopy import packet

    origin = 0xC000
    table = 0xF500
    selector = bytes.fromhex('FE1F 3A29F5 F2DFD0 C602 3229F5 26F5 3A29F5 6F F9 E1 F9 C1')
    assert page[0xD0D2 - origin:0xD0E9 - origin] == selector
    assert page[0xD082 - origin:0xD085 - origin] == bytes.fromhex('3229F5')

    preview = payload(6)
    preview_prefixes = {}
    for index, name in enumerate(MODEL_NAMES):
        model = records(preview, 4 * index)
        assert records(preview, 4 * index + 2) == model
        prefix = preview[model['pointer'] - origin:model['terminator'] - origin + 1]
        row = preview_prefixes.setdefault(prefix, dict(pointer=model['pointer'], names=[]))
        assert row['pointer'] == model['pointer']
        row['names'].append(name)

    rows = []
    seen = set()
    for index in range(10):
        offset = table - origin + 4 * index
        near = int.from_bytes(page[offset:offset + 2], 'little')
        far = int.from_bytes(page[offset + 2:offset + 4], 'little')
        assert near == far and origin <= near < table
        start = near - origin
        end = start + 2
        # Маски групп занимают первый байт каждой четвёрки, нуль завершает группы.
        while end < table - origin and page[end]:
            end += 4
        assert end < table - origin
        prefix = page[start:end + 1]
        assert prefix in preview_prefixes and prefix not in seen
        size, scale = prefix[:2]
        assert scale in (2, 3)
        current = preview_prefixes[prefix]
        current_start = current['pointer'] - origin
        previous_packet, groups, primitives = packet(page, start)
        current_packet, current_groups, current_primitives = packet(preview, current_start)
        assert (previous_packet, groups, primitives) == (current_packet, current_groups, current_primitives)
        assert current_start - start == 0x124
        seen.add(prefix)
        rows.append(dict(index=4 * index, pointer=near, size=size, scale_flags=scale,
                         vertex_group_prefix_bytes=len(prefix), current_preview_names=current['names'],
                         current_pointer=current['pointer'], packet_bytes=len(previous_packet),
                         groups=groups, primitives=len(primitives)))
    assert seen == preview_prefixes.keys()
    assert sum(row['packet_bytes'] for row in rows) == 1323
    assert sum(row['primitives'] for row in rows) == 223
    assert page[0x2F32:0x345D] == preview[0x3056:0x3581]
    return dict(pointer_table=table, selector_start=0xD0D2, model_byte_offset_store=0xD082,
                pointer_pairs=rows, bit7_set_in_original_paired_headers=0,
                current_preview_vertex_group_prefixes_all_matched=True,
                archive_model_faces_compared=True, contiguous_packet_bytes=1323,
                archive_packet_file_range=[0x2F32, 0x345D],
                current_packet_file_range=[0x3056, 0x3581],
                runtime_table_writers_exhausted=False)


def check_s3d_coordinate_update(cpu, memory, initial, model_rows):
    """Проверяет арифметику Precord с настоящими показателями четырёх моделей."""
    updates = (0xED4C, 0xED70, 0xED96)
    anchors = (0xED5E, 0xED84, 0xEDAA)
    counts = Counter()
    checked_reject_sites = set()
    reject_sum_overflow = (0xED52, 0xED78, 0xED9E)
    reject_sum_bound = (0xED5B, 0xED81, 0xEDA7)
    reject_delta_overflow = (0xED63, 0xED89, 0xEDAF)
    reject_delta_bound = (0xED6C, 0xED92, 0xEDB8)
    record_address = 0x8000
    for row in model_rows:
        exponent = row['header'][1]
        bound = (0x60 - ((100 << (exponent - 1)) >> 8)) << 8
        samples = ((27, 2, 3), (bound - 1, 1, 1), (-bound, 0, 0), (-bound, -1, 0),
                   (1, 32767, 0), (-2, -32767, 0), (1, 0, -32768),
                   (1, 0, 1 - bound), (0, 0, bound + 1))
        for changed, sample in product(range(3), samples):
            components = [(20 + n, 4 + n, 3) for n in range(3)]
            components[changed] = sample
            record = bytearray([0x93] * 64)
            record[6] = row['pointer_offset']
            for axis, (before, step, anchor) in enumerate(components):
                record[2 * axis:2 * axis + 2] = before.to_bytes(2, 'little', signed=True)
                for address, value in ((updates[axis], step), (anchors[axis], anchor)):
                    memory[address:address + 2] = value.to_bytes(2, 'little', signed=True)
            memory[record_address:record_address + len(record)] = record
            cpu.registers[:] = initial
            cpu.registers[PC] = 0xED1C
            taken_reject_site = None
            for _ in range(128):
                pc = cpu.registers[PC]
                if pc == 0x3FFF:
                    break
                cpu.run()
                if cpu.registers[PC] == 0xEDBF:
                    taken_reject_site = pc
            assert cpu.registers[PC] == 0x3FFF and cpu.registers[SP] == 0xC000
            outcome = 'accepted'
            expected_reject_site = None
            for axis, (before, step, anchor) in enumerate(components):
                summed = before + step
                result = summed - anchor
                if not -32768 <= summed <= 32767:
                    outcome = 'overflow'
                    expected_reject_site = reject_sum_overflow[axis]
                    break
                if not -bound <= summed < bound:
                    outcome = 'out_of_bounds'
                    expected_reject_site = reject_sum_bound[axis]
                    break
                if not -32768 <= result <= 32767:
                    outcome = 'overflow'
                    expected_reject_site = reject_delta_overflow[axis]
                    break
                if not -bound <= result < bound:
                    outcome = 'out_of_bounds'
                    expected_reject_site = reject_delta_bound[axis]
                    break
                record[2 * axis:2 * axis + 2] = result.to_bytes(2, 'little', signed=True)
            if outcome != 'accepted':
                record[:2] = b'\x00\x80'
                record[0x18] = 0xFF
                checked_reject_sites.add(taken_reject_site)
            assert taken_reject_site == expected_reject_site
            assert bytes(memory[record_address:record_address + len(record)]) == record
            counts[outcome] += 1
    assert counts == {'accepted': 24, 'overflow': 36, 'out_of_bounds': 48}
    assert checked_reject_sites == set(reject_sum_overflow + reject_sum_bound + reject_delta_overflow + reject_delta_bound)
    return dict(cases=sum(counts.values()), outcomes=dict(counts), exact_record_bytes_checked=True,
                checked_reject_sites=sorted(checked_reject_sites))


def inspect_s3d_models(older, current):
    from CheckActionObjectCopy import packet

    origin = 0xC000
    table = 0xEF74
    initializer = bytes.fromhex('2174EF11006D010001EDB0C9')
    resolver = bytes.fromhex('ED73BCEDDD6E06266DF9E12346CB78C2BBED')
    assert older[0x0C2D:0x0C2D + len(initializer)] == initializer
    assert older[0x2D1C:0x2D1C + len(resolver)] == resolver
    assert older[0x2D2E:0x2D39] == bytes.fromhex('CBB83E0690216400323AED')
    assert older[0x2DBB:0x2DBF] == bytes.fromhex('310000C9')

    memory = [0] * 65536
    memory[origin:origin + len(older)] = older
    stack = 0xBFFE
    memory[stack:stack + 2] = [0xFF, 0x3F]
    initial = get_registers(dict(SP=stack, IX=0x8000), None, False)
    cpu = Simulator(memory)
    cpu.registers[:] = initial
    cpu.run(start=0xCC2D, stop=0x3FFF)
    assert bytes(memory[0x6D00:0x6E00]) == older[table - origin:table - origin + 0x100]

    rows = []
    for index, preview_index in enumerate((8, 7, 9, 10)):
        name = MODEL_NAMES[preview_index]
        offset = 4 * index
        near, far = (int.from_bytes(bytes(memory[start:start + 2]), 'little')
                     for start in (0x6D00 + offset, 0x6D02 + offset))
        assert near == far
        source_packet = packet(older, near - origin)
        target = records(current, preview_index * 4)['pointer']
        assert target - near == 0x333 and source_packet == packet(current, target - origin)
        model, groups, primitives = source_packet
        assert model[1] in (2, 3)
        rows.append(dict(name=name, pointer_offset=offset, older=near, current=target,
                         header=list(model[:2]), bytes=len(model), groups=groups, primitives=len(primitives)))
        for pointer_offset, second_header in product((offset, offset + 2), range(256)):
            memory[0x8006], memory[near + 1] = pointer_offset, second_header
            cpu.registers[:] = initial
            stop = 0x3FFF if second_header & 0x80 else 0xED2E
            cpu.run(start=0xED1C, stop=stop)
            assert cpu.registers[PC] == stop and cpu.registers[B] == second_header
            assert cpu.registers[SP] == (0xC000 if second_header & 0x80 else 0x6D02 + pointer_offset)
            assert memory[0xEDBC:0xEDBE] == [0xFE, 0xBF]
        memory[near + 1] = model[1]
    assert older[0x300C:0x324E] == current[0x333F:0x3581]
    update = check_s3d_coordinate_update(cpu, memory, initial, rows)
    sources, _, _ = load_sources()
    source = next(row for row in sources if row['member'] == 'awk4.trd' and row['name'] == 'S3D     C')
    lines = source['content'].split(b'\r')
    assert lines[680] == b'Precord' and lines[687].strip() == b'LD B,(HL):BIT 7,B:JP NZ,Stk1'
    assert lines[703].split() == [b'Stpx_', b'LD', b'HL,0']
    assert lines[718].split() == [b'Stpy_', b'LD', b'HL,0']
    assert lines[735].split() == [b'Stpz_', b'LD', b'HL,0']
    assert lines[754] == b'Exes'
    return dict(file='awk2.trd:S3D.C', sha256=sha256(older).hexdigest(),
                table_source=table, copied_to=0x6D00, copied_bytes=256,
                exact_model_packets=rows, common_packet_bytes=sum(row['bytes'] for row in rows),
                common_primitives=sum(row['primitives'] for row in rows),
                header_consumer=0xED1C, tested_header_bit=7, gate_cases=len(rows) * 2 * 256,
                bit7_returns_before_scaling=True, clear_bit_stops_before_scaling=True,
                synthetic_header_bits_tested=True, original_selected_headers_have_bit7_clear=True,
                source_coordinate_update=dict(file='awk4.trd:S3D.C', symbol='Precord', line=681,
                                              sha256=source['sha256'], **update),
                alternate_paths_and_authored_bit7_meaning_exhausted=False)


def inspect_archived_d3d(archives):
    path = archives / 'ArchiveAwakenSources.zip'
    with ZipFile(path) as archive:
        origin, previous, _ = read_entry(archive.read('awk6.trd'), b'D3D     C')
        s3d_origin, s3d, _ = read_entry(archive.read('awk2.trd'), b'S3D.C   C')
    current = payload(6)
    assert origin == 0xC000 and len(previous) == len(current) == 0x3E6A
    assert s3d_origin == 0xC000 and len(s3d) == 0x3F17
    calls = []
    for address, before, after in ((0xE0D5, 0xBAFE, 0xBD08), (0xE0FC, 0xA478, 0xA380),
                                   (0xE109, 0xA466, 0xA36E), (0xE114, 0xA466, 0xA36E),
                                   (0xE135, 0xA488, 0xA390), (0xE138, 0xA925, 0xA82D),
                                   (0xE166, 0xA488, 0xA390), (0xE16D, 0xA93B, 0xA843)):
        offset = address - origin
        assert previous[offset:offset + 3] == b'\xCD' + before.to_bytes(2, 'little')
        assert current[offset:offset + 3] == b'\xCD' + after.to_bytes(2, 'little')
        calls.append(dict(PC=address, previous_target=before, current_target=after))
    differences = [index for index, pair in enumerate(zip(previous, current, strict=True)) if pair[0] != pair[1]]
    assert differences == [row['PC'] - origin + byte for row in calls for byte in (1, 2)]
    return dict(archive=path.name, member='awk6.trd', logical_size=len(current),
                different_bytes=len(differences), changed_calls=calls,
                earlier_S3D=inspect_s3d_models(s3d, current),
                model_packets_identical=True)


def inspect_current_model_exponents():
    reports = ROOT / 'Tools/Disasm/Reports'
    primary = json.loads((reports / 'ActionModelPacketsVerification.json').read_bytes())['packets']
    tail = json.loads((reports / 'ActionModelTailVerification.json').read_bytes())['packets']
    source = payload(24)
    action = payload(17)
    origin = 0x6000
    table = action[0x9E00 - origin:0x9F00 - origin]
    offsets = [int.from_bytes(table[index:index + 2], 'little') - 0xC000 for index in range(0, 256, 2)]
    assert set(offsets) == {packet['offset'] for packet in primary}
    assert all(source[packet['offset'] + 1] == packet['scale_exponent'] for packet in primary)
    assert len(tail) == 7 and not set(offsets).intersection(packet['offset'] for packet in tail)
    counts = Counter(source[packet['offset'] + 1] for packet in (*primary, *tail))
    assert counts == {1: 12, 2: 46, 3: 15, 4: 7, 5: 22}

    # По #AADA весь второй байт заголовка загружается в H.
    reader = bytes.fromhex('6F 269E 7E 2C 66 6F 3E14 CD1BAB 7E 23 66 6F 3E10 CD1BAB C9')
    assert action[0xAACC - origin:0xAAE2 - origin] == reader
    consumers = {
        0x79E8: ('SpawnAlternate', '7C F5 CD80EB'),
        0x7C22: ('ScheduleSpawn', '7C F5 CD80EB'),
        0x7E8C: ('FinishSpawnRecord', '7C FE04 3E02 2001 3D DD7725'),
        0xE1B6: ('RenderSceneFrame', '3E06 94 32C8E1 3232E2 326BE2'),
        0xE591: ('PrepareRecordScale', '3E06 94 21C800 329EE5'),
        0xEA3A: ('PrepareLargeEffect', '7C 08 DD6E00'),
        0xF6EF: ('StartSmallRecordEffect', '7C 08 DD6E00'),
    }
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    instructions = next(group['instructions'] for group in flow if group['name'] == 'Action')
    entry_calls = {row['address']: row['offset'] for row in instructions if row['operation'] == 'CALL #AACC'}
    assert entry_calls.keys() == consumers.keys()
    for pc, (_, instructions_after_call) in consumers.items():
        expected = bytes.fromhex('CDCCAA ' + instructions_after_call)
        # Нижние участки ACTION перенесены при загрузке, нужен дисковый offset.
        start = entry_calls[pc]
        assert action[start:start + len(expected)] == expected
    return dict(model_payload_sha256=sha256(source).hexdigest(), pointers=len(offsets),
                primary_models=len(primary), additional_models=len(tail),
                exponent_counts=dict(sorted(counts.items())), bit7_set_in_physical_exponents=0,
                header_read_into_H=0xAADA, direct_consumers=consumers,
                consumer_disk_payload_offsets=entry_calls,
                computed_callers_and_runtime_writers_exhausted=False)


def inspect_page_producer(archives):
    images = []
    for bundle, member, stream_offset in (
        ('ArchiveAwakenAuthor.zip', 'AWAKEN_D.SCL', 0x21236),
        ('ArchiveCity53.zip', 'CITY53.SCL', 0x324F1),
    ):
        with ZipFile(archives / bundle) as archive:
            image = archive.read(member)
        _, codec, page = next(stream for stream in iter_packed_streams(image)
                              if stream[0] == stream_offset)
        packed_length = int.from_bytes(image[stream_offset + 4:stream_offset + 6], 'little')
        directory = stream_offset + packed_length
        assert codec == 'HR' and image[directory:directory + 13] == b'PAGE    C\x00\xC0\x3A\x35'
        assert len(page) == 0x353A
        images.append((member, stream_offset, page))
    assert images[0][2] == images[1][2]
    page = images[0][2]
    origin = 0xC000
    producer = re.compile(rb'\x3A(..)\x47\x3A(..)\xB0\x3E\x01\x28\x01\xAF\x32(..)', re.S)
    matches = list(producer.finditer(page))
    assert len(matches) == 1
    match = matches[0]
    operands = [int.from_bytes(raw, 'little') for raw in match.groups()]
    assert match.start() + origin == 0xD08D and operands == [0x8E20, 0x8E1E, 0xF528]
    code = {
        0xD0E8: 'C1 78 E680 2128F5 B6 77 CBB8',
        0xD1DF: '3A28F5 DDB601 FAF6D1 DD6E0A DD660B ED42',
        0xD20D: '3A28F5 FDB601 FA28D2 FD6E0A FD660B ED42',
        0xD28E: '2A28F5 E5 C33AD0',
        0xD376: 'ED5328F5',
        0xD3A7: '2128F5 CDD5D3',
        0xD3D5: '2128F5 CB46 282D',
        0xDA84: 'FD2128F5 FDCB0046 2808',
    }
    for pc, encoded in code.items():
        expected = bytes.fromhex(encoded)
        assert page[pc - origin:pc - origin + len(expected)] == expected, hex(pc)
    return dict(members=[dict(file=name, packed_offset=offset) for name, offset, _ in images],
                expanded_sha256=sha256(page).hexdigest(), bytes_compared=len(page), origin=origin,
                phase_producer=match.start() + origin, phase_addresses=operands[:2][::-1],
                header=operands[2], bit7_writer=0xD0E9, queue_readers=[0xD1DF, 0xD20D],
                node_header_save=0xD28E, node_header_restore=0xD376, bit0_tests=[0xD3D8, 0xDA88],
                verified_bytes=code, model_table=inspect_page_model_table(page),
                current_upper_bits_global_semantics_proved=False)


def inspect_index_displacements(flow, functions, fixed_header, upper_header):
    targets = fixed_header|upper_header
    bases = {(address-displacement)&0xFFFF for address in targets for displacement in range(-128,128)}
    code = {(group['name'],row['address']):row for group in flow for row in group['instructions']}
    expected = {
        'IX': [('Help',0xDB0F,0xDB7C),('Controls',0xD966,0x9B24),('Controls',0xDE39,0x9BA4)],
        'IY': [('Action',0x68C9,0x9B27),('Action',0x69C8,0x9B27),('Action',0x6B35,0x9B27),
               ('Action',0x7DC4,0x9B1B),('Action',0x7E9D,0x9B27),('Action',0x7EB3,0x9B27),
               ('Action',0xCB25,0x9B8D),('Action',0xF0C2,0x9B1B),('ThreeD',0xCB25,0x9B8D),
               ('Controls',0xD96C,0x9B1B)],
    }
    candidates = []
    for pair,wanted in expected.items():
        analysis = constant_HL_candidates(flow,functions,bases,observed_pair=pair)
        found = [(hit['region'],hit['instruction_prefix'][-1]['address'],hit['value']) for hit in analysis['candidates']]
        assert found==wanted
        for region,pc,base in found:
            row = code[region,pc]
            owner = next(f for f in functions if f['region']==region and f['slot']==row['slot']
                         and f['offset']<=row['offset']<f['end_offset'])
            candidates.append(dict(region=region,PC=pc,pair=pair,base=base,owner=owner['name'],path=owner['path'],
                required_displacements=sorted(address-base for address in targets if -128<=address-base<=127)))

    # Соединяем исходный шаг вектора с двумя чтениями второй компоненты в общем предикате.
    assert 0x9B27+8*12==0x9B87
    near_reads = []
    for pc,address in ((0x6A40,0x9B8E),(0x6A43,0x9B8D)):
        operand = indexed_access(bytes.fromhex(code['Action',pc]['hex']))
        assert operand[0]=='IY' and operand[3]=='read' and 0x9B87+operand[1]==address
        near_reads.append(dict(PC=pc,displacement=operand[1],address=address))
    calls = sorted(pc for (region,pc),row in code.items()
                   if region=='Action' and row['operation']=='CALL #6A29')
    assert calls==[0x69CF,0x6B3C,0x7EAA]
    # Оба слова HELP попадают в те же верхние числовые адреса, но только в банке справки.
    assert code['Help',0xDB13]['operation']=='LD (IX+#00),L'
    assert code['Help',0xDB16]['operation']=='LD (IX+#01),H'
    assert 0xDB7C+2*8+1==0xDB8D and 0xDB7C+2*9==0xDB8E
    return dict(signed_displacement_limits=[-128,127], candidate_base_count=len(bases),
        constant_index_base_candidates=candidates,
        wide_predicate_overlap=dict(calls=calls,row_index=8,vector_base=0x9B87,reads=near_reads,
            requires_the_iteration_and_acceptance_of_first_component=True,
            global_gameplay_reach_proved=False),
        help_cache_overlap=dict(original_bank=7,line_indices=[8,9],writes=[0xDB13,0xDB16]),
        runtime_derived_index_bases_exhausted=False)


def inspect_current_header_addresses():
    reports = ROOT/'Tools/Disasm/Reports'
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(DISK).hexdigest()==manifest['sha256']
    entries = {entry['slot']:entry for entry in manifest['entries']}
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    functions_bytes = (reports/'Functions.json').read_bytes()
    flow,functions = json.loads(flow_bytes),json.loads(functions_bytes)
    fixed_header = {0x9B8D,0x9B8E}
    upper_header = {address+0x4000 for address in fixed_header}
    candidates = []
    checked = 0
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset']+row['offset']
            assert DISK[offset:offset+len(raw)] == raw
            checked += 1
            operand = absolute_operand(raw)
            if operand is None:
                continue
            mode,address,width = operand
            if upper_header.intersection((address+i)&0xFFFF for i in range(width or 2)):
                candidates.append(dict(region=group['name'],PC=row['address'],operation=row['operation'],mode=mode))
    assert not candidates
    targets = fixed_header|upper_header|{min(fixed_header)-1,min(upper_header)-1}
    prefixes = {pair:constant_HL_candidates(flow,functions,targets,observed_pair=pair)
                for pair in ('HL','IX','IY')}
    prefixes.update({pair:constant_pair_candidates(flow,functions,targets,pair) for pair in ('DE','BC')})
    for pair,analysis in prefixes.items():
        expected = [(phase,pc,0x9B8D) for phase in ('Action','ThreeD')
                    for pc in {'HL':(0xC99B,),'IY':(0xCB25,)}.get(pair,())]
        assert [(hit['region'],hit['instruction_prefix'][-1]['address'],hit['value'])
                for hit in analysis['candidates']] == expected
    return dict(control_flow_sha256=sha256(flow_bytes).hexdigest(),functions_sha256=sha256(functions_bytes).hexdigest(),
                original_instructions_checked=checked,upper_alias_physical_bank=2,
                upper_alias_explicit_candidates=candidates,constant_prefix_targets=sorted(targets),
                exact_constant_prefixes=prefixes,
                indexed_displacement_domain=inspect_index_displacements(flow,functions,fixed_header,upper_header),
                index_displacements_and_runtime_pointers_exhausted=False)


def inspect():
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    space, _ = read_space_file(archives / 'ArchiveAwakenSpace.zip')
    with ZipFile(archives / 'ArchiveAwakenAuthor.zip') as archive:
        demo = unpack(archive.read('AWAKEN_D.SCL'), MAIN)
    with ZipFile(archives / 'ArchiveAwakenSources.zip') as archive:
        origin, sp, _ = read_entry(archive.read('awk5.trd'), b'SP      C')
    assert origin == 0x6000
    cases = (
        ('SPACE.C', space, 0xD0F2, 0x9AA0, 0x9AA2, 0x9A9E),
        ('AWAKEN_D', demo, 0xD0EC, 0x921E, 0x9220, 0xA52D),
        ('SP.C', sp, 0xE13D, 0x9B12, 0x9B14, 0x9B8C),
        ('ACTION', payload(17), 0xE135, 0x9B12, 0x9B14, 0x9B8D),
    )

    def word(value):
        return value.to_bytes(2, 'little')

    initial = get_registers(dict(SP=0xBFFE, BC=0x1234), None, False)
    results = []
    for name, image, producer, p0, p2, mode in cases:
        memory = [0] * 65536
        memory[0x6000:0x6000 + len(image)] = image
        cpu = Simulator(memory)
        body = b'\x3A' + word(p2) + b'\x47\x3A' + word(p0) + b'\xB0\x3E\x01\x28\x01\xAF\x32' + word(mode)
        assert bytes(memory[producer:producer + len(body)]) == body
        assert memory[mode] == 0
        for phase0, phase2 in product(range(256), repeat=2):
            old_mode = (phase0 * 17 + phase2 * 29) & 255
            memory[p0], memory[p2], memory[mode] = phase0, phase2, old_mode
            cpu.registers[:] = initial
            cpu.run(start=producer, stop=producer + len(body))
            expected = int(not (phase0 | phase2))
            assert (memory[mode], cpu.registers[A], cpu.registers[B], cpu.registers[F], cpu.registers[SP]) == (
                expected, expected, phase2, 0x44, 0xBFFE)
        results.append(dict(file=name, sha256=sha256(image).hexdigest(), phase_producer=producer,
                            phase_addresses=[p0, p2], header=mode, producer_body=body.hex(),
                            phase_pairs_checked=65536, producer_results=[0, 1]))

    cases_with_queue_bit = (
        (results[0], space, 0x6000, 0xD1F8, 0x9A9E, ((0xD613, 'IX', 0xD62A), (0xD641, 'IY', 0xD65C))),
        (results[1], demo, 0x6000, 0xD1F9, 0xA52D, ((0xD468, 'IX', 0xD47F), (0xD496, 'IY', 0xD4B1))),
    )
    preview = payload(6)
    preview_result = dict(file='D3D', slot=6, sha256=sha256(preview).hexdigest(),
                          physical_bank=4, header=0xCEFA)
    cases_with_queue_bit += (
        (preview_result, preview, 0xC000, 0xED42, 0xCEFA, ((0xEE38, 'IX', 0xEE4F), (0xEE66, 'IY', 0xEE81))),
    )
    preview_key_comparisons = {
        0xEE41: 'DD6E0A DD660B ED42', 0xEE4F: 'DD6E0C DD660D ED52',
        0xEE6F: 'FD6E0A FD660B ED42', 0xEE81: 'FD6E0C FD660D ED52',
    }
    for pc, encoded in preview_key_comparisons.items():
        expected = bytes.fromhex(encoded)
        assert preview[pc - 0xC000:pc - 0xC000 + len(expected)] == expected
    preview_result['second_key_offset_in_node'] = 0x0C
    preview_result['first_key_offset_in_node'] = 0x0A
    preview_result['key_comparisons'] = preview_key_comparisons
    for result, image, origin, writer, mode, readers in cases_with_queue_bit:
        memory = [0] * 65536
        memory[origin:origin + len(image)] = image
        cpu = Simulator(memory)
        body = b'\x78\xE6\x80\x21' + word(mode) + b'\xB6\x77\xCB\xB8'
        assert memory[writer - 1] == 0xC1
        assert bytes(memory[writer:writer + len(body)]) == body
        for value, header_high in product(range(256), (0x06, 0x86)):
            memory[mode] = value
            cpu.registers[:] = initial
            cpu.registers[B] = header_high
            cpu.run(start=writer, stop=writer + len(body))
            assert memory[mode] == value | (header_high & 0x80)
            assert cpu.registers[B] == 6 and cpu.registers[SP] == 0xBFFE
        reader_results = []
        for pc, register, target in readers:
            prefix = 0xDD if register == 'IX' else 0xFD
            body = b'\x3A' + word(mode) + bytes((prefix, 0xB6, 1, 0xFA)) + word(target)
            assert bytes(memory[pc:pc + len(body)]) == body
            counts = {False: 0, True: 0}
            for value, node in product(range(256), repeat=2):
                memory[mode], memory[0x8F01] = value, node
                cpu.registers[:] = initial
                cpu.registers[8:12] = [0x8F, 0, 0x8F, 0]
                cpu.registers[PC] = pc
                for _ in range(3):
                    cpu.run()
                bypass = bool((value | node) & 0x80)
                assert (cpu.registers[A], cpu.registers[PC], cpu.registers[SP]) == (
                    value | node, target if bypass else pc + len(body), 0xBFFE)
                counts[bypass] += 1
            assert counts == {False: 16384, True: 49152}
            reader_results.append(dict(PC=pc, index_register=register, skip_depth_comparison=target,
                                       tested_byte_pairs=sum(counts.values()), taken=counts[True]))
        result.update(bit7_writer=writer, tested_bit7_writer_cases=512, queue_readers=reader_results)
        if result is not preview_result:
            result['early_bit7_writer'] = writer
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(), editions=results,
                current_D3D_queue=preview_result, archived_PAGE=inspect_page_producer(archives),
                archived_D3D=inspect_archived_d3d(archives),
                current_ACTION_model_exponents=inspect_current_model_exponents(),
                current_header_address_scope=inspect_current_header_addresses(),
                ordinary_phase_producer_shared=True, early_flag_from_model_header=True,
                current_upper_bits_global_semantics_proved=False, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ArchivedRenderHeaderModeVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены четыре производителя ModeBits, архивный PAGE и раннее использование бита 7')
