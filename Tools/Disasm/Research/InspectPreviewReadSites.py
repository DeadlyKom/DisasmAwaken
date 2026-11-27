"""Полный перечень потенциальных чтений через указатели и CPU-стек в D3D.

Документация: ../../../Docs/PreviewRootSamples.md#полный-перечень-косвенных-чтений-d3d
"""
from collections import Counter, deque
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectPreviewRootReferences import sine_read_domains
from InspectZ80 import decoder
from CheckPreviewClipTablePages import CODES

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
BLOCK_READS = {'LDI', 'LDIR', 'LDD', 'LDDR', 'CPI', 'CPIR', 'CPD', 'CPDR',
               'OUTI', 'OTIR', 'OUTD', 'OTDR', 'RRD', 'RLD'}


def read_kind(operation):
    """Потенциальное чтение данных, без выборки команд и абсолютных операндов."""
    if operation in BLOCK_READS:
        return 'implicit_HL_or_block'
    if re.fullmatch(r'EX \(SP\),(?:HL|IX|IY)', operation):
        return 'stack_exchange'
    if operation.startswith('POP ') or re.fullmatch(
            r'RET(?: (?:NZ|Z|NC|C|PO|PE|P|M))?|RETI|RETN', operation):
        return 'CPU_stack'
    # Исключение ввода-вывода и косвенного перехода, который использует регистр как адрес команды.
    if operation.startswith(('IN ', 'OUT ', 'JP ')):
        return None
    operand = r'\((?:HL|DE|BC|(?:IX|IY)[+-]#[0-9A-F]{2})\)'
    if not re.search(operand, operation):
        return None
    # Исключение простой записи, остальные формы включают чтение либо чтение с изменением байта.
    if re.match(r'LD ' + operand + ',', operation):
        return None
    return 'indirect_data'


def seen_flag_read_domains(code, data):
    """Двадцать пар BIT/SET с обязательной исходной загрузкой HL=C24F."""
    sequences, protected, reads = [], set(), set()
    for index, row in enumerate(code):
        match = re.fullmatch(r'SET ([0-3]),\(HL\)', row['operation'])
        if not match:
            continue
        # Поиск только двух допустимых коротких форм, неизвестное продолжение не принимается.
        loads = [i for i in range(index - 3, index - 1)
                 if i >= 0 and code[i]['operation'] == 'LD HL,#C24F']
        assert len(loads) == 1
        sequence = code[loads[0]:index + 1]
        assert len(sequence) in (3, 4)
        assert sequence[1]['operation'] == f'BIT {match[1]},(HL)'
        if len(sequence) == 4:
            assert re.fullmatch(r'JP NZ,#[0-9A-F]{4}', sequence[2]['operation'])
        for before, after in zip(sequence, sequence[1:]):
            assert before['address'] + len(bytes.fromhex(before['hex'])) == after['address']
        # Защита от прямых и штатных табличных входов после обязательной загрузки указателя.
        protected.update(range(sequence[0]['address'] + 1,
                               row['address'] + len(bytes.fromhex(row['hex']))))
        pair = [sequence[1]['address'], row['address']]
        reads.update(pair)
        sequences.append(dict(pointer_load_PC=sequence[0]['address'],
            bit=int(match[1]), indirect_read_PCs=pair, address=0xC24F,
            instructions=[dict(PC=item['address'], operation=item['operation']) for item in sequence]))
    assert len(sequences) == 20 and len(reads) == 40
    assert Counter(row['bit'] for row in sequences) == {0: 5, 1: 5, 2: 5, 3: 5}
    for row in code:
        if re.match(r'(?:CALL|JP|JR|DJNZ) ', row['operation']):
            target = re.search(r'#([0-9A-F]{4})$', row['operation'])
            assert not target or int(target[1], 16) not in protected
    targets = {data[0xC00 + first * 16 + second] + 256 * data[0xD00 + first * 16 + second]
               for first in CODES for second in CODES}
    assert len(targets) == 71 and not targets.intersection(protected)
    return dict(sequences=sequences, indirect_read_PCs=sorted(reads),
        target=0xC24F, normal_dispatch_target_count=71,
        direct_D3D_and_normal_table_entries_preserve_pointer_load=True,
        instruction_operand_entries_checked=True,
        original_code_table_and_no_external_register_changes_required=True,
        arbitrary_indirect_or_other_region_entries_excluded=False)


def compose_IY_read_domain(code, functions, modified):
    owner = next(row for row in functions if row['name'] == 'ComposePreviewMatrix')
    body = {row['address']: row for row in code if owner['offset'] <= row['offset'] < owner['end_offset']}
    start = min(body)
    assert start == 0xD54C and body[0xD54E]['operation'] == 'LD IY,#CEFA'
    helpers = {0xD518, 0xD525, 0xD532, 0xD53F}
    for entry in helpers:
        rows = [row for row in code if entry <= row['address'] < entry + 13]
        assert len(rows) == 11 and all('IY' not in row['operation'] for row in rows)
    # Защита четырёх байтов загрузки IY от зарегистрированных физических записей D3D.
    load_bytes = set(range(0xD54E, 0xD552))
    for write in modified:
        if write.get('target_slot') == 6:
            changed = {0xC000 + write['target_offset'] + byte for byte in range(write['size'])}
            assert not changed.intersection(load_bytes)
    branch_pattern = r'(CALL|JP|JR) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})'
    pending, visited, reads, calls = deque([(start, False)]), set(), set(), set()
    while pending:
        pc, initialized = pending.popleft()
        if (pc, initialized) in visited:
            continue
        visited.add((pc, initialized))
        row = body[pc]
        operation = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        if operation == 'LD IY,#CEFA':
            assert pc == 0xD54E
            initialized = True
        elif 'IY' in operation:
            assert operation == 'BIT 0,(IY+#00)' and initialized
            reads.add(pc)
        if operation == 'RET':
            continue
        branch = re.fullmatch(branch_pattern, operation)
        if branch:
            kind, condition, target_hex = branch.groups()
            target = int(target_hex, 16)
            if kind == 'CALL':
                assert condition is None and target in helpers and initialized
                calls.add(pc)
                successors = [following]
            else:
                successors = [target] + ([following] if condition else [])
        else:
            assert not operation.startswith(('RET ', 'JP ', 'JR ', 'CALL ', 'RST ', 'DJNZ '))
            successors = [following]
        for target in successors:
            assert target in body
            pending.append((target, initialized))
    assert len(reads) == 8 and len(calls) == 27
    # Внешний прямой вход D3D не должен обходить обязательную загрузку IY.
    protected = {byte for row in body.values()
                 for byte in range(row['address'], row['address'] + len(bytes.fromhex(row['hex'])))}
    protected.discard(start)
    for row in code:
        if row['address'] not in body and re.match(r'(?:CALL|JP|JR|DJNZ) ', row['operation']):
            target = re.search(r'#([0-9A-F]{4})$', row['operation'])
            assert not target or int(target[1], 16) not in protected
    return dict(entry=start, pointer_load_PC=0xD54E, IY=0xCEFA,
        read_PCs=sorted(reads), target=0xCEFA, visited_states=len(visited),
        helper_CALL_sites=sorted(calls), registered_writes_do_not_change_pointer_load=True,
        direct_D3D_entries_do_not_bypass_pointer_load=True,
        original_code_and_no_external_IY_mutation_required=True,
        other_region_indirect_entries_and_complete_Flags_semantics_proved=False)


