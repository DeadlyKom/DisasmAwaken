"""Условный инвариант смещений узлов ACTION, без исполнения CPU и сборки.

Документация ../../../Docs/ActionRenderQueueInsert.md#инвариант-адресов-узлов
"""
from collections import Counter
from hashlib import sha256
import json
import re

from CheckArchiveEngineSource import ROOT


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    code = {row['address']: row for region in flow if region['name'] == 'Action'
            for row in region['instructions']}

    def physical(row):
        data = bytes.fromhex(row['hex'])
        start = entries[row['slot']]['offset'] + row['offset']
        assert disk[start:start + len(data)] == data
        return data

    expected = {
        0xE0CB: 'LD HL,#0001', 0xE0CE: 'LD (#9BA1),HL',
        0xE44C: 'LD A,(#9BA2)', 0xE44F: 'CP #FC', 0xE451: 'JP Z,#E4A6',
        0xE462: 'LD A,(#9BA2)', 0xE465: 'CP #FC', 0xE467: 'JR Z,#E4A6',
        0xE474: 'LD A,(#9BA2)', 0xE477: 'CP #FC', 0xE479: 'JR Z,#E4A6',
        0xE486: 'ADD A,#0E', 0xE488: 'LD (#9BA2),A',
        0xE454: 'LD L,A', 0xE455: 'LD H,#8F', 0xE457: 'LD A,(#9BA1)',
        0xE45A: 'LD (HL),A', 0xE45B: 'LD A,L', 0xE45C: 'LD (#9BA1),A',
        0xE469: 'LD (IX+#00),A', 0xE46C: 'LD L,A', 0xE46D: 'LD H,#8F',
        0xE46F: 'LD (HL),#01', 0xE47B: 'LD L,A', 0xE47C: 'LD H,#8F',
        0xE47E: 'LD A,(IX+#00)', 0xE481: 'LD (IX+#00),L',
        0xE484: 'LD (HL),A', 0xE485: 'LD A,L',
        0xE4FF: 'CP #01', 0xE501: 'RET Z', 0xE502: 'LD L,A', 0xE503: 'JP #E4B1',
    }
    for pc, operation in expected.items():
        assert code[pc]['operation'] == operation, (hex(pc), code[pc]['operation'])
        physical(code[pc])
    # Поиск абсолютных записей учитывает слова, перекрывающие каждый байт состояния.
    writers = []
    skipped = {0x8F00 + 14 * node + field for node in range(18) for field in (1, 2)}

    def absolute_queue_accesses(operation):
        if operation.startswith(('IN ', 'OUT ')):
            return []
        matches = []
        pair = r'(?:HL|DE|BC|SP|IX|IY)'
        for match in re.finditer(r'\(#([0-9A-F]{4})\)', operation):
            target = int(match[1], 16)
            width = 2 if re.fullmatch(
                r'LD (?:' + pair + r',\(#[0-9A-F]{4}\)|\(#[0-9A-F]{4}\),' + pair + r')', operation
            ) else 1
            overlap = skipped.intersection((target + n) & 65535 for n in range(width))
            matches.append(dict(target=target, width=width, overlap=sorted(overlap)))
        return matches

    # Контроль смежного слова, байта, непересекающейся записи и порта.
    direct_controls = [
        ('LD HL,(#8F00)', {0x8F01}), ('LD (#8F02),HL', {0x8F02}),
        ('LD A,(#8F01)', {0x8F01}), ('LD (#8F00),A', set()),
        ('OUT (#8F01),A', set()), ('LD IX,(#8F0E)', {0x8F0F}),
    ]
    for operation, expected_overlap in direct_controls:
        actual_overlap = set().union(*(set(row['overlap']) for row in absolute_queue_accesses(operation)))
        assert actual_overlap == expected_overlap
    direct_queue_hits, absolute_operands, checked_instructions = [], 0, 0
    page_pointers = []
    flight_regions = {'Action', 'ActionBoot', 'Controls', 'ThreeD', 'Voxel'}
    flight_instructions = 0
    for region in flow:
        for row in region['instructions']:
            physical(row)
            checked_instructions += 1
            if region['name'] in flight_regions:
                flight_instructions += 1
                operation = row['operation']
                # Поиск явной полной базы либо непосредственной загрузки старшего байта указателя.
                if re.search(r'#8F[0-9A-F]{2}(?![0-9A-F])', operation) or re.fullmatch(
                    r'LD (?:H|D|B|IXH|IYH),#8F', operation
                ):
                    page_pointers.append(dict(region=region['name'], pc=row['address'],
                        operation=operation, slot=row['slot'], offset=row['offset']))
            accesses = absolute_queue_accesses(row['operation'])
            absolute_operands += len(accesses)
            direct_queue_hits.extend(dict(region=region['name'], pc=row['address'],
                operation=row['operation'], **access) for access in accesses if access['overlap'])
            data = bytes.fromhex(row['hex'])
            target, width = None, 2
            if data[0] in (0x22, 0x32):
                target = int.from_bytes(data[1:3], 'little')
                width = 1 if data[0] == 0x32 else 2
            elif len(data) == 4 and (
                data[:2] in (b'\xED\x43', b'\xED\x53', b'\xED\x63', b'\xED\x73')
                or data[:2] in (b'\xDD\x22', b'\xFD\x22')
            ):
                target = int.from_bytes(data[2:4], 'little')
            if target is not None and {0x9BA1, 0x9BA2}.intersection(
                (target + offset) & 65535 for offset in range(width)
            ):
                physical(row)
                writers.append(dict(region=region['name'], pc=row['address'], operation=row['operation']))
    assert {row['pc'] for row in writers if row['region'] == 'Action'} == {0xE0CE, 0xE45C, 0xE488}
    assert checked_instructions == 50957 and absolute_operands == 4315 and not direct_queue_hits
    assert flight_instructions == 25702
    assert [(row['region'], row['pc'], row['operation'], row['slot']) for row in page_pointers] == [
        ('Action', 0xE41E, 'LD IXH,#8F', 17),
        ('Action', 0xE42E, 'LD IYH,#8F', 17),
        ('Action', 0xE455, 'LD H,#8F', 17),
        ('Action', 0xE46D, 'LD H,#8F', 17),
        ('Action', 0xE47C, 'LD H,#8F', 17),
        ('Action', 0xE4AC, 'LD H,#8F', 17),
    ]
    # Все локальные пути к записям должны проходить успешную проверку FC.
    body = {pc: row for pc, row in code.items() if 0xE40F <= pc < 0xE4A6}
    pending, visited, stores = [(0xE40F, False)], set(), set()
    while pending:
        pc, guarded = pending.pop()
        if pc in (0xE4A6, 0xE0E2) or (pc, guarded) in visited:
            continue
        visited.add((pc, guarded))
        assert pc in body
        row = body[pc]
        operation = row['operation']
        data = physical(row)
        if operation.startswith(('LD (', 'PUSH ')):
            assert guarded, (hex(pc), operation)
            stores.add(pc)
        branch = re.fullmatch(r'(JR|JP) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', operation)
        if branch:
            pending.append((int(branch[3], 16), guarded))
            if branch[2] is None:
                continue
        else:
            assert not operation.startswith(('CALL ', 'RET', 'RST ', 'JP ', 'JR '))
        pending.append((pc + len(data), guarded or pc in (0xE451, 0xE467, 0xE479)))
    assert {pc for pc, guarded in visited} == set(body)
    # Расчёт байтов узла по реальным PUSH/POP и однобайтовым сдвигам SP.
    payload = [row for pc, row in sorted(code.items()) if 0xE48D <= pc < 0xE4A3]
    loader = [row for pc, row in sorted(code.items()) if 0xE4BA <= pc < 0xE4D5]
    prefix = [code[pc]['operation'] for pc in (0xE48B, 0xE48C, 0xE4B6, 0xE4B7, 0xE4B8, 0xE4B9)]
    assert prefix == ['LD L,A', 'LD SP,HL', 'INC L', 'INC L', 'INC L', 'LD SP,HL']
    assert [row['operation'] for row in payload] == [
        'PUSH BC', 'LD HL,(#D7C4)', 'PUSH HL', 'LD HL,(#D9B6)', 'PUSH HL',
        'LD A,(#9B14)', 'PUSH AF', 'INC SP', 'LD HL,(#9B12)', 'PUSH HL',
        'LD HL,(#9B8D)', 'PUSH HL']
    assert [row['operation'] for row in loader] == [
        'POP HL', 'LD (#9B8D),HL', 'POP HL', 'LD (#9B12),HL', 'DEC SP',
        'POP AF', 'LD (#9B14),A', 'POP HL', 'LD (#D9B6),HL', 'POP DE',
        'LD (#D7C4),DE', 'POP BC', 'LD (#D7A2),BC']

    def stack_offsets(rows, cursor):
        reads, writes = Counter(), Counter()
        for row in rows:
            operation = row['operation']
            physical(row)
            if operation.startswith('PUSH '):
                cursor -= 2
                writes.update((cursor, cursor + 1))
            elif operation.startswith('POP '):
                reads.update((cursor, cursor + 1))
                cursor += 2
            elif operation == 'INC SP':
                cursor += 1
            elif operation == 'DEC SP':
                cursor -= 1
            else:
                assert 'SP' not in operation
        return cursor, reads, writes

    payload_SP, payload_reads, payload_writes = stack_offsets(payload, 14)
    loader_SP, loader_reads, loader_writes = stack_offsets(loader, 3)
    assert payload_SP == 3 and loader_SP == 14
    assert not payload_reads and not loader_writes
    assert set(payload_writes) == set(loader_reads) == set(range(3, 14))
    assert sum(payload_writes.values()) == sum(loader_reads.values()) == 12
    assert payload_writes[6] == loader_reads[6] == 2
    indexed = [row for pc, row in sorted(body.items()) if '(IX+' in row['operation'] or '(IY+' in row['operation']]
    assert [(row['address'], row['operation']) for row in indexed] == [
        (0xE423, 'LD L,(IX+#0C)'), (0xE426, 'LD H,(IX+#0D)'),
        (0xE431, 'LD A,(IX+#00)'), (0xE43A, 'LD L,(IY+#0C)'),
        (0xE43D, 'LD H,(IY+#0D)'), (0xE469, 'LD (IX+#00),A'),
        (0xE47E, 'LD A,(IX+#00)'), (0xE481, 'LD (IX+#00),L')]
    assert code[0xE4FD]['operation'] == 'POP HL' and code[0xE4FE]['operation'] == 'LD A,(HL)'
    for pc in (0xE48B, 0xE48C, 0xE4B6, 0xE4B7, 0xE4B8, 0xE4B9, 0xE4FD, 0xE4FE):
        physical(code[pc])
    # Замыкание FreeOffset от сброса до первого отказа без переполнения байта.
    offsets = list(range(0, 253, 14))
    assert offsets[-1] == 0xFC and len(offsets) == 19
    assert all((old + 14) & 255 == new for old, new in zip(offsets, offsets[1:]))
    # Индуктивная вставка свежего узла в каждую позицию корректной цепочки.
    cases = 0
    for count in range(18):
        old = offsets[:count]
        fresh = offsets[count]
        assert fresh not in old and fresh != 1
        for position in range(count + 1):
            chain = old[:position] + [fresh] + old[position:]
            links = {node: chain[index + 1] if index + 1 < len(chain) else 1
                     for index, node in enumerate(chain)}
            cursor, seen = chain[0], []
            while cursor != 1:
                assert cursor not in seen and cursor in offsets[:count + 1]
                seen.append(cursor)
                cursor = links[cursor]
            assert seen == chain and len(seen) == count + 1
            cases += 1
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        checked_transition_instructions=len(expected), body_instructions=len(body),
        guarded_store_sites=sorted(stores), absolute_state_writers=writers,
        main_registered_instructions_physically_checked=checked_instructions,
        main_absolute_memory_operands_checked=absolute_operands,
        direct_skipped_byte_accesses=direct_queue_hits,
        direct_overlap_control_cases=len(direct_controls),
        direct_search_excludes_ports_and_includes_overlapping_words=True,
        direct_search_exhausts_ROM_archives_generated_or_mutated_operands=False,
        flight_instructions_checked_for_explicit_page_pointers=flight_instructions,
        explicit_page_pointer_candidates=page_pointers,
        pointer_scan_scope='16_bit_8Fxx_literals_and_LD_H_D_B_IXH_IYH_8F_in_registered_flight_regions',
        arithmetic_memory_table_or_other_register_page_construction_exhausted=False,
        reachable_FreeOffset_states=offsets, node_offsets=offsets[:-1],
        node_address_min=0x8F00, node_address_max=0x8FFB,
        induction_position_cases=cases, all_old_list_permutations_enumerated=False,
        own_payload_written_offsets=sorted(payload_writes), own_loader_read_offsets=sorted(loader_reads),
        own_payload_byte_write_count=sum(payload_writes.values()),
        own_loader_byte_read_count=sum(loader_reads.values()),
        overwritten_and_reread_offset_06=True,
        node_link_offset=0, depth_comparison_offsets=[12, 13],
        skipped_offsets_under_queue_contract=[1, 2],
        requires_original_node_pointer_and_CPU_stack_outside_pool=True,
        called_renderers_and_AY_memory_domains_exhausted=False,
        arbitrary_old_order_requires_same_fresh_node_insertion_argument=True,
        original_selector_checks_only_end_link_01=True,
        requires_original_reset_before_queue_construction=True,
        requires_only_registered_state_updates_and_valid_initial_chain=True,
        external_indirect_stack_IRQ_and_generated_writers_exhausted=False,
        skipped_node_bytes_globally_unused_proved=False,
        CPU_execution=False, assembly_executed=False)
    (reports / 'ActionQueueAddressInvariantInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


if __name__ == '__main__':
    report = inspect()
    print('Смещений узлов:', len(report['node_offsets']), 'позиций вставки:', report['induction_position_cases'])