def price_separator_read_domain(code, data, report):
    """E100 читает тот же CR, который сразу после этого временно заменяет E101."""
    by_pc = {row['address']: row for row in code}
    for item in report['certificate']:
        assert by_pc[item['pc']]['operation'] == item['operation']
    assert by_pc[0xE0FF]['operation'] == 'DEC HL'
    assert by_pc[0xE100]['operation'] == 'LD A,(HL)'
    assert by_pc[0xE101]['operation'] == 'LD (HL),#0A'
    targets = []
    # Поиск CR в исходных байтах при каждой допустимой паре типа и собственного индекса.
    for skimmer, count in ((False, 7), (True, 4)):
        for index in range(count):
            working = bytearray(data)
            working[0xE8C] = 13 if index == 6 else 10
            start = 0xE99 if skimmer else 0xE40
            cursor = start
            for _ in range(index + 2):
                cursor = working.index(13, cursor) + 1
            target = 0xC000 + cursor - 1
            assert target < 0xCEFA and working[cursor - 1] == 13
            targets.append(dict(skimmer=skimmer, index=index, target=target, bytes_scanned=cursor - start))
    assert targets == report['targets']
    addresses = sorted({row['target'] for row in targets})
    assert addresses == report['distinct_target_addresses'] and len(addresses) == 10
    assert min(addresses) == 0xCE4F and max(addresses) == 0xCED9
    return dict(read_PCs=[0xE100], address_set=addresses, targets=targets,
        own_ship_indices=list(range(7)), own_skimmer_indices=list(range(4)),
        original_text_helper_contracts_and_no_external_mutation_required=True,
        arbitrary_indices_IRQ_and_global_caller_domain_proved=False)


def inspect():
    controls = {
        'LD A,(HL)': 'indirect_data', 'LD H,(HL)': 'indirect_data',
        'LD D,(IX+#01)': 'indirect_data', 'CP (HL)': 'indirect_data',
        'SET 3,(HL)': 'indirect_data', 'INC (IY-#01)': 'indirect_data',
        'RLC (IX+#02),B': 'indirect_data', 'LDIR': 'implicit_HL_or_block',
        'OTDR': 'implicit_HL_or_block', 'RRD': 'implicit_HL_or_block',
        'EX (SP),IX': 'stack_exchange', 'POP HL': 'CPU_stack',
        'RET NZ': 'CPU_stack', 'RETI': 'CPU_stack', 'RETN': 'CPU_stack',
        'LD (HL),A': None, 'LD (IX+#01),B': None, 'LD A,(#C500)': None,
        'LD (#C500),HL': None, 'JP (HL)': None, 'IN A,(C)': None,
        'OUT (C),A': None, 'INI': None, 'CALL #C500': None}
    for operation, expected in controls.items():
        assert read_kind(operation) == expected, operation
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {entry['slot']: entry for entry in manifest['entries']}
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    functions_bytes = (REPORTS / 'Functions.json').read_bytes()
    flow = json.loads(flow_bytes)
    functions = [row for row in json.loads(functions_bytes) if row['region'] == 'D3D']
    code = next(region['instructions'] for region in flow if region['name'] == 'D3D')
    modified_bytes = (REPORTS / 'ModifiedCode.json').read_bytes()
    IY_domain = compose_IY_read_domain(code, functions, json.loads(modified_bytes))
    IY_PCs = set(IY_domain['read_PCs'])
    entry = entries[6]
    assert entry['parameter'] == 0xC000
    data = disk[entry['offset']:entry['offset'] + entry['length']]
    memory = bytearray(65536)
    memory[0xC000:0xC000 + len(data)] = data
    disassembler = decoder(memory)
    sine_PCs = {pc for domain in sine_read_domains(flow)['domains'] for pc in domain['read_PCs']}
    # Проверка версии отдельного доказательства всех прямых вызовов табличных произведений D3D.
    product_bytes = (REPORTS / 'PreviewProductReadDomainsInspection.json').read_bytes()
    products = json.loads(product_bytes)
    assert products['passed'] and products['direct_D3D_calls_proved'] == 56
    assert products['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert products['functions_sha256'] == sha256(functions_bytes).hexdigest()
    assert products['original_disk_sha256'] == manifest['sha256']
    assert products['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewProductReadDomains.py').read_bytes()).hexdigest()
    product_PCs = set(products['indirect_read_PCs'])
    assert len(product_PCs) == 8 and not product_PCs.intersection(sine_PCs)
    seen_domains = seen_flag_read_domains(code, data)
    seen_PCs = set(seen_domains['indirect_read_PCs'])
    assert not seen_PCs.intersection(sine_PCs | product_PCs)
    # Проверка версии общего распространения H, включая зависимость от текущего классификатора чтений.
    page_flow_bytes = (REPORTS / 'PreviewHLPageFlowInspection.json').read_bytes()
    page_flow = json.loads(page_flow_bytes)
    assert page_flow['passed']
    assert page_flow['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert page_flow['functions_sha256'] == sha256(functions_bytes).hexdigest()
    assert page_flow['original_disk_sha256'] == manifest['sha256']
    assert page_flow['product_domain_report_sha256'] == sha256(product_bytes).hexdigest()
    assert page_flow['modified_code_sha256'] == sha256((REPORTS / 'ModifiedCode.json').read_bytes()).hexdigest()
    assert page_flow['read_classifier_sha256'] == sha256(Path(__file__).read_bytes()).hexdigest()
    assert page_flow['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewHLPageFlow.py').read_bytes()).hexdigest()
    page_PCs = {row['PC'] for row in page_flow['HL_read_sites'] if row['excludes_C500']}
    # Проверка индуктивной области двух указателей, исходный нулевой операнд не используется как значение.
    edge_bytes = (REPORTS / 'PreviewEdgePointerDomainsInspection.json').read_bytes()
    edges = json.loads(edge_bytes)
    assert edges['passed'] and edges['all_D3D_absolute_overlapping_writers_checked']
    assert edges['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert edges['functions_sha256'] == sha256(functions_bytes).hexdigest()
    assert edges['original_disk_sha256'] == manifest['sha256']
    assert edges['modified_code_sha256'] == page_flow['modified_code_sha256']
    assert edges['decoded_original_report_sha256'] == sha256(product_bytes).hexdigest()
    assert edges['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewEdgePointerDomains.py').read_bytes()).hexdigest()
    assert edges['H_transfer_producer_sha256'] == page_flow['producer_sha256']
    edge_PCs = set(edges['indirect_read_PCs'])
    assert len(edge_PCs) == 11
    fill_table_PCs = set(edges['fill_table_reads']['read_PCs'])
    assert fill_table_PCs == {0xD472, 0xD475, 0xD47D, 0xD482, 0xD49F, 0xD4A1, 0xD4A9}
    assert all(not set(range(low, high + 1)).intersection(range(0xC500, 0xC600))
        for low, high in edges['fill_table_reads']['address_domains'].values())
    mask_PCs = set(edges['mask_read_pages']['read_PCs'])
    assert mask_PCs == {0xD203, 0xD205, 0xD262, 0xD264, 0xD26C, 0xD270, 0xD274}
    assert edges['mask_read_pages']['address_domain'] == [0xC000, 0xC1FF]
    # Проверка адресов двух POP исходной таблицы моделей, отдельно от обычного CPU-стека.
    model_bytes = (REPORTS / 'PreviewModelRootExclusionInspection.json').read_bytes()
    models = json.loads(model_bytes)
    assert models['passed'] and models['C500_intersections'] == []
    assert models['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert models['functions_sha256'] == sha256(functions_bytes).hexdigest()
    assert models['original_disk_sha256'] == manifest['sha256']
    assert models['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewModelRootExclusion.py').read_bytes()).hexdigest()
    assert models['domain_producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewModelSPReads.py').read_bytes()).hexdigest()
    assert models['checked_CPU_report_sha256'] == sha256(
        (REPORTS / 'PreviewModelSPReadsVerification.json').read_bytes()).hexdigest()
    model_PCs = set(models['stack_read_PCs'])
    assert model_PCs == {0xED3F, 0xED41}
    object_bytes = (REPORTS / 'PreviewObjectPOPDomainInspection.json').read_bytes()
    objects = json.loads(object_bytes)
    assert objects['passed'] and objects['alternate_cursor_and_step_preserved_by_structural_checks']
    assert objects['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert objects['functions_sha256'] == sha256(functions_bytes).hexdigest()
    assert objects['original_disk_sha256'] == manifest['sha256']
    assert objects['decoded_report_sha256'] == sha256(product_bytes).hexdigest()
    assert objects['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewObjectPOPDomain.py').read_bytes()).hexdigest()
    assert objects['simulator_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/simulator.py').read_bytes()).hexdigest()
    object_PCs = set(objects['stack_read_PCs'])
    assert len(object_PCs) == 5 and not object_PCs.intersection(model_PCs)
    frame_bytes = (REPORTS / 'PreviewLookupReturnFramesInspection.json').read_bytes()
    frames = json.loads(frame_bytes)
    assert frames['passed'] and frames['direct_CALL_initializes_return_word_before_RET']
    assert frames['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert frames['functions_sha256'] == sha256(functions_bytes).hexdigest()
    assert frames['original_disk_sha256'] == manifest['sha256']
    assert frames['product_domain_report_sha256'] == sha256(product_bytes).hexdigest()
    assert frames['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewLookupReturnFrames.py').read_bytes()).hexdigest()
    frame_PCs = set(frames['RET_PCs'])
    assert frame_PCs == {0xD524, 0xD531, 0xD53E, 0xD54B}
    assert not frame_PCs.intersection(model_PCs | object_PCs)
    IX_bytes = (REPORTS / 'PreviewClippedIXDomainInspection.json').read_bytes()
    IX_domain = json.loads(IX_bytes)
    assert IX_domain['passed'] and IX_domain['indexed_load_CPU_cases'] == 2560
    assert IX_domain['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert IX_domain['functions_sha256'] == sha256(functions_bytes).hexdigest()
    assert IX_domain['original_disk_sha256'] == manifest['sha256']
    assert IX_domain['modified_code_sha256'] == sha256(modified_bytes).hexdigest()
    assert IX_domain['decoded_report_sha256'] == sha256(product_bytes).hexdigest()
    assert IX_domain['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewClippedIXDomain.py').read_bytes()).hexdigest()
    assert IX_domain['simulator_sha256'] == objects['simulator_sha256']
    IX_PCs = set(IX_domain['proof']['read_PCs'])
    assert len(IX_PCs) == 10
    C6_bytes = (REPORTS / 'PreviewC6ReadDomainsInspection.json').read_bytes()
    C6_domain = json.loads(C6_bytes)
    assert C6_domain['passed'] and C6_domain['isolated_read_CPU_cases'] == 9216
    assert C6_domain['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert C6_domain['functions_sha256'] == sha256(functions_bytes).hexdigest()
    assert C6_domain['original_disk_sha256'] == manifest['sha256']
    assert C6_domain['modified_code_sha256'] == sha256(modified_bytes).hexdigest()
    assert C6_domain['decoded_report_sha256'] == sha256(product_bytes).hexdigest()
    assert C6_domain['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewC6ReadDomains.py').read_bytes()).hexdigest()
    assert C6_domain['H_transfer_producer_sha256'] == page_flow['producer_sha256']
    assert C6_domain['read_classifier_sha256'] == sha256(Path(__file__).read_bytes()).hexdigest()
    assert C6_domain['simulator_sha256'] == objects['simulator_sha256']
    C6_PCs = set(C6_domain['read_PCs'])
    assert len(C6_PCs) == 36
    queue_bytes = (REPORTS / 'PreviewQueueNodeReadDomainsInspection.json').read_bytes()
    queue_domain = json.loads(queue_bytes)
    assert queue_domain['passed'] and queue_domain['isolated_read_CPU_cases'] == 6656
    assert queue_domain['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert queue_domain['functions_sha256'] == sha256(functions_bytes).hexdigest()
    assert queue_domain['original_disk_sha256'] == manifest['sha256']
    assert queue_domain['modified_code_sha256'] == sha256(modified_bytes).hexdigest()
    assert queue_domain['decoded_report_sha256'] == sha256(product_bytes).hexdigest()
    assert queue_domain['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewQueueNodeReadDomains.py').read_bytes()).hexdigest()
    assert queue_domain['H_transfer_producer_sha256'] == page_flow['producer_sha256']
    assert queue_domain['read_classifier_sha256'] == sha256(Path(__file__).read_bytes()).hexdigest()
    assert queue_domain['simulator_sha256'] == objects['simulator_sha256']
    queue_PCs = set(queue_domain['read_PCs'])
    assert len(queue_PCs) == 26
    assert queue_domain['render']['saved_HL_writer_PC'] == 0xEEF9
    assert queue_domain['render']['saved_HL_reader_PC'] == 0xEF55
    bounds_bytes = (REPORTS / 'PreviewBoundsTableReadsInspection.json').read_bytes()
    bounds_domain = json.loads(bounds_bytes)
    assert bounds_domain['passed'] and bounds_domain['isolated_read_CPU_cases'] == 1024
    assert bounds_domain['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert bounds_domain['modified_code_sha256'] == sha256(modified_bytes).hexdigest()
    assert bounds_domain['original_disk_sha256'] == manifest['sha256']
    assert bounds_domain['manifest_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes()).hexdigest()
    assert bounds_domain['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewBoundsTableReads.py').read_bytes()).hexdigest()
    assert bounds_domain['decoder_wrapper_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/InspectZ80.py').read_bytes()).hexdigest()
    assert bounds_domain['simulator_sha256'] == objects['simulator_sha256']
    bounds_PCs = set(bounds_domain['read_PCs'])
    assert bounds_PCs == {0xEDBC, 0xEDBE, 0xEDF5, 0xEDF7}
    group_bytes = (REPORTS / 'PreviewModelGroupReadDomainsInspection.json').read_bytes()
    group_domain = json.loads(group_bytes)
    assert group_domain['passed'] and group_domain['isolated_read_CPU_cases'] == 526
    assert group_domain['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert group_domain['modified_code_sha256'] == sha256(modified_bytes).hexdigest()
    assert group_domain['original_disk_sha256'] == manifest['sha256']
    assert group_domain['manifest_sha256'] == bounds_domain['manifest_sha256']
    assert group_domain['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewModelGroupReadDomains.py').read_bytes()).hexdigest()
    assert group_domain['model_parser_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/PreviewModelGroups.py').read_bytes()).hexdigest()
    assert group_domain['decoder_wrapper_sha256'] == bounds_domain['decoder_wrapper_sha256']
    assert group_domain['simulator_sha256'] == objects['simulator_sha256']
    group_PCs = set(group_domain['read_PCs'])
    assert group_PCs == {0xD84A, 0xD850, 0xD852, 0xD854, 0xD8AA, 0xD8B0, 0xD8B2, 0xD8B4, 0xDBD9}
    face_stream_bytes = (REPORTS / 'PreviewFaceStreamReadDomainsInspection.json').read_bytes()
    face_stream_domain = json.loads(face_stream_bytes)
    assert face_stream_domain['passed'] and face_stream_domain['isolated_original_instruction_CPU_cases'] == 5176
    assert face_stream_domain['stream_cases'] == 60
    assert face_stream_domain['last_index_prefix_CPU_cases'] == 1024
    assert face_stream_domain['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert face_stream_domain['modified_code_sha256'] == sha256(modified_bytes).hexdigest()
    assert face_stream_domain['original_disk_sha256'] == manifest['sha256']
    assert face_stream_domain['manifest_sha256'] == bounds_domain['manifest_sha256']
    assert face_stream_domain['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewFaceStreamReadDomains.py').read_bytes()).hexdigest()
    for path, digest in face_stream_domain['dependency_sha256'].items():
        assert not Path(path).is_absolute() and '..' not in Path(path).parts
        assert digest == sha256((ROOT / path).read_bytes()).hexdigest()
    face_stream_PCs = {int(pc, 16) for pc in face_stream_domain['address_sets']}
    assert len(face_stream_PCs) == 35
    assert all(not set(addresses).intersection(range(0xC500, 0xC600))
        for addresses in face_stream_domain['address_sets'].values())
    preserve_bytes = (REPORTS / 'PreviewPerspectiveReadPreservationInspection.json').read_bytes()
    preserve_domain = json.loads(preserve_bytes)
    assert preserve_domain['passed'] and preserve_domain['suffix_CPU_cases'] == 65567
    assert preserve_domain['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert preserve_domain['modified_code_sha256'] == sha256(modified_bytes).hexdigest()
    assert preserve_domain['original_disk_sha256'] == manifest['sha256']
    assert preserve_domain['manifest_sha256'] == bounds_domain['manifest_sha256']
    assert preserve_domain['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewPerspectiveReadPreservation.py').read_bytes()).hexdigest()
    assert preserve_domain['affine_producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/CheckPreviewPerspective.py').read_bytes()).hexdigest()
    assert preserve_domain['simulator_sha256'] == objects['simulator_sha256']
    assert preserve_domain['relative_read_offsets'] == {'DBAF': -5, 'DBB1': -6}
    assert preserve_domain['C5_addresses'] == [0xC5FE, 0xC5FF]
    preserve_PCs = {0xDBAF, 0xDBB1}
    price_bytes = (REPORTS / 'PreviewPriceSeparatorDomainInspection.json').read_bytes()
    price_report = json.loads(price_bytes)
    assert price_report['passed'] and price_report['original_disk_sha256'] == manifest['sha256']
    assert price_report['real_SkipCrRecords_CPU_calls'] == 2816
    price_domain = price_separator_read_domain(code, data, price_report)
    price_PCs = set(price_domain['read_PCs'])
    raster_bytes = (REPORTS / 'PreviewEdgeRasterReadDomainInspection.json').read_bytes()
    raster_domain = json.loads(raster_bytes)
    assert raster_domain['passed'] and raster_domain['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert raster_domain['original_disk_sha256'] == manifest['sha256']
    assert raster_domain['raster_original_code_sha256'] == sha256(data[0x1E1C:0x1F46]).hexdigest()
    assert raster_domain['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/CheckPreviewEdgeMaskPages.py').read_bytes()).hexdigest()
    assert raster_domain['simulator_sha256'] == objects['simulator_sha256']
    assert raster_domain['real_CPU_row_step_cases'] == 106496
    assert raster_domain['complete_edge_boundary_profiles'] == 108
    assert raster_domain['all_eight_pixel_read_sites_observed']
    assert raster_domain['conservative_read_addresses_inclusive'] == [0x4000, 0xA7FF]
    assert raster_domain['table_read_domains'] == {'DE3B': [0xCDB0, 0xCDBF], 'DE46': [0xCB00, 0xCBFF]}
    raster_PCs = set(raster_domain['pixel_read_sites']) | {0xDE3B, 0xDE46}
    assert raster_PCs == {0xDE3B, 0xDE46, 0xDE65, 0xDE76, 0xDE8E, 0xDEA4, 0xDEE1, 0xDEF2, 0xDF0A, 0xDF20}
    polygon_bytes = (REPORTS / 'PreviewPolygonReadWindowDomainInspection.json').read_bytes()
    polygon_domain = json.loads(polygon_bytes)
    assert polygon_domain['passed'] and polygon_domain['original_disk_sha256'] == manifest['sha256']
    assert polygon_domain['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert polygon_domain['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/CheckPreviewPolygonWindowDomain.py').read_bytes()).hexdigest()
    assert polygon_domain['pixel_read_to_store'] == {'D202': 0xD206, 'D261': 0xD265, 'D276': 0xD279}
    assert polygon_domain['pixel_read_address_domain_inclusive'] == [0x3900, 0x9EFF]
    polygon_PCs = {int(pc, 16) for pc in polygon_domain['pixel_read_to_store']}
    fill_stack_bytes = (REPORTS / 'PreviewFillStackReadsInspection.json').read_bytes()
    fill_stack = json.loads(fill_stack_bytes)
    assert fill_stack['passed'] and fill_stack['abstract_states'] == 560
    assert fill_stack['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert fill_stack['original_disk_sha256'] == manifest['sha256']
    assert fill_stack['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewFillStackReads.py').read_bytes()).hexdigest()
    assert fill_stack['parent_producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewFillStackDomain.py').read_bytes()).hexdigest()
    assert fill_stack['parent_report_sha256'] == sha256(
        (REPORTS / 'PreviewFillStackDomainInspection.json').read_bytes()).hexdigest()
    assert fill_stack['address_domain'] == [0xFFDA, 0xFFDF]
    fill_stack_PCs = set(fill_stack['read_PCs'])
    assert len(fill_stack_PCs) == 16 and 0xD517 in fill_stack_PCs
    arithmetic_bytes = (REPORTS / 'PreviewArithmeticStackReadsInspection.json').read_bytes()
    arithmetic = json.loads(arithmetic_bytes)
    assert arithmetic['passed'] and arithmetic['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert arithmetic['original_disk_sha256'] == manifest['sha256']
    assert arithmetic['functions_sha256'] == sha256(functions_bytes).hexdigest()
    assert arithmetic['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewArithmeticStackReads.py').read_bytes()).hexdigest()
    assert arithmetic['stack_walker_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewClipArithmeticStackDomains.py').read_bytes()).hexdigest()
    assert arithmetic['case_stack_walker_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewClipCaseStackDomains.py').read_bytes()).hexdigest()
    assert arithmetic['dispatcher_stack_walker_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewClipDispatcherStack.py').read_bytes()).hexdigest()
    assert arithmetic['conditional_absolute_read_bounds'] == [0x4000, 0xBFFF]
    arithmetic_PCs = set(arithmetic['read_PCs'])
    assert len(arithmetic_PCs) == 54
    face_stack_bytes = (REPORTS / 'PreviewFaceStackReadsInspection.json').read_bytes()
    face_stack = json.loads(face_stack_bytes)
    assert face_stack['passed'] and face_stack['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert face_stack['original_disk_sha256'] == manifest['sha256']
    assert face_stack['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewFaceStackReads.py').read_bytes()).hexdigest()
    assert face_stack['stack_walker_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewFaceStackDomain.py').read_bytes()).hexdigest()
    assert face_stack['simulator_sha256'] == objects['simulator_sha256']
    assert face_stack['exchange_CPU_cases'] == 65536
    assert face_stack['conditional_absolute_read_bounds'] == [0x4000, 0xBFFF]
    face_stack_PCs = set(face_stack['read_PCs'])
    assert len(face_stack_PCs) == 11 and 0xDFFA in face_stack_PCs
    simple_bytes = (REPORTS / 'PreviewSimpleStackReadsInspection.json').read_bytes()
    simple = json.loads(simple_bytes)
    assert simple['passed'] and simple['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert simple['original_disk_sha256'] == manifest['sha256']
    assert simple['functions_sha256'] == sha256(functions_bytes).hexdigest()
    assert simple['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewSimpleStackReads.py').read_bytes()).hexdigest()
    for name, digest in simple['dependency_sha256'].items():
        assert name in ('InspectPreviewMatrixStackDomains.py', 'InspectPreviewClipArithmeticStackDomains.py',
                        'InspectPreviewFaceTraversalStack.py')
        assert digest == sha256((ROOT / 'Tools/Disasm/Research' / name).read_bytes()).hexdigest()
    assert simple['conditional_absolute_read_bounds'] == [0x4000, 0xBFFF]
    simple_PCs = set(simple['read_PCs'])
    assert len(simple_PCs) == 36
    text_bytes = (REPORTS / 'PreviewTextStackReadsInspection.json').read_bytes()
    text_stack = json.loads(text_bytes)
    assert text_stack['passed'] and text_stack['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert text_stack['functions_sha256'] == sha256(functions_bytes).hexdigest()
    assert text_stack['original_disk_sha256'] == manifest['sha256']
    assert text_stack['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewTextStackReads.py').read_bytes()).hexdigest()
    assert text_stack['stack_walker_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewTextPrintStack.py').read_bytes()).hexdigest()
    route_start = entries[4]['offset'] + text_stack['route_table_file_offset']
    assert text_stack['route_table_sha256'] == sha256(disk[route_start:route_start + 512]).hexdigest()
    assert text_stack['conditional_absolute_read_bounds'] == [0x4000, 0xBFFF]
    text_stack_PCs = set(text_stack['read_PCs'])
    assert len(text_stack_PCs) == 7
    traversal_bytes = (REPORTS / 'PreviewTraversalStackReadsInspection.json').read_bytes()
    traversal = json.loads(traversal_bytes)
    assert traversal['passed'] and traversal['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert traversal['functions_sha256'] == sha256(functions_bytes).hexdigest()
    assert traversal['original_disk_sha256'] == manifest['sha256']
    assert traversal['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewTraversalStackReads.py').read_bytes()).hexdigest()
    for name, digest in traversal['dependency_sha256'].items():
        assert Path(name).name == name and name.endswith('.py')
        assert digest == sha256((ROOT / 'Tools/Disasm/Research' / name).read_bytes()).hexdigest()
    assert traversal['conditional_absolute_read_bounds'] == [0x4000, 0xBFFF]
    traversal_PCs = set(traversal['read_PCs'])
    assert len(traversal_PCs) == 12
    restored_bytes = (REPORTS / 'PreviewRestoredStackReadsInspection.json').read_bytes()
    restored = json.loads(restored_bytes)
    assert restored['passed'] and restored['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert restored['functions_sha256'] == sha256(functions_bytes).hexdigest()
    assert restored['original_disk_sha256'] == manifest['sha256']
    assert restored['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewRestoredStackReads.py').read_bytes()).hexdigest()
    for name, digest in restored['dependency_sha256'].items():
        assert Path(name).name == name and name.endswith('.py')
        assert digest == sha256((ROOT / 'Tools/Disasm/Research' / name).read_bytes()).hexdigest()
    assert restored['traversal_report_sha256'] == sha256(traversal_bytes).hexdigest()
    assert restored['conditional_absolute_read_bounds'] == [0x4000, 0xBFFF]
    restored_PCs = set(restored['read_PCs'])
    assert len(restored_PCs) == 12
    sites = []
    for row in code:
        # Сверка всего зарегистрированного D3D, а не только распознанных читателей.
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        # Сверка текста операции с новым декодированием исходных байтов.
        assert row['slot'] == 6 and row['address'] == 0xC000 + row['offset']
        decoded = disassembler.disassemble(row['address'], row['address'] + len(raw), 'h')
        assert len(decoded) == 1 and decoded[0].bytes == raw and decoded[0].operation == row['operation']
        kind = read_kind(row['operation'])
        if kind is None:
            continue
        owners = [item for item in functions if item['offset'] <= row['offset'] < item['end_offset']]
        assert owners
        owner = min(owners, key=lambda item: item['end_offset'] - item['offset'])
        sites.append(dict(PC=row['address'], operation=row['operation'], original_hex=row['hex'],
            slot=row['slot'], file_offset=row['offset'], kind=kind,
            function=owner['name'], path=owner['path'],
            C500_excluded_by_sequential_sine_domain=row['address'] in sine_PCs,
            C500_excluded_by_direct_D3D_product_caller_domain=row['address'] in product_PCs,
            C500_excluded_by_seen_flag_sequence=row['address'] in seen_PCs,
            C500_excluded_by_HL_page_flow=row['address'] in page_PCs,
            C500_excluded_by_initialized_edge_pointers=row['address'] in edge_PCs,
            C500_excluded_by_initial_fill_table_pages=row['address'] in fill_table_PCs,
            C500_excluded_by_fill_mask_page_invariant=row['address'] in mask_PCs,
            C500_excluded_by_original_model_POP_domain=row['address'] in model_PCs,
            C500_excluded_by_original_object_POP_domain=row['address'] in object_PCs,
            C500_excluded_by_borrowed_fill_stack=row['address'] in fill_stack_PCs,
            C500_excluded_by_fixed_RAM_arithmetic_stack=row['address'] in arithmetic_PCs,
            C500_excluded_by_fixed_RAM_face_stack=row['address'] in face_stack_PCs,
            C500_excluded_by_fixed_RAM_simple_stack=row['address'] in simple_PCs,
            C500_excluded_by_fixed_RAM_text_stack=row['address'] in text_stack_PCs,
            C500_excluded_by_fixed_RAM_traversal_stack=row['address'] in traversal_PCs,
            C500_excluded_by_fixed_RAM_restored_stack=row['address'] in restored_PCs,
            working_borrowed_fill_stack_word_provenance=row['address'] in fill_stack_PCs,
            working_direct_CALL_return_frame_provenance=row['address'] in frame_PCs,
            C500_excluded_by_Compose_IY_domain=row['address'] in IY_PCs,
            C500_excluded_by_ClippedFaces_IX_domain=row['address'] in IX_PCs,
            C500_excluded_by_C6_coordinate_domains=row['address'] in C6_PCs,
            C500_excluded_by_queue_node_domain=row['address'] in queue_PCs,
            C500_excluded_by_bounds_C3_domain=row['address'] in bounds_PCs,
            C500_excluded_by_original_model_group_domains=row['address'] in group_PCs,
            C500_excluded_by_original_face_stream_domains=row['address'] in face_stream_PCs,
            original_C5_tail_may_be_read_for_unchanged_word_rewrite=row['address'] in preserve_PCs,
            C500_excluded_by_owned_price_separator_domain=row['address'] in price_PCs,
            C500_excluded_by_raster_pointer_bound=row['address'] in raster_PCs,
            C500_excluded_by_polygon_pixel_window_domain=row['address'] in polygon_PCs,
            working_saved_queue_cursor_word_provenance=row['address'] == 0xEF55))
    counts = Counter(row['kind'] for row in sites)
    assert len(code) == 4086 and counts['indirect_data'] == 231
    assert counts['stack_exchange'] == 1 and counts['implicit_HL_or_block'] == 0
    assert sum(row['C500_excluded_by_sequential_sine_domain'] for row in sites) == len(sine_PCs) == 10
    assert sum(row['C500_excluded_by_direct_D3D_product_caller_domain'] for row in sites) == 8
    assert sum(row['C500_excluded_by_seen_flag_sequence'] for row in sites) == 40
    assert page_PCs <= {row['PC'] for row in sites if row['kind'] == 'indirect_data'}
    assert edge_PCs <= {row['PC'] for row in sites if row['kind'] == 'indirect_data'}
    assert model_PCs <= {row['PC'] for row in sites if row['kind'] == 'CPU_stack'}
    assert object_PCs <= {row['PC'] for row in sites if row['kind'] == 'CPU_stack'}
    assert frame_PCs <= {row['PC'] for row in sites if row['kind'] == 'CPU_stack'}
    assert fill_stack_PCs <= {row['PC'] for row in sites if row['kind'] == 'CPU_stack'}
    assert arithmetic_PCs <= {row['PC'] for row in sites if row['kind'] == 'CPU_stack'}
    assert face_stack_PCs <= {row['PC'] for row in sites if row['kind'] in ('CPU_stack', 'stack_exchange')}
    assert simple_PCs <= {row['PC'] for row in sites if row['kind'] == 'CPU_stack'}
    assert text_stack_PCs <= {row['PC'] for row in sites if row['kind'] == 'CPU_stack'}
    assert traversal_PCs <= {row['PC'] for row in sites if row['kind'] == 'CPU_stack'}
    assert restored_PCs <= {row['PC'] for row in sites if row['kind'] == 'CPU_stack'}
    assert IY_PCs <= {row['PC'] for row in sites if row['kind'] == 'indirect_data'}
    assert IX_PCs <= {row['PC'] for row in sites if row['kind'] == 'indirect_data'}
    assert C6_PCs <= {row['PC'] for row in sites if row['kind'] == 'indirect_data'}
    assert queue_PCs <= {row['PC'] for row in sites if row['kind'] == 'indirect_data'}
    assert bounds_PCs <= {row['PC'] for row in sites if row['kind'] == 'indirect_data'}
    assert group_PCs <= {row['PC'] for row in sites if row['kind'] == 'indirect_data'}
    assert face_stream_PCs <= {row['PC'] for row in sites if row['kind'] == 'indirect_data'}
    assert price_PCs <= {row['PC'] for row in sites if row['kind'] == 'indirect_data'}
    assert fill_table_PCs <= {row['PC'] for row in sites if row['kind'] == 'indirect_data'}
    assert raster_PCs <= {row['PC'] for row in sites if row['kind'] == 'indirect_data'}
    assert mask_PCs | polygon_PCs <= {row['PC'] for row in sites if row['kind'] == 'indirect_data'}
    excluded = sine_PCs | product_PCs | seen_PCs | page_PCs | edge_PCs | IY_PCs | IX_PCs | C6_PCs | queue_PCs | bounds_PCs | group_PCs | face_stream_PCs | price_PCs | fill_table_PCs | raster_PCs | mask_PCs | polygon_PCs
    assert not excluded.intersection(preserve_PCs)
    pending_count = counts['indirect_data'] - len(excluded)
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        domain_producer_sha256=sha256((ROOT / 'Tools/Disasm/Research/InspectPreviewRootReferences.py').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(),
        original_D3D_instruction_positions_checked=len(code), classifier_controls=controls,
        instruction_operations_redecoded_from_original_bytes=True,
        decoder_wrapper_sha256=sha256((ROOT / 'Tools/Disasm/InspectZ80.py').read_bytes()).hexdigest(),
        clip_table_codes_producer_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckPreviewClipTablePages.py').read_bytes()).hexdigest(),
        counts=dict(counts), sites=sites,
        conditional_seen_flag_read_domains=seen_domains,
        conditional_Compose_IY_domain=IY_domain,
        modified_code_sha256=sha256(modified_bytes).hexdigest(),
        product_domain_report='Tools/Disasm/Reports/PreviewProductReadDomainsInspection.json',
        product_domain_report_sha256=sha256(product_bytes).hexdigest(),
        HL_page_flow_report='Tools/Disasm/Reports/PreviewHLPageFlowInspection.json',
        HL_page_flow_report_sha256=sha256(page_flow_bytes).hexdigest(),
        edge_pointer_report='Tools/Disasm/Reports/PreviewEdgePointerDomainsInspection.json',
        edge_pointer_report_sha256=sha256(edge_bytes).hexdigest(),
        model_POP_report='Tools/Disasm/Reports/PreviewModelRootExclusionInspection.json',
        model_POP_report_sha256=sha256(model_bytes).hexdigest(),
        object_POP_report='Tools/Disasm/Reports/PreviewObjectPOPDomainInspection.json',
        object_POP_report_sha256=sha256(object_bytes).hexdigest(),
        return_frame_report='Tools/Disasm/Reports/PreviewLookupReturnFramesInspection.json',
        return_frame_report_sha256=sha256(frame_bytes).hexdigest(),
        clipped_IX_report='Tools/Disasm/Reports/PreviewClippedIXDomainInspection.json',
        clipped_IX_report_sha256=sha256(IX_bytes).hexdigest(),
        C6_HL_report='Tools/Disasm/Reports/PreviewC6ReadDomainsInspection.json',
        C6_HL_report_sha256=sha256(C6_bytes).hexdigest(),
        queue_node_report='Tools/Disasm/Reports/PreviewQueueNodeReadDomainsInspection.json',
        queue_node_report_sha256=sha256(queue_bytes).hexdigest(),
        bounds_table_report='Tools/Disasm/Reports/PreviewBoundsTableReadsInspection.json',
        bounds_table_report_sha256=sha256(bounds_bytes).hexdigest(),
        model_group_report='Tools/Disasm/Reports/PreviewModelGroupReadDomainsInspection.json',
        model_group_report_sha256=sha256(group_bytes).hexdigest(),
        face_stream_report='Tools/Disasm/Reports/PreviewFaceStreamReadDomainsInspection.json',
        face_stream_report_sha256=sha256(face_stream_bytes).hexdigest(),
        perspective_preservation_report='Tools/Disasm/Reports/PreviewPerspectiveReadPreservationInspection.json',
        perspective_preservation_report_sha256=sha256(preserve_bytes).hexdigest(),
        indirect_data_positions_with_C5_tail_read_preservation=len(preserve_PCs),
        conditional_price_separator_read_domain=price_domain,
        price_separator_report='Tools/Disasm/Reports/PreviewPriceSeparatorDomainInspection.json',
        price_separator_report_sha256=sha256(price_bytes).hexdigest(),
        price_separator_producer_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckPreviewPrices.py').read_bytes()).hexdigest(),
        edge_raster_read_report='Tools/Disasm/Reports/PreviewEdgeRasterReadDomainInspection.json',
        edge_raster_read_report_sha256=sha256(raster_bytes).hexdigest(),
        polygon_read_report='Tools/Disasm/Reports/PreviewPolygonReadWindowDomainInspection.json',
        polygon_read_report_sha256=sha256(polygon_bytes).hexdigest(),
        borrowed_fill_stack_read_report='Tools/Disasm/Reports/PreviewFillStackReadsInspection.json',
        borrowed_fill_stack_read_report_sha256=sha256(fill_stack_bytes).hexdigest(),
        arithmetic_stack_read_report='Tools/Disasm/Reports/PreviewArithmeticStackReadsInspection.json',
        arithmetic_stack_read_report_sha256=sha256(arithmetic_bytes).hexdigest(),
        face_stack_read_report='Tools/Disasm/Reports/PreviewFaceStackReadsInspection.json',
        face_stack_read_report_sha256=sha256(face_stack_bytes).hexdigest(),
        simple_stack_read_report='Tools/Disasm/Reports/PreviewSimpleStackReadsInspection.json',
        simple_stack_read_report_sha256=sha256(simple_bytes).hexdigest(),
        text_stack_read_report='Tools/Disasm/Reports/PreviewTextStackReadsInspection.json',
        text_stack_read_report_sha256=sha256(text_bytes).hexdigest(),
        traversal_stack_read_report='Tools/Disasm/Reports/PreviewTraversalStackReadsInspection.json',
        traversal_stack_read_report_sha256=sha256(traversal_bytes).hexdigest(),
        restored_stack_read_report='Tools/Disasm/Reports/PreviewRestoredStackReadsInspection.json',
        restored_stack_read_report_sha256=sha256(restored_bytes).hexdigest(),
        conditional_data_positions_with_domain_or_preservation=len(excluded | preserve_PCs),
        data_positions_without_local_domain_or_preservation=counts['indirect_data'] - len(excluded | preserve_PCs),
        stack_read_positions_with_initialized_working_frame_provenance=len(frame_PCs | {0xEF55} | fill_stack_PCs),
        stack_read_positions_with_direct_CALL_frame_provenance=len(frame_PCs),
        frame_provenance_not_subtracted_from_address_exclusion_remainder=True,
        pending_indirect_data_positions=pending_count,
        pending_stack_read_positions=counts['CPU_stack'] + counts['stack_exchange'] - len(model_PCs | object_PCs | fill_stack_PCs | arithmetic_PCs | face_stack_PCs | simple_PCs | text_stack_PCs | traversal_PCs | restored_PCs),
        conditional_stack_read_domains_cover_positions=len(model_PCs | object_PCs | fill_stack_PCs | arithmetic_PCs | face_stack_PCs | simple_PCs | text_stack_PCs | traversal_PCs | restored_PCs),
        conditional_data_read_domains_cover_positions=len(excluded),
        all_domain_preconditions_globally_proved=False,
        stack_reads_or_other_positions_globally_excluded=False,
        arbitrary_runtime_generated_code_or_modified_opcodes_covered=False,
        instruction_fetches_absolute_memory_and_port_reads_not_in_this_inventory=True,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (REPORTS / 'PreviewReadSitesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, counts=dict(counts), pending_indirect_data_positions=pending_count)))
    return result


if __name__ == '__main__':
    inspect()
